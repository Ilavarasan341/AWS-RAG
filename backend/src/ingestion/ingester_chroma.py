#!/usr/bin/env python3
"""
Ingest Sales Excel files from S3 into ChromaDB with Bedrock Titan v2 embeddings (1024-d).
Usage:
    CHROMA_ALLOW_RESET=true AWS_REGION=... AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... S3_BUCKET_NAME=... python ingester_chroma.py
"""

import os
import io
import json
import time
import logging
from typing import List, Dict, Any
from datetime import datetime
from dotenv import load_dotenv

import pandas as pd
import boto3
import chromadb

# --- Config & Logging ---
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s:%(name)s: %(message)s")
logger = logging.getLogger("sales-ingester")

# Environment variables (configure these in shell or .env)
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
AWS_ACCESS_KEY = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
S3_BUCKET = os.getenv("S3_BUCKET_NAME")            # REQUIRED, e.g. sales-date
S3_PREFIX = os.getenv("S3_PREFIX", "Product-sales-date")
CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
CHROMA_COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "sales_data")
EMBEDDING_MODEL_ID = os.getenv("EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0")
BATCH_SIZE = int(os.getenv("CHROMA_BATCH_SIZE", "128"))
CHROMA_ALLOW_RESET = os.getenv("CHROMA_ALLOW_RESET", "false").lower() in ("1", "true", "yes")

# Disable chroma telemetry logs (optional)
os.environ["CHROMA_TELEMETRY"] = os.getenv("CHROMA_TELEMETRY", "false")

# Excel filenames expected in S3 under prefix
EXCEL_FILES = ["Sales_2023.xlsx", "Sales_2024.xlsx", "Sales_2025.xlsx"]


class SalesDataIngesterChroma:
    def __init__(self):
        self.s3 = None
        self.bedrock = None
        self.chroma_client = None
        self.collection = None

        self._validate_env()
        self.initialize_clients()
        self.create_or_get_collection()

    def _validate_env(self):
        if not S3_BUCKET:
            raise ValueError("S3_BUCKET_NAME environment variable must be set (S3 bucket with the Excel files).")

    def initialize_clients(self):
        # S3 client
        try:
            self.s3 = boto3.client(
                "s3",
                region_name=AWS_REGION,
                aws_access_key_id=AWS_ACCESS_KEY,
                aws_secret_access_key=AWS_SECRET_KEY,
            )
            logger.info("✅ S3 client initialized")
        except Exception as e:
            logger.exception("❌ Failed to initialize S3 client: %s", e)
            raise

        # Bedrock client (for embeddings)
        try:
            self.bedrock = boto3.client(
                service_name="bedrock-runtime",
                region_name=AWS_REGION,
                aws_access_key_id=AWS_ACCESS_KEY,
                aws_secret_access_key=AWS_SECRET_KEY,
            )
            logger.info("✅ Bedrock client initialized")
        except Exception as e:
            logger.exception("❌ Failed to initialize Bedrock client: %s", e)
            raise

        # Chroma persistent client
        try:
            abs_path = os.path.abspath(CHROMA_PERSIST_DIR)
            self.chroma_client = chromadb.PersistentClient(path=abs_path)
            logger.info("✅ Chroma client initialized: %s", abs_path)
        except Exception as e:
            logger.exception("❌ Failed to initialize Chroma client: %s", e)
            raise

    def create_or_get_collection(self):
        try:
            # If requested, delete old collection
            existing = [c.name for c in self.chroma_client.list_collections()]
            if CHROMA_COLLECTION_NAME in existing:
                self.collection = self.chroma_client.get_collection(name=CHROMA_COLLECTION_NAME)
                logger.info("✅ Retrieved existing collection '%s'", CHROMA_COLLECTION_NAME)
                if CHROMA_ALLOW_RESET:
                    try:
                        self.chroma_client.delete_collection(CHROMA_COLLECTION_NAME)
                        logger.info("🗑️ Deleted existing Chroma collection: %s", CHROMA_COLLECTION_NAME)
                        # create new after deletion
                        self.collection = self.chroma_client.create_collection(
                            name=CHROMA_COLLECTION_NAME,
                            metadata={"source": "sales_data", "created_by": "ingester_chroma.py"}
                        )
                        logger.info("✅ Created new collection: %s", CHROMA_COLLECTION_NAME)
                    except Exception:
                        logger.exception("Failed to delete & recreate collection; aborting.")
                        raise
            else:
                self.collection = self.chroma_client.create_collection(
                    name=CHROMA_COLLECTION_NAME,
                    metadata={"source": "sales_data", "created_by": "ingester_chroma.py"}
                )
                logger.info("✅ Created new collection: %s", CHROMA_COLLECTION_NAME)
        except Exception as e:
            logger.exception("❌ create_or_get_collection failed: %s", e)
            raise

    # ------------------------------
    # Embedding via Bedrock (Titan v2)
    # ------------------------------
    def get_embedding(self, text: str, max_retries: int = 2) -> List[float]:
        if not self.bedrock:
            raise RuntimeError("Bedrock client not initialized")

        payload = {"inputText": text}
        attempt = 0
        while attempt <= max_retries:
            try:
                body_bytes = json.dumps(payload).encode("utf-8")
                response = self.bedrock.invoke_model(
                    modelId=EMBEDDING_MODEL_ID,
                    body=body_bytes,
                    contentType="application/json",
                    accept="application/json"
                )
                # Read and parse JSON
                resp_body = response["body"].read()
                if isinstance(resp_body, (bytes, bytearray)):
                    resp_text = resp_body.decode("utf-8")
                else:
                    resp_text = str(resp_body)
                response_json = json.loads(resp_text)

                # Try common shapes for bedrock titan v2
                embedding = None
                if isinstance(response_json, dict):
                    # Most common: {"embedding": [..]}
                    if "embedding" in response_json and isinstance(response_json["embedding"], list):
                        embedding = response_json["embedding"]
                    # Some shapes: {"output": {"embedding": [...]}}
                    elif "output" in response_json and isinstance(response_json["output"], dict):
                        out = response_json["output"]
                        if "embedding" in out and isinstance(out["embedding"], list):
                            embedding = out["embedding"]
                    # fallback: find first numeric list
                if embedding is None:
                    def find_vector(obj):
                        if isinstance(obj, list):
                            if obj and all(isinstance(x, (float, int)) for x in obj[:5]):
                                return obj
                        elif isinstance(obj, dict):
                            for v in obj.values():
                                r = find_vector(v)
                                if r is not None:
                                    return r
                        return None
                    embedding = find_vector(response_json)

                if not embedding or not isinstance(embedding, list):
                    raise ValueError("No valid embedding vector found")

                # Convert to floats
                embedding = [float(x) for x in embedding]
                # Basic dimension log (most likely 1024 for Titan v2)
                logger.debug("Generated embedding dimension: %d", len(embedding))
                return embedding

            except Exception as e:
                attempt += 1
                logger.warning("Embedding attempt %s failed: %s", attempt, e)
                if attempt > max_retries:
                    logger.exception("Embedding failed after retries for text prefix: %s", text[:100])
                    return None
                time.sleep(1 + attempt)

    # ------------------------------
    # Load Excel files from S3
    # ------------------------------
    def load_sales_data_from_s3(self) -> Dict[str, pd.DataFrame]:
        excel_files = EXCEL_FILES
        dataframes: Dict[str, pd.DataFrame] = {}
        for file_name in excel_files:
            s3_key = f"{S3_PREFIX}/{file_name}".lstrip("/")
            try:
                logger.info("📥 Loading %s from s3://%s/%s", file_name, S3_BUCKET, s3_key)
                obj = self.s3.get_object(Bucket=S3_BUCKET, Key=s3_key)
                raw = obj["Body"].read()
                df = pd.read_excel(io.BytesIO(raw))
                # Normalize columns
                df.columns = [str(col).strip().replace(" ", "_").replace("-", "_") for col in df.columns]
                # Column mapping (expand as needed)
                column_mapping = {
                    'order_id': ['OrderID', 'Order_Id', 'Order ID', 'order_id', 'Order', 'order id'],
                    'salesperson': ['SalesPerson', 'Salesperson', 'Sales Person', 'sales_person'],
                    'product': ['Product', 'product'],
                    'total': ['TotalPrice', 'Total_Price', 'Total', 'Amount', 'total_price'],
                    'date': ['Date', 'OrderDate', 'Order_Date', 'date'],
                    'discount': ['Discount', 'discount'],
                    'region': ['Region', 'region'],
                    'quantity': ['Quantity', 'quantity'],
                    'unit_price': ['UnitPrice', 'Unit_Price', 'unit_price'],
                    'customer_name': ['CustomerName', 'Customer_Name', 'Customer', 'customer_name'],
                    'store_location': ['StoreLocation', 'Store_Location', 'store_location'],
                    'customer_type': ['CustomerType', 'Customer_Type', 'customer_type'],
                    'payment_method': ['PaymentMethod', 'Payment_Method', 'payment_method'],
                    'promotion': ['Promotion', 'promotion'],
                    'returned': ['Returned', 'returned'],
                    'shipping_cost': ['ShippingCost', 'Shipping_Cost', 'shipping_cost'],
                    'region_manager': ['RegionManager', 'Region_Manager', 'region_manager']
                }
                for target_col, source_cols in column_mapping.items():
                    for source_col in source_cols:
                        if source_col in df.columns and target_col not in df.columns:
                            df.rename(columns={source_col: target_col}, inplace=True)
                            break

                # Convert date and numeric types
                if 'date' in df.columns:
                    df['date'] = pd.to_datetime(df['date'], errors='coerce')
                numeric_cols = ['total', 'discount', 'quantity', 'unit_price', 'shipping_cost']
                for col in numeric_cols:
                    if col in df.columns:
                        df[col] = pd.to_numeric(df[col], errors='coerce')

                year = file_name.replace('.xlsx', '').replace('Sales_', '')
                dataframes[year] = df
                logger.info("✅ Loaded %s rows for %s", len(df), file_name)
            except self.s3.exceptions.NoSuchKey:
                logger.exception("❌ File not found in S3: s3://%s/%s", S3_BUCKET, s3_key)
            except Exception as e:
                logger.exception("❌ Failed to load %s: %s", file_name, e)
        return dataframes

    # ------------------------------
    # Create row-level chunks + summary chunks
    # ------------------------------
    def create_chunks_from_dataframe(self, df: pd.DataFrame, year: str) -> List[Dict[str, Any]]:
        chunks: List[Dict[str, Any]] = []
        for idx, row in df.iterrows():
            metadata: Dict[str, Any] = {
                'year': year,
                'row_index': int(idx),
                'chunk_type': 'transaction'
            }
            for col in df.columns:
                value = row.get(col)
                if pd.isna(value):
                    continue
                if isinstance(value, (pd.Timestamp, datetime)):
                    metadata[col] = value.strftime("%Y-%m-%d")
                elif isinstance(value, (int, float)) and not pd.isna(value):
                    metadata[col] = float(value)
                else:
                    metadata[col] = str(value).strip()

            # Build readable chunk text: include most helpful fields
            text_parts = []
            for key in ('order_id', 'salesperson', 'product', 'region', 'total', 'quantity', 'date', 'customer_name', 'store_location'):
                if key in metadata:
                    if key == 'total':
                        try:
                            text_parts.append(f"Total: ${float(metadata['total']):,.2f}")
                        except Exception:
                            text_parts.append(f"Total: {metadata['total']}")
                    else:
                        text_parts.append(f"{key.replace('_',' ').title()}: {metadata[key]}")
            chunk_text = " | ".join(text_parts) if text_parts else " ".join([f"{k}:{v}" for k, v in metadata.items()])
            chunk_id = f"{year}_row_{idx}"
            chunks.append({"id": chunk_id, "text": chunk_text, "metadata": metadata})

        # Add summary chunks for categorical fields (optional, useful for aggregated Q/A)
        summary_chunks = self.create_summary_chunks(df, year)
        chunks.extend(summary_chunks)
        logger.info("Created %d chunks for year %s", len(chunks), year)
        return chunks

    def create_summary_chunks(self, df: pd.DataFrame, year: str) -> List[Dict[str, Any]]:
        summary_chunks: List[Dict[str, Any]] = []
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
        for cat_col in categorical_cols:
            try:
                groups = df.groupby(cat_col)
            except Exception:
                continue
            for cat_value, group_df in groups:
                try:
                    agg_data = {col: float(group_df[col].sum(skipna=True)) for col in numeric_cols if col in group_df.columns}
                except Exception:
                    agg_data = {}
                record_count = len(group_df)
                metadata = {
                    'year': year,
                    'chunk_type': f'{cat_col}_summary',
                    'record_count': record_count,
                    cat_col: str(cat_value)
                }
                metadata.update(agg_data)
                for col in df.columns:
                    if col not in metadata:
                        metadata[col] = str(group_df[col].unique().tolist())
                text_parts = [f"{k}: {v}" for k, v in metadata.items()]
                chunk_text = " | ".join(text_parts)
                chunk_id = f"{year}_summary_{cat_col}_{str(cat_value).replace(' ','_')}"
                summary_chunks.append({"id": chunk_id, "text": chunk_text, "metadata": metadata})
        return summary_chunks

    # ------------------------------
    # Main ingestion loop (embeds & upserts in batches)
    # ------------------------------
    def run(self):
        dataframes = self.load_sales_data_from_s3()
        if not dataframes:
            logger.warning("No dataframes loaded. Aborting ingestion.")
            return

        all_chunks: List[Dict[str, Any]] = []
        for year, df in dataframes.items():
            chunks = self.create_chunks_from_dataframe(df, year)
            all_chunks.extend(chunks)

        if not all_chunks:
            logger.warning("No chunks created. Aborting.")
            return

        logger.info("Total chunks to ingest: %d", len(all_chunks))

        # Batch upsert
        batch_ids, batch_docs, batch_metas, batch_embs = [], [], [], []
        upserted = 0

        for i, chunk in enumerate(all_chunks, start=1):
            emb = self.get_embedding(chunk["text"])
            if emb is None:
                logger.error("Skipping chunk %s due to embedding failure", chunk["id"])
                continue

            batch_ids.append(chunk["id"])
            batch_docs.append(chunk["text"])
            batch_metas.append(chunk["metadata"])
            batch_embs.append(emb)

            if len(batch_ids) >= BATCH_SIZE or i == len(all_chunks):
                try:
                    self.collection.upsert(
                        ids=batch_ids,
                        documents=batch_docs,
                        metadatas=batch_metas,
                        embeddings=batch_embs
                    )
                    upserted += len(batch_ids)
                    logger.info("Upserted batch %d items (total upserted: %d)", len(batch_ids), upserted)
                except Exception:
                    logger.exception("Failed to upsert batch starting with id %s", batch_ids[0] if batch_ids else "N/A")
                batch_ids, batch_docs, batch_metas, batch_embs = [], [], [], []

        logger.info("Ingestion complete. Total upserted: %d", upserted)

    # ------------------------------
    # Simple retrieval helper (for quick validation)
    # ------------------------------
    def retrieve_sales_data(self, query: str, top_n: int = 5):
        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=top_n,
                include=["documents", "metadatas", "distances"]
            )
            docs = results.get("documents", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            dists = results.get("distances", [[]])[0]
            return list(zip(docs, metas, dists))
        except Exception:
            logger.exception("Retrieval error for query: %s", query)
            return []


# ------------------------------
# Run as script
# ------------------------------
if __name__ == "__main__":
    ingester = SalesDataIngesterChroma()

    # Show current collection count if supported
    try:
        count = getattr(ingester.collection, "count", lambda: 0)()
    except Exception:
        count = 0
    logger.info("Collection '%s' item count: %s", CHROMA_COLLECTION_NAME, count)

    # If collection empty or reset requested, run ingestion
    if count == 0 or CHROMA_ALLOW_RESET:
        logger.info("Starting ingestion pipeline...")
        ingester.run()
    else:
        logger.info("Collection already has data (count=%s). Set CHROMA_ALLOW_RESET=true to force re-ingestion.", count)

    # Quick test query (optional)
    test_query = "Who is Alice?"
    results = ingester.retrieve_sales_data(test_query, top_n=5)
    if results:
        logger.info("Top results for '%s':", test_query)
        for doc, meta, score in results:
            logger.info("ID=%s score=%.4f text=%s", meta.get("order_id", "unknown"), float(score), doc)
    else:
        logger.info("No results for test query: '%s'", test_query)

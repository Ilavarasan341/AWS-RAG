import pandas as pd
import boto3
import json
import os
from pinecone import Pinecone, ServerlessSpec
from dotenv import load_dotenv
import logging
from typing import List, Dict, Any
import hashlib
import io

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

class SalesDataIngester:
    
    def run(self):
        """Main ingestion pipeline"""
        logger.info("🚀 Starting sales data ingestion pipeline...")
    
        try:
            # Step 1: Load data from S3
            dataframes = self.load_sales_data_from_s3()
            if not dataframes:
                logger.error("❌ No data loaded from S3")
                return
            
            # Step 2: Create or get Pinecone index
            self.create_or_get_index(dimension=1024)
            
            # Step 3: Process each year's data
            all_chunks = []
            for year, df in dataframes.items():
                logger.info(f"📊 Processing {year} data ({len(df)} rows)...")
                chunks = self.create_chunks_from_dataframe(df, year)
                all_chunks.extend(chunks)
            
            logger.info(f"📦 Total chunks created: {len(all_chunks)}")
            
            # Step 4: Upsert to Pinecone
            if all_chunks:
                logger.info("📤 Uploading chunks to Pinecone...")
                self.upsert_chunks(all_chunks)
                
                # Stats
                stats = self.index.describe_index_stats()
                logger.info(f"🎯 Ingestion complete! Index stats: {stats}")
            else:
                logger.warning("⚠️ No chunks to upload")
        
        except Exception as e:
            logger.error(f"❌ Pipeline error: {e}")
            import traceback
            traceback.print_exc()

    
    def __init__(self):
        # AWS Configuration
        self.aws_region = os.getenv("AWS_REGION", "us-east-1")
        self.aws_access_key = os.getenv("AWS_ACCESS_KEY_ID")
        self.aws_secret_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        self.s3_bucket = os.getenv("S3_BUCKET_NAME")
        
        # Pinecone Configuration
        self.pinecone_api_key = os.getenv("PINECONE_API_KEY")
        self.index_name = os.getenv("PINECONE_INDEX_NAME", "sales-data-index")
        
        # Model Configuration
        self.embedding_model_id = "amazon.titan-embed-text-v2:0"
        
        # Initialize clients
        self.s3 = None
        self.bedrock = None
        self.pc = None
        self.index = None
        
        self.initialize_clients()
    
    def initialize_clients(self):
        """Initialize AWS and Pinecone clients"""
        try:
            # Initialize S3 client
            self.s3 = boto3.client(
                service_name="s3",
                region_name=self.aws_region,
                aws_access_key_id=self.aws_access_key,
                aws_secret_access_key=self.aws_secret_key
            )
            logger.info("✅ S3 client initialized")
        except Exception as e:
            logger.error(f"❌ S3 client error: {e}")
        
        try:
            # Initialize Bedrock client
            self.bedrock = boto3.client(
                service_name="bedrock-runtime",
                region_name=self.aws_region,
                aws_access_key_id=self.aws_access_key,
                aws_secret_access_key=self.aws_secret_key
            )
            logger.info("✅ Bedrock client initialized")
        except Exception as e:
            logger.error(f"❌ Bedrock client error: {e}")
        
        try:
            # Initialize Pinecone
            if self.pinecone_api_key:
                self.pc = Pinecone(api_key=self.pinecone_api_key)
                logger.info("✅ Pinecone client initialized")
            else:
                logger.warning("⚠️ Pinecone API key not found")
        except Exception as e:
            logger.error(f"❌ Pinecone client error: {e}")
    
    def get_embedding(self, text: str) -> List[float]:
        """Get embedding using Amazon Titan"""
        if not self.bedrock:
            raise Exception("Bedrock client not initialized")
        
        try:
            body = json.dumps({
                "inputText": text,
                "dimensions": 1024,  # Adjust based on your needs
                "normalize": True
            })
            
            response = self.bedrock.invoke_model(
                modelId=self.embedding_model_id,
                body=body,
                contentType="application/json",
                accept="application/json"
            )
            
            response_body = json.loads(response['body'].read())
            embedding = response_body.get('embedding')
            
            if embedding:
                logger.debug(f"Generated embedding for text length: {len(text)}")
                return embedding
            else:
                raise Exception("No embedding in response")
                
        except Exception as e:
            logger.error(f"Embedding error: {e}")
            raise
    
    def load_sales_data_from_s3(self) -> Dict[str, pd.DataFrame]:
        """Load Excel files from S3"""
        excel_files = ["Sales_2023.xlsx", "Sales_2024.xlsx", "Sales_2025.xlsx"]
        dataframes = {}
        
        for file_name in excel_files:
            try:
                s3_key = f"Product-sales-date/{file_name}"

                logger.info(f"📥 Loading {file_name} from S3...")
                
                obj = self.s3.get_object(Bucket=self.s3_bucket, Key=s3_key)
                df = pd.read_excel(io.BytesIO(obj['Body'].read()))
                
                # Clean column names
                df.columns = [str(col).strip().replace(' ', '_').replace('-', '_') for col in df.columns]
                
                # Standardize column names
                column_mapping = {
                    'order': ['OrderID', 'Order_Id', 'OrderID', 'Order ID', 'order_id'],
                    'salesperson': ['SalesPerson', 'Salesperson', 'Sales Person', 'sales_person'],
                    'product': ['Product', 'product'],
                    'total': ['TotalPrice', 'Total_Price', 'Total', 'Amount', 'total_price'],
                    'date': ['Date', 'OrderDate', 'Order_Date', 'date'],
                    'discount': ['Discount', 'discount'],
                    'region': ['Region', 'region'],
                    'quantity': ['Quantity', 'quantity'],
                    'unit_price': ['UnitPrice', 'Unit_Price', 'unit_price'],
                    'customer': ['CustomerName', 'Customer_Name', 'Customer', 'customer_name'],
                }
                
                # Apply column standardization
                for target_col, source_cols in column_mapping.items():
                    for source_col in source_cols:
                        if source_col in df.columns:
                            df.rename(columns={source_col: target_col}, inplace=True)
                            break
                
                # Store dataframe
                year = file_name.replace('.xlsx', '').replace('Sales_', '')
                dataframes[year] = df
                logger.info(f"✅ Loaded {file_name}: {len(df)} rows")
                
            except Exception as e:
                logger.error(f"❌ Error loading {file_name}: {e}")
        
        return dataframes
    
    def create_chunks_from_dataframe(self, df: pd.DataFrame, year: str) -> List[Dict[str, Any]]:
        """Create chunks optimized for calculations and forecasting"""
        chunks = []

        # Ensure numeric types
        df['total'] = pd.to_numeric(df['total'], errors='coerce')
        df['discount'] = pd.to_numeric(df['discount'], errors='coerce')
        df['quantity'] = pd.to_numeric(df['quantity'], errors='coerce')

        # ===== 1️⃣ Row-level Chunks (Full Metadata for Calculations) =====
        for idx, row in df.iterrows():
            metadata = {
                'year': year,
                'row_index': idx,
                'chunk_type': 'row',
            }

            # Push numeric values directly to metadata
            for col in ['total', 'quantity', 'discount']:
                if col in df.columns and pd.notna(row[col]):
                    metadata[col] = float(row[col])

            chunk_text = (
                f"Order details: "
                f"Year {year} | "
                f"Product: {row.get('product')} | "
                f"Region: {row.get('region')} | "
                f"Salesperson: {row.get('salesperson')} | "
                f"Total Amount: {row.get('total')}"
            )

            chunk_id = f"{year}_row_{idx}"
            chunks.append({"id": chunk_id, "text": chunk_text, "metadata": metadata})

        # ===== 2️⃣ Aggregation Chunks: Enable Calculations Fast =====
        if 'region' in df.columns and 'total' in df.columns:
            region_group = df.groupby('region', dropna=True)['total'].sum()
            for region, total in region_group.items():
                metadata = {
                    'year': year,
                    'region': region,
                    'total_sales': float(total),
                    'chunk_type': 'region_total'
                }
                chunks.append({
                    "id": f"{year}_region_{region}",
                    "text": f"Total revenue in {region} for {year} is {total}",
                    "metadata": metadata
                })

        # Product totals
        if 'product' in df.columns:
            product_group = df.groupby('product')['total'].sum()
            for product, total in product_group.items():
                metadata = {
                    'year': year,
                    'product': product,
                    'total_sales': float(total),
                    'chunk_type': 'product_total'
                }
                chunks.append({
                    "id": f"{year}_prod_{product}",
                    "text": f"Total revenue for product {product} in {year} is {total}",
                    "metadata": metadata
                })

        # Salesperson totals
        if 'salesperson' in df.columns:
            sp_group = df.groupby('salesperson')['total'].sum()
            for sp, total in sp_group.items():
                metadata = {
                    'year': year,
                    'salesperson': sp,
                    'total_sales': float(total),
                    'chunk_type': 'salesperson_total'
                }
                chunks.append({
                    "id": f"{year}_sp_{sp}",
                    "text": f"Salesperson {sp} made revenue {total} in {year}",
                    "metadata": metadata
                })

        # ===== 3️⃣ Forecast Chunks (time-series by month) =====
        if 'date' in df.columns:
            df['date'] = pd.to_datetime(df['date'], errors='coerce')
            df['month'] = df['date'].dt.to_period('M')

            monthly_sales = df.groupby('month')['total'].sum()
            for month, total in monthly_sales.items():
                metadata = {
                    'year': year,
                    'month': str(month),
                    'monthly_sales': float(total),
                    'chunk_type': 'time_series'
                }
                chunks.append({
                    "id": f"{year}_month_{month}",
                    "text": f"Monthly sales for {month} was {total}",
                    "metadata": metadata
                })

        logger.info(f"🔥 Created {len(chunks)} enhanced chunks for {year}")
        return chunks


    def create_or_get_index(self, dimension: int = 1024):
        """Create or get Pinecone index"""
        if not self.pc:
            raise Exception("Pinecone client not initialized")
        
        # Check if index exists
        existing_indexes = self.pc.list_indexes().names()
        
        if self.index_name in existing_indexes:
            logger.info(f"Index '{self.index_name}' already exists")
            self.index = self.pc.Index(self.index_name)
        else:
            logger.info(f"Creating new index '{self.index_name}' with dimension {dimension}")
            
            # Create index
            self.pc.create_index(
                name=self.index_name,
                dimension=dimension,
                metric="cosine",
                spec=ServerlessSpec(
                    cloud="aws",
                    region="us-east-1"
                )
            )
            
            # Wait for index to be ready
            import time
            time.sleep(30)
            
            self.index = self.pc.Index(self.index_name)
            logger.info(f"✅ Index '{self.index_name}' created successfully")
    
    def upsert_chunks(self, chunks: List[Dict[str, Any]]):
        """Upsert chunks to Pinecone"""
        if not self.index:
            raise Exception("Pinecone index not initialized")
        
        vectors = []
        
        for chunk in chunks:
            try:
                # Get embedding for chunk text
                embedding = self.get_embedding(chunk['text'])
                
                vectors.append({
                    'id': chunk['id'],
                    'values': embedding,
                    'metadata': chunk['metadata']
                })
                
                # Batch upsert every 100 vectors
                if len(vectors) >= 100:
                    self.index.upsert(vectors=vectors)
                    logger.info(f"✅ Upserted {len(vectors)} vectors")
                    vectors = []
                    
            except Exception as e:
                logger.error(f"Error processing chunk {chunk['id']}: {e}")
        
        # Upsert remaining vectors
        if vectors:
            self.index.upsert(vectors=vectors)
            logger.info(f"✅ Upserted final {len(vectors)} vectors")
    
    def run(self):
        """Main ingestion pipeline"""
        logger.info("🚀 Starting sales data ingestion pipeline...")
        
        try:
            # Step 1: Load data from S3
            dataframes = self.load_sales_data_from_s3()
            if not dataframes:
                logger.error("❌ No data loaded from S3")
                return
            
            # Step 2: Create or get Pinecone index
            self.create_or_get_index(dimension=1024)
            
            # Step 3: Process each year's data
            all_chunks = []
            for year, df in dataframes.items():
                logger.info(f"📊 Processing {year} data ({len(df)} rows)...")
                chunks = self.create_chunks_from_dataframe(df, year)
                all_chunks.extend(chunks)
            
            logger.info(f"📦 Total chunks created: {len(all_chunks)}")
            
            # Step 4: Upsert to Pinecone
            if all_chunks:
                logger.info("📤 Uploading chunks to Pinecone...")
                self.upsert_chunks(all_chunks)
                
                # Get index stats
                stats = self.index.describe_index_stats()
                logger.info(f"🎯 Ingestion complete! Index stats: {stats}")
            else:
                logger.warning("No chunks to upload")
            
        except Exception as e:
            logger.error(f"❌ Ingestion pipeline error: {e}")
            import traceback
            traceback.print_exc()
    
    def clear_index(self):
        """Clear all vectors from index"""
        if self.index:
            try:
                # Delete all vectors
                self.index.delete(delete_all=True)
                logger.info("✅ Cleared all vectors from index")
            except Exception as e:
                logger.error(f"❌ Error clearing index: {e}")

def main():
    """Main function"""
    ingester = SalesDataIngester()

    ingester.run()

if __name__ == "__main__":
    main()
# sales_rag_chroma.py
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import boto3
import os
import json
import chromadb
from chromadb.config import Settings
from dotenv import load_dotenv
import logging

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sales_rag")

app = FastAPI()

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Environment variables
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
CHROMA_COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "sales_data")
AWS_MODEL_ARN = os.getenv("AWS_MODEL_ARN")
AWS_EMBEDDING_MODEL = os.getenv("AWS_EMBEDDING_MODEL", "amazon.titan-embed-text-v2:0")

# Initialize clients
bedrock = boto3.client("bedrock-runtime", region_name=AWS_REGION)

# Initialize ChromaDB
chroma_client = chromadb.PersistentClient(
    path=CHROMA_PERSIST_DIR,
    settings=Settings(allow_reset=True)
)

# Get collection
try:
    collection = chroma_client.get_collection(CHROMA_COLLECTION_NAME)
    logger.info(f"✅ Connected to ChromaDB collection: {CHROMA_COLLECTION_NAME}")
    logger.info(f"📊 Collection has {collection.count()} items")
except Exception as e:
    logger.error(f"❌ Error connecting to ChromaDB: {e}")
    collection = None

def get_embedding(text: str):
    """Get embedding from Bedrock"""
    try:
        payload = {"inputText": text}
        resp = bedrock.invoke_model(
            modelId=AWS_EMBEDDING_MODEL,
            body=json.dumps(payload)
        )
        body = json.loads(resp["body"].read())
        
        if "embedding" not in body:
            raise Exception("No embedding returned from Bedrock")
        
        return body["embedding"]
        
    except Exception as e:
        logger.error(f"Embedding error: {e}")
        raise

def call_llm_with_prompt(prompt: str):
    """Call LLM with prompt"""
    model_id = AWS_MODEL_ARN
    if not model_id:
        raise Exception("AWS_MODEL_ARN not set")
    
    try:
        if "anthropic" in model_id.lower():
            payload = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 300,
                "temperature": 0.1,
                "messages": [
                    {
                        "role": "user", 
                        "content": [{"type": "text", "text": prompt}]
                    }
                ]
            }
            
            resp = bedrock.invoke_model(modelId=model_id, body=json.dumps(payload))
            body = json.loads(resp["body"].read())
            
            if "content" in body and isinstance(body["content"], list):
                text = ""
                for content_item in body["content"]:
                    if content_item.get("type") == "text":
                        text += content_item.get("text", "")
                return text.strip()
            
            return json.dumps(body)
            
    except Exception as e:
        logger.exception("LLM invocation failed")
        raise

@app.get("/ask")
async def ask(q: str, n_results: int = 10):
    """Main query endpoint"""
    if not q:
        raise HTTPException(status_code=400, detail="Query missing")
    
    if not collection:
        raise HTTPException(status_code=500, detail="ChromaDB not connected")
    
    try:
        logger.info(f"Query: '{q}'")
        
        # Get embedding for query
        query_embedding = get_embedding(q)
        
        # Query ChromaDB
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            include=["metadatas", "documents", "distances"]
        )
        
        if not results['documents'] or not results['documents'][0]:
            return {"answer": "No relevant data found.", "query": q}
        
        # Process results
        documents = results['documents'][0]
        metadatas = results['metadatas'][0]
        distances = results['distances'][0]
        
        logger.info(f"Found {len(documents)} results")
        
        # Group results by chunk_type
        transactions = []
        summaries = []
        
        for i, (doc, metadata, distance) in enumerate(zip(documents, metadatas, distances)):
            result_item = {
                "rank": i + 1,
                "similarity_score": 1 - distance,  # Convert distance to similarity
                "text": doc,
                "metadata": metadata
            }
            
            chunk_type = metadata.get('chunk_type', 'transaction')
            if chunk_type == 'transaction':
                transactions.append(result_item)
            else:
                summaries.append(result_item)
        
        # Build context
        context_items = []
        
        # Add transaction details
        for trans in transactions[:5]:  # Top 5 transactions
            md = trans['metadata']
            text = f"[Transaction] {md.get('order_id', 'No ID')}: "
            
            parts = []
            if 'salesperson' in md:
                parts.append(f"Salesperson: {md['salesperson']}")
            if 'product' in md:
                parts.append(f"Product: {md['product']}")
            if 'total' in md:
                parts.append(f"Total: ${float(md['total']):,.2f}")
            if 'date' in md:
                parts.append(f"Date: {md['date']}")
            if 'region' in md:
                parts.append(f"Region: {md['region']}")
            
            text += " | ".join(parts)
            context_items.append(text)
        
        # Add summary information
        for summary in summaries[:3]:  # Top 3 summaries
            md = summary['metadata']
            chunk_type = md.get('chunk_type', '')
            
            if chunk_type == 'salesperson_summary':
                text = f"[Summary] {md.get('salesperson')}: ${float(md.get('total_sales', 0)):,.2f} in {md.get('year')}"
                context_items.append(text)
            elif chunk_type == 'product_summary':
                text = f"[Summary] Product {md.get('product')}: ${float(md.get('total_sales', 0)):,.2f} in {md.get('year')}"
                context_items.append(text)
            elif chunk_type == 'region_summary':
                text = f"[Summary] Region {md.get('region')}: ${float(md.get('total_sales', 0)):,.2f} in {md.get('year')}"
                context_items.append(text)
        
        context = "\n".join(context_items)
        
        # Create prompt
        prompt = f"""You are a sales data analyst. Answer the question based on the following sales data.

SALES DATA:
{context}

QUESTION: {q}

INSTRUCTIONS:
1. Be concise and direct
2. Include specific numbers when available
3. Mention order IDs, salespeople, amounts, and dates when relevant
4. If the data doesn't contain the answer, say so

ANSWER:"""
        
        # Get LLM response
        answer = call_llm_with_prompt(prompt)
        
        # Prepare response
        response = {
            "answer": answer,
            "query": q,
            "results_found": len(documents),
            "transactions_found": len(transactions),
            "summaries_found": len(summaries),
            "context_preview": context[:500] + "..." if len(context) > 500 else context
        }
        
        # Add sample results for debugging
        if transactions:
            sample_transactions = []
            for trans in transactions[:3]:
                sample_transactions.append({
                    "order_id": trans['metadata'].get('order_id'),
                    "salesperson": trans['metadata'].get('salesperson'),
                    "product": trans['metadata'].get('product'),
                    "total": trans['metadata'].get('total'),
                    "similarity": round(trans['similarity_score'], 3)
                })
            response["sample_transactions"] = sample_transactions
        
        return response
        
    except Exception as e:
        logger.exception(f"Error in /ask: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/search")
async def search(q: str, n_results: int = 10):
    """Direct search endpoint (no LLM)"""
    if not q:
        raise HTTPException(status_code=400, detail="Query missing")
    
    if not collection:
        raise HTTPException(status_code=500, detail="ChromaDB not connected")
    
    try:
        # Get embedding
        query_embedding = get_embedding(q)
        
        # Query ChromaDB
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            include=["metadatas", "documents", "distances"]
        )
        
        if not results['documents']:
            return {"query": q, "results": []}
        
        formatted_results = []
        for i, (doc, metadata, distance) in enumerate(zip(results['documents'][0], 
                                                         results['metadatas'][0], 
                                                         results['distances'][0])):
            
            formatted_results.append({
                "rank": i + 1,
                "similarity": round(1 - distance, 4),
                "document": doc,
                "metadata": metadata
            })
        
        return {
            "query": q,
            "total_results": len(formatted_results),
            "results": formatted_results
        }
        
    except Exception as e:
        logger.exception(f"Error in /search: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/collection-info")
async def collection_info():
    """Get ChromaDB collection information"""
    if not collection:
        raise HTTPException(status_code=500, detail="ChromaDB not connected")
    
    try:
        count = collection.count()
        
        # Get sample items
        samples = collection.get(limit=3)
        
        return {
            "collection_name": CHROMA_COLLECTION_NAME,
            "total_items": count,
            "sample_metadata_keys": list(samples['metadatas'][0].keys()) if samples['metadatas'] else [],
            "sample_documents": samples['documents'][:3] if samples['documents'] else []
        }
        
    except Exception as e:
        logger.exception(f"Error getting collection info: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
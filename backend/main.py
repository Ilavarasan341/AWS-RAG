from fastapi import FastAPI, HTTPException ,Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import boto3
import chromadb
import json
import logging
import re
import numpy as np
from typing import Dict, List, Optional, Any, Tuple
from dotenv import load_dotenv
from chromadb import PersistentClient
from datetime import datetime, timedelta
import math

# -------------------------------------------------
# App & Logging
# -------------------------------------------------
load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("agent")

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------------------------------
# Models
# -------------------------------------------------
class QueryRequest(BaseModel):
    query: str

class ToolResponse(BaseModel):
    tool: str
    result: Any
    explanation: str

# -------------------------------------------------
# AWS Bedrock Client
# -------------------------------------------------
bedrock = boto3.client(
    service_name="bedrock-runtime",
    region_name="us-east-1"
)

INTENT_MODEL_ID = "anthropic.claude-3-sonnet-20240229-v1:0"
ANSWER_MODEL_ID = "anthropic.claude-3-sonnet-20240229-v1:0"
EMBED_MODEL_ID = "amazon.titan-embed-text-v2:0"

# -------------------------------------------------
# Chroma Embedding Function
# -------------------------------------------------
class BedrockTitanEmbeddingFunction:
    def __init__(self, client):
        self.client = client

    def __call__(self, input):
        if isinstance(input, str):
            inputs = [input]
        else:
            inputs = input

        embeddings = []
        for text in inputs:
            try:
                logger.info(f"Generating embedding for: {text[:50]}...")
                response = self.client.invoke_model(
                    modelId=EMBED_MODEL_ID,
                    body=json.dumps({"inputText": text})
                )
                result = json.loads(response["body"].read())
                embedding = result["embedding"]
                logger.info(f"Embedding generated: {len(embedding)} dimensions")
                embeddings.append(embedding)
            except Exception as e:
                logger.error(f"Embedding error: {e}")
                logger.error("Falling back to zero vector")
                # Fallback should match 1024 dimensions
                embeddings.append([0] * 1024)  # CHANGED from 384 to 1024

        return embeddings[0] if isinstance(input, str) else embeddings
# -------------------------------------------------
# ChromaDB Setup
# -------------------------------------------------
CHROMA_PATH = "/Users/a2251/Documents/Collections/aws-rag/backend/src/ingestion/chroma_db"
COLLECTION_NAME = "sales_data"

embedding_function = BedrockTitanEmbeddingFunction(bedrock)

try:
    chroma_client = PersistentClient(path=CHROMA_PATH)
    collection = chroma_client.get_collection(COLLECTION_NAME)
    logger.info(f"✓ Chroma collection loaded: {collection.count()} records")
except Exception as e:
    logger.error(f"✗ ChromaDB error: {e}")
    logger.info("Please ensure ChromaDB is properly set up with your data")
    # Create empty collection for fallback
    chroma_client = PersistentClient(path=CHROMA_PATH)
    collection = chroma_client.create_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_function
    )

# -------------------------------------------------
# Step 1: Enhanced Intent Detection with Tool Routing
# -------------------------------------------------
def detect_intent_and_route(query: str) -> Tuple[str, Dict]:
    prompt = f"""
Analyze the user's query and determine the best tool(s) to use. Choose from:
1. LOOKUP - For retrieving specific information from database
2. CALCULATE - For performing calculations (sum, average, percentage, etc.)
3. COMPARE - For comparing two or more items/metrics
4. FORECAST - For predicting future trends or values
5. RAG - For general Q&A based on document context

Also extract relevant parameters.

Query: {query}

Respond in JSON format only:
{{
    "intent": "TOOL_NAME",
    "parameters": {{
        "entity": "what to look up",
        "metric": "what metric to calculate",
        "timeframe": "if time-related",
        "comparison_targets": ["item1", "item2"]
    }}
}}
"""

    try:
        response = bedrock.invoke_model(
            modelId=INTENT_MODEL_ID,
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 300,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}]
            })
        )
        
        result = json.loads(response["body"].read())
        response_text = result["content"][0]["text"].strip()
        
        # Extract JSON from response
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            routing_info = json.loads(json_match.group())
            intent = routing_info.get("intent", "RAG")
            parameters = routing_info.get("parameters", {})
        else:
            # Fallback based on keywords
            intent = "RAG"
            parameters = {}
        
        logger.info(f"Intent: {intent}, Parameters: {parameters}")
        return intent, parameters
        
    except Exception as e:
        logger.error(f"Intent detection error: {e}")
        return "RAG", {}

# -------------------------------------------------
# Step 2: Enhanced Retrieval from ChromaDB
# -------------------------------------------------
def retrieve_from_chroma(query: str, k: int = 10) -> List[Dict]:
    """Retrieve relevant documents from ChromaDB with metadata"""
    try:
        logger.info(f"Attempting to retrieve with query: {query}")
        
        # Extract order ID from query using regex
        order_id_match = re.search(r'(REG\d+|order\s*id\s*[:=]?\s*(\d+))', query, re.IGNORECASE)
        order_id = None
        if order_id_match:
            order_id = order_id_match.group(1) if order_id_match.group(1) else order_id_match.group(2)
            logger.info(f"Extracted Order ID: {order_id}")
        
        # METHOD 1: If we have an order ID, try exact match first
        if order_id:
            all_docs = collection.get()
            
            exact_matches = []
            if all_docs and all_docs.get("documents"):
                for i, doc in enumerate(all_docs["documents"]):
                    metadata = all_docs["metadatas"][i] if all_docs["metadatas"] else {}
                    doc_lower = doc.lower()
                    order_id_lower = order_id.lower()
                    
                    # Exact string match for order ID
                    if order_id_lower in doc_lower:
                        exact_matches.append({
                            "content": doc,
                            "metadata": metadata,
                            "similarity": 1.0,  # Highest similarity for exact match
                            "match_type": "exact"
                        })
            
            if exact_matches:
                logger.info(f"Found {len(exact_matches)} exact matches for order ID {order_id}")
                return exact_matches
        
        # METHOD 2: Semantic search as fallback
        query_embedding = embedding_function(query)
        
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=k,
            include=["documents", "metadatas", "distances"]
        )
        
        documents = []
        if results and results.get("documents"):
            for i, doc in enumerate(results["documents"][0]):
                metadata = results["metadatas"][0][i] if results["metadatas"] else {}
                distance = results["distances"][0][i] if results["distances"] else 0
                
                # Boost similarity if order ID is mentioned (even if not exact)
                similarity = 1.0 / (1.0 + distance)
                
                # Check if this document has ANY order ID
                doc_lower = doc.lower()
                if "reg" in doc_lower or "order" in doc_lower:
                    # Boost documents that contain order-related info
                    similarity *= 1.2
                
                documents.append({
                    "content": doc,
                    "metadata": metadata,
                    "similarity": similarity,
                    "match_type": "semantic"
                })
        
        # Sort by similarity
        documents.sort(key=lambda x: x["similarity"], reverse=True)
        
        logger.info(f"Retrieved {len(documents)} documents")
        return documents[:k]
        
    except Exception as e:
        logger.error(f"ChromaDB retrieval error: {e}")
        return []       

# -------------------------------------------------
# Step 3: Tool Implementations
# -------------------------------------------------
class ToolKit:
    def __init__(self, bedrock_client):
        self.bedrock = bedrock_client
    
    # -------------------------------------------------
    # LOOKUP Tool
    # -------------------------------------------------
    def lookup_tool(self, query: str, parameters: Dict) -> Dict:
        """Look up specific information in the database"""
        documents = retrieve_from_chroma(query, k=8)
        
        if not documents:
            return {
                "tool": "LOOKUP",
                "result": "No relevant data found",
                "explanation": "The database doesn't contain information matching your query."
            }
        
        # Format context for LLM
        context = "\n---\n".join([f"[{i+1}] Similarity: {doc['similarity']:.2f}\n{doc['content']}" 
                                 for i, doc in enumerate(documents)])
        
        prompt = f"""You are a precise data lookup assistant. Use the retrieved documents to answer the query.

RETRIEVED DOCUMENTS:
{context}

QUERY: {query}

Instructions:
1. Extract the exact information asked for
2. If information is not found in the documents, say "Data not found in the available records"
3. If you find the information, present it clearly
4. Mention which document(s) contain the information
5. should not add instrcution details in response 
6. give short and meaningfull response 
7. Be direct and concise

Answer:"""
        
        try:
            response = self.bedrock.invoke_model(
                modelId=ANSWER_MODEL_ID,
                body=json.dumps({
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 500,
                    "temperature": 0.1,
                    "messages": [{"role": "user", "content": prompt}]
                })
            )
            
            result = json.loads(response["body"].read())
            answer = result["content"][0]["text"].strip()
            
            return {
                "tool": "LOOKUP",
                "result": answer,
                "explanation": f"Looked up information based on query: {query}",
                "documents_used": len(documents)
            }
            
        except Exception as e:
            logger.error(f"Lookup tool error: {e}")
            return {
                "tool": "LOOKUP",
                "result": "Error processing lookup request",
                "explanation": f"Technical error: {str(e)}"
            }
    
    # -------------------------------------------------
    # CALCULATE Tool
    # -------------------------------------------------
    def calculate_tool(self, query: str, parameters: Dict) -> Dict:
        """Perform calculations on retrieved data"""
        documents = retrieve_from_chroma(query, k=15)
        
        if not documents:
            return {
                "tool": "CALCULATE",
                "result": "No data available for calculation",
                "explanation": "Need data to perform calculations."
            }
        
        # Extract numerical data from documents
        context = "\n---\n".join([doc['content'] for doc in documents])
        
        prompt = f"""You are a calculation assistant. Analyze the data and perform calculations as requested.

AVAILABLE DATA:
{context}

QUERY: {query}

Instructions:
1. Extract all relevant numerical values from the data
2. Perform the requested calculation (sum, average, percentage, etc.)
3. Show your work step by step
4. Provide the final result clearly
5. If data is insufficient, explain what's missing

Perform the calculation:"""
        
        try:
            response = self.bedrock.invoke_model(
                modelId=ANSWER_MODEL_ID,
                body=json.dumps({
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 500,
                    "temperature": 0.1,
                    "messages": [{"role": "user", "content": prompt}]
                })
            )
            
            result = json.loads(response["body"].read())
            answer = result["content"][0]["text"].strip()
            
            return {
                "tool": "CALCULATE",
                "result": answer,
                "explanation": f"Performed calculation based on {len(documents)} data points",
                "data_points": len(documents)
            }
            
        except Exception as e:
            logger.error(f"Calculate tool error: {e}")
            return {
                "tool": "CALCULATE",
                "result": "Error performing calculation",
                "explanation": f"Technical error: {str(e)}"
            }
    
    # -------------------------------------------------
    # COMPARE Tool
    # -------------------------------------------------
    def compare_tool(self, query: str, parameters: Dict) -> Dict:
        """Compare different items or metrics"""
        documents = retrieve_from_chroma(query, k=12)
        
        if not documents:
            return {
                "tool": "COMPARE",
                "result": "No data available for comparison",
                "explanation": "Need data to perform comparison."
            }
        
        context = "\n---\n".join([doc['content'] for doc in documents])
        
        prompt = f"""You are a comparison assistant. Compare items based on the available data.

AVAILABLE DATA:
{context}

QUERY: {query}

Instructions:
1. Identify the items to compare
2. Extract relevant metrics for each item
3. Create a clear comparison (pros/cons, differences, similarities)
4. Highlight key differences
5. Provide recommendations if appropriate

Perform the comparison:"""
        
        try:
            response = self.bedrock.invoke_model(
                modelId=ANSWER_MODEL_ID,
                body=json.dumps({
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 600,
                    "temperature": 0.1,
                    "messages": [{"role": "user", "content": prompt}]
                })
            )
            
            result = json.loads(response["body"].read())
            answer = result["content"][0]["text"].strip()
            
            return {
                "tool": "COMPARE",
                "result": answer,
                "explanation": f"Compared items based on {len(documents)} data points",
                "data_points": len(documents)
            }
            
        except Exception as e:
            logger.error(f"Compare tool error: {e}")
            return {
                "tool": "COMPARE",
                "result": "Error performing comparison",
                "explanation": f"Technical error: {str(e)}"
            }
    
    # -------------------------------------------------
    # FORECAST Tool
    # -------------------------------------------------
    def forecast_tool(self, query: str, parameters: Dict) -> Dict:
        """Make forecasts based on historical data"""
        documents = retrieve_from_chroma(query, k=20)
        
        if not documents:
            return {
                "tool": "FORECAST",
                "result": "No historical data available for forecasting",
                "explanation": "Need historical data to make forecasts."
            }
        
        context = "\n---\n".join([doc['content'] for doc in documents])
        
        prompt = f"""You are a forecasting assistant. Analyze historical data and make predictions.

HISTORICAL DATA:
{context}

QUERY: {query}

Instructions:
1. Analyze trends in the historical data
2. Identify patterns and growth rates
3. Make reasonable forecasts based on the trends
4. State assumptions clearly
5. Provide confidence level for your forecasts

Provide forecast:"""
        
        try:
            response = self.bedrock.invoke_model(
                modelId=ANSWER_MODEL_ID,
                body=json.dumps({
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 600,
                    "temperature": 0.2,
                    "messages": [{"role": "user", "content": prompt}]
                })
            )
            
            result = json.loads(response["body"].read())
            answer = result["content"][0]["text"].strip()
            
            return {
                "tool": "FORECAST",
                "result": answer,
                "explanation": f"Made forecast based on {len(documents)} historical data points",
                "data_points": len(documents)
            }
            
        except Exception as e:
            logger.error(f"Forecast tool error: {e}")
            return {
                "tool": "FORECAST",
                "result": "Error creating forecast",
                "explanation": f"Technical error: {str(e)}"
            }
    
    # -------------------------------------------------
    # RAG Tool (General Q&A)
    # -------------------------------------------------
    def rag_tool(self, query: str, parameters: Dict) -> Dict:
        """General Q&A using retrieved documents"""
        documents = retrieve_from_chroma(query, k=5)
        
        if not documents:
            return {
                "tool": "RAG",
                "result": "No relevant information found in the database.",
                "explanation": "The query doesn't match any available documents."
            }
        
        # Use only high-quality documents (similarity > 0.7)
        high_quality_docs = [doc for doc in documents if doc['similarity'] > 0.7]
        if not high_quality_docs:
            high_quality_docs = documents[:3]  # Fallback to top 3
        
        context = "\n---\n".join([doc['content'] for doc in high_quality_docs])
        
        prompt = f"""You are a helpful assistant. Answer the question based on the provided context.

CONTEXT:
{context}

QUESTION: {query}

Instructions:
1. Answer based ONLY on the provided context
2. If the answer is not in the context, say "I don't have enough information to answer this question based on the available data."
3. Be concise and accurate
4. Cite relevant parts of the context when possible

Answer:"""
        
        try:
            response = self.bedrock.invoke_model(
                modelId=ANSWER_MODEL_ID,
                body=json.loads({
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 400,
                    "temperature": 0.1,
                    "messages": [{"role": "user", "content": prompt}]
                })
            )
            
            result = json.loads(response["body"].read())
            answer = result["content"][0]["text"].strip()
            
            return {
                "tool": "RAG",
                "result": answer,
                "explanation": f"Answered based on {len(high_quality_docs)} relevant documents",
                "documents_used": len(high_quality_docs)
            }
            
        except Exception as e:
            logger.error(f"RAG tool error: {e}")
            return {
                "tool": "RAG",
                "result": "Error processing your question",
                "explanation": f"Technical error: {str(e)}"
            }

# -------------------------------------------------
# Initialize Toolkit
# -------------------------------------------------
toolkit = ToolKit(bedrock)

# -------------------------------------------------
# Router Function
# -------------------------------------------------
def route_to_tool(intent: str, query: str, parameters: Dict) -> Dict:
    """Route query to appropriate tool"""
    if intent == "LOOKUP":
        return toolkit.lookup_tool(query, parameters)
    elif intent == "CALCULATE":
        return toolkit.calculate_tool(query, parameters)
    elif intent == "COMPARE":
        return toolkit.compare_tool(query, parameters)
    elif intent == "FORECAST":
        return toolkit.forecast_tool(query, parameters)
    else:  # Default to RAG
        return toolkit.rag_tool(query, parameters)

# -------------------------------------------------
# Debug Endpoint to Check ChromaDB Contents
# -------------------------------------------------
@app.get("/debug/chroma")
async def debug_chroma():
    """Debug endpoint to check what's in ChromaDB"""
    try:
        # Get a sample of documents
        results = collection.peek(limit=10)
        
        sample_data = []
        if results and results.get("documents"):
            for i, doc in enumerate(results["documents"]):
                metadata = results["metadatas"][i] if results["metadatas"] else {}
                sample_data.append({
                    "id": results["ids"][i],
                    "document_preview": doc[:200] + "..." if len(doc) > 200 else doc,
                    "metadata": metadata
                })
        
        return {
            "collection_name": COLLECTION_NAME,
            "total_documents": collection.count(),
            "sample_data": sample_data,
            "status": "success"
        }
    except Exception as e:
        return {
            "error": str(e),
            "status": "error"
        }

# -------------------------------------------------
# Main API Endpoint - Support BOTH GET and POST
# -------------------------------------------------
@app.get("/ask")
async def ask_get(q: str = Query(..., description="The query to process")):
    """GET endpoint for agent queries (for frontend compatibility)"""
    try:
        query = q.strip()
        if not query:
            raise HTTPException(status_code=400, detail="Query parameter 'q' is required")
        
        logger.info(f"GET Processing query: {query}")
        
        # Step 1: Detect intent and route
        intent, parameters = detect_intent_and_route(query)
        
        # Step 2: Route to appropriate tool
        result = route_to_tool(intent, query, parameters)
        
        # Step 3: Return response (maintain same structure as before)
        return {
            "query": query,
            "intent": intent,
            "answer": result.get("result", "No answer generated"),
            "tool": result.get("tool", "unknown"),
            "explanation": result.get("explanation", "")
        }
        
    except Exception as e:
        logger.error(f"Error processing GET query: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


# Health Check Endpoint
# -------------------------------------------------
@app.get("/health")
async def health():
    """Health check endpoint"""
    try:
        # Check ChromaDB connection
        chroma_status = "connected" if collection.count() >= 0 else "disconnected"
        
        # Check Bedrock connection
        bedrock_status = "connected"
        try:
            bedrock.list_foundation_models()
        except:
            bedrock_status = "disconnected"
        
        return {
            "status": "healthy",
            "chromadb": chroma_status,
            "bedrock": bedrock_status,
            "collection_documents": collection.count(),
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "error": str(e)
        }

# -------------------------------------------------
# Startup Event
# -------------------------------------------------
@app.on_event("startup")
async def startup_event():
    """Initialize on startup"""
    logger.info("Agent starting up...")
    logger.info(f"ChromaDB collection: {COLLECTION_NAME}")
    logger.info(f"Documents in collection: {collection.count()}")
    
    if collection.count() == 0:
        logger.warning("⚠️ ChromaDB collection is empty! Please ensure data is loaded.")
        logger.info("Use the /debug/chroma endpoint to check collection status")
        

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
    
    
    
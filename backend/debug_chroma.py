# debug_chroma.py
import os
import chromadb
from chromadb import PersistentClient
from dotenv import load_dotenv
import json

load_dotenv()

CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./chroma_db")
CHROMA_COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "sales_data")

print("🔍 DEBUGGING CHROMADB")
print("=" * 60)

# Connect to ChromaDB
try:
    chroma_path = os.path.abspath(CHROMA_PERSIST_DIR)
    print(f"📁 ChromaDB path: {chroma_path}")
    print(f"📂 Directory exists: {os.path.exists(chroma_path)}")
    
    if os.path.exists(chroma_path):
        print(f"📂 Directory contents:")
        for item in os.listdir(chroma_path):
            print(f"   - {item}")
    
    chroma_client = PersistentClient(path=chroma_path)
    
    # List all collections
    collections = chroma_client.list_collections()
    print(f"\n📊 Collections in database: {[c.name for c in collections]}")
    
    # Get our collection
    if CHROMA_COLLECTION_NAME in [c.name for c in collections]:
        collection = chroma_client.get_collection(name=CHROMA_COLLECTION_NAME)
        count = collection.count()
        print(f"✅ Collection '{CHROMA_COLLECTION_NAME}' has {count} items")
        
        if count > 0:
            # Get sample data
            print(f"\n📋 Sample data (first 3 items):")
            sample = collection.peek(limit=3)
            
            for i in range(len(sample['ids'])):
                print(f"\nItem {i+1}:")
                print(f"  ID: {sample['ids'][i]}")
                print(f"  Text: {sample['documents'][i][:150]}...")
                print(f"  Metadata keys: {list(sample['metadatas'][i].keys())}")
                
                # Check if 'customer_name' or 'Alice' exists
                metadata = sample['metadatas'][i]
                if 'customer_name' in metadata:
                    print(f"  customer_name: {metadata['customer_name']}")
                elif 'customer' in metadata:
                    print(f"  customer: {metadata['customer']}")
                
                # Search for Alice in text
                text = sample['documents'][i].lower()
                if 'alice' in text:
                    print(f"  ⭐ FOUND 'alice' in text!")
                    
        else:
            print("\n❌ COLLECTION IS EMPTY! You need to load data.")
            print("\nTo load data, run:")
            print("python load_data.py")
            
    else:
        print(f"\n❌ Collection '{CHROMA_COLLECTION_NAME}' does not exist!")
        
except Exception as e:
    print(f"\n❌ Error: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 60)
print("🔧 NEXT STEPS:")
print("1. If collection is empty, run: python load_data.py")
print("2. If data exists but no 'Alice', your Excel files don't have Alice")
print("3. Test with: python test_queries.py")


# CHROMA_PATH = "/Users/a2251/Documents/Collections/aws-rag/backend/src/ingestion/chroma_db" 
# COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "sales_data") 
# chroma = PersistentClient(path=CHROMA_PATH) 
# collection = chroma.get_or_create_collection(COLLECTION_NAME)
# logger.info(f"Chroma collection loaded: {collection.count()} records")
import boto3
import json
import os
from dotenv import load_dotenv

load_dotenv()

bedrock = boto3.client(
    service_name="bedrock",
    region_name="us-east-1",
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY")
)

def list_available_models():
    """List all available foundation models"""
    print("🔍 Checking available Bedrock models...")
    
    try:
        response = bedrock.list_foundation_models()
        models = response.get("modelSummaries", [])
        
        print(f"📊 Found {len(models)} models:")
        
        # Group by provider
        by_provider = {}
        for model in models:
            provider = model.get("providerName", "Unknown")
            model_id = model.get("modelId", "Unknown")
            model_name = model.get("modelName", "Unknown")
            
            if provider not in by_provider:
                by_provider[provider] = []
            by_provider[provider].append(f"{model_name} ({model_id})")
        
        # Print available models
        for provider, model_list in by_provider.items():
            print(f"\n📦 {provider}:")
            for model in model_list[:5]:  # Show first 5
                print(f"  • {model}")
        
        # Show models that don't require access
        print("\n✅ Models that typically don't require access request:")
        no_access_needed = [
            "amazon.titan-text-express",
            "amazon.titan-text-premier", 
            "amazon.titan-embed",
            "cohere.command-text",
            "ai21.j2"
        ]
        
        for model in models:
            model_id = model.get("modelId", "").lower()
            if any(m in model_id for m in no_access_needed):
                print(f"  • {model.get('modelId')}")
        
    except Exception as e:
        print(f"❌ Error: {e}")

def test_model_access(model_arn):
    """Test if you have access to a specific model"""
    print(f"\n🧪 Testing access to: {model_arn}")
    
    bedrock_runtime = boto3.client(
        service_name="bedrock-runtime",
        region_name="us-east-1",
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY")
    )
    
    try:
        # Simple test payload
        if "titan-text" in model_arn.lower():
            payload = {
                "inputText": "Test",
                "textGenerationConfig": {
                    "maxTokenCount": 5,
                    "temperature": 0.1
                }
            }
        elif "llama" in model_arn.lower():
            payload = {
                "prompt": "Test",
                "max_gen_len": 5,
                "temperature": 0.1
            }
        else:
            payload = {"prompt": "Test"}
        
        response = bedrock_runtime.invoke_model(
            modelId=model_arn,
            body=json.dumps(payload),
            contentType="application/json",
            accept="application/json"
        )
        
        print(f"✅ ACCESS GRANTED to {model_arn.split('/')[-1]}")
        return True
        
    except Exception as e:
        print(f"❌ NO ACCESS to {model_arn.split('/')[-1]}: {str(e)[:100]}")
        return False

if __name__ == "__main__":
    list_available_models()
    
    # Test common models
    models_to_test = [
        "arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-text-express-v1",
        "arn:aws:bedrock:us-east-1::foundation-model/meta.llama3-1-70b-instruct-v1:0",
        "arn:aws:bedrock:us-east-1::foundation-model/cohere.command-text-v14",
        "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-haiku-20240307-v1:0"
    ]
    
    print("\n" + "="*60)
    print("TESTING MODEL ACCESS")
    print("="*60)
    
    accessible_models = []
    for model in models_to_test:
        if test_model_access(model):
            accessible_models.append(model)
    
    print(f"\n🎯 You have access to {len(accessible_models)} models")
    if accessible_models:
        print("Use one of these in your .env file:")
        for model in accessible_models:
            print(f"  • {model}")
# test_models.py
import boto3
import json
from dotenv import load_dotenv
import os

load_dotenv()

bedrock = boto3.client("bedrock", region_name=os.getenv("AWS_REGION", "us-east-1"))

# List foundation models
response = bedrock.list_foundation_models(
    byProvider="Amazon",
    byOutputModality="EMBEDDING"
)

print("Available Amazon embedding models:")
for model in response['modelSummaries']:
    print(f"  - {model['modelId']}")

# Also check Anthropic models for completeness
print("\nAvailable Claude models:")
response = bedrock.list_foundation_models(
    byProvider="Anthropic"
)
for model in response['modelSummaries']:
    print(f"  - {model['modelId']}")
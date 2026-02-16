import os
import boto3
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

# AWS S3 configuration
S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME")

s3_client = boto3.client(
    "s3",
    region_name=os.getenv("AWS_REGION"),
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY")
)

def download_and_load_excel(file_key):
    local_path = f"/tmp/{os.path.basename(file_key)}"

    try:
        s3_client.download_file(S3_BUCKET_NAME, file_key, local_path)
        df = pd.read_excel(local_path)
        return df
    except Exception as e:
        print(f"❌ Error loading file: {file_key}, Error: {e}")
        return None

def load_all_sales_data():
    excel_files = [
        "sales-index/Product-sales-date/Sales_2023.xlsx",
        "sales-index/Product-sales-date/Sales_2024.xlsx",
        "sales-index/Product-sales-date/Sales_2025.xlsx"
    ]

    dataframes = {}
    for file in excel_files:
        print(f"📥 Downloading and loading: {file}")
        df = download_and_load_excel(file)
        if df is not None:
            dataframes[file] = df

    return dataframes

if __name__ == "__main__":
    dfs = load_all_sales_data()

    for file_name, df in dfs.items():
        print("\n📊 File:", file_name)
        print(df.head())
        print("Rows:", len(df))

    if dfs:
        final_df = pd.concat(dfs.values(), ignore_index=True)
        print("\n🔹 Total Combined Data Rows:", len(final_df))

import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)


class Settings:
    azure_openai_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
    azure_openai_api_key = os.getenv("AZURE_OPENAI_API_KEY", "")
    azure_openai_deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "")
    azure_openai_api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview")
    mongodb_uri = os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017")
    mongodb_db = os.getenv("MONGODB_DB", "careerpilot_ai")
    github_api_token = os.getenv("GITHUB_API_TOKEN", "")
    aws_region = os.getenv("AWS_REGION", "")
    bedrock_model_id = os.getenv("BEDROCK_MODEL_ID", "")
    weaviate_url = os.getenv("WEAVIATE_URL", "")
    weaviate_api_key = os.getenv("WEAVIATE_API_KEY", "")
    cognito_user_pool_id = os.getenv("COGNITO_USER_POOL_ID", "")
    cognito_client_id = os.getenv("COGNITO_CLIENT_ID", "")


settings = Settings()

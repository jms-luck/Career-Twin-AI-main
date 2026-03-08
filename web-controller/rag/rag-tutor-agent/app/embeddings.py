import os

from dotenv import load_dotenv
from langchain_openai import AzureOpenAIEmbeddings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))


def _normalize_azure_endpoint(endpoint: str | None) -> str | None:
	if not endpoint:
		return endpoint

	normalized = endpoint.strip().rstrip("/")
	lower_normalized = normalized.lower()

	for suffix in ("/openai/v1", "/openai", "/v1"):
		if lower_normalized.endswith(suffix):
			normalized = normalized[: -len(suffix)]
			break

	return normalized


def get_embedding_model():
	api_key = os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("AZURE_OPENAI_KEY")

	embeddings = AzureOpenAIEmbeddings(
		azure_endpoint=_normalize_azure_endpoint(os.getenv("AZURE_OPENAI_ENDPOINT")),
		api_key=api_key,
		deployment=os.getenv("AZURE_EMBEDDING_DEPLOYMENT"),
		openai_api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-08-01-preview"),
	)
	return embeddings

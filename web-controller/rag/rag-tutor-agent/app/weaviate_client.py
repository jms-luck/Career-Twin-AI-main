import os

import weaviate
from dotenv import load_dotenv
from weaviate.classes.config import DataType, Property
from weaviate.classes.init import Auth

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
# Fallback when running from rag-tutor-agent without a local .env file.
load_dotenv(os.path.abspath(os.path.join(PROJECT_ROOT, "..", "..", ".env")))


def get_weaviate_client():
	weaviate_url = (os.getenv("WEAVIATE_URL") or "").strip()
	weaviate_api_key = (os.getenv("WEAVIATE_API_KEY") or "").strip()

	if not weaviate_url or not weaviate_api_key:
		raise RuntimeError(
			"Missing Weaviate configuration. Set WEAVIATE_URL and WEAVIATE_API_KEY in environment or .env."
		)

	if weaviate_url and not weaviate_url.startswith(("http://", "https://")):
		weaviate_url = f"https://{weaviate_url}"

	client = weaviate.connect_to_weaviate_cloud(
		cluster_url=weaviate_url,
		auth_credentials=Auth.api_key(weaviate_api_key),
	)

	if not client.is_ready():
		client.close()
		raise ConnectionError("Weaviate is not ready. Check WEAVIATE_URL and WEAVIATE_API_KEY.")

	if not client.collections.exists("DocumentChunk"):
		client.collections.create(
			name="DocumentChunk",
			properties=[Property(name="content", data_type=DataType.TEXT)],
		)

	if not client.collections.exists("SessionState"):
		client.collections.create(
			name="SessionState",
			properties=[
				Property(name="payload", data_type=DataType.TEXT),
				Property(name="updated_at", data_type=DataType.NUMBER),
			],
		)

	return client

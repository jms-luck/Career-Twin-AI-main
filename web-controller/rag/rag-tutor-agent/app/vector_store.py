import json
import time


def store_chunks(client, chunks, embedding_model):
	collection = client.collections.get("DocumentChunk")

	for chunk in chunks:
		vector = embedding_model.embed_query(chunk.page_content)
		collection.data.insert(
			properties={"content": chunk.page_content},
			vector=vector,
		)


def search_chunks(client, embedding_model, query):
	vector = embedding_model.embed_query(query)
	collection = client.collections.get("DocumentChunk")
	result = collection.query.near_vector(
		near_vector=vector,
		limit=4,
		return_properties=["content"],
	)
	return result


def store_session_state(client, embedding_model, state: dict):
	collection = client.collections.get("SessionState")
	payload = {
		"topics": state.get("topics", []),
		"current_index": state.get("current_index", -1),
		"context": state.get("context", ""),
		"current_topic": state.get("current_topic", ""),
		"last_lesson": state.get("last_lesson", ""),
	}

	payload_text = json.dumps(payload, ensure_ascii=False)
	vector_text = (
		"session state "
		+ payload.get("current_topic", "")
		+ " "
		+ " ".join(payload.get("topics", []))
	)

	vector = embedding_model.embed_query(vector_text.strip() or "session state")
	collection.data.insert(
		properties={
			"payload": payload_text,
			"updated_at": time.time(),
		},
		vector=vector,
	)


def load_latest_session_state(client):
	collection = client.collections.get("SessionState")
	result = collection.query.fetch_objects(
		limit=50,
		return_properties=["payload", "updated_at"],
	)

	objects = result.objects if hasattr(result, "objects") else []
	if not objects:
		return None

	latest_object = max(
		objects,
		key=lambda obj: float((obj.properties or {}).get("updated_at", 0) or 0),
	)

	payload_text = (latest_object.properties or {}).get("payload", "")
	if not payload_text:
		return None

	try:
		loaded = json.loads(payload_text)
	except Exception:
		return None

	if not isinstance(loaded, dict):
		return None

	return {
		"topics": loaded.get("topics", []),
		"current_index": loaded.get("current_index", -1),
		"context": loaded.get("context", ""),
		"current_topic": loaded.get("current_topic", ""),
		"last_lesson": loaded.get("last_lesson", ""),
	}

import os
import shutil
import subprocess
import urllib.error
import urllib.request

from dotenv import load_dotenv

BASE_DIR_EARLY = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT_EARLY = os.path.abspath(os.path.join(BASE_DIR_EARLY, ".."))
load_dotenv(os.path.join(PROJECT_ROOT_EARLY, ".env"))
# Fallback to web-controller/.env when rag-tutor-agent/.env does not include all keys.
load_dotenv(os.path.abspath(os.path.join(PROJECT_ROOT_EARLY, "..", "..", ".env")))

from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from langchain_core.documents import Document
from pydantic import BaseModel

try:
	from app.chunking import chunk_documents
	from app.attention_monitor import (
		consume_attention_alert,
		get_attention_monitor_status,
		start_attention_monitor,
		stop_attention_monitor,
	)
	from app.document_loader import load_document
	from app.embeddings import get_embedding_model
	from app.ocr_service import extract_text_with_azure_ocr
	from app.rag_pipeline import extract_topics_from_context, generate_answer, teach_topic
	from app.redis_store import create_session, update_session, get_session, list_sessions, delete_session
	from app.speech_service import speech_to_text_from_file, text_to_speech_wav_bytes
	from app.vector_store import load_latest_session_state, search_chunks, store_chunks, store_session_state
	from app.weaviate_client import get_weaviate_client
except ModuleNotFoundError:
	from chunking import chunk_documents
	from attention_monitor import (
		consume_attention_alert,
		get_attention_monitor_status,
		start_attention_monitor,
		stop_attention_monitor,
	)
	from document_loader import load_document
	from embeddings import get_embedding_model
	from ocr_service import extract_text_with_azure_ocr
	from rag_pipeline import extract_topics_from_context, generate_answer, teach_topic
	from redis_store import create_session, update_session, get_session, list_sessions, delete_session
	from speech_service import speech_to_text_from_file, text_to_speech_wav_bytes
	from vector_store import load_latest_session_state, search_chunks, store_chunks, store_session_state
	from weaviate_client import get_weaviate_client

app = FastAPI()


@app.on_event("shutdown")
async def _shutdown_attention_monitor():
	"""Ensure webcam worker is stopped when backend exits."""
	try:
		stop_attention_monitor()
	except Exception:
		pass

# ── Global exception handler for debugging ─────────────────────────────────
import traceback as _tb
from starlette.requests import Request as _Req
from starlette.responses import JSONResponse as _JR

@app.exception_handler(Exception)
async def _debug_exception_handler(request: _Req, exc: Exception):
    _tb.print_exc()
    return _JR(status_code=500, content={"detail": str(exc)})

app.add_middleware(
	CORSMiddleware,
	allow_origins=["*"],
	allow_methods=["*"],
	allow_headers=["*"],
)

# ── Auth routes ────────────────────────────────────────────────────────────
try:
	from app.auth import router as auth_router
except ModuleNotFoundError:
	from auth import router as auth_router
app.include_router(auth_router)

# ── Interview routes ───────────────────────────────────────────────────────
try:
	from app.interview import router as interview_router
except ModuleNotFoundError:
	from interview import router as interview_router
app.include_router(interview_router)

# ── Speaking evaluator imports ─────────────────────────────────────────────
import imageio_ffmpeg

try:
	from app.analysis.eye_contact import analyze_eye_contact
	from app.analysis.speech_analysis import analyze_speech
	from app.analysis.report_generator import generate_report as generate_speaking_report
except ModuleNotFoundError:
	from analysis.eye_contact import analyze_eye_contact
	from analysis.speech_analysis import analyze_speech
	from analysis.report_generator import generate_report as generate_speaking_report


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
UPLOADS_DIR = os.path.join(PROJECT_ROOT, "uploads")
LESSON_STATE = {
	"topics": [],
	"current_index": -1,
	"context": "",
	"current_topic": "",
	"last_lesson": "",
}

# Active Redis session id — set when a session is created or loaded
ACTIVE_SESSION_ID: str | None = None


def _save_session_state():
	"""Persist lesson state to Redis (primary) and Weaviate (fallback)."""
	global ACTIVE_SESSION_ID
	# Redis
	try:
		if ACTIVE_SESSION_ID:
			update_session(ACTIVE_SESSION_ID, state=LESSON_STATE)
		else:
			ACTIVE_SESSION_ID = create_session(LESSON_STATE)
	except Exception:
		pass
	# Weaviate fallback
	try:
		client = get_weaviate_client()
		try:
			embedding_model = get_embedding_model()
			store_session_state(client, embedding_model, LESSON_STATE)
		finally:
			client.close()
	except Exception:
		pass


def _get_topic_chunks(topic: str) -> list[str] | None:
	"""Retrieve topic-specific chunks from Weaviate vector search."""
	try:
		client = get_weaviate_client()
		try:
			embedding_model = get_embedding_model()
			result = search_chunks(client, embedding_model, topic)
			chunks = [obj.properties["content"] for obj in result.objects if obj.properties.get("content")]
			return chunks if chunks else None
		finally:
			client.close()
	except Exception:
		return None


def _save_messages(messages: list):
	"""Persist chat messages to the active Redis session."""
	global ACTIVE_SESSION_ID
	try:
		if ACTIVE_SESSION_ID:
			update_session(ACTIVE_SESSION_ID, messages=messages)
	except Exception:
		pass


# NOTE: No auto-restore on startup — sessions are loaded on-demand via /sessions/<id>/load


@app.get("/")
async def home():
	index_file = os.path.join(PROJECT_ROOT, "frontend", "index.html")
	return FileResponse(index_file)


@app.get("/.well-known/appspecific/com.chrome.devtools.json")
async def chrome_devtools_probe():
	return Response(status_code=204)


@app.get("/favicon.ico")
async def favicon():
	return Response(status_code=204)


@app.get("/api/tts-token")
async def tts_token():
	"""Issue Azure Speech token for frontend TTS when Vite proxy is unavailable."""
	key = (
		os.getenv("VITE_AZURE_TTS_KEY")
		or os.getenv("AZURE_SPEECH_KEY")
		or os.getenv("AZURE_TTS_KEY")
		or ""
	).strip()
	region = (
		os.getenv("VITE_AZURE_TTS_REGION")
		or os.getenv("AZURE_SPEECH_REGION")
		or os.getenv("AZURE_TTS_REGION")
		or "eastus"
	).strip()

	if not key:
		return JSONResponse(
			status_code=500,
			content={"error": "Azure TTS key is missing. Set VITE_AZURE_TTS_KEY or AZURE_SPEECH_KEY."},
		)

	token_url = f"https://{region}.api.cognitive.microsoft.com/sts/v1.0/issueToken"
	req = urllib.request.Request(
		token_url,
		data=b"",
		headers={
			"Ocp-Apim-Subscription-Key": key,
			"Content-Type": "application/x-www-form-urlencoded",
		},
		method="POST",
	)

	try:
		with urllib.request.urlopen(req, timeout=15) as resp:
			token = resp.read().decode("utf-8")
		return {"token": token, "region": region}
	except urllib.error.HTTPError as exc:
		body = exc.read().decode("utf-8", errors="ignore")
		return JSONResponse(
			status_code=exc.code,
			content={"error": f"Azure token request failed ({exc.code})", "detail": body[:300]},
		)
	except Exception as exc:
		return JSONResponse(status_code=500, content={"error": f"TTS token generation failed: {exc}"})


class Question(BaseModel):
	question: str


class SpeechText(BaseModel):
	text: str


def rag_pipeline(question: str):
	client = get_weaviate_client()
	try:
		embedding_model = get_embedding_model()
		results = search_chunks(client, embedding_model, question)
		chunks = results.objects if hasattr(results, "objects") else []
		context = "\n\n".join([obj.properties.get("content", "") for obj in chunks])
		return generate_answer(context, question)
	finally:
		client.close()


@app.post("/upload")
async def upload(file: UploadFile):
	try:
		if not file.filename:
			return JSONResponse(
				status_code=400,
				content={"message": "Upload failed", "error": "No file selected."},
			)

		if not file.filename.lower().endswith(".pdf"):
			return JSONResponse(
				status_code=400,
				content={"message": "Upload failed", "error": "Only PDF files are supported."},
			)

		os.makedirs(UPLOADS_DIR, exist_ok=True)
		file_location = os.path.join(UPLOADS_DIR, file.filename)

		with open(file_location, "wb") as buffer:
			shutil.copyfileobj(file.file, buffer)

		try:
			documents = load_document(file_location)
			chunks = chunk_documents(documents)
			context_text = "\n\n".join([chunk.page_content for chunk in chunks])
			ocr_used = False
			index_warning = None

			if not context_text.strip():
				try:
					ocr_text = extract_text_with_azure_ocr(file_location)
					if ocr_text.strip():
						ocr_used = True
						documents = [Document(page_content=ocr_text, metadata={"source": file.filename, "method": "azure_ocr"})]
						chunks = chunk_documents(documents)
						context_text = "\n\n".join([chunk.page_content for chunk in chunks])
				except Exception:
					# OCR failed (auth error, invalid endpoint, etc.) - continue with fallback
					pass

			if not context_text.strip():
				context_text = "No extractable text found in the uploaded document. Teach introductory concepts and ask the student to upload a text-based PDF for deeper lessons."
			try:
				client = get_weaviate_client()
				try:
					embedding_model = get_embedding_model()
					store_chunks(client, chunks, embedding_model)
				finally:
					client.close()
			except Exception as weaviate_error:
				index_warning = f"Vector indexing skipped: {weaviate_error}"

			topics = extract_topics_from_context(context_text)
			LESSON_STATE["topics"] = topics
			LESSON_STATE["current_index"] = -1
			LESSON_STATE["context"] = context_text
			LESSON_STATE["current_topic"] = ""
			LESSON_STATE["last_lesson"] = ""
			_save_session_state()
		except Exception as index_error:
			return {
				"message": "File uploaded, but indexing failed",
				"indexed": False,
				"error": str(index_error),
			}

		return {
			"message": "File uploaded, indexed, and lecture topics prepared",
			"indexed": True,
			"topics": topics,
			"total_topics": len(topics),
			"ocr_used": ocr_used,
				"index_warning": index_warning,
		}
	except Exception as exc:
		return JSONResponse(
			status_code=500,
			content={"message": "Upload failed", "error": str(exc)},
		)


@app.post("/chat")
async def chat(data: Question):
	try:
		question = data.question
		answer = rag_pipeline(question)
		return {"response": answer}
	except Exception as exc:
		return JSONResponse(
			status_code=500,
			content={"message": "Chat failed", "error": str(exc)},
		)


@app.post("/lesson/start")
async def lesson_start():
	try:
		topics = LESSON_STATE.get("topics", [])
		context = LESSON_STATE.get("context", "")

		if not topics:
			return JSONResponse(
				status_code=400,
				content={
					"message": "No lesson plan available",
					"error": "Upload a document first to prepare lectures.",
				},
			)

		if not context.strip():
			context = "No extractable text found in the uploaded document. Teach the topic at a foundational level and suggest uploading a text-based PDF for detailed explanations."

		topic = topics[0]
		topic_chunks = _get_topic_chunks(topic)
		lesson = teach_topic(context, topic, 0, len(topics), previous_lesson="", topic_chunks=topic_chunks)
		LESSON_STATE["current_index"] = 0
		LESSON_STATE["current_topic"] = topic
		LESSON_STATE["last_lesson"] = lesson
		_save_session_state()
		attention_state = start_attention_monitor()

		return {
			"current_topic": topic,
			"topic_index": 0,
			"total_topics": len(topics),
			"lesson": lesson,
			"attention_monitor": attention_state,
		}
	except Exception as exc:
		return JSONResponse(
			status_code=500,
			content={"message": "Start lesson failed", "error": str(exc)},
		)


@app.get("/lesson/attention-status")
async def lesson_attention_status():
	"""Return monitor status and one pending distraction alert, if any."""
	try:
		status_info = get_attention_monitor_status()
		alert = consume_attention_alert()
		return {
			"running": status_info.get("running", False),
			"alert": alert,
		}
	except Exception as exc:
		return JSONResponse(
			status_code=500,
			content={"message": "Attention status failed", "error": str(exc)},
		)


@app.post("/lesson/attention-stop")
async def lesson_attention_stop():
	"""Stop webcam-based attention monitor."""
	try:
		return stop_attention_monitor()
	except Exception as exc:
		return JSONResponse(
			status_code=500,
			content={"message": "Attention stop failed", "error": str(exc)},
		)


@app.post("/lesson/next")
async def lesson_next_topic():
	try:
		topics = LESSON_STATE.get("topics", [])
		context = LESSON_STATE.get("context", "")
		current_index = LESSON_STATE.get("current_index", -1)

		if not topics:
			return JSONResponse(
				status_code=400,
				content={
					"message": "No lesson plan available",
					"error": "Upload a document first to generate topics.",
				},
			)

		if not context.strip():
			context = "No extractable text found in the uploaded document. Teach the topic at a foundational level and suggest uploading a text-based PDF for detailed explanations."

		next_index = current_index + 1
		if next_index >= len(topics):
			return JSONResponse(
				status_code=200,
				content={
					"message": "All topics completed",
					"current_topic": topics[-1],
					"lesson": "You have completed all generated topics. Upload a new document or ask a custom question.",
				},
			)

		topic = topics[next_index]
		prev_lesson = LESSON_STATE.get("last_lesson", "")
		topic_chunks = _get_topic_chunks(topic)
		lesson = teach_topic(context, topic, next_index, len(topics), previous_lesson=prev_lesson, topic_chunks=topic_chunks)
		LESSON_STATE["current_index"] = next_index
		LESSON_STATE["current_topic"] = topic
		LESSON_STATE["last_lesson"] = lesson
		_save_session_state()

		return {
			"current_topic": topic,
			"topic_index": next_index,
			"total_topics": len(topics),
			"lesson": lesson,
		}
	except Exception as exc:
		return JSONResponse(
			status_code=500,
			content={"message": "Next lesson failed", "error": str(exc)},
		)


# ── Session / history endpoints ───────────────────────────────────────────────

@app.get("/sessions")
async def sessions_list():
	"""Return a list of saved sessions (newest first)."""
	try:
		return {"sessions": list_sessions(limit=50)}
	except Exception as exc:
		return JSONResponse(status_code=500, content={"error": str(exc)})


@app.get("/sessions/{session_id}")
async def sessions_get(session_id: str):
	"""Fetch full detail of one session (state + messages)."""
	data = get_session(session_id)
	if not data:
		return JSONResponse(status_code=404, content={"error": "Session not found"})
	return data


@app.post("/sessions/{session_id}/load")
async def sessions_load(session_id: str):
	"""Restore a saved session as the active session."""
	global ACTIVE_SESSION_ID
	data = get_session(session_id)
	if not data:
		return JSONResponse(status_code=404, content={"error": "Session not found"})

	state = data.get("state", {})
	LESSON_STATE.update({
		"topics": state.get("topics", []),
		"current_index": state.get("current_index", -1),
		"context": state.get("context", ""),
		"current_topic": state.get("current_topic", ""),
		"last_lesson": state.get("last_lesson", ""),
	})
	ACTIVE_SESSION_ID = session_id

	return {
		"has_session": True,
		"id": session_id,
		"title": data.get("title", ""),
		"topics": state.get("topics", []),
		"current_index": state.get("current_index", -1),
		"current_topic": state.get("current_topic", ""),
		"total_topics": len(state.get("topics", [])),
		"lesson": state.get("last_lesson", ""),
		"messages": data.get("messages", []),
	}


@app.delete("/sessions/{session_id}")
async def sessions_delete(session_id: str):
	"""Delete a session from history."""
	delete_session(session_id)
	return {"deleted": True}


class SaveMessagesBody(BaseModel):
	messages: list


@app.post("/sessions/messages")
async def sessions_save_messages(body: SaveMessagesBody):
	"""Save current chat messages to the active Redis session."""
	_save_messages(body.messages)
	return {"saved": True, "session_id": ACTIVE_SESSION_ID}


@app.get("/session/load")
async def load_previous_session():
	"""Legacy endpoint — returns current in-memory state (no auto-restore)."""
	topics = LESSON_STATE.get("topics", [])
	current_index = LESSON_STATE.get("current_index", -1)
	last_lesson = LESSON_STATE.get("last_lesson", "")
	current_topic = LESSON_STATE.get("current_topic", "")

	has_session = bool(topics) and current_index >= 0 and bool(last_lesson)

	return {
		"has_session": has_session,
		"topics": topics,
		"current_index": current_index,
		"current_topic": current_topic,
		"total_topics": len(topics),
		"lesson": last_lesson,
	}


@app.post("/speech-to-text")
async def speech_to_text(file: UploadFile):
	try:
		if not file.filename:
			return JSONResponse(
				status_code=400,
				content={"message": "Speech-to-text failed", "error": "No audio file selected."},
			)

		os.makedirs(UPLOADS_DIR, exist_ok=True)
		file_location = os.path.join(UPLOADS_DIR, file.filename)

		with open(file_location, "wb") as buffer:
			shutil.copyfileobj(file.file, buffer)

		text = speech_to_text_from_file(file_location)
		return {"text": text}
	except Exception as exc:
		return JSONResponse(
			status_code=500,
			content={"message": "Speech-to-text failed", "error": str(exc)},
		)


@app.post("/text-to-speech")
async def text_to_speech(data: SpeechText):
	try:
		audio_bytes = text_to_speech_wav_bytes(data.text)
		return Response(content=audio_bytes, media_type="audio/wav")
	except Exception as exc:
		return JSONResponse(
			status_code=500,
			content={"message": "Text-to-speech failed", "error": str(exc)},
		)


# ── Speaking Evaluator ─────────────────────────────────────────────────────
SPEAKING_UPLOADS = os.path.join(PROJECT_ROOT, "speaking_uploads")


@app.post("/speaking-evaluator/upload")
async def speaking_evaluator_upload(
	video: UploadFile = File(...),
	audio: UploadFile = File(...),
):
	os.makedirs(SPEAKING_UPLOADS, exist_ok=True)
	video_path = os.path.join(SPEAKING_UPLOADS, video.filename or "video.webm")
	audio_path = os.path.join(SPEAKING_UPLOADS, audio.filename or "audio.webm")
	wav_path = os.path.join(SPEAKING_UPLOADS, "converted_audio.wav")

	try:
		# Save uploaded files
		with open(video_path, "wb") as vf:
			shutil.copyfileobj(video.file, vf)
		with open(audio_path, "wb") as af:
			shutil.copyfileobj(audio.file, af)

		# Convert webm audio to wav using ffmpeg directly (avoids pydub ffprobe issues)
		ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
		subprocess.run(
			[ffmpeg_exe, "-y", "-i", audio_path, "-vn", "-acodec", "pcm_s16le",
			 "-ar", "16000", "-ac", "1", wav_path],
			check=True, capture_output=True,
		)

		# Transcription via Azure Speech SDK (continuous recognition)
		transcript = ""
		try:
			try:
				from app.speech_service import speech_to_text_continuous_from_file
			except ModuleNotFoundError:
				from speech_service import speech_to_text_continuous_from_file
			transcript = speech_to_text_continuous_from_file(wav_path)
		except Exception as e:
			print(f"Azure Speech recognition warning: {e}")

		# Analysis
		eye_data = analyze_eye_contact(video_path)
		speech_data = analyze_speech(wav_path, provided_transcript=transcript)

		report = generate_speaking_report(eye_data, speech_data)
		return {"report": report}

	except Exception as e:
		return JSONResponse(
			status_code=500,
			content={"detail": f"Failed to process files: {e}"},
		)
	finally:
		# Cleanup temp files
		for p in [video_path, audio_path, wav_path]:
			if os.path.exists(p):
				try:
					os.remove(p)
				except OSError:
					pass


if __name__ == "__main__":
	import uvicorn

	uvicorn.run("main:app", host="127.0.0.1", port=8001, reload=True)

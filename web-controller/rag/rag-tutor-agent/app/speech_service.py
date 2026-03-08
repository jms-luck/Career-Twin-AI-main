import os
import logging
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

log = logging.getLogger(__name__)


# ── OpenAI Whisper (primary STT) ────────────────────────────────────────────

def _whisper_transcribe(audio_file_path: str) -> str:
    """Transcribe using OpenAI Whisper API — same engine ChatGPT uses."""
    from openai import OpenAI

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    with open(audio_file_path, "rb") as f:
        result = client.audio.transcriptions.create(
            model="whisper-1",
            file=f,
            language="en",
            response_format="verbose_json",
            timestamp_granularities=["segment"],
            prompt=(
                "Transcribe the following speech accurately, "
                "preserving filler words such as um, uh, like, "
                "you know, so, actually, basically, literally."
            ),
        )
    # verbose_json returns an object with .text and .segments
    return result.text.strip()


def _load_speech_sdk():
    try:
        import azure.cognitiveservices.speech as speechsdk
        return speechsdk
    except ImportError as exc:
        raise RuntimeError(
            "Azure Speech SDK is not installed. Install 'azure-cognitiveservices-speech'."
        ) from exc


def _speech_config():
    speech_key = os.getenv("AZURE_SPEECH_KEY")
    speech_region = os.getenv("AZURE_SPEECH_REGION")

    if not speech_key or not speech_region:
        raise RuntimeError(
            "AZURE_SPEECH_KEY and AZURE_SPEECH_REGION must be set in .env"
        )

    speechsdk = _load_speech_sdk()
    config = speechsdk.SpeechConfig(subscription=speech_key, region=speech_region)
    config.speech_synthesis_voice_name = os.getenv(
        "AZURE_SPEECH_VOICE", "en-US-AriaNeural"
    )
    return speechsdk, config


def speech_to_text_from_file(audio_file_path: str) -> str:
    # ── Prefer Whisper for accuracy ──
    if os.getenv("OPENAI_API_KEY"):
        try:
            return _whisper_transcribe(audio_file_path)
        except Exception as exc:
            log.warning("Whisper STT failed, falling back to Azure: %s", exc)

    # ── Fallback: Azure Speech SDK single recognition ──
    speechsdk, config = _speech_config()
    audio_config = speechsdk.audio.AudioConfig(filename=audio_file_path)
    recognizer = speechsdk.SpeechRecognizer(speech_config=config, audio_config=audio_config)
    result = recognizer.recognize_once_async().get()

    if result.reason == speechsdk.ResultReason.RecognizedSpeech:
        return result.text

    if result.reason == speechsdk.ResultReason.NoMatch:
        raise RuntimeError("No speech recognized from the provided audio.")

    details = result.cancellation_details
    raise RuntimeError(
        f"Speech recognition canceled: {details.reason}. {details.error_details}"
    )


def speech_to_text_continuous_from_file(audio_file_path: str) -> str:
    """Transcribe full-length audio. Whisper primary, Azure SDK fallback."""
    # ── Prefer Whisper — handles any length up to 25 MB ──
    if os.getenv("OPENAI_API_KEY"):
        try:
            return _whisper_transcribe(audio_file_path)
        except Exception as exc:
            log.warning("Whisper STT failed, falling back to Azure continuous: %s", exc)

    # ── Fallback: Azure Speech SDK continuous recognition ──
    import threading

    speechsdk, config = _speech_config()
    config.set_property(
        speechsdk.PropertyId.SpeechServiceConnection_EndSilenceTimeoutMs, "3000"
    )
    audio_config = speechsdk.audio.AudioConfig(filename=audio_file_path)
    recognizer = speechsdk.SpeechRecognizer(speech_config=config, audio_config=audio_config)

    results: list[str] = []
    done = threading.Event()

    def on_recognized(evt):
        if evt.result.reason == speechsdk.ResultReason.RecognizedSpeech and evt.result.text:
            results.append(evt.result.text)

    def on_session_stopped(evt):
        done.set()

    def on_canceled(evt):
        done.set()

    recognizer.recognized.connect(on_recognized)
    recognizer.session_stopped.connect(on_session_stopped)
    recognizer.canceled.connect(on_canceled)

    recognizer.start_continuous_recognition_async().get()
    done.wait(timeout=300)
    recognizer.stop_continuous_recognition_async().get()

    return " ".join(results)


def text_to_speech_wav_bytes(text: str) -> bytes:
    speechsdk, config = _speech_config()

    if not text.strip():
        raise RuntimeError("Text for synthesis cannot be empty.")

    synthesizer = speechsdk.SpeechSynthesizer(
        speech_config=config,
        audio_config=None,
    )

    result = synthesizer.speak_text_async(text).get()

    if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
        details = result.cancellation_details
        raise RuntimeError(
            f"Speech synthesis failed: {details.reason}. {details.error_details}"
        )

    audio_data = result.audio_data
    if not audio_data:
        raise RuntimeError("Speech synthesis returned empty audio data.")

    return bytes(audio_data)

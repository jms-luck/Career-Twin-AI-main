import os
import subprocess

import librosa
import numpy as np

# Get the ffmpeg path from imageio-ffmpeg
try:
    import imageio_ffmpeg
    _FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
except ImportError:
    _FFMPEG_EXE = "ffmpeg"

# Filler words to detect
FILLER_WORDS = ["um", "uh", "like", "you know", "so", "actually", "basically", "literally"]


def _azure_transcribe(wav_path: str) -> str:
    """Transcribe audio using Azure Speech SDK continuous recognition."""
    try:
        from app.speech_service import speech_to_text_continuous_from_file
    except ModuleNotFoundError:
        from speech_service import speech_to_text_continuous_from_file
    return speech_to_text_continuous_from_file(wav_path)


def _count_fillers(text: str) -> tuple[int, dict]:
    """Count filler words and return total + per-word breakdown."""
    lower = text.lower()
    detail: dict[str, int] = {}
    total = 0
    for fw in FILLER_WORDS:
        if " " in fw:
            count = lower.count(fw)
        else:
            count = lower.split().count(fw)
        if count > 0:
            detail[fw] = count
            total += count
    return total, detail


def analyze_speech(audio_path: str, provided_transcript: str | None = None) -> dict:
    temp_audio = os.path.join(os.path.dirname(audio_path), "temp_analysis.wav")

    # Convert input to WAV using ffmpeg directly
    try:
        subprocess.run(
            [_FFMPEG_EXE, "-y", "-i", audio_path, "-vn", "-acodec", "pcm_s16le",
             "-ar", "16000", "-ac", "1", temp_audio],
            check=True, capture_output=True,
        )
    except Exception as e:
        return {
            "error": f"Audio conversion failed: {str(e)}",
            "transcript": "",
            "filler_count": 0,
            "fillers_detail": {},
            "words_per_minute": 0,
            "duration_sec": 0,
        }

    # Use provided transcript or perform STT via Azure
    if provided_transcript:
        text = provided_transcript.strip()
    else:
        try:
            text = _azure_transcribe(temp_audio)
        except Exception as e:
            text = f"[Transcription Error: {str(e)}]"

    # Filler words count with detail
    filler_count, fillers_detail = _count_fillers(text)
    words = text.split()

    # Duration & Words per Minute
    try:
        y, sr_val = librosa.load(temp_audio, sr=None)
        if y.size == 0 or not np.any(y):
            raise ValueError("Empty audio signal detected.")
        duration = librosa.get_duration(y=y, sr=sr_val)
    except Exception as e:
        if os.path.exists(temp_audio):
            os.remove(temp_audio)
        return {
            "error": f"Audio processing error: {str(e)}",
            "transcript": text,
            "filler_count": filler_count,
            "fillers_detail": fillers_detail,
            "words_per_minute": 0,
            "duration_sec": 0,
        }

    if os.path.exists(temp_audio):
        os.remove(temp_audio)

    wpm = round((len(words) / duration) * 60, 2) if duration > 0 else 0

    return {
        "transcript": text,
        "filler_count": filler_count,
        "fillers_detail": fillers_detail,
        "words_per_minute": wpm,
        "duration_sec": round(duration, 2),
    }

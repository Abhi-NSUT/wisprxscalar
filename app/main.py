"""Parchi: voice-first OPD registration + triage. FastAPI entry point."""
import logging
import threading

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import config, stt

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

app = FastAPI(title="Parchi", description="Bolo, aur OPD parchi lo")

config.DATA_DIR.mkdir(parents=True, exist_ok=True)

MAX_AUDIO_BYTES = 10 * 1024 * 1024


@app.get("/api/health")
def health() -> dict:
    s = stt.status()
    return {
        "status": "ok",
        "llm_enabled": config.llm_enabled(),
        "whisper_model": config.WHISPER_MODEL,
        "stt_status": s["status"],
        "stt_error": s["error"],
        "hospital": config.HOSPITAL_NAME,
    }


@app.post("/api/warmup")
def warmup() -> dict:
    """Start loading the speech model in the background (still lazy: nothing loads at boot)."""
    if stt.status()["status"] in ("not_loaded", "error"):
        threading.Thread(target=_safe_load, daemon=True).start()
    return stt.status()


def _safe_load() -> None:
    try:
        stt.get_pipeline()
    except Exception:
        logging.getLogger("parchi").exception("Speech model failed to load")


@app.post("/api/stt")
async def speech_to_text(audio: UploadFile = File(...), language: str = Form("")) -> dict:
    """Debug endpoint: audio in -> transcript, detected language, word confidences."""
    data = await audio.read()
    if not data:
        raise HTTPException(400, "Empty audio")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio too long")
    try:
        result = await run_in_threadpool(stt.transcribe, data, language or None)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logging.getLogger("parchi").exception("STT failed")
        raise HTTPException(503, f"Speech recognition unavailable: {exc}") from exc
    return result.as_dict()


@app.get("/", include_in_schema=False)
def kiosk() -> FileResponse:
    return FileResponse(config.STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")

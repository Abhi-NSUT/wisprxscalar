"""Parchi: voice-first OPD registration + triage. FastAPI entry point."""
import asyncio
import io
import json
import logging
import threading

import qrcode
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app import config, db, dialogue, events, nlu_llm, prompts, stt, triage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("parchi")

app = FastAPI(title="Parchi", description="Bolo, aur OPD parchi lo")

db.init()

MAX_AUDIO_BYTES = 10 * 1024 * 1024


@app.on_event("startup")
async def _startup() -> None:
    events.bind_loop(asyncio.get_running_loop())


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
        log.exception("Speech model failed to load")


async def _transcribe(audio: UploadFile, language: str | None) -> stt.SttResult:
    data = await audio.read()
    if not data:
        raise HTTPException(400, "Empty audio")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio too long")
    try:
        return await run_in_threadpool(stt.transcribe, data, language)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        log.exception("STT failed")
        raise HTTPException(503, f"Speech recognition unavailable: {exc}") from exc


@app.post("/api/stt")
async def speech_to_text(audio: UploadFile = File(...), language: str = Form("")) -> dict:
    """Debug endpoint: audio in -> transcript, detected language, word confidences."""
    return (await _transcribe(audio, language or None)).as_dict()


@app.post("/api/session")
def start_session(language: str = Form("")) -> dict:
    session = dialogue.new_session(language or None)
    return dialogue._respond(session, session["prompt"])


@app.post("/api/turn")
async def turn(
    session_id: str = Form(...),
    audio: UploadFile | None = File(None),
    text: str = Form(""),
) -> dict:
    """One patient utterance, as audio (kiosk) or text (tests / debugging)."""
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(404, "Unknown session")
    stt_info = None
    words: list[dict] = []
    if audio is not None:
        result = await _transcribe(audio, session.get("language"))
        text = result.text
        words = [{"w": w.word, "p": w.conf} for w in result.words]
        if not session.get("language") and result.text:
            session["language"] = result.language  # first utterance decides, then it's locked
        stt_info = result.as_dict()
    llm = nlu_llm.extract if config.llm_enabled() else None
    response = await run_in_threadpool(dialogue.turn, session, text, words, llm)
    response["transcript"] = text
    response["stt"] = stt_info
    return response


@app.get("/api/visits")
def visits() -> list[dict]:
    return db.list_visits()


def _clean_edit(changes: dict) -> dict:
    """Validate a staff correction from the dashboard."""
    out: dict = {}
    for key, value in changes.items():
        if isinstance(value, str):
            value = value.strip()
        if key in ("name", "location", "complaint", "abha_number"):
            out[key] = value or None
        elif key in ("age", "duration_days"):
            if value in ("", None):
                out[key] = None
            else:
                try:
                    num = int(value)
                except (TypeError, ValueError):
                    raise HTTPException(422, f"{key} must be a number")
                if not 0 <= num <= (120 if key == "age" else 3650):
                    raise HTTPException(422, f"{key} out of range")
                out[key] = num
        elif key == "gender":
            if value not in ("M", "F", "O", "", None):
                raise HTTPException(422, "gender must be M, F or O")
            out[key] = value or None
        elif key == "phone":
            digits = "".join(ch for ch in str(value or "") if ch.isdigit())
            if digits and len(digits) != 10:
                raise HTTPException(422, "phone must have 10 digits")
            out[key] = digits or None
        elif key == "department":
            if value not in triage.DEPARTMENTS + [triage.EMERGENCY]:
                raise HTTPException(422, "unknown department")
            out[key] = value
        elif key == "status":
            if value not in ("waiting", "called", "done"):
                raise HTTPException(422, "status must be waiting, called or done")
            out[key] = value
        elif key == "is_emergency":
            out[key] = bool(value)
        else:
            raise HTTPException(422, f"{key} cannot be edited")
    return out


@app.patch("/api/visits/{visit_id}")
def edit_visit(visit_id: int, changes: dict = Body(...)) -> dict:
    """Staff correction / status change; pushed live to every dashboard."""
    clean = _clean_edit(changes)
    if clean.get("is_emergency") is False and "department" not in clean:
        current = db.get_visit(visit_id)
        if current and current["department"] == triage.EMERGENCY:
            clean["department"] = triage.department(current.get("complaint") or "", current.get("age"))
    visit = db.update_visit(visit_id, clean)
    if not visit:
        raise HTTPException(404, "Unknown visit")
    events.publish("visit", visit)
    return visit


@app.get("/api/events")
async def event_stream(request: Request) -> StreamingResponse:
    """Server-Sent Events: a snapshot of today's queue, then every new/changed visit."""
    queue = events.subscribe()

    async def gen():
        try:
            snapshot = await run_in_threadpool(db.list_visits)
            yield events.format_event("snapshot", {"visits": snapshot})
            while True:
                if await request.is_disconnected():
                    break
                try:
                    yield await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            events.unsubscribe(queue)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/dashboard", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(config.STATIC_DIR / "dashboard.html")


@app.get("/api/visits/{visit_id}")
def visit(visit_id: int) -> dict:
    v = db.get_visit(visit_id)
    if not v:
        raise HTTPException(404, "Unknown visit")
    lang = v.get("language") or "hi"
    v["department_local"] = prompts.dept_name(v["department"], lang)
    v["directions"] = prompts.directions(v["department"], lang)
    v["directions_en"] = prompts.directions(v["department"], "en")
    v["hospital"] = config.HOSPITAL_NAME
    return v


@app.get("/api/qr/{visit_id}.png")
def qr(visit_id: int, request: Request) -> Response:
    """QR code encoding the parchi URL /token/{id}."""
    if not db.get_visit(visit_id):
        raise HTTPException(404, "Unknown visit")
    url = str(request.base_url).rstrip("/") + f"/token/{visit_id}"
    img = qrcode.make(url, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "max-age=86400"})


@app.get("/token/{visit_id}", include_in_schema=False)
def token_page(visit_id: int) -> FileResponse:
    return FileResponse(config.STATIC_DIR / "token.html")


@app.get("/api/samples")
def samples() -> dict:
    """Demo scenarios whose recorded clips are all present in samples/."""
    manifest = config.SAMPLES_DIR / "manifest.json"
    if not manifest.exists():
        return {"scenarios": []}
    data = json.loads(manifest.read_text(encoding="utf-8"))
    ready = [
        {**sc, "clips": [f"/samples/{c['file']}" for c in sc["clips"]]}
        for sc in data.get("scenarios", [])
        if sc.get("clips") and all((config.SAMPLES_DIR / c["file"]).is_file() for c in sc["clips"])
    ]
    return {"scenarios": ready}


@app.get("/", include_in_schema=False)
def kiosk() -> FileResponse:
    return FileResponse(config.STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")
app.mount("/samples", StaticFiles(directory=config.SAMPLES_DIR), name="samples")

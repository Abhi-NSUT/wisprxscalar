"""Speech-to-text with WhisperX (faster-whisper backend, CPU int8).

Built against whisperx 3.8.6 / faster-whisper 1.2.1:
  - whisperx.load_model(arch, "cpu", compute_type="int8", vad_method="silero", ...)
    returns a FasterWhisperPipeline whose `.model` is the faster_whisper.WhisperModel.
  - WhisperModel.detect_language(audio) -> (lang, prob, [(lang, prob), ...])
  - whisperx.load_align_model / whisperx.align give per-word "score" (alignment only
    exists for some languages: hi and en yes, mr no).

Measured on CPU (Apple M1, Docker, `small` int8, 4 s Hindi clip): decode ~4-5 s, but
wav2vec2 alignment adds ~13 s per utterance. So per-word confidence comes from Whisper's
own word probabilities (every language, no extra pass); WhisperX alignment is opt-in
with STT_ALIGN=1 and only runs when an align model exists for the language.
4 threads beat 8 inside Docker (the VM oversubscribes), hence the STT_THREADS default.

The model is loaded lazily on first use and cached in module globals.
"""
from __future__ import annotations

import logging
import os
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from app import config

log = logging.getLogger("parchi.stt")

SAMPLE_RATE = 16000
SUPPORTED_LANGS = ("hi", "en", "mr")
# Biases decoding toward the registration vocabulary (mixed Hindi / Hinglish / English).
INITIAL_PROMPT = (
    "मेरा नाम, उम्र, साल, बुखार, दर्द, दिन से, मोबाइल नंबर, गाँव. "
    "Mera naam, umar, saal, bukhaar, dard, din se, mobile number."
)

STT_THREADS = int(os.getenv("STT_THREADS") or min(4, os.cpu_count() or 1))
STT_BEAM = int(os.getenv("STT_BEAM") or 3)
STT_ALIGN = os.getenv("STT_ALIGN", "0").lower() in ("1", "true", "yes")

_lock = threading.Lock()
_pipeline = None
_align_cache: dict[str, tuple | None] = {}
_state = {"status": "not_loaded", "error": None}


@dataclass
class Word:
    word: str
    conf: float


@dataclass
class SttResult:
    text: str
    language: str
    language_probs: dict[str, float] = field(default_factory=dict)
    words: list[Word] = field(default_factory=list)
    aligned: bool = False
    seconds: float = 0.0
    audio_seconds: float = 0.0

    def as_dict(self) -> dict:
        return {
            "text": self.text,
            "language": self.language,
            "language_probs": self.language_probs,
            "words": [{"w": w.word, "p": round(w.conf, 3)} for w in self.words],
            "aligned": self.aligned,
            "seconds": round(self.seconds, 2),
            "audio_seconds": round(self.audio_seconds, 2),
        }


def status() -> dict:
    return dict(_state)


def to_wav16k(data: bytes) -> np.ndarray:
    """Decode any browser audio (webm/opus, mp4/aac, wav...) to 16 kHz mono float32 via ffmpeg."""
    with tempfile.NamedTemporaryFile(suffix=".bin") as src:
        src.write(data)
        src.flush()
        cmd = [
            "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
            "-i", src.name, "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-",
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=30)
    if proc.returncode != 0:
        raise ValueError(f"ffmpeg could not decode audio: {proc.stderr.decode(errors='ignore')[:300]}")
    return np.frombuffer(proc.stdout, np.int16).astype(np.float32) / 32768.0


def get_pipeline():
    """Load the WhisperX pipeline once (thread-safe)."""
    global _pipeline
    if _pipeline is not None:
        return _pipeline
    with _lock:
        if _pipeline is None:
            import whisperx  # heavy import, deferred until first use

            _state.update(status="loading", error=None)
            started = time.time()
            try:
                _pipeline = whisperx.load_model(
                    config.WHISPER_MODEL,
                    "cpu",
                    compute_type="int8",
                    vad_method="silero",
                    asr_options={"initial_prompt": INITIAL_PROMPT},
                    threads=STT_THREADS,
                    download_root=os.path.join(os.getenv("HF_HOME", "/models/hf"), "whisper"),
                )
            except Exception as exc:  # surfaced via /api/health, never crashes the app
                _state.update(status="error", error=str(exc))
                raise
            _state.update(status="ready")
            log.info("WhisperX %s loaded in %.1fs", config.WHISPER_MODEL, time.time() - started)
    return _pipeline


def _get_align(lang: str):
    """Alignment model for `lang`, or None if WhisperX has none (cached either way)."""
    if lang not in _align_cache:
        import whisperx

        try:
            _align_cache[lang] = whisperx.load_align_model(language_code=lang, device="cpu")
        except Exception as exc:
            log.info("No alignment model for %s (%s); using segment confidence", lang, exc)
            _align_cache[lang] = None
    return _align_cache[lang]


def detect_language(audio: np.ndarray) -> tuple[str, dict[str, float]]:
    """Detect language, restricted to the languages Parchi supports.

    Whisper often hears Marathi as Hindi and Hinglish as Urdu, so we take the full
    probability list and pick the best among SUPPORTED_LANGS (Urdu counts toward Hindi).
    """
    model = get_pipeline().model
    _, _, all_probs = model.detect_language(audio)
    probs = dict(all_probs)
    scores = {lang: probs.get(lang, 0.0) for lang in SUPPORTED_LANGS}
    scores["hi"] += probs.get("ur", 0.0)
    best = max(scores, key=scores.get)
    return best, {k: round(v, 3) for k, v in scores.items()}


def _decode(audio: np.ndarray, lang: str, vad: bool) -> tuple[str, list[Word]]:
    """One faster-whisper pass returning text and per-word probabilities."""
    model = get_pipeline().model
    segments, _ = model.transcribe(
        audio,
        language=lang,
        beam_size=STT_BEAM,
        vad_filter=vad,
        word_timestamps=True,
        initial_prompt=INITIAL_PROMPT,
        condition_on_previous_text=False,
    )
    words: list[Word] = []
    texts: list[str] = []
    for seg in segments:
        texts.append(seg.text.strip())
        for w in seg.words or []:
            if w.word.strip():
                words.append(Word(w.word.strip(), float(w.probability)))
    return " ".join(t for t in texts if t).strip(), words


def _align_scores(text: str, audio: np.ndarray, lang: str) -> list[Word] | None:
    """Optional WhisperX forced alignment (STT_ALIGN=1) for per-word scores."""
    if not STT_ALIGN:
        return None
    align = _get_align(lang)
    if align is None:
        return None
    import whisperx

    model_a, meta = align
    segment = [{"text": text, "start": 0.0, "end": len(audio) / SAMPLE_RATE}]
    try:
        out = whisperx.align(segment, model_a, meta, audio, "cpu")
    except Exception as exc:
        log.warning("Alignment failed (%s); keeping Whisper word probabilities", exc)
        return None
    words = [Word(w["word"], float(w.get("score", 0.0))) for w in out.get("word_segments", [])]
    return words or None


def transcribe(data: bytes, language: str | None = None) -> SttResult:
    """Audio bytes -> transcript, language and per-word confidences."""
    started = time.time()
    audio = to_wav16k(data)
    duration = len(audio) / SAMPLE_RATE
    if duration < 0.2:
        return SttResult("", language or "hi", seconds=time.time() - started, audio_seconds=duration)

    get_pipeline()
    probs: dict[str, float] = {}
    if language not in SUPPORTED_LANGS:
        language, probs = detect_language(audio)

    text, words = _decode(audio, language, vad=True)
    if not text:  # VAD can swallow a 0.5 s "haan"; retry on the raw audio
        text, words = _decode(audio, language, vad=False)

    aligned_words = _align_scores(text, audio, language) if text else None
    return SttResult(
        text=text,
        language=language,
        language_probs=probs,
        words=aligned_words or words,
        aligned=aligned_words is not None,
        seconds=time.time() - started,
        audio_seconds=duration,
    )

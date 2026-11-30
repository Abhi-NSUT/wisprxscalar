"""Runtime configuration, read from environment variables.

Every key is optional: the app must run end to end with none of them set.
"""
import os
from pathlib import Path

PLACEHOLDERS = {"", "your_key_here", "your_hf_token_here", "changeme"}


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name, default).strip()
    return "" if value in PLACEHOLDERS else value


BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
SAMPLES_DIR = BASE_DIR / "samples"
DATA_DIR = Path(_env("DATA_DIR") or (BASE_DIR / "data"))
DB_PATH = DATA_DIR / "parchi.db"

LLM_BASE_URL = _env("LLM_BASE_URL").rstrip("/")
LLM_API_KEY = _env("LLM_API_KEY")
LLM_MODEL = _env("LLM_MODEL")
HF_TOKEN = _env("HF_TOKEN")
WHISPER_MODEL = _env("WHISPER_MODEL", "small") or "small"

HOSPITAL_NAME = _env("HOSPITAL_NAME", "District Hospital OPD") or "District Hospital OPD"


def llm_enabled() -> bool:
    """True only when all three LLM settings are present."""
    return bool(LLM_BASE_URL and LLM_API_KEY and LLM_MODEL)

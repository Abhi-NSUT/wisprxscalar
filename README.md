# Parchi — Bolo, aur OPD parchi lo

Voice-first OPD registration and triage for Indian hospitals. The patient just speaks in their own
language (Hindi, English, Hinglish, Marathi); Parchi fills the registration form, routes them to the
right OPD department, flags emergencies, and issues a token with a printable parchi.

> Work in progress. Full README (screens, architecture, limitations) lands with the finished build.

## Run

```bash
docker compose up --build
```

Open <http://localhost:8000>. No `.env` and no API keys are needed: speech recognition (WhisperX)
runs locally on CPU, and extraction falls back to offline rules. Needs Docker Compose ≥ 2.24.

## Optional configuration

Copy `.env.example` to `.env` to enable LLM extraction via any OpenAI-compatible API.

| Variable | Purpose |
|---|---|
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | OpenAI-compatible chat API for richer extraction |
| `HF_TOKEN` | Hugging Face token (not needed for the default setup) |
| `WHISPER_MODEL` | `tiny` / `base` / `small` (default) / `medium` |

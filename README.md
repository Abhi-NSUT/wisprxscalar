# Parchi — Bolo, aur OPD parchi lo

**Voice-first OPD registration and triage for Indian hospitals.**

▶ **Demo video:** https://youtu.be/HtuIKQInojE

At a government hospital OPD, every patient must fill a registration form or use an app before
seeing a doctor. That shuts out the people who most need care: the elderly, people who can't read,
rural patients, people who can't see well. Parchi is a kiosk where the patient just **speaks in
their own language**. It asks one question at a time out loud, fills the form as they talk, reads
it back for confirmation, sends them to the right OPD department, and prints a token with a QR
code. If they describe an emergency (chest pain, can't breathe, heavy bleeding, stroke signs…)
the screen turns red and tells them to go straight to the Emergency ward. Desk staff watch a live
queue and can correct any field. **No typing or reading is needed, and no API keys either:**
speech recognition runs locally on CPU.

---

## What you see

**Kiosk (`/`)**
1. **Start screen**: "नमस्ते! अपनी भाषा चुनिए", three big buttons (हिंदी · English · मराठी), and a
   large green mic button for patients who would rather just start speaking.
2. **Conversation**: the question in very large text on the left, spoken aloud in the chosen
   language. The mic button pulses blue while listening and a level bar moves with the voice;
   recording stops by itself after ~1.5 s of silence. A speech bubble shows what was heard. On the
   right, a registration card fills in live (नाम, उम्र, लिंग, तकलीफ, कितने दिन से, मोबाइल, गांव).
   The field being asked is outlined in blue, and fields the recogniser was unsure of are outlined
   in amber and asked again. Buttons: 🔁 hear again, ↺ new patient.
3. **Read-back**: "Ramesh जी, उम्र 45 साल, पुरुष। तकलीफ: बुखार, 3 दिन से … क्या यह सही है?" The
   patient says हां, or corrects by voice ("नहीं, उम्र 54 है"), and it reads back again.
4. **Token**: a huge token number, the department, directions ("कमरा नंबर 12, पहली मंज़िल")
   spoken aloud, a QR code, and a **Print parchi** button. It resets for the next patient after 45 s.
5. **Emergency**: a full-screen flashing red alert, "तुरंत इमरजेंसी वार्ड जाइए", the detected red
   flags (e.g. *Chest pain*, *Breathlessness*), an `E-` token and where to go. It is spoken twice.

**Printable parchi (`/token/{id}`)**: an 80 mm receipt-style slip with hospital name, token, QR,
department and directions in both the patient's language and English, the patient's details,
⚑ on anything staff should verify, and the line "Registration only, not a diagnosis".

**Staff dashboard (`/dashboard`)**: a red Emergency lane across the top, then one column per
department with its waiting count. New tokens slide in live and flash green (Server-Sent Events,
no refresh), and the tab title changes to 🚨 when an emergency arrives. Each card has
Call → Done, **Edit** (every field, plus department, with the conversation transcript),
Not emergency / Emergency, and Parchi. Fields the kiosk wasn't sure about are flagged
"⚑ verify". Desk staff can type corrections, or dictate them into the fields with a system-wide
dictation tool such as Wispr Flow.

---

## Run it

```bash
git clone <this repo> && cd <repo>
docker compose up --build
```

Open **http://localhost:8000** (kiosk) and **http://localhost:8000/dashboard** (staff) in a
second tab. Use Chrome or Edge on a laptop with a mic.

- **No `.env` and no keys are needed.** Everything runs offline after the first start.
- The first build downloads CPU-only PyTorch (image ≈ 3 GB). The first spoken answer downloads
  the Whisper `small` model (~0.5 GB) into a named Docker volume, so restarts don't download again.
  The kiosk starts loading the model when it opens and shows "Speech model loading…" until it's ready.
- Needs Docker Compose ≥ 2.24 (for `env_file: required: false`).
- **Try it without a mic:** open `http://localhost:8000/?debug=1` for a text box that sends what
  the patient "said" through the same pipeline.
- **Demo mode:** record the clips listed in [`samples/README.md`](samples/README.md) (the
  recorder at `/?record=1` saves them with the right names) and a ▶ Demo button appears that plays
  them through the real speech pipeline.

### Tests

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q        # 126 tests: numbers, rules, triage, dialogue, LLM fallback
```

---

## Configuration (all optional)

Copy `.env.example` to `.env`:

| Variable | Default | Purpose |
|---|---|---|
| `LLM_BASE_URL` | *(empty)* | Any OpenAI-compatible endpoint (OpenAI, Gemini's OpenAI endpoint, Groq, OpenRouter, …) |
| `LLM_API_KEY` | *(empty)* | Key for that endpoint |
| `LLM_MODEL` | *(empty)* | Model name. All three LLM values must be set to enable the LLM |
| `HF_TOKEN` | *(empty)* | Hugging Face token; not needed for the default setup |
| `WHISPER_MODEL` | `small` | `small` is the smallest that writes Hindi correctly (`base` writes Urdu script); `medium` is more accurate and ~3× slower |
| `TZ` | `Asia/Kolkata` | Tokens restart at local midnight |
| `STT_THREADS` | `min(4, CPUs)` | CPU threads for Whisper (4 was faster than 8 inside Docker) |
| `STT_BEAM` | `3` | Beam size |
| `STT_ALIGN` | `0` | `1` = WhisperX wav2vec2 alignment for true per-word scores (adds ~13 s per answer on CPU) |
| `HOSPITAL_NAME` | `District Hospital OPD` | Printed on the parchi |

Without an LLM key, the header shows **"LLM key not set — using offline mode"**. If a key is set
but the call fails, that turn falls back to the offline rules and the badge says so. It never crashes.

---

## How it works

```
Browser kiosk (vanilla JS)                    FastAPI, one container on :8000
 ├─ MediaRecorder + Web Audio level meter ──►  POST /api/turn  (audio or text + session_id)
 │   auto-stop after 1.5 s of silence          ├─ ffmpeg → 16 kHz mono
 ├─ speechSynthesis (hi-IN / en-IN / mr-IN)    ├─ WhisperX small, CPU int8, Silero VAD
 │   mic never listens while it speaks         │    language detection limited to hi/en/mr
 ├─ live form, read-back, token / emergency    ├─ NLU: offline rules  (+ LLM if a key is set)
 └─ /token/{id} printable parchi + QR          ├─ red-flag rules: ALWAYS run (∪ LLM flags)
                                               ├─ dialogue state machine (below)
Staff dashboard  ◄──── SSE /api/events ─────   ├─ tokens per department per day
 PATCH /api/visits/{id} corrections            └─ SQLite (sessions, patients, visits)
```

**Each turn:** transcribe → extract slots (using the question just asked as context, so a bare
"45" or "Ramesh" is understood) → merge → check red flags (emergency ends the flow at once and
still creates a visit) → ask the next missing field, or read everything back → on "हां" issue a
token, on a correction update it and read back again.

**Question order:** name → *complaint* → duration → age → gender → mobile → village. The complaint
comes second so an emergency is caught within two answers. A patient can also say everything at
once ("मेरा नाम रमेश है, 45 साल, 3 दिन से बुखार है") and only the missing fields are asked.

**Offline NLU** (`app/nlu_rules.py`, `app/textnorm.py`, `app/triage.py`) handles:
- spoken numbers 1–100 in Hindi, Marathi and English, in Devanagari and romanized form;
  "double nau"; Devanagari digits; fuzzy matching for Whisper's misspellings (पैंताली → 45);
- 10-digit mobile numbers read digit by digit, with +91 or 0 stripped;
- "3 दिन से", "कल से", "दो हफ्ते", "दोन दिवसांपासून"; "2 साल से" is a *duration*, not an age;
- Marathi suffixes (नाशिकहून, गावातून);
- 9 OPD departments, with children under 14 routed to Paediatrics, and 9 emergency red flags,
  including the spellings Whisper actually produces ("सास नहीं" for "साँस नहीं");
- relation words (बेटा, पत्नी, मुलगा) are never taken as the patient's name.

**Low-confidence re-ask:** if Whisper's confidence for the words behind a name, age, phone or
village is below 0.5, that one field is asked again ("माफ़ कीजिए, मोबाइल नंबर साफ़ सुनाई नहीं दिया…").
If a field still fails after two tries, it is skipped and flagged ⚑ for desk staff instead of
looping forever.

**LLM mode** (`app/nlu_llm.py`): JSON extraction with a prompt that forbids inventing values or
giving any diagnosis or advice. Every value is validated (age range, 10-digit phone, the fixed
department list, known red-flag ids) before use. The rules still run on every turn.

### What we measured (Apple M1, Docker, CPU only)

| Setting | Result |
|---|---|
| WhisperX batched decode, beam 3, no prompt | **~3.5 s per answer**, cleanest Hindi text |
| Word-level timestamps on | fell into loops ("…अपने अपने अपने"), 10–60 s → turned off |
| Domain prompt / per-question hints | leaked into answers ("तीन दिन से" → "बुखार, साल, बुखार") → removed |
| wav2vec2 alignment | +13 s per answer → opt-in (`STT_ALIGN=1`) |
| 8 → 4 threads | 2× faster inside Docker |

---

## Languages

| Language | Recognition | Prompts spoken in | Notes |
|---|---|---|---|
| Hindi | ✅ | Hindi (Devanagari) | default |
| English | ✅ | English (en-IN voice if available) | |
| Hinglish (code-mixed) | ✅ | Hindi | rules understand romanized Hindi and Devanagari |
| Marathi | ✅ (pick मराठी on the start screen) | Marathi; read by a Hindi voice if the browser has no mr-IN voice | `small` often hears Marathi as Hindi, so use the button |

---

## Known limitations

- **CPU speed:** each answer takes ~3–4 s on an M1 in Docker (the first ever answer waits for the model
  download). Not yet measured on x86 machines.
- **Whisper `small` vs Indian languages:** short answers and Marathi are the weakest. Mitigations:
  the read-back, re-asking low-confidence fields, skipping and flagging for staff, and the language
  buttons. `WHISPER_MODEL=medium` is noticeably better and slower.
- **Auto-detect** picks Hindi for most Marathi speech; Marathi speakers should tap मराठी.
- **Over-triage by design:** "seene mein dard nahi hai" (no chest pain) still raises an emergency;
  negation is not handled because "saans nahi aa rahi" (can't breathe) *is* an emergency. Staff can
  clear it with one click.
- **Mic needs a secure context:** it works on `localhost`. Using a phone over the LAN needs HTTPS (e.g.
  a tunnel).
- **Browser voices vary:** the kiosk prefers Chrome's built-in *Google हिन्दी* voice. Some voices
  are listed but can't speak from a web page (on macOS, Chrome may silently use the default English
  voice, which reads only the digits of Hindi text). The **🔊 picker** in the top bar lets staff
  choose and test a voice that works on that machine, and remembers it. Marathi voices are rare,
  so a Hindi voice reads the Marathi text.
- **One process:** the live dashboard uses an in-process event bus, so run one uvicorn worker (the default).
- **Not built (roadmap only):** ABHA / ABDM Scan & Share lookup, IVR / missed-call version for
  feature phones, WhatsApp token updates, "when is my turn?" voice queries, more languages, on-device
  STT for low-connectivity PHCs, HMIS integration.

**Registration and routing only.** Parchi never gives a diagnosis or medical advice.

---

## Project layout

```
app/
  main.py        FastAPI routes: kiosk, turn, visits, QR, SSE, dashboard
  stt.py         WhisperX speech-to-text (lazy load, language detection, confidences)
  textnorm.py    normalization + spoken numbers (hi / en / mr)
  nlu_rules.py   offline slot extraction
  nlu_llm.py     optional LLM extraction with validation
  triage.py      departments + emergency red flags
  dialogue.py    per-turn state machine
  prompts.py     everything the kiosk says, in 3 languages; rooms and directions
  db.py          SQLite; tokens per department per day
  events.py      SSE broadcaster
static/          kiosk, dashboard, printable parchi (no build step)
samples/         demo-clip manifest + recording script
tests/           126 pytest cases
```

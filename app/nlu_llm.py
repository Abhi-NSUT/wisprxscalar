"""Optional LLM extraction through any OpenAI-compatible chat API (OpenAI, Gemini's
OpenAI endpoint, Groq, OpenRouter, ...). Used only when LLM_BASE_URL, LLM_API_KEY and
LLM_MODEL are all set. Every value the model returns is validated; anything invalid is
dropped. Any error (timeout, bad JSON, HTTP error) returns None and the dialogue falls
back to the offline rules for that turn. Rules for red flags always run regardless.
"""
from __future__ import annotations

import json
import logging
import re

import httpx

from app import config, triage
from app.nlu_rules import SLOTS

log = logging.getLogger("parchi.llm")

TIMEOUT_S = 8.0
LANG_NAMES = {"hi": "Hindi (Devanagari)", "en": "English", "mr": "Marathi (Devanagari)"}

SYSTEM_PROMPT = f"""You help a voice kiosk register patients at an Indian government hospital OPD.
The patient's words come from speech recognition (Hindi, English, Hinglish or Marathi) and may
contain recognition errors.

Rules:
- Extract ONLY what the patient said in THIS utterance. Never invent, guess or repeat values that
  are already known. Use null for anything not said.
- This is registration and routing only. NEVER give a diagnosis, medical advice or reassurance.
- "department" must be exactly one of: {", ".join(triage.DEPARTMENTS)}, or null.
- "red_flags" may only contain ids from: {", ".join(triage.RED_FLAGS)}. Add one only if the
  patient describes it (e.g. chest pain, cannot breathe, unconscious, heavy bleeding, stroke
  signs, bleeding in pregnancy, poisoning or snake bite, severe burns, wanting to self-harm).
- "complaint" is a short phrase in the patient's own words. "duration_days" is an integer
  (yesterday = 1, a week = 7). "gender" is "M" or "F". "phone" is 10 digits.
- "intent" is "yes" if the patient confirms, "no" if they deny or say something is wrong,
  "skip" if they don't know / don't have it, else null.
- "next_question": one short, polite question in the patient's language asking for the
  slot named in "asks_for" (the first still-missing slot from the context), or null.

Reply with JSON only:
{{"name": null, "age": null, "gender": null, "phone": null, "location": null, "complaint": null,
"duration_days": null, "abha_number": null, "intent": null, "department": null, "red_flags": [],
"asks_for": null, "next_question": null}}"""


def _first_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def validate(raw: dict) -> dict:
    """Keep only well-formed values. Returns {"slots", "intent", "department", "red_flags", ...}."""
    slots: dict = {}
    name = raw.get("name")
    if isinstance(name, str) and 1 < len(name.strip()) <= 60 and not re.search(r"\d", name):
        slots["name"] = name.strip()
    age = raw.get("age")
    if isinstance(age, (int, float, str)) and str(age).strip().isdigit() and 0 < int(age) <= 120:
        slots["age"] = int(age)
    if raw.get("gender") in ("M", "F"):
        slots["gender"] = raw["gender"]
    phone = re.sub(r"\D", "", str(raw.get("phone") or ""))
    if len(phone) == 12 and phone.startswith("91"):
        phone = phone[2:]
    if re.fullmatch(r"[6-9]\d{9}", phone):
        slots["phone"] = phone
    for key, limit in (("location", 60), ("complaint", 160)):
        val = raw.get(key)
        if isinstance(val, str) and val.strip() and len(val.strip()) <= limit:
            slots[key] = val.strip()
    dur = raw.get("duration_days")
    if isinstance(dur, (int, float, str)) and str(dur).strip().isdigit() and 0 <= int(dur) <= 3650:
        slots["duration_days"] = int(dur)
    abha = re.sub(r"\D", "", str(raw.get("abha_number") or ""))
    if len(abha) == 14:
        slots["abha_number"] = f"{abha[:2]}-{abha[2:6]}-{abha[6:10]}-{abha[10:]}"

    flags = [f for f in raw.get("red_flags") or [] if f in triage.RED_FLAGS]
    dept = raw.get("department") if raw.get("department") in triage.DEPARTMENTS else None
    intent = raw.get("intent") if raw.get("intent") in ("yes", "no", "skip") else None
    asks_for = raw.get("asks_for") if raw.get("asks_for") in SLOTS else None
    question = raw.get("next_question")
    question = question.strip() if isinstance(question, str) and 0 < len(question.strip()) <= 200 else None
    return {"slots": slots, "intent": intent, "department": dept, "red_flags": flags,
            "asks_for": asks_for, "next_question": question}


def _post(payload: dict) -> httpx.Response:
    return httpx.post(
        f"{config.LLM_BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
        json=payload,
        timeout=TIMEOUT_S,
    )


def extract(text: str, session: dict, expected: str | None) -> dict | None:
    """LLM extraction for one utterance, or None on any failure."""
    if not config.llm_enabled():
        return None
    lang = session.get("language") or "hi"
    context = {
        "language": LANG_NAMES.get(lang, lang),
        "state": session.get("state"),
        "question_just_asked_for": expected,
        "already_known": {k: v for k, v in session.get("slots", {}).items() if v is not None},
        "missing_in_order": [s for s in ("name", "complaint", "duration_days", "age", "gender", "phone",
                                         "location") if session.get("slots", {}).get(s) is None],
    }
    payload = {
        "model": config.LLM_MODEL,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Context: {json.dumps(context, ensure_ascii=False)}\n"
                                        f"Patient said: {text}"},
        ],
    }
    try:
        res = _post(payload)
        if res.status_code == 400 and "response_format" in res.text:
            payload.pop("response_format")  # some providers don't support JSON mode
            res = _post(payload)
        res.raise_for_status()
        content = res.json()["choices"][0]["message"]["content"]
        return validate(_first_json(content))
    except Exception as exc:
        log.warning("LLM extraction failed, using offline rules: %s", exc)
        return None

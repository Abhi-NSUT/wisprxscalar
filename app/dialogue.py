"""Per-turn dialogue logic (spec §7): extract -> merge -> red flags -> next question / read-back.

States: COLLECTING -> CONFIRMING -> DONE, or EMERGENCY at any point.

Question order puts the complaint second (name, complaint, duration, age, gender, phone,
location) so a patient in an emergency is caught within two answers, not seven.
"""
from __future__ import annotations

from typing import Callable

from app import db, events, nlu_rules, prompts, triage
from app.nlu_rules import OPTIONAL, REQUIRED
from app.textnorm import digit_runs, normalize, numbers_to_digits

ORDER = ["name", "complaint", "duration_days", "age", "gender", "phone", "location"]
LOW_CONF = 0.5
CHECK_CONF = {"name", "age", "phone", "location"}
MAX_TRIES = 2  # after this many failed answers a slot is skipped and flagged for staff
MAX_CONTINUES = 2  # how many times in a row we keep listening after an unfinished sentence

# Words a sentence doesn't end on: if the transcript stops here, the patient was still talking.
# ("se"/"से" is NOT here: "3 din se" is a complete answer.)
CONNECTORS = {
    "aur", "और", "ani", "आणि", "and", "or", "ya", "या", "kintu", "lekin", "लेकिन", "par", "पर",
    "but", "phir", "फिर", "to", "तो", "ki", "की", "ke", "के", "ka", "का", "mera", "meri", "mere",
    "मेरा", "मेरी", "मेरे", "माझं", "माझे", "माझा", "माझी", "my", "naam", "नाम", "नाव", "name",
    "is", "umar", "उम्र", "वय", "age", "matlab", "मतलब", "jaise", "जैसे", "mujhe", "मुझे", "मला",
    "the", "a", "with", "बहुत", "bahut",
}

# Optional LLM extractor hook: (text, session, expected_slot) -> dict | None (see nlu_llm.py)
LlmExtractor = Callable[[str, dict, str | None], dict | None]


def new_session(language: str | None) -> dict:
    lang = language if language in prompts.LANGS else None
    session = {
        "language": lang, "state": "COLLECTING", "slots": {}, "uncertain": [], "expected": "name",
        "tries": {}, "reasked": [], "skipped": [], "transcript": [], "visit_id": None,
        "red_flags": [], "llm": "off",
    }
    greet = prompts.t(lang or "hi", "greet") + " " + prompts.t(lang or "hi", "ask_name")
    session["prompt"] = greet
    session["id"] = db.create_session(lang, session)
    session["transcript"].append({"role": "kiosk", "text": greet})
    db.save_session(session)
    return session


def sounds_unfinished(text: str, expected: str | None) -> bool:
    toks = normalize(text).split()
    if not toks:
        return False
    if toks[-1] in CONNECTORS:
        return True
    if expected == "phone":  # numbers read slowly with pauses: wait for all 10 digits
        if nlu_rules.extract(text, "phone").intent == "skip":
            return False
        runs = digit_runs(numbers_to_digits(text, numeric_context=True))
        longest = max((len(r) for r in runs), default=0)
        return 3 <= longest < 10
    return False


def _low_conf_slots(updates: dict, words: list[dict]) -> set[str]:
    """Slots whose value came (at least partly) from words Whisper was unsure about."""
    low = [w for w in words or [] if w.get("p", 1.0) < LOW_CONF]
    flagged = set()
    for slot, value in updates.items():
        if slot not in CHECK_CONF or value is None:
            continue
        value_norm = normalize(str(value))
        for w in low:
            wn = normalize(w["w"])
            if not wn:
                continue
            digits = "".join(ch for ch in numbers_to_digits(wn, numeric_context=True) if ch.isdigit())
            if wn in value_norm.split() or (digits and digits in value_norm.replace(" ", "")):
                flagged.add(slot)
                break
    return flagged


def _merge(session: dict, updates: dict, expected: str | None, correcting: bool) -> None:
    slots = session["slots"]
    for slot, value in updates.items():
        if slot == "complaint" and slots.get("complaint") and expected != "complaint" and not correcting:
            # extra symptoms mentioned later are added, not substituted
            if normalize(str(value)) not in normalize(slots["complaint"]):
                slots["complaint"] = f"{slots['complaint']}, {value}"
            continue
        slots[slot] = value
        if slot in session["skipped"]:
            session["skipped"].remove(slot)


def _next_slot(session: dict) -> tuple[str | None, bool]:
    """(slot to ask, is_reask)."""
    for slot in session["uncertain"]:
        if slot not in session["reasked"]:
            return slot, True
    for slot in ORDER:
        if session["slots"].get(slot) is None and slot not in session["skipped"]:
            return slot, False
    return None, False


def _ask(session: dict, slot: str, reask: bool) -> str:
    lang = session["language"] or "hi"
    session["expected"] = slot
    if reask:
        session["reasked"].append(slot)
        return prompts.t(lang, "reask", field=prompts.P[lang]["fields"][slot])
    return prompts.t(lang, f"ask_{slot}")


def _finalize(session: dict, is_emergency: bool, llm_department: str | None = None) -> dict:
    slots = session["slots"]
    if is_emergency:
        dept = "Emergency"
    else:
        dept = llm_department or triage.department(slots.get("complaint") or "", slots.get("age"))
        if slots.get("age") is not None and slots["age"] < 14 and dept in ("General Medicine", "Psychiatry"):
            dept = "Paediatrics"
    needs_review = sorted(set(session["uncertain"]) | {s for s in session["skipped"] if s in REQUIRED})
    visit = db.create_visit(session, slots, dept, is_emergency, session["red_flags"], needs_review)
    session["visit_id"] = visit["id"]
    events.publish("visit", visit)
    return visit


def turn(session: dict, text: str, words: list[dict] | None = None,
         llm: LlmExtractor | None = None) -> dict:
    """Advance the conversation by one patient utterance. Returns the response payload."""
    lang = session["language"] or "hi"
    state = session["state"]
    expected = session.get("expected")
    text = (text or "").strip()
    session["transcript"].append({"role": "patient", "text": text})

    if state in ("DONE", "EMERGENCY"):
        return _respond(session, session.get("prompt", ""))

    partial = session.pop("partial", None)
    if partial:  # the patient paused mid-sentence last time; this is the rest of it
        text = f"{partial} {text}".strip()

    if not text:
        return _say(session, prompts.t(lang, "didnt_hear") + " " + session.get("prompt", ""))

    # Paused mid-sentence ("मेरा नाम…", "…और", half a phone number)? Keep listening instead of
    # moving on. Never for an emergency, and at most twice in a row.
    if (session.get("continued", 0) < MAX_CONTINUES and not triage.red_flags(text)
            and sounds_unfinished(text, expected if state == "COLLECTING" else None)):
        session["partial"] = text
        session["continued"] = session.get("continued", 0) + 1
        db.save_session(session)
        payload = _respond(session, "")
        payload["continue"] = True
        return payload
    session["continued"] = 0

    ext = nlu_rules.extract(text, expected if state == "COLLECTING" else None)
    updates = dict(ext.slots)
    llm_flags: list[str] = []
    llm_question = None
    if llm is not None:
        result = llm(text, session, expected if state == "COLLECTING" else None)
        if result is None:
            session["llm"] = "error"
        else:
            session["llm"] = "on"
            for slot, value in (result.get("slots") or {}).items():
                # ignore echoes of what we already know, so a read-back "haan" isn't a correction
                if value is not None and session["slots"].get(slot) != value:
                    updates[slot] = value  # validated in nlu_llm; LLM wins on conflicts
            llm_flags = result.get("red_flags") or []
            if result.get("department"):
                session["llm_department"] = result["department"]
            if result.get("intent") and not ext.intent:
                ext.intent = result["intent"]
            if result.get("next_question") and result.get("asks_for"):
                llm_question = (result["asks_for"], result["next_question"])

    # Red flags: rules ALWAYS run; LLM flags are added on top.
    flags = sorted(set(triage.red_flags(text)) | set(llm_flags))
    if flags:
        _merge(session, updates, expected, correcting=False)
        session["red_flags"] = sorted(set(session["red_flags"]) | set(flags))
        session["state"] = "EMERGENCY"
        session["visit"] = _finalize(session, is_emergency=True)
        return _say(session, prompts.t(lang, "emergency"))

    if state == "CONFIRMING":
        if updates:  # "nahi, umar 54 hai" -> correction, read back again
            _merge(session, updates, None, correcting=True)
            for slot in updates:
                if slot in session["uncertain"]:
                    session["uncertain"].remove(slot)
            return _say(session, prompts.readback(lang, session["slots"]))
        if ext.intent == "yes":
            session["state"] = "DONE"
            visit = _finalize(session, is_emergency=False, llm_department=session.get("llm_department"))
            session["visit"] = visit
            msg = prompts.t(lang, "done", token=visit["token_no"], dept=prompts.dept_name(visit["department"], lang),
                            room=prompts.directions(visit["department"], lang))
            return _say(session, msg)
        if ext.intent == "no":
            session["expected"] = None
            return _say(session, prompts.t(lang, "what_wrong"))
        return _say(session, prompts.t(lang, "didnt_hear") + " " + prompts.t(lang, "confirm_again"))

    # COLLECTING
    low = _low_conf_slots(updates, words or [])
    _merge(session, updates, expected, correcting=False)
    for slot in updates:
        if slot in session["uncertain"] and slot not in low:
            session["uncertain"].remove(slot)
    for slot in low | ext.uncertain:
        if slot not in session["uncertain"]:
            session["uncertain"].append(slot)

    if expected and expected not in updates:
        if ext.intent in ("skip", "no") and expected in OPTIONAL:
            session["skipped"].append(expected)
        else:
            session["tries"][expected] = session["tries"].get(expected, 0) + 1
            if session["tries"][expected] >= MAX_TRIES:
                session["skipped"].append(expected)  # staff will fill it in
            elif not updates:
                return _say(session, prompts.t(lang, "didnt_hear") + " " + prompts.t(lang, f"ask_{expected}"))

    slot, reask = _next_slot(session)
    if slot:
        prompt = _ask(session, slot, reask)
        if llm_question and not reask and llm_question[0] == slot:
            prompt = llm_question[1]  # the LLM's more natural wording, for the same slot
        return _say(session, prompt)

    session["state"] = "CONFIRMING"
    session["expected"] = None
    return _say(session, prompts.readback(lang, session["slots"]))


def _say(session: dict, prompt: str) -> dict:
    session["prompt"] = prompt
    session["transcript"].append({"role": "kiosk", "text": prompt})
    db.save_session(session)
    return _respond(session, prompt)


def _respond(session: dict, prompt: str) -> dict:
    lang = session["language"] or "hi"
    visit = session.get("visit")
    payload = {
        "session_id": session["id"],
        "state": session["state"],
        "language": lang,
        "prompt": prompt,
        "expected": session.get("expected"),
        "slots": session["slots"],
        "uncertain": session["uncertain"],
        "skipped": session["skipped"],
        "red_flags": [{"id": f, "label": triage.RED_FLAG_LABELS.get(f, f)} for f in session["red_flags"]],
        "continue": False,
        "llm": session.get("llm", "off"),
    }
    if visit:
        payload["visit"] = {
            "id": visit["id"], "token_no": visit["token_no"], "token_label": visit["token_label"],
            "department": visit["department"], "department_local": prompts.dept_name(visit["department"], lang),
            "directions": prompts.directions(visit["department"], lang), "url": f"/token/{visit['id']}",
        }
    return payload

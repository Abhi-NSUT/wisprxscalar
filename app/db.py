"""SQLite storage: sessions, patients, visits. Token numbers restart per department per day."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime

from app import config

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    language TEXT,
    state TEXT NOT NULL,
    slots_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT, age INTEGER, gender TEXT, phone TEXT, location TEXT,
    abha_number TEXT
);
CREATE TABLE IF NOT EXISTS visits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    session_id TEXT,
    language TEXT,
    complaint TEXT,
    duration_days INTEGER,
    department TEXT NOT NULL,
    is_emergency INTEGER NOT NULL DEFAULT 0,
    red_flags_json TEXT NOT NULL DEFAULT '[]',
    token_no INTEGER NOT NULL,
    day TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'waiting',
    needs_review_json TEXT NOT NULL DEFAULT '[]',
    transcript_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    UNIQUE (department, day, token_no)
);
"""


def now() -> datetime:
    return datetime.now()


@contextmanager
def connect():
    with _lock:
        conn = sqlite3.connect(config.DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


def init() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)


# --- sessions ----------------------------------------------------------------------------
def create_session(language: str | None, data: dict) -> str:
    sid = uuid.uuid4().hex
    with connect() as conn:
        conn.execute(
            "INSERT INTO sessions (id, language, state, slots_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (sid, language, data.get("state", "COLLECTING"), json.dumps(data, ensure_ascii=False),
             now().isoformat(timespec="seconds")),
        )
    return sid


def get_session(sid: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (sid,)).fetchone()
    if not row:
        return None
    data = json.loads(row["slots_json"])
    data.update(id=row["id"], language=row["language"], state=row["state"])
    return data


def save_session(session: dict) -> None:
    data = {k: v for k, v in session.items() if k not in ("id",)}
    with connect() as conn:
        conn.execute(
            "UPDATE sessions SET language = ?, state = ?, slots_json = ? WHERE id = ?",
            (session.get("language"), session["state"], json.dumps(data, ensure_ascii=False), session["id"]),
        )


# --- visits ------------------------------------------------------------------------------
VISIT_FIELDS = ("complaint", "duration_days", "department", "status", "is_emergency")
PATIENT_FIELDS = ("name", "age", "gender", "phone", "location", "abha_number")


def create_visit(session: dict, slots: dict, department: str, is_emergency: bool,
                 red_flags: list[str], needs_review: list[str]) -> dict:
    """Insert patient + visit and allocate the next token for (department, today) atomically."""
    day = now().date().isoformat()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO patients (name, age, gender, phone, location, abha_number) VALUES (?, ?, ?, ?, ?, ?)",
            tuple(slots.get(f) for f in PATIENT_FIELDS),
        )
        patient_id = cur.lastrowid
        token_no = conn.execute(
            "SELECT COALESCE(MAX(token_no), 0) + 1 FROM visits WHERE department = ? AND day = ?",
            (department, day),
        ).fetchone()[0]
        cur = conn.execute(
            """INSERT INTO visits (patient_id, session_id, language, complaint, duration_days, department,
                   is_emergency, red_flags_json, token_no, day, needs_review_json, transcript_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (patient_id, session.get("id"), session.get("language"), slots.get("complaint"),
             slots.get("duration_days"), department, int(is_emergency), json.dumps(red_flags),
             token_no, day, json.dumps(needs_review), json.dumps(session.get("transcript", []), ensure_ascii=False),
             now().isoformat(timespec="seconds")),
        )
        visit_id = cur.lastrowid
    return get_visit(visit_id)


def _visit_row(row: sqlite3.Row) -> dict:
    v = dict(row)
    v["is_emergency"] = bool(v["is_emergency"])
    v["red_flags"] = json.loads(v.pop("red_flags_json"))
    v["needs_review"] = json.loads(v.pop("needs_review_json"))
    v["transcript"] = json.loads(v.pop("transcript_json"))
    v["token_label"] = token_label(v["department"], v["token_no"], v["is_emergency"])
    return v


VISIT_SELECT = """SELECT v.*, p.name, p.age, p.gender, p.phone, p.location, p.abha_number
                  FROM visits v JOIN patients p ON p.id = v.patient_id"""


def get_visit(visit_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(VISIT_SELECT + " WHERE v.id = ?", (visit_id,)).fetchone()
    return _visit_row(row) if row else None


def list_visits(day: str | None = None) -> list[dict]:
    day = day or now().date().isoformat()
    with connect() as conn:
        rows = conn.execute(VISIT_SELECT + " WHERE v.day = ? ORDER BY v.id", (day,)).fetchall()
    return [_visit_row(r) for r in rows]


def update_visit(visit_id: int, changes: dict) -> dict | None:
    """Staff corrections. Changing department re-allocates a token in the new queue."""
    visit = get_visit(visit_id)
    if not visit:
        return None
    patient = {k: v for k, v in changes.items() if k in PATIENT_FIELDS}
    vis = {k: v for k, v in changes.items() if k in VISIT_FIELDS}
    with connect() as conn:
        if patient:
            sets = ", ".join(f"{k} = ?" for k in patient)
            conn.execute(f"UPDATE patients SET {sets} WHERE id = ?", (*patient.values(), visit["patient_id"]))
        if "department" in vis and vis["department"] != visit["department"]:
            vis["token_no"] = conn.execute(
                "SELECT COALESCE(MAX(token_no), 0) + 1 FROM visits WHERE department = ? AND day = ?",
                (vis["department"], visit["day"]),
            ).fetchone()[0]
        if "is_emergency" in vis:
            vis["is_emergency"] = int(bool(vis["is_emergency"]))
        if patient or vis:
            reviewed = [f for f in visit["needs_review"] if f not in changes]
            vis["needs_review_json"] = json.dumps(reviewed)
        if vis:
            sets = ", ".join(f"{k} = ?" for k in vis)
            conn.execute(f"UPDATE visits SET {sets} WHERE id = ?", (*vis.values(), visit_id))
    return get_visit(visit_id)


DEPT_CODES = {
    "General Medicine": "GM", "Paediatrics": "PD", "Gynaecology": "GY", "Orthopaedics": "OR",
    "ENT": "EN", "Eye": "EY", "Skin": "SK", "Dental": "DN", "Psychiatry": "PS", "Emergency": "E",
}


def token_label(department: str, token_no: int, is_emergency: bool = False) -> str:
    if is_emergency or department == "Emergency":
        return f"E-{token_no}"
    return f"{DEPT_CODES.get(department, 'OPD')}-{token_no}"

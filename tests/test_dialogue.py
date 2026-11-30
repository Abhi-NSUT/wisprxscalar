from app import db, dialogue


def run(lang, *utterances, words=None):
    session = dialogue.new_session(lang)
    resp = None
    for u in utterances:
        resp = dialogue.turn(session, u, words)
    return session, resp


def test_one_shot_only_asks_missing():
    session, resp = run("hi", "Mera naam Ramesh hai, 45 saal, 3 din se bukhaar hai")
    assert resp["expected"] == "gender"


def test_full_flow_with_correction():
    session, resp = run("hi", "Mera naam Ramesh hai, 45 saal, 3 din se bukhaar hai", "aadmi", "nahi",
                        "Rampur", "nahi, umar 54 hai")
    assert resp["state"] == "CONFIRMING" and resp["slots"]["age"] == 54
    resp = dialogue.turn(session, "haan sahi hai")
    assert resp["state"] == "DONE"
    assert resp["visit"]["department"] == "General Medicine"
    assert resp["visit"]["token_no"] == 1


def test_emergency_creates_visit_immediately():
    session, resp = run("hi", "Suresh", "seene mein dard ho raha hai, saans nahi aa rahi")
    assert resp["state"] == "EMERGENCY"
    assert resp["visit"]["token_label"] == "E-1"
    visit = db.get_visit(resp["visit"]["id"])
    assert visit["is_emergency"] and "chest_pain" in visit["red_flags"]


def test_emergency_even_without_name():
    _, resp = run("hi", "mera beta behosh ho gaya")
    assert resp["state"] == "EMERGENCY"


def test_tokens_restart_per_department():
    for _ in range(2):
        _, r = run("en", "My name is Amit, 30 years, fever since 2 days", "male", "no", "Pune", "yes")
    _, d = run("en", "My name is Bina, 30 years, toothache since 2 days", "female", "no", "Pune", "yes")
    assert r["visit"]["token_no"] == 2 and d["visit"]["token_no"] == 1


def test_low_confidence_phone_is_reasked_once():
    session, resp = run("hi", "Mera naam Ramesh, 45 saal, 3 din se bukhaar", "aadmi")
    assert resp["expected"] == "phone"
    resp = dialogue.turn(session, "98765 43210", [{"w": "98765", "p": 0.3}, {"w": "43210", "p": 0.9}])
    assert resp["expected"] == "phone" and "phone" in resp["uncertain"]
    resp = dialogue.turn(session, "98765 43210", [{"w": "98765", "p": 0.95}, {"w": "43210", "p": 0.9}])
    assert resp["expected"] == "location" and resp["uncertain"] == []


def test_unanswered_required_slot_is_skipped_for_staff():
    session, resp = run("hi", "Ram", "bukhaar", "kal se", "hmm", "hmm")
    assert "age" in resp["skipped"]

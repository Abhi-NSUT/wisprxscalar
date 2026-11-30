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


def test_pause_mid_sentence_keeps_listening():
    session = dialogue.new_session("hi")
    resp = dialogue.turn(session, "मेरा नाम")
    assert resp["continue"] is True and resp["prompt"] == ""
    resp = dialogue.turn(session, "रमेश है, पैंतालीस साल")
    assert resp["continue"] is False
    assert resp["slots"]["name"] == "रमेश" and resp["slots"]["age"] == 45


def test_sentence_ending_in_aur_waits_for_the_rest():
    session = dialogue.new_session("hi")
    dialogue.turn(session, "Ramesh")
    resp = dialogue.turn(session, "bukhaar hai aur")
    assert resp["continue"] is True
    resp = dialogue.turn(session, "khansi bhi")
    assert "khansi" in resp["slots"]["complaint"]


def test_phone_read_slowly_in_two_parts():
    session = dialogue.new_session("hi")
    for t in ["Mera naam Ramesh, 45 saal, 3 din se bukhaar", "aadmi"]:
        resp = dialogue.turn(session, t)
    assert resp["expected"] == "phone"
    resp = dialogue.turn(session, "98765")
    assert resp["continue"] is True
    resp = dialogue.turn(session, "43210")
    assert resp["slots"]["phone"] == "9876543210"


def test_complete_answers_are_not_held_back():
    session = dialogue.new_session("hi")
    dialogue.turn(session, "Ramesh")
    resp = dialogue.turn(session, "bukhaar")
    assert resp["continue"] is False and resp["expected"] == "duration_days"
    resp = dialogue.turn(session, "3 din se")  # ends in "se" but is a full answer
    assert resp["continue"] is False


def test_emergency_is_never_held_back():
    session = dialogue.new_session("hi")
    resp = dialogue.turn(session, "seene mein dard hai aur")
    assert resp["state"] == "EMERGENCY"


def test_keeps_listening_at_most_twice():
    session = dialogue.new_session("hi")
    assert dialogue.turn(session, "mera naam")["continue"]
    assert dialogue.turn(session, "aur")["continue"]
    assert not dialogue.turn(session, "aur")["continue"]

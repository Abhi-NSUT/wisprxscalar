import pytest

from app.nlu_rules import extract


def test_one_shot_hinglish():
    s = extract("Mera naam Ramesh hai, 45 saal, 3 din se bukhaar hai").slots
    assert s == {"name": "Ramesh", "age": 45, "duration_days": 3, "complaint": "bukhaar"}


def test_one_shot_whisper_devanagari():
    s = extract("मेरा नाम रमेश है, पैंताली साल, तीन दिन से, बुखार है.").slots
    assert s == {"name": "रमेश", "age": 45, "duration_days": 3, "complaint": "बुखार"}


def test_one_shot_marathi():
    s = extract("माझं नाव सुनीता आहे, वय 40, दोन दिवसांपासून ताप आहे").slots
    assert s == {"name": "सुनीता", "age": 40, "duration_days": 2, "complaint": "ताप"}


def test_one_shot_english():
    assert extract("My name is Sunita. I am 32 years old.").slots == {"name": "Sunita", "age": 32}


@pytest.mark.parametrize("text,expected,slot,value", [
    ("Ramesh Kumar", "name", "name", "Ramesh Kumar"),
    ("ji mera naam Sita hai", "name", "name", "Sita"),
    ("45", "age", "age", 45),
    ("पैंतालीस", "age", "age", 45),
    ("umar 54 hai", None, "age", 54),
    ("मेरी उम्र 54 है", None, "age", 54),
    ("aadmi", "gender", "gender", "M"),
    ("महिला हूं", "gender", "gender", "F"),
    ("98765 43210", "phone", "phone", "9876543210"),
    ("+91 98765 43210", "phone", "phone", "9876543210"),
    ("Rampur gaon se aaya hoon", "location", "location", "Rampur"),
    ("main Sitapur se aaya hoon", None, "location", "Sitapur"),
    ("teen din", "duration_days", "duration_days", 3),
    ("kal se", "duration_days", "duration_days", 1),
    ("do hafte se", None, "duration_days", 14),
    ("2 saal se ghutne mein dard", None, "duration_days", 730),
    ("pet mein dard hai aur ulti", "complaint", "complaint", "pet mein dard aur ulti"),
])
def test_single_slots(text, expected, slot, value):
    assert extract(text, expected).slots.get(slot) == value


def test_years_since_is_duration_not_age():
    s = extract("2 saal se ghutne mein dard").slots
    assert "age" not in s


def test_phone_digits_are_not_age():
    s = extract("umar 45, phone 9876543210").slots
    assert s["age"] == 45 and s["phone"] == "9876543210"


def test_partial_phone_is_uncertain():
    x = extract("9876", "phone")
    assert x.slots["phone"] == "9876" and "phone" in x.uncertain


@pytest.mark.parametrize("text,intent", [
    ("haan sahi hai", "yes"), ("हाँव.", "yes"), ("होय", "yes"), ("yes", "yes"),
    ("nahi", "no"), ("theek nahi hai", "no"), ("नाही", "no"),
])
def test_intent(text, intent):
    assert extract(text).intent == intent


@pytest.mark.parametrize("text,expected", [("phone nahi hai", "phone"), ("pata nahi", "location")])
def test_skip_optional(text, expected):
    x = extract(text, expected)
    assert x.intent == "skip" and expected not in x.slots


@pytest.mark.parametrize("text", ["hmm", "nahi", "ji"])
def test_filler_is_not_a_complaint(text):
    assert "complaint" not in extract(text, "complaint").slots


@pytest.mark.parametrize("text", ["3 din se bukhaar", "mujhe bukhaar hai", "hmm"])
def test_symptom_is_not_a_name(text):
    assert "name" not in extract(text, "name").slots


@pytest.mark.parametrize("text,value", [("पुडुस.", "M"), ("अप्रुस", "M"), ("महीला", "F"), ("purus", "M"),
                                        ("mahela", "F")])
def test_misheard_gender(text, value):
    assert extract(text, "gender").slots.get("gender") == value


@pytest.mark.parametrize("text", ["nahi", "hmm", "haan", "pata nahi"])
def test_gender_not_guessed_from_filler(text):
    assert "gender" not in extract(text, "gender").slots


def test_gender_not_guessed_from_other_answers():
    assert "gender" not in extract("रंपुर से आयाहु", "gender").slots


@pytest.mark.parametrize("text", ["mera beta behosh ho gaya", "meri patni ko bukhaar hai", "माझा मुलगा आजारी आहे"])
def test_relations_are_not_names(text):
    assert "name" not in extract(text, "name").slots


@pytest.mark.parametrize("text,expected,slots", [
    ("माझं नाव सुनीता पाटील आहे, मी पंचेचाळीस वर्षांची आहे", None, {"name": "सुनीता पाटील", "age": 45}),
    ("मी नाशिकहून आलो", None, {"location": "नाशिक"}),
    ("शिरपूर गावातून आलो", "location", {"location": "शिरपूर"}),
    ("चार दिवसांपासून पोटात दुखतंय", None, {"duration_days": 4, "complaint": "पोटात दुखतंय"}),
    ("एका आठवड्यापासून खोकला आहे", None, {"duration_days": 7, "complaint": "खोकला"}),
    ("दोन वर्षांपासून गुडघा दुखतो", None, {"duration_days": 730, "complaint": "गुडघा दुखतो"}),
    ("नऊ आठ सात सहा पाच चार तीन दोन एक शून्य", "phone", {"phone": "9876543210"}),
    ("बासष्ट", "age", {"age": 62}),
])
def test_marathi(text, expected, slots):
    assert extract(text, expected).slots == slots

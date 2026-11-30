import pytest

from app.triage import department, red_flags


@pytest.mark.parametrize("text,flag", [
    ("seene mein dard ho raha hai, saans nahi aa rahi", "chest_pain"),
    ("सीने में दर्द हो रहा है, सास नहीं आरहीं", "breathlessness"),  # real Whisper output
    ("I have chest pain", "chest_pain"),
    ("सीने में दड़ हो रहा है, सास नहीं आरही.", "chest_pain"),  # Whisper wrote दर्द as दड़
    ("माझ्या छातीत दुखतंय", "chest_pain"),
    ("saans phool rahi hai", "breathlessness"),
    ("mera beta behosh ho gaya", "unconscious"),
    ("bahut khoon beh raha hai", "heavy_bleeding"),
    ("unka muh tedha ho gaya aur lakwa", "stroke_signs"),
    ("main pregnant hoon aur khoon aa raha hai", "pregnancy_bleeding"),
    ("keede maarne ki dawa pee li", "poisoning"),
    ("saanp ne kaata", "poisoning"),
    ("haath jal gaya garam tel se", "severe_burns"),
    ("mujhe aatmahatya ke khayal aate hain", "self_harm"),
])
def test_red_flags(text, flag):
    assert flag in red_flags(text)


@pytest.mark.parametrize("text", [
    "3 din se bukhaar hai", "daant mein dard", "ghutne mein dard", "khujli ho rahi hai",
    "pet mein dard", "doctor ko dikhana hai",
])
def test_no_false_alarm(text):
    assert red_flags(text) == []


@pytest.mark.parametrize("text,dept", [
    ("3 din se bukhaar hai", "General Medicine"),
    ("मला ताप आहे", "General Medicine"),
    ("mera daant dard kar raha hai", "Dental"),
    ("माझे दात दुखत आहेत", "Dental"),
    ("aankh se kam dikhta hai", "Eye"),
    ("doctor ko dikhana hai pet mein dard", "General Medicine"),
    ("ghutne mein dard", "Orthopaedics"),
    ("माझ्या गुडघ्यात दुखतंय", "Orthopaedics"),
    ("kaan mein dard", "ENT"),
    ("gala kharab hai", "ENT"),
    ("khujli ho rahi hai", "Skin"),
    ("periods time pe nahi aa rahe", "Gynaecology"),
    ("bachche ko 2 din se dast", "Paediatrics"),
    ("neend nahi aati tension hai", "Psychiatry"),
    ("kuch samajh nahi aa raha", "General Medicine"),
])
def test_department(text, dept):
    assert department(text) == dept


def test_children_go_to_paediatrics():
    assert department("bukhaar", age=6) == "Paediatrics"
    assert department("daant dard", age=6) == "Dental"

import pytest

from app.textnorm import digit_runs, normalize, numbers_to_digits


@pytest.mark.parametrize("text,expected", [
    ("nau aath saat chhe paanch chaar teen do ek shunya", "9876543210"),
    ("double nau aath triple saat", "998777"),
    ("९८७६५ ४३२१०", "9876543210"),
    ("नौ आठ सात छह पांच चार तीन दो एक शून्य", "9876543210"),
])
def test_phone_digits(text, expected):
    assert digit_runs(numbers_to_digits(text, numeric_context=True)) == [expected]


@pytest.mark.parametrize("text,expected", [
    ("पैंतालीस साल", "45 साल"),
    ("पैंताली साल", "45 साल"),          # Whisper's truncated spelling
    ("pachpan saal", "55 saal"),
    ("forty five years", "45 years"),
    ("das din se", "10 din se"),          # ambiguous word converted because a unit follows
    ("mere saath beta hai", "mere saath beta hai"),  # "saath" = with, not 60
    ("doctor ko dikha do", "doctor ko dikha do"),    # "do" = give
])
def test_numbers_in_context(text, expected):
    assert numbers_to_digits(text) == expected


def test_all_hindi_numbers_1_to_100():
    words = ("एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस "
             "इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस "
             "पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस "
             "सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ "
             "इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर "
             "पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी "
             "सत्तासी अट्ठासी नवासी नब्बे इक्यानबे बानबे तिरानबे चौरानबे पचानबे छियानबे सत्तानबे अट्ठानबे "
             "निन्यानबे सौ").split()
    assert len(words) == 100
    for value, word in enumerate(words, start=1):
        assert numbers_to_digits(word, numeric_context=True) == str(value), word


def test_normalize_variants():
    assert normalize("साँस") == normalize("सांस")
    assert normalize("लड़का") == "लडका"
    assert normalize("Hello, World!") == "hello world"

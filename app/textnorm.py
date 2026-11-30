"""Text normalization and spoken-number parsing for Hindi, English and Marathi.

Whisper writes Hindi/Marathi in Devanagari and Hinglish in either script, so every
table here has both romanized and Devanagari forms. Matching works on whitespace
tokens (Python's \\b is unreliable inside Devanagari words because vowel signs are
not "word" characters).
"""
from __future__ import annotations

import difflib
import re
import unicodedata

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def normalize(text: str) -> str:
    """Lowercase, unify Devanagari variants, turn punctuation into spaces."""
    text = unicodedata.normalize("NFC", text or "")
    text = text.translate(DEVANAGARI_DIGITS).lower()
    text = text.replace("ँ", "ं").replace("़", "")  # chandrabindu -> anusvara, drop nukta
    text = text.replace("ॉ", "ो").replace("ऍ", "ए")
    text = re.sub(r"[^\w\sऀ-ॿ]", " ", text)
    text = text.replace("।", " ").replace("॥", " ")
    return re.sub(r"\s+", " ", text).strip()


def tokens(text: str) -> list[str]:
    return normalize(text).split()


_pattern_cache: dict[str, re.Pattern] = {}


def _phrase_pattern(phrase: str) -> re.Pattern:
    pat = _pattern_cache.get(phrase)
    if pat is None:
        prefix = phrase.endswith("*")
        body = re.escape(normalize(phrase.rstrip("*")))
        pat = re.compile(r"(?<!\S)" + body + (r"\S*" if prefix else r"(?!\S)"))
        _pattern_cache[phrase] = pat
    return pat


def phrase_match(norm_text: str, phrase: str) -> str | None:
    """Whole-token phrase match on normalized text; a trailing '*' makes the last
    token a prefix. Returns the matched text as spoken, or None."""
    m = _phrase_pattern(phrase).search(norm_text)
    return m.group(0) if m else None


def phrase_in(norm_text: str, phrase: str) -> bool:
    return phrase_match(norm_text, phrase) is not None


def find_phrases(norm_text: str, phrases) -> list[str]:
    """Matched surface text for every phrase in `phrases` that occurs."""
    out: list[str] = []
    for p in phrases:
        m = phrase_match(norm_text, p)
        if m and m not in out:
            out.append(m)
    return out


# --- spoken numbers -------------------------------------------------------------

_HI_ROMAN = """
1 ek|ik 2 do|doo 3 teen|tin 4 char|chaar|chār 5 paanch|panch|paach 6 chhe|chhah|chah|che|chhai|chhey
7 saat|sat 8 aath|aat|ath 9 nau|nao|now 10 das|dus
11 gyarah|gyara|gyaarah 12 barah|bara|baarah 13 terah|tera 14 chaudah|chauda|chodah
15 pandrah|pandra|pundrah 16 solah|sola 17 satrah|satra|sattrah 18 atharah|athara|attharah
19 unnis|unees|unis 20 bees|bis 21 ikkis|ikkees 22 bais|baais|baees 23 teis|teyis 24 chaubis|chaubees
25 pachchis|pachis|pachees|pachchees 26 chhabbis|chhabbees 27 sattais|sattaees 28 athais|atthais|atthaees
29 unatis|untees|untis 30 tees|tis 31 ikattis|iktees|iktis 32 battis|battees 33 taintis|tetis|taintees
34 chauntis|chautis|chauntees 35 paintis|pentis|paintees 36 chhattis|chhattees 37 saintis|setis|saintees
38 adtis|artis|adtees 39 untalis|unchalis|untaalis 40 chalis|chaalis|chalees 41 iktalis|iktaalis
42 bayalis|bayaalis 43 taintalis|tetalis 44 chauvalis|chawalis|chauwalis 45 paintalis|pentalis|paintaalis
45 paintalees|pentalees 46 chhiyalis|chhiyaalis 47 saintalis|setalis 48 adtalis|artalis|adtaalis 49 unchas|unchaas
50 pachas|pachaas 51 ikyavan|ikyawan|ikyaavan 52 bavan|bawan|baavan 53 tirpan|tirepan 54 chauvan|chauwan|chauvvan
55 pachpan 56 chhappan 57 sattavan|sattawan 58 atthavan|atthawan|athavan 59 unsath|unsaath
60 saath 61 iksath|iksaath 62 basath|baasath 63 tirsath|tirsaath 64 chausath|chausaath
65 painsath|pensath 66 chhiyasath|chhiyaasath 67 sadsath|sarsath 68 adsath|arsath 69 unhattar
70 sattar 71 ikhattar|ikattar 72 bahattar 73 tihattar 74 chauhattar 75 pachattar|pachhattar
76 chhihattar|chhiyattar 77 sathattar|satattar|satahattar 78 athattar|athhattar 79 unasi|unaasi|unyasi
80 assi|assee 81 ikyasi|ikyaasi 82 bayasi|bayaasi 83 tirasi|tiraasi 84 chaurasi|chauraasi
85 pachasi|pachaasi 86 chhiyasi|chhiyaasi 87 sattasi|sattaasi 88 athasi|atthasi|atthaasi
89 navasi|nawasi|navaasi 90 nabbe|nabbe 91 ikyanve|ikyaanve 92 banve|baanve 93 tiranve|tiraanve
94 chauranve 95 pachanve|pachaanve 96 chhiyanve 97 sattanve 98 atthanve|athanve 99 ninyanve|ninanve
100 sau
"""

_HI_DEVA = """
एक दो तीन चार पांच|पाच छह|छः|छै|छे सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह|पन्द्रह सोलह सत्रह अठारह
उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस|अठाईस उनतीस तीस इकतीस बत्तीस
तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अडतीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चौवालीस|चवालीस
पैंतालीस छियालीस सैंतालीस अडतालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन
अट्ठावन|अठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सडसठ अडसठ उनहत्तर सत्तर इकहत्तर
बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी|उनासी अस्सी इक्यासी बयासी तिरासी
चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानबे|इक्यानवे बानबे|बानवे तिरानबे|तिरानवे
चौरानबे|चौरानवे पचानबे|पचानवे छियानबे|छियानवे सत्तानबे|सत्तानवे अट्ठानबे|अट्ठानवे निन्यानबे|निन्यानवे सौ
"""

# Marathi: 1-20 plus tens (higher compounds are rare in speech; Whisper usually emits digits).
_MR = """
1 एक 2 दोन|don 3 तीन 4 चार 5 पाच|paach 6 सहा|saha 7 सात 8 आठ 9 नऊ|nau 10 दहा|daha
11 अकरा|akra 12 बारा 13 तेरा 14 चौदा 15 पंधरा 16 सोळा|सोळा 17 सतरा 18 अठरा 19 एकोणीस 20 वीस|vees
30 तीस 40 चाळीस|chalis 50 पन्नास|pannas 60 साठ 70 सत्तर 80 ऐंशी|ainshi 90 नव्वद|navvad 100 शंभर|shambhar
"""

_EN_UNITS = {
    "zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_EN_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}

NUMBER_WORDS: dict[str, int] = {}


def _load_tables() -> None:
    parts = _HI_ROMAN.split()
    for value, forms in zip(parts[0::2], parts[1::2]):
        for form in forms.split("|"):
            NUMBER_WORDS[form.rstrip("_")] = int(value)
    for value, forms in enumerate(_HI_DEVA.split(), start=1):
        for form in forms.split("|"):
            NUMBER_WORDS[normalize(form)] = value
    parts = _MR.split()
    for value, forms in zip(parts[0::2], parts[1::2]):
        for form in forms.split("|"):
            NUMBER_WORDS.setdefault(normalize(form), int(value))
    NUMBER_WORDS.update(_EN_UNITS)
    for form in ("shunya", "shoonya", "शून्य", "जीरो", "ज़ीरो"):
        NUMBER_WORDS[normalize(form)] = 0


_load_tables()
_DEVA_KEYS = [k for k in NUMBER_WORDS if re.search(r"[\u0900-\u097F]", k)]

# Words that only mean a number when a numeric answer is expected or a unit follows
# ("do" = give, "saath" = with, "tees" = a twinge of pain).
AMBIGUOUS = {"do", "दो", "saath", "sat", "now", "ik", "tin", "ath", "che", "tees", "tis", "bis",
             "das", "nau", "ek", "एक", "sau", "ho"}
UNITS = {
    "saal", "sal", "years", "year", "yrs", "yr", "baras", "varsh", "साल", "वर्ष", "बरस", "वर्षे", "वर्षांचा",
    "din", "dino", "days", "day", "दिन", "दिनों", "दिवस", "divas", "hafte", "hafta", "week", "weeks",
    "हफ्ते", "हफ्ता", "हफ्तों", "आठवडे", "आठवडा", "mahine", "mahina", "month", "months", "महीने", "महीना",
    "महिने", "महिना", "ghante", "hours", "घंटे", "तास",
}
REPEAT = {"double": 2, "डबल": 2, "triple": 3, "ट्रिपल": 3}


def _fuzzy_number(tok: str) -> int | None:
    """Close match for Whisper's misspelt Devanagari number words ("पैंताली" -> 45).

    Romanized words are not fuzzed: "paintalees" (45) sits too close to "paintees" (35).
    """
    if len(tok) < 4 or not re.search(r"[\u0900-\u097F]", tok):
        return None
    match = difflib.get_close_matches(tok, _DEVA_KEYS, n=1, cutoff=0.82)
    return NUMBER_WORDS[match[0]] if match else None


def numbers_to_digits(text: str, numeric_context: bool = False) -> str:
    """Replace spoken numbers with digits in normalized text.

    "nau aath double saat" -> "9 8 77"; "forty five saal" -> "45 saal".
    Ambiguous words are converted only when `numeric_context` is set.
    """
    out: list[str] = []
    toks = normalize(text).split()
    i = 0
    while i < len(toks):
        tok = toks[i]
        if tok in REPEAT and i + 1 < len(toks):
            nxt = toks[i + 1]
            digit = nxt if nxt.isdigit() and len(nxt) == 1 else NUMBER_WORDS.get(nxt)
            if digit is not None and int(digit) < 10:
                out.append(str(digit) * REPEAT[tok])
                i += 2
                continue
        if tok in _EN_TENS:
            value = _EN_TENS[tok]
            if i + 1 < len(toks) and toks[i + 1] in _EN_UNITS and 0 < _EN_UNITS[toks[i + 1]] < 10:
                value += _EN_UNITS[toks[i + 1]]
                i += 1
            out.append(str(value))
        elif tok in NUMBER_WORDS and (
            numeric_context or tok not in AMBIGUOUS or (i + 1 < len(toks) and toks[i + 1] in UNITS)
        ):
            out.append(str(NUMBER_WORDS[tok]))
        elif (numeric_context or (i + 1 < len(toks) and toks[i + 1] in UNITS)) and (
            (fuzzy := _fuzzy_number(tok)) is not None
        ):
            out.append(str(fuzzy))
        else:
            out.append(tok)
        i += 1
    return " ".join(out)


def digit_runs(text: str) -> list[str]:
    """Join consecutive all-digit tokens: '9 8 77 65 43210' -> ['987765543210']."""
    runs: list[str] = []
    current = ""
    for tok in text.split():
        if tok.isdigit():
            current += tok
        else:
            if current:
                runs.append(current)
            current = ""
    if current:
        runs.append(current)
    return runs

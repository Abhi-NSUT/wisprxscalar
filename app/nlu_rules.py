"""Offline, rule-based slot extraction (used when no LLM key is set, and alongside it).

`extract(text, expected_slot)` returns only what the patient actually said. The slot
the kiosk just asked about (`expected_slot`) lets bare answers like "45" or "Ramesh"
be understood; without it, the extractor needs a cue ("umar 45", "mera naam Ramesh").
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from app import triage
from app.textnorm import digit_runs, find_phrases, normalize, numbers_to_digits

SLOTS = ["name", "age", "gender", "phone", "location", "complaint", "duration_days", "abha_number"]
REQUIRED = ["name", "age", "gender", "complaint"]
OPTIONAL = ["phone", "location", "duration_days"]
NUMERIC = {"age", "phone", "duration_days", "abha_number"}


@dataclass
class Extraction:
    slots: dict = field(default_factory=dict)
    uncertain: set = field(default_factory=set)
    intent: str | None = None  # "yes" | "no" | "skip" | None
    symptoms: list = field(default_factory=list)


# --- yes / no / skip -----------------------------------------------------------------
NO_WORDS = {"nahi", "nahin", "nahee", "nai", "na", "no", "nope", "galat", "wrong", "incorrect",
            "नहीं", "नही", "ना", "गलत", "नाही", "nahi hai", "not"}
YES_WORDS = {"haan", "han", "haa", "ha", "haanji", "hanji", "ji", "jee", "yes", "yeah", "yep", "ya",
             "correct", "right", "sahi", "सही", "theek", "thik", "ठीक", "ok", "okay", "ओके", "हां", "हा",
             "जी", "होय", "hoy", "ho", "हो", "barobar", "बरोबर", "bilkul", "बिल्कुल", "बिलकुल", "sure"}
SKIP_PHRASES = ["pata nahi", "nahi pata", "malum nahi", "maloom nahi", "पता नहीं", "नहीं पता",
                "मालूम नहीं", "don t know", "dont know", "do not know", "skip", "nahi hai", "नहीं है",
                "no phone", "phone nahi", "माहित नाही", "माहीत नाही", "नाही", "nahi", "नहीं", "no",
                "not available", "none", "kuch nahi", "कुछ नहीं"]


def intent(text: str) -> str | None:
    toks = normalize(text).split()
    if not toks:
        return None
    if any(t in NO_WORDS for t in toks):
        return "no"
    if any(t in YES_WORDS or (t.startswith("हां") and len(t) <= 4) for t in toks):
        return "yes"
    return None


# --- name ----------------------------------------------------------------------------
NAME_TRIGGERS = ["mera naam", "meraa naam", "mera nam", "mera name", "मेरा नाम", "my name is",
                 "my name", "name is", "माझं नाव", "माझे नाव", "माझ नाव", "maza nav", "majha nav",
                 "majha naav", "maza naav", "मेरा नाम है"]
LOOSE_TRIGGERS = ["naam", "नाम", "name", "नाव", "i am", "i m", "this is", "main", "मैं", "मी"]
NAME_STOP = {
    "hai", "he", "h", "hain", "है", "हैं", "aur", "और", "ani", "आणि", "umar", "umr", "age", "उम्र", "वय",
    "saal", "years", "mera", "meri", "mere", "मेरा", "मेरी", "मेरे", "phone", "mobile", "number", "नंबर",
    "se", "से", "ko", "को", "aahe", "आहे", "ahe", "i", "am", "from", "and", "my", "is", "ji", "जी",
    "naam", "नाम", "name", "नाव", "mujhe", "मुझे", "hoon", "hu", "हूं", "हूँ", "main", "मैं", "मी",
    "sir", "madam", "the", "a", "ka", "ki", "का", "की", "it", "s", "its", "maza", "majha", "माझं", "माझे",
    "माझा", "माझी", "mazi", "majhi", "मला", "mala", "आजारी", "बीमार",
}
RELATIONS = {"beta", "beti", "bachcha", "bachchi", "baccha", "bacche", "bachche", "patni", "pati", "biwi",
             "maa", "mummy", "papa", "pitaji", "mataji", "bhai", "behen", "bahan", "dada", "dadi", "nana",
             "nani", "chacha", "chachi", "sasur", "saas", "बेटा", "बेटी", "बच्चा", "बच्ची", "पत्नी", "पति", "मां",
             "पापा", "भाई", "बहन", "दादा", "दादी", "नाना", "नानी", "son", "daughter", "wife", "husband",
             "mother", "father", "brother", "sister", "मुलगा", "मुलगी", "बायको", "नवरा", "आई", "बाबा"}
NOT_NAMES = NO_WORDS | YES_WORDS | RELATIONS | {"hmm", "hm", "hmmm", "umm", "um", "uh", "uhh", "aa", "ah", "हम्म",
                                    "achha", "acha", "accha", "अच्छा", "hello", "हेलो", "bimar", "बीमार", "suffering", "having", "feeling", "sick", "ill",
                                    "not", "very", "male", "female", "patient", "doctor", "fine"}


def _is_name_token(tok: str) -> bool:
    if tok in NAME_STOP or tok in NOT_NAMES or any(c.isdigit() for c in tok) or len(tok) < 2:
        return False
    return not triage.symptom_terms(tok)


def _take_name(tokens: list[str]) -> str | None:
    words: list[str] = []
    for tok in tokens:
        if not _is_name_token(tok):
            break
        words.append(tok)
        if len(words) == 3:
            break
    if not words:
        return None
    name = " ".join(words)
    return name.title() if name.isascii() else name


def _after(norm: str, trigger: str) -> list[str] | None:
    m = re.search(r"(?<!\S)" + re.escape(normalize(trigger)) + r"(?!\S)", norm)
    return norm[m.end():].split() if m else None


def extract_name(norm: str, expected: str | None) -> str | None:
    for trig in NAME_TRIGGERS:
        rest = _after(norm, trig)
        if rest is not None:
            while rest and rest[0] in ("hai", "है", "is", "आहे"):  # "mera naam hai Ramesh"
                rest = rest[1:]
            name = _take_name(rest)
            if name:
                return name
    if expected == "name":
        for trig in LOOSE_TRIGGERS:
            rest = _after(norm, trig)
            if rest:
                name = _take_name(rest)
                if name:
                    return name
        toks = [t for t in norm.split() if t not in NAME_STOP]
        return _take_name(toks)
    return None


# --- age / duration / phone ------------------------------------------------------------
AGE_CUES = r"(?:umar|umr|umra|age|aayu|vay|उम्र|उमर|आयु|वय|उम्र है)"
YEAR_UNITS = r"(?:saal|sal|years?|yrs?|varsh|baras|साल|वर्ष|बरस|वर्षे|वर्षांच\S*|वर्षाच\S*)"
SINCE = r"(?:se|से|pasun|पासून|since|from|हून)"


def extract_age(num: str, expected: str | None) -> int | None:
    m = re.search(AGE_CUES + r"\s+(?:\S+\s+){0,2}?(\d{1,3})(?!\d)", num)
    if not m:
        m = re.search(r"(?<!\S)(\d{1,3})\s+" + YEAR_UNITS + r"(?!\S)(?!\s+" + SINCE + r"(?!\S))", num)
    if not m and expected == "age":
        nums = [int(x) for x in re.findall(r"(?<!\S)(\d{1,3})(?!\S)", num)]
        m_val = next((n for n in nums if 0 < n <= 120), None)
        return m_val
    if m:
        value = int(m.group(1))
        return value if 0 < value <= 120 else None
    return None


DURATION_PATTERNS = [
    (r"(\d{1,3})\s+(?:din|dino|dinon|days?|दिन|दिनों|दिवस\S*|divas)", 1),
    (r"(\d{1,2})\s+(?:hafte|hafton|hafta|weeks?|हफ्ते|हफ्ता|हफ्तों|आठवड\S*)", 7),
    (r"(\d{1,2})\s+(?:mahine|mahina|mahino|months?|महीने|महीना|महीनों|महिन\S*)", 30),
    (r"(\d{1,2})\s+वर्ष\S*पासून", 365),
    (r"(\d{1,2})\s+" + YEAR_UNITS + r"\s+" + SINCE + r"(?!\S)", 365),
    (r"(\d{1,2})\s+(?:ghante|ghanta|hours?|घंटे|घंटा|तास)", 0),
]
RELATIVE_DAYS = [
    (["kal se", "कल से", "kal raat se", "कल रात से", "since yesterday", "yesterday", "काल पासून",
      "kaal pasun", "कालपासून"], 1),
    (["parso se", "परसों से", "parson se", "परवा पासून", "day before yesterday"], 2),
    (["aaj se", "aaj subah", "आज सुबह", "आज से", "since morning", "today", "आज सकाळ*", "aaj hi"], 0),
    (["hafte bhar", "हफ्ते भर", "ek hafte", "a week", "one week", "एका आठवड्या*", "आठवडाभर*"], 7),
    (["mahine bhar", "महीने भर", "a month", "one month", "एका महिन्या*", "महिनाभर*"], 30),
]


def extract_duration(num: str, norm: str, expected: str | None) -> int | None:
    for pattern, factor in DURATION_PATTERNS:
        m = re.search(r"(?<!\S)" + pattern, num)
        if m:
            return int(m.group(1)) * factor
    for phrases, days in RELATIVE_DAYS:
        if find_phrases(norm, phrases):
            return days
    if expected == "duration_days":
        m = re.search(r"(?<!\S)(\d{1,3})(?!\S)", num)
        if m:
            return int(m.group(1))
    return None


PHONE_CUES = ["phone", "mobile", "number", "नंबर", "फोन", "मोबाइल", "nambar", "contact"]


def extract_phone(text: str, norm: str, expected: str | None) -> tuple[str | None, bool]:
    """Returns (phone, uncertain)."""
    if expected != "phone" and not find_phrases(norm, PHONE_CUES):
        num = numbers_to_digits(text)
    else:
        num = numbers_to_digits(text, numeric_context=True)
    for run in digit_runs(num):
        if len(run) == 12 and run.startswith("91"):
            run = run[2:]
        elif len(run) == 11 and run.startswith("0"):
            run = run[1:]
        if len(run) == 10 and run[0] in "6789":
            return run, False
    if expected == "phone":
        runs = sorted(digit_runs(num), key=len, reverse=True)
        if runs and len(runs[0]) >= 4:
            return runs[0], True  # partial / malformed: keep it, re-ask
    return None, False


def extract_abha(text: str, norm: str, expected: str | None) -> str | None:
    if expected != "abha_number" and not find_phrases(norm, ["abha", "आभा", "health id"]):
        return None
    for run in digit_runs(numbers_to_digits(text, numeric_context=True)):
        if len(run) == 14:
            return f"{run[:2]}-{run[2:6]}-{run[6:10]}-{run[10:]}"
    return None


# --- gender ----------------------------------------------------------------------------
MALE = ["male", "man", "purush", "पुरुष", "पुरूष", "aadmi", "admi", "आदमी", "mard", "मर्द", "ladka",
        "लडका", "gents", "boy", "mulga", "मुलगा", "beta", "बेटा", "pati", "पति", "husband", "nar"]
FEMALE = ["female", "woman", "lady", "mahila", "महिला", "aurat", "औरत", "stri", "स्त्री", "ladki",
          "लडकी", "ladies", "बाई", "mulgi", "मुलगी", "beti", "बेटी", "girl", "patni", "पत्नी", "wife",
          "औरत हूं", "bai", "zanana"]


def extract_gender(norm: str, expected: str | None) -> str | None:
    male = find_phrases(norm, MALE)
    female = find_phrases(norm, FEMALE) or find_phrases(norm, triage.PREGNANT)
    if female and not male:
        return "F"
    if male and not female:
        return "M"
    if expected == "gender":
        toks = norm.split()
        if toks and toks[0] in ("m", "एम"):
            return "M"
        if toks and toks[0] in ("f", "एफ"):
            return "F"
        # A two-way answer: for a one- or two-word reply, take the clearly closer gender word
        # even if Whisper misheard it ("पुडुस"/"अप्रुस" -> पुरुष). Longer replies are about
        # something else ("रंपुर से आया हूं") and never guessed from.
        if len(toks) > 2 or any(t in NO_WORDS for t in toks):
            return None
        best = {"M": 0.0, "F": 0.0}
        for tok in toks:
            if len(tok) < 3 or tok in YES_WORDS or tok in NOT_NAMES:
                continue
            for words, value in ((MALE, "M"), (FEMALE, "F")):
                for w in words:
                    best[value] = max(best[value], difflib.SequenceMatcher(None, tok, normalize(w)).ratio())
        winner = max(best, key=best.get)
        loser = "F" if winner == "M" else "M"
        if best[winner] >= 0.5 and best[winner] - best[loser] >= 0.15:
            return winner
    return None


# --- location --------------------------------------------------------------------------
PLACE_WORDS = {"gaon", "gaav", "gav", "village", "गांव", "गाव", "गाँव", "shahar", "शहर", "city", "town",
               "jila", "जिला", "district", "जिल्हा", "taluka", "तालुका", "mohalla", "मोहल्ला"}
LOC_FILLER = NAME_STOP | PLACE_WORDS | {"aaya", "aayi", "aaye", "aai", "aya", "ayi", "आया", "आई", "आए",
                                        "आयी", "rehta", "rehti", "rahta", "rahti", "रहता", "रहती", "live",
                                        "in", "mein", "में", "hoon", "come", "came", "राहतो", "राहते",
                                        "आलो", "आले", "आली", "आहोत", "वरून", "varun", "ka", "ki", "का", "की",
                                        "मी", "आहे", "गावातून", "गावाहून", "गावचा", "गावची", "गावात"}
LOCATION_PATTERNS = [
    r"(\S+(?:\s\S+)?)\s+(?:se|से)\s+(?:aaya|aayi|aaye|aai|aya|ayi|आया|आई|आए|आयी|aaye\s+hain)",
    r"(?:gaon|gaav|village|गांव|गाव|शहर|shahar|city)\s+(?:ka\s+naam\s+|का\s+नाम\s+)?(\S+)",
    r"(\S+)\s+(?:gaon|gaav|village|गांव|गाव|शहर|shahar|city|जिला|jila)(?!\S)",
    r"(?:from|i\s+live\s+in|live\s+in)\s+(\S+(?:\s\S+)?)",
    r"(\S+)\s+(?:mein|में)\s+(?:rehta|rehti|rahta|rahti|रहता|रहती)",
    r"(\S+)\s*(?:वरून|varun|हून)(?!\S)",
    r"(?<!\S)(\S{2,}?)(?:हून|वरून|मधून|गावातून|गावाहून)(?!\S)",  # Marathi suffix: "नाशिकहून"
    r"(\S+)\s+(?:गावातून|गावाहून|गावचा|गावची|गावात)(?!\S)",
    r"(\S+)\s+(?:mein|में|मध्ये|madhe)\s+(?:rehte|रहते|राहतो|राहते)",
]


def _clean_place(chunk: str) -> str | None:
    words = [t for t in chunk.split() if t not in LOC_FILLER and not t.isdigit()
             and not triage.symptom_terms(t)]
    if not words:
        return None
    place = " ".join(words[:4])
    return place.title() if place.isascii() else place


def extract_location(norm: str, expected: str | None) -> str | None:
    for pattern in LOCATION_PATTERNS:
        m = re.search(pattern, norm)
        if m:
            place = _clean_place(m.group(1))
            if place:
                return place
    if expected == "location":
        return _clean_place(norm)
    return None


# --- complaint -------------------------------------------------------------------------
COMPLAINT_FILLER = {"mujhe", "मुझे", "meri", "मेरी", "takleef", "तकलीफ", "hai", "है", "problem", "मला",
                    "ji", "जी", "doctor", "sahab", "साहब", "aahe", "आहे", "त्रास", "होतोय", "होत", "माझ्या",
                    "माझे", "माझा", "माझी"}


FILLER = {"hmm", "hm", "hmmm", "umm", "um", "uh", "uhh", "aa", "ah", "achha", "acha", "ok", "okay", "हम्म",
          "हां", "haan", "ji", "जी", "accha", "अच्छा", "matlab", "मतलब", "ki", "ke", "wo", "वो"}


def extract_complaint(text: str, norm: str, expected: str | None, symptoms: list[str]) -> str | None:
    if expected == "complaint":
        cleaned = [t for t in norm.split() if t not in COMPLAINT_FILLER]
        if symptoms or any(t not in FILLER and t not in NO_WORDS for t in cleaned):
            return " ".join(cleaned) or None
        return None
    if not symptoms:
        return None
    # keep the patient's own phrase: span from the first to the last symptom word
    starts = [norm.find(s) for s in symptoms]
    ends = [norm.find(s) + len(s) for s in symptoms]
    span = norm[min(starts):max(ends)]
    if len(span.split()) <= 8:
        return span
    return " ".join(symptoms)


# --- entry point -------------------------------------------------------------------------
def extract(text: str, expected: str | None = None) -> Extraction:
    norm = normalize(text)
    out = Extraction(intent=intent(text), symptoms=triage.symptom_terms(text))
    if not norm:
        return out
    if find_phrases(norm, SKIP_PHRASES) and expected in OPTIONAL + ["abha_number"]:
        out.intent = "skip"
    num = numbers_to_digits(text, numeric_context=expected in NUMERIC)

    phone, phone_uncertain = extract_phone(text, norm, expected)
    abha = extract_abha(text, norm, expected)
    # strip phone/ABHA digits before looking for age so "98765..." never becomes an age
    num_for_age = num
    for run in digit_runs(num):
        if len(run) >= 8:
            num_for_age = num_for_age.replace(run, " ")
    if phone:
        num_for_age = num_for_age.replace(phone, " ")

    candidates = {
        "name": extract_name(norm, expected),
        "age": extract_age(num_for_age, expected if expected == "age" else None),
        "gender": extract_gender(norm, expected),
        "phone": phone,
        "location": extract_location(norm, expected),
        "duration_days": extract_duration(num_for_age, norm, expected),
        "abha_number": abha,
        "complaint": extract_complaint(text, norm, expected, out.symptoms),
    }
    # a bare answer to a numeric question shouldn't also be read as something else
    if expected == "duration_days" and candidates["age"] is not None and "duration_days" in candidates:
        candidates["age"] = None
    if out.intent == "skip":
        candidates[expected] = None
    out.slots = {k: v for k, v in candidates.items() if v not in (None, "")}
    if phone and phone_uncertain:
        out.uncertain.add("phone")
    return out

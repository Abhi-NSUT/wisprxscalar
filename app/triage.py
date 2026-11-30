"""OPD department routing and emergency red flags (offline keyword rules).

Rules ALWAYS run, even when an LLM is configured. They deliberately over-triage:
"saans nahi aa rahi" contains a negation but *is* a red flag, so there is no naive
negation handling. Staff can clear a false emergency from the dashboard.

Keywords cover Hindi, Hinglish/English and Marathi, in Devanagari and romanized form,
including spellings Whisper actually produces (e.g. "सास नहीं" for "साँस नहीं").
A trailing "*" makes a keyword a prefix match.
"""
from __future__ import annotations

from app.textnorm import find_phrases, normalize

DEPARTMENTS = [
    "General Medicine", "Paediatrics", "Gynaecology", "Orthopaedics",
    "ENT", "Eye", "Skin", "Dental", "Psychiatry",
]
EMERGENCY = "Emergency"

# Shared building blocks -----------------------------------------------------------
PREGNANT = [
    "pregnant", "pregnancy", "garbhvati", "garbhavati", "गर्भवती", "garbh", "गर्भ", "pet se hoon",
    "pet se hu", "pet se hai", "पेट से हूं", "पेट से हूँ", "पेट से है", "pair bhari", "पैर भारी",
    "गरोदर", "garodar", "डिलीवरी", "delivery", "mahine ki pregnant",
]
BLOOD = ["khoon", "khun", "खून", "bleeding", "blood", "रक्त", "rakt*", "रक्तस्राव", "spotting"]

DEPARTMENT_KEYWORDS: dict[str, list[str]] = {
    "General Medicine": [
        "bukhar", "bukhaar", "bukhār", "बुखार", "fever", "ताप", "taap", "jwar", "ज्वर",
        "khansi", "khaansi", "खांसी", "खाँसी", "cough*", "खोकल*", "khokla",
        "jukam", "zukam", "जुकाम", "sardi", "सर्दी", "cold",
        "pet dard", "pet mein dard", "पेट दर्द", "पेट में दर्द", "pet", "पेट", "पोट*", "stomach*",
        "ulti", "उल्टी", "उलटी", "vomit*", "dast", "दस्त", "loose motion*", "diarrh*", "जुलाब",
        "kamzori", "कमजोरी", "weakness", "chakkar", "चक्कर", "dizz*", "thakan", "थकान",
        "sugar", "diabetes", "शुगर", "bp", "blood pressure", "बीपी",
        "sir dard", "sar dard", "सिर दर्द", "सिरदर्द", "headache", "डोकेदुखी", "sir", "सिर",
        "malaria", "मलेरिया", "typhoid", "टाइफाइड", "dengue", "डेंगू", "jaundice", "पीलिया", "piliya",
    ],
    "Paediatrics": [
        "bachcha", "bachche", "bachchi", "baccha", "bacche", "बच्चा", "बच्चे", "बच्ची", "baby",
        "child", "kid", "infant", "शिशु", "बाळ", "baal", "नवजात", "newborn",
    ],
    "Gynaecology": PREGNANT + [
        "period*", "mahwari", "mahavari", "माहवारी", "मासिक*", "masik", "mc", "पाळी", "pali",
        "safed pani", "सफेद पानी", "white discharge", "discharge", "bachchedani", "बच्चेदानी",
        "garbhashay", "गर्भाशय",
    ],
    "Orthopaedics": [
        "haddi", "हड्डी", "हाड*", "fracture", "फ्रैक्चर", "toot", "tut", "टूट*", "tooti", "tuti",
        "ghutna", "ghutne", "घुटना", "घुटने", "गुडघ*", "knee*", "kamar", "कमर", "कंबर",
        "back pain", "backache", "joint*", "jod", "jodon", "जोड", "जोडों", "सांध*", "moch", "मोच",
        "sprain", "kandha", "kandhe", "कंधा", "कंधे", "खांद*", "shoulder", "gardan", "गर्दन", "neck",
        "pair", "पैर", "पाय", "leg", "haath", "हाथ", "hand", "chot", "चोट", "injury", "gir gaya",
        "gir gayi", "गिर गया", "गिर गई",
    ],
    "ENT": [
        "kaan", "कान", "ear*", "naak", "नाक", "nose", "gala", "gale", "गला", "गले", "घसा",
        "ghasa", "throat", "tonsil*", "टॉन्सिल", "sunai", "सुनाई", "hearing", "awaaz", "आवाज",
        "nakseer", "नकसीर",
    ],
    "Eye": [
        "aankh", "aankhon", "aankhein", "aankhen", "ankh", "आंख", "आंखों", "आंखें", "आंखे", "eye*",
        "dikhai", "kam dikh*", "dikhta nahi", "dikhai nahi", "दिखाई", "कम दिख*", "दिखता नहीं",
        "dhundhla", "धुंधला", "chashma", "चश्मा", "motiyabind", "मोतियाबिंद", "cataract",
        "vision", "nazar", "नजर", "डोळ*", "dola", "dole",
    ],
    "Skin": [
        "khujli", "खुजली", "itch*", "rash*", "daad", "दाद", "phunsi", "फुंसी", "daane", "दाने",
        "chamdi", "चमडी", "skin", "twacha", "त्वचा", "safed daag", "सफेद दाग", "eczema", "allergy",
        "एलर्जी", "खाज", "khaj", "पुरळ", "fungal", "pimple*", "मुंहासे",
    ],
    "Dental": [
        "daant", "daat", "dant", "दांत", "दात", "tooth", "teeth", "toothache", "masoode", "masude",
        "मसूडे", "हिरड*", "दात*", "cavity", "dental", "daadh", "दाढ",
    ],
    "Psychiatry": [
        "neend nahi", "नींद नहीं", "neend na", "insomnia", "tension", "टेंशन", "depress*", "udaas",
        "उदास", "ghabrahat", "घबराहट", "anxiety", "anxious", "mann nahi lagta", "मन नहीं लगता",
        "dar lagta", "डर लगता", "stress", "तणाव", "आवाजें सुनाई", "nasha", "नशा", "sharab", "शराब",
    ],
}

# Each red flag is a list of alternatives; an alternative is a list of keyword groups
# that must ALL appear somewhere in the utterance.
CHEST = ["seena", "seene", "sina", "sine", "सीना", "सीने", "chhati", "chhaati", "chati", "छाती",
         "छातीत", "chest", "dil", "दिल", "heart"]
PAIN = ["dard", "dardh", "दर्द", "दरद", "दड", "pain*", "दुख*", "dukh*", "दुखत*", "वेदना", "jalan", "जलन", "bhari", "भारी",
        "dabav", "दबाव", "pressure", "kheench*", "खिंचाव", "दुखतंय", "दुखते"]

RED_FLAGS: dict[str, list[list[list[str]]]] = {
    "chest_pain": [
        [CHEST, PAIN],
        [["heart attack", "हार्ट अटैक", "हार्ट अटॅक", "dil ka daura", "दिल का दौरा"]],
    ],
    "breathlessness": [[[
        "saans nahi", "sans nahi", "saas nahi", "सांस नहीं", "सास नहीं", "साँस नहीं", "saans phool*",
        "sans phool*", "साँस फूल*", "सांस फूल*", "सास फूल*", "saans lene mein", "सांस लेने में",
        "सास लेने में", "saans ruk*", "सांस रुक*", "dam ghut*", "दम घुट*", "dam phool*", "दम फूल*",
        "दम लागत*", "breathless*", "can't breathe", "cant breathe", "cannot breathe", "not able to breathe",
        "difficulty breathing", "difficulty in breathing", "short of breath", "shortness of breath",
        "breathing problem", "श्वास घेता येत नाही", "श्वास लागत*", "श्वास नाही",
    ]]],
    "unconscious": [[[
        "behosh*", "बेहोश*", "unconscious", "hosh nahi", "होश नहीं", "hosh mein nahi", "होश में नहीं",
        "faint*", "बेशुद्ध*", "beshuddh*", "not responding", "jawab nahi de", "जवाब नहीं दे",
    ]]],
    "heavy_bleeding": [
        [[
            "bahut khoon", "khoon bahut", "बहुत खून", "खून बहुत", "khoon ruk nahi", "khoon nahi ruk",
            "खून रुक नहीं", "खून नहीं रुक", "heavy bleeding", "bleeding not stopping", "bleeding a lot",
            "खूप रक्त", "रक्त थांबत नाही", "khoon band nahi", "खून बंद नहीं", "khoon ki ulti", "खून की उल्टी",
        ]],
    ],
    "stroke_signs": [[[
        "lakwa", "lakva", "लकवा", "paralysis", "paralys*", "muh tedha", "munh tedha", "मुंह टेढा",
        "मुंह टेढ़ा", "chehra tedha", "चेहरा टेढा", "stroke", "स्ट्रोक", "ek taraf kamzori",
        "एक तरफ कमजोरी", "zubaan ladkhada*", "जुबान लडखडा*", "जबान लडखडा*", "अर्धांगवायू",
        "bol nahi pa", "बोल नहीं पा", "haath pair sunn", "हाथ पैर सुन्न",
    ]]],
    "pregnancy_bleeding": [[PREGNANT, BLOOD]],
    "poisoning": [[[
        "zeher", "zehar", "jahar", "jeher", "जहर", "विष", "poison*", "keede maarne", "kide marne",
        "कीडे मारने", "keetnashak", "कीटनाशक", "pesticide", "phenyl", "फिनाइल", "tezaab", "तेजाब",
        "saanp", "saap", "सांप", "साप", "snake bite", "snakebite", "bichhu", "बिच्छू", "overdose",
        "बहुत सारी गोलियां", "bahut saari goliyan",
    ]]],
    "severe_burns": [[[
        "jal gaya", "jal gayi", "jal gaye", "jal gai", "जल गया", "जल गई", "जल गए", "jala hua",
        "aag se", "aag lag", "आग से", "आग लग*", "burn*", "भाजल*", "bhajal*", "garam pani gir",
        "गरम पानी गिर", "करंट", "current laga", "electric shock",
    ]]],
    "self_harm": [[[
        "aatmahatya", "आत्महत्या", "suicid*", "marna chahta", "marna chahti", "मरना चाहता",
        "मरना चाहती", "jaan dena", "जान देना", "kill myself", "end my life",
    ]]],
}

RED_FLAG_LABELS = {
    "chest_pain": "Chest pain", "breathlessness": "Breathlessness", "unconscious": "Unconscious / fainting",
    "heavy_bleeding": "Heavy bleeding", "stroke_signs": "Stroke signs", "pregnancy_bleeding": "Pregnancy bleeding",
    "poisoning": "Poisoning / bite", "severe_burns": "Severe burns", "self_harm": "Self-harm risk",
}


def red_flags(text: str) -> list[str]:
    """Emergency red flags found in the utterance (rules; always run)."""
    norm = normalize(text)
    found = []
    for flag, alternatives in RED_FLAGS.items():
        for groups in alternatives:
            if all(find_phrases(norm, group) for group in groups):
                found.append(flag)
                break
    return found


def symptom_terms(text: str) -> list[str]:
    """Symptom keywords as they appear (fills `complaint` from a one-shot sentence)."""
    norm = normalize(text)
    groups = list(DEPARTMENT_KEYWORDS.values())
    groups += [g for alternatives in RED_FLAGS.values() for groups_ in alternatives for g in groups_]
    hits: list[str] = []
    for group in groups:
        for w in find_phrases(norm, group):
            if w not in hits:
                hits.append(w)
    # keep the longest phrases: drop "dard" when "pet dard" was matched
    hits = [h for h in hits if not any(h != o and h in o for o in hits)]
    return sorted(hits, key=norm.find)


# Bare body-part words count less than real symptoms ("pair" alone is weak evidence).
WEAK = {"pet", "पेट", "पोट", "sir", "सिर", "pair", "पैर", "पाय", "haath", "हाथ", "hand", "leg", "cold",
        "dil", "दिल", "heart", "discharge", "baal", "chot", "चोट"}


def department(text: str, age: int | None = None) -> str:
    """Pick the OPD department for a complaint; children under 14 go to Paediatrics."""
    norm = normalize(text)
    scores: dict[str, float] = {}
    for dept, words in DEPARTMENT_KEYWORDS.items():
        score = sum(0.5 if w in WEAK else 1.0 for w in find_phrases(norm, words))
        if dept == "Paediatrics":
            score *= 2  # "bachche ko dast" is a child's case first
        if score:
            scores[dept] = score
    if not scores:
        best = "General Medicine"
    else:
        top = max(scores.values())
        tied = [d for d in DEPARTMENTS if scores.get(d) == top]
        best = "General Medicine" if "General Medicine" in tied else tied[0]
    if age is not None and age < 14 and best in ("General Medicine", "Psychiatry"):
        best = "Paediatrics"
    return best

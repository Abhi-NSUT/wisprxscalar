"""Everything the kiosk says, per language (hi / en / mr), plus department names and rooms.

Hindi and Marathi prompts are in Devanagari because hi-IN / mr-IN browser voices read
Devanagari far better than romanized text.
"""
from __future__ import annotations

LANGS = ("hi", "en", "mr")

P = {
    "hi": {
        "greet": "नमस्ते! मैं आपकी ओपीडी पर्ची बनाऊंगा। आप एक साथ सब बता सकते हैं — नाम, उम्र और तकलीफ।",
        "ask_name": "आपका नाम क्या है?",
        "ask_age": "आपकी उम्र कितनी है?",
        "ask_gender": "आप पुरुष हैं या महिला?",
        "ask_complaint": "आपको क्या तकलीफ है?",
        "ask_duration_days": "यह तकलीफ कितने दिन से है?",
        "ask_phone": "अपना मोबाइल नंबर बताइए। नंबर नहीं है तो 'नहीं' बोलिए।",
        "ask_location": "आप किस गांव या शहर से आए हैं?",
        "reask": "माफ़ कीजिए, {field} साफ़ सुनाई नहीं दिया। {field} दोबारा बोलिए।",
        "didnt_hear": "माफ़ कीजिए, सुनाई नहीं दिया। फिर से बोलिए।",
        "readback": "{name} जी, उम्र {age} साल, {gender}। तकलीफ: {complaint}{duration}।{phone}{location} क्या यह सही है? हां या नहीं बोलिए।",
        "readback_duration": ", {n} दिन से",
        "readback_duration_1": ", कल से",
        "readback_duration_0": ", आज से",
        "readback_phone": " मोबाइल {phone}।",
        "readback_location": " {location} से।",
        "what_wrong": "क्या गलत है? सही जानकारी बोलिए, जैसे 'उम्र 54 है'।",
        "confirm_again": "क्या यह सही है? हां या नहीं बोलिए।",
        "done": "धन्यवाद। आपका टोकन नंबर {token} है। {dept} जाइए — {room}।",
        "emergency": "यह इमरजेंसी हो सकती है। तुरंत इमरजेंसी वार्ड जाइए। लाइन में मत रुकिए।",
        "M": "पुरुष", "F": "महिला", "unknown": "पता नहीं",
        "fields": {"name": "नाम", "age": "उम्र", "gender": "लिंग", "phone": "मोबाइल नंबर",
                   "location": "गांव", "complaint": "तकलीफ", "duration_days": "कितने दिन से"},
    },
    "en": {
        "greet": "Namaste! I will make your OPD slip. You can say everything at once — name, age and problem.",
        "ask_name": "What is your name?",
        "ask_age": "How old are you?",
        "ask_gender": "Are you male or female?",
        "ask_complaint": "What is your health problem?",
        "ask_duration_days": "Since how many days?",
        "ask_phone": "Please say your mobile number. If you don't have one, say 'no'.",
        "ask_location": "Which village or city have you come from?",
        "reask": "Sorry, I did not catch your {field} clearly. Please say your {field} again.",
        "didnt_hear": "Sorry, I could not hear you. Please say it again.",
        "readback": "{name}, age {age}, {gender}. Problem: {complaint}{duration}.{phone}{location} Is this correct? Say yes or no.",
        "readback_duration": ", for {n} days",
        "readback_duration_1": ", since yesterday",
        "readback_duration_0": ", since today",
        "readback_phone": " Mobile {phone}.",
        "readback_location": " From {location}.",
        "what_wrong": "What is wrong? Say the correct detail, for example 'age is 54'.",
        "confirm_again": "Is this correct? Say yes or no.",
        "done": "Thank you. Your token number is {token}. Please go to {dept} — {room}.",
        "emergency": "This may be an emergency. Go to the Emergency ward right now. Do not wait in the queue.",
        "M": "male", "F": "female", "unknown": "not known",
        "fields": {"name": "name", "age": "age", "gender": "gender", "phone": "mobile number",
                   "location": "village", "complaint": "problem", "duration_days": "number of days"},
    },
    "mr": {
        "greet": "नमस्कार! मी तुमची ओपीडी पावती बनवतो. तुम्ही सगळं एकदम सांगू शकता — नाव, वय आणि त्रास.",
        "ask_name": "तुमचं नाव काय आहे?",
        "ask_age": "तुमचं वय किती आहे?",
        "ask_gender": "तुम्ही पुरुष आहात की स्त्री?",
        "ask_complaint": "तुम्हाला काय त्रास होतोय?",
        "ask_duration_days": "हा त्रास किती दिवसांपासून आहे?",
        "ask_phone": "तुमचा मोबाईल नंबर सांगा. नंबर नसेल तर 'नाही' म्हणा.",
        "ask_location": "तुम्ही कोणत्या गावातून आलात?",
        "reask": "माफ करा, {field} नीट ऐकू आलं नाही. {field} पुन्हा सांगा.",
        "didnt_hear": "माफ करा, ऐकू आलं नाही. पुन्हा सांगा.",
        "readback": "{name}, वय {age}, {gender}. त्रास: {complaint}{duration}.{phone}{location} हे बरोबर आहे का? होय किंवा नाही म्हणा.",
        "readback_duration": ", {n} दिवसांपासून",
        "readback_duration_1": ", कालपासून",
        "readback_duration_0": ", आजपासून",
        "readback_phone": " मोबाईल {phone}.",
        "readback_location": " {location} येथून.",
        "what_wrong": "काय चुकलं? बरोबर माहिती सांगा, जसं 'वय 54 आहे'.",
        "confirm_again": "हे बरोबर आहे का? होय किंवा नाही म्हणा.",
        "done": "धन्यवाद. तुमचा टोकन नंबर {token} आहे. {dept} — {room}.",
        "emergency": "ही आपत्कालीन स्थिती असू शकते. लगेच इमर्जन्सी वॉर्डमध्ये जा. रांगेत थांबू नका.",
        "M": "पुरुष", "F": "स्त्री", "unknown": "माहीत नाही",
        "fields": {"name": "नाव", "age": "वय", "gender": "लिंग", "phone": "मोबाईल नंबर",
                   "location": "गाव", "complaint": "त्रास", "duration_days": "किती दिवस"},
    },
}

DEPT_NAMES = {
    "General Medicine": {"hi": "जनरल मेडिसिन", "en": "General Medicine", "mr": "जनरल मेडिसिन"},
    "Paediatrics": {"hi": "बाल रोग विभाग", "en": "Paediatrics", "mr": "बालरोग विभाग"},
    "Gynaecology": {"hi": "स्त्री रोग विभाग", "en": "Gynaecology", "mr": "स्त्रीरोग विभाग"},
    "Orthopaedics": {"hi": "हड्डी रोग विभाग", "en": "Orthopaedics", "mr": "अस्थिरोग विभाग"},
    "ENT": {"hi": "नाक कान गला विभाग", "en": "ENT", "mr": "कान नाक घसा विभाग"},
    "Eye": {"hi": "नेत्र रोग विभाग", "en": "Eye OPD", "mr": "नेत्ररोग विभाग"},
    "Skin": {"hi": "त्वचा रोग विभाग", "en": "Skin OPD", "mr": "त्वचारोग विभाग"},
    "Dental": {"hi": "दंत रोग विभाग", "en": "Dental OPD", "mr": "दंत विभाग"},
    "Psychiatry": {"hi": "मानसिक रोग विभाग", "en": "Psychiatry", "mr": "मानसोपचार विभाग"},
    "Emergency": {"hi": "इमरजेंसी वार्ड", "en": "Emergency ward", "mr": "इमर्जन्सी वॉर्ड"},
}

# Demo hospital layout: department -> (room, floor). Floor 0 = ground.
ROOMS = {
    "General Medicine": ("12", 1), "Paediatrics": ("5", 0), "Gynaecology": ("8", 0),
    "Orthopaedics": ("15", 1), "ENT": ("21", 2), "Eye": ("22", 2), "Skin": ("18", 1),
    "Dental": ("3", 0), "Psychiatry": ("25", 2), "Emergency": ("Emergency", 0),
}
FLOORS = {
    "hi": ["भूतल", "पहली मंज़िल", "दूसरी मंज़िल"],
    "en": ["ground floor", "first floor", "second floor"],
    "mr": ["तळमजला", "पहिला मजला", "दुसरा मजला"],
}
ROOM_WORD = {"hi": "कमरा नंबर {room}", "en": "Room {room}", "mr": "खोली क्रमांक {room}"}


def lang_or_default(lang: str | None) -> str:
    return lang if lang in LANGS else "hi"


def t(lang: str, key: str, **kw) -> str:
    return P[lang_or_default(lang)][key].format(**kw)


def dept_name(dept: str, lang: str) -> str:
    return DEPT_NAMES.get(dept, {}).get(lang_or_default(lang), dept)


def directions(dept: str, lang: str) -> str:
    lang = lang_or_default(lang)
    room, floor = ROOMS.get(dept, ROOMS["General Medicine"])
    if dept == "Emergency":
        return {"hi": "भूतल, मुख्य द्वार के पास", "en": "ground floor, next to the main gate",
                "mr": "तळमजला, मुख्य दरवाज्याजवळ"}[lang]
    return f"{ROOM_WORD[lang].format(room=room)}, {FLOORS[lang][floor]}"


def speak_phone(phone: str) -> str:
    """Space out digits so TTS reads them one by one."""
    return " ".join(phone)


def readback(lang: str, slots: dict) -> str:
    lang = lang_or_default(lang)
    duration = ""
    n = slots.get("duration_days")
    if n is not None:
        duration = t(lang, f"readback_duration_{n}" if n in (0, 1) else "readback_duration", n=n)
    phone = t(lang, "readback_phone", phone=speak_phone(slots["phone"])) if slots.get("phone") else ""
    location = t(lang, "readback_location", location=slots["location"]) if slots.get("location") else ""
    return t(
        lang, "readback",
        name=slots.get("name") or P[lang]["unknown"],
        age=slots.get("age") if slots.get("age") is not None else P[lang]["unknown"],
        gender=P[lang].get(slots.get("gender") or "unknown", P[lang]["unknown"]),
        complaint=slots.get("complaint") or P[lang]["unknown"],
        duration=duration, phone=phone, location=location,
    )

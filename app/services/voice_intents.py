"""Small, explainable phrase matcher for navigation and emergency voice commands."""

EMERGENCY_PHRASES = {
    "en": ("emergency", "help", "ambulance"),
    "hi": ("आपातकाल", "आपातकालीन मदद", "मदद", "एम्बुलेंस"),
    "te": ("అత్యవసరం", "సహాయం కావాలి", "అంబులెన్స్"),
    "bn": ("জরুরি অবস্থা", "সাহায্য চাই", "অ্যাম্বুলেন্স"),
    "gu": ("કટોકટી", "મદદ જોઈએ", "એમ્બ્યુલન્સ"),
    "kn": ("ತುರ್ತು ಪರಿಸ್ಥಿತಿ", "ಸಹಾಯ ಬೇಕು", "ಆಂಬ್ಯುಲೆನ್ಸ್"),
    "ml": ("അടിയന്തരാവസ്ഥ", "സഹായം വേണം", "ആംബുലൻസ്"),
    "mr": ("आणीबाणी", "मदत हवी", "रुग्णवाहिका"),
    "or": ("ଜରୁରୀକାଳୀନ", "ସାହାଯ୍ୟ ଦରକାର", "ଆମ୍ବୁଲାନ୍ସ"),
    "pa": ("ਐਮਰਜੈਂਸੀ", "ਮਦਦ ਚਾਹੀਦੀ", "ਐਂਬੂਲੈਂਸ"),
    "ta": ("அவசரம்", "உதவி வேண்டும்", "ஆம்புலன்ஸ்"),
    "ur": ("ہنگامی حالت", "مدد چاہیے", "ایمبولینس"),
}

NAVIGATION_PHRASES = {
    "en": {
        "medicines": ("open medicines", "my medicines", "medicine reminders"),
        "appointments": ("open my appointments", "open appointments", "go to appointments"),
        "emergency": ("open emergency", "emergency page"),
        "prescription": ("open prescription", "open my prescriptions", "my prescription"),
        "home": ("go home", "open home", "dashboard"),
        "help": ("open help", "help page"),
    },
    "hi": {
        "medicines": ("दवाएँ खोलें", "मेरी दवाएँ", "दवा की सूचना"),
        "appointments": ("मेरे अपॉइंटमेंट खोलें", "अपॉइंटमेंट खोलें"),
        "emergency": ("आपातकाल खोलें", "आपातकालीन सहायता खोलें"),
        "prescription": ("पर्चा खोलें", "मेरा पर्चा"),
        "home": ("घर खोलें", "मुखपृष्ठ खोलें"),
        "help": ("मदद खोलें", "सहायता खोलें"),
    },
    "te": {
        "medicines": ("మందులు తెరవండి", "నా మందులు", "మందుల గుర్తింపులు"),
        "appointments": ("నా అపాయింట్‌మెంట్లు తెరవండి", "అపాయింట్‌మెంట్లు తెరవండి"),
        "emergency": ("అత్యవసర సహాయం తెరవండి", "అత్యవసర పేజీ"),
        "prescription": ("ప్రిస్క్రిప్షన్ తెరవండి", "నా ప్రిస్క్రిప్షన్"),
        "home": ("హోమ్ తెరవండి", "డాష్‌బోర్డ్"),
        "help": ("సహాయం తెరవండి", "హెల్ప్ పేజీ"),
    },
    "bn": {"medicines": ("ওষুধ খুলুন", "আমার ওষুধ"), "emergency": ("জরুরি পৃষ্ঠা খুলুন",), "prescription": ("প্রেসক্রিপশন খুলুন",), "home": ("হোম খুলুন",), "help": ("সাহায্য পৃষ্ঠা খুলুন",)},
    "gu": {"medicines": ("દવા ખોલો", "મારી દવા"), "emergency": ("કટોકટી પાનું ખોલો",), "prescription": ("પ્રિસ્ક્રિપ્શન ખોલો",), "home": ("ઘર ખોલો",), "help": ("મદદ પાનું ખોલો",)},
    "kn": {"medicines": ("ಔಷಧಿ ತೆರೆಯಿರಿ", "ನನ್ನ ಔಷಧಿ"), "emergency": ("ತುರ್ತು ಪುಟ ತೆರೆಯಿರಿ",), "prescription": ("ಪ್ರಿಸ್ಕ್ರಿಪ್ಷನ್ ತೆರೆಯಿರಿ",), "home": ("ಮುಖಪುಟ ತೆರೆಯಿರಿ",), "help": ("ಸಹಾಯ ಪುಟ ತೆರೆಯಿರಿ",)},
    "ml": {"medicines": ("മരുന്നുകൾ തുറക്കുക", "എന്റെ മരുന്നുകൾ"), "emergency": ("അടിയന്തര പേജ് തുറക്കുക",), "prescription": ("കുറിപ്പടി തുറക്കുക",), "home": ("ഹോം തുറക്കുക",), "help": ("സഹായ പേജ് തുറക്കുക",)},
    "mr": {"medicines": ("औषधे उघडा", "माझी औषधे"), "emergency": ("आणीबाणी पान उघडा",), "prescription": ("प्रिस्क्रिप्शन उघडा",), "home": ("मुख्यपृष्ठ उघडा",), "help": ("मदत पान उघडा",)},
    "or": {"medicines": ("ଔଷଧ ଖୋଲନ୍ତୁ", "ମୋ ଔଷଧ"), "emergency": ("ଜରୁରୀ ପୃଷ୍ଠା ଖୋଲନ୍ତୁ",), "prescription": ("ପ୍ରେସକ୍ରିପସନ ଖୋଲନ୍ତୁ",), "home": ("ଘର ଖୋଲନ୍ତୁ",), "help": ("ସହାୟତା ପୃଷ୍ଠା ଖୋଲନ୍ତୁ",)},
    "pa": {"medicines": ("ਦਵਾਈਆਂ ਖੋਲ੍ਹੋ", "ਮੇਰੀਆਂ ਦਵਾਈਆਂ"), "emergency": ("ਐਮਰਜੈਂਸੀ ਪੰਨਾ ਖੋਲ੍ਹੋ",), "prescription": ("ਪਰਚੀ ਖੋਲ੍ਹੋ",), "home": ("ਘਰ ਖੋਲ੍ਹੋ",), "help": ("ਮਦਦ ਪੰਨਾ ਖੋਲ੍ਹੋ",)},
    "ta": {
        "medicines": ("மருந்துகளை திறக்கவும்", "என் மருந்துகள்"),
        "appointments": ("என் சந்திப்புகளைத் திற", "சந்திப்புகளைத் திறக்கவும்"),
        "emergency": ("அவசர பக்கத்தை திறக்கவும்",),
        "prescription": ("மருந்துச் சீட்டை திறக்கவும்",),
        "home": ("முகப்பை திறக்கவும்",),
        "help": ("உதவி பக்கத்தை திறக்கவும்",),
    },
    "ur": {"medicines": ("دوائیں کھولیں", "میری دوائیں"), "emergency": ("ہنگامی صفحہ کھولیں",), "prescription": ("نسخہ کھولیں",), "home": ("ہوم کھولیں",), "help": ("مدد کا صفحہ کھولیں",)},
}


def match_voice_intent(text: str, language: str) -> str | None:
    value = (text or "").casefold()
    code = (language or "en").split("-")[0].lower()
    nav = NAVIGATION_PHRASES.get(code, {})
    if any(phrase.casefold() in value for phrase in nav.get("help", ())):
        return "help"
    if any(phrase.casefold() in value for phrase in EMERGENCY_PHRASES.get(code, ())):
        return "emergency"
    for intent, phrases in NAVIGATION_PHRASES.get(code, {}).items():
        if any(phrase.casefold() in value for phrase in phrases):
            return intent
    return None

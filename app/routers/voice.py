"""Local voice guidance endpoints; browser audio is never received here."""
from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth import log_activity, require_any_authenticated
from app.database import get_db
from app.document_access import get_accessible_document
from app.models import HealthcareContent, User, VoiceInteraction, MedicationSchedule, Appointment
from app.routers.healthcare import EMERGENCY_SERVICES
from app.schemas import TTSRequest, VoiceQueryRequest
from app.services.sarvam_tts_service import (
    SarvamTTSError,
    sarvam_tts_status,
    synthesize_speech,
)
from app.services.multilingual_service import (
    TranslationUnavailable,
    get_translation_languages,
    translate_medical_text,
)
from app.services.ai_service import process_prescription_with_ai
from app.services.prescription_chat import answer_prescription_question
from app.services.text_safety import replace_legacy_worker_labels, strip_markdown
from app.services.voice_intents import match_voice_intent

router = APIRouter(prefix="/api/voice", tags=["Voice Healthcare Guidance"])

LOCALES = {
    "en": "en-IN", "hi": "hi-IN", "bn": "bn-IN", "gu": "gu-IN",
    "kn": "kn-IN", "ml": "ml-IN", "mr": "mr-IN", "or": "or-IN",
    "pa": "pa-IN", "ta": "ta-IN", "te": "te-IN", "ur": "ur-IN",
}

EMERGENCY_TERMS = {
    "chest_pain": (
        "chest pain", "chest hurts", "pain in my chest", "सीने में दर्द", "छाती में दर्द",
        "ఛాతి నొప్పి", "మార்பு வலி", "மார்பு வலி", "বুকে ব্যথা", "छातीत दुखणे",
    ),
    "breathing": (
        "difficulty breathing", "trouble breathing", "can't breathe", "cannot breathe", "breathless",
        "सांस लेने में दिक्कत", "सांस नहीं आ", "శ్వాస తీసుకోవడంలో ఇబ్బంది", "ఊపిరి ఆడటం లేదు",
        "மூச்சு விடுவதில் சிரமம்", "மூச்சுத்திணறல்", "শ্বাস নিতে কষ্ট", "শ্বাসকষ্ট",
        "श्वास घेण्यास त्रास", "श्वास घेता येत नाही",
    ),
    "unconscious": (
        "unconscious", "fainting", "fainted", "passed out", "बेहोश", "बेहोशी", "స్పృహ కోల్పోయ",
        "అపస్మారక", "மயக்கம்", "நினைவிழந்த", "অজ্ঞান", "অচেতন", "बेशुद्ध",
    ),
    "bleeding": (
        "heavy bleeding", "bleeding heavily", "bleeding a lot", "बहुत खून बह", "भारी रक्तस्राव",
        "ఎక్కువ రక్తస్రావం", "அதிக இரத்தப்போக்கு", "প্রচুর রক্তপাত", "खूप रक्तस्त्राव",
    ),
    "snake_bite": (
        "snake bite", "snakebite", "bitten by a snake", "सांप ने काट", "साँप ने काट",
        "పాము కాటు", "பாம்பு கடி", "সাপের কামড়", "साप चावला",
    ),
    "seizure": (
        "seizure", "convulsion", "having a fit", "दौरा", "मिर्गी का दौरा", "మూర్ఛ",
        "வலிப்பு", "খিঁচুনি", "झटके",
    ),
    "pregnancy_bleeding": (
        "pregnancy bleeding", "pregnant and bleeding", "bleeding while pregnant", "गर्भावस्था में खून",
        "गर्भवती को खून", "గర్భధారణ రక్తస్రావం", "கர்ப்பிணி இரத்தப்போக்கு", "গর্ভাবস্থায় রক্তপাত",
        "गर्भधारणेत रक्तस्राव",
    ),
    "burn": (
        "severe burn", "badly burned", "badly burnt", "गंभीर जलन", "बुरी तरह जल",
        "తీవ్రమైన కాలిన", "கடுமையான தீக்காயம்", "গুরুতর পোড়া", "गंभीर भाजले",
    ),
    "poisoning": (
        "poisoning", "swallowed poison", "drank poison", "poison", "ज़हर", "जहर",
        "విషం", "விஷம்", "বিষ", "विष",
    ),
}

PRESCRIPTION_TERMS = (
    "medicine", "medicines", "medication", "tablet", "drug", "dose", "dosage", "timing",
    "when should i take", "stop taking", "change my dose", "side effect", "allergy", "safe", "दवा", "गोली", "खुराक", "మందు", "మోతాదు", "மருந்து", "மாத்திரை",
    "ওষুধ", "মাত্রা", "औषध", "દવા", "માત્રા", "ಮದ್ದು", "ಮಾತ್ರೆ", "മരുന്ന്", "ഡോസ്",
    "ਔਸ਼ਧ", "ਦਵਾਈ", "دوائی", "خوراک",
)

TOPIC_TERMS = {
    "fever": ("fever", "temperature", "बुखार", "ज्वर", "జ్వరం", "காய்ச்சல்", "জ্বর", "ताप"),
    "diabetes": ("diabetes", "sugar", "blood glucose", "मधुमेह", "शुगर", "మధుమేహం", "நீரிழிவு", "ডায়াবেটিস", "मधुमेह"),
    "hygiene": ("hygiene", "clean water", "safe water", "wash hands", "sanitation", "स्वच्छता", "साफ पानी", "నీటి", "சுத்தம்", "পরিষ্কার", "स्वच्छ"),
    "pregnancy": ("pregnancy", "pregnant", "maternal", "गर्भावस्था", "गर्भवती", "గర్భం", "கர்ப்பம்", "গর্ভাবস্থা", "गर्भधारणा"),
    "child": ("child", "baby", "infant", "breastfeeding", "vaccine", "टीका", "बच्चे", "శిశువు", "குழந்தை", "শিশু", "बालक"),
    "diarrhea": ("diarrhea", "diarrhoea", "loose motion", "dehydration", "दस्त", "दस्त", "విరేచనాలు", "வயிற்றுப்போக்கு", "ডায়রিয়া", "जुलाब"),
    "blood_pressure": ("blood pressure", "hypertension", "बीपी", "रक्तचाप", "రక్తపోటు", "இரத்த அழுத்தம்", "রক্তচাপ", "रक्तदाब"),
}

HI_SAFETY = "कृपया अपने डॉक्टर या स्वास्थ्य कार्यकर्ता से पुष्टि करें।"
TE_SAFETY = "దయచేసి మీ డాక్టర్ లేదా ఆరోగ్య కార్యకర్తతో నిర్ధారించుకోండి."
TA_SAFETY = "தயவுசெய்து உங்கள் மருத்துவர் அல்லது சுகாதார பணியாளரிடம் உறுதிப்படுத்தவும்."
EN_SAFETY = "Please confirm with your doctor or healthcare worker."


def _repair_legacy_text(value: str | None) -> str:
    """Repair legacy UTF-8 strings that were decoded once as Latin-1."""
    text = value or ""
    if any(marker in text for marker in ("à¤", "à¦", "àª", "à²", "à´", "Ø")):
        try:
            return text.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return text
    return text


def _emergency_kind(transcript: str) -> str | None:
    if any(match_voice_intent(transcript, language) == "emergency" for language in LOCALES):
        return "general_emergency"
    lowered = transcript.casefold()
    matched = [kind for kind, terms in EMERGENCY_TERMS.items() if any(term.casefold() in lowered for term in terms)]
    if "pregnancy_bleeding" in matched:
        return "pregnancy_bleeding"
    return matched[0] if matched else None


def _is_prescription_question(transcript: str) -> bool:
    lowered = transcript.casefold()
    return any(term.casefold() in lowered for term in PRESCRIPTION_TERMS)


def _is_medication_change_question(transcript: str) -> bool:
    lowered = transcript.casefold()
    terms = (
        "stop", "discontinue", "change", "increase", "decrease", "reduce", "skip", "take more",
        "side effect", "allergy", "safe", "दवा बंद", "खुराक बदल", "दवा बदल", "दवा सुरक्षित",
        "నిలిపి", "ఆపేయ", "மருந்தை நிறுத்த", "மாத்திரை நிறுத்த", "ওষুধ বন্ধ", "মাত্রা বদল",
        "औषध बंद", "दवा थांबव", "દવા બંધ", "દવા બદલ", "ਦਵਾਈ ਬੰਦ", "دوائی بند",
    )
    return any(term.casefold() in lowered for term in terms)


def _hindi_prescription_answer(db: Session, user: User, transcript: str, result: dict[str, Any]) -> str:
    if _is_medication_change_question(transcript):
        return "मैं यह पुष्टि नहीं कर सकता कि दवा आपके लिए सुरक्षित है। दवा बंद करने या उसकी खुराक बदलने की सलाह न लें। कृपया अपने डॉक्टर या फार्मासिस्ट से बात करें।"
    document_id = result.get("document_id")
    if not document_id:
        return "कृपया पहले मेरे पर्चे में कोई पर्चा चुनें और उसका लिखा पाठ जाँचकर सहेजें। फिर मैं उसी पर्चे की जानकारी समझा सकता हूँ।"
    document = get_accessible_document(db, document_id, user)
    ocr = document.ocr_result
    if not ocr:
        return "इस दस्तावेज़ में अभी पढ़ा हुआ पाठ नहीं है। पहले पर्चे से पाठ निकालें।"
    if not ocr.is_verified:
        return "दवा की जानकारी पूछने से पहले कृपया मूल पर्चे से निकले पाठ को जाँचकर सहेजें।"

    analysis = process_prescription_with_ai((ocr.corrected_text or ocr.raw_text or "").strip(), document.id)
    medicines = analysis.get("identified_medicines") or []
    lowered = transcript.casefold()
    dose_question = any(term in lowered for term in (
        "dose", "dosage", "timing", "when", "खुराक", "मात्रा", "कितनी बार", "எவ்வளவு", "మోతాదు", "মাত্রা",
    ))
    if dose_question:
        frequency_hi = {
            "once daily": "दिन में एक बार", "twice daily": "दिन में दो बार",
            "three times daily": "दिन में तीन बार", "four times daily": "दिन में चार बार",
            "at bedtime": "सोने से पहले", "as needed (sos)": "ज़रूरत पर, डॉक्टर के निर्देश के अनुसार",
        }
        timing_hi = {"after meals": "खाने के बाद", "before meals": "खाने से पहले", "at night": "रात में"}
        lines = []
        for item in medicines:
            frequency = item.get("frequency") or ""
            timing = item.get("timing") or ""
            details = [item.get("dosage") or "खुराक पर्चे में स्पष्ट नहीं है"]
            if frequency:
                details.append(frequency_hi.get(frequency.casefold(), frequency))
            if timing:
                details.append(timing_hi.get(timing.casefold(), timing))
            lines.append(f"{item.get('name', 'दवा')}: {', '.join(details)}।")
        if not lines:
            return "इस जाँचे हुए पाठ में दवा या खुराक साफ़ नहीं पढ़ी जा सकी। कृपया डॉक्टर या स्वास्थ्य कार्यकर्ता से पूछें।"
        return "पर्चे में दर्ज जानकारी: " + " ".join(lines) + " दवा की खुराक खुद से न बदलें। अस्पष्ट जानकारी के लिए डॉक्टर या फार्मासिस्ट से पूछें।"

    if medicines and any(term in lowered for term in ("medicine", "medicines", "tablet", "दवा", "गोली", "மருந்து", "మందు", "ওষুধ")):
        instructions = [_repair_legacy_text(item.get("instructions_hi")) for item in medicines if item.get("instructions_hi")]
        if instructions:
            return "जाँचे हुए पर्चे में: " + " ".join(instructions)
    return _repair_legacy_text(analysis.get("simplified_hindi"))


def _clean_spoken(text: str, language: str) -> str:
    text = _repair_legacy_text(text)
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"[`*_#>|]", " ", text)
    text = re.sub(r"(?m)^\s*[-•]+\s*", "", text)
    text = re.sub(r"[\U0001F000-\U0001FAFF\U00002600-\U000027BF\uFE0F]", "", text)
    text = text.replace("\ufffd", " ")
    text = re.sub(r"\s+", " ", text).strip()
    safety = _safety_for(language)
    text = re.sub(re.escape(safety), "", text, flags=re.I).strip(" .")
    limit = 570 - len(safety)
    if len(text) > limit:
        clipped = text[:limit]
        boundary = max(clipped.rfind("."), clipped.rfind("?"), clipped.rfind("!"))
        text = clipped[:boundary + 1] if boundary > limit // 2 else clipped.rstrip(" ,;:") + "."
    return f"{text} {safety}".strip()


def _answer_language(text: str, requested: str, fallback_code: str = "en") -> tuple[str, str, bool, str | None]:
    text = _repair_legacy_text(text).strip()
    if requested == "en":
        return text, "en", False, None
    if requested == "hi":
        return text, "hi", True, None
    from app.services.openai_service import is_openai_configured, translate_health_text_optional

    if is_openai_configured():
        ai_translated = translate_health_text_optional(text, requested)
        if ai_translated:
            return strip_markdown(ai_translated), requested, True, None

    try:
        translated = translate_medical_text(text, requested)
        return translated["translated_text"], requested, True, None
    except (TranslationUnavailable, ValueError, RuntimeError) as exc:
        item = next((language for language in get_translation_languages() if language["code"] == requested), None)
        name = item["name"] if item else requested
        reason = "the offline translation model is not installed" if not item or not item.get("available") else "the offline translation model could not translate this answer"
        return text, fallback_code, False, f"This answer is in English because {name} {reason}."


def _safety_for(language: str) -> str:
    return {"hi": HI_SAFETY, "te": TE_SAFETY, "ta": TA_SAFETY}.get(language, EN_SAFETY)


def _find_health_content(db: Session, transcript: str, language: str) -> str | None:
    query = transcript.casefold()
    topic_hits = [topic for topic, terms in TOPIC_TERMS.items() if any(term.casefold() in query for term in terms)]
    rows = db.query(HealthcareContent).filter(HealthcareContent.is_active.is_(True)).all()
    best: tuple[int, HealthcareContent] | None = None
    for row in rows:
        title_en = _repair_legacy_text(row.title_en).casefold()
        title_hi = _repair_legacy_text(row.title_hi).casefold()
        content_en = _repair_legacy_text(row.content_en).casefold()
        content_hi = _repair_legacy_text(row.content_hi).casefold()
        corpus = f"{title_en} {title_hi} {content_en[:1000]} {content_hi[:1000]}"
        score = sum(4 for topic in topic_hits if any(term.casefold() in corpus for term in TOPIC_TERMS[topic]))
        words = {word for word in re.findall(r"[a-z]{3,}", query) if word not in {"what", "should", "about", "tell", "please", "how", "does", "help"}}
        score += sum(1 for word in words if word in title_en)
        if score and (best is None or score > best[0]):
            best = (score, row)
    if not best:
        return None
    row = best[1]
    if language == "hi":
        return _repair_legacy_text(row.content_hi)
    return _repair_legacy_text(row.content_en)


def _general_answer(db: Session, transcript: str, language: str) -> str | None:
    source = _find_health_content(db, transcript, language if language in {"en", "hi"} else "en")
    if not source:
        return None
    # Keep spoken guidance short; preserve its first complete sentences.
    clean = re.sub(r"(?m)^\s*[•*-]\s*", "", source)
    sentences = re.split(r"(?<=[.!?।])\s+|\n+", clean)
    selected = " ".join(sentence.strip() for sentence in sentences if sentence.strip())
    return selected[:500].rsplit(" ", 1)[0] if len(selected) > 500 else selected


def _make_emergency_answer(kind: str, language: str) -> str:
    ambulance = EMERGENCY_SERVICES["ambulance"]["number"]
    maternal = EMERGENCY_SERVICES["maternal_child"]["number"]
    general_emergency = "112"
    if language == "hi":
        if kind == "pregnancy_bleeding":
            return f"यह आपातकाल हो सकता है। तुरंत {general_emergency} (राष्ट्रीय आपातकालीन नंबर) या एम्बुलेंस के लिए {ambulance} पर कॉल करें। गर्भावस्था या नवजात शिशु की आपात स्थिति में {maternal} पर भी कॉल करें।"
        return f"यह आपातकाल हो सकता है। तुरंत {general_emergency} (राष्ट्रीय आपातकालीन नंबर) या एम्बुलेंस के लिए {ambulance} पर कॉल करें। यदि यह गर्भावस्था या नवजात शिशु की आपात स्थिति है, तो {maternal} पर भी कॉल करें।"
    if language == "te":
        return f"ఇది అత్యవసర పరిస్థితి కావచ్చు. వెంటనే {general_emergency} (సాధారణ అత్యవసర నంబర్) లేదా అంబులెన్స్ కోసం {ambulance} కు కాల్ చేయండి. గర్భధారణ లేదా నవజాత శిశు అత్యవసర పరిస్థితిలో {maternal} కు కూడా కాల్ చేయండి."
    if language == "ta":
        return f"இது அவசர நிலையாக இருக்கலாம். உடனடியாக {general_emergency} (பொது அவசர எண்) அல்லது ஆம்புலன்ஸுக்கு {ambulance} என்ற எண்ணிற்கு அழைக்கவும். கர்ப்பம் அல்லது பிறந்த குழந்தை அவசர நிலைக்கு {maternal} என்ற எண்ணையும் அழைக்கவும்."
    if kind == "pregnancy_bleeding":
        return f"This may be an emergency. Call {general_emergency} (general emergency) or {ambulance} (ambulance) now. For pregnancy or newborn emergencies, call {maternal} as well."
    return f"This may be an emergency. Call {general_emergency} (general emergency) or {ambulance} (ambulance) now. For pregnancy or newborn emergencies, call {maternal} as well."


def _assistant_navigation_or_guidance(db: Session, user: User, transcript: str, language: str) -> dict[str, Any] | None:
    """Handle explicit navigation, prescription-finder, and appointment guidance commands across en/hi/te/ta."""
    value = (transcript or "").casefold().strip()
    lang = language if language in {"en", "hi", "te", "ta"} else "en"

    # 1. Command 1: Open Appointments
    open_appt_phrases = (
        "open my appointments", "open appointments", "go to appointments",
        "मेरे अपॉइंटमेंट खोलें", "अपॉइंटमेंट खोलें",
        "నా అపాయింట్‌మెంట్లు తెరవండి", "అపాయింట్‌మెంట్లు తెరవండి",
        "என் சந்திப்புகளைத் திற", "சந்திப்புகளைத் திறக்கவும்",
    )
    if any(p.casefold() in value for p in open_appt_phrases):
        if user.role not in {"patient", "healthcare_worker", "admin"}:
            return None
        replies = {
            "en": "Opening your Appointments page where you can view or request visits.",
            "hi": "मैं आपका अपॉइंटमेंट पेज खोल रहा हूँ जहाँ आप मुलाकात देख या अनुरोध कर सकते हैं।",
            "te": "మీరు సందర్శనలను చూడటానికి లేదా అభ్యర్థించడానికి మీ అపాయింట్‌మెంట్ల పేజీని తెరుస్తున్నాను.",
            "ta": "நீங்கள் சந்திப்புகளைப் பார்க்க அல்லது கோர உங்கள் சந்திப்புகள் பக்கத்தைத் திறக்கிறேன்.",
        }
        labels = {"en": "Open Appointments", "hi": "अपॉइंटमेंट खोलें", "te": "అపాయింట్‌మెంట్లు తెరవండి", "ta": "சந்திப்புகளைத் திற"}
        return {
            "intent": "navigate_appointments",
            "answer_text": replies[lang],
            "action": {"view": "appointments", "label": labels[lang], "auto_navigate": True},
        }

    # 2. Command 2: Where can I find my prescriptions?
    where_rx_phrases = (
        "where can i find my prescriptions", "where are my prescriptions", "find my prescriptions",
        "where is my prescription", "where can i see my prescriptions",
        "मेरे पर्चे कहाँ", "मेरा पर्चा कहाँ", "पर्चे कहाँ मिलेंगे",
        "నా ప్రిస్క్రిప్షన్లు ఎక్కడ", "ప్రిస్క్రిప్షన్ ఎక్కడ",
        "என் மருந்துச் சீட்டு எங்கே", "மருந்துச் சீட்டுகள் எங்கே",
    )
    if any(p.casefold() in value for p in where_rx_phrases):
        if user.role == "healthcare_worker":
            replies = {
                "en": "Open Sidebar → Prescriptions (Prescription Management) to view and review prescriptions for your assigned patients only.",
                "hi": "अपने नियुक्त रोगियों के पर्चे देखने और जाँचने के लिए साइडबार → पर्चे (पर्चा प्रबंधन) खोलें।",
                "te": "మీకు కేటాయించిన రోగుల ప్రిస్క్రిప్షన్లను చూడటానికి సైడ్‌బార్ → ప్రిస్క్రిప్షన్లు తెరవండి.",
                "ta": "உங்கள் நோயாளிகளின் மருந்துச் சீட்டுகளைப் பார்க்க பக்கப்பட்டி → மருந்துச் சீட்டுகளைத் திறக்கவும்.",
            }
            return {
                "intent": "navigation_help",
                "answer_text": replies[lang],
                "action": {"view": "rx-mgmt", "label": "Open Prescriptions", "auto_navigate": False},
            }
        replies = {
            "en": "You can find your prescriptions under My Health → Health Records & Prescriptions, or tap Scan Paper on Home to upload a new one. Only your own records are shown here.",
            "hi": "आप अपने पर्चे 'मेरा स्वास्थ्य → स्वास्थ्य रिकॉर्ड और पर्चे' में देख सकते हैं, या नया पर्चा अपलोड करने के लिए होम पर 'पर्चा स्कैन' दबाएँ। यहाँ केवल आपके अपने रिकॉर्ड दिखते हैं।",
            "te": "మీరు మీ ప్రిస్క్రిప్షన్లను 'నా ఆరోగ్యం → ఆరోగ్య రికార్డులు & ప్రిస్క్రిప్షన్లు'లో చూడవచ్చు లేదా హోమ్‌లో 'పేపర్ స్కాన్' నొక్కండి.",
            "ta": "உங்கள் மருந்துச் சீட்டுகளை 'என் உடல்நலம் → பதிவுகள் & மருந்துச் சீட்டுகள்' பகுதியில் காணலாம் அல்லது முகப்பில் 'சீட்டு ஸ்கேன்' என்பதைத் தட்டவும்.",
        }
        labels = {"en": "Open Prescriptions", "hi": "मेरे पर्चे खोलें", "te": "ప్రిస్క్రిప్షన్లు తెరవండి", "ta": "மருந்துச் சீட்டுகளைத் திற"}
        return {
            "intent": "navigation_help",
            "answer_text": replies[lang],
            "action": {"view": "prescriptions", "label": labels[lang], "auto_navigate": False},
        }

    # 3. Command 3A: How do I book an appointment?
    how_book_phrases = (
        "how do i book an appointment", "how to book an appointment", "how can i book an appointment",
        "book an appointment", "अपॉइंटमेंट कैसे बुक", "अपॉइंटमेंट कैसे लें",
        "అపాయింట్‌మెంట్ ఎలా బుక్", "సந்திப்பை எப்படி முன்பதிவு",
    )
    if any(p.casefold() in value for p in how_book_phrases):
        replies = {
            "en": "To book an appointment: 1) Open Appointments under My Health or Help. 2) Check your assigned health worker and any published time slots. 3) Pick a date, 24-hour time, and In-Person, Audio, or Video visit. 4) Enter your reason and tap Book Appointment. I will open the page if you tap Open Appointments below — I will not book or cancel without your confirmation.",
            "hi": "अपॉइंटमेंट बुक करने के लिए: 1) 'मेरा स्वास्थ्य' या 'सहायता' से अपॉइंटमेंट खोलें। 2) अपने स्वास्थ्य कार्यकर्ता के उपलब्ध स्लॉट देखें। 3) तारीख, समय और मुलाकात/ऑडियो/वीडियो चुनें। 4) कारण लिखकर 'अपॉइंटमेंट बुक करें' दबाएँ। आपकी पुष्टि के बिना कोई बुकिंग नहीं की जाएगी।",
            "te": "అపాయింట్‌మెంట్ బుక్ చేయడానికి: 1) నా ఆరోగ్యం లేదా సహాయం నుండి అపాయింట్‌మెంట్లు తెరవండి. 2) అందుబాటులో ఉన్న స్లాట్‌ను ఎంచుకోండి లేదా తేదీ, సమయం, సందర్శన రకం నమోదు చేయండి. 3) కారణం రాసి 'అపాయింట్‌మెంట్ బుక్ చేయండి' నొక్కండి. మీ అనుమతి లేకుండా నేను బుక్ చేయను.",
            "ta": "சந்திப்பை முன்பதிவு செய்ய: 1) என் உடல்நலம் அல்லது உதவியிலிருந்து சந்திப்புகளைத் திறக்கவும். 2) கிடைக்கும் நேரம் அல்லது தேதி, நேரம் மற்றும் வகையைத் தேர்ந்தெடுக்கவும். 3) காரணத்தை உள்ளிட்டு உறுதிப்படுத்தவும். உங்கள் உறுதிப்படுத்தல் இன்றி நான் பதிவு செய்ய மாட்டேன்.",
        }
        labels = {"en": "Open Appointments", "hi": "अपॉइंटमेंट खोलें", "te": "అపాయింట్‌మెంట్లు తెరవండి", "ta": "சந்திப்புகளைத் திற"}
        return {
            "intent": "appointment_guidance",
            "answer_text": replies[lang],
            "action": {"view": "appointments", "label": labels[lang], "auto_navigate": False},
        }

    # 3. Command 3B & 3C: Show upcoming appointments / Where can I find appointment details?
    appt_details_phrases = (
        "upcoming appointments", "appointment details", "my appointments",
        "आगामी अपॉइंटमेंट", "अपॉइंटमेंट विवरण", "अपॉइंटमेंट कहाँ",
        "రాబోయే అపాయింట్‌మెంట్లు", "అపాయింట్‌మెంట్ వివరాలు",
        "வரவிருக்கும் சந்திப்புகள்", "சந்திப்பு விவரங்கள்",
    )
    if any(p.casefold() in value for p in appt_details_phrases):
        q = db.query(Appointment).filter(Appointment.status.in_(["pending", "approved"]))
        if user.role == "patient" and user.patient_profile:
            q = q.filter(Appointment.patient_id == user.patient_profile.id)
        elif user.role == "healthcare_worker" and user.worker_profile:
            q = q.filter(Appointment.worker_id == user.worker_profile.id)
        elif user.role != "admin":
            q = q.filter(False)
        rows = q.order_by(Appointment.appointment_date.asc(), Appointment.appointment_time.asc()).limit(3).all()
        if rows:
            summary = "; ".join(f"{r.appointment_date} {r.appointment_time} ({r.consultation_type}, {r.status})" for r in rows)
            replies = {
                "en": f"Your upcoming appointments are: {summary}. You can view full details, reschedule, or cancel on the Appointments page (My Health → Appointments). I will not change or cancel any booking without your confirmation.",
                "hi": f"आपके आगामी अपॉइंटमेंट हैं: {summary}। पूरा विवरण देखने, समय बदलने या रद्द करने के लिए अपॉइंटमेंट पेज खोलें। आपकी पुष्टि के बिना बदलाव नहीं किया जाएगा।",
                "te": f"మీ రాబోయే అపాయింట్‌మెంట్లు: {summary}. పూర్తి వివరాల కోసం 'నా ఆరోగ్యం → అపాయింట్‌మెంట్లు' చూడండి. మీ అనుమతి లేకుండా మార్పు చేయబడదు.",
                "ta": f"உங்கள் வரவிருக்கும் சந்திப்புகள்: {summary}. முழு விவரங்களுக்கு 'சந்திப்புகள்' பக்கத்தைப் பார்க்கவும். உங்கள் உறுதிப்படுத்தல் இன்றி மாற்றம் செய்யப்படாது.",
            }
        else:
            replies = {
                "en": "You have no pending or approved upcoming appointments right now. Open My Health → Appointments (or Help → Request Appointment) to see details or book a new visit.",
                "hi": "अभी कोई आगामी अपॉइंटमेंट नहीं है। नया अपॉइंटमेंट बुक करने या विवरण देखने के लिए 'मेरा स्वास्थ्य → अपॉइंटमेंट' खोलें।",
                "te": "ప్రస్తుతం రాబోయే అపాయింట్‌మెంట్లు లేవు. వివరాల కోసం లేదా కొత్త బుకింగ్ కోసం 'నా ఆరోగ్యం → అపాయింట్‌మెంట్లు' తెరవండి.",
                "ta": "தற்போது வரவிருக்கும் சந்திப்புகள் எதுவும் இல்லை. விவரங்களைப் பார்க்க அல்லது புதிய சந்திப்பு பெற 'சந்திப்புகள்' பக்கத்தைத் திறக்கவும்.",
            }
        labels = {"en": "Open Appointments", "hi": "अपॉइंटमेंट खोलें", "te": "అపాయింట్‌మెంట్లు తెరవండి", "ta": "சந்திப்புகளைத் திற"}
        return {
            "intent": "appointment_details",
            "answer_text": replies[lang],
            "action": {"view": "appointments", "label": labels[lang], "auto_navigate": False},
        }
    return None


def _intent_for(transcript: str) -> str:
    if _is_prescription_question(transcript):
        return "prescription"
    lowered = transcript.casefold().strip(" .,!?।")
    if lowered in {"hi", "hello", "hey", "namaste", "नमस्ते", "हैलो", "నమస్కారం", "హలో", "வணக்கம்"}:
        return "greeting"
    return "health_information"


def _medication_command(transcript: str) -> str | None:
    value = transcript.casefold().strip()
    command_phrases = {
        "taken": (
            "i took my medicine", "i took my medicines", "i have taken my medicine",
            "मैंने दवा ले ली", "मैंने अपनी दवा ले ली",
            "నేను మందు తీసుకున్నాను", "నేను నా మందు తీసుకున్నాను",
            "நான் மருந்து எடுத்துக்கொண்டேன்", "நான் என் மருந்து எடுத்துக்கொண்டேன்",
        ),
        "next": (
            "which medicine is next", "what medicine is next",
            "నా తదుపరి మందు ఏది", "తర్వాత ఏ మందు",
            "अगली दवा कौन सी है", "अगली दवा कौनसी है",
            "அடுத்த மருந்து எது", "அடுத்த மருந்து",
        ),
        "list": (
            "read my medicine list", "read my medicines", "show my medicine list",
            "నా మందుల జాబితా చదవండి", "నా మందుల జాబితా",
            "मेरी दवाओं की सूची पढ़ें", "मेरी दवा की सूची पढ़ें",
            "என் மருந்து பட்டியலை படி", "மருந்து பட்டியல்",
        ),
    }
    for command, phrases in command_phrases.items():
        if any(phrase.casefold() in value for phrase in phrases):
            return command
    return None


def _localized_medication_reply(kind: str, language: str, **kwargs) -> str:
    templates = {
        "not_patient": {
            "en": "Medication reminders are available in the patient account.",
            "hi": "दवा रिमाइंडर रोगी खाते में उपलब्ध हैं।",
            "te": "మందుల రిమైండర్లు రోగి ఖాతాలో అందుబాటులో ఉంటాయి.",
            "ta": "மருந்து நினைவூட்டல்கள் நோயாளி கணக்கில் கிடைக்கின்றன.",
        },
        "taken": {
            "en": "I marked the scheduled dose as taken. Check the medicine instructions on your reviewed prescription.",
            "hi": "मैंने निर्धारित खुराक को लिया हुआ दर्ज कर दिया है। अपने जाँचे हुए पर्चे पर दिए गए निर्देश देखें।",
            "te": "మీరు సమయానికి మందు తీసుకున్నట్లు నమోదు చేశాను. మీ పరిశీలించిన ప్రిస్క్రిప్షన్‌లోని సూచనలను చూడండి.",
            "ta": "குறிப்பிட்ட நேர மருந்தை எடுத்ததாக பதிவு செய்துவிட்டேன். சரிபார்க்கப்பட்ட மருந்துச் சீட்டில் உள்ள வழிமுறைகளைப் பார்க்கவும்.",
        },
        "no_due": {
            "en": "There is no current dose reminder to mark. Open medicine reminders to review your schedule.",
            "hi": "अभी दर्ज करने के लिए कोई वर्तमान खुराक रिमाइंडर नहीं है। अपनी समय-सारणी देखने के लिए दवा रिमाइंडर खोलें।",
            "te": "ప్రస్తుతం గుర్తించాల్సిన డోస్ రిమైండర్ లేదు. మీ షెడ్యూల్ చూడటానికి మందుల రిమైండర్లు తెరవండి.",
            "ta": "தற்போது பதிவு செய்ய வேண்டிய மருந்து நினைவூட்டல் இல்லை. உங்கள் அட்டவணையைப் பார்க்க மருந்து நினைவூட்டல்களைத் திறக்கவும்.",
        },
        "no_active": {
            "en": "There are no active medicine reminders.",
            "hi": "कोई सक्रिय दवा रिमाइंडर नहीं है।",
            "te": "ప్రస్తుతం సక్రియమైన మందుల రిమైండర్లు లేవు.",
            "ta": "தற்போது செயலில் உள்ள மருந்து நினைவூட்டல்கள் இல்லை.",
        },
        "next": {
            "en": "Your active reminder is {name}, {dosage}, at {time}.",
            "hi": "आपका सक्रिय रिमाइंडर {name}, {dosage}, {time} पर है।",
            "te": "మీ తదుపరి మందు రిమైండర్ {name}, {dosage}, సమయం {time}.",
            "ta": "உங்கள் செயலில் உள்ள மருந்து நினைவூட்டல் {name}, {dosage}, நேரம் {time}.",
        },
        "list": {
            "en": "Your active medicine reminders are: {items}",
            "hi": "आपके सक्रिय दवा रिमाइंडर हैं: {items}",
            "te": "మీ సక్రియ మందుల రిమైండర్లు: {items}",
            "ta": "உங்கள் செயலில் உள்ள மருந்து நினைவூட்டல்கள்: {items}",
        },
    }
    lang = language if language in {"en", "hi", "te", "ta"} else "en"
    return templates[kind][lang].format(**kwargs)


@router.get("/config")
def voice_config(current_user: User = Depends(require_any_authenticated)):
    from app.services.openai_service import is_openai_configured
    languages = get_translation_languages()
    return {
        "supported_languages": [
            {**item, "locale": LOCALES[item["code"]], "translation_installed": bool(item.get("available"))}
            for item in languages if item["code"] in LOCALES
        ],
        "stt_provider": "browser_web_speech_api",
        "tts_provider": "browser_speech_synthesis",
        "openai_configured": bool(is_openai_configured()),
        "suggested_questions": [
            "What can I do for a fever?",
            "How can I get clean drinking water?",
            "What does my prescription say about the dose?",
        ],
    }


@router.post("/query")
def voice_query(
    payload: VoiceQueryRequest,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    language = (payload.language or "").strip().lower()
    if language not in LOCALES:
        raise HTTPException(status_code=422, detail="Choose one of the supported language codes.")

    transcript = payload.transcript.strip()
    history_dicts = [{"role": turn.role, "text": turn.text} for turn in (payload.history or [])]
    from app.services.healthcare_rag import answer_healthcare_rag, conversation_has_snakebite_context

    emergency_kind = _emergency_kind(transcript)
    is_snakebite_flow = (emergency_kind == "snake_bite") or (not emergency_kind and conversation_has_snakebite_context(transcript, history_dicts))
    if is_snakebite_flow:
        emergency_kind = "snake_bite"

    medication_command = _medication_command(transcript)
    nav_guidance = None if (emergency_kind or medication_command) else _assistant_navigation_or_guidance(db, current_user, transcript, language)
    document_id = payload.document_id
    notice = None
    sources: list[dict[str, Any]] = []
    grounding_type = "system"
    action_payload: dict[str, Any] | None = None

    # Red flags take priority over document content and all other intents.
    if emergency_kind == "snake_bite":
        intent = "emergency"
        rag = answer_healthcare_rag(db, transcript, language, history=history_dicts, emergency_topic="snakebite")
        grounding_type = rag.get("grounding_type", "reviewed_kb")
        sources = rag.get("sources") or []
        if rag.get("needs_translation"):
            answer, answer_language, translated, notice = _answer_language(rag["answer_text"], language)
        else:
            answer, answer_language, translated, notice = rag["answer_text"], language, (language != "en"), None
    elif emergency_kind:
        intent = "emergency"
        if language in {"en", "hi", "te", "ta"}:
            answer = _make_emergency_answer(emergency_kind, language)
            answer_language, translated, notice = language, (language != "en"), None
        else:
            source = _make_emergency_answer(emergency_kind, "en")
            answer, answer_language, translated, notice = _answer_language(source, language)
    elif medication_command:
        intent = f"medication_{medication_command}"
        native_lang = language if language in {"en", "hi", "te", "ta"} else "en"
        if current_user.role != "patient" or not current_user.patient_profile:
            source = _localized_medication_reply("not_patient", native_lang)
        elif medication_command == "taken":
            from app.services.reminder_scheduler import list_open_events, log_dose_action
            events = list_open_events(db, current_user.patient_profile.id)
            if events:
                log_dose_action(db, events[0], "taken")
                source = _localized_medication_reply("taken", native_lang)
            else:
                source = _localized_medication_reply("no_due", native_lang)
        else:
            schedules = db.query(MedicationSchedule).filter(
                MedicationSchedule.patient_id == current_user.patient_profile.id,
                MedicationSchedule.status == "active",
            ).order_by(MedicationSchedule.created_at.desc()).all()
            if not schedules:
                source = _localized_medication_reply("no_active", native_lang)
            elif medication_command == "next":
                item = schedules[0]
                source = _localized_medication_reply(
                    "next", native_lang, name=item.medicine_name, dosage=item.dosage,
                    time=item.reminder_time or "schedule",
                )
            else:
                items_str = "; ".join(
                    f"{item.medicine_name}, {item.dosage}, {item.reminder_time or 'schedule'}" for item in schedules[:20]
                )
                source = _localized_medication_reply("list", native_lang, items=items_str)
        if language in {"en", "hi", "te", "ta"}:
            answer, answer_language, translated, notice = source, language, (language != "en"), None
        else:
            answer, answer_language, translated, notice = _answer_language(source, language)
    elif nav_guidance:
        intent = nav_guidance["intent"]
        action_payload = nav_guidance.get("action")
        if language in {"en", "hi", "te", "ta"}:
            answer, answer_language, translated, notice = nav_guidance["answer_text"], language, (language != "en"), None
        else:
            answer, answer_language, translated, notice = _answer_language(nav_guidance["answer_text"], language)
    elif _is_prescription_question(transcript):
        intent = "prescription"
        result = answer_prescription_question(db, current_user, transcript, document_id, language)
        document_id = result.get("document_id")
        if _is_medication_change_question(transcript):
            refusals = {
                "hi": "मैं यह पुष्टि नहीं कर सकता कि दवा आपके लिए सुरक्षित है। दवा बंद करने या उसकी खुराक बदलने की सलाह न लें। कृपया अपने डॉक्टर या फार्मासिस्ट से बात करें।",
                "te": "ఒక మందు మీకు సురక్షితమా అని నేను నిర్ధారించలేను లేదా దానిని ఆపమని/మార్చమని సలహా ఇవ్వలేను. దయచేసి మీ డాక్టర్ లేదా ఫార్మసిస్ట్‌ను సంప్రదించండి.",
                "ta": "இந்த மருந்து பாதுகாப்பானதா என நான் உறுதிப்படுத்தவோ, நிறுத்தவோ அல்லது அளவை மாற்றவோ பரிந்துரைக்க முடியாது. உங்கள் மருத்துவர் அல்லது மருந்தாளரை அணுகவும்.",
            }
            if language in refusals:
                answer, answer_language, translated, notice = refusals[language], language, True, None
            else:
                source = "I cannot confirm whether a medicine is safe for you or advise stopping or changing it. Please contact the prescribing doctor or pharmacist."
                answer, answer_language, translated, notice = _answer_language(source, language)
        else:
            source = (
                _hindi_prescription_answer(db, current_user, transcript, result)
                if language == "hi" else _repair_legacy_text(result["response"])
            )
            if result.get("language") == language and language in {"en", "hi", "te", "ta"}:
                answer, answer_language, translated, notice = source, language, (language != "en"), None
            else:
                answer, answer_language, translated, notice = _answer_language(source, language)
    else:
        rag = answer_healthcare_rag(db, transcript, language, history=history_dicts)
        intent = rag["intent"]
        grounding_type = rag["grounding_type"]
        sources = rag.get("sources") or []

        if rag["status"] == "greeting":
            if language in {"hi", "te", "ta"}:
                greetings = {
                    "hi": "नमस्ते। मैं बुखार, कम ऊर्जा/थकान, मधुमेह, साफ पानी, गर्भावस्था, बच्चे की देखभाल, कोशिकाओं या आपके जाँचे हुए पर्चे के बारे में जानकारी दे सकता हूँ।",
                    "te": "నమస్కారం. నేను జ్వరం, అలసట, మధుమేహం, శుభ్రమైన నీరు, గర్భధారణ, శిశు సంరక్షణ లేదా మీ పరిశీలించిన ప్రిస్క్రిప్షన్ గురించి వివరించగలను. నేను వ్యాధి నిర్ధారణ చేయలేను.",
                    "ta": "வணக்கம். காய்ச்சல், சோர்வு, நீரிழிவு, சுத்தமான தண்ணீர், கர்ப்பம், குழந்தை பராமரிப்பு அல்லது சரிபார்க்கப்பட்ட மருந்துச் சீட்டு பற்றி உதவ முடியும். நான் நோய் கண்டறிய மாட்டேன்.",
                }
                answer, answer_language, translated, notice = greetings[language], language, True, None
            else:
                source = "Hello. You can ask about fever, low energy, snake bite safety, diabetes, clean water, pregnancy, child care, basic biology, or a reviewed prescription. I cannot diagnose."
                answer, answer_language, translated, notice = _answer_language(source, language)
        elif rag["status"] in {"out_of_scope", "not_in_kb"}:
            if language in {"en", "hi", "te", "ta"}:
                answer, answer_language, translated, notice = rag["answer_text"], language, (language != "en"), None
            else:
                answer, answer_language, translated, notice = _answer_language(rag["answer_text"], language)
        elif rag.get("needs_translation"):
            answer, answer_language, translated, notice = _answer_language(rag["answer_text"], language)
        else:
            answer, answer_language, translated, notice = rag["answer_text"], language, (language != "en"), None

    answer = replace_legacy_worker_labels(strip_markdown(answer))
    safety = _safety_for(answer_language)
    if intent != "out_of_scope" and safety.casefold() not in answer.casefold():
        answer = f"{answer.rstrip()} {safety}"
    spoken = _clean_spoken(answer, answer_language) if intent != "out_of_scope" else strip_markdown(answer)
    interaction = VoiceInteraction(
        user_id=current_user.id,
        language=language,
        transcript=transcript,
        intent=intent,
        answer_text=answer,
        is_emergency=bool(emergency_kind),
    )
    db.add(interaction)
    db.commit()
    log_activity(db, current_user.id, "VOICE_QUERY", f"Voice guidance intent: {intent}")
    response: dict[str, Any] = {
        "answer_text": answer,
        "spoken_text": spoken,
        "language": language,
        "answer_language": answer_language,
        "intent": intent,
        "is_emergency": bool(emergency_kind),
        "translated": translated,
        "grounding_type": grounding_type,
        "sources": sources,
    }
    if notice:
        response["notice"] = notice
    if document_id is not None:
        response["document_id"] = document_id
    if action_payload is not None:
        response["action"] = action_payload
    return response


@router.get("/history")
def voice_history(
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(VoiceInteraction)
        .filter(VoiceInteraction.user_id == current_user.id)
        .order_by(VoiceInteraction.created_at.desc(), VoiceInteraction.id.desc())
        .limit(20)
        .all()
    )
    return {"items": [
        {
            "id": row.id,
            "language": row.language,
            "transcript": row.transcript,
            "intent": row.intent,
            "answer_text": replace_legacy_worker_labels(row.answer_text),
            "is_emergency": row.is_emergency,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]}


@router.delete("/history")
def clear_voice_history(
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    db.query(VoiceInteraction).filter(VoiceInteraction.user_id == current_user.id).delete(synchronize_session=False)
    db.commit()
    return {"message": "Voice history cleared."}


@router.get("/tts/status")
def get_tts_status(
    current_user: User = Depends(require_any_authenticated),
):
    """Return non-secret TTS provider availability for authenticated portals."""
    return sarvam_tts_status()


@router.post("/tts")
def synthesize_tts_audio(
    payload: TTSRequest,
    current_user: User = Depends(require_any_authenticated),
):
    """Synthesize speech audio via Sarvam Bulbul v4 Flash without exposing credentials or patient data in logs."""
    try:
        audio_bytes, meta = synthesize_speech(
            payload.text,
            language=payload.language,
            pace=payload.pace,
            speaker=payload.speaker,
            cacheable=payload.cacheable,
        )
    except SarvamTTSError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )

    cache_header = "private, max-age=3600" if payload.cacheable else "no-store"
    return Response(
        content=audio_bytes,
        media_type="audio/wav",
        headers={
            "Cache-Control": cache_header,
            "X-TTS-Provider": "sarvam",
            "X-TTS-Language": meta.get("target_language_code", "en-IN"),
            "X-TTS-Speaker": meta.get("speaker", ""),
            "X-TTS-Cache": meta.get("cached", "false"),
        },
    )

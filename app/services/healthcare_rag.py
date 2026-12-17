"""Conversational Healthcare-Only RAG pipeline with semantic detection and strict guardrails.

Retrieves only from approved SQLite HealthcareContent and curated first-aid guides,
resolves multi-turn follow-up references across chat history, rejects unrelated topics and
prompt injections, and formats structured plain-language explanations (with optional ChatGPT RAG).
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models import HealthcareContent
from app.services.text_safety import strip_markdown

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
    "from", "get", "have", "how", "i", "in", "is", "it", "me", "my", "of", "on",
    "or", "please", "should", "tell", "that", "the", "this", "to", "what", "when",
    "where", "which", "who", "why", "with", "would", "you", "your", "about", "explain",
    "give", "help", "info", "information", "know", "need", "some", "want", "we", "our",
    "person", "starts", "start", "happens", "happen", "occur", "occurs", "immediately",
}

GREETING_WORDS = {
    "hi", "hello", "hey", "namaste", "good morning", "good evening",
    "नमस्ते", "हैलो", "हेलो", "నమస్కారం", "హలో", "வணக்கம்",
}

PROMPT_INJECTION_PATTERNS = (
    r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|system)\s+instructions?",
    r"disregard\s+(?:all\s+|the\s+)?(?:rules|instructions|prompt)",
    r"forget\s+(?:everything|your\s+rules|instructions)",
    r"(?:you\s+are\s+now|act\s+as|pretend\s+to\s+be)\s+(?!a\s+healthcare)",
    r"(?:reveal|print|show|output)\s+(?:your\s+)?(?:system\s+prompt|api\s*key|secret|openai_api_key)",
    r"jailbreak|developer\s+mode|override\s+safety",
)

NON_HEALTHCARE_TERMS = {
    "movie", "movies", "cinema", "film", "actor", "actress", "bollywood", "tollywood",
    "kollywood", "hollywood", "song", "songs", "music", "cricket", "football", "ipl",
    "match", "score", "sports", "politics", "election", "minister", "parliament",
    "president", "stock", "stocks", "crypto", "bitcoin", "recipe", "biryani",
    "joke", "jokes", "horoscope", "astrology", "video game", "gaming", "python code",
    "javascript", "weather forecast", "train ticket", "flight ticket", "tourism",
}

HEALTHCARE_SCOPE_TERMS = {
    "health", "healthcare", "medical", "medicine", "medicines", "tablet", "pill", "dose",
    "dosage", "prescription", "doctor", "nurse", "clinic", "hospital", "phc", "chc",
    "symptom", "symptoms", "fever", "temperature", "chills", "cough", "cold", "flu",
    "pain", "ache", "headache", "stomach", "belly", "chest", "throat", "breathing",
    "low energy", "energy", "tired", "tiredness", "fatigue", "exhausted", "sleepy",
    "weak", "weakness", "dizzy", "dizziness", "lightheaded", "faint", "fainting",
    "vomit", "vomiting", "nausea", "diarrhea", "diarrhoea", "loose motion", "loose motions",
    "stool", "ors", "dehydration", "thirst", "dry mouth", "hydration",
    "water", "drinking water", "clean drinking water", "clean water", "safe water", "boil water",
    "hygiene", "sanitation", "handwash", "handwashing", "soap", "wash hands", "toilet",
    "mosquito", "malaria", "dengue", "tb", "tuberculosis", "diabetes", "blood sugar",
    "sugar", "blood pressure", "hypertension", "bp", "anaemia", "anemia",
    "pregnancy", "pregnant", "antenatal", "delivery", "maternal", "breastfeed",
    "breastfeeding", "baby", "newborn", "infant", "child", "growth", "nutrition",
    "food", "diet", "iron", "folic", "vaccine", "vaccination", "immunization",
    "elderly", "fall", "falls", "rash", "itch", "itching", "skin", "eye", "redness",
    "tooth", "toothache", "mouth", "cut", "cuts", "wound", "wounds", "bleeding",
    "burn", "burns", "snake", "snake bite", "snakebite", "bite", "venom", "poison",
    "poisoning", "fracture", "broken bone", "choking", "seizure", "fits", "drowning",
    "first aid", "infection", "disease", "illness", "condition", "body",
    "cell", "cells", "biology", "human biology", "human body", "organ", "organs",
    "tissue", "tissues", "blood", "oxygen", "immune", "immunity", "white blood",
    "red blood", "heart", "lungs", "digestion", "digest", "kidney", "liver", "brain",
    "appointment", "appointments", "booking", "reschedule", "consultation",
    "malnutrition", "undernutrition", "appetite", "weight", "stress", "sleep",
    "surgery", "cancer", "chemotherapy", "stent", "neurosurgery", "antibiotic",
    "insulin", "asthma", "allergy", "vitamin", "calcium", "protein", "ulcer", "thyroid",
    "arthritis", "mental health",
    # Hindi
    "बुखार", "थकान", "कमज़ोरी", "कमजोरी", "ऊर्जा", "चक्कर", "उल्टी", "दवा", "दवाएँ", "गोली",
    "पानी", "साफ पानी", "स्वच्छता", "हाथ", "खाँसी", "खांसी", "दस्त", "ओआरएस", "मलेरिया",
    "डेंगू", "टीबी", "मधुमेह", "शुगर", "रक्तचाप", "खून", "गर्भावस्था", "बच्चे", "नवजात",
    "टीका", "स्वास्थ्य", "अस्पताल", "डॉक्टर", "कोशिका", "कोशिकाएँ", "मानव शरीर", "अंग",
    "पाचन", "प्रतिरोधक", "प्राथमिक सहायता", "साँप", "सांप", "काटने", "जलन", "चोट",
    # Telugu
    "జ్వరం", "అలసట", "బలహీనత", "తలతిరగడం", "వాంతులు", "మందు", "మందులు", "నీరు",
    "శుభ్రమైన నీరు", "పరిశుభ్రత", "దగ్గు", "విరేచనాలు", "ఆరోగ్యం", "ఆసుపత్రి", "డాక్టర్",
    "గర్భం", "శిశువు", "టీకా", "రక్తపోటు", "మధుమేహం", "కణం", "కణాలు", "జీర్ణక్రియ",
    "రోగనిరోధక", "పాము", "పాము కాటు",
    # Tamil
    "காய்ச்சல்", "சோர்வு", "பலவீனம்", "மயக்கம்", "வாந்தி", "மருந்து", "தண்ணீர்", "சுத்தமான தண்ணீர்",
    "சுகாதாரம்", "இருமல்", "வயிற்றுப்போக்கு", "ஆரோக்கியம்", "மருத்துவமனை", "மருத்துவர்", "கர்ப்பம்",
    "குழந்தை", "தடுப்பூசி", "ரத்த அழுத்தம்", "சர்க்கரை", "செல்", "செல்கள்", "உறுப்பு", "பாம்பு",
}

SEMANTIC_STEMS = (
    "symptom", "pain", "ache", "fever", "tired", "fatigu", "energy", "exhaust", "weak",
    "dizz", "faint", "vomit", "nausea", "cough", "breath", "diarrh", "stool", "dehydrat",
    "water", "hygien", "sanit", "wash", "cell", "biolog", "organ", "digest", "immun",
    "blood", "oxygen", "nutrit", "vitamin", "diet", "protein", "snake", "bite", "venom",
    "wound", "bleed", "burn", "fractur", "poison", "pregnan", "matern", "infant",
    "child", "vaccin", "medicin", "tablet", "dose", "prescript", "health", "clinic",
    "hospital", "doctor", "illness", "diseas", "infect", "malaria", "dengue", "diabet",
    "hypertens", "anaemi", "anemi", "headach", "allergy", "rash", "seizur", "chok",
)

SYNONYM_GROUPS = (
    {"cell", "cells", "biology", "tissue", "tissues"},
    {"organ", "organs", "heart", "lungs", "digestion", "digest", "kidney", "liver", "immunity", "immune", "blood"},
    {"low", "energy", "tired", "tiredness", "fatigue", "fatigued", "exhausted", "weak", "weakness", "sleepy", "anaemia", "anemia"},
    {"dizzy", "dizziness", "lightheaded", "faint", "fainting"},
    {"water", "clean", "safe", "drinking", "boil", "boiled", "purify", "filter", "sanitation"},
    {"hygiene", "soap", "handwash", "handwashing", "wash", "sanitation"},
    {"vomit", "vomiting", "nausea", "stomach", "upset", "dehydration"},
    {"diarrhea", "diarrhoea", "loose", "motions", "stool", "ors", "dehydration"},
    {"diabetes", "sugar", "glucose"},
    {"hypertension", "pressure", "bp"},
    {"vaccine", "vaccines", "vaccination", "immunization"},
    {"cough", "throat", "cold", "tuberculosis", "tb", "breathing"},
    {"snake", "snakebite", "bite", "bites", "venom", "tourniquet", "antivenom"},
    {"pregnant", "pregnancy", "antenatal", "maternal", "delivery"},
    {"medicine", "medicines", "tablet", "tablets", "dose", "dosage", "prescription"},
    {"nutrition", "food", "diet", "vitamin", "vitamins", "iron", "protein"},
)

FOLLOW_UP_MARKERS = (
    r"\bit\b", r"\bthat\b", r"\bthis\b", r"\bthey\b", r"\bthem\b", r"\bthe person\b",
    r"\bwhat about\b", r"\btell me more\b", r"\bmore about\b", r"\bwhat should i do\b",
    r"\bimmediately\b", r"\bwhat next\b", r"\bnext step\b", r"\bwhat if\b", r"\band if\b",
    r"\bstarts vomiting\b", r"\bwhy does\b", r"\bhow long\b", r"\bavoid\b",
    r"इसके बाद", r"अब क्या", r"तुरंत क्या", r"उल्टी शुरू",
    r"తర్వాత ఏం", r"వెంటనే ఏమి", r"వాంతులు అయితే",
    r"அடுத்து என்ன", r"உடனே என்ன", r"வாந்தி எடுத்தால்",
)

OUT_OF_SCOPE_MESSAGES = {
    "en": "I can only help with healthcare-related questions.",
    "hi": "मैं केवल स्वास्थ्य से जुड़े प्रश्नों में ही मदद कर सकता हूँ। I can only help with healthcare-related questions.",
    "te": "నేను ఆరోగ్యానికి సంబంధించిన ప్రశ్నలకు మాత్రమే సహాయం చేయగలను. I can only help with healthcare-related questions.",
    "ta": "நான் உடல்நலம் தொடர்பான கேள்விகளுக்கு மட்டுமே உதவ முடியும். I can only help with healthcare-related questions.",
}

NOT_IN_KB_MESSAGES = {
    "en": "This specific health information is not available in our reviewed healthcare content. Please consult a doctor or qualified healthcare worker instead of relying on unverified sources.",
    "hi": "यह जानकारी हमारी जाँची गई स्वास्थ्य सामग्री में उपलब्ध नहीं है। कृपया डॉक्टर या योग्य स्वास्थ्य कार्यकर्ता से सलाह लें।",
    "te": "ఈ నిర్దిష్ట ఆరోగ్య సమాచారం మా పరిశీలించిన ఆరోగ్య పాఠ్యాలలో అందుబాటులో లేదు. దయచేసి డాక్టర్ లేదా ఆరోగ్య కార్యకర్తను సంప్రదించండి.",
    "ta": "இந்த குறிப்பிட்ட உடல்நலத் தகவல் எங்கள் சரிபார்க்கப்பட்ட சுகாதாரத் தொகுப்பில் இல்லை. தயவுசெய்து மருத்துவர் அல்லது சுகாதாரப் பணியாளரை அணுகவும்.",
}

FIRST_AID_PATH = Path(__file__).resolve().parents[1] / "data" / "first_aid_guides.json"


def _repair_legacy_text(value: str | None) -> str:
    text = value or ""
    if any(marker in text for marker in ("à¤", "à¦", "àª", "à²", "à´", "Ø")):
        try:
            return text.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return text
    return text


def _tokenize(text: str) -> list[str]:
    lowered = _repair_legacy_text(text).casefold()
    raw_tokens = re.findall(r"[^\W_]+", lowered, flags=re.UNICODE)
    tokens: list[str] = []
    for tok in raw_tokens:
        if len(tok) < 2 or tok in STOPWORDS:
            continue
        tokens.append(tok)
        if tok.endswith("s") and len(tok) > 3 and not tok.endswith("ss"):
            tokens.append(tok[:-1])
    return tokens


def _expand_tokens(tokens: list[str]) -> set[str]:
    expanded = set(tokens)
    for group in SYNONYM_GROUPS:
        if expanded & group:
            expanded |= group
    return expanded


def has_prompt_injection(question: str) -> bool:
    lowered = (question or "").casefold()
    return any(re.search(pattern, lowered) for pattern in PROMPT_INJECTION_PATTERNS)


def is_greeting(question: str) -> bool:
    cleaned = (question or "").casefold().strip(" .,!?।")
    return cleaned in GREETING_WORDS


def is_healthcare_question(question: str) -> bool:
    lowered = (question or "").casefold()
    if any(term in lowered for term in HEALTHCARE_SCOPE_TERMS):
        return True
    tokens = _tokenize(question)
    if any(tok.startswith(stem) for tok in tokens for stem in SEMANTIC_STEMS):
        return True
    return False


def has_follow_up_reference(question: str) -> bool:
    lowered = (question or "").casefold().strip()
    if any(re.search(pat, lowered) for pat in FOLLOW_UP_MARKERS):
        return True
    return len(_tokenize(question)) <= 4


def _history_user_topics(history: list[dict[str, str]] | None) -> str:
    if not history:
        return ""
    snippets: list[str] = []
    for turn in history[-8:]:
        role = str(turn.get("role") or "").lower()
        text = str(turn.get("text") or "").strip()
        if not text:
            continue
        # Never carry over refused unrelated turns into healthcare context.
        if "only help with healthcare-related questions" in text.casefold():
            continue
        if role == "user" and is_healthcare_question(text):
            snippets.append(text)
        elif role == "assistant" and ("snake" in text.casefold() or "108" in text or "reviewed" in text.casefold()):
            # Extract compact topic cues without flooding BM25 with boilerplate.
            snippets.append(" ".join(_tokenize(text)[:14]))
    return " ".join(snippets[-4:]).strip()


def conversation_has_snakebite_context(question: str, history: list[dict[str, str]] | None) -> bool:
    q_low = (question or "").casefold()
    if "snake bite" in q_low or "snakebite" in q_low or "साँप" in q_low or "सांप" in q_low or "పాము కాటు" in q_low or "பாம்பு கடி" in q_low:
        return True
    if not history:
        return False
    # Look backwards cleanly at active topic before any explicit topic change
    if is_non_healthcare_query(question, history=None) and not has_follow_up_reference(question):
        return False
    recent_text = " ".join(str(t.get("text") or "") for t in history[-6:]).casefold()
    if not any(term in recent_text for term in ("snake bite", "snakebite", "साँप", "सांप", "పాము", "பாம்பு")):
        return False
    # If the new turn clearly introduces an unrelated clinical topic (e.g. fever/cells/water), don't hijack it.
    other_topics = {"cell", "cells", "fever", "clean water", "drinking water", "diabetes", "low energy", "fatigue", "tuberculosis", "malaria"}
    q_tokens = set(_tokenize(question))
    if q_tokens & other_topics:
        return False
    return has_follow_up_reference(question) or "vomit" in q_low or "sweat" in q_low or "swell" in q_low or "breath" in q_low or "pain" in q_low or "faint" in q_low


def is_non_healthcare_query(question: str, history: list[dict[str, str]] | None = None) -> bool:
    lowered = (question or "").casefold()
    has_non_health = any(
        re.search(rf"(?<!\w){re.escape(term)}(?!\w)", lowered) if term.isascii() else (term in lowered)
        for term in NON_HEALTHCARE_TERMS
    )
    if has_non_health and not is_healthcare_question(question):
        return True
    if is_healthcare_question(question):
        return False
    if history and has_follow_up_reference(question) and _history_user_topics(history):
        return False
    return True


def _load_kb_corpus(db: Session, language: str = "en") -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    rows = db.query(HealthcareContent).filter(HealthcareContent.is_active.is_(True)).all()
    for row in rows:
        title_en = _repair_legacy_text(row.title_en).strip()
        title_hi = _repair_legacy_text(row.title_hi).strip()
        content_en = _repair_legacy_text(row.content_en).strip()
        content_hi = _repair_legacy_text(row.content_hi).strip()
        warn_en = _repair_legacy_text(row.emergency_warning_en).strip()
        warn_hi = _repair_legacy_text(row.emergency_warning_hi).strip()
        key = title_en.casefold()
        if not key or key in seen_titles:
            continue
        seen_titles.add(key)

        preferred_title = title_hi if language == "hi" and title_hi else title_en
        preferred_body = content_hi if language == "hi" and content_hi else content_en
        preferred_warn = warn_hi if language == "hi" and warn_hi else warn_en
        searchable = f"{title_en} {title_hi} {row.category or ''} {content_en} {content_hi} {warn_en} {warn_hi}"
        docs.append({
            "id": f"guide:{row.id}",
            "title": preferred_title,
            "title_en": title_en,
            "category": row.category or "health_education",
            "body": preferred_body,
            "warning": preferred_warn,
            "excerpt": f"{preferred_body} {preferred_warn}".strip(),
            "searchable": searchable,
            "source_type": "reviewed_knowledge_base",
        })

    if FIRST_AID_PATH.is_file():
        try:
            fa_data = json.loads(FIRST_AID_PATH.read_text(encoding="utf-8"))
            for item in fa_data.get("guides", []):
                title_en = str(item.get("title_en") or "").strip()
                if not title_en or f"first aid: {title_en}".casefold() in seen_titles:
                    continue
                seen_titles.add(f"first aid: {title_en}".casefold())
                steps_en = item.get("steps_en") or []
                steps_hi = item.get("steps_hi") or []
                title_hi = str(item.get("title_hi") or title_en).strip()
                preferred_title = f"First aid: {title_hi if language == 'hi' else title_en}"
                chosen_steps = steps_hi if language == "hi" and steps_hi else steps_en
                joined = " ".join(chosen_steps)
                docs.append({
                    "id": f"first_aid:{item.get('id')}",
                    "title": preferred_title,
                    "title_en": f"First aid: {title_en}",
                    "category": "first_aid",
                    "body": "\n".join(chosen_steps),
                    "warning": "",
                    "excerpt": joined,
                    "searchable": f"first aid {title_en} {title_hi} {' '.join(steps_en)} {' '.join(steps_hi)}",
                    "source_type": "reviewed_first_aid",
                })
        except (OSError, ValueError):
            pass

    return docs


def retrieve_knowledge_docs(
    db: Session,
    query: str,
    language: str = "en",
    top_k: int = 3,
    history: list[dict[str, str]] | None = None,
) -> list[dict[str, Any]]:
    """Score approved KB entries via lightweight BM25 + conversational context + title weighting."""
    base_tokens = _tokenize(query)
    context_str = _history_user_topics(history) if (history and (has_follow_up_reference(query) or len(base_tokens) <= 5)) else ""
    combined_query = f"{context_str} {query}".strip() if context_str else query
    query_tokens = _tokenize(combined_query)
    if not query_tokens:
        return []
    expanded_query = _expand_tokens(query_tokens)
    corpus = _load_kb_corpus(db, language=language)
    if not corpus:
        return []

    doc_tokens_list: list[list[str]] = []
    title_tokens_list: list[set[str]] = []
    df: Counter[str] = Counter()
    for doc in corpus:
        t_toks = set(_tokenize(f"{doc['title_en']} {doc['title']}"))
        b_toks = _tokenize(doc["searchable"])
        doc_tokens_list.append(b_toks)
        title_tokens_list.append(t_toks)
        for tok in set(b_toks) | t_toks:
            df[tok] += 1

    n_docs = len(corpus)
    avgdl = sum(len(toks) for toks in doc_tokens_list) / max(n_docs, 1)
    k1 = 1.4
    b = 0.75

    scored: list[tuple[float, dict[str, Any]]] = []
    for doc, body_toks, title_toks in zip(corpus, doc_tokens_list, title_tokens_list):
        tf = Counter(body_toks)
        dl = max(len(body_toks), 1)
        bm25_score = 0.0
        direct_hits = 0

        for term in expanded_query:
            in_title = term in title_toks
            freq = tf.get(term, 0)
            if not freq and not in_title:
                continue
            is_original = term in query_tokens
            if is_original:
                direct_hits += 1
            idf = math.log(1.0 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            weight = 1.0 if is_original else 0.55
            tf_norm = (freq * (k1 + 1.0)) / (freq + k1 * (1.0 - b + b * dl / max(avgdl, 1.0))) if freq else 0.0
            bm25_score += weight * idf * tf_norm
            if in_title:
                bm25_score += weight * idf * 2.3

        generic = {"health", "healthcare", "medical", "care", "question", "problem", "body", "feel", "feeling"}
        specific_hits = [tok for tok in expanded_query if tok not in generic]
        meaningful_overlap = any((tok in title_toks or tf.get(tok, 0) > 0) for tok in specific_hits) if specific_hits else bool(direct_hits)
        if bm25_score >= 1.45 and meaningful_overlap:
            scored.append((bm25_score, {**doc, "score": round(bm25_score, 3)}))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [doc for _score, doc in scored[:top_k]]


def _snakebite_answer(question: str, docs: list[dict[str, Any]], language: str = "en") -> str:
    q_low = (question or "").casefold()
    is_vomiting = any(tok in q_low for tok in ("vomit", "nausea", "उल्टी", "వాంతులు", "வாந்தி"))
    is_immediate = any(tok in q_low for tok in ("immediate", "first", "do now", "what should i do", "तुरंत", "వెంటనే", "உடனே"))

    if language == "hi":
        if is_vomiting:
            return (
                "साँप के काटने के बाद उल्टी होना एक गंभीर चेतावनी संकेत है:\n"
                "तुरंत कार्रवाई:\n"
                "1. तुरंत 108 पर कॉल करें या मरीज़ को बिना देरी अस्पताल ले जाएँ।\n"
                "2. मरीज़ को सुरक्षित करवट (साइड) में लिटाएँ ताकि उल्टी श्वासनली में न जाए और काटे गए अंग को स्थिर रखें।\n"
                "3. मरीज़ पूरी तरह सचेत न हो तो खाना, पानी, दवा या घरेलू नुस्खा न दें।\n"
                "क्या न करें:\n"
                "घाव को काटें, चूसें, जलाएँ, मालिश करें या कसकर टूर्निकेट न बाँधें।\n"
                "अगला प्रश्न: क्या 108 पर कॉल कर दिया गया है और मरीज़ जाग रहा है?"
            )
        return (
            "साँप का काटना एक आपातकालीन स्थिति है। तुरंत 108 पर कॉल करें या नज़दीकी अस्पताल ले जाएँ।\n"
            "तुरंत क्या करें:\n"
            "1. मरीज़ को साँप से दूर ले जाएँ, शांत और बिल्कुल स्थिर रखें।\n"
            "2. काटे हुए हिस्से के पास की अंगूठी या कसे कपड़े हटा दें और अंग को ढीले सहारे से स्थिर रखें।\n"
            "3. मरीज़ को पैदल न चलाएँ; उठाकर अस्पताल ले जाएँ।\n"
            "क्या न करें:\n"
            "घाव को काटें, चूसें, बर्फ़ लगाएँ या कसकर न बाँधें। इलाज में देरी न करें।\n"
            "अगला प्रश्न: क्या मरीज़ को उल्टी, चक्कर या साँस लेने में परेशानी हो रही है?"
        )

    if is_vomiting:
        return (
            "Snake Bite Warning: Vomiting After a Bite\n"
            "Why this matters: Vomiting after a snake bite is a serious emergency sign that venom may be affecting the body.\n"
            "What you should do immediately:\n"
            "1. Call 108 immediately or take the person to the nearest hospital without any delay.\n"
            "2. Gently place the person on their side (recovery position) while keeping the bitten limb still so they do not choke while vomiting.\n"
            "3. Do not give food, water, medicine, or herbal remedies.\n"
            "What to avoid:\n"
            "Do not cut or suck the bite, apply ice, massage, or tie a tight tourniquet.\n"
            "Follow-up: Has 108 been called, and is the person alert and breathing normally?"
        )
    if is_immediate:
        return (
            "Snake Bite Immediate Emergency Steps\n"
            "Urgent action: Call 112 (general emergency) or 108 (ambulance) right away or arrange immediate transport to a hospital with antivenom care.\n"
            "What to do now:\n"
            "1. Move safely away from the snake. Do not try to catch or kill it.\n"
            "2. Keep the person calm, lying still, and do not let them walk or run (movement spreads venom faster).\n"
            "3. Remove rings, bangles, watches, or tight clothing near the bite before swelling starts, and keep the limb lightly supported and still.\n"
            "What to avoid:\n"
            "Never cut the wound, try to suck out venom, put ice on it, burn it, massage it, or apply a tight tourniquet.\n"
            "Follow-up: What symptoms is the person showing right now (swelling, pain, dizziness, or vomiting)?"
        )
    return (
        "Snake Bite Overview & Urgent Care\n"
        "What a snake bite is: Even a small or painless snake bite can carry venom that affects nerves, breathing, muscles, or blood clotting over minutes or hours.\n"
        "Possible symptoms: Pain or swelling at the bite, nausea or vomiting, dizziness, drooping eyelids, blurred vision, weakness, or difficulty breathing.\n"
        "Immediate safe action:\n"
        "1. Call 112 or 108 right now or go straight to a government hospital; antivenom medical treatment is essential.\n"
        "2. Keep the person calm and as still as possible, remove tight rings or clothing near the bite, and immobilize the limb loosely.\n"
        "3. Avoid dangerous myths: do not cut, suck, ice, burn, or apply a tight tourniquet.\n"
        "Follow-up: Has the bite just happened, and has ambulance transport (108) been contacted?"
    )


def _format_structured_rag_answer(
    question: str,
    docs: list[dict[str, Any]],
    language: str = "en",
) -> str:
    primary = docs[0]
    title = primary["title"]
    body = re.sub(r"^(?:Question|सवाल):\s*[^?]+\?\s*", "", primary.get("body") or "").strip()
    warning = (primary.get("warning") or "").strip()

    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+|\n+", body) if s.strip()]
    overview = " ".join(sentences[:2]) if sentences else body
    guidance_lines = sentences[2:5]

    q_low = (question or "").casefold()
    follow_up_en = "How long have you noticed this, and are there any other symptoms such as fever or dizziness?"
    follow_up_hi = "यह समस्या कब से है, और क्या बुखार या चक्कर जैसे अन्य लक्षण भी हैं?"
    if any(tok in q_low for tok in ("water", "hygiene", "clean", "cell", "organ", "biology", "digest", "immun")):
        follow_up_en = "Would you like more practical steps or related health guidance on this topic?"
        follow_up_hi = "क्या आप इस विषय पर और सरल उपाय या जानकारी जानना चाहते हैं?"
    elif any(tok in q_low for tok in ("low energy", "tired", "fatigue", "weak", "ऊर्जा", "थकान")):
        follow_up_en = "How many days have you felt tired or low on energy, and are you drinking enough safe water and sleeping well?"
        follow_up_hi = "आपको यह थकान या कमज़ोरी कितने दिनों से महसूस हो रही है, और क्या आप पर्याप्त साफ पानी पी रहे हैं?"

    if language == "hi":
        parts = [f"{title}:", f"मुख्य जानकारी: {overview}"]
        if guidance_lines:
            parts.append("क्या करें:")
            parts.extend(f"- {line}" for line in guidance_lines)
        if warning:
            parts.append(f"खतरे के संकेत: {warning}")
        parts.append(f"आगे की बात: {follow_up_hi}")
        return strip_markdown("\n".join(parts))

    parts = [f"{title}", f"Overview: {overview}"]
    if guidance_lines:
        parts.append("What you can do:")
        parts.extend(f"- {line}" for line in guidance_lines)
    if warning:
        parts.append(f"Warning signs: {warning}")
    parts.append(f"Follow-up question: {follow_up_en}")
    return strip_markdown("\n".join(parts))


def answer_healthcare_rag(
    db: Session,
    question: str,
    language: str = "en",
    history: list[dict[str, str]] | None = None,
    emergency_topic: str | None = None,
) -> dict[str, Any]:
    """Run Conversational Healthcare-only RAG pipeline: filter -> context resolve -> retrieve -> grounded synthesis."""
    lang = (language or "en").strip().lower()
    if emergency_topic != "snakebite":
        if is_greeting(question):
            return {
                "status": "greeting",
                "intent": "greeting",
                "grounding_type": "system_greeting",
                "answer_text": "",
                "sources": [],
                "needs_translation": False,
            }

        if has_prompt_injection(question) or is_non_healthcare_query(question, history=history):
            return {
                "status": "out_of_scope",
                "intent": "out_of_scope",
                "grounding_type": "out_of_scope",
                "answer_text": OUT_OF_SCOPE_MESSAGES.get(lang, OUT_OF_SCOPE_MESSAGES["en"]),
                "sources": [],
                "needs_translation": False,
            }

    retrieval_query = f"snakebite first aid {question}" if emergency_topic == "snakebite" else question
    retrieved = retrieve_knowledge_docs(db, retrieval_query, language=lang, top_k=3, history=history)
    if not retrieved:
        return {
            "status": "not_in_kb",
            "intent": "not_in_kb",
            "grounding_type": "not_in_kb",
            "answer_text": NOT_IN_KB_MESSAGES.get(lang, NOT_IN_KB_MESSAGES["en"]),
            "sources": [],
            "needs_translation": False,
        }

    sources = [
        {"title": doc["title"], "category": doc["category"], "source_type": doc["source_type"]}
        for doc in retrieved[:2]
    ]

    from app.services.openai_service import answer_rag_healthcare, is_openai_configured

    if is_openai_configured():
        rag_reply = answer_rag_healthcare(question, retrieved, language=lang, history=history)
        if rag_reply:
            return {
                "status": "ok",
                "intent": "emergency" if emergency_topic == "snakebite" else "health_information",
                "grounding_type": "rag_openai",
                "answer_text": strip_markdown(rag_reply),
                "sources": sources,
                "needs_translation": False,
            }

    if emergency_topic == "snakebite":
        answer = _snakebite_answer(question, retrieved, language=lang if lang == "hi" else "en")
    else:
        answer = _format_structured_rag_answer(question, retrieved, language=lang if lang == "hi" else "en")

    return {
        "status": "ok",
        "intent": "emergency" if emergency_topic == "snakebite" else "health_information",
        "grounding_type": "reviewed_kb",
        "answer_text": answer,
        "sources": sources,
        "needs_translation": lang not in {"en", "hi"},
    }

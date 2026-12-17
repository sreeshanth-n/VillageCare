"""Small, explainable educational recommendations from user-provided or reviewed facts."""

from __future__ import annotations


EDUCATIONAL_DISTINCTION = {
    "en": "Educational awareness reminder only — not a medical diagnosis or treatment change.",
    "hi": "यह केवल सामान्य स्वास्थ्य जागरूकता है — बीमारी की जाँच या इलाज में बदलाव नहीं।",
    "te": "ఇది కేవలం సాధారణ ఆరోగ్య అవగాహన మాత్రమే — వ్యాధి నిర్ధారణ లేదా చికిత్స మార్పు కాదు.",
    "ta": "இது பொதுவான சுகாதார விழிப்புணர்வு மட்டுமே — நோய் கண்டறிதல் அல்லது சிகிச்சை மாற்றம் அல்ல.",
}

RULE_REGIONAL_COPY = {
    "missed_dose": {
        "title_te": "మందు సమయం గుర్తు చేయడంలో సహాయం",
        "content_te": "ఇటీవల ఒక మందు సమయం తప్పింది. రాసిన ప్రిస్క్రిప్షన్‌ను అనుసరించండి; సందేహం ఉంటే ఆరోగ్య కార్యకర్తను అడగండి. అదనపు మోతాదు తీసుకోకండి.",
        "why_te": "ఇటీవల ఒక రిమైండర్ మిస్ అయిందని నమోదైంది.",
        "title_ta": "மருந்து நேர நினைவூட்டல் உதவி",
        "content_ta": "சமீபத்தில் ஒரு மருந்து நேரம் தவறியது. மருந்துச் சீட்டில் எழுதியபடி தொடரவும்; கூடுதல் அளவு எடுக்க வேண்டாம்.",
        "why_ta": "சமீபத்திய நினைவூட்டி தவறியதாகப் பதிவாகியுள்ளது.",
    },
    "follow_up": {
        "title_te": "మీ తదుపరి పరీక్ష తేదీని చూడండి",
        "content_te": "సమీక్షించిన పత్రంలో తదుపరి పరీక్ష తేదీ ఉంది. ఆరోగ్య కేంద్రంలో తేదీని నిర్ధారించుకోండి.",
        "why_te": "సమీక్షించిన పత్రంలో తదుపరి పరీక్ష తేదీ కనిపించింది.",
        "title_ta": "மீண்டும் பரிசோதனை தேதியைச் சரிபார்க்கவும்",
        "content_ta": "சரிபார்க்கப்பட்ட ஆவணத்தில் மீண்டும் வரும் தேதி உள்ளது. சுகாதார மையத்தில் உறுதிப்படுத்தவும்.",
        "why_ta": "சரிபார்க்கப்பட்ட ஆவணத்தில் மீண்டும் வரும் தேதி உள்ளது.",
    },
    "vaccine_due": {
        "title_te": "పిల్లల టీకా కార్డు తనిఖీ చేయండి",
        "content_te": "అంచనా ప్రకారం సాధారణ టీకా సమయం వచ్చి ఉండవచ్చు. ఆరోగ్య కేంద్రంలో కార్డును నిర్ధారించుకోండి.",
        "why_te": "పిల్లల పుట్టిన తేదీ ఆధారంగా టీకా సమయం దగ్గరలో ఉంది.",
        "title_ta": "குழந்தையின் தடுப்பூசி அட்டையைச் சரிபார்க்கவும்",
        "content_ta": "கணக்கீட்டின்படி வழக்கமான தடுப்பூசி நேரம் வந்திருக்கலாம். சுகாதார மையத்தில் அட்டையை உறுதிப்படுத்தவும்.",
        "why_ta": "நீங்கள் உள்ளிட்ட பிறந்த தேதியின் அடிப்படையில் தடுப்பூசி நேரம் கணிக்கப்பட்டது.",
    },
    "maternal": {
        "title_te": "గర్భధారణ తనిఖీలను కొనసాగించండి",
        "content_te": "ఆరోగ్య కేంద్రం సూచించిన గర్భధారణ తనిఖీలకు హాజరుకండి. పరీక్షలు మరియు పోషకాహారం గురించి అడగండి.",
        "why_te": "సమీక్షించిన పత్రంలో గర్భధారణ సంబంధిత వివరాలు ఉన్నాయి.",
        "title_ta": "கர்ப்பகால பரிசோதனைகளைத் தொடரவும்",
        "content_ta": "சுகாதார மையம் பரிந்துரைக்கும் கர்ப்பகால பரிசோதனைகளுக்குச் செல்லுங்கள்.",
        "why_ta": "சரிபார்க்கப்பட்ட ஆவணத்தில் கர்ப்பகால பராமரிப்பு குறிப்பு உள்ளது.",
    },
    "chronic_followup": {
        "title_te": "నిర్ణయించిన ఆరోగ్య పరీక్షలు చేయించుకోండి",
        "content_te": "బీపీ లేదా షుగర్ సంరక్షణ గురించి ఆరోగ్య కార్యకర్తతో రూపొందించిన తనిఖీ ప్రణాళికను కొనసాగించండి.",
        "why_te": "సమీక్షించిన పత్రంలో రక్తపోటు లేదా చక్కెర సంరక్షణ ప్రస్తావన ఉంది.",
        "title_ta": "திட்டமிட்ட பரிசோதனைகளைத் தொடரவும்",
        "content_ta": "இரத்த அழுத்தம் அல்லது சர்க்கரை பராமரிப்பு திட்டத்தைச் சுகாதாரப் பணியாளருடன் தொடரவும்.",
        "why_ta": "சரிபார்க்கப்பட்ட ஆவணத்தில் இரத்த அழுத்தம் அல்லது சர்க்கரை குறிப்பு உள்ளது.",
    },
    "elderly": {
        "title_te": "నియమిత ఆరోగ్య పరీక్షలు చేయించుకోండి",
        "content_te": "బీపీ మరియు షుగర్ తనిఖీలను క్రమంగా చేయించుకుని మీ మందుల జాబితాను తీసుకెళ్లండి.",
        "why_te": "మీ ప్రొఫైల్‌లో వయస్సు 60 సంవత్సరాలు లేదా అంతకంటే ఎక్కువ ఉంది.",
        "title_ta": "வழக்கமான சுகாதாரப் பரிசோதனைகளைச் செய்யுங்கள்",
        "content_ta": "திட்டமிட்ட பரிசோதனைகளுக்குச் செல்லும்போது உங்கள் மருந்துப் பட்டியலை எடுத்துச் செல்லுங்கள்.",
        "why_ta": "உங்கள் சுயவிவரத்தில் வயது 60 அல்லது அதற்கு மேல் உள்ளது.",
    },
    "medicine_safety": {
        "title_te": "మీ మందుల జాబితాను వెంట తీసుకెళ్లండి",
        "content_te": "ఆరోగ్య కేంద్రానికి వెళ్లేటప్పుడు సమీక్షించిన పత్రాన్ని తీసుకెళ్లండి. మందు మార్చే ముందు వైద్యుడిని అడగండి.",
        "why_te": "సమీక్షించిన పత్రంలో మందుల వివరాలు ఉన్నాయి.",
        "title_ta": "உங்கள் மருந்துப் பட்டியலை எடுத்துச் செல்லுங்கள்",
        "content_ta": "மருத்துவமனைக்குச் செல்லும்போது சரிபார்க்கப்பட்ட ஆவணத்தை எடுத்துச் செல்லுங்கள்.",
        "why_ta": "சரிபார்க்கப்பட்ட ஆவணத்தில் மருந்து விவரங்கள் உள்ளன.",
    },
    "symptom_followup": {
        "title_te": "వ్యక్తిగత వైద్య సలహా తీసుకోండి",
        "content_te": "ఈ యాప్ లక్షణాలను నిర్ధారించదు. లక్షణాలు కొనసాగితే లేదా పెరిగితే ఆరోగ్య కార్యకర్తను సంప్రదించండి.",
        "why_te": "మీరు ఇటీవల లక్షణాల సమాచారాన్ని శోధించారు.",
        "title_ta": "நேரடி மருத்துவ ஆலோசனை பெறுங்கள்",
        "content_ta": "இந்த தளம் நோயைக் கண்டறியாது. அறிகுறிகள் தொடர்ந்தால் சுகாதாரப் பணியாளரை அணுகவும்.",
        "why_ta": "சமீபத்தில் நீங்கள் அறிகுறி தகவலைத் தேடினீர்கள்.",
    },
    "child": {
        "title_te": "పిల్లల ఆరోగ్య పరీక్షలకు వెళ్లండి",
        "content_te": "ఆరోగ్య కేంద్రానికి వెళ్లేటప్పుడు పిల్లల పెరుగుదల మరియు టీకా కార్డు తీసుకెళ్లండి.",
        "why_te": "మీ ప్రొఫైల్‌లో 5 ఏళ్ల లోపు వయస్సు నమోదై ఉంది.",
        "title_ta": "குழந்தை நலப் பரிசோதனைகளுக்குச் செல்லுங்கள்",
        "content_ta": "சுகாதார மையத்திற்குச் செல்லும்போது குழந்தையின் வளர்ச்சி மற்றும் தடுப்பூசி அட்டையைக் கொண்டு செல்லுங்கள்.",
        "why_ta": "உங்கள் சுயவிவரத்தில் 5 வயதுக்குட்பட்ட குழந்தை என உள்ளது.",
    },
}


def build_recommendations(context: dict, enabled_rules: set[str]) -> list[dict]:
    """Return at most three cards. No diagnosis, medication, or dose decisions."""
    cards: list[dict] = []

    def add(rule: str, title_en: str, title_hi: str, body_en: str, body_hi: str, why_en: str, why_hi: str):
        if rule in enabled_rules and len(cards) < 3:
            regional = RULE_REGIONAL_COPY.get(rule, {})
            cards.append({
                "rule_key": rule,
                "is_educational_only": True,
                "title_en": title_en, "title_hi": title_hi,
                "title_te": regional.get("title_te", title_en),
                "title_ta": regional.get("title_ta", title_en),
                "content_en": body_en, "content_hi": body_hi,
                "content_te": regional.get("content_te", body_en),
                "content_ta": regional.get("content_ta", body_en),
                "why_en": why_en, "why_hi": why_hi,
                "why_te": regional.get("why_te", why_en),
                "why_ta": regional.get("why_ta", why_en),
            })

    if context.get("missed_doses", 0):
        add("missed_dose", "A little support with reminders", "दवा की याद में थोड़ी मदद",
            "If a dose was missed, follow the written prescription and ask a health worker if you are unsure. Do not take an extra dose to make up for it.",
            "यदि कोई खुराक छूट गई हो, तो लिखी पर्ची का पालन करें। संदेह हो तो स्वास्थ्यकर्मी से पूछें। छूटी खुराक की भरपाई के लिए अतिरिक्त दवा न लें।",
            "A recent reminder was recorded as missed.", "हाल की एक दवा याद छूटी हुई दर्ज हुई है।")
    if context.get("follow_up_due"):
        add("follow_up", "Check your follow-up date", "जाँच की अगली तारीख देखें",
            "A reviewed medical document mentions a follow-up date. Contact your health centre to confirm the visit.",
            "जाँची गई पर्ची में अगली मुलाकात की तारीख है। मुलाकात की पुष्टि के लिए स्वास्थ्य केंद्र से संपर्क करें।",
            "A follow-up date was found in a reviewed document.", "जाँची गई पर्ची में अगली मुलाकात की तारीख मिली।")
    if context.get("child_vaccine_due"):
        add("vaccine_due", "Check your child's vaccine card", "बच्चे का टीका कार्ड जाँचें",
            "The date calculator estimates a routine vaccine may be due. Take the card to a health centre to confirm.",
            "तारीख कैलकुलेटर के अनुसार नियमित टीका लगने का समय हो सकता है। पुष्टि के लिए कार्ड स्वास्थ्य केंद्र ले जाएँ।",
            "You entered a child's date of birth and an estimated vaccine date is today or earlier.",
            "आपने बच्चे की जन्मतिथि दी है और अनुमानित टीके की तारीख आज या पहले की है।")
    if context.get("pregnancy_context"):
        add("maternal", "Keep pregnancy check-ups", "गर्भावस्था की जाँच जारी रखें",
            "Attend the check-ups recommended by your health centre. Ask them about tests, vaccines, and birth planning.",
            "स्वास्थ्य केंद्र द्वारा सुझाई जाँच कराएँ। जाँच, टीकों और प्रसव की तैयारी के बारे में पूछें।",
            "A reviewed document includes pregnancy-related wording.", "जाँची गई पर्ची में गर्भावस्था से जुड़ा उल्लेख है।")
    if context.get("chronic_context"):
        add("chronic_followup", "Keep planned health checks", "तय स्वास्थ्य जाँच कराएँ",
            "A reviewed document mentions blood pressure or blood sugar care. Keep the follow-up plan made with your health worker.",
            "जाँची गई पर्ची में रक्तचाप या शुगर की देखभाल का उल्लेख है। स्वास्थ्यकर्मी के साथ बनी जाँच योजना अपनाएँ।",
            "A reviewed document mentions blood pressure or blood sugar.", "जाँची गई पर्ची में रक्तचाप या शुगर का उल्लेख है।")
    if context.get("age") is not None and context["age"] >= 60:
        add("elderly", "Keep regular health checks", "नियमित स्वास्थ्य जाँच कराएँ",
            "Keep planned blood pressure and sugar check-ups, and bring your medicine list to the visit.",
            "तय रक्तचाप और शुगर की जाँच कराएँ और मुलाकात पर दवाओं की सूची साथ ले जाएँ।",
            "Your profile lists age 60 or above.", "आपकी प्रोफ़ाइल में उम्र 60 वर्ष या अधिक है।")
    if context.get("reviewed_medicines"):
        add("medicine_safety", "Bring your medicine list", "दवाओं की सूची साथ रखें",
            "Keep the reviewed prescription with you at appointments. Ask a health worker before changing or stopping a medicine.",
            "जाँच की गई पर्ची मुलाकात पर साथ रखें। दवा बदलने या रोकने से पहले स्वास्थ्यकर्मी से पूछें।",
            "A reviewed medical document contains medicine entries.", "जाँची गई पर्ची में दवाओं का उल्लेख है।")
    if context.get("recent_symptom"):
        add("symptom_followup", "Ask for personal advice", "व्यक्तिगत सलाह लें",
            "This site cannot assess symptoms. Contact a health worker if the symptom continues, worsens, or worries you; seek urgent help for severe symptoms.",
            "यह साइट लक्षणों की जाँच नहीं कर सकती। लक्षण बने रहें, बढ़ें या चिंता हो तो स्वास्थ्यकर्मी से संपर्क करें; गंभीर लक्षण में तुरंत मदद लें।",
            "You recently searched for symptom information.", "आपने हाल में लक्षण की जानकारी खोजी।")
    if context.get("age") is not None and context["age"] < 5:
        add("child", "Keep child health visits", "बच्चे की स्वास्थ्य जाँच कराएँ",
            "Bring the child's growth and vaccination card to regular health-centre visits.",
            "नियमित स्वास्थ्य केंद्र मुलाकात पर बच्चे की बढ़त और टीकाकरण कार्ड साथ ले जाएँ।",
            "Your profile lists a child younger than 5 years.", "आपकी प्रोफ़ाइल में उम्र 5 वर्ष से कम है।")
    return cards[:3]

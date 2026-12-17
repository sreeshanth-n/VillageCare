"""Offline plain-language definitions for common health terms and shorthand."""

import re


CONCEPTS = [
    ("fever;pyrexia;high temperature", "temperature above usual", "सामान्य से अधिक तापमान"),
    ("infection;infected;infectious", "illness caused by germs", "कीटाणुओं से होने वाली बीमारी"),
    ("inflammation;inflamed;swelling", "a sore or swollen part of the body", "शरीर के हिस्से में दर्द या सूजन"),
    ("pain;ache;discomfort", "a hurt or sore feeling", "दर्द या तकलीफ"),
    ("headache;head pain;migraine", "pain in the head", "सिर में दर्द"),
    ("diarrhea;diarrhoea;loose motions", "loose or watery stools", "पतला या पानी जैसा मल"),
    ("dehydration;dehydrated;fluid loss", "too little water in the body", "शरीर में पानी की कमी"),
    ("nausea;queasy;feeling sick", "feeling like you may vomit", "उल्टी जैसा लगना"),
    ("vomiting;emesis;throwing up", "bringing food or liquid back up", "खाया या पिया हुआ बाहर आना"),
    ("cough;coughing;chest cough", "air pushed out of the throat or chest", "गले या छाती से खाँसी आना"),
    ("breathlessness;shortness of breath;dyspnea", "difficulty breathing", "साँस लेने में दिक्कत"),
    ("hypertension;high blood pressure;raised BP", "blood pushing too strongly in the blood tubes", "खून की नसों में दबाव बढ़ना"),
    ("hypotension;low blood pressure;low BP", "blood pressure lower than usual", "सामान्य से कम रक्तचाप"),
    ("diabetes;diabetic;high blood sugar", "too much sugar in the blood", "खून में शुगर की मात्रा बढ़ना"),
    ("hypoglycemia;low blood sugar;low sugar", "too little sugar in the blood", "खून में शुगर कम होना"),
    ("anaemia;anemia;low haemoglobin", "too little blood pigment to carry oxygen", "खून में हीमोग्लोबिन कम होना"),
    ("haemoglobin;hemoglobin;hb", "part of blood that carries oxygen", "खून का हिस्सा जो शरीर में ऑक्सीजन पहुँचाता है"),
    ("malnutrition;undernutrition;poor nutrition", "not getting enough healthy food", "शरीर को पूरा पोषण न मिलना"),
    ("appetite;hungry;hunger", "wanting to eat", "खाने की इच्छा"),
    ("allergy;allergic;allergic reaction", "the body reacting strongly to something", "किसी चीज़ से शरीर की तेज प्रतिक्रिया"),
    ("rash;skin rash;skin irritation", "a change or irritation on the skin", "त्वचा पर दाने या जलन"),
    ("itching;itch;pruritus", "an uncomfortable feeling that makes you want to scratch", "खुजली"),
    ("constipation;constipated;hard stools", "difficulty passing stool", "मल निकालने में कठिनाई"),
    ("urinary infection;uti;urine infection", "germs causing illness in the urine path", "पेशाब की नली में कीटाणुओं का संक्रमण"),
    ("tuberculosis;tb;consumption", "a germ illness that often affects the lungs", "कीटाणुओं की बीमारी जो अक्सर फेफड़ों को प्रभावित करती है"),
    ("malaria;malarial;malarial fever", "an illness spread by some mosquitoes", "कुछ मच्छरों से फैलने वाली बीमारी"),
    ("dengue;dengue fever;breakbone fever", "an illness spread by some mosquitoes", "कुछ मच्छरों से फैलने वाली बीमारी"),
    ("jaundice;yellow eyes;yellow skin", "yellowing of the skin or eyes", "त्वचा या आँखों का पीला पड़ना"),
    ("seizure;convulsion;fit", "a sudden shaking or loss of awareness", "अचानक झटके आना या होश कम होना"),
    ("fainting;faint;passed out", "briefly losing awareness", "कुछ समय के लिए होश खोना"),
    ("swelling;edema;oedema", "a body part becoming larger or puffy", "शरीर के हिस्से में सूजन"),
    ("wound;cut;injury", "a hurt place on the body", "शरीर पर चोट या घाव"),
    ("bleeding;blood loss;haemorrhage", "blood coming from the body", "शरीर से खून निकलना"),
    ("fracture;broken bone;bone break", "a cracked or broken bone", "हड्डी में दरार या टूटना"),
    ("burn;burn injury;scald", "skin hurt by heat or a hot liquid", "गर्मी या गरम चीज़ से त्वचा जलना"),
    ("pregnancy;pregnant;gestation", "a baby growing in the womb", "गर्भ में बच्चे का बढ़ना"),
    ("antenatal;prenatal;before birth", "care and checks during pregnancy", "गर्भावस्था के समय की देखभाल और जाँच"),
    ("postnatal;postpartum;after birth", "care after a baby is born", "बच्चे के जन्म के बाद की देखभाल"),
    ("newborn;neonate;new-born", "a baby in the first month after birth", "जन्म के पहले महीने का बच्चा"),
    ("breastfeeding;breast feed;chest feeding", "feeding a baby with breast milk", "माँ का दूध पिलाना"),
    ("immunization;vaccination;vaccine", "a dose that helps protect against some illnesses", "कुछ बीमारियों से बचाने वाला टीका"),
    ("pulse;heart rate;hr", "how many times the heart beats in a minute", "एक मिनट में दिल कितनी बार धड़कता है"),
    ("respiration;respiratory rate;rr", "how many breaths are taken in a minute", "एक मिनट में साँसों की गिनती"),
    ("temperature;body temperature;temp", "how warm or cool the body is", "शरीर कितना गर्म या ठंडा है"),
    ("blood pressure;bp;pressure", "the force of blood moving through the body", "शरीर में खून बहने का दबाव"),
    ("dose;dosage;amount", "how much medicine to take at one time", "एक बार में कितनी दवा लेनी है"),
    ("frequency;daily;times a day", "how often to take medicine", "दवा कितनी बार लेनी है"),
    ("duration;course;for days", "how long to take a medicine", "दवा कितने समय तक लेनी है"),
    ("prescription;rx;doctor note", "written instructions from a health professional", "स्वास्थ्यकर्मी द्वारा लिखे निर्देश"),
    ("diagnosis;diagnosed;condition", "the name of an illness found after a check-up", "जाँच के बाद बीमारी का नाम"),
    ("symptom;sign;warning sign", "a change that may happen when someone is unwell", "बीमार होने पर दिखने वाला बदलाव"),
    ("follow-up;review;return visit", "a later visit to check how things are going", "हाल जानने के लिए अगली जाँच"),
    ("antibiotic;antibiotics;antibacterial", "medicine used for some infections caused by bacteria", "कुछ बैक्टीरिया के संक्रमण में दी जाने वाली दवा"),
    ("analgesic;painkiller;pain medicine", "medicine used to reduce pain", "दर्द कम करने की दवा"),
    ("antipyretic;fever medicine;fever reducer", "medicine used to reduce fever", "बुखार कम करने की दवा"),
    ("antihistamine;allergy medicine;allergy tablet", "medicine used for some allergy symptoms", "एलर्जी के कुछ लक्षणों की दवा"),
    ("reflux;acid reflux;heartburn", "stomach acid coming up and causing a burning feeling", "पेट का अम्ल ऊपर आने से जलन"),
    ("cholesterol;lipids;blood fats", "fat-like material carried in the blood", "खून में मौजूद चर्बी जैसा पदार्थ"),
    ("kidney;renal;urinary organ", "the body part that filters waste from blood", "खून से गंदगी छानने वाला अंग"),
    ("liver;hepatic;liver function", "the body part that processes food and medicines", "खाना और दवाएँ सँभालने वाला अंग"),
    ("lung;pulmonary;respiratory organ", "the body part used for breathing", "साँस लेने वाला अंग"),
]

ABBREVIATIONS = {
    "OD": ("once a day", "दिन में एक बार"), "O.D.": ("once a day", "दिन में एक बार"),
    "BD": ("twice a day", "दिन में दो बार"), "BID": ("twice a day", "दिन में दो बार"),
    "B.D.": ("twice a day", "दिन में दो बार"), "TDS": ("three times a day", "दिन में तीन बार"),
    "TID": ("three times a day", "दिन में तीन बार"), "QID": ("four times a day", "दिन में चार बार"),
    "QDS": ("four times a day", "दिन में चार बार"), "SOS": ("only if needed, as the doctor said", "डॉक्टर की सलाह पर ज़रूरत होने पर"),
    "PRN": ("only if needed, as the doctor said", "डॉक्टर की सलाह पर ज़रूरत होने पर"),
    "AC": ("before food", "खाने से पहले"), "A.C.": ("before food", "खाने से पहले"),
    "PC": ("after food", "खाने के बाद"), "P.C.": ("after food", "खाने के बाद"),
    "HS": ("at bedtime", "सोने से पहले"), "H.S.": ("at bedtime", "सोने से पहले"),
    "PO": ("by mouth", "मुँह से"), "P.O.": ("by mouth", "मुँह से"),
    "Rx": ("prescription", "दवा का पर्चा"), "Tab": ("tablet", "गोली"),
    "Cap": ("capsule", "कैप्सूल"), "Syp": ("syrup", "सिरप"),
    "Inj": ("injection", "इंजेक्शन"), "IM": ("injection into a muscle", "मांसपेशी में इंजेक्शन"),
    "IV": ("medicine into a vein", "नस में दवा"), "BP": ("blood pressure", "रक्तचाप"),
    "HR": ("heart rate", "दिल की धड़कन की गिनती"), "RR": ("breathing rate", "साँसों की गिनती"),
    "Temp": ("body temperature", "शरीर का तापमान"), "ORS": ("salts mixed with clean water", "साफ पानी में घोलने वाला नमक"),
    "FBS": ("blood sugar checked before food", "खाने से पहले की शुगर जाँच"), "RBS": ("blood sugar checked at any time", "किसी भी समय की शुगर जाँच"),
    "CBC": ("a report that counts blood cells", "खून की कोशिकाओं की गिनती की जाँच"),
    "WBC": ("white blood cells that help fight germs", "कीटाणुओं से लड़ने वाली सफेद रक्त कोशिकाएँ"),
    "RBC": ("red blood cells that carry oxygen", "ऑक्सीजन ले जाने वाली लाल रक्त कोशिकाएँ"),
    "Hb": ("hemoglobin, a part of blood", "हीमोग्लोबिन, खून का एक हिस्सा"),
    "ECG": ("a test that records the heart beat", "दिल की धड़कन दर्ज करने वाली जाँच"),
    "X-ray": ("a picture that helps check bones and some body parts", "हड्डियों और कुछ अंगों की तस्वीर वाली जाँच"),
    "USG": ("an ultrasound scan", "अल्ट्रासाउंड जाँच"), "MRI": ("a detailed body scan", "शरीर की विस्तृत तस्वीर वाली जाँच"),
    "CT": ("a detailed body scan made with X-rays", "एक्स-रे से शरीर की विस्तृत तस्वीर"),
    "TB": ("tuberculosis", "तपेदिक"), "DM": ("diabetes", "मधुमेह"), "HTN": ("high blood pressure", "उच्च रक्तचाप"),
    "UTI": ("urine infection", "पेशाब की नली का संक्रमण"), "ANC": ("pregnancy check-up", "गर्भावस्था की जाँच"),
    "PNC": ("check-up after birth", "प्रसव के बाद की जाँच"), "OPD": ("clinic visit", "अस्पताल के बाहरी विभाग की जाँच"),
    "PHC": ("local primary health centre", "पास का प्राथमिक स्वास्थ्य केंद्र"),
    "ENT": ("ear, nose, and throat", "कान, नाक और गला"), "SOS": ("only if needed, as the doctor said", "डॉक्टर की सलाह पर ज़रूरत होने पर"),
    "STAT": ("right away", "तुरंत"), "NPO": ("do not eat or drink until a health worker says", "स्वास्थ्यकर्मी के कहने तक कुछ खाएँ-पिएँ नहीं"),
}

GLOSSARY: dict[str, dict[str, str]] = {}
for names, english, hindi in CONCEPTS:
    for name in names.split(";"):
        GLOSSARY[name.casefold()] = {"en": english, "hi": hindi}
for name, (english, hindi) in ABBREVIATIONS.items():
    GLOSSARY[name.casefold()] = {"en": english, "hi": hindi}


def simplify_medical_text(text: str, language: str = "en") -> str:
    """Expand only standalone, requested prescription abbreviations."""
    result = text or ""
    allowed = {"od", "bd", "tds", "sos", "ac", "pc", "hs", "tab", "cap", "syp", "inj", "bp", "rx"}
    for term in sorted(allowed, key=len, reverse=True):
        plain = GLOSSARY[term]["hi" if language == "hi" else "en"]
        result = re.sub(rf"(?<!\w){re.escape(term)}(?!\w)", plain, result, flags=re.IGNORECASE)
    return result


def words_explained(text: str, language: str = "en") -> list[dict[str, str]]:
    """Return other glossary terms separately, without rewriting the sentence."""
    allowed_abbreviations = {"od", "bd", "tds", "sos", "ac", "pc", "hs", "tab", "cap", "syp", "inj"}
    found: list[dict[str, str]] = []
    for term in sorted(GLOSSARY, key=len, reverse=True):
        if term in allowed_abbreviations:
            continue
        if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text or "", flags=re.IGNORECASE):
            found.append({"word": term, "meaning": GLOSSARY[term]["hi" if language == "hi" else "en"]})
    return found

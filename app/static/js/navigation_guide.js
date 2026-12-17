/**
 * VillageCare — Role-Aware "Help Me Find Something" Navigation Guide
 * Helps patients, healthcare workers, and administrators find real existing pages
 * in English, Hindi, Telugu, and Tamil without duplicating navigation menus or
 * exposing restricted routes across roles.
 */
(function () {
    "use strict";

    const GUIDE_UI_STRINGS = {
        en: {
            title: "Help Me Find Something",
            subtitle: "Search or tap a common question to jump straight to the right page.",
            search_placeholder: "Search pages or ask e.g. Where can I find my prescriptions?",
            common_heading: "Common questions",
            pages_heading: "Available pages for your account",
            open_page: "Open Page",
            close: "Close",
            listen: "Listen",
            stop: "Stop",
            empty: "No matching page found for your role. Try words like appointments, prescriptions, medicines, records, or emergency.",
            role_patient: "Patient Portal",
            role_healthcare_worker: "Healthcare Worker Portal",
            role_admin: "Admin Portal",
            where_prefix: "Where to find:"
        },
        hi: {
            title: "कोई चीज़ खोजने में मदद",
            subtitle: "सही पेज पर सीधे जाने के लिए खोजें या किसी सामान्य प्रश्न पर टैप करें।",
            search_placeholder: "खोजें, जैसे: मेरे पर्चे कहाँ मिलेंगे?",
            common_heading: "सामान्य प्रश्न",
            pages_heading: "आपके खाते के उपलब्ध पेज",
            open_page: "पेज खोलें",
            close: "बंद करें",
            listen: "सुनें",
            stop: "रोकें",
            empty: "आपकी भूमिका के लिए कोई मिलता पेज नहीं मिला। अपॉइंटमेंट, पर्चा, दवा या आपातकाल लिखकर देखें।",
            role_patient: "रोगी पोर्टल",
            role_healthcare_worker: "स्वास्थ्य कार्यकर्ता पोर्टल",
            role_admin: "प्रशासन पोर्टल",
            where_prefix: "कहाँ मिलेगा:"
        },
        te: {
            title: "సమాచారం కనుగొనడంలో సహాయం",
            subtitle: "సరైన పేజీకి నేరుగా వెళ్లడానికి శోధించండి లేదా సాధారణ ప్రశ్నపై నొక్కండి.",
            search_placeholder: "వెతకండి, ఉదా: నా ప్రిస్క్రిప్షన్లు ఎక్కడ ఉంటాయి?",
            common_heading: "సాధారణ ప్రశ్నలు",
            pages_heading: "మీ ఖాతాకు అందుబాటులో ఉన్న పేజీలు",
            open_page: "పేజీ తెరవండి",
            close: "మూసివేయండి",
            listen: "వినండి",
            stop: "ఆపండి",
            empty: "మీ పాత్రకు సరిపోలే పేజీ కనుగొనబడలేదు. అపాయింట్‌మెంట్లు, ప్రిస్క్రిప్షన్లు లేదా మందులు అని ప్రయత్నించండి.",
            role_patient: "రోగి పోర్టల్",
            role_healthcare_worker: "ఆరోగ్య కార్యకర్త పోర్టల్",
            role_admin: "అడ్మిన్ పోర్టల్",
            where_prefix: "ఎక్కడ చూడాలి:"
        },
        ta: {
            title: "தேடுவதற்கு உதவி",
            subtitle: "சரியான பக்கத்திற்கு நேரடியாக செல்ல தேடுங்கள் அல்லது பொதுவான கேள்வியைத் தட்டவும்.",
            search_placeholder: "தேடுங்கள், எ.கா: என் மருந்துச் சீட்டு எங்கே உள்ளது?",
            common_heading: "பொதுவான கேள்விகள்",
            pages_heading: "உங்கள் கணக்கிற்கு கிடைக்கும் பக்கங்கள்",
            open_page: "பக்கத்தைத் திற",
            close: "மூடு",
            listen: "கேள்",
            stop: "நிறுத்து",
            empty: "பொருந்தும் பக்கம் கிடைக்கவில்லை. சந்திப்பு, மருந்துச் சீட்டு, மருந்துகள் என தேடவும்.",
            role_patient: "நோயாளி தளம்",
            role_healthcare_worker: "சுகாதார பணியாளர் தளம்",
            role_admin: "நிர்வாக தளம்",
            where_prefix: "எங்கே காணலாம்:"
        }
    };

    const CATALOG_BY_ROLE = {
        patient: [
            {
                id: "dashboard",
                view: "dashboard",
                icon: "home",
                title: { en: "Home", hi: "होम", te: "హోమ్", ta: "முகப்பு" },
                path: { en: "Sidebar → Home", hi: "साइडबार → होम", te: "సైడ్‌బార్ → హోమ్", ta: "பக்கப்பட்டி → முகப்பு" },
                desc: {
                    en: "Daily overview with next medicine due, Scan Paper, Talk to Us, My Health Worker, and 108 emergency help.",
                    hi: "दैनिक सारांश: अगली दवा, पर्चा स्कैन, बात करें, मेरे स्वास्थ्य कार्यकर्ता और 108 आपातकालीन मदद।",
                    te: "రోజువారీ సారాంశం: తదుపరి మందు, పేపర్ స్కాన్, మాట్లాడండి, ఆరోగ్య కార్యకర్త మరియు 108 అత్యవసర సహాయం.",
                    ta: "தினசரி சுருக்கம்: அடுத்த மருந்து, சீட்டு ஸ்கேன், பேசவும், சுகாதார பணியாளர் மற்றும் 108 அவசர உதவி."
                },
                questions: ["Where is home?", "Where do I start?"],
                keywords: "home dashboard overview start main page next medicine முகப்பு హోమ్ होम"
            },
            {
                id: "prescriptions_scan",
                view: "prescriptions",
                icon: "camera",
                title: { en: "Scan Prescription / Upload Document", hi: "पर्चा स्कैन / अपलोड", te: "ప్రిస్క్రిప్షన్ స్కాన్ / అప్‌లోడ్", ta: "மருந்துச் சீட்டு ஸ்கேன் / பதிவேற்றம்" },
                path: { en: "Home → Scan Paper (or My Health → Prescriptions)", hi: "होम → पर्चा स्कैन (या मेरा स्वास्थ्य → पर्चे)", te: "హోమ్ → పేపర్ స్కాన్ (లేదా నా ఆరోగ్యం → ప్రిస్క్రిప్షన్లు)", ta: "முகப்பு → சீட்டு ஸ்கேன் (அல்லது என் உடல்நலம் → மருந்துச் சீட்டுகள்)" },
                desc: {
                    en: "Upload or take a photo of a prescription, discharge summary, lab report, review text, and read plain-language notes.",
                    hi: "पर्चा, छुट्टी सारांश या रिपोर्ट अपलोड करें, निकला पाठ जाँचें और सरल भाषा में समझें।",
                    te: "ప్రిస్క్రిప్షన్, డిశ్చార్జ్ సారాంశం లేదా ల్యాబ్ రిపోర్ట్ ఫోటో అప్‌లోడ్ చేసి, పాఠ్యాన్ని సరిచూసి వివరణ చూడండి.",
                    ta: "மருந்துச் சீட்டு, மருத்துவ அறிக்கையைப் பதிவேற்றி, உரையைச் சரிபார்த்து எளிய விளக்கத்தைப் பார்க்கவும்."
                },
                questions: ["Where can I upload a prescription?"],
                keywords: "upload scan camera photo prescription paper document ocr पर्चा अपलोड स्कேன் స్కాన్ అప్‌లోడ్ ஸ்கேன் பதிவேற்றம்"
            },
            {
                id: "voice",
                view: "voice",
                icon: "mic",
                title: { en: "Talk to Us", hi: "हमसे बात करें", te: "మాతో మాట్లాడండి", ta: "எங்களிடம் பேசுங்கள்" },
                path: { en: "Home → Talk to Us (or Help → Ask by Voice)", hi: "होम → बात करें (या सहायता → आवाज़ से पूछें)", te: "హోమ్ → మాట్లాడండి (లేదా సహాయం → వాయిస్)", ta: "முகப்பு → எங்களிடம் பேசுங்கள் (அல்லது உதவி → குரல்)" },
                desc: {
                    en: "Ask health questions or ask about your reviewed prescriptions by voice or typing in English, Hindi, Telugu, or Tamil.",
                    hi: "अंग्रेज़ी, हिंदी, तेलुगु या तमिल में बोलकर या लिखकर स्वास्थ्य और जाँचे हुए पर्चे के बारे में पूछें।",
                    te: "ఆరోగ్య ప్రశ్నలు లేదా పరిశీలించిన ప్రిస్క్రిప్షన్ గురించి మాట్లాడి లేదా టైప్ చేసి అడగండి.",
                    ta: "உடல்நலக் கேள்விகள் அல்லது மருந்துச் சீட்டு பற்றிப் பேசி அல்லது தட்டச்சு செய்து கேளுங்கள்."
                },
                questions: ["Where can I talk to the assistant?"],
                keywords: "talk voice assistant chatbot speak microphone question va आवाज असिस्टेंट వాయిస్ குரல்"
            },
            {
                id: "get-help",
                view: "get-help",
                icon: "life-buoy",
                title: { en: "My Health Worker", hi: "मेरे स्वास्थ्य कार्यकर्ता", te: "నా ఆరోగ్య కార్యకర్త", ta: "என் சுகாதார பணியாளர்" },
                path: { en: "Sidebar → Help (or Home → My Health Worker)", hi: "साइडबार → सहायता (या होम → मेरे स्वास्थ्य कार्यकर्ता)", te: "సైడ్‌బార్ → సహాయం (లేదా హోమ్ → నా ఆరోగ్య కార్యకర్త)", ta: "பக்கப்பட்டி → உதவி (அல்லது முகப்பு → என் சுகாதார பணியாளர்)" },
                desc: {
                    en: "See your assigned health worker's name, clinic, phone number, published appointment slots, messages, and help actions.",
                    hi: "अपने नियुक्त स्वास्थ्य कार्यकर्ता का नाम, फोन, उपलब्ध समय, संदेश और सहायता विकल्प देखें।",
                    te: "మీకు కేటాయించిన ఆరోగ్య కార్యకర్త పేరు, ఫోన్, స్లాట్లు, సందేశాలు మరియు సహాయ ఎంపికలు చూడండి.",
                    ta: "உங்களுக்கு ஒதுக்கப்பட்ட சுகாதார பணியாளர் விவரம், தொலைபேசி, நேரங்கள் மற்றும் உதவிகளைப் பார்க்கவும்."
                },
                questions: ["Where can I contact my healthcare worker?"],
                keywords: "health worker contact phone assigned doctor clinic nurse help कार्यकर्ता संपर्क ఆరోగ్య కార్యకర్త சுகாதார பணியாளர்"
            },
            {
                id: "my-health",
                view: "my-health",
                icon: "heart-pulse",
                title: { en: "My Health", hi: "मेरा स्वास्थ्य", te: "నా ఆరోగ్యం", ta: "என் உடல்நலம்" },
                path: { en: "Sidebar → My Health", hi: "साइडबार → मेरा स्वास्थ्य", te: "సైడ్‌బార్ → నా ఆరోగ్యం", ta: "பக்கப்பட்டி → என் உடல்நலம்" },
                desc: {
                    en: "Hub for your medicines, prescriptions, complete medical history, appointments, and health guides.",
                    hi: "आपकी दवाओं, पर्चों, मेडिकल रिकॉर्ड, अपॉइंटमेंट और स्वास्थ्य गाइड का मुख्य केंद्र।",
                    te: "మీ మందులు, ప్రిస్క్రిప్షన్లు, వైద్య చరిత్ర, అపాయింట్‌మెంట్లు మరియు ఆరోగ్య గైడ్‌ల కేంద్రం.",
                    ta: "மருந்துகள், மருந்துச் சீட்டுகள், மருத்துவ வரலாறு, சந்திப்புகள் மற்றும் வழிகாட்டிகளின் மையம்."
                },
                questions: [],
                keywords: "my health hub records medicines guides मेरा स्वास्थ्य నా ఆరోగ్యం என் உடல்நலம்"
            },
            {
                id: "unified-record",
                view: "unified-record",
                icon: "folder-heart",
                title: { en: "Medical Records", hi: "मेडिकल रिकॉर्ड", te: "వైద్య రికార్డులు", ta: "மருத்துவ பதிவுகள்" },
                path: { en: "My Health → Medical History & Reports", hi: "मेरा स्वास्थ्य → मेडिकल इतिहास और रिपोर्ट", te: "నా ఆరోగ్యం → వైద్య చరిత్ర & రిపోర్టులు", ta: "என் உடல்நலம் → மருத்துவ வரலாறு & அறிக்கைகள்" },
                desc: {
                    en: "View your combined summary of uploaded documents, medications, consultations, appointments, and urgent requests.",
                    hi: "दस्तावेज़ों, दवाओं, परामर्श और अपॉइंटमेंट का पूरा मेडिकल रिकॉर्ड देखें।",
                    te: "మీ డాక్యుమెంట్లు, మందులు, సంప్రదింపులు మరియు అపాయింట్‌మెంట్ల పూర్తి వైద్య రికార్డు చూడండి.",
                    ta: "பதிவேற்றிய ஆவணங்கள், மருந்துகள், ஆலோசனைகள் மற்றும் சந்திப்புகளின் முழு வரலாற்றைப் பார்க்கவும்."
                },
                questions: ["Where can I find my health records?"],
                keywords: "medical records history summary reports lab discharge रिकॉर्ड इतिहास రికార్డులు చరిత్ర பதிவுகள் வரலாறு"
            },
            {
                id: "prescriptions",
                view: "prescriptions",
                icon: "file-text",
                title: { en: "Prescriptions", hi: "मेरे पर्चे", te: "ప్రిస్క్రిప్షన్లు", ta: "மருந்துச் சீட்டுகள்" },
                path: { en: "My Health → Health Records & Prescriptions", hi: "मेरा स्वास्थ्य → स्वास्थ्य रिकॉर्ड और पर्चे", te: "నా ఆరోగ్యం → ఆరోగ్య రికార్డులు & ప్రిస్క్రిప్షన్లు", ta: "என் உடல்நலம் → பதிவுகள் & மருந்துச் சீட்டுகள்" },
                desc: {
                    en: "See previously uploaded prescriptions and reports, check OCR text, save corrections, and listen in your language.",
                    hi: "सहेजे गए पर्चे और रिपोर्ट देखें, पाठ की पुष्टि करें और अपनी भाषा में सुनें।",
                    te: "అప్‌లోడ్ చేసిన ప్రిస్క్రిప్షన్లు చూడండి, OCR పాఠ్యాన్ని సరిచూసి మీ భాషలో వినండి.",
                    ta: "சேமித்த மருந்துச் சீட்டுகளைப் பார்த்து, உரையைச் சரிபார்த்து உங்கள் மொழியில் கேட்கவும்."
                },
                questions: ["Where can I find my prescriptions?"],
                keywords: "prescription prescriptions rx doctor paper tablet translate पर्चा पर्चे ప్రిస్క్రిప్షన్ மருந்துச் சீட்டு"
            },
            {
                id: "reminders",
                view: "reminders",
                icon: "pill",
                title: { en: "Medicine Reminders", hi: "दवा रिमाइंडर", te: "మందుల రిమైండర్లు", ta: "மருந்து நினைவூட்டல்கள்" },
                path: { en: "My Health → My Medicines (or Top Bell Icon)", hi: "मेरा स्वास्थ्य → मेरी दवाएँ (या ऊपर घंटी आइकन)", te: "నా ఆరోగ్యం → నా మందులు (లేదా పై బెల్ ఐకాన్)", ta: "என் உடல்நலம் → என் மருந்துகள் (அல்லது மேல் மணி ஐகான்)" },
                desc: {
                    en: "Add daily medicine schedules, mark doses Taken or Missed, and check weekly adherence.",
                    hi: "दवा का समय जोड़ें, ली गई या छूटी खुराक दर्ज करें और साप्ताहिक पालन देखें।",
                    te: "రోజువారీ మందుల సమయం జోడించండి, వేసుకున్న లేదా తప్పిన డోసులను గుర్తించండి.",
                    ta: "தினசரி மருந்து நேரங்களைச் சேர்த்து, எடுத்த அல்லது தவறிய அளவுகளைப் பதிவு செய்யவும்."
                },
                questions: ["Where can I see medicine reminders?"],
                keywords: "medicine medicines reminder reminders dose tablet bell दवा रिमाइंडर మందులు రిమైండర్ மருந்து நினைவூட்டல்"
            },
            {
                id: "appointments",
                view: "appointments",
                icon: "calendar-clock",
                title: { en: "Appointments", hi: "अपॉइंटमेंट", te: "అపాయింట్‌మెంట్లు", ta: "சந்திப்புகள்" },
                path: { en: "My Health → Appointments (or Help → Request Appointment)", hi: "मेरा स्वास्थ्य → अपॉइंटमेंट (या सहायता → अपॉइंटमेंट अनुरोध)", te: "నా ఆరోగ్యం → అపాయింట్‌మెంట్లు (లేదా సహాయం → అపాయింట్‌మెంట్)", ta: "என் உடல்நலம் → சந்திப்புகள் (அல்லது உதவி → சந்திப்பு கோரிக்கை)" },
                desc: {
                    en: "Check published time slots, book an in-person, audio, or video visit, view status, reschedule, or cancel.",
                    hi: "उपलब्ध समय देखें, क्लिनिक या ऑडियो/वीडियो अपॉइंटमेंट बुक करें, बदलें या रद्द करें।",
                    te: "అందుబాటులో ఉన్న స్లాట్లు చూసి అపాయింట్‌మెంట్ బుక్ చేయండి, మార్చండి లేదా రద్దు చేయండి.",
                    ta: "கிடைக்கும் நேரங்களைப் பார்த்து சந்திப்பை முன்பதிவு செய்ய, மாற்ற அல்லது ரத்து செய்யவும்."
                },
                questions: ["Where can I see my appointments?"],
                keywords: "appointment appointments book booking slot visit audio video अपॉइंटमेंट అపాయింట్‌మెంట్ சந்திப்பு"
            },
            {
                id: "messages",
                view: "messages",
                icon: "message-circle",
                title: { en: "Messages", hi: "संदेश", te: "సందేశాలు", ta: "செய்திகள்" },
                path: { en: "Help → Messages", hi: "सहायता → संदेश", te: "సహాయం → సందేశాలు", ta: "உதவி → செய்திகள்" },
                desc: {
                    en: "Send private one-to-one messages or prescription files directly to your assigned health worker.",
                    hi: "अपने नियुक्त स्वास्थ्य कार्यकर्ता को निजी संदेश या दस्तावेज़ भेजें।",
                    te: "మీ ఆరోగ్య కార్యకర్తకు ప్రైవేట్ సందేశాలు లేదా ఫైళ్లను పంపండి.",
                    ta: "உங்கள் சுகாதார பணியாளருக்கு தனிப்பட்ட செய்திகள் அல்லது ஆவணங்களை அனுப்பவும்."
                },
                questions: [],
                keywords: "message messages chat inbox worker talk send file संदेश चैट సందేశాలు செய்திகள்"
            },
            {
                id: "emergency",
                view: "emergency",
                icon: "phone-call",
                title: { en: "Emergency Help", hi: "आपातकालीन सहायता", te: "అత్యవసర సహాయం", ta: "அவசர உதவி" },
                path: { en: "Home → Call Ambulance 108 (or Help → Emergency Assistance)", hi: "होम → 108 एम्बुलेंस (या सहायता → आपातकालीन सहायता)", te: "హోమ్ → అంబులెన్స్ 108 (లేదా సహాయం → అత్యవసర సహాయం)", ta: "முகப்பு → 108 ஆம்புலன்ஸ் (அல்லது உதவி → அவசர உதவி)" },
                desc: {
                    en: "Direct dial 108, 112, 102, 104, alert your assigned worker, and find nearby health centres in Hyderabad/Telangana.",
                    hi: "108, 112, 102, 104 हेल्पलाइन, नजदीकी स्वास्थ्य केंद्र और स्वास्थ्य कार्यकर्ता को तुरंत सूचना।",
                    te: "108, 112, 102, 104 హెల్ప్‌లైన్లు, సమీప ఆరోగ్య కేంద్రాలు మరియు అత్యవసర అభ్యర్థన.",
                    ta: "108, 112, 102, 104 உதவி எண்கள், அருகிலுள்ள சுகாதார நிலையங்கள் மற்றும் அவசர அழைப்பு."
                },
                questions: [],
                keywords: "emergency 108 112 102 ambulance hospital clinic nearby urgent आपातकाल एम्बुलेंस అత్యవసరం అంబులెన్స్ அவசரம் ஆம்புலன்ஸ்"
            },
            {
                id: "language",
                view: "language",
                icon: "languages",
                title: { en: "Language Settings", hi: "भाषा सेटिंग्स", te: "భాషా సెట్టింగులు", ta: "மொழி அமைப்புகள்" },
                path: { en: "More → Language & Accessibility (or Top Profile Menu)", hi: "अधिक → भाषा और सुलभता", te: "మరిన్ని → భాష & అందుబాటు", ta: "மேலும் → மொழி & அணுகல்" },
                desc: {
                    en: "Switch between English, Hindi, Telugu, and Tamil, set text size, and pick your preferred regional voice.",
                    hi: "अंग्रेज़ी, हिंदी, तेलुगु, तमिल चुनें, टेक्स्ट आकार बदलें और भारतीय आवाज़ सेट करें।",
                    te: "ఇంగ్లీష్, హిందీ, తెలుగు, తమిళం ఎంచుకోండి, అక్షరాల పరిమాణం మరియు స్వరం మార్చండి.",
                    ta: "ஆங்கிலம், இந்தி, தெலுங்கு, தமிழ், எழுத்து அளவு மற்றும் குரலை மாற்றவும்."
                },
                questions: [],
                keywords: "language hindi telugu tamil font voice speaker settings भाषा हिंदी तेलुगु तमिल భాష மொழி"
            },
            {
                id: "profile",
                view: "profile",
                icon: "user",
                title: { en: "Profile", hi: "प्रोफ़ाइल", te: "ప్రొఫైల్", ta: "சுயவிவரம்" },
                path: { en: "More → My Profile (or Top Profile Menu)", hi: "अधिक → मेरी प्रोफ़ाइल", te: "మరిన్ని → నా ప్రొఫైల్", ta: "மேலும் → என் சுயவிவரம்" },
                desc: {
                    en: "Update your name, village, phone number, caregiver contact, and caregiver missed-dose alert permission.",
                    hi: "अपना नाम, गाँव, मोबाइल और देखभालकर्ता (केयरगिवर) अलर्ट अनुमति अपडेट करें।",
                    te: "మీ పేరు, గ్రామం, ఫోన్ మరియు కేర్‌గివర్ అలర్ట్ అనుమతిని నవీకరించండి.",
                    ta: "உங்கள் பெயர், கிராமம், தொலைபேசி மற்றும் பராமரிப்பாளர் அனுமதியைப் புதுப்பிக்கவும்."
                },
                questions: [],
                keywords: "profile caregiver phone village account details प्रोफ़ाइल प्रొఫైల్ சுயவிவரம்"
            }
        ],
        healthcare_worker: [
            {
                id: "dashboard",
                view: "dashboard",
                icon: "layout-dashboard",
                title: { en: "Dashboard", hi: "डैशबोर्ड", te: "డ్యాష్‌బోర్డ్", ta: "முகப்பு" },
                path: { en: "Sidebar → Dashboard", hi: "साइडबार → डैशबोर्ड", te: "సైడ్‌బార్ → డ్యాష్‌బోర్డ్", ta: "பக்கப்பட்டி → முகப்பு" },
                desc: {
                    en: "Overview of your assigned patients, pending prescriptions, today's follow-up alerts, and recent work.",
                    hi: "आपके नियुक्त रोगियों, लंबित पर्चों और आज के फ़ॉलो-अप अलर्ट का सारांश।",
                    te: "మీకు కేటాయించిన రోగులు, పెండింగ్ ప్రిస్క్రిప్షన్లు మరియు ఫాలో-అప్ అలర్ట్‌ల సారాంశం.",
                    ta: "ஒதுக்கப்பட்ட நோயாளிகள், நிலுவைச் சீட்டுகள் மற்றும் பின்தொடர்தல் விவரங்கள்."
                },
                questions: [],
                keywords: "dashboard overview home worker stats డ్యాష్‌బోర్డ్ डैशबोर्ड முகப்பு"
            },
            {
                id: "patient-mgmt",
                view: "patient-mgmt",
                icon: "users",
                title: { en: "Assigned Patients", hi: "नियुक्त रोगी", te: "కేటాయించిన రోగులు", ta: "ஒதுக்கப்பட்ட நோயாளிகள்" },
                path: { en: "Sidebar → Assigned Patients", hi: "साइडबार → नियुक्त रोगी", te: "సైడ్‌బార్ → కేటాయించిన రోగులు", ta: "பக்கப்பட்டி → ஒதுக்கப்பட்ட நோயாளிகள்" },
                desc: {
                    en: "Search your assigned patients, review contact details, and jump directly to their clinical records.",
                    hi: "अपने नियुक्त रोगियों को खोजें, विवरण देखें और उनके मेडिकल रिकॉर्ड खोलें।",
                    te: "మీకు కేటాయించిన రోగులను వెతకండి మరియు వారి వైద్య రికార్డులను తెరవండి.",
                    ta: "உங்கள் நோயாளிகளைத் தேடி அவர்களின் மருத்துவ பதிவுகளைத் திறக்கவும்."
                },
                questions: ["Where can I see my assigned patients?"],
                keywords: "assigned patients directory search list रोगी मरीज़ రోగులు நோயாளிகள்"
            },
            {
                id: "followup",
                view: "followup",
                icon: "bell",
                title: { en: "Follow-up Monitoring", hi: "फ़ॉलो-अप निगरानी", te: "ఫాలో-అప్ పర్యవేక్షణ", ta: "பின்தொடர்தல் கண்காணிப்பு" },
                path: { en: "Sidebar → Follow-up Monitoring (or Top Bell)", hi: "साइडबार → फ़ॉलो-अप निगरानी", te: "సైడ్‌బార్ → ఫాలో-అప్ పర్యవేక్షణ", ta: "பக்கப்பட்டி → பின்தொடர்தல் கண்காணிப்பு" },
                desc: {
                    en: "Track missed medication alerts for assigned patients and acknowledge follow-up actions.",
                    hi: "रोगियों के छूटे हुए दवा अलर्ट देखें और फ़ॉलो-अप दर्ज करें।",
                    te: "తప్పిన మందుల అలర్ట్‌లను ట్రాక్ చేసి ఫాలో-అప్ నమోదు చేయండి.",
                    ta: "தவறிய மருந்து எச்சரிக்கைகளைப் பார்த்து பின்தொடர்தலைப் பதிவு செய்யவும்."
                },
                questions: [],
                keywords: "follow-up adherence missed dose alert monitoring bell फ़ॉलो-अप ఫాలో-అప్ பின்தொடர்தல்"
            },
            {
                id: "appointments",
                view: "appointments",
                icon: "calendar-check",
                title: { en: "Appointments", hi: "अपॉइंटमेंट", te: "అపాయింట్‌మెంట్లు", ta: "சந்திப்புகள்" },
                path: { en: "Sidebar → Appointments", hi: "साइडबार → अपॉइंटमेंट", te: "సైడ్‌బార్ → అపాయింట్‌మెంట్లు", ta: "பக்கப்பட்டி → சந்திப்புகள்" },
                desc: {
                    en: "Publish open availability slots, approve or reject patient requests, mark visits completed, or join calls.",
                    hi: "उपलब्ध स्लॉट जोड़ें, रोगी के अनुरोध स्वीकार या अस्वीकार करें और कॉल से जुड़ें।",
                    te: "స్లాట్లను ప్రకటించండి, రోగి అపాయింట్‌మెంట్లను ఆమోదించండి లేదా తిరస్కరించండి.",
                    ta: "கிடைக்கும் நேரங்களை வெளியிடவும், கோரிக்கைகளை ஏற்க அல்லது நிராகரிக்கவும்."
                },
                questions: ["Where can I see my appointments?"],
                keywords: "appointments slots approve reject schedule call अपॉइंटमेंट అపాయింట్‌మెంట్ சந்திப்புகள்"
            },
            {
                id: "messages",
                view: "messages",
                icon: "message-circle",
                title: { en: "Messages", hi: "संदेश", te: "సందేశాలు", ta: "செய்திகள்" },
                path: { en: "Sidebar → Messages", hi: "साइडबार → संदेश", te: "సైడ్‌బార్ → సందేశాలు", ta: "பக்கப்பட்டி → செய்திகள்" },
                desc: {
                    en: "Reply privately to assigned patients and review any shared medical attachments.",
                    hi: "नियुक्त रोगियों को निजी संदेश भेजें और भेजी गई फाइलें देखें।",
                    te: "కేటాయించిన రోగులకు ప్రైవేట్‌గా ప్రత్యుత్తరం ఇవ్వండి.",
                    ta: "நோயாளிகளுக்குத் தனிப்பட்ட முறையில் பதிலளிக்கவும்."
                },
                questions: ["Where can I message a patient?"],
                keywords: "messages chat inbox reply patient संदेश సందేశాలు செய்திகள்"
            },
            {
                id: "emergencies",
                view: "emergencies",
                icon: "alert-triangle",
                title: { en: "Urgent Cases", hi: "आपातकालीन मामले", te: "అత్యవసర కేసులు", ta: "அவசர வழக்குகள்" },
                path: { en: "Sidebar → Urgent Cases", hi: "साइडबार → आपातकालीन मामले", te: "సైడ్‌బార్ → అత్యవసర కేసులు", ta: "பக்கப்பட்டி → அவசர வழக்குகள்" },
                desc: {
                    en: "View urgent assistance requests from patients, update status, and record triage notes.",
                    hi: "रोगियों के तात्कालिक मदद अनुरोध देखें और स्थिति अपडेट करें।",
                    te: "రోగుల అత్యవసర అభ్యర్థనలను చూసి స్థితిని నవీకరించండి.",
                    ta: "நோயாளிகளின் அவசர கோரிக்கைகளைப் பார்த்து நிலையைப் புதுப்பிக்கவும்."
                },
                questions: ["Where can I view emergency cases?"],
                keywords: "urgent emergency cases alert triage 108 112 आपातकाल అత్యవసర அவசர"
            },
            {
                id: "consultations",
                view: "consultations",
                icon: "stethoscope",
                title: { en: "Consultations", hi: "परामर्श", te: "సంప్రదింపులు", ta: "ஆலோசனைகள்" },
                path: { en: "Sidebar → Consultations", hi: "साइडबार → परामर्श", te: "సైడ్‌బార్ → సంప్రదింపులు", ta: "பக்கப்பட்டி → ஆலோசனைகள்" },
                desc: {
                    en: "Record symptoms, clinical observations, follow-up dates, and share health guides with patients.",
                    hi: "लक्षण, क्लिनिकल नोट्स और अगली जांच की तारीख दर्ज करें और गाइड साझा करें।",
                    te: "లక్షణాలు, క్లినికల్ గమనికలు మరియు తదుపరి తేదీలను నమోదు చేయండి.",
                    ta: "அறிகுறிகள், மருத்துவ குறிப்புகள் மற்றும் வழிகாட்டிகளைப் பதிவு செய்யவும்."
                },
                questions: [],
                keywords: "consultations clinical notes symptoms share guide परामर्श సంప్రదింపులు ஆலோசனைகள்"
            },
            {
                id: "patient-records",
                view: "patient-records",
                icon: "folder-heart",
                title: { en: "Patient Medical Records", hi: "रोगी मेडिकल रिकॉर्ड", te: "రోగి వైద్య రికార్డులు", ta: "நோயாளி மருத்துவ பதிவுகள்" },
                path: { en: "Sidebar → Clinical Records", hi: "साइडबार → क्लिनिकल रिकॉर्ड", te: "సైడ్‌బార్ → క్లినికల్ రికార్డులు", ta: "பக்கப்பட்டி → மருத்துவ பதிவுகள்" },
                desc: {
                    en: "View a selected patient's full unified history and share educational health guides.",
                    hi: "चयनित रोगी का पूरा मेडिकल इतिहास देखें और स्वास्थ्य सामग्री साझा करें।",
                    te: "ఎంచుకున్న రోగి పూర్తి వైద్య చరిత్రను చూడండి.",
                    ta: "தேர்ந்தெடுக்கப்பட்ட நோயாளியின் முழு மருத்துவ வரலாற்றைப் பார்க்கவும்."
                },
                questions: ["Where can I find my health records?"],
                keywords: "patient medical records clinical unified history रिकॉर्ड రికార్డులు பதிவுகள்"
            },
            {
                id: "rx-mgmt",
                view: "rx-mgmt",
                icon: "file-text",
                title: { en: "Prescription Management", hi: "पर्चा प्रबंधन", te: "ప్రిస్క్రిప్షన్ నిర్వహణ", ta: "மருந்துச் சீட்டு மேலாண்மை" },
                path: { en: "Sidebar → Prescriptions", hi: "साइडबार → पर्चे", te: "సైడ్‌బార్ → ప్రిస్క్రిప్షన్లు", ta: "பக்கப்பட்டி → மருந்துச் சீட்டுகள்" },
                desc: {
                    en: "Upload documents for assigned patients, run OCR, verify and edit uncertain text, and save verified records.",
                    hi: "रोगियों के पर्चे अपलोड करें, OCR चलाएँ, अस्पष्ट शब्दों को सुधारें और पुष्टि करके सहेजें।",
                    te: "రోగుల ప్రిస్క్రిప్షన్లు అప్‌లోడ్ చేసి OCR పాఠ్యాన్ని సరిచూసి నిర్ధారించండి.",
                    ta: "நோயாளிகளின் மருந்துச் சீட்டுகளைப் பதிவேற்றி OCR உரையைச் சரிபார்த்து சேமிக்கவும்."
                },
                questions: ["Where can I find my prescriptions?", "Where can I upload a prescription?"],
                keywords: "prescription management ocr review verify confirm correct upload पर्चा ప్రిస్క్రిప్షన్ மருந்துச் சீட்டு"
            },
            {
                id: "patient-reg",
                view: "patient-reg",
                icon: "user-plus",
                title: { en: "Patient Registration", hi: "रोगी पंजीकरण", te: "రోగి నమోదు", ta: "நோயாளி பதிவு" },
                path: { en: "Sidebar → Registration", hi: "साइडबार → पंजीकरण", te: "సైడ్‌బార్ → నమోదు", ta: "பக்கப்பட்டி → பதிவு" },
                desc: {
                    en: "Register a new village patient account; newly registered patients are automatically assigned to you.",
                    hi: "नया रोगी खाता बनाएँ; नया रोगी स्वतः आपसे जुड़ जाएगा।",
                    te: "కొత్త రోగి ఖాతాను నమోదు చేయండి; ఆ రోగి మీకు స్వయంచాలకంగా కేటాయించబడతారు.",
                    ta: "புதிய நோயாளி கணக்கை உருவாக்கவும்; அவர் தானாக உங்களுக்கு ஒதுக்கப்படுவார்."
                },
                questions: ["Where can I register a patient?"],
                keywords: "register registration new patient add create पंजीकरण నమోదు பதிவு"
            },
            {
                id: "ai-trans",
                view: "ai-trans",
                icon: "languages",
                title: { en: "Medical Translation", hi: "चिकित्सा अनुवाद", te: "వైద్య అనువాదం", ta: "மருத்துவ மொழிபெயர்ப்பு" },
                path: { en: "Sidebar → Medical Translation", hi: "साइडबार → चिकित्सा अनुवाद", te: "సైడ్‌బార్ → వైద్య అనువాదం", ta: "பக்கப்பட்டி → மருத்துவ மொழிபெயர்ப்பு" },
                desc: {
                    en: "Convert reviewed prescription notes into clear English, Hindi, Telugu, or Tamil instructions without changing doses.",
                    hi: "जाँचे हुए पर्चे के पाठ को बिना खुराक बदले सरल हिंदी, तेलुगु, तमिल या अंग्रेज़ी में बदलें।",
                    te: "పరిశీలించిన ప్రిస్క్రిప్షన్ పాఠ్యాన్ని రోగి భాషలో సులభంగా మార్చండి.",
                    ta: "சரிபார்க்கப்பட்ட மருந்துச் சீட்டு உரையை நோயாளி மொழியில் எளிமையாக மாற்றவும்."
                },
                questions: [],
                keywords: "translation translate hindi telugu tamil simplify instructions अनुवाद అనువాదం மொழிபெயர்ப்பு"
            },
            {
                id: "profile",
                view: "profile",
                icon: "user-round",
                title: { en: "My Profile", hi: "मेरी प्रोफ़ाइल", te: "నా ప్రొఫైల్", ta: "என் சுயவிவரம்" },
                path: { en: "Sidebar → My Profile (or Top Profile Menu)", hi: "साइडबार → मेरी प्रोफ़ाइल", te: "సైడ్‌బార్ → నా ప్రొఫైల్", ta: "பக்கப்பட்டி → என் சுயவிவரம்" },
                desc: {
                    en: "Update your name, contact phone, and health centre details shown to assigned patients.",
                    hi: "अपना नाम, मोबाइल नंबर और स्वास्थ्य केंद्र विवरण अपडेट करें।",
                    te: "మీ పేరు, ఫోన్ మరియు ఆరోగ్య కేంద్రం వివరాలను నవీకరించండి.",
                    ta: "உங்கள் பெயர், தொலைபேசி மற்றும் சுகாதார நிலைய விவரங்களைப் புதுப்பிக்கவும்."
                },
                questions: [],
                keywords: "profile worker details clinic phone account प्रोफ़ाइल ప్రొఫైల్ சுயவிவரம்"
            },
            {
                id: "language",
                view: "language",
                icon: "settings",
                title: { en: "Language Settings", hi: "भाषा सेटिंग्स", te: "భాషా సెట్టింగులు", ta: "மொழி அமைப்புகள்" },
                path: { en: "Sidebar → Language Settings (or Top Profile Menu)", hi: "साइडबार → भाषा सेटिंग्स", te: "సైడ్‌బార్ → भाषा सेटिंग्स", ta: "பக்கப்பட்டி → மொழி அமைப்புகள்" },
                desc: {
                    en: "Choose English, Hindi, Telugu, or Tamil and test regional voices and text scale.",
                    hi: "अंग्रेज़ी, हिंदी, तेलुगु या तमिल चुनें और क्षेत्रीय आवाज़ व टेक्स्ट आकार जांचें।",
                    te: "ఇంగ్లీష్, హిందీ, తెలుగు లేదా తమిళం ఎంచుకుని స్వరాన్ని పరీక్షించండి.",
                    ta: "மொழி, குரல் மற்றும் எழுத்து அளவைத் தேர்ந்தெடுக்கவும்."
                },
                questions: [],
                keywords: "language voice accessibility tts text size hindi telugu tamil भाषा భాష மொழி"
            }
        ],
        admin: [
            {
                id: "dashboard",
                view: "dashboard",
                icon: "layout-dashboard",
                title: { en: "Dashboard", hi: "डैशबोर्ड", te: "డ్యాష్‌బోర్డ్", ta: "முகப்பு" },
                path: { en: "Sidebar → Dashboard", hi: "साइडबार → डैशबोर्ड", te: "సైడ్‌బార్ → డ్యాష్‌బోర్డ్", ta: "பக்கப்பட்டி → முகப்பு" },
                desc: {
                    en: "Platform overview with patient/worker totals, document pipeline charts, and language distribution.",
                    hi: "रोगी/कार्यकर्ता संख्या, दस्तावेज़ चार्ट और भाषा वितरण का सारांश।",
                    te: "రోగులు/కార్యకర్తల సంఖ్య మరియు డాక్యుమెంట్ గణాంకాల సారాంశం.",
                    ta: "பயனர் எண்ணிக்கை மற்றும் மருத்துவ ஆவணப் புள்ளிவிவரங்கள்."
                },
                questions: [],
                keywords: "dashboard overview analytics charts stats डैशबोर्ड డ్యాష్‌బోర్డ్ முகப்பு"
            },
            {
                id: "user-mgmt",
                view: "user-mgmt",
                icon: "user-cog",
                title: { en: "User Management", hi: "उपयोगकर्ता प्रबंधन", te: "వినియోగదారుల నిర్వహణ", ta: "பயனர் மேலாண்மை" },
                path: { en: "Sidebar → User Management", hi: "साइडबार → उपयोगकर्ता प्रबंधन", te: "సైడ్‌బార్ → వినియోగదారుల నిర్వహణ", ta: "பக்கப்பட்டி → பயனர் மேலாண்மை" },
                desc: {
                    en: "Register patients or workers, review password reset requests, and assign patients to healthcare workers.",
                    hi: "रोगी/कार्यकर्ता पंजीकरण करें, पासवर्ड रीसेट अनुरोध स्वीकृत करें और रोगियों को कार्यकर्ता सौंपें।",
                    te: "రోగులు/కార్యకర్తలను నమోదు చేయండి, పాస్‌వర్డ్ రీసెట్ అభ్యర్థనలు మరియు కేటాయింపులు నిర్వహించండి.",
                    ta: "பயனர்களைப் பதிவு செய்ய, கடவுச்சொல் மீட்டமைப்பு மற்றும் ஒதுக்கீடுகளை நிர்வகிக்கவும்."
                },
                questions: ["Where can I register a patient?", "Where can I assign a healthcare worker?"],
                keywords: "user management assign assignment password reset register worker patient उपयोगकर्ता కేటాయింపు பயனர்"
            },
            {
                id: "patient-mgmt",
                view: "patient-mgmt",
                icon: "users",
                title: { en: "Patient Management", hi: "रोगी प्रबंधन", te: "రోగుల నిర్వహణ", ta: "நோயாளி மேலாண்மை" },
                path: { en: "Sidebar → Patient Management", hi: "साइडबार → रोगी प्रबंधन", te: "సైడ్‌బార్ → రోగుల నిర్వహణ", ta: "பக்கப்பட்டி → நோயாளி மேலாண்மை" },
                desc: {
                    en: "Browse registered patients, see their assigned worker, village, and active schedules.",
                    hi: "पंजीकृत रोगियों, उनके नियुक्त कार्यकर्ता और विवरण की सूची देखें।",
                    te: "నమోదైన రోగులు మరియు వారి కేటాయించిన కార్యకర్త వివరాలను చూడండి.",
                    ta: "பதிவு செய்த நோயாளிகள் மற்றும் ஒதுக்கப்பட்ட பணியாளர்களைப் பார்க்கவும்."
                },
                questions: [],
                keywords: "patient management directory list village assigned रोगी రోగులు நோயாளி"
            },
            {
                id: "worker-mgmt",
                view: "worker-mgmt",
                icon: "stethoscope",
                title: { en: "Healthcare Worker Management", hi: "स्वास्थ्य कार्यकर्ता प्रबंधन", te: "ఆరోగ్య కార్యకర్తల నిర్వహణ", ta: "சுகாதார பணியாளர் மேலாண்மை" },
                path: { en: "Sidebar → Healthcare Worker Management", hi: "साइडबार → स्वास्थ्य कार्यकर्ता प्रबंधन", te: "సైడ్‌బార్ → ఆరోగ్య కార్యకర్తల నిర్వహణ", ta: "பக்கப்பட்டி → சுகாதார பணியாளர் மேலாண்மை" },
                desc: {
                    en: "Manage registered healthcare workers, health centres, and assigned patient load.",
                    hi: "स्वास्थ्य कार्यकर्ताओं, उनके केंद्र और रोगी संख्या का प्रबंधन करें।",
                    te: "ఆరోగ్య కార్యకర్తలు మరియు వారి కేంద్రాలను నిర్వహించండి.",
                    ta: "சுகாதார பணியாளர்கள் மற்றும் மையங்களை நிர்வகிக்கவும்."
                },
                questions: ["Where can I assign a healthcare worker?"],
                keywords: "worker management staff phc clinic count कार्यकर्ता కార్యకర్త பணியாளர்"
            },
            {
                id: "facilities",
                view: "facilities",
                icon: "map-pin",
                title: { en: "Facilities", hi: "स्वास्थ्य केंद्र", te: "ఆరోగ్య కేంద్రాలు", ta: "சுகாதார நிலையங்கள்" },
                path: { en: "Sidebar → Facilities", hi: "साइडबार → स्वास्थ्य केंद्र", te: "సైడ్‌బార్ → ఆరోగ్య కేంద్రాలు", ta: "பக்கப்பட்டி → சுகாதார நிலையங்கள்" },
                desc: {
                    en: "Add, edit, verify, or remove PHC/clinic directories shown on the patient health-centre finder.",
                    hi: "नजदीकी स्वास्थ्य केंद्र खोजने के लिए क्लिनिक और अस्पताल विवरण जोड़ें या सत्यापित करें।",
                    te: "ఆసుపత్రులు మరియు పిహెచ్‌సి వివరాలను జోడించండి లేదా సవరించండి.",
                    ta: "சுகாதார நிலையங்களைச் சேர்க்க, திருத்த அல்லது சரிபார்க்கவும்."
                },
                questions: [],
                keywords: "facilities hospital clinic phc verified map directory केंद्र కేంద్రాలు நிலையங்கள்"
            },
            {
                id: "appointments",
                view: "appointments",
                icon: "calendar-check",
                title: { en: "Appointments", hi: "अपॉइंटमेंट", te: "అపాయింట్‌మెంట్లు", ta: "சந்திப்புகள்" },
                path: { en: "Sidebar → Appointments", hi: "साइडबार → अपॉइंटमेंट", te: "సైడ్‌బార్ → అపాయింట్‌మెంట్లు", ta: "பக்கப்பட்டி → சந்திப்புகள்" },
                desc: {
                    en: "Monitor all patient–worker appointments, spot double-booking conflicts, and resolve status issues.",
                    hi: "सभी अपॉइंटमेंट देखें, समय टकराव जाँचें और स्थिति प्रबंधित करें।",
                    te: "అన్ని అపాయింట్‌మెంట్లను పర్యవేక్షించి సమయ ఘర్షణలను పరిష్కరించండి.",
                    ta: "அனைத்து சந்திப்புகளையும் கண்காணித்து நேர முரண்பாடுகளைத் தீர்க்கவும்."
                },
                questions: ["Where can I see appointments?"],
                keywords: "appointments conflict monitor status cancel अपॉइंटमेंट అపాయింట్‌మెంట్ சந்திப்புகள்"
            },
            {
                id: "emergencies",
                view: "emergencies",
                icon: "alert-triangle",
                title: { en: "Urgent Cases", hi: "आपातकालीन मामले", te: "అత్యవసర కేసులు", ta: "அவசர வழக்குகள்" },
                path: { en: "Sidebar → Emergency Cases", hi: "साइडबार → आपातकालीन मामले", te: "సైడ్‌బార్ → అత్యవసర కేసులు", ta: "பக்கப்பட்டி → அவசர வழக்குகள்" },
                desc: {
                    en: "Monitor urgent patient help requests across the community and coordinate follow-up.",
                    hi: "समुदाय में प्राप्त आपातकालीन मदद अनुरोधों की निगरानी करें।",
                    te: "రోగుల నుండి వచ్చిన అత్యవసర కేసులను పర్యవేక్షించండి.",
                    ta: "அவசர உதவி கோரிக்கைகளைக் கண்காணிக்கவும்."
                },
                questions: ["Where can I view emergency cases?"],
                keywords: "urgent emergency cases monitor 108 112 आपातकाल అత్యవసర அவசர"
            },
            {
                id: "communications",
                view: "communications",
                icon: "bar-chart-2",
                title: { en: "Connectivity", hi: "कनेक्टिविटी और गतिविधि", te: "కనెక్టివిటీ & కార్యకలాపాలు", ta: "இணைப்பு & செயல்பாடு" },
                path: { en: "Sidebar → Care Activity Overview", hi: "साइडबार → केयर गतिविधि अवलोकन", te: "సైడ్‌బార్ → కేర్ కార్యకలాపాల అవలోకనం", ta: "பக்கப்பட்டி → பராமரிப்பு செயல்பாடு" },
                desc: {
                    en: "Review patient–worker assignments, assignment history, messaging metrics, and follow-up consultation activity.",
                    hi: "रोगी-कार्यकर्ता आवंटन इतिहास, संदेश और परामर्श गतिविधि देखें।",
                    te: "రోగి–కార్యకర్త కేటాయింపు చరిత్ర మరియు కమ్యూనికేషన్ గణాంకాలు చూడండి.",
                    ta: "நோயாளி–பணியாளர் ஒதுக்கீடு வரலாறு மற்றும் தகவல் தொடர்பு விவரங்களைப் பார்க்கவும்."
                },
                questions: ["Where can I assign a healthcare worker?"],
                keywords: "connectivity communications assignment history messages audit कनेक्टिविटी కనెక్టివిటీ இணைப்பு"
            },
            {
                id: "content-mgmt",
                view: "content-mgmt",
                icon: "book-open",
                title: { en: "Healthcare Content Management", hi: "स्वास्थ्य सामग्री प्रबंधन", te: "ఆరోగ్య సమాచార నిర్వహణ", ta: "சுகாதார உள்ளடக்க மேலாண்மை" },
                path: { en: "Sidebar → Healthcare Content Management", hi: "साइडबार → स्वास्थ्य सामग्री प्रबंधन", te: "సైడ్‌బార్ → ఆరోగ్య సమాచార నిర్వహణ", ta: "பக்கப்பட்டி → சுகாதார உள்ளடக்க மேலாண்மை" },
                desc: {
                    en: "Create, edit, or disable approved healthcare guides and manage automated recommendation rules.",
                    hi: "स्वीकृत स्वास्थ्य गाइड संपादित करें और अनुशंसा नियम नियंत्रित करें।",
                    te: "ఆరోగ్య గైడ్‌లను సవరించండి మరియు సిఫార్సు నియమాలను నిర్వహించండి.",
                    ta: "சுகாதார வழிகாட்டிகள் மற்றும் பரிந்துரை விதிகளை நிர்வகிக்கவும்."
                },
                questions: [],
                keywords: "content management health guides education rules सामग्री గైడ్ உள்ளடக்கம்"
            },
            {
                id: "system-logs",
                view: "system-logs",
                icon: "activity",
                title: { en: "System Monitoring", hi: "सिस्टम निगरानी", te: "సిస్టమ్ పర్యవేక్షణ", ta: "கணினி கண்காணிப்பு" },
                path: { en: "Sidebar → System Monitoring", hi: "साइडबार → सिस्टम निगरानी", te: "సైడ్‌బార్ → సిస్టమ్ పర్యవేక్షణ", ta: "பக்கப்பட்டி → கணினி கண்காணிப்பு" },
                desc: {
                    en: "Check OCR/Tesseract engine readiness, Vision provider status, and the security audit log.",
                    hi: "OCR/विज़न सेवा की स्थिति और सिस्टम ऑडिट लॉग जाँचें।",
                    te: "OCR స్థితి మరియు సిస్టమ్ ఆడిట్ లాగ్‌లను తనిఖీ చేయండి.",
                    ta: "OCR நிலை மற்றும் கணினி தணிக்கை பதிவுகளைப் பார்க்கவும்."
                },
                questions: [],
                keywords: "system monitoring logs audit ocr vision status लॉग లాగ్ கண்காணிப்பு"
            },
            {
                id: "language-config",
                view: "language-config",
                icon: "languages",
                title: { en: "Language Settings", hi: "भाषा सेटिंग्स", te: "భాషా సెట్టింగులు", ta: "மொழி அமைப்புகள்" },
                path: { en: "Sidebar → Language Settings", hi: "साइडबार → भाषा सेटिंग्स", te: "సైడ్‌బార్ → భాషా సెట్టింగులు", ta: "பக்கப்பட்டி → மொழி அமைப்புகள்" },
                desc: {
                    en: "Set Admin interface language (English, Hindi, Telugu, Tamil) and accessibility text scale.",
                    hi: "प्रशासन इंटरफ़ेस की भाषा और टेक्स्ट आकार सेट करें।",
                    te: "అడ్మిన్ భాష మరియు అక్షరాల పరిమాణాన్ని సెట్ చేయండి.",
                    ta: "நிர்வாக தள மொழி மற்றும் எழுத்து அளவை அமைக்கவும்."
                },
                questions: [],
                keywords: "language config settings hindi telugu tamil text scale भाषा భాష மொழி"
            },
            {
                id: "profile",
                view: "profile",
                icon: "user-round",
                title: { en: "Admin Profile", hi: "प्रशासन प्रोफ़ाइल", te: "అడ్మిన్ ప్రొఫైల్", ta: "நிர்வாக சுயவிவரம்" },
                path: { en: "Sidebar → Admin Profile (or Top Profile Menu)", hi: "साइडबार → प्रशासन प्रोफ़ाइल", te: "సైడ్‌బార్ → అడ్మిన్ ప్రొఫైల్", ta: "பக்கப்பட்டி → நிர்வாக சுயவிவரம்" },
                desc: {
                    en: "View and update administrator account contact details.",
                    hi: "प्रशासक खाते का संपर्क विवरण देखें और अपडेट करें।",
                    te: "అడ్మిన్ ఖాతా వివరాలను చూడండి మరియు నవీకరించండి.",
                    ta: "நிர்வாக கணக்கு விவரங்களைப் பார்த்து புதுப்பிக்கவும்."
                },
                questions: [],
                keywords: "admin profile account details प्रोफ़ाइल ప్రొఫైల్ சுயவிவரம்"
            }
        ]
    };

    let lastTriggerEl = null;

    function getPortalRole() {
        const user = typeof window.getUser === "function" ? window.getUser() : null;
        if (user && CATALOG_BY_ROLE[user.role]) return user.role;
        if (document.body?.classList?.contains("admin-portal") || typeof window.switchAdminView === "function") return "admin";
        if (typeof window.switchWorkerView === "function") return "healthcare_worker";
        return "patient";
    }

    function getLang() {
        const lang = (typeof window.currentLanguage === "string" && window.currentLanguage)
            || localStorage.getItem("villagecare_lang")
            || "en";
        return GUIDE_UI_STRINGS[lang] ? lang : "en";
    }

    function getStrings() {
        return GUIDE_UI_STRINGS[getLang()] || GUIDE_UI_STRINGS.en;
    }

    function navigateByRole(role, viewName) {
        if (role === "patient" && typeof window.switchPatientView === "function") {
            window.switchPatientView(viewName);
            return true;
        }
        if (role === "healthcare_worker" && typeof window.switchWorkerView === "function") {
            window.switchWorkerView(viewName);
            return true;
        }
        if (role === "admin" && typeof window.switchAdminView === "function") {
            window.switchAdminView(viewName);
            return true;
        }
        return false;
    }

    function ensureModal() {
        let backdrop = document.getElementById("vc-nav-guide-backdrop");
        if (backdrop) return backdrop;

        backdrop = document.createElement("div");
        backdrop.id = "vc-nav-guide-backdrop";
        backdrop.className = "vc-nav-guide-backdrop";
        backdrop.hidden = true;
        backdrop.setAttribute("role", "dialog");
        backdrop.setAttribute("aria-modal", "true");
        backdrop.setAttribute("aria-labelledby", "vc-nav-guide-title");

        backdrop.innerHTML = `
            <div class="vc-nav-guide-modal" role="document">
                <div class="vc-nav-guide-header">
                    <div class="min-w-0">
                        <span id="vc-nav-guide-role" class="page-kicker"></span>
                        <h2 id="vc-nav-guide-title" class="section-heading text-[var(--text)] mt-1"></h2>
                        <p id="vc-nav-guide-subtitle" class="text-base text-[var(--text-muted)] mt-1"></p>
                    </div>
                    <div class="flex items-center gap-2 shrink-0">
                        <button type="button" id="vc-nav-guide-listen" class="btn btn-outline btn-sm">
                            <i data-lucide="volume-2" class="w-4 h-4"></i>
                            <span id="vc-nav-guide-listen-label"></span>
                        </button>
                        <button type="button" id="vc-nav-guide-stop" class="btn btn-outline btn-sm audio-stop-btn">
                            <i data-lucide="square" class="w-4 h-4"></i>
                            <span id="vc-nav-guide-stop-label"></span>
                        </button>
                        <button type="button" id="vc-nav-guide-close" class="btn btn-outline btn-sm" aria-label="Close">
                            <i data-lucide="x" class="w-4 h-4"></i>
                            <span id="vc-nav-guide-close-label"></span>
                        </button>
                    </div>
                </div>
                <div class="vc-nav-guide-body">
                    <div>
                        <label for="vc-nav-guide-search" class="sr-only" id="vc-nav-guide-search-label"></label>
                        <input id="vc-nav-guide-search" type="search" class="form-input w-full" autocomplete="off">
                    </div>
                    <div>
                        <h3 id="vc-nav-guide-common-heading" class="text-base font-bold text-[var(--heading)] mb-2"></h3>
                        <div id="vc-nav-guide-chips" class="vc-nav-guide-chips"></div>
                    </div>
                    <div>
                        <h3 id="vc-nav-guide-pages-heading" class="text-base font-bold text-[var(--heading)] mb-2"></h3>
                        <div id="vc-nav-guide-grid" class="vc-nav-guide-grid"></div>
                        <p id="vc-nav-guide-empty" class="text-base text-[var(--text-muted)]" hidden></p>
                    </div>
                </div>
            </div>
        `;

        backdrop.addEventListener("click", (e) => {
            if (e.target === backdrop) closeGuide();
        });
        document.body.appendChild(backdrop);

        document.getElementById("vc-nav-guide-close")?.addEventListener("click", closeGuide);
        document.getElementById("vc-nav-guide-search")?.addEventListener("input", () => renderResults());
        document.getElementById("vc-nav-guide-listen")?.addEventListener("click", () => {
            const role = getPortalRole();
            const lang = getLang();
            const s = getStrings();
            const items = (CATALOG_BY_ROLE[role] || []).slice(0, 6).map(item => `${item.title[lang] || item.title.en}: ${item.path[lang] || item.path.en}`);
            const text = `${s.title}. ${s.subtitle} ${items.join(". ")}`;
            window.voiceAssistant?.speak?.(text, lang);
        });
        document.getElementById("vc-nav-guide-stop")?.addEventListener("click", () => {
            window.stopAllAudioPlayback?.();
        });

        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && !backdrop.hidden) {
                closeGuide();
            }
        });

        return backdrop;
    }

    function esc(val) {
        return String(val || "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]));
    }

    function renderModalChrome() {
        const s = getStrings();
        const role = getPortalRole();
        const roleLabelKey = `role_${role}`;
        const el = id => document.getElementById(id);
        if (el("vc-nav-guide-role")) el("vc-nav-guide-role").textContent = s[roleLabelKey] || s.role_patient;
        if (el("vc-nav-guide-title")) el("vc-nav-guide-title").textContent = s.title;
        if (el("vc-nav-guide-subtitle")) el("vc-nav-guide-subtitle").textContent = s.subtitle;
        if (el("vc-nav-guide-search")) {
            el("vc-nav-guide-search").placeholder = s.search_placeholder;
        }
        if (el("vc-nav-guide-search-label")) el("vc-nav-guide-search-label").textContent = s.title;
        if (el("vc-nav-guide-common-heading")) el("vc-nav-guide-common-heading").textContent = s.common_heading;
        if (el("vc-nav-guide-pages-heading")) el("vc-nav-guide-pages-heading").textContent = s.pages_heading;
        if (el("vc-nav-guide-close-label")) el("vc-nav-guide-close-label").textContent = s.close;
        if (el("vc-nav-guide-listen-label")) el("vc-nav-guide-listen-label").textContent = s.listen;
        if (el("vc-nav-guide-stop-label")) el("vc-nav-guide-stop-label").textContent = s.stop;
        if (el("vc-nav-guide-empty")) el("vc-nav-guide-empty").textContent = s.empty;

        const chipsEl = el("vc-nav-guide-chips");
        if (chipsEl) {
            const items = CATALOG_BY_ROLE[role] || [];
            const seenQ = new Set();
            const chips = [];
            items.forEach(item => {
                (item.questions || []).forEach(q => {
                    if (!seenQ.has(q)) {
                        seenQ.add(q);
                        chips.push({ q, item });
                    }
                });
            });
            chipsEl.replaceChildren();
            chips.forEach(({ q }) => {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "vc-nav-guide-chip";
                btn.textContent = q;
                btn.addEventListener("click", () => {
                    const input = document.getElementById("vc-nav-guide-search");
                    if (input) {
                        input.value = q;
                        renderResults();
                    }
                });
                chipsEl.appendChild(btn);
            });
        }
    }

    function matchesQuery(item, q, lang) {
        if (!q) return true;
        const clean = q.toLowerCase().replace(/[?.,!]/g, " ").trim();
        if (!clean) return true;
        const tokens = clean.split(/\s+/).filter(w => !new Set(["where", "can", "i", "find", "my", "see", "the", "a", "an", "how", "do", "to", "is", "are", "me"]).has(w));
        const haystack = [
            item.title.en, item.title[lang], item.desc.en, item.desc[lang],
            item.path.en, item.path[lang], item.keywords, ...(item.questions || [])
        ].filter(Boolean).join(" ").toLowerCase();
        if (!tokens.length) return true;
        return tokens.some(tok => haystack.includes(tok));
    }

    function renderResults() {
        const role = getPortalRole();
        const lang = getLang();
        const s = getStrings();
        const query = document.getElementById("vc-nav-guide-search")?.value || "";
        const items = (CATALOG_BY_ROLE[role] || []).filter(item => matchesQuery(item, query, lang));
        const grid = document.getElementById("vc-nav-guide-grid");
        const empty = document.getElementById("vc-nav-guide-empty");
        if (!grid || !empty) return;

        grid.replaceChildren();
        empty.hidden = items.length > 0;

        items.forEach(item => {
            const card = document.createElement("article");
            card.className = "vc-nav-guide-card";

            const top = document.createElement("div");
            top.className = "space-y-1.5";
            const headRow = document.createElement("div");
            headRow.className = "flex items-center gap-2";
            headRow.innerHTML = `<span class="help-action-icon"><i data-lucide="${esc(item.icon)}" class="w-5 h-5"></i></span><h4 class="text-base font-bold text-[var(--heading)]">${esc(item.title[lang] || item.title.en)}</h4>`;

            const pathEl = document.createElement("p");
            pathEl.className = "text-base font-semibold text-[var(--primary)]";
            pathEl.textContent = `${s.where_prefix} ${item.path[lang] || item.path.en}`;

            const descEl = document.createElement("p");
            descEl.className = "text-base text-[var(--text-muted)]";
            descEl.textContent = item.desc[lang] || item.desc.en;

            top.append(headRow, pathEl, descEl);

            const actions = document.createElement("div");
            actions.className = "flex justify-end";
            const openBtn = document.createElement("button");
            openBtn.type = "button";
            openBtn.className = "btn btn-primary btn-sm";
            openBtn.textContent = s.open_page;
            openBtn.addEventListener("click", () => {
                closeGuide();
                navigateByRole(role, item.view);
            });
            actions.appendChild(openBtn);

            card.append(top, actions);
            grid.appendChild(card);
        });

        if (window.lucide?.createIcons) window.lucide.createIcons();
    }

    function openGuide(initialQuery = "") {
        const trigger = document.activeElement;
        if (trigger && trigger.matches("button, a")) lastTriggerEl = trigger;
        const backdrop = ensureModal();
        renderModalChrome();
        const search = document.getElementById("vc-nav-guide-search");
        if (search) search.value = initialQuery || "";
        renderResults();
        backdrop.hidden = false;
        search?.focus?.();
        if (window.lucide?.createIcons) window.lucide.createIcons();
    }

    function closeGuide() {
        const backdrop = document.getElementById("vc-nav-guide-backdrop");
        if (backdrop) backdrop.hidden = true;
        window.stopAllAudioPlayback?.();
        if (lastTriggerEl && typeof lastTriggerEl.focus === "function") {
            lastTriggerEl.focus();
            lastTriggerEl = null;
        }
    }

    window.addEventListener("languageChanged", () => {
        const backdrop = document.getElementById("vc-nav-guide-backdrop");
        if (backdrop && !backdrop.hidden) {
            renderModalChrome();
            renderResults();
        }
    });

    window.VillageCareNavGuide = {
        open: openGuide,
        close: closeGuide,
        getCatalogForRole: (role) => (CATALOG_BY_ROLE[role] || []).map(item => ({ id: item.id, view: item.view, title: item.title.en })),
    };
})();

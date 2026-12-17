let voiceConfig = null;
let voiceRecognition = null;
let voiceUiBound = false;
let voiceLastQuestion = "";
let voiceLastResult = null;
let voiceSpeechRate = window.voiceAssistant?.getSpeechRate?.() || 1.0;
let voiceSubmitting = false;
let voiceRequestId = 0;
let voiceConversationHistory = [];

function _voiceChatStorageKey() {
    const u = typeof getUser === "function" ? getUser() : null;
    return `villagecare_va_chat_${u?.user_id || "guest"}`;
}

function loadSavedVoiceConversation() {
    try {
        const raw = sessionStorage.getItem(_voiceChatStorageKey());
        const parsed = raw ? JSON.parse(raw) : [];
        voiceConversationHistory = Array.isArray(parsed) ? parsed.slice(-20) : [];
    } catch (_) {
        voiceConversationHistory = [];
    }
    renderVoiceConversationThread();
}

function saveVoiceConversation() {
    try {
        sessionStorage.setItem(_voiceChatStorageKey(), JSON.stringify(voiceConversationHistory.slice(-20)));
    } catch (_) {}
}

function startNewVoiceConversation() {
    if (typeof window.stopAllAudioPlayback === "function") window.stopAllAudioPlayback();
    voiceConversationHistory = [];
    voiceLastResult = null;
    voiceLastQuestion = "";
    saveVoiceConversation();
    renderVoiceConversationThread();
    const resultCard = document.getElementById("voice-result");
    if (resultCard) resultCard.hidden = true;
    const live = document.getElementById("voice-live-transcript");
    if (live) live.textContent = "";
}

function renderVoiceConversationThread() {
    const thread = document.getElementById("voice-chat-thread");
    if (!thread) return;
    thread.replaceChildren();
    if (!voiceConversationHistory.length) {
        const welcome = document.createElement("div");
        welcome.className = "p-3.5 rounded-lg bg-[var(--surface)] border border-[var(--border)] text-base text-[var(--text)]";
        welcome.id = "voice-chat-welcome";
        const heading = document.createElement("p");
        heading.className = "font-semibold text-[var(--primary)]";
        heading.textContent = t("voice_title", "VillageCare Assistant");
        const body = document.createElement("p");
        body.className = "mt-1";
        body.textContent = t("voice_chat_empty", "Ask a question about symptoms, first aid, human biology, clean water, nutrition, or a reviewed prescription. You can ask follow-up questions in the same chat.");
        welcome.append(heading, body);
        thread.appendChild(welcome);
        return;
    }

    voiceConversationHistory.forEach(turn => {
        const bubble = document.createElement("article");
        const isUser = turn.role === "user";
        bubble.className = isUser
            ? "chat-bubble-user ml-auto max-w-[88%] space-y-1.5"
            : "chat-bubble-assistant mr-auto max-w-[94%] space-y-2";
        if (turn.is_emergency && !isUser) {
            bubble.classList.add("voice-result-emergency");
        }

        const roleLabel = document.createElement("p");
        roleLabel.className = isUser
            ? "text-base font-semibold text-[var(--cream-ink)] mb-1"
            : "text-base font-semibold text-[var(--primary)]";
        roleLabel.textContent = isUser ? t("role_you", "You") : t("voice_title", "VillageCare Assistant");

        const content = document.createElement("p");
        content.className = "text-base whitespace-pre-line leading-relaxed";
        content.textContent = turn.text || "";
        if (!isUser && typeof applyLanguageDirection === "function") {
            applyLanguageDirection(content, turn.language || currentLanguage || "en");
        }

        bubble.append(roleLabel, content);

        if (!isUser) {
            if (Array.isArray(turn.sources) && turn.sources.length) {
                const srcEl = document.createElement("p");
                srcEl.className = "text-base text-[var(--primary)] font-medium";
                srcEl.textContent = `${t("voice_source_reviewed", "Reviewed source:")} ${turn.sources.join(" · ")}`;
                bubble.appendChild(srcEl);
            }
            if (turn.action && turn.action.view) {
                const actionRow = document.createElement("div");
                actionRow.className = "flex flex-wrap gap-2 pt-1";
                const navBtn = document.createElement("button");
                navBtn.type = "button";
                navBtn.className = "btn btn-primary btn-sm";
                navBtn.innerHTML = `<i data-lucide="arrow-right" class="w-4 h-4"></i><span>${turn.action.label || "Open Page"}</span>`;
                navBtn.addEventListener("click", () => {
                    if (typeof switchPatientView === "function") switchPatientView(turn.action.view);
                });
                actionRow.appendChild(navBtn);
                bubble.appendChild(actionRow);
            }
            if (turn.is_emergency) {
                const callRow = document.createElement("div");
                callRow.className = "flex flex-wrap gap-2 pt-1";
                const call112 = document.createElement("a");
                call112.href = "tel:112";
                call112.className = "btn btn-danger-outline btn-sm";
                call112.textContent = "Call 112";
                const call108 = document.createElement("a");
                call108.href = "tel:108";
                call108.className = "btn btn-danger-outline btn-sm";
                call108.textContent = t("voice_call_108", "Call 108");
                const call102 = document.createElement("a");
                call102.href = "tel:102";
                call102.className = "btn btn-outline btn-sm";
                call102.textContent = t("voice_call_102", "Call 102");
                callRow.append(call112, call108, call102);
                bubble.appendChild(callRow);
            }
            const audioBar = document.createElement("div");
            audioBar.className = "flex flex-wrap items-center gap-2 pt-1";
            const listenBtn = document.createElement("button");
            listenBtn.type = "button";
            listenBtn.className = "btn btn-outline btn-sm";
            listenBtn.innerHTML = `<i data-lucide="volume-2" class="w-4 h-4"></i><span>${t("listen", "Listen")}</span>`;
            listenBtn.addEventListener("click", () => {
                window.voiceAssistant?.speak(turn.spoken || turn.text, turn.language || "en");
            });
            const stopBtn = document.createElement("button");
            stopBtn.type = "button";
            stopBtn.className = "btn btn-outline btn-sm audio-stop-btn";
            stopBtn.innerHTML = `<i data-lucide="square" class="w-4 h-4"></i><span>${t("btn_stop", "Stop")}</span>`;
            stopBtn.addEventListener("click", () => window.stopAllAudioPlayback?.());
            audioBar.append(listenBtn, stopBtn);
            bubble.appendChild(audioBar);
        }

        thread.appendChild(bubble);
    });
    if (window.lucide?.createIcons) window.lucide.createIcons();
    thread.scrollTop = thread.scrollHeight;
}
const VOICE_EMERGENCY = {
    en: ["emergency", "help", "ambulance"], hi: ["आपातकाल", "मदद", "एम्बुलेंस"], te: ["అత్యవసరం", "సహాయం", "అంబులెన్స్"],
    bn: ["জরুরি", "সাহায্য", "অ্যাম্বুলেন্স"], gu: ["કટોકટી", "મદદ", "એમ્બ્યુલન્સ"], kn: ["ತುರ್ತು", "ಸಹಾಯ", "ಆಂಬ್ಯುಲೆನ್ಸ್"],
    ml: ["അടിയന്തര", "സഹായം", "ആംബുലൻസ്"], mr: ["आणीबाणी", "मदत", "रुग्णवाहिका"], or: ["ଜରୁରୀ", "ସାହାଯ୍ୟ", "ଆମ୍ବୁଲାନ୍ସ"],
    pa: ["ਐਮਰਜੈਂਸੀ", "ਮਦਦ", "ਐਂਬੂਲੈਂਸ"], ta: ["அவசரம்", "உதவி", "ஆம்புலன்ஸ்"], ur: ["ہنگامی", "مدد", "ایمبولینس"]
};
const VOICE_NAVIGATION = {
    en: { medicines: ["open medicines", "my medicines", "medicine reminders"], appointments: ["open my appointments", "open appointments", "go to appointments"], emergency: ["open emergency", "emergency page"], prescription: ["open prescription", "open my prescriptions", "my prescription"], home: ["go home", "open home", "dashboard"] },
    hi: { medicines: ["दवाएँ खोलें", "मेरी दवाएँ", "दवा की सूचना"], appointments: ["मेरे अपॉइंटमेंट खोलें", "अपॉइंटमेंट खोलें"], emergency: ["आपातकाल खोलें", "आपातकालीन सहायता खोलें"], prescription: ["पर्चा खोलें", "मेरा पर्चा"], home: ["घर खोलें", "मुखपृष्ठ खोलें"] },
    te: { medicines: ["మందులు తెరవండి", "నా మందులు", "మందుల గుర్తింపులు"], appointments: ["నా అపాయింట్‌మెంట్లు తెరవండి", "అపాయింట్‌మెంట్లు తెరవండి"], emergency: ["అత్యవసర సహాయం తెరవండి", "అత్యవసర పేజీ"], prescription: ["ప్రిస్క్రిప్షన్ తెరవండి", "నా ప్రిస్క్రిప్షన్"], home: ["హోమ్ తెరవండి", "డాష్‌బోర్డ్"] },
    bn: { medicines: ["ওষুধ খুলুন", "আমার ওষুধ"], emergency: ["জরুরি পৃষ্ঠা খুলুন"], prescription: ["প্রেসক্রিপশন খুলুন"], home: ["হোম খুলুন"] },
    gu: { medicines: ["દવા ખોલો", "મારી દવા"], emergency: ["કટોકટી પાનું ખોલો"], prescription: ["પ્રિસ્ક્રિપ્શન ખોલો"], home: ["ઘર ખોલો"] },
    kn: { medicines: ["ಔಷಧಿ ತೆರೆಯಿರಿ", "ನನ್ನ ಔಷಧಿ"], emergency: ["ತುರ್ತು ಪುಟ ತೆರೆಯಿರಿ"], prescription: ["ಪ್ರಿಸ್ಕ್ರಿಪ್ಷನ್ ತೆರೆಯಿರಿ"], home: ["ಮುಖಪುಟ ತೆರೆಯಿರಿ"] },
    ml: { medicines: ["മരുന്നുകൾ തുറക്കുക", "എന്റെ മരുന്നുകൾ"], emergency: ["അടിയന്തര പേജ് തുറക്കുക"], prescription: ["കുറിപ്പടി തുറക്കുക"], home: ["ഹോം തുറക്കുക"] },
    mr: { medicines: ["औषधे उघडा", "माझी औषधे"], emergency: ["आणीबाणी पान उघडा"], prescription: ["प्रिस्क्रिप्शन उघडा"], home: ["मुख्यपृष्ठ उघडा"] },
    or: { medicines: ["ଔଷଧ ଖୋଲନ୍ତୁ", "ମୋ ଔଷଧ"], emergency: ["ଜରୁରୀ ପୃଷ୍ଠା ଖୋଲନ୍ତୁ"], prescription: ["ପ୍ରେସକ୍ରିପସନ ଖୋଲନ୍ତୁ"], home: ["ଘର ଖୋଲନ୍ତୁ"] },
    pa: { medicines: ["ਦਵਾਈਆਂ ਖੋਲ੍ਹੋ", "ਮੇਰੀਆਂ ਦਵਾਈਆਂ"], emergency: ["ਐਮਰਜੈਂਸੀ ਪੰਨਾ ਖੋਲ੍ਹੋ"], prescription: ["ਪਰਚੀ ਖੋਲ੍ਹੋ"], home: ["ਘਰ ਖੋਲ੍ਹੋ"] },
    ta: { medicines: ["மருந்துகளை திறக்கவும்", "என் மருந்துகள்"], appointments: ["என் சந்திப்புகளைத் திற", "சந்திப்புகளைத் திறக்கவும்"], emergency: ["அவசர பக்கத்தை திறக்கவும்"], prescription: ["மருந்துச் சீட்டை திறக்கவும்"], home: ["முகப்பை திறக்கவும்"] },
    ur: { medicines: ["دوائیں کھولیں", "میری دوائیں"], emergency: ["ہنگامی صفحہ کھولیں"], prescription: ["نسخہ کھولیں"], home: ["ہوم کھولیں"] }
};

function isEmergencyVoiceCommand(text, language = document.getElementById("voice-language")?.value || "en") {
    const value = String(text || "").toLocaleLowerCase();
    return (VOICE_EMERGENCY[language] || VOICE_EMERGENCY.en).some(phrase => value.includes(phrase.toLocaleLowerCase()));
}

function matchVoiceNavigation(text, language = document.getElementById("voice-language")?.value || "en") {
    if (isEmergencyVoiceCommand(text, language)) return "emergency";
    const value = String(text || "").toLocaleLowerCase();
    const routes = VOICE_NAVIGATION[language] || VOICE_NAVIGATION.en;
    for (const [intent, phrases] of Object.entries(routes)) {
        if (phrases.some(phrase => value.includes(phrase.toLocaleLowerCase()))) return intent;
    }
    return null;
}

async function initVoiceAssistantView() {
    const languageSelect = document.getElementById("voice-language");
    if (!languageSelect) return;

    if (!voiceUiBound) {
        voiceUiBound = true;
        const ttsVoiceSelect = document.getElementById("voice-tts-voice");
        ttsVoiceSelect?.addEventListener("change", () => {
            const language = document.getElementById("voice-language")?.value || "en";
            window.voiceAssistant?.saveVoiceName(language, ttsVoiceSelect.value);
        });
        document.getElementById("voice-privacy-accept")?.addEventListener("click", () => {
            localStorage.setItem("voice_privacy_notice_seen", "1");
            document.getElementById("voice-privacy-notice").hidden = true;
            startVoiceRecognition();
        });
        document.getElementById("voice-quick-send")?.addEventListener("change", event => {
            if (event.target.checked) sendReviewedVoiceText();
        });
        languageSelect.addEventListener("change", () => {
            if (voiceRecognition) stopVoiceAssistant();
            window.voiceAssistant?.populateVoiceSelect(
                document.getElementById("voice-tts-voice"),
                languageSelect.value,
                document.getElementById("voice-tts-notice")
            );
            if (typeof applyLanguageDirection === "function") {
                applyLanguageDirection(document.getElementById("voice-live-transcript"), languageSelect.value);
                applyLanguageDirection(document.getElementById("voice-recognized-text"), languageSelect.value);
                applyLanguageDirection(document.getElementById("voice-typed-input"), languageSelect.value);
            }
            setVoiceStatus("voice_state_ready", "ready");
            document.getElementById("voice-error").hidden = true;
        });
    }

    window.voiceAssistant?.populateVoiceSelect(
        document.getElementById("voice-tts-voice"),
        languageSelect.value || "en",
        document.getElementById("voice-tts-notice")
    );
    window.voiceAssistant?.onVoicesChanged?.(() => {
        const activeLang = document.getElementById("voice-language")?.value || "en";
        window.voiceAssistant?.populateVoiceSelect(
            document.getElementById("voice-tts-voice"),
            activeLang,
            document.getElementById("voice-tts-notice")
        );
    });

    if (!voiceConfig) {
        try {
            voiceConfig = await apiRequest("/api/voice/config");
        } catch (_) {
            setVoiceError(t("voice_generic_error"));
            return;
        }
    }

    const preferred = currentLanguage
        || currentPatientProfile?.preferred_language
        || getUser()?.preferred_language
        || "en";
    if (voiceConfig?.supported_languages?.some(item => item.code === preferred)) {
        languageSelect.value = preferred;
        languageSelect.dataset.initialized = "true";
    } else if (languageSelect.dataset.initialized !== "true") {
        languageSelect.value = "en";
        languageSelect.dataset.initialized = "true";
    }
    window.voiceAssistant?.populateVoiceSelect(
        document.getElementById("voice-tts-voice"),
        languageSelect.value || "en",
        document.getElementById("voice-tts-notice")
    );
    window.voiceAssistant?.onVoicesChanged?.(() => {
        const activeLang = document.getElementById("voice-language")?.value || "en";
        window.voiceAssistant?.populateVoiceSelect(
            document.getElementById("voice-tts-voice"),
            activeLang,
            document.getElementById("voice-tts-notice")
        );
    });

    const docSelect = document.getElementById("voice-doc-select");
    if (docSelect && typeof currentAllDocuments !== "undefined" && Array.isArray(currentAllDocuments)) {
        const previousVal = docSelect.value || (typeof currentDocId !== "undefined" && currentDocId ? String(currentDocId) : "");
        docSelect.replaceChildren();
        const defaultOpt = document.createElement("option");
        defaultOpt.value = "";
        defaultOpt.textContent = t("voice_general_option", "General health & symptom questions");
        docSelect.appendChild(defaultOpt);
        currentAllDocuments.forEach(doc => {
            const opt = document.createElement("option");
            opt.value = String(doc.id);
            opt.textContent = doc.title || doc.file_name || `Record #${doc.id}`;
            docSelect.appendChild(opt);
        });
        if (previousVal && [...docSelect.options].some(o => o.value === previousVal)) {
            docSelect.value = previousVal;
        }
    }

    document.getElementById("voice-privacy-notice").hidden = localStorage.getItem("voice_privacy_notice_seen") === "1";

    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const unsupported = !Recognition;
    document.getElementById("voice-browser-note").hidden = !unsupported;
    document.getElementById("voice-start").disabled = unsupported;
    setVoiceStatus("voice_state_ready", "ready");
    loadSavedVoiceConversation();
    await loadVoiceHistory();
}

function toggleVoiceMicrophone() {
    if (voiceRecognition) {
        stopVoiceAssistant();
    } else {
        startVoiceRecognition();
    }
}

function setVoiceStatus(key, state) {
    const status = document.getElementById("voice-status");
    if (!status) return;
    status.textContent = t(key);
    status.dataset.state = state;
    const startButton = document.getElementById("voice-start");
    const startLabel = document.getElementById("voice-start-label");
    const stopButton = document.getElementById("voice-stop");
    const stopTtsButton = document.getElementById("voice-stop-tts");
    const listening = state === "listening";
    const active = listening || state === "thinking" || state === "responding" || state === "speaking";
    if (startButton) {
        startButton.classList.toggle("voice-listening", listening);
        if (window.SpeechRecognition || window.webkitSpeechRecognition) {
            startButton.disabled = voiceSubmitting || state === "speaking";
        }
    }
    if (startLabel) {
        startLabel.textContent = listening ? t("voice_listening_tap_stop", "Listening (tap to stop)") : t("voice_start", "Tap to speak");
    }
    if (stopButton) stopButton.disabled = !active;
    if (stopTtsButton) stopTtsButton.disabled = state !== "speaking";
}

function setVoiceError(message) {
    const error = document.getElementById("voice-error");
    if (error) {
        error.textContent = message;
        error.hidden = false;
    }
    setVoiceStatus("voice_state_error", "error");
}

function voiceLocale() {
    const code = document.getElementById("voice-language")?.value || "en";
    const item = voiceConfig?.supported_languages?.find(language => language.code === code);
    return item?.locale || `${code}-IN`;
}

function startVoiceRecognition() {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) {
        document.getElementById("voice-browser-note").hidden = false;
        return;
    }
    if (localStorage.getItem("voice_privacy_notice_seen") !== "1") {
        document.getElementById("voice-privacy-notice").hidden = false;
        return;
    }
    if (voiceRecognition) return;

    const error = document.getElementById("voice-error");
    error.hidden = true;
    const live = document.getElementById("voice-live-transcript");
    live.textContent = "";
    voiceRecognition = new Recognition();
    voiceRecognition.lang = voiceLocale();
    voiceRecognition.continuous = false;
    voiceRecognition.interimResults = true;
    voiceRecognition.maxAlternatives = 1;
    let finalTranscript = "";
    voiceRecognition.onstart = () => setVoiceStatus("voice_state_listening", "listening");
    voiceRecognition.onresult = event => {
        let interim = "";
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
            const part = event.results[index][0]?.transcript || "";
            if (event.results[index].isFinal) finalTranscript += `${part} `;
            else interim += part;
        }
        live.textContent = `${finalTranscript}${interim}`.trim();
        if (finalTranscript.trim()) {
            const transcript = finalTranscript.trim();
            voiceRecognition.stop();
            voiceRecognition = null;
            if (isEmergencyVoiceCommand(transcript)) submitVoiceQuestion(transcript);
            else showVoiceTranscriptReview(transcript);
        }
    };
    voiceRecognition.onerror = event => {
        voiceRecognition = null;
        const errors = {
            "no-speech": "voice_no_speech",
            "not-allowed": "voice_not_allowed",
            "audio-capture": "voice_mic_unavailable",
            "service-not-allowed": "voice_not_allowed",
            network: "voice_network_error",
            "language-not-supported": "voice_language_error"
        };
        setVoiceError(t(errors[event.error] || "voice_recognition_error"));
        const startButton = document.getElementById("voice-start");
        if (startButton && (window.SpeechRecognition || window.webkitSpeechRecognition)) startButton.disabled = false;
    };
    voiceRecognition.onend = () => {
        voiceRecognition = null;
        if (!voiceSubmitting && document.getElementById("voice-status")?.dataset.state === "listening") {
            setVoiceStatus("voice_state_ready", "ready");
        }
        document.getElementById("voice-start").disabled = false;
        document.getElementById("voice-stop").disabled = true;
    };
    try {
        voiceRecognition.start();
    } catch (_) {
        voiceRecognition = null;
        setVoiceError(t("voice_recognition_error"));
    }
}

function stopVoiceAssistant(skipSharedAudioStop = false) {
    voiceRequestId += 1;
    if (voiceRecognition) {
        const recognition = voiceRecognition;
        voiceRecognition = null;
        try { recognition.stop(); } catch (_) {}
    }
    if (!skipSharedAudioStop && window.voiceAssistant) {
        window.voiceAssistant.stop();
    }
    voiceSubmitting = false;
    const handsFree = document.getElementById("voice-handsfree");
    if (handsFree) handsFree.checked = false;
    const submit = document.getElementById("voice-submit");
    if (submit) submit.disabled = false;
    setVoiceStatus("voice_state_ready", "ready");
}

function showVoiceTranscriptReview(transcript) {
    const review = document.getElementById("voice-transcript-review");
    const field = document.getElementById("voice-recognized-text");
    if (!review || !field) return;
    field.value = transcript;
    review.hidden = false;
    field.focus();
    setVoiceStatus("voice_state_ready", "ready");
    if (document.getElementById("voice-quick-send")?.checked) window.setTimeout(sendReviewedVoiceText, 0);
}

function sendReviewedVoiceText() {
    const text = document.getElementById("voice-recognized-text")?.value.trim();
    if (!text) return;
    document.getElementById("voice-transcript-review").hidden = true;
    submitVoiceQuestion(text);
}

function useVoiceTextAsSymptom() {
    const text = document.getElementById("voice-recognized-text")?.value.trim();
    if (!text) return;
    document.getElementById("voice-transcript-review").hidden = true;
    const symptom = document.getElementById("symptom-query");
    if (symptom) symptom.value = text;
    switchPatientView("health");
    runSymptomSearch(text);
}

function listenToCurrentPatientPage() {
    const section = document.getElementById(`view-${activePatientView}`);
    const text = section?.innerText?.trim();
    const lang = document.getElementById("voice-language")?.value || (typeof currentLanguage !== "undefined" ? currentLanguage : "en");
    if (!text || !(window.voiceAssistant?.canSpeakAny?.() || window.voiceAssistant?.isSupported())) return;
    setVoiceStatus("voice_tts_generating", "thinking");
    window.voiceAssistant.speak(text, lang, {
        rate: voiceSpeechRate,
        onStart: () => setVoiceStatus("voice_state_speaking", "speaking"),
        onEnd: () => setVoiceStatus("voice_state_ready", "ready"),
        onError: () => setVoiceStatus("voice_state_ready", "ready"),
    });
}

async function openFloatingVoice() {
    switchPatientView("voice");
    await initVoiceAssistantView();
    startVoiceRecognition();
}

async function submitTypedVoiceQuestion(event) {
    event.preventDefault();
    const input = document.getElementById("voice-typed-input");
    const transcript = (input?.value || "").trim();
    if (!transcript) return;
    input.value = "";
    await submitVoiceQuestion(transcript);
}

async function submitVoiceQuestion(transcript) {
    const question = String(transcript || "").trim();
    if (!question || voiceSubmitting) return;
    if (!navigator.onLine) {
        const offlineMsg = t(
            "voice_offline_unavailable",
            "You are currently offline. VillageCare Assistant needs an internet connection to answer questions. You can still view previously opened Health Guides offline or call 108/102 in an emergency."
        );
        document.getElementById("voice-live-transcript").textContent = question;
        setVoiceError(offlineMsg);
        voiceConversationHistory.push({ role: "user", text: question });
        voiceConversationHistory.push({ role: "assistant", text: offlineMsg, spoken: offlineMsg, language: currentLanguage || "en", is_emergency: false, sources: [] });
        renderVoiceConversationThread();
        return;
    }
    voiceSubmitting = true;
    const requestId = ++voiceRequestId;
    const language = document.getElementById("voice-language")?.value || currentLanguage || "en";
    const navigation = matchVoiceNavigation(question, language);
    if (navigation && navigation !== "emergency") {
        const view = { medicines: "reminders", appointments: "appointments", prescription: "prescriptions", home: "dashboard" }[navigation];
        const navMsgs = {
            reminders: "Opening Medicine Reminders.",
            appointments: "Opening Appointments.",
            prescriptions: "Opening Prescriptions.",
            dashboard: "Opening Home.",
        };
        const msg = navMsgs[view] || "Opening page.";
        voiceConversationHistory.push({ role: "user", text: question, language });
        voiceConversationHistory.push({ role: "assistant", text: msg, spoken: msg, language, is_emergency: false, sources: [], action: view ? { view, label: msg.replace(/\.$/, "") } : null });
        saveVoiceConversation();
        renderVoiceConversationThread();
        const liveEl = document.getElementById("voice-live-transcript");
        if (liveEl) liveEl.textContent = msg;
        if (view && typeof switchPatientView === "function") switchPatientView(view);
        if (window.voiceAssistant?.canSpeakAny?.() || window.voiceAssistant?.isSupported?.()) {
            window.voiceAssistant.speak(msg, language, { onStart: () => setVoiceStatus("voice_state_speaking", "speaking"), onEnd: () => setVoiceStatus("voice_state_ready", "ready"), onError: () => setVoiceStatus("voice_state_ready", "ready") });
        } else {
            setVoiceStatus("voice_state_ready", "ready");
        }
        voiceSubmitting = false;
        if (document.getElementById("voice-handsfree")?.checked) window.setTimeout(startVoiceRecognition, 350);
        return;
    }
    voiceLastQuestion = question;
    document.getElementById("voice-error").hidden = true;
    document.getElementById("voice-live-transcript").textContent = question;
    setVoiceStatus("voice_state_thinking", "thinking");
    document.getElementById("voice-submit").disabled = true;
    const selectedDocVal = document.getElementById("voice-doc-select")?.value;
    const contextDocId = selectedDocVal ? Number(selectedDocVal) : (currentDocId || null);
    const typingEl = document.getElementById("voice-typing-indicator");
    if (typingEl) typingEl.hidden = false;
    const historyPayload = voiceConversationHistory.slice(-10).map(turn => ({
        role: turn.role === "assistant" ? "assistant" : "user",
        text: String(turn.text || "").slice(0, 2000),
    }));
    try {
        const result = await apiRequest("/api/voice/query", {
            method: "POST",
            body: JSON.stringify({
                transcript: question,
                language,
                document_id: contextDocId,
                history: historyPayload,
            })
        });
        if (requestId !== voiceRequestId) return;
        if (!result) return;
        voiceLastResult = result;
        setVoiceStatus("voice_state_responding", "responding");
        if (navigation === "emergency") switchPatientView("emergency");
        if (result.action?.auto_navigate && result.action?.view && typeof switchPatientView === "function") {
            switchPatientView(result.action.view);
        }
        voiceConversationHistory.push({ role: "user", text: question, language });
        voiceConversationHistory.push({
            role: "assistant",
            text: result.answer_text || "",
            spoken: result.spoken_text || result.answer_text || "",
            language: result.answer_language || language,
            is_emergency: Boolean(result.is_emergency),
            sources: (result.sources || []).map(item => item.title).filter(Boolean),
            action: result.action || null,
        });
        saveVoiceConversation();
        renderVoiceConversationThread();
        renderVoiceResult(question, result);
        await loadVoiceHistory();
        if (requestId !== voiceRequestId) return;
        const speechNote = document.getElementById("voice-tts-notice");
        speechNote.hidden = true;
        if (!(window.voiceAssistant?.canSpeakAny?.() || window.voiceAssistant?.isSupported())) {
            speechNote.textContent = t("voice_tts_unsupported");
            speechNote.hidden = false;
            setVoiceStatus("voice_state_ready", "ready");
            if (document.getElementById("voice-handsfree")?.checked) window.setTimeout(startVoiceRecognition, 350);
        } else {
            setVoiceStatus("voice_tts_generating", "thinking");
            const started = await window.voiceAssistant.speak(result.spoken_text, result.answer_language, {
                onStart: () => setVoiceStatus("voice_state_speaking", "speaking"),
                onEnd: () => {
                    setVoiceStatus("voice_state_ready", "ready");
                    if (document.getElementById("voice-handsfree")?.checked) window.setTimeout(startVoiceRecognition, 350);
                },
                onError: () => {
                    if (speechNote.hidden || !speechNote.textContent) {
                        speechNote.textContent = t("voice_tts_missing");
                    }
                    speechNote.hidden = false;
                    setVoiceStatus("voice_state_ready", "ready");
                }
            });
            if (!started && speechNote.hidden) {
                speechNote.textContent = t("voice_tts_missing");
                speechNote.hidden = false;
                setVoiceStatus("voice_state_ready", "ready");
                if (document.getElementById("voice-handsfree")?.checked) window.setTimeout(startVoiceRecognition, 350);
            }
        }
    } catch (error) {
        if (requestId !== voiceRequestId) return;
        setVoiceError(error?.message || t("voice_generic_error"));
    } finally {
        if (typingEl) typingEl.hidden = true;
        if (requestId === voiceRequestId) {
            voiceSubmitting = false;
            document.getElementById("voice-submit").disabled = false;
            const state = document.getElementById("voice-status")?.dataset.state;
            const active = ["thinking", "responding", "speaking", "listening"].includes(state);
            document.getElementById("voice-start").disabled = !(window.SpeechRecognition || window.webkitSpeechRecognition) || active;
            document.getElementById("voice-stop").disabled = !active;
            const stopTtsBtn = document.getElementById("voice-stop-tts");
            if (stopTtsBtn) stopTtsBtn.disabled = state !== "speaking";
        }
    }
}

window.addEventListener("languageChanged", (event) => {
    const lang = event?.detail?.lang;
    const select = document.getElementById("voice-language");
    if (select && lang && [...select.options].some(opt => opt.value === lang)) {
        select.value = lang;
        window.voiceAssistant?.populateVoiceSelect(
            document.getElementById("voice-tts-voice"),
            lang,
            document.getElementById("voice-tts-notice")
        );
        if (typeof applyLanguageDirection === "function") {
            applyLanguageDirection(document.getElementById("voice-live-transcript"), lang);
            applyLanguageDirection(document.getElementById("voice-recognized-text"), lang);
            applyLanguageDirection(document.getElementById("voice-typed-input"), lang);
        }
    }
});

function renderVoiceResult(question, result) {
    const card = document.getElementById("voice-result");
    card.hidden = false;
    card.classList.toggle("voice-result-emergency", Boolean(result.is_emergency));
    document.getElementById("voice-question-label").textContent = `${t("voice_question_prefix")}: ${question}`;
    const voiceAnswerEl = document.getElementById("voice-answer");
    voiceAnswerEl.textContent = result.answer_text || "";
    if (typeof applyLanguageDirection === "function") {
        applyLanguageDirection(voiceAnswerEl, result.answer_language || result.language);
    }
    const sourcesEl = document.getElementById("voice-sources");
    if (sourcesEl) {
        const titles = (result.sources || []).map(item => item.title).filter(Boolean);
        if (titles.length) {
            const prefix = result.grounding_type === "rag_openai"
                ? t("voice_source_generated", "Explanation generated from reviewed content:")
                : t("voice_source_reviewed", "Reviewed source:");
            sourcesEl.textContent = `${prefix} ${titles.join(" · ")}`;
            sourcesEl.hidden = false;
        } else {
            sourcesEl.textContent = "";
            sourcesEl.hidden = true;
        }
    }
    const calls = document.getElementById("voice-call-actions");
    calls.hidden = !result.is_emergency;
    const notice = document.getElementById("voice-translation-notice");
    notice.textContent = result.notice || "";
    notice.hidden = !result.notice;
    const ttsNotice = document.getElementById("voice-tts-notice");
    ttsNotice.hidden = true;
    if (window.lucide?.createIcons) window.lucide.createIcons();
}

async function replayVoiceAnswer() {
    if (!voiceLastResult) return;
    if (!(window.voiceAssistant?.canSpeakAny?.() || window.voiceAssistant?.isSupported())) {
        const notice = document.getElementById("voice-tts-notice");
        notice.textContent = t("voice_tts_unsupported");
        notice.hidden = false;
        return;
    }
    setVoiceStatus("voice_tts_generating", "thinking");
    const started = await window.voiceAssistant.speak(voiceLastResult.spoken_text, voiceLastResult.answer_language, {
        onStart: () => setVoiceStatus("voice_state_speaking", "speaking"),
        onEnd: () => setVoiceStatus("voice_state_ready", "ready"),
        onError: () => {
            const notice = document.getElementById("voice-tts-notice");
            if (notice.hidden || !notice.textContent) notice.textContent = t("voice_tts_missing");
            notice.hidden = false;
            setVoiceStatus("voice_state_ready", "ready");
        }
    });
    if (!started) setVoiceStatus("voice_state_ready", "ready");
}

function setVoiceSpeed(rate) {
    const parsed = window.voiceAssistant?.setSpeechRate?.(rate) ?? (Number(rate) || 1.0);
    voiceSpeechRate = parsed;
    document.querySelectorAll(".voice-speed").forEach(button => {
        button.classList.toggle("active", Math.abs(Number(button.dataset.rate) - voiceSpeechRate) < 0.06);
    });
}

window.addEventListener("speechRateChanged", (event) => {
    const rate = event?.detail?.rate;
    if (rate) {
        voiceSpeechRate = Number(rate);
        document.querySelectorAll(".voice-speed").forEach(button => {
            button.classList.toggle("active", Math.abs(Number(button.dataset.rate) - voiceSpeechRate) < 0.06);
        });
    }
});

async function loadVoiceHistory() {
    const list = document.getElementById("voice-history-list");
    if (!list || !getToken()) return;
    try {
        const data = await apiRequest("/api/voice/history");
        list.replaceChildren();
        const items = data?.items || [];
        if (!items.length) {
            const empty = document.createElement("li");
            empty.textContent = t("voice_no_history");
            list.appendChild(empty);
            return;
        }
        items.slice(0, 20).forEach(item => {
            const entry = document.createElement("li");
            const button = document.createElement("button");
            button.type = "button";
            button.className = "voice-history-question touch-target";
            button.textContent = item.transcript;
            button.addEventListener("click", () => {
                const input = document.getElementById("voice-typed-input");
                input.value = item.transcript;
                input.focus();
            });
            entry.appendChild(button);
            list.appendChild(entry);
        });
    } catch (_) {}
}

async function clearVoiceHistory() {
    try {
        await apiRequest("/api/voice/history", { method: "DELETE" });
        await loadVoiceHistory();
        showToast(t("voice_history_cleared"), "success");
    } catch (_) {}
}



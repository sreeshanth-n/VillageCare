/** Shared browser audio & text-to-speech manager for VillageCare. */
class VoiceAssistant {
    constructor() {
        this.synth = window.speechSynthesis || null;
        this.isPlaying = false;
        this.isLoading = false;
        this.queue = [];
        this.playId = 0;
        this.callbacks = {};
        this.stateListeners = new Set();
        this.currentUtterance = null;
        this.currentAudio = null;
        this.currentObjectUrl = null;
        this.abortController = null;
        this.guideAudioCache = new Map();
        this.sarvamConfigured = null;
        this.sarvamStatusPromise = null;
        this.sarvamLanguages = new Set(["en", "hi", "te", "ta"]);
        this.voicesCache = [];
        this.voiceListListeners = new Set();
        this.stopGuardTimer = null;
        if (this.synth) {
            this.voicesCache = this.synth.getVoices() || [];
            this.synth.addEventListener?.("voiceschanged", () => {
                this.voicesCache = this.synth.getVoices() || [];
                this.voiceListListeners.forEach(listener => {
                    try { listener(this.voicesCache); } catch (_) {}
                });
            });
        }
    }

    onVoicesChanged(listener) {
        if (typeof listener === "function") this.voiceListListeners.add(listener);
        return () => this.voiceListListeners.delete(listener);
    }

    isSupported() {
        return Boolean(this.synth && window.SpeechSynthesisUtterance);
    }

    canSpeakAny() {
        return Boolean(
            this.isSupported() ||
            (typeof fetch === "function" && typeof Audio === "function" && this.sarvamConfigured !== false)
        );
    }

    async fetchSarvamStatus(force = false) {
        if (typeof fetch !== "function") {
            this.sarvamConfigured = false;
            return { configured: false, provider: "browser" };
        }
        const token = typeof getToken === "function" ? getToken() : "";
        if (!token) {
            return { configured: false, provider: "browser" };
        }
        if (!force && this.sarvamStatusPromise) {
            return this.sarvamStatusPromise;
        }
        this.sarvamStatusPromise = fetch("/api/voice/tts/status", {
            headers: { Authorization: `Bearer ${token}` },
        })
            .then(async res => {
                if (!res.ok) return { configured: false, provider: "browser" };
                return res.json();
            })
            .then(data => {
                this.sarvamConfigured = Boolean(data?.configured);
                return data || { configured: false, provider: "browser" };
            })
            .catch(() => ({ configured: false, provider: "browser" }));
        return this.sarvamStatusPromise;
    }

    canUseSarvam(languageCode, options = {}) {
        if (options.useBrowserOnly || options.userInitiated === false) return false;
        if (!this.sarvamLanguages.has(languageCode)) return false;
        if (this.sarvamConfigured === false) return false;
        if (typeof fetch !== "function" || typeof Audio !== "function") return false;
        if (typeof URL === "undefined" || typeof URL.createObjectURL !== "function") return false;
        const token = typeof getToken === "function" ? getToken() : "";
        return Boolean(token);
    }

    savedSarvamSpeaker(languageCode) {
        try {
            const raw = localStorage.getItem("vc_sarvam_speakers_v1");
            if (!raw) return "";
            const map = JSON.parse(raw);
            return String(map?.[languageCode] || "").trim();
        } catch {
            return "";
        }
    }

    saveSarvamSpeaker(languageCode, speakerId) {
        try {
            const raw = localStorage.getItem("vc_sarvam_speakers_v1");
            const map = raw ? JSON.parse(raw) : {};
            if (speakerId) map[languageCode] = String(speakerId).trim();
            else delete map[languageCode];
            localStorage.setItem("vc_sarvam_speakers_v1", JSON.stringify(map));
        } catch { /* Storage unavailable */ }
    }

    revokeAudioObjectUrl() {
        if (this.currentObjectUrl && typeof URL !== "undefined" && typeof URL.revokeObjectURL === "function") {
            try { URL.revokeObjectURL(this.currentObjectUrl); } catch (_) {}
        }
        this.currentObjectUrl = null;
    }

    localeFor(language) {
        const locales = {
            en: "en-IN", hi: "hi-IN", bn: "bn-IN", gu: "gu-IN", kn: "kn-IN",
            ml: "ml-IN", mr: "mr-IN", or: "or-IN", pa: "pa-IN", ta: "ta-IN",
            te: "te-IN", ur: "ur-IN"
        };
        const code = String(language || "en").toLowerCase().split("-")[0];
        return locales[code] || language || "en-IN";
    }

    getSpeechRate() {
        try {
            const raw = parseFloat(localStorage.getItem("villagecare_tts_rate") || "1");
            if (Number.isFinite(raw) && raw >= 0.75 && raw <= 1.5) {
                return Math.round(raw * 100) / 100;
            }
        } catch { /* Storage unavailable */ }
        return 1.0;
    }

    setSpeechRate(rate) {
        const numeric = Math.min(1.5, Math.max(0.75, Math.round((parseFloat(rate) || 1.0) * 100) / 100));
        try {
            localStorage.setItem("villagecare_tts_rate", String(numeric));
        } catch { /* Storage unavailable */ }
        this.rate = numeric;
        window.dispatchEvent(new CustomEvent("speechRateChanged", { detail: { rate: numeric } }));
        return numeric;
    }

    async voicesWhenReady() {
        if (!this.synth) return [];
        const liveVoices = this.synth.getVoices() || [];
        if (liveVoices.length) {
            this.voicesCache = liveVoices;
            return liveVoices;
        }
        if (this.voicesCache.length) return this.voicesCache;
        return new Promise(resolve => {
            let finished = false;
            const finish = () => {
                if (finished) return;
                finished = true;
                this.synth.removeEventListener?.("voiceschanged", finish);
                const list = this.synth.getVoices() || [];
                if (list.length) this.voicesCache = list;
                resolve(list);
            };
            this.synth.addEventListener?.("voiceschanged", finish, { once: true });
            window.setTimeout(finish, 350);
        });
    }

    bestVoice(voices, locale) {
        return VoiceAssistant.rankVoices(voices, locale)[0] || null;
    }

    static isExactIndianLocale(voice, locale) {
        const requested = String(locale || "").toLowerCase();
        return Boolean(requested && String(voice?.lang || "").toLowerCase() === requested);
    }

    static isIndianLanguageVoice(voice, locale) {
        const requested = String(locale || "").toLowerCase();
        const base = requested.split("-")[0];
        const vLang = String(voice?.lang || "").toLowerCase();
        if (vLang === requested) return true;
        // Allow bare language code (e.g. "hi", "te", "ta") only when it does NOT carry a foreign region tag.
        return vLang === base && requested.endsWith("-in") && base !== "en";
    }

    static rankVoices(voices, locale) {
        const requested = String(locale || "").toLowerCase();
        const language = requested.split("-")[0];
        const localeVoices = voices.filter(voice => {
            const voiceLanguage = String(voice.lang || "").toLowerCase();
            return voiceLanguage === requested || voiceLanguage === language || voiceLanguage.startsWith(`${language}-`);
        });
        const tier = voice => /natural|online/i.test(voice.name) ? 0 : /google/i.test(voice.name) ? 1 : 2;
        return localeVoices.sort((a, b) => {
            const aExact = String(a.lang || "").toLowerCase() === requested ? 0 : 1;
            const bExact = String(b.lang || "").toLowerCase() === requested ? 0 : 1;
            return aExact - bExact || tier(a) - tier(b) || a.name.localeCompare(b.name);
        });
    }

    voicesForLanguage(voices, locale) {
        return VoiceAssistant.rankVoices(voices, locale);
    }

    compatibleFallbackVoices(voices) {
        const tier = voice => {
            const lang = String(voice.lang || "").toLowerCase();
            if (lang === "en-in") return 0;
            if (lang === "hi-in") return 1;
            if (lang === "te-in" || lang === "ta-in") return 2;
            if (lang.endsWith("-in")) return 3;
            if (/natural|online/i.test(voice.name)) return 4;
            return 5;
        };
        return [...voices].sort((a, b) => tier(a) - tier(b) || a.name.localeCompare(b.name));
    }

    savedVoiceName(language) {
        const code = String(language || "en").toLowerCase().split("-")[0];
        try { return localStorage.getItem(`villagecare_tts_voice_${code}`) || ""; }
        catch { return ""; }
    }

    saveVoiceName(language, name) {
        const code = String(language || "en").toLowerCase().split("-")[0];
        try {
            if (name) localStorage.setItem(`villagecare_tts_voice_${code}`, name);
            else localStorage.removeItem(`villagecare_tts_voice_${code}`);
        } catch { /* Storage can be disabled in private browsing. */ }
    }

    inspectLanguageVoices(voices, language = "en") {
        const list = Array.isArray(voices) ? voices : [];
        const baseLanguage = String(language || "en").toLowerCase().split("-")[0];
        const locale = this.localeFor(baseLanguage);
        const strictIndianMode = ["en", "hi", "te", "ta"].includes(baseLanguage);

        const rankedSameLanguage = this.voicesForLanguage(list, locale);
        const indianVoices = strictIndianMode
            ? rankedSameLanguage.filter(voice => VoiceAssistant.isIndianLanguageVoice(voice, locale))
            : rankedSameLanguage;
        const exactIndianVoices = rankedSameLanguage.filter(voice => VoiceAssistant.isExactIndianLocale(voice, locale));
        const compatibleVoices = this.compatibleFallbackVoices(list).filter(
            voice => !indianVoices.some(ind => ind.name === voice.name)
        );
        const savedName = this.savedVoiceName(baseLanguage);

        if (savedName === "__none__") {
            return {
                locale,
                baseLanguage,
                exactIndianVoices,
                sameLanguageVoices: indianVoices,
                compatibleVoices,
                savedName,
                selectedVoice: null,
                indianVariantMissing: exactIndianVoices.length === 0,
                languageVoiceMissing: indianVoices.length === 0,
                isUsingCompatibleFallback: false,
                explicitlyDisabled: true,
            };
        }

        const savedMatch = savedName ? list.find(voice => voice.name === savedName) || null : null;
        if (savedMatch) {
            const isIndianMatch = indianVoices.some(voice => voice.name === savedMatch.name);
            if (!strictIndianMode || isIndianMatch || !indianVoices.length) {
                return {
                    locale,
                    baseLanguage,
                    exactIndianVoices,
                    sameLanguageVoices: indianVoices,
                    compatibleVoices,
                    savedName,
                    selectedVoice: savedMatch,
                    indianVariantMissing: exactIndianVoices.length === 0,
                    languageVoiceMissing: indianVoices.length === 0,
                    isUsingCompatibleFallback: !isIndianMatch,
                    explicitlyDisabled: false,
                };
            }
        }

        const autoVoice = exactIndianVoices[0] || indianVoices[0] || null;
        return {
            locale,
            baseLanguage,
            exactIndianVoices,
            sameLanguageVoices: indianVoices,
            compatibleVoices,
            savedName,
            selectedVoice: autoVoice,
            indianVariantMissing: exactIndianVoices.length === 0,
            languageVoiceMissing: indianVoices.length === 0,
            isUsingCompatibleFallback: false,
            explicitlyDisabled: false,
        };
    }

    chooseVoice(voices, locale, language = locale) {
        return this.inspectLanguageVoices(voices, language).selectedVoice;
    }

    shouldShowOfflineNotice(voices, selected) {
        if (!selected?.localService) return false;
        return !voices.some(voice => /natural|online|google/i.test(voice.name));
    }

    formatVoiceLabel(voice) {
        return voice.lang ? `${voice.name} (${voice.lang})` : voice.name;
    }

    populateVoiceSelect(select, language, noticeEl = null) {
        if (!select) return Promise.resolve(null);
        const tr = typeof window.t === "function" ? window.t : key => key;
        if (!this.isSupported()) {
            select.replaceChildren();
            select.disabled = true;
            if (noticeEl) {
                noticeEl.textContent = tr("voice_tts_unsupported");
                noticeEl.dataset.state = "warning";
                noticeEl.hidden = false;
            }
            return Promise.resolve(null);
        }

        return this.voicesWhenReady().then(voices => {
            const info = this.inspectLanguageVoices(voices, language);
            select.replaceChildren();

            if (info.exactIndianVoices.length) {
                const indianGroup = document.createElement("optgroup");
                indianGroup.label = `${tr("voice_indian_group", "Indian Voices")} (${info.locale})`;
                info.exactIndianVoices.forEach(voice => {
                    const option = document.createElement("option");
                    option.value = voice.name;
                    option.textContent = this.formatVoiceLabel(voice);
                    indianGroup.appendChild(option);
                });
                select.appendChild(indianGroup);
            }

            const otherIndian = info.sameLanguageVoices.filter(
                voice => !info.exactIndianVoices.some(ind => ind.name === voice.name)
            );
            if (otherIndian.length) {
                const sameGroup = document.createElement("optgroup");
                sameGroup.label = tr("voice_other_region_group", "Other voices for this language");
                otherIndian.forEach(voice => {
                    const option = document.createElement("option");
                    option.value = voice.name;
                    option.textContent = this.formatVoiceLabel(voice);
                    sameGroup.appendChild(option);
                });
                select.appendChild(sameGroup);
            }

            if (info.languageVoiceMissing && info.compatibleVoices.length) {
                const textOnlyOpt = document.createElement("option");
                textOnlyOpt.value = "__none__";
                textOnlyOpt.textContent = tr("voice_text_only_option", "Text only (do not substitute another voice)");
                select.appendChild(textOnlyOpt);

                const fallbackGroup = document.createElement("optgroup");
                fallbackGroup.label = tr("voice_compatible_group", "Available compatible voices on this device");
                info.compatibleVoices.forEach(voice => {
                    const option = document.createElement("option");
                    option.value = voice.name;
                    option.textContent = this.formatVoiceLabel(voice);
                    fallbackGroup.appendChild(option);
                });
                select.appendChild(fallbackGroup);
            }

            if (info.selectedVoice) {
                select.value = info.selectedVoice.name;
            } else if (info.languageVoiceMissing && select.options.length) {
                select.value = "__none__";
            }

            select.disabled = select.options.length === 0;
            select.dataset.language = info.baseLanguage;

            if (noticeEl) {
                if (this.sarvamConfigured === true && ["en", "hi", "te", "ta"].includes(info.baseLanguage)) {
                    noticeEl.textContent = tr("voice_sarvam_active", "Sarvam AI natural Indian voice is ready (with device voice fallback).");
                    noticeEl.dataset.state = "ready";
                    noticeEl.hidden = false;
                } else if (!voices.length || (info.languageVoiceMissing && !info.compatibleVoices.length)) {
                    noticeEl.textContent = tr("voice_tts_missing");
                    noticeEl.dataset.state = "warning";
                    noticeEl.hidden = false;
                } else if (info.languageVoiceMissing) {
                    noticeEl.textContent = tr("voice_language_missing_notice").replace("{locale}", info.locale);
                    noticeEl.dataset.state = "warning";
                    noticeEl.hidden = false;
                } else {
                    noticeEl.textContent = tr("voice_indian_installed")
                        .replace("{locale}", info.locale)
                        .replace("{count}", String(info.sameLanguageVoices.length));
                    noticeEl.dataset.state = "ready";
                    noticeEl.hidden = false;
                }
            }
            return info;
        });
    }

    cleanText(text) {
        return String(text || "")
            .replace(/```.*?```/gs, " ")
            .replace(/^\s*[-*•]+\s*/gm, "")
            .replace(/[`*_#>|]/g, " ")
            .replace(/[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\uFE0F]/gu, "")
            .replace(/\uFFFD/g, "")
            .replace(/\s+/g, " ")
            .trim();
    }

    splitText(text, maxLength = 240) {
        const sentences = text.match(/[^.!?।]+[.!?।]?/g) || [text];
        const chunks = [];
        sentences.forEach(sentence => {
            const clean = sentence.trim();
            if (!clean) return;
            if (clean.length <= maxLength) {
                chunks.push(clean);
                return;
            }
            let current = "";
            clean.split(/\s+/).forEach(word => {
                if (current && `${current} ${word}`.length > maxLength) {
                    chunks.push(current);
                    current = word;
                } else {
                    current = current ? `${current} ${word}` : word;
                }
            });
            if (current) chunks.push(current);
        });
        return chunks;
    }

    onStateChange(listener) {
        if (typeof listener === "function") this.stateListeners.add(listener);
        return () => this.stateListeners.delete(listener);
    }

    updateLoadingState(isLoading) {
        this.isLoading = Boolean(isLoading);
        if (typeof document === "undefined") return;
        const tr = typeof window.t === "function" ? window.t : key => key;
        let statusBar = document.getElementById("tts-global-loading-status");
        if (isLoading && !statusBar && document.body) {
            statusBar = document.createElement("div");
            statusBar.id = "tts-global-loading-status";
            statusBar.setAttribute("role", "status");
            statusBar.setAttribute("aria-live", "polite");
            statusBar.className = "fixed bottom-20 right-4 z-50 px-3.5 py-2 rounded-lg border border-[var(--border)] bg-[var(--surface)] text-[var(--primary)] shadow-md font-semibold text-sm flex items-center gap-2";
            document.body.appendChild(statusBar);
        }
        if (statusBar) {
            statusBar.hidden = !isLoading;
            if (isLoading) {
                statusBar.textContent = tr("voice_tts_generating", "Generating voice...");
            }
        }
        document.querySelectorAll(".audio-stop-btn, #voice-stop-tts, #patient-voice-stop-btn, #worker-voice-stop-btn").forEach(button => {
            if (isLoading) {
                button.dataset.audioActive = "true";
                if (button.id === "voice-stop-tts") button.disabled = false;
            } else if (!this.isPlaying) {
                button.dataset.audioActive = "false";
                if (button.id === "voice-stop-tts") button.disabled = true;
            }
        });
    }

    async playAudioBlob(blob, playId, options = {}) {
        if (playId !== this.playId || !blob || !blob.size) return false;
        this.revokeAudioObjectUrl();
        const objectUrl = URL.createObjectURL(blob);
        this.currentObjectUrl = objectUrl;
        const audio = new Audio(objectUrl);
        this.currentAudio = audio;
        this.callbacks = options;

        return new Promise((resolve) => {
            let settled = false;
            const settle = (value) => {
                if (settled) return;
                settled = true;
                resolve(value);
            };
            audio.onplay = () => {
                if (playId !== this.playId) return;
                this.isPlaying = true;
                this.updatePlayState(true);
                options.onStart?.();
                settle(true);
            };
            audio.onended = () => {
                this.revokeAudioObjectUrl();
                if (this.currentAudio === audio) this.currentAudio = null;
                if (playId !== this.playId) {
                    settle(false);
                    return;
                }
                this.isPlaying = false;
                this.updatePlayState(false);
                options.onEnd?.();
                settle(true);
            };
            audio.onerror = () => {
                this.revokeAudioObjectUrl();
                if (this.currentAudio === audio) this.currentAudio = null;
                if (playId !== this.playId) {
                    settle(false);
                    return;
                }
                this.isPlaying = false;
                this.updatePlayState(false);
                settle(false);
            };

            const playPromise = audio.play();
            if (playPromise && typeof playPromise.then === "function") {
                playPromise.catch(() => {
                    this.revokeAudioObjectUrl();
                    if (this.currentAudio === audio) this.currentAudio = null;
                    if (playId === this.playId) {
                        this.isPlaying = false;
                        this.updatePlayState(false);
                    }
                    settle(false);
                });
            }
        });
    }

    async trySarvamSpeak(clean, languageCode, locale, rate, requestId, options = {}) {
        const tr = typeof window.t === "function" ? window.t : key => key;
        const cacheable = Boolean(options.cacheable);
        const requestedSpeaker = String(options.speaker || this.savedSarvamSpeaker(languageCode) || "").trim();
        const cacheKey = `${locale}|${requestedSpeaker || "default"}|${rate.toFixed(2)}|${clean}`;

        if (cacheable && this.guideAudioCache.has(cacheKey)) {
            const cachedBlob = this.guideAudioCache.get(cacheKey);
            this.guideAudioCache.delete(cacheKey);
            this.guideAudioCache.set(cacheKey, cachedBlob);
            const played = await this.playAudioBlob(cachedBlob, requestId, options);
            if (played) return { ok: true };
        }

        const token = typeof getToken === "function" ? getToken() : "";
        if (!token) return { ok: false, reason: "not_configured" };

        const controller = typeof AbortController === "function" ? new AbortController() : null;
        this.abortController = controller;
        this.updateLoadingState(true);

        const bodyPayload = {
            text: clean,
            language: locale,
            pace: rate,
            cacheable,
        };
        if (requestedSpeaker) bodyPayload.speaker = requestedSpeaker;

        try {
            const response = await fetch("/api/voice/tts", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    Authorization: `Bearer ${token}`,
                },
                body: JSON.stringify(bodyPayload),
                signal: controller ? controller.signal : undefined,
            });

            if (requestId !== this.playId || controller?.signal?.aborted) {
                return { ok: false, aborted: true };
            }

            if (!response.ok) {
                let errCode = "upstream_error";
                let errMsg = tr("voice_tts_error_failed", "Could not generate audio right now. Please try again.");
                try {
                    const errBody = await response.json();
                    if (errBody?.code) errCode = errBody.code;
                    if (errBody?.detail && typeof errBody.detail === "string") errMsg = errBody.detail;
                } catch (_) {}
                if (response.status === 503 && errCode === "not_configured") {
                    this.sarvamConfigured = false;
                    return { ok: false, reason: "not_configured" };
                }
                return { ok: false, reason: errCode, message: errMsg };
            }

            this.sarvamConfigured = true;
            const blob = await response.blob();
            if (requestId !== this.playId || controller?.signal?.aborted) {
                return { ok: false, aborted: true };
            }
            if (!blob || !blob.size) {
                return { ok: false, reason: "empty_audio", message: tr("voice_tts_error_failed", "Could not generate audio right now. Please try again.") };
            }

            if (cacheable) {
                this.guideAudioCache.set(cacheKey, blob);
                if (this.guideAudioCache.size > 32) {
                    const oldestKey = this.guideAudioCache.keys().next().value;
                    if (oldestKey) this.guideAudioCache.delete(oldestKey);
                }
            }

            this.updateLoadingState(false);
            const played = await this.playAudioBlob(blob, requestId, options);
            if (!played) {
                if (requestId !== this.playId) return { ok: false, aborted: true };
                return { ok: false, reason: "audio_playback_failed", message: tr("voice_tts_error_failed", "Could not generate audio right now. Please try again.") };
            }
            return { ok: true };
        } catch (err) {
            if (requestId !== this.playId || err?.name === "AbortError") {
                return { ok: false, aborted: true };
            }
            return { ok: false, reason: "network_error", message: tr("voice_tts_error_failed", "Could not generate audio right now. Please try again.") };
        } finally {
            if (this.abortController === controller) {
                this.abortController = null;
            }
            if (requestId === this.playId || !this.abortController) {
                this.updateLoadingState(false);
            }
        }
    }

    async speak(text, language = "en", options = {}) {
        this.stop();
        const requestId = this.playId;
        const tr = typeof window.t === "function" ? window.t : key => key;
        const notify = typeof window.showToast === "function" ? window.showToast : () => {};

        const clean = this.cleanText(text);
        if (!clean) return false;
        const languageCode = String(language || "en").toLowerCase().split("-")[0];
        const locale = this.localeFor(languageCode);
        const rate = Math.min(1.5, Math.max(0.75, Number(options.rate ?? this.getSpeechRate()) || 1.0));
        const noticeEl = document.getElementById("voice-tts-notice");

        let sarvamFailureMessage = null;
        if (this.canUseSarvam(languageCode, options)) {
            const sarvamResult = await this.trySarvamSpeak(clean, languageCode, locale, rate, requestId, options);
            if (sarvamResult.aborted || requestId !== this.playId) return false;
            if (sarvamResult.ok) {
                if (noticeEl && noticeEl.dataset.state === "warning") noticeEl.hidden = true;
                return true;
            }
            if (sarvamResult.reason && sarvamResult.reason !== "not_configured") {
                sarvamFailureMessage = sarvamResult.message || tr("voice_tts_error_failed");
            }
        }

        if (!this.isSupported()) {
            const msg = sarvamFailureMessage || tr("voice_tts_unsupported");
            if (!options.silentIfUnavailable) {
                if (noticeEl) {
                    noticeEl.textContent = msg;
                    noticeEl.dataset.state = "warning";
                    noticeEl.hidden = false;
                }
                notify(msg, "warning");
            }
            options.onError?.(sarvamFailureMessage ? "tts-failed" : "unsupported");
            return false;
        }

        const voices = await this.voicesWhenReady();
        if (requestId !== this.playId) return false;

        const info = this.inspectLanguageVoices(voices, languageCode);
        const voice = info.selectedVoice;

        if (!voice) {
            const msg = sarvamFailureMessage || tr("voice_language_missing_notice").replace("{locale}", info.locale);
            if (!options.silentIfUnavailable) {
                if (noticeEl) {
                    noticeEl.textContent = msg;
                    noticeEl.dataset.state = "warning";
                    noticeEl.hidden = false;
                }
                notify(msg, "warning");
            }
            options.onError?.("voice-unavailable");
            return false;
        }

        if (noticeEl) {
            if (sarvamFailureMessage) {
                noticeEl.textContent = tr("voice_sarvam_fallback", "Cloud voice unavailable; playing device voice instead.");
                noticeEl.dataset.state = "warning";
                noticeEl.hidden = false;
            } else if (info.isUsingCompatibleFallback) {
                noticeEl.textContent = tr("voice_using_compatible_notice")
                    .replace("{locale}", info.locale)
                    .replace("{voice}", this.formatVoiceLabel(voice));
                noticeEl.dataset.state = "warning";
                noticeEl.hidden = false;
            } else if (this.shouldShowOfflineNotice(voices, voice)) {
                noticeEl.textContent = "For a clearer voice, open this page in Microsoft Edge.";
                noticeEl.dataset.state = "ready";
                noticeEl.hidden = false;
            } else {
                noticeEl.hidden = true;
            }
        }

        this.queue = this.splitText(clean);
        this.callbacks = options;
        this.locale = voice.lang || locale;
        this.voice = voice;
        this.rate = rate;
        this.playId += 1;
        this.isPlaying = true;
        this.updatePlayState(true);
        this.speakNext(this.playId);
        return true;
    }

    speakNext(playId) {
        if (playId !== this.playId || !this.synth) return;
        const next = this.queue.shift();
        if (!next) {
            this.currentUtterance = null;
            this.isPlaying = false;
            this.updatePlayState(false);
            this.callbacks.onEnd?.();
            return;
        }
        const utterance = new SpeechSynthesisUtterance(next);
        this.currentUtterance = utterance;
        utterance.lang = this.locale;
        utterance.voice = this.voice;
        utterance.rate = this.rate;
        utterance.pitch = 1.02;
        utterance.onstart = () => {
            if (playId !== this.playId) return;
            this.isPlaying = true;
            this.updatePlayState(true);
            this.callbacks.onStart?.();
        };
        utterance.onend = () => {
            if (playId !== this.playId) return;
            this.currentUtterance = null;
            this.speakNext(playId);
        };
        utterance.onerror = event => {
            if (playId !== this.playId || event.error === "interrupted" || event.error === "canceled") return;
            this.queue = [];
            this.currentUtterance = null;
            this.isPlaying = false;
            this.updatePlayState(false);
            this.callbacks.onError?.(event.error || "speech-error");
        };
        if (this.synth.paused) this.synth.resume();
        this.synth.speak(utterance);
    }

    stop() {
        this.playId += 1;
        this.queue = [];
        this.callbacks = {};
        if (this.abortController) {
            try { this.abortController.abort(); } catch (_) {}
            this.abortController = null;
        }
        this.updateLoadingState(false);
        if (this.currentAudio) {
            const audio = this.currentAudio;
            this.currentAudio = null;
            audio.onplay = null;
            audio.onended = null;
            audio.onerror = null;
            try {
                audio.pause();
                audio.currentTime = 0;
                audio.removeAttribute("src");
            } catch (_) {}
        }
        this.revokeAudioObjectUrl();
        if (this.stopGuardTimer) {
            window.clearTimeout(this.stopGuardTimer);
            this.stopGuardTimer = null;
        }
        if (this.currentUtterance) {
            this.currentUtterance.onstart = null;
            this.currentUtterance.onend = null;
            this.currentUtterance.onerror = null;
            this.currentUtterance = null;
        }
        if (this.synth) {
            if (this.synth.paused) this.synth.resume();
            this.synth.cancel();
            this.stopGuardTimer = window.setTimeout(() => {
                this.stopGuardTimer = null;
                if (!this.isPlaying && this.synth && (this.synth.speaking || this.synth.pending)) {
                    this.synth.cancel();
                }
            }, 30);
        }
        this.isPlaying = false;
        this.updatePlayState(false);
    }

    updatePlayState(isPlaying) {
        document.querySelectorAll(".tts-btn").forEach(button => {
            button.setAttribute("aria-pressed", isPlaying ? "true" : "false");
        });
        document.querySelectorAll(".audio-stop-btn, #voice-stop-tts, #patient-voice-stop-btn, #worker-voice-stop-btn").forEach(button => {
            button.dataset.audioActive = isPlaying ? "true" : "false";
            if (button.id === "voice-stop-tts") {
                button.disabled = !isPlaying;
            }
        });
        this.stateListeners.forEach(listener => {
            try { listener(isPlaying); } catch (_) {}
        });
    }
}

window.voiceAssistant = new VoiceAssistant();

window.stopAllAudioPlayback = function stopAllAudioPlayback() {
    window.voiceAssistant?.stop();
    if (typeof window.stopVoiceAssistant === "function") {
        window.stopVoiceAssistant(true);
    }
};

window.VOICE_TEST_SAMPLES = {
    en: {
        locale: "en-IN",
        label: "English (en-IN)",
        sample: "Take your medicine after meals and drink clean boiled water.",
    },
    hi: {
        locale: "hi-IN",
        label: "हिंदी / Hindi (hi-IN)",
        sample: "अपनी दवा भोजन के बाद लें और साफ उबला हुआ पानी पिएं।",
    },
    te: {
        locale: "te-IN",
        label: "తెలుగు / Telugu (te-IN)",
        sample: "భోజనం తర్వాత మీ మందులు వేసుకోండి మరియు శుభ్రమైన మరిగించిన నీరు త్రాగండి.",
    },
    ta: {
        locale: "ta-IN",
        label: "தமிழ் / Tamil (ta-IN)",
        sample: "உணவுக்குப் பிறகு மருந்தை எடுத்துக் கொண்டு சுத்தமான கொதிக்க வைத்த நீரைக் குடிக்கவும்.",
    },
};

window.renderSarvamVoiceTestSuite = async function renderSarvamVoiceTestSuite(container, prefix = "portal") {
    if (!container || !window.voiceAssistant) return;
    const statusData = await window.voiceAssistant.fetchSarvamStatus();
    const speakersMap = statusData?.speakers_by_language || {};
    const defaultsMap = statusData?.speakers || {};

    container.replaceChildren();
    Object.entries(window.VOICE_TEST_SAMPLES).forEach(([code, meta]) => {
        const row = document.createElement("div");
        row.className = "rounded-xl border border-[var(--border)] bg-[var(--surface-soft)] p-3 space-y-2";

        const top = document.createElement("div");
        top.className = "flex flex-wrap items-center justify-between gap-2";

        const title = document.createElement("div");
        title.innerHTML = `<strong class="text-base text-[var(--text)]">${meta.label}</strong>`;
        top.appendChild(title);

        const statusBadge = document.createElement("span");
        statusBadge.id = `${prefix}-vtest-status-${code}`;
        statusBadge.className = "badge badge-neutral";
        statusBadge.textContent = statusData?.configured ? "Ready (Sarvam AI)" : "Device voice fallback";
        top.appendChild(statusBadge);
        row.appendChild(top);

        const sampleEl = document.createElement("p");
        sampleEl.className = "text-sm text-[var(--text-muted)]";
        sampleEl.textContent = meta.sample;
        row.appendChild(sampleEl);

        const controls = document.createElement("div");
        controls.className = "flex flex-col gap-2 pt-1";

        const speakerOptions = speakersMap[meta.locale] || [];
        if (speakerOptions.length) {
            const sel = document.createElement("select");
            sel.id = `${prefix}-sarvam-speaker-${code}`;
            sel.className = "form-select w-full";
            sel.setAttribute("aria-label", `${meta.label} speaker persona`);
            const saved = window.voiceAssistant.savedSarvamSpeaker(code) || defaultsMap[meta.locale] || speakerOptions[0]?.id;
            speakerOptions.forEach(item => {
                const opt = document.createElement("option");
                opt.value = item.id;
                opt.textContent = item.label;
                if (item.id === saved) opt.selected = true;
                sel.appendChild(opt);
            });
            sel.onchange = () => window.voiceAssistant.saveSarvamSpeaker(code, sel.value);
            controls.appendChild(sel);
        }

        const btnRow = document.createElement("div");
        btnRow.className = "flex flex-wrap items-center gap-2";

        const btnPlay = document.createElement("button");
        btnPlay.type = "button";
        btnPlay.id = `${prefix}-vtest-play-${code}`;
        btnPlay.className = "btn btn-outline btn-sm touch-target";
        btnPlay.innerHTML = `<i data-lucide="volume-2" class="w-4 h-4"></i> <span>Test ${meta.label.split(" ")[0]}</span>`;

        const btnStop = document.createElement("button");
        btnStop.type = "button";
        btnStop.id = `${prefix}-vtest-stop-${code}`;
        btnStop.className = "btn btn-outline btn-sm audio-stop-btn touch-target";
        btnStop.innerHTML = `<i data-lucide="square" class="w-4 h-4"></i> <span>Stop</span>`;
        btnStop.onclick = () => {
            window.stopAllAudioPlayback();
            statusBadge.className = "badge badge-neutral";
            statusBadge.textContent = "Stopped";
        };

        btnPlay.onclick = async () => {
            btnPlay.disabled = true;
            statusBadge.className = "badge badge-info";
            statusBadge.textContent = "Loading audio...";
            const selectedSpeaker = document.getElementById(`${prefix}-sarvam-speaker-${code}`)?.value || "";
            if (selectedSpeaker) window.voiceAssistant.saveSarvamSpeaker(code, selectedSpeaker);
            let endedCleanly = false;
            const ok = await window.voiceAssistant.speak(meta.sample, code, {
                rate: window.voiceAssistant.getSpeechRate(),
                speaker: selectedSpeaker || undefined,
                cacheable: false,
                onStart: () => {
                    statusBadge.className = "badge badge-success";
                    statusBadge.textContent = "Playing (audio verified)";
                },
                onEnd: () => {
                    endedCleanly = true;
                    statusBadge.className = "badge badge-success";
                    statusBadge.textContent = "Playback completed";
                },
                onError: () => {
                    statusBadge.className = "badge badge-danger";
                    statusBadge.textContent = "Playback error";
                },
            });
            btnPlay.disabled = false;
            if (!ok) {
                statusBadge.className = "badge badge-danger";
                statusBadge.textContent = "Error: audio could not play";
            } else if (!endedCleanly && window.voiceAssistant.isPlaying) {
                statusBadge.className = "badge badge-success";
                statusBadge.textContent = "Playing (audio verified)";
            }
        };

        btnRow.appendChild(btnPlay);
        btnRow.appendChild(btnStop);
        controls.appendChild(btnRow);
        row.appendChild(controls);
        container.appendChild(row);
    });
    if (window.lucide && lucide.createIcons) lucide.createIcons();
};

window.addEventListener("pagehide", () => window.voiceAssistant?.stop());
window.addEventListener("beforeunload", () => window.voiceAssistant?.stop());
document.addEventListener("visibilitychange", () => {
    if (document.hidden) window.voiceAssistant?.stop();
});

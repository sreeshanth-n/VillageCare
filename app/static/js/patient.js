/**
 * VillageCare - Patient Dashboard Logic
 * Fully integrated with REST backend, OCR, AI simplification, reminders, and profile management
 */

let currentDocId = null;
let currentPatientProfile = null;
let currentAllDocuments = [];
let currentAllReminders = [];
let currentAllGuides = [];
let activePatientView = "dashboard";
let selectedDedicatedFile = null;
let selectedLanguageChoice = "en";
let ocrReaderDocumentId = null;
let ocrReaderPreviewUrl = null;
let currentSymptomResult = null;
let recentSymptomSearch = "";
let selectedPrescriptionLanguage = "en";
let prescriptionStep = 1;
let reminderPollTimer = null;
const announcedReminderIds = new Set();
let activeFacilityOrigin = null;
let usingDeviceLocation = false;
let facilitiesInitialized = false;
let lastFacilityList = [];
let facilityLocating = false;
let lastOpenDueEvents = [];
let lastDashboardTodayReminders = [];
let selectedGuideTopic = null;
let activeGuideId = null;
let guideHubOrigin = "my-health";
let patientNavDepth = 0;

const PATIENT_VALID_VIEWS = new Set([
    "dashboard", "my-health", "get-help", "more",
    "profile", "prescriptions", "reminders",
    "appointments", "messages", "unified-record",
    "health", "guides", "voice", "language", "emergency"
]);

const PATIENT_LOGICAL_PARENTS = {
    "dashboard": "dashboard",
    "my-health": "dashboard",
    "get-help": "dashboard",
    "more": "dashboard",
    "prescriptions": "my-health",
    "reminders": "my-health",
    "unified-record": "my-health",
    "appointments": "my-health",
    "guides": "my-health",
    "messages": "get-help",
    "voice": "get-help",
    "health": "get-help",
    "emergency": "get-help",
    "profile": "more",
    "language": "more"
};

let currentPatientRoute = {
    view: "dashboard",
    topic: null,
    guideId: null,
    fromView: null
};

function parsePatientHash() {
    const raw = (window.location.hash || "").replace(/^#/, "");
    if (!raw) return { view: "dashboard", topic: null, guideId: null };
    const params = new URLSearchParams(raw);
    const view = params.get("view");
    const topic = params.get("topic") || null;
    const guideId = params.get("guide") || null;
    return {
        view: PATIENT_VALID_VIEWS.has(view) ? view : "dashboard",
        topic,
        guideId
    };
}

function buildPatientHash(view, topic = null, guideId = null) {
    const params = new URLSearchParams();
    params.set("view", view || "dashboard");
    if (view === "guides") {
        if (topic) params.set("topic", topic);
        if (guideId != null && String(guideId) !== "") params.set("guide", String(guideId));
    }
    return `#${params.toString()}`;
}

window.addEventListener("popstate", (event) => {
    patientNavDepth = Math.max(0, patientNavDepth - 1);
    const st = event?.state?.portal === "patient"
        ? event.state
        : parsePatientHash();
    switchPatientView(st.view || "dashboard", {
        topic: st.topic || null,
        guideId: st.guideId || null,
        fromView: st.fromView || null,
        fromHistory: true
    });
});

document.addEventListener("DOMContentLoaded", async () => {
    // 1. Verify authentication
    const user = getUser();
    if (!user || user.role !== "patient") {
        window.location.href = "/";
        return;
    }

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    initOcrUploadDropzoneAndViewer();

    const patientVoiceSelect = document.getElementById("patient-voice-select");
    patientVoiceSelect?.addEventListener("change", () => {
        const lang = selectedLanguageChoice || "en";
        window.voiceAssistant?.saveVoiceName(lang, patientVoiceSelect.value);
        refreshPatientVoiceSelector(lang);
    });

    const patientRateSlider = document.getElementById("patient-speech-rate");
    const formatRate = r => `${Number(Number(r).toFixed(2))}x`;
    const syncRateSlider = rate => {
        if (patientRateSlider) patientRateSlider.value = String(rate);
        const label = document.getElementById("patient-speech-rate-value");
        if (label) label.textContent = formatRate(rate);
    };
    syncRateSlider(window.voiceAssistant?.getSpeechRate?.() || 1.0);
    patientRateSlider?.addEventListener("input", () => {
        const rate = window.voiceAssistant?.setSpeechRate?.(patientRateSlider.value) || Number(patientRateSlider.value);
        syncRateSlider(rate);
    });
    window.addEventListener("speechRateChanged", (e) => {
        if (e?.detail?.rate) syncRateSlider(e.detail.rate);
    });
    window.voiceAssistant?.onVoicesChanged?.(() => {
        refreshPatientVoiceSelector(selectedLanguageChoice || "en");
    });
    window.voiceAssistant?.fetchSarvamStatus?.().then(() => {
        refreshPatientVoiceSelector(selectedLanguageChoice || "en");
    });

    // 2. Initialize Language from storage
    selectedLanguageChoice = localStorage.getItem("app_lang") || "en";
    selectedPrescriptionLanguage = selectedLanguageChoice;
    syncLanguageUI(selectedLanguageChoice);
    updatePatientViewHeaders(activePatientView);
    const startDateField = document.getElementById("rem-start-date");
    if (startDateField) {
        const localDate = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
        startDateField.value = localDate;
    }

    // 3. Load initial patient data
    await loadPatientProfileData();
    await loadPatientDashboardData();
    await loadAllPrescriptions();
    await loadAllMedicationReminders();
    await loadHealthcareEducationGuides();
    await loadTranslationLanguages();
    await pollPatientReminders();
    if (window.CareConnect?.loadPatientAssignedWorkerAndBadges) {
        await window.CareConnect.loadPatientAssignedWorkerAndBadges();
    }
    updateReminderNotificationUI();
    reminderPollTimer = window.setInterval(pollPatientReminders, 45000);

    const initialHash = parsePatientHash();
    if (initialHash.view !== "dashboard" || initialHash.topic || initialHash.guideId) {
        switchPatientView(initialHash.view, {
            topic: initialHash.topic,
            guideId: initialHash.guideId,
            fromView: PATIENT_LOGICAL_PARENTS[initialHash.view] || "dashboard",
            replace: true
        });
    } else {
        try {
            window.history.replaceState({
                portal: "patient",
                view: "dashboard",
                topic: null,
                guideId: null,
                fromView: null
            }, "", buildPatientHash("dashboard"));
        } catch (_) {}
    }

    window.addEventListener("villagecare:reconnected", async () => {
        await loadPatientDashboardData();
        await loadAllMedicationReminders();
        await loadHealthcareEducationGuides();
        await pollPatientReminders();
        if (activePatientView === "emergency") {
            await loadFacilities();
        }
    });

    // 4. Listen for languageChanged event to refresh dynamic views
    window.addEventListener("languageChanged", (e) => {
        const lang = e.detail.lang;
        selectedLanguageChoice = lang;
        syncLanguageUI(lang);
        updatePatientViewHeaders(activePatientView);
        reRenderCurrentDynamicContent();
        if (currentSymptomResult) renderSymptomResult(currentSymptomResult);
    });
});

function updatePatientReminderBell(dueCount = null) {
    const badge = document.getElementById("reminder-bell-badge");
    if (!badge) return;
    const activePending = (currentAllReminders || []).filter(r => r.status === "active" && !r.is_taken_today).length;
    const count = dueCount != null && dueCount > 0 ? dueCount : activePending;
    badge.textContent = String(count);
    badge.hidden = count <= 0;
}

function openPatientReminderBell() {
    switchPatientView("reminders");
    const panel = document.getElementById("due-reminder-center");
    if (panel && !panel.hidden) {
        panel.scrollIntoView({ behavior: "smooth", block: "start" });
    }
}

async function pollPatientReminders() {
    const list = document.getElementById("due-reminder-list");
    const panel = document.getElementById("due-reminder-center");
    if (!list || document.hidden) return;
    try {
        const events = await apiRequest("/api/reminders/due");
        const openEvents = Array.isArray(events) ? events : [];
        lastOpenDueEvents = openEvents;
        renderNextMedicineDue();
        updatePatientReminderBell(openEvents.length);
        panel.hidden = openEvents.length === 0;
        list.innerHTML = openEvents.map(event => `
            <article class="border-t border-[var(--border)] py-3" data-event-id="${event.id}">
                <p class="text-base font-bold">${escapeHtml(event.medicine_name)} ${escapeHtml(event.dosage || "")}</p>
                ${event.status === "missed" ? `<p class="text-base text-[var(--danger)]">${escapeHtml(t("reminder_missed"))}</p>` : ""}
                <div class="flex flex-wrap gap-2 mt-2">
                    <button class="btn btn-primary" onclick="actOnDose(${event.id}, 'taken')">${escapeHtml(t("reminder_taken"))}</button>
                    <button class="btn btn-outline" onclick="actOnDose(${event.id}, 'skip')">${escapeHtml(t("reminder_skip"))}</button>
                    <button class="btn btn-outline" onclick="actOnDose(${event.id}, 'snooze10')">${escapeHtml(t("reminder_snooze10"))}</button>
                    <button class="btn btn-outline" onclick="actOnDose(${event.id}, 'snooze30')">${escapeHtml(t("reminder_snooze30"))}</button>
                </div>
            </article>`).join("");
        openEvents.forEach(event => {
            if (announcedReminderIds.has(event.id)) return;
            announcedReminderIds.add(event.id);
            const message = t("reminder_next_dose").replace("{medicine}", event.medicine_name).replace("{dosage}", event.dosage || "");
            if (window.voiceAssistant && currentPatientProfile?.preferred_language) {
                window.voiceAssistant.speak(message, currentPatientProfile.preferred_language, { silentIfUnavailable: true, useBrowserOnly: true });
            }
            if (window.Notification?.permission === "granted") {
                if (window.PwaApp?.showMedicationNotification) {
                    window.PwaApp.showMedicationNotification(t("reminder_center_title"), message);
                } else {
                    new Notification(t("reminder_center_title"), { body: message });
                }
            }
        });
        if (window.lucide?.createIcons) window.lucide.createIcons();
    } catch (error) { console.error("Reminder check failed", error); }
}

async function requestReminderNotifications() {
    if (!("Notification" in window)) {
        showToast(t("reminder_notifications_unsupported", "Browser notifications are not supported on this device. In-app reminders remain active."), "warning");
        updateReminderNotificationUI();
        return;
    }
    if (Notification.permission === "granted") {
        showToast(t("reminder_notifications_already_on", "Medication browser notifications are already enabled."), "success");
        updateReminderNotificationUI();
        return;
    }
    if (!window.confirm(t("reminder_notify_prompt"))) return;
    const permission = await Notification.requestPermission();
    updateReminderNotificationUI();
    if (permission === "granted") {
        showToast(t("reminder_notifications_enabled", "Medication notifications enabled while using VillageCare."), "success");
    } else if (permission === "denied") {
        showToast(t("reminder_permission_denied"), "warning");
    }
}

function updateReminderNotificationUI() {
    const statusEls = document.querySelectorAll("[data-reminder-notif-status]");
    const supported = ("Notification" in window);
    const perm = supported ? Notification.permission : "unsupported";
    statusEls.forEach(el => {
        if (!supported) {
            el.textContent = t("reminder_notif_status_unsupported", "Not supported here — in-app bell remains active");
        } else if (perm === "granted") {
            el.textContent = t("reminder_notif_status_granted", "Notifications: Enabled");
        } else if (perm === "denied") {
            el.textContent = t("reminder_notif_status_denied", "Notifications: Blocked in browser settings");
        } else {
            el.textContent = t("reminder_notif_status_default", "Notifications: Off (click below to enable)");
        }
    });
}

async function actOnDose(eventId, action) {
    const result = await apiRequest(`/api/reminders/events/${eventId}/${action}`, { method: "POST" });
    if (result) await pollPatientReminders();
}

function setPrescriptionStep(step) {
    const next = Number(step);
    const analysis = document.getElementById("ocr-reader-analysis");
    if (next >= 2 && !ocrReaderDocumentId) {
        showToast(t("guidance_needs_review"), "warning");
        return;
    }
    if (next === 3 && analysis?.dataset.ready !== "true") {
        showToast(t("step_three_needs_review"), "warning");
        return;
    }
    prescriptionStep = next;
    document.getElementById("prescription-upload")?.classList.toggle("hidden", next !== 1);
    document.getElementById("ocr-reader-workspace")?.classList.toggle("hidden", next === 1);
    document.getElementById("prescription-chat-panel")?.classList.toggle("hidden", next !== 3);
    document.getElementById("ocr-reader-original-panel")?.classList.toggle("hidden", next === 3);
    document.getElementById("ocr-reader-review-panel")?.classList.toggle("hidden", next === 3);
    if (analysis) analysis.classList.toggle("hidden", next !== 3 || analysis.dataset.ready !== "true");
    [1, 2, 3].forEach(number => {
        document.getElementById(`prescription-step-summary-${number}`)?.classList.toggle("hidden", number === next);
        const indicator = document.querySelector(`[data-step-indicator="${number}"]`);
        indicator?.classList.toggle("current", number === next);
        if (number === next) indicator?.setAttribute("aria-current", "step");
        else indicator?.removeAttribute("aria-current");
    });
}

function toggleVisionConsent() {
    const enabled = Boolean(document.getElementById("ocr-handwriting-mode")?.checked);
    const wrapper = document.getElementById("vision-consent-wrap");
    wrapper?.classList.toggle("hidden", !enabled);
    const checkbox = document.getElementById("vision-consent");
    if (!enabled && checkbox) checkbox.checked = false;
}

function toggleMorePrescriptionLanguages() {
    document.getElementById("prescription-target-language")?.classList.toggle("hidden");
}

async function selectPrescriptionLanguage(language) {
    selectedPrescriptionLanguage = language;
    const select = document.getElementById("prescription-target-language");
    if (select) select.value = language;
    document.querySelectorAll("[data-language-chip]").forEach(button => {
        button.classList.toggle("active", button.dataset.languageChip === language);
    });
    if (ocrReaderDocumentId && document.getElementById("ocr-reader-analysis")?.dataset.ready === "true") {
        await translateCurrentPrescription();
    }
}

function renderPrescriptionMedicineCards(cards, language = selectedPrescriptionLanguage) {
    const container = document.getElementById("ocr-reader-medicines");
    if (!container) return;
    container.replaceChildren();
    if (typeof applyLanguageDirection === "function") applyLanguageDirection(container, language);
    (cards || []).forEach(medicine => {
        const card = document.createElement("article");
        card.className = "prescription-medicine-card";
        const name = document.createElement("h4");
        name.textContent = medicine.name || t("medicine_name_unclear");
        const take = document.createElement("p");
        take.textContent = medicine.take || (language === "hi" ? medicine.instructions_hi : medicine.instructions_en) || t("medicine_direction_unclear");
        const purpose = document.createElement("p");
        purpose.className = "text-base text-[var(--text-muted)]";
        purpose.textContent = medicine.purpose || (language === "hi" ? medicine.purpose_hi : medicine.purpose_en) || "";
        const caution = document.createElement("p");
        caution.className = "text-base text-[var(--text)]";
        caution.textContent = medicine.caution || (language === "hi" ? medicine.caution_hi || medicine.warnings_hi : medicine.caution_en || medicine.warnings_en) || "";
        const audioActions = document.createElement("div");
        audioActions.className = "flex flex-wrap items-center gap-2 mt-3";
        const listen = document.createElement("button");
        listen.type = "button";
        listen.className = "btn btn-outline btn-sm";
        listen.innerHTML = `<i data-lucide="volume-2" class="w-4 h-4"></i><span>${escapeHtml(t("listen"))}</span>`;
        listen.addEventListener("click", () => window.voiceAssistant?.speak(`${name.textContent}. ${take.textContent} ${purpose.textContent} ${caution.textContent}`, language));
        const stopBtn = document.createElement("button");
        stopBtn.type = "button";
        stopBtn.className = "btn btn-outline btn-sm audio-stop-btn";
        stopBtn.innerHTML = `<i data-lucide="square" class="w-4 h-4"></i><span>${escapeHtml(t("btn_stop"))}</span>`;
        stopBtn.addEventListener("click", () => window.stopAllAudioPlayback?.());
        audioActions.append(listen, stopBtn);
        card.append(name, take, purpose, caution, audioActions);
        container.appendChild(card);
    });
    if (!container.children.length) {
        const empty = document.createElement("p");
        empty.className = "text-base text-[var(--text-muted)]";
        empty.textContent = t("no_medicines_clear");
        container.appendChild(empty);
    }
    if (window.lucide && lucide.createIcons) lucide.createIcons();
}

function listenToPrescriptionSummary() {
    const text = document.getElementById("ocr-reader-summary")?.textContent || "";
    if (text) window.voiceAssistant?.speak(text, selectedPrescriptionLanguage);
}

function askSuggestedQuestion(question) {
    const input = document.getElementById("ai-chat-input");
    const form = document.getElementById("ai-chat-form");
    if (!input || !form) return;
    input.value = question;
    form.requestSubmit();
}

/**
 * Mobile Sidebar Navigation Toggle
 */
function toggleMobileSidebar(forceOpen = null) {
    if (window.VillageCareUI && typeof window.VillageCareUI.toggleSidebarDrawer === "function") {
        window.VillageCareUI.toggleSidebarDrawer(forceOpen);
        return;
    }
    const sidebar = document.getElementById("app-sidebar");
    const backdrop = document.getElementById("sidebar-backdrop");
    sidebar?.classList.toggle("sidebar-open");
    backdrop?.classList.toggle("active");
}

/**
 * Switch Patient Views without page reload
 */
function getPatientPageLabel(viewKey) {
    const names = {
        "dashboard": t("nav_home", "Home"),
        "my-health": t("nav_my_health", "My Health"),
        "get-help": t("nav_help", "Help"),
        "more": t("nav_more", "More"),
        "profile": t("nav_my_profile", "My Profile"),
        "prescriptions": t("nav_prescriptions", "My Prescriptions"),
        "appointments": t("nav_appointments", "Appointments"),
        "messages": t("nav_messages", "Messages"),
        "unified-record": t("nav_unified_record", "Medical Record"),
        "health": t("tile_feel_sick", "Symptom Information"),
        "guides": t("tile_health_guides", "Health Guides"),
        "reminders": t("nav_reminders", "Medication Reminders"),
        "voice": t("nav_voice", "VillageCare Assistant"),
        "language": t("nav_lang_accessibility", "Language & Accessibility"),
        "emergency": t("nav_emergency", "Emergency Assistance")
    };
    return names[viewKey] || t("nav_home", "Home");
}

function getEffectivePatientBackTarget() {
    if (activePatientView === "guides") {
        if (activeGuideId != null) {
            return { type: "guide-list", topic: selectedGuideTopic || "all", label: getPatientPageLabel("guides") };
        }
        if (selectedGuideTopic != null) {
            return { type: "guide-topics", label: getPatientPageLabel("guides") };
        }
        const hub = guideHubOrigin || currentPatientRoute.fromView || "my-health";
        return { type: "view", view: hub === "guides" ? "my-health" : hub, label: getPatientPageLabel(hub === "guides" ? "my-health" : hub) };
    }
    const candidate = currentPatientRoute.fromView;
    const target = (candidate && candidate !== activePatientView)
        ? candidate
        : (PATIENT_LOGICAL_PARENTS[activePatientView] || "dashboard");
    return { type: "view", view: target, label: getPatientPageLabel(target) };
}

function goBackPatientView() {
    if (patientNavDepth > 0 && window.history.state?.portal === "patient") {
        window.history.back();
        return;
    }
    const target = getEffectivePatientBackTarget();
    if (target.type === "guide-list") {
        switchPatientView("guides", { topic: target.topic || "all", guideId: null, fromView: guideHubOrigin || "my-health", replace: true });
    } else if (target.type === "guide-topics") {
        switchPatientView("guides", { topic: null, guideId: null, fromView: guideHubOrigin || "my-health", replace: true });
    } else {
        switchPatientView(target.view || "dashboard", { replace: true });
    }
}

function updatePatientViewHeaders(viewName) {
    const breadcrumb = document.getElementById("topbar-section-breadcrumb");
    const title = document.getElementById("topbar-section-title");
    const titles = {
        "dashboard": { b: t("nav_home", "Home"), t: t("nav_home", "Home") },
        "my-health": { b: t("nav_my_health", "My Health"), t: t("nav_my_health", "My Health") },
        "get-help": { b: t("nav_help", "Help"), t: t("nav_help", "Help") },
        "more": { b: t("nav_more", "More"), t: t("nav_more", "More") },
        "profile": { b: t("nav_my_profile", "My Profile"), t: t("nav_my_profile", "My Profile") },
        "prescriptions": { b: t("nav_prescriptions", "My Prescriptions"), t: t("prescription_page_title", "My Prescriptions") },
        "appointments": { b: t("nav_appointments", "Appointments"), t: t("nav_appointments", "Appointments") },
        "messages": { b: t("nav_messages", "Messages"), t: t("nav_messages", "Messages") },
        "unified-record": { b: t("nav_unified_record", "Medical Record"), t: t("nav_unified_record", "Medical Record") },
        "health": { b: t("nav_health_info", "Symptom Information"), t: t("symptom_title", "Symptom information") },
        "guides": { b: t("tile_health_guides", "Health Guides"), t: t("health_guides_title", "Health guides") },
        "reminders": { b: t("nav_reminders", "Medication Reminders"), t: t("reminder_center_title", "Medicine reminders") },
        "voice": { b: t("nav_voice", "VillageCare Assistant"), t: t("voice_title", "VillageCare Assistant") },
        "language": { b: t("nav_lang_accessibility", "Language & Accessibility"), t: t("nav_lang_accessibility", "Language & Accessibility") },
        "emergency": { b: t("nav_emergency", "Emergency Assistance"), t: t("emergency_title", "Emergency Assistance") }
    };
    if (titles[viewName] && breadcrumb && title) {
        breadcrumb.innerText = titles[viewName].b;
        title.innerText = titles[viewName].t;
    }
    const backBar = document.getElementById("patient-subview-backbar");
    const backLabel = document.getElementById("patient-subview-back-label");
    if (backBar && backLabel) {
        const isTopHub = (viewName === "dashboard" || viewName === "my-health" || viewName === "get-help" || viewName === "more");
        backBar.hidden = isTopHub;
        if (!isTopHub) {
            const target = getEffectivePatientBackTarget();
            backLabel.textContent = `${t("btn_back", "Back")} · ${target.label}`;
        }
    }
}

function switchPatientView(viewName, options = {}) {
    if (!PATIENT_VALID_VIEWS.has(viewName)) viewName = "dashboard";
    if (activePatientView && activePatientView !== viewName && typeof window.stopAllAudioPlayback === "function") {
        window.stopAllAudioPlayback();
    }

    const prevView = currentPatientRoute.view;
    const prevTopic = currentPatientRoute.topic;
    const prevGuideId = currentPatientRoute.guideId;

    const nextTopic = viewName === "guides"
        ? (options.topic !== undefined ? options.topic : null)
        : null;
    const nextGuideId = viewName === "guides"
        ? (options.guideId !== undefined ? options.guideId : null)
        : null;

    let nextFromView = options.fromView !== undefined ? options.fromView : prevView;
    if (nextFromView === viewName && viewName !== "guides") {
        nextFromView = PATIENT_LOGICAL_PARENTS[viewName] || "dashboard";
    }
    if (viewName === "guides" && options.fromView && ["dashboard", "my-health", "get-help", "more"].includes(options.fromView)) {
        guideHubOrigin = options.fromView;
    } else if (viewName === "guides" && prevView && prevView !== "guides" && ["dashboard", "my-health", "get-help", "more"].includes(prevView)) {
        guideHubOrigin = prevView;
    } else if (viewName === "guides" && !guideHubOrigin) {
        guideHubOrigin = "my-health";
    }

    const sameRoute = (prevView === viewName && String(prevTopic || "") === String(nextTopic || "") && String(prevGuideId || "") === String(nextGuideId || ""));

    activePatientView = viewName;
    selectedGuideTopic = nextTopic;
    activeGuideId = nextGuideId;
    currentPatientRoute = {
        view: viewName,
        topic: nextTopic,
        guideId: nextGuideId,
        fromView: nextFromView
    };

    if (!options.fromHistory && !sameRoute) {
        const nextHash = buildPatientHash(viewName, nextTopic, nextGuideId);
        const statePayload = {
            portal: "patient",
            view: viewName,
            topic: nextTopic,
            guideId: nextGuideId,
            fromView: nextFromView
        };
        try {
            if (options.replace) {
                window.history.replaceState(statePayload, "", nextHash);
            } else {
                window.history.pushState(statePayload, "", nextHash);
                patientNavDepth += 1;
            }
        } catch (_) {
            window.location.hash = nextHash;
        }
    }

    const views = [
        "dashboard", "my-health", "get-help", "more",
        "profile", "prescriptions", "reminders",
        "appointments", "messages", "unified-record",
        "health", "guides", "voice", "language", "emergency"
    ];

    const topNavActive = ["dashboard", "my-health", "get-help", "more"].includes(viewName)
        ? viewName
        : (["dashboard", "my-health", "get-help", "more"].includes(nextFromView)
            ? nextFromView
            : (["dashboard", "my-health", "get-help", "more"].includes(guideHubOrigin) && viewName === "guides"
                ? guideHubOrigin
                : (PATIENT_LOGICAL_PARENTS[viewName] || "dashboard")));

    views.forEach(v => {
        const link = document.getElementById(`nav-${v}`);
        if (link) {
            link.classList.toggle("active", v === topNavActive);
        }

        const section = document.getElementById(`view-${v}`);
        if (section) {
            section.classList.toggle("active-view", v === viewName);
        }
    });

    document.querySelectorAll("#patient-mobile-bottom-nav [data-bottom-view]").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.bottomView === topNavActive);
    });

    togglePatientMoreSheet(false);
    if (window.CareConnect) {
        if (viewName === "get-help") window.CareConnect.loadPatientAssignedWorkerAndBadges();
        else if (viewName === "appointments") window.CareConnect.loadPatientAppointmentsView();
        else if (viewName === "messages") window.CareConnect.loadPatientMessagesView();
        else if (viewName === "unified-record") window.CareConnect.loadPatientUnifiedRecord();
        else if (viewName === "emergency") window.CareConnect.loadPatientEmergencies();
    }

    updatePatientViewHeaders(viewName);

    if (viewName === "voice") initVoiceAssistantView();
    if (viewName === "health") loadSymptomTopics();
    if (viewName === "guides") loadHealthcareEducationGuides(nextTopic, nextGuideId);
    if (viewName === "emergency") {
        loadFirstAidGuides();
        loadFacilities();
    }

    const sidebar = document.getElementById("app-sidebar");
    if (sidebar && sidebar.classList.contains("sidebar-open")) {
        toggleMobileSidebar(false);
    }

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    window.scrollTo({ top: 0, behavior: "smooth" });
}

/**
 * Load Patient Profile Information
 */
async function loadPatientProfileData() {
    try {
        const profile = await apiRequest("/api/patient/profile");
        if (!profile) return;
        currentPatientProfile = profile;
        const name = profile.full_name || "Patient";
        const initial = name.charAt(0).toUpperCase();

        const setText = (id, value) => {
            const el = document.getElementById(id);
            if (el) el.textContent = value == null ? "" : String(value);
        };
        const setValue = (id, value) => {
            const el = document.getElementById(id);
            if (el) el.value = value == null ? "" : value;
        };
        setText("sidebar-user-name", name);
        setText("sidebar-user-avatar", initial);
        setText("topbar-patient-name", name);
        setText("topbar-avatar", initial);
        setText("dropdown-patient-name", name);
        setText("dropdown-patient-meta", `${profile.patient_code || "Patient"}${profile.village ? " • " + cleanPatientDisplayText(profile.village) : ""}`);
        setText("dash-welcome-name", name);
        setText("dash-patient-code", profile.patient_code || "—");
        setText("dash-patient-village", cleanPatientDisplayText(profile.village) || "—");
        setText("prof-avatar-letter", initial);
        setText("prof-card-name", name);
        setText("prof-card-code", profile.patient_code || "—");
        setText("prof-card-village", cleanPatientDisplayText(profile.village) || "Rural Community Member");

        setValue("prof-full-name", profile.full_name);
        setValue("prof-phone", profile.phone);
        setValue("prof-age", profile.age);
        setValue("prof-gender", profile.gender || "Male");
        setValue("prof-village", profile.village);
        setValue("prof-emergency", profile.emergency_contact);
        setValue("prof-caregiver-name", profile.caregiver_name);
        setValue("prof-caregiver-phone", profile.caregiver_phone);
        const consentEl = document.getElementById("prof-caregiver-consent");
        if (consentEl) consentEl.checked = Boolean(profile.caregiver_consent);
        const caregiverLink = document.getElementById("emergency-caregiver-link");
        if (caregiverLink) {
            caregiverLink.hidden = !profile.caregiver_phone;
            if (profile.caregiver_phone) {
                caregiverLink.href = `tel:${profile.caregiver_phone.replace(/[^+\d]/g, "")}`;
                caregiverLink.textContent = `${t("emergency_call_caregiver")}: ${profile.caregiver_name || profile.caregiver_phone}`;
            }
        }

        if (profile.preferred_language && profile.preferred_language !== currentLanguage) {
            await setLanguage(profile.preferred_language);
        } else if (profile.preferred_language) {
            selectedLanguageChoice = profile.preferred_language;
            syncLanguageUI(profile.preferred_language);
        }
    } catch (e) {
        console.error("Profile load note:", e);
    }
}

/**
 * Load Dashboard Summary Data
 */
async function loadPatientDashboardData() {
    try {
        const data = await apiRequest("/api/patient/dashboard");
        if (!data) return;
        const setText = (id, value) => {
            const el = document.getElementById(id);
            if (el) el.textContent = value == null ? "0" : String(value);
        };
        const rxCount = Number(data.total_documents || 0);
        setText("dash-total-rx", rxCount);
        setText("dash-patient-code", data.patient_code || (currentPatientProfile && currentPatientProfile.patient_code) || "—");
        setText("dash-patient-village", cleanPatientDisplayText(currentPatientProfile && currentPatientProfile.village) || "—");
        setText("sidebar-rx-count", rxCount);
        const rxBadge = document.getElementById("sidebar-rx-count");
        if (rxBadge) rxBadge.hidden = rxCount <= 0;
        const dashRxBadge = document.getElementById("dash-total-rx");
        if (dashRxBadge) dashRxBadge.hidden = rxCount <= 0;
        renderDashboardRemindersPreview(data.today_reminders || []);
        renderDashboardDocumentsPreview(data.recent_documents || []);
        loadPatientRecommendations();
        if (data.recent_documents && data.recent_documents.length > 0 && !currentDocId) {
            currentDocId = data.recent_documents[0].id;
        }
    } catch (e) {
        console.error("Dashboard overview note:", e);
    }
}

function togglePatientMoreSheet(open) {
    const sheet = document.getElementById("patient-mobile-more-sheet");
    if (!sheet) return;
    sheet.classList.toggle("active", Boolean(open));
    if (open && window.lucide?.createIcons) window.lucide.createIcons();
}

function cleanPatientDisplayText(value) {
    return String(value ?? "")
        .replace(/^\s*(?:Question|प्रश्न)\s*:\s*/i, "")
        .replace(/\bvillage\s+Village\s+Health\b/gi, "Village Health")
        .trim();
}

function speakPatientHomepageWelcome() {
    const nameEl = document.getElementById("dash-welcome-name");
    const name = nameEl ? nameEl.textContent.trim() : "";
    const greeting = t("patient_home_greeting", "Hello");
    const question = t("home_how_can_help", "How can we help you today?");
    const speech = name ? `${greeting}, ${name}. ${question}` : `${greeting}. ${question}`;
    speakText(speech, currentLanguage || "en");
}

function renderNextMedicineDue() {
    const box = document.getElementById("next-medicine-content");
    if (!box) return;

    const liveDue = Array.isArray(lastOpenDueEvents) && lastOpenDueEvents.length > 0 ? lastOpenDueEvents[0] : null;
    const activeUpcoming = (lastDashboardTodayReminders || []).find(r => r.status === "active" && !r.is_taken_today)
        || (currentAllReminders || []).find(r => r.status === "active" && !r.is_taken_today);

    if (!liveDue && !activeUpcoming) {
        box.innerHTML = `<p class="text-base text-[var(--text-muted)]">${escapeHtml(t("no_medicine_due_now", "No medicine is due right now."))}</p>`;
        return;
    }

    if (liveDue) {
        const schedule = (currentAllReminders || []).find(r => Number(r.id) === Number(liveDue.schedule_id));
        const timeText = schedule?.reminder_time || t("reminder_due_now", "Due now");
        const medLine = `${liveDue.medicine_name}${liveDue.dosage ? ` (${liveDue.dosage})` : ""}`;
        const speech = `${medLine}. ${timeText}. ${liveDue.timing || ""}`.trim();
        box.innerHTML = `
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div class="space-y-1">
                    <p class="text-xl font-bold text-[var(--text)]">${escapeHtml(medLine)}</p>
                    <p class="text-base text-[var(--text-muted)]">${escapeHtml(timeText)}${liveDue.timing ? ` · ${escapeHtml(liveDue.timing)}` : ""}</p>
                </div>
                <div class="flex flex-wrap gap-2">
                    <button type="button" class="btn med-action-taken" onclick="actOnDose(${liveDue.id}, 'taken')"><i data-lucide="check" class="w-4 h-4"></i><span>${escapeHtml(t("reminder_i_took_it", "I took it"))}</span></button>
                    <button type="button" class="btn btn-outline next-med-listen" data-speech-text="${escapeHtml(speech)}"><i data-lucide="volume-2" class="w-4 h-4"></i><span>${escapeHtml(t("listen", "Listen"))}</span></button>
                    <button type="button" class="btn btn-outline audio-stop-btn" onclick="stopAllAudioPlayback()"><i data-lucide="square" class="w-4 h-4"></i><span>${escapeHtml(t("btn_stop", "Stop"))}</span></button>
                </div>
            </div>
        `;
    } else {
        const medLine = `${activeUpcoming.medicine_name}${activeUpcoming.dosage ? ` (${activeUpcoming.dosage})` : ""}`;
        const timeText = activeUpcoming.reminder_time || "08:00 AM";
        const speech = `${medLine}. ${timeText}. ${activeUpcoming.timing || ""}`.trim();
        box.innerHTML = `
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div class="space-y-1">
                    <p class="text-xl font-bold text-[var(--text)]">${escapeHtml(medLine)}</p>
                    <p class="text-base text-[var(--text-muted)]">${escapeHtml(timeText)}${activeUpcoming.timing ? ` · ${escapeHtml(activeUpcoming.timing)}` : ""}</p>
                </div>
                <div class="flex flex-wrap gap-2">
                    <button type="button" class="btn med-action-taken" onclick="toggleReminderTaken(${activeUpcoming.id})"><i data-lucide="check" class="w-4 h-4"></i><span>${escapeHtml(t("reminder_i_took_it", "I took it"))}</span></button>
                    <button type="button" class="btn btn-outline next-med-listen" data-speech-text="${escapeHtml(speech)}"><i data-lucide="volume-2" class="w-4 h-4"></i><span>${escapeHtml(t("listen", "Listen"))}</span></button>
                    <button type="button" class="btn btn-outline audio-stop-btn" onclick="stopAllAudioPlayback()"><i data-lucide="square" class="w-4 h-4"></i><span>${escapeHtml(t("btn_stop", "Stop"))}</span></button>
                </div>
            </div>
        `;
    }
    box.querySelector(".next-med-listen")?.addEventListener("click", (ev) => {
        speakText(ev.currentTarget.dataset.speechText || "", currentLanguage || "en");
    });
    if (window.lucide?.createIcons) window.lucide.createIcons();
}

/**
 * Render Today's Medication Reminders on Dashboard
 */
function renderDashboardRemindersPreview(reminders) {
    lastDashboardTodayReminders = Array.isArray(reminders) ? reminders : [];
    renderNextMedicineDue();
    const container = document.getElementById("dash-reminders-preview-list");
    if (!container) return;

    if (!reminders || reminders.length === 0) {
        container.innerHTML = `
            <div class="empty-state py-6">
                <i data-lucide="clock" class="w-3.5 h-3.5 text-[var(--text-muted)]"></i>
                <p class="text-base text-[var(--text-muted)]" data-i18n="no_reminders_today">No active medication reminders for today.</p>
            </div>
        `;
        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
        return;
    }

    container.innerHTML = reminders.slice(0, 4).map(r => `
        <div class="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] flex items-center justify-between hover:border-[var(--primary)] transition">
            <div class="flex items-center gap-3">
                <div class="w-9 h-9 rounded-lg bg-[var(--primary-tint)] text-[var(--primary)] flex items-center justify-center font-bold">
                    <i data-lucide="file-text" class="w-4 h-4 text-[var(--primary)]"></i>
                </div>
                <div>
                    <h5 class="text-base font-bold text-[var(--text)]">${escapeHtml(r.medicine_name)} <span class="font-normal text-[var(--text-muted)]">(${escapeHtml(r.dosage)})</span></h5>
                    <p class="text-base text-[var(--text-muted)] mt-0.5">${escapeHtml(r.timing || 'After meals')} • ${escapeHtml(r.reminder_time || '08:00 AM')}</p>
                </div>
            </div>
            <div>
                <button onclick="toggleMedicineReminderTaken(${r.id})" class="btn ${r.is_taken_today ? 'btn-subtle' : 'btn-outline'} btn-sm">
                    <span>${r.is_taken_today ? 'Taken Today <i data-lucide="check-circle" class="w-3.5 h-3.5 text-[var(--secondary)]"></i>' : 'Mark Taken'}</span>
                </button>
            </div>
        </div>
    `).join("");

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

/**
 * Render Recent Documents Preview on Dashboard
 */
function renderDashboardDocumentsPreview(docs) {
    const container = document.getElementById("dash-recent-docs-list");
    if (!container) return;

    if (!docs || docs.length === 0) {
        container.innerHTML = `
            <div class="empty-state py-6">
                <i data-lucide="file-text" class="w-4 h-4 text-[var(--primary)]"></i>
                <p class="text-base text-[var(--text-muted)]" data-i18n="no_prescriptions_found">No prescriptions uploaded yet.</p>
            </div>
        `;
        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
        return;
    }

    container.innerHTML = docs.slice(0, 4).map(d => `
        <div onclick="openPrescriptionFromDashboard(${d.id})" class="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] hover:bg-[var(--surface-soft)] hover:border-[var(--primary)] cursor-pointer clickable-card flex items-center justify-between">
            <div class="flex items-center gap-3">
                <div class="w-9 h-9 rounded-lg bg-[var(--primary-tint)] text-[var(--primary)] flex items-center justify-center">
                    <i data-lucide="file-text" class="w-4 h-4 text-[var(--primary)]"></i>
                </div>
                <div>
                    <h5 class="text-base font-bold text-[var(--text)] line-clamp-1">${escapeHtml(d.title || d.file_name)}</h5>
                    <p class="text-base text-[var(--text-muted)] mt-0.5">${d.created_at}</p>
                </div>
            </div>
            <span class="record-status ${d.status === 'processed' ? 'status-done' : (d.status === 'failed' ? 'status-failed' : 'status-uploaded')}">
                ${d.status === 'processed' ? t("status_processed") : (d.status === 'failed' ? t("ocr_reading_failed") : t("status_uploaded"))}
            </span>
        </div>
    `).join("");

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

/**
 * Select Document and Load into Prescription Studio
 */
async function selectDocumentForInspection(docId) {
    try {
        currentDocId = docId;
        const doc = await apiRequest(`/api/documents/${docId}`);
        if (!doc) return;

        document.getElementById("current-doc-title").innerText = `Prescription: ${doc.title}`;
        document.getElementById("current-doc-status").innerText = `Status: ${doc.status.toUpperCase()}`;

        // Set Image Preview
        const previewImg = document.getElementById("prescription-preview-img");
        if (previewImg) {
            try {
                const blob = await fetchProtectedDocumentBlob(docId);
                const nextUrl = URL.createObjectURL(blob);
                if (previewImg.dataset.objectUrl) URL.revokeObjectURL(previewImg.dataset.objectUrl);
                previewImg.dataset.objectUrl = nextUrl;
                previewImg.src = nextUrl;
            } catch (fileError) {
                previewImg.removeAttribute("src");
                showToast(fileError.message, "error");
            }
        }

        // Set OCR text & Accuracy
        const ocrEditor = document.getElementById("ocr-text-editor");
        const ocrBadge = document.getElementById("ocr-confidence-badge");

        if (doc.ocr_result) {
            ocrEditor.value = doc.ocr_result.corrected_text || doc.ocr_result.raw_text;
            const clear = (Number(doc.ocr_result.confidence_score) || 0) >= 0.75 && !doc.ocr_result.is_unclear && !(doc.ocr_result.structured_result?.unreadable?.length);
            ocrBadge.innerText = t(clear ? "ocr_clear" : "ocr_check_carefully");
            ocrBadge.className = `ocr-confidence-text ${clear ? "is-clear" : "is-unavailable"}`;
        } else {
            ocrEditor.value = t("ocr_reading_started");
            await runOCRForCurrentDocument();
        }

        // Load AI Result if available
        if (doc.ai_result) {
            renderAIResults(doc.ai_result);
        } else {
            // Clear or trigger automatic simplification
            renderEmptyAIState();
        }

        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    } catch (e) {
        console.error("Select document error:", e);
    }
}

/**
 * Trigger OCR Extraction
 */
async function runOCRForCurrentDocument() {
    if (!currentDocId) return;
    try {
        const res = await apiRequest(`/api/ocr/process/${currentDocId}`, { method: "POST" });
        if (res) {
            document.getElementById("ocr-text-editor").value = res.corrected_text || res.raw_text;
            const clear = (Number(res.confidence_score) || 0) >= 0.75 && !res.is_unclear;
            const ocrBadge = document.getElementById("ocr-confidence-badge");
            ocrBadge.innerText = t(clear ? "ocr_clear" : "ocr_check_carefully");
            ocrBadge.className = `ocr-confidence-text ${clear ? "is-clear" : "is-unavailable"}`;
            showToast(t("ocr_reading_done"), "success");
        }
    } catch (e) {
        // Handled in apiRequest
    }
}

/**
 * Save OCR Text Correction
 */
async function saveOCRCorrection() {
    if (!currentDocId) return;
    const text = document.getElementById("ocr-text-editor").value.trim();
    if (!text) {
        showToast("Text cannot be empty.", "warning");
        return;
    }

    try {
        const res = await apiRequest(`/api/ocr/correct/${currentDocId}`, {
            method: "PUT",
            body: JSON.stringify({ corrected_text: text })
        });
        if (res) {
            showToast("Reviewed transcript saved. This is not clinical verification.", "success");
            return true;
        }
        return false;
    } catch (e) {
        return false;
    }
}

/**
 * Trigger AI Prescription Simplification
 */
async function triggerAISimplification() {
    if (!currentDocId) {
        showToast("Please select or upload a prescription first.", "warning");
        return;
    }

    const btn = document.getElementById("ai-process-btn");
    const originalText = btn.innerHTML;
    btn.innerHTML = `<i data-lucide="loader-2" class="w-4 h-4 animate-spin text-[var(--primary)]"></i> <span>Analyzing Medicines...</span>`;
    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }

    const currentText = document.getElementById("ocr-text-editor").value.trim();

    try {
        if (!currentText) {
            showToast("Review the extracted text before requesting an explanation.", "warning");
            return;
        }
        const saved = await saveOCRCorrection();
        if (!saved) return;
        const res = await apiRequest(`/api/ai/process/${currentDocId}`, {
            method: "POST",
            body: JSON.stringify({ text: currentText })
        });

        if (res) {
            renderAIResults(res);
            showToast("AI medical simplification completed!", "success");
            await loadPatientDashboardData();
        }
    } catch (e) {
        // Handled
    } finally {
        btn.innerHTML = originalText;
        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    }
}

/**
 * Render AI Results
 */
function renderAIResults(ai) {
    const medsContainer = document.getElementById("identified-medicines-container");
    const enContainer = document.getElementById("simplified-en-text");
    const hiContainer = document.getElementById("simplified-hi-text");

    if (medsContainer && ai.identified_medicines) {
        medsContainer.innerHTML = ai.identified_medicines.map(m => `
            <div class="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] shadow-xs">
                <div class="flex items-center justify-between mb-1.5">
                    <span class="text-base font-extrabold text-[var(--text)]">${m.name}</span>
                    <span class="text-base px-2 py-0.5 rounded-lg bg-[var(--primary-tint)] text-[var(--primary)] font-bold">${m.dosage}</span>
                </div>
                <p class="text-base text-[var(--text)]"><strong>Timing:</strong> ${m.timing || 'After food'} (${m.frequency})</p>
                <p class="text-base text-[var(--primary)] mt-1 hindi-text font-medium">${m.instructions_hi || ''}</p>
            </div>
        `).join("") + `<button type="button" class="btn btn-primary mt-3" onclick="createRemindersFromCurrentDoc()">${escapeHtml(t("reminder_from_prescription"))}</button>`;
    }

    if (enContainer) {
        enContainer.innerText = ai.simplified_english || "Detailed medical guidance prepared.";
    }

    if (hiContainer) {
        hiContainer.innerText = ai.simplified_hindi || "विस्तृत चिकित्सीय निर्देश उपलब्ध हैं।";
    }

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

function renderEmptyAIState() {
    const medsContainer = document.getElementById("identified-medicines-container");
    if (medsContainer) {
        medsContainer.innerHTML = `
            <div class="col-span-full p-4 text-center text-base text-[var(--text-muted)] italic bg-[var(--surface-soft)] rounded-lg border border-[var(--border)]">
                Click "Simplify with AI" to identify medicines, amounts, and generate plain instructions.
            </div>
        `;
    }
    const enContainer = document.getElementById("simplified-en-text");
    const hiContainer = document.getElementById("simplified-hi-text");
    if (enContainer) enContainer.innerText = "Medical instructions in plain English will appear after AI processing.";
    if (hiContainer) hiContainer.innerText = "सरल हिंदी निर्देश AI विश्लेषण के बाद यहाँ दिखाई देंगे।";
}

/**
 * 1-Click Create Medication Reminders from Document
 */
async function createRemindersFromCurrentDoc() {
    if (!currentDocId) return;
    try {
        const preview = await apiRequest(`/api/reminders/from-document/${currentDocId}`);
        if (!preview?.medicines?.length) {
            showToast(t("reminder_no_reviewed_medicines"), "warning");
            return;
        }
        const choices = [];
        const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
        for (const medicine of preview.medicines) {
            if (!window.confirm(t("reminder_confirm_medicine").replace("{name}", medicine.name).replace("{dosage}", medicine.dosage))) continue;
            const reminder_time = window.prompt(t("reminder_prompt_times"), medicine.suggested_reminder_time || "");
            if (!reminder_time) continue;
            const timing = window.prompt(t("reminder_prompt_food"), medicine.timing || t("reminder_as_prescribed"));
            if (!timing) continue;
            const start_date = window.prompt(t("reminder_prompt_start"), today);
            if (!start_date) continue;
            const duration_days = Number(window.prompt(t("reminder_prompt_duration"), ""));
            if (!Number.isInteger(duration_days) || duration_days < 1) continue;
            choices.push({ medicine_index: medicine.medicine_index, reminder_time, timing, start_date, duration_days });
        }
        if (!choices.length) return;
        const res = await apiRequest(`/api/reminders/from-document/${currentDocId}`, {
            method: "POST", body: JSON.stringify({ choices })
        });
        if (res) {
            showToast(res.message, "success");
            await loadPatientDashboardData();
            await loadAllMedicationReminders();
        }
    } catch (e) {
        // Handled
    }
}

/**
 * Toggle Medicine Taken Today
 */
async function toggleMedicineReminderTaken(reminderId) {
    try {
        const res = await apiRequest(`/api/reminders/${reminderId}/toggle-taken`, { method: "PUT" });
        if (res) {
            showToast(`Marked ${res.medicine_name} as ${res.is_taken_today ? 'taken' : 'pending'}`, "success");
            await loadPatientDashboardData();
            await loadAllMedicationReminders();
        }
    } catch (e) {
        // Handled
    }
}

/**
 * Load All Prescriptions into View 3
 */
async function loadAllPrescriptions() {
    const container = (document.getElementById("patient-prescriptions-grid") || document.getElementById("full-prescriptions-grid"));
    if (!container) return;

    try {
        const selectedType = document.getElementById("patient-document-type-filter")?.value || "";
        const docs = await apiRequest(`/api/documents${selectedType ? `?document_type=${encodeURIComponent(selectedType)}` : ""}`);
        if (docs) {
            currentAllDocuments = docs;
            populateAIAssistantDropdown(docs);
            const count = document.getElementById("prescription-record-count");
            if (count) count.textContent = `${docs.length} saved record${docs.length === 1 ? "" : "s"}`;

            if (docs.length === 0) {
                container.innerHTML = `
                    <div class="col-span-full empty-state hospital-card">
                        <div class="empty-state-icon">
                            <i data-lucide="file-text" class="w-4 h-4 text-[var(--primary)]"></i>
                        </div>
                        <h4 class="empty-state-title" data-i18n="no_prescriptions_found">No prescriptions uploaded yet</h4>
                        <p class="empty-state-text">Upload your prescription photo or take a camera snap to store your records.</p>
                        <button onclick="switchPatientView('prescriptions')" class="btn btn-primary touch-target">Upload Prescription</button>
                    </div>
                `;
                if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
                return;
            }

            container.innerHTML = docs.map(d => `
                <article class="hospital-card p-4 flex flex-col justify-between hover:border-[var(--primary)] transition">
                    <div>
                        <div class="flex items-center justify-between mb-2">
                            <span class="record-status ${d.status === 'processed' ? 'status-done' : (d.status === 'failed' ? 'status-failed' : 'status-uploaded')}">
                                ${escapeHtml(d.status === 'processed' ? t("status_processed") : (d.status === 'failed' ? t("ocr_reading_failed") : t("status_uploaded")))}
                            </span>
                            <span class="text-base text-[var(--text-muted)]">${escapeHtml(d.created_at)}</span>
                        </div>
                        <h4 class="text-base font-bold text-[var(--text)] line-clamp-1">${escapeHtml(d.title || d.file_name)}</h4>
                        <p class="text-base font-semibold text-[var(--primary)]">${escapeHtml(documentTypeLabel(d.document_type))}</p>
                        <p class="text-base text-[var(--text-muted)] mt-1 flex items-center gap-1.5">
                            <i data-lucide="file-text" class="w-4 h-4 text-[var(--primary)]"></i>
                            <span>${escapeHtml(d.file_name)}</span>
                        </p>
                    </div>
                    <div class="pt-4 border-t border-[var(--border)] mt-4 flex items-center justify-between">
                        <button onclick="renderPrescriptionClinicalSheet(${d.id})" class="btn btn-primary btn-sm">
                            <i data-lucide="eye" class="w-4 h-4"></i>
                            <span>${escapeHtml(t("btn_view_details"))}</span>
                        </button>
                        <button onclick="deletePatientDoc(${d.id})" class="btn btn-outline btn-sm touch-target text-[var(--danger)] hover:bg-[var(--warn-bg)]" title="Delete">
                            <i data-lucide="trash-2" class="w-3.5 h-3.5 text-[var(--danger)]"></i>
                            <span>${escapeHtml(t("btn_delete"))}</span>
                        </button>
                    </div>
                </article>
            `).join("");

            if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
        }
    } catch (e) {
        console.error("Prescriptions list error:", e);
    }
}

async function inspectDocFromGrid(docId) {
    try {
        const doc = await apiRequest(`/api/documents/${docId}`);
        if (doc) {
            renderPrescriptionSimpleTablets(doc);
            const panel = document.getElementById("prescription-detail-panel");
            if (panel) panel.scrollIntoView({ behavior: "smooth" });
        }
    } catch(e) {}
}

async function deletePatientDoc(docId) {
    if (!confirm("Are you sure you want to delete this prescription?")) return;
    try {
        const res = await apiRequest(`/api/documents/${docId}`, { method: "DELETE" });
        if (res) {
            showToast("Document deleted successfully.", "success");
            if (Number(docId) === Number(ocrReaderDocumentId) || Number(docId) === Number(currentDocId)) {
                ocrReaderDocumentId = null;
                currentDocId = null;
                const analysis = document.getElementById("ocr-reader-analysis");
                if (analysis) {
                    analysis.dataset.ready = "false";
                    analysis.classList.add("hidden");
                }
                setPrescriptionStep(1);
            }
            await loadPatientDashboardData();
            await loadAllPrescriptions();
        }
    } catch (e) {
        // Handled
    }
}

/**
 * Populate AI Assistant Document Dropdown in View 5
 */
function populateAIAssistantDropdown(docs) {
    const select = document.getElementById("ai-assistant-doc-select");
    if (!select) return;

    if (!docs || docs.length === 0) {
        select.innerHTML = `<option value="">No prescriptions available</option>`;
        return;
    }

    select.innerHTML = docs.map(d => `
        <option value="${d.id}" ${currentDocId === d.id ? 'selected' : ''}>${escapeHtml(d.title || d.file_name)} (${escapeHtml(d.created_at)})</option>
    `).join("");
}

async function onAIAssistantDocSelect(e) {
    const docId = parseInt(e.target.value, 10);
    currentDocId = Number.isFinite(docId) ? docId : null;
    if (currentDocId) {
        appendPrescriptionChatMessage("assistant", "Prescription selected. Ask about the medicine names or the dose and timing recorded in its reviewed text.");
    }
}

async function runAIAssistantAnalysis() {
    const text = document.getElementById("ai-assistant-text-input").value.trim();
    if (!text) {
        showToast("Please enter or select prescription text first.", "warning");
        return;
    }

    try {
        const res = await apiRequest("/api/ai/quick-simplify", {
            method: "POST",
            body: JSON.stringify({ text })
        });
        if (res) {
            renderAIAssistantViewResults(res);
            showToast("AI medical analysis completed!", "success");
        }
    } catch (e) {
        // Handled
    }
}

function renderAIAssistantViewResults(ai) {
    const container = document.getElementById("ai-assistant-results-container");
    if (!container) return;

    container.innerHTML = `
        <div class="hospital-card p-6 space-y-6">
            <h4 class="text-base font-bold text-[var(--text)] uppercase tracking-wider flex items-center gap-2">
                <i data-lucide="file-text" class="w-4 h-4 text-[var(--primary)]"></i>
                <span>Identified Medical Regimen</span>
            </h4>

            <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                ${(ai.identified_medicines || []).map(m => `
                    <div class="p-3.5 rounded-lg border border-[var(--border)] bg-[var(--surface-soft)]">
                        <div class="flex items-center justify-between mb-1.5">
                            <span class="text-base font-bold text-[var(--text)]">${escapeHtml(m.name)}</span>
                            <span class="badge badge-info">${escapeHtml(m.dosage)}</span>
                        </div>
                        <p class="text-base text-[var(--text)]"><strong>When:</strong> ${escapeHtml(m.timing)} (${escapeHtml(m.frequency)})</p>
                        <p class="text-base text-[var(--primary)] mt-1 hindi-text font-medium">${escapeHtml(m.instructions_hi || '')}</p>
                    </div>
                `).join("")}
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
                <div class="p-4 rounded-lg bg-[var(--surface-soft)] border border-[var(--border)]">
                    <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
                        <span class="text-base font-bold text-[var(--primary)]">English Directions</span>
                        <div class="flex flex-wrap items-center gap-2">
                            <button type="button" onclick="speakText('${encodeURIComponent(ai.simplified_english)}', 'en')" class="btn btn-outline btn-sm">
                                <i data-lucide="volume-2" class="w-4 h-4"></i> <span>${escapeHtml(t("listen"))}</span>
                            </button>
                            <button type="button" onclick="stopAllAudioPlayback()" class="btn btn-outline btn-sm audio-stop-btn">
                                <i data-lucide="square" class="w-4 h-4"></i> <span>${escapeHtml(t("btn_stop"))}</span>
                            </button>
                        </div>
                    </div>
                    <p class="text-base text-[var(--text)] whitespace-pre-line leading-relaxed">${escapeHtml(ai.simplified_english)}</p>
                </div>

                <div class="p-4 rounded-lg bg-[var(--surface-soft)] border border-[var(--border)]">
                    <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
                        <span class="text-base font-bold text-[var(--secondary)]">सरल हिंदी निर्देश</span>
                        <div class="flex flex-wrap items-center gap-2">
                            <button type="button" onclick="speakText('${encodeURIComponent(ai.simplified_hindi)}', 'hi')" class="btn btn-outline btn-sm">
                                <i data-lucide="volume-2" class="w-4 h-4"></i> <span>हिंदी में सुनें</span>
                            </button>
                            <button type="button" onclick="stopAllAudioPlayback()" class="btn btn-outline btn-sm audio-stop-btn">
                                <i data-lucide="square" class="w-4 h-4"></i> <span>${escapeHtml(t("btn_stop"))}</span>
                            </button>
                        </div>
                    </div>
                    <p class="text-base text-[var(--text)] whitespace-pre-line leading-relaxed hindi-text">${escapeHtml(ai.simplified_hindi)}</p>
                </div>
            </div>
        </div>
    `;
    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

/**
 * Load All Medication Reminders into View 6
 */
function hasScheduleTimingConflict(reminder) {
    const freq = String(reminder?.frequency || "").toLowerCase();
    const timing = String(reminder?.timing || "").toLowerCase();
    const rawTime = String(reminder?.reminder_time || "").trim();
    if (!rawTime) return false;
    const slots = rawTime.split(",").map(s => s.trim()).filter(Boolean);
    const hasAm = slots.some(s => /\bam\b/i.test(s) || /\b(?:0?[5-9]|1[01])\s*:\s*\d{2}\b/.test(s) && !/\bpm\b/i.test(s));
    const hasPm = slots.some(s => /\bpm\b/i.test(s) || /\b(?:1[7-9]|2[0-3])\s*:\s*\d{2}\b/.test(s));

    if (/bedtime|night|hs\b/.test(freq) || /bedtime|night|hs\b/.test(timing)) {
        return slots.length !== 1 || hasAm || !hasPm;
    }
    if (/once daily|\bod\b|one time/.test(freq)) {
        return slots.length > 1;
    }
    if (/twice daily|\bbd\b|\bbid\b|two times/.test(freq)) {
        return slots.length !== 2;
    }
    if (/three times|\btds\b|\btid\b/.test(freq)) {
        return slots.length !== 3;
    }
    return false;
}

async function loadAllMedicationReminders() {
    const container = document.getElementById("full-reminders-list-container");
    const pastSection = document.getElementById("past-medicines-section");
    const pastList = document.getElementById("past-medicines-list-container");
    if (!container) return;

    try {
        const reminders = await apiRequest("/api/reminders");
        if (reminders) {
            currentAllReminders = reminders;
            updatePatientReminderBell();
            renderNextMedicineDue();

            const pastStatuses = new Set(["discontinued", "stopped", "completed"]);
            const activeReminders = reminders.filter(r => !pastStatuses.has(String(r.status || "").toLowerCase()));
            const pastReminders = reminders.filter(r => pastStatuses.has(String(r.status || "").toLowerCase()));

            if (activeReminders.length === 0) {
                container.innerHTML = `
                    <div class="empty-state hospital-card"><i data-lucide="clock" class="w-5 h-5"></i><p class="text-base" data-i18n="reminder_empty">${escapeHtml(t("reminder_empty", "No active reminders right now."))}</p></div>
                `;
            } else {
                container.innerHTML = activeReminders.map(r => {
                    const conflict = hasScheduleTimingConflict(r);
                    return `
                    <article class="hospital-card border border-[var(--border)]">
                        <div class="flex flex-wrap items-center justify-between gap-3">
                            <div class="space-y-1">
                                <div class="flex items-center gap-2 flex-wrap">
                                    <h3 class="text-lg font-bold text-[var(--text)]">${escapeHtml(r.medicine_name)}</h3>
                                    <span class="badge">${escapeHtml(t(`reminder_status_${r.status}`) || r.status)}</span>
                                </div>
                                <p class="text-base text-[var(--text)]">${escapeHtml(r.dosage)} · ${escapeHtml(r.frequency)}</p>
                                <p class="text-base text-[var(--text-muted)]">${escapeHtml(r.reminder_time || "")}</p>
                                ${conflict ? `<p class="text-base font-semibold text-[var(--warn-text)] bg-[var(--warn-bg)] px-2.5 py-1 rounded-lg inline-block mt-1">${escapeHtml(t("reminder_check_times", "Please check these times."))}</p>` : ""}
                            </div>
                            <div class="flex flex-wrap gap-2">
                                <button type="button" class="btn ${r.is_taken_today ? "btn-primary" : "btn-outline"} btn-sm" onclick="toggleReminderTaken(${r.id})">
                                    ${escapeHtml(r.is_taken_today ? t("reminder_taken", "Taken") : t("reminder_i_took_it", "I took it"))}
                                </button>
                                <button type="button" class="btn btn-outline btn-sm" onclick="editMedicationReminder(${r.id})">${escapeHtml(t("reminder_edit", "Edit"))}</button>
                                <button type="button" class="btn btn-danger-outline btn-sm" onclick="deleteMedicationReminder(${r.id})">${escapeHtml(t("btn_delete", "Delete"))}</button>
                            </div>
                        </div>
                    </article>`;
                }).join("");
            }

            if (pastSection && pastList) {
                pastSection.hidden = pastReminders.length === 0;
                pastList.innerHTML = pastReminders.map(r => {
                    const conflict = hasScheduleTimingConflict(r);
                    return `
                    <article class="hospital-card border border-[var(--border)]">
                        <div class="flex flex-wrap items-center justify-between gap-3">
                            <div class="space-y-1">
                                <div class="flex items-center gap-2 flex-wrap">
                                    <h4 class="text-lg font-bold text-[var(--text)]">${escapeHtml(r.medicine_name)}</h4>
                                    <span class="badge">${escapeHtml(t(`reminder_status_${r.status}`) || r.status)}</span>
                                </div>
                                <p class="text-base text-[var(--text)]">${escapeHtml(r.dosage)} · ${escapeHtml(r.frequency)}</p>
                                <p class="text-base text-[var(--text-muted)]">${escapeHtml(r.reminder_time || "")}</p>
                                ${conflict ? `<p class="text-base font-semibold text-[var(--warn-text)] bg-[var(--warn-bg)] px-2.5 py-1 rounded-lg inline-block mt-1">${escapeHtml(t("reminder_check_times", "Please check these times."))}</p>` : ""}
                            </div>
                            <div class="flex flex-wrap gap-2">
                                <button type="button" class="btn btn-outline btn-sm" onclick="editMedicationReminder(${r.id})">${escapeHtml(t("reminder_edit", "Edit"))}</button>
                                <button type="button" class="btn btn-danger-outline btn-sm" onclick="deleteMedicationReminder(${r.id})">${escapeHtml(t("btn_delete", "Delete"))}</button>
                            </div>
                        </div>
                    </article>`;
                }).join("");
            }
            if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
        }
        await loadCaregiverAlertsAndCapabilities();
    } catch (e) {
        console.error("Reminders list error:", e);
    }
}

async function loadCaregiverAlertsAndCapabilities() {
    const section = document.getElementById("caregiver-alerts-section");
    const listEl = document.getElementById("caregiver-alerts-list");
    const capEl = document.getElementById("reminder-capabilities-note");
    if (!section || !listEl) return;
    try {
        const [alerts, caps] = await Promise.all([
            apiRequest("/api/reminders/caregiver-alerts").catch(() => []),
            apiRequest("/api/reminders/notification-capabilities").catch(() => null),
        ]);
        const alertRows = Array.isArray(alerts) ? alerts : [];
        const hasLimitations = caps && caps.limitations && (caps.limitations.closed_app_web_push || caps.limitations.sms_delivery);
        section.hidden = alertRows.length === 0 && !hasLimitations;
        if (alertRows.length > 0) {
            listEl.innerHTML = alertRows.map(a => `
                <div class="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] flex flex-wrap items-center justify-between gap-2">
                    <div class="space-y-0.5">
                        <p class="text-base font-semibold text-[var(--text)]">${escapeHtml(a.message || "")}</p>
                        <p class="text-base text-[var(--text-muted)]">${escapeHtml(a.channel || "in_app")}${a.acknowledged_at ? " · " + escapeHtml(t("alert_acknowledged", "Acknowledged")) : ""}</p>
                    </div>
                    ${!a.acknowledged_at ? `<button type="button" class="btn btn-outline btn-sm" onclick="acknowledgePatientCaregiverAlert(${a.id})">${escapeHtml(t("acknowledge_alert", "Acknowledge"))}</button>` : ""}
                </div>
            `).join("");
        } else {
            listEl.innerHTML = "";
        }
        if (capEl && caps && caps.limitations) {
            const notes = [caps.limitations.closed_app_web_push, caps.limitations.sms_delivery].filter(Boolean);
            capEl.textContent = notes.join(" ");
            capEl.hidden = notes.length === 0;
        }
    } catch (_) {}
}

async function acknowledgePatientCaregiverAlert(alertId) {
    const res = await apiRequest(`/api/reminders/caregiver-alerts/${alertId}/acknowledge`, { method: "POST" });
    if (res) {
        await loadCaregiverAlertsAndCapabilities();
    }
}

async function toggleReminderTaken(reminderId) {
    const result = await apiRequest(`/api/reminders/${reminderId}/toggle-taken`, { method: "PUT" });
    if (result) {
        await loadAllMedicationReminders();
        await loadPatientDashboardData();
    }
}

async function setMedicationStatus(reminderId, status) {
    const result = await apiRequest(`/api/reminders/${reminderId}`, { method: "PUT", body: JSON.stringify({ status }) });
    if (result) await loadAllMedicationReminders();
}

function editMedicationReminder(reminderId) {
    const item = currentAllReminders.find(reminder => reminder.id === reminderId);
    if (!item) return;
    document.getElementById("rem-edit-id").value = String(item.id);
    document.getElementById("rem-med-name").value = item.medicine_name || "";
    document.getElementById("rem-dosage").value = item.dosage || "";
    document.getElementById("rem-times").value = item.reminder_time || "";
    document.getElementById("rem-frequency").value = item.frequency || "";
    const cancelBtn = document.getElementById("rem-cancel-edit");
    if (cancelBtn) cancelBtn.hidden = false;
    document.getElementById("rem-med-name")?.focus();
}

function cancelEditReminder() {
    const editEl = document.getElementById("rem-edit-id");
    if (editEl) editEl.value = "";
    const cancelBtn = document.getElementById("rem-cancel-edit");
    if (cancelBtn) cancelBtn.hidden = true;
    document.getElementById("custom-reminder-form")?.reset();
}

async function deleteMedicationReminder(reminderId) {
    if (!confirm("Remove this medication reminder?")) return;
    try {
        const res = await apiRequest(`/api/reminders/${reminderId}`, { method: "DELETE" });
        if (res) {
            if (Number(document.getElementById("rem-edit-id")?.value) === reminderId) {
                cancelEditReminder();
            }
            showToast("Reminder removed.", "success");
            await loadPatientDashboardData();
            await loadAllMedicationReminders();
        }
    } catch (e) {}
}

/**
 * Handle Custom Reminder Submission
 */
function openAddReminderModal() {
    switchPatientView("reminders");
}

function closeAddReminderModal() {
    cancelEditReminder();
}

async function handleCustomReminderSubmit(e) {
    e.preventDefault();
    const editId = Number(document.getElementById("rem-edit-id")?.value || 0);
    const medicine_name = document.getElementById("rem-med-name").value.trim();
    const dosage = document.getElementById("rem-dosage").value.trim();
    const reminder_time = document.getElementById("rem-times").value.trim();
    const frequency = document.getElementById("rem-frequency").value.trim();
    const start_date = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);

    try {
        const res = editId
            ? await apiRequest(`/api/reminders/${editId}`, {
                method: "PUT",
                body: JSON.stringify({ medicine_name, dosage, frequency, reminder_time })
            })
            : await apiRequest("/api/reminders", {
                method: "POST",
                body: JSON.stringify({
                    medicine_name,
                    dosage,
                    frequency,
                    timing: "As prescribed",
                    reminder_time,
                    start_date,
                    duration_days: 30
                })
            });

        if (res) {
            showToast(t("reminder_added"), "success");
            cancelEditReminder();
            await loadPatientDashboardData();
            await loadAllMedicationReminders();
        }
    } catch (e) {}
}

function normalizeGuideCategoryKey(rawCategory) {
    const raw = String(rawCategory || "").trim().toLowerCase();
    if (raw === "maternal" || raw === "maternal_care") return "maternal_care";
    if (raw === "child" || raw === "child_care") return "child_care";
    if (raw === "elderly" || raw === "elderly_care") return "elderly";
    return raw || "common_diseases";
}

function guideTopicIconName(topicKey) {
    return {
        all: "book-open",
        common_diseases: "thermometer",
        maternal_care: "baby",
        child_care: "smile",
        elderly: "heart-handshake",
        preventive: "shield-check",
        hygiene: "droplets",
        first_aid: "briefcase-medical",
        faqs: "file-question"
    }[topicKey] || "book-open";
}

function guideCategoryDisplayLabel(topicKey) {
    if (topicKey === "all") return t("health_guides_all", "All topics");
    if (topicKey === "maternal_care") return t("guide_topic_maternal_care", "Maternal care");
    if (topicKey === "child_care") return t("guide_topic_child_health", "Child health");
    if (topicKey === "elderly") return t("guide_topic_elderly_care", "Elderly care");
    if (topicKey === "faqs") return t("guide_category_faqs", "FAQs");
    if (topicKey === "hygiene") return t("guide_category_hygiene", "Clean water & hygiene");
    const translated = t(`guide_category_${topicKey}`);
    if (translated && translated !== `guide_category_${topicKey}`) return translated;
    const raw = topicKey.replaceAll("_", " ");
    return raw.charAt(0).toUpperCase() + raw.slice(1);
}

function showGuideTopicList() {
    switchPatientView("guides", { topic: null, guideId: null, fromView: guideHubOrigin || "my-health" });
}

function openGuideTopic(topicKey) {
    switchPatientView("guides", { topic: topicKey || "all", guideId: null, fromView: "guides" });
}

function openIndividualGuide(guideId, topicKey = null) {
    const resolvedTopic = topicKey || selectedGuideTopic || "all";
    switchPatientView("guides", { topic: resolvedTopic, guideId: String(guideId), fromView: "guides" });
}

function guideTopicToneClass(topicKey) {
    return {
        all: "tone-cobalt",
        common_diseases: "tone-coral",
        maternal_care: "tone-purple",
        child_care: "tone-gold",
        elderly: "tone-sage",
        preventive: "tone-teal",
        hygiene: "tone-teal",
        first_aid: "tone-coral",
        faqs: "tone-cobalt"
    }[topicKey] || "tone-cobalt";
}

function renderGuideTopicsGrid(guides) {
    const grid = document.getElementById("guide-topics-grid");
    if (!grid) return;
    const counts = new Map();
    guides.forEach(g => {
        const key = normalizeGuideCategoryKey(g.category);
        counts.set(key, (counts.get(key) || 0) + 1);
    });
    const keys = [...counts.keys(), "all"];
    grid.replaceChildren();
    keys.forEach(key => {
        const count = key === "all" ? guides.length : counts.get(key) || 0;
        const tile = document.createElement("button");
        tile.type = "button";
        tile.className = `feature-tile ${guideTopicToneClass(key)}`;
        tile.dataset.topicKey = key;
        tile.innerHTML = `
            <div class="flex items-center justify-between w-full">
                <span class="feature-tile-icon"><i data-lucide="${guideTopicIconName(key)}" class="w-5 h-5"></i></span>
                <span class="badge">${count}</span>
            </div>
            <span class="text-lg font-bold text-[var(--text)]">${escapeHtml(guideCategoryDisplayLabel(key))}</span>
        `;
        tile.addEventListener("click", () => openGuideTopic(key));
        grid.appendChild(tile);
    });
    if (window.lucide?.createIcons) window.lucide.createIcons();
}

/**
 * Load Healthcare Education Guides into View 7 (Topic tiles -> Articles + Back)
 */
async function loadHealthcareEducationGuides(categoryFilter = null, guideIdFilter = null) {
    const container = document.getElementById("full-healthcare-guides-container");
    if (!container) return;

    try {
        let guides = currentAllGuides;
        if (!guides.length) {
            try {
                guides = await apiRequest("/api/healthcare/content");
                if (Array.isArray(guides) && guides.length) {
                    currentAllGuides = guides;
                    try { localStorage.setItem("villagecare_offline_guides_v1", JSON.stringify(guides)); } catch (_) {}
                }
            } catch (_netErr) {
                try {
                    const cached = localStorage.getItem("villagecare_offline_guides_v1");
                    if (cached) guides = JSON.parse(cached);
                } catch (_) { guides = []; }
                if (Array.isArray(guides) && guides.length) {
                    currentAllGuides = guides;
                    showToast(t("pwa_showing_offline_guides", "Showing previously saved health guides offline."), "info");
                }
            }
            if (!guides || !guides.length) return;
        }

        renderGuideTopicsGrid(guides);

        const activeTopic = categoryFilter !== null ? categoryFilter : selectedGuideTopic;
        const activeGuide = guideIdFilter !== null ? guideIdFilter : activeGuideId;
        const topicsPanel = document.getElementById("guide-topics-panel");
        const articlesPanel = document.getElementById("guide-articles-panel");
        const detailPanel = document.getElementById("guide-detail-panel");
        const topicTitleEl = document.getElementById("selected-guide-topic-title");

        if (activeGuide != null) {
            const match = guides.find(item => String(item.id) === String(activeGuide));
            if (match) {
                if (topicsPanel) topicsPanel.hidden = true;
                if (articlesPanel) articlesPanel.hidden = true;
                if (detailPanel) detailPanel.hidden = false;
                const rawTitle = currentLanguage === "hi" ? match.title_hi : match.title_en;
                const rawContent = currentLanguage === "hi" ? match.content_hi : match.content_en;
                const rawWarning = currentLanguage === "hi" ? match.emergency_warning_hi : match.emergency_warning_en;
                const title = cleanPatientDisplayText(rawTitle);
                const content = cleanPatientDisplayText(rawContent);
                const warning = String(rawWarning || "")
                    .replace(/\s*How long have you felt this low energy\?\s*/gi, "")
                    .replace(/\s*यह समस्या कितने दिनों से है\?\s*/g, "")
                    .trim();
                const catLabel = guideCategoryDisplayLabel(normalizeGuideCategoryKey(match.category));
                const badgeEl = document.getElementById("guide-detail-category-badge");
                const titleEl = document.getElementById("guide-detail-title");
                const contentEl = document.getElementById("guide-detail-content");
                const warnBox = document.getElementById("guide-detail-warning-box");
                const warnText = document.getElementById("guide-detail-warning-text");
                const listenBtn = document.getElementById("guide-detail-listen-btn");
                if (badgeEl) badgeEl.textContent = catLabel;
                if (titleEl) titleEl.textContent = title;
                if (contentEl) contentEl.textContent = content;
                if (warnBox && warnText) {
                    warnBox.hidden = !warning;
                    warnText.textContent = warning;
                }
                if (listenBtn) {
                    listenBtn.onclick = () => {
                        const guideLang = currentLanguage === "hi" ? "hi" : "en";
                        speakText(`${title}. ${content}`, guideLang, { cacheable: true });
                    };
                }
                if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
                return;
            }
        }

        if (detailPanel) detailPanel.hidden = true;
        if (!activeTopic) {
            if (topicsPanel) topicsPanel.hidden = false;
            if (articlesPanel) articlesPanel.hidden = true;
            renderGuideCategoryButtons(guides, "all");
            return;
        }

        if (topicsPanel) topicsPanel.hidden = true;
        if (articlesPanel) articlesPanel.hidden = false;
        if (topicTitleEl) topicTitleEl.textContent = guideCategoryDisplayLabel(activeTopic);

        const filteredGuides = activeTopic && activeTopic !== "all"
            ? guides.filter(guide => normalizeGuideCategoryKey(guide.category) === activeTopic)
            : guides;
        renderGuideCategoryButtons(guides, activeTopic || "all");

        container.innerHTML = filteredGuides.map(g => {
            const rawTitle = currentLanguage === "hi" ? g.title_hi : g.title_en;
            const rawContent = currentLanguage === "hi" ? g.content_hi : g.content_en;
            const rawWarning = currentLanguage === "hi" ? g.emergency_warning_hi : g.emergency_warning_en;
            const title = cleanPatientDisplayText(rawTitle);
            const content = cleanPatientDisplayText(rawContent);
            const preview = content.length > 180 ? `${content.slice(0, 177).trim()}...` : content;
            const warning = String(rawWarning || "")
                .replace(/\s*How long have you felt this low energy\?\s*/gi, "")
                .replace(/\s*यह समस्या कितने दिनों से है\?\s*/g, "")
                .trim();
            const category = guideCategoryDisplayLabel(normalizeGuideCategoryKey(g.category));

            return `
                <article class="hospital-card flex flex-col justify-between">
                    <div>
                        <div class="flex items-center justify-between mb-3">
                            <span class="badge badge-info">
                                ${escapeHtml(category)}
                            </span>
                            <i data-lucide="file-text" class="w-4 h-4 text-[var(--primary)]"></i>
                        </div>
                        <h4 class="text-lg font-bold text-[var(--heading)] mb-2">${escapeHtml(title)}</h4>
                        <p class="text-base text-[var(--text)] leading-relaxed whitespace-pre-line">${escapeHtml(preview)}</p>
                        <div class="flex flex-wrap items-center gap-2 mt-3">
                            <button type="button" class="btn btn-primary btn-sm" onclick="openIndividualGuide('${escapeHtml(String(g.id))}', '${escapeHtml(String(activeTopic || "all"))}')"><i data-lucide="book-open" class="w-4 h-4"></i><span>${escapeHtml(t("read_full_guide", "Read full guide"))}</span></button>
                            <button type="button" class="btn btn-outline btn-sm education-listen" data-speech-text="${escapeHtml(`${title}. ${content}`)}"><i data-lucide="volume-2" class="w-4 h-4"></i><span>${escapeHtml(t("education_listen"))}</span></button>
                            <button type="button" class="btn btn-outline btn-sm audio-stop-btn" onclick="stopAllAudioPlayback()"><i data-lucide="square" class="w-4 h-4"></i><span>${escapeHtml(t("btn_stop"))}</span></button>
                        </div>
                        ${warning ? `
                            <div class="mt-3 p-3 bg-[var(--warn-bg)] rounded-lg border border-[var(--warn-text)] text-[var(--warn-text)] text-base flex items-start gap-2">
                                <i data-lucide="alert-triangle" class="w-4 h-4 shrink-0"></i>
                                <span>${escapeHtml(warning)}</span>
                            </div>
                        ` : ''}
                    </div>
                </article>
            `;
        }).join("");

        container.querySelectorAll(".education-listen").forEach(button => button.addEventListener("click", () => {
            const guideLang = currentLanguage === "hi" ? "hi" : "en";
            speakText(button.dataset.speechText, guideLang, { cacheable: true });
        }));
        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    } catch (e) {
        console.error("Health guides error:", e);
    }
}

async function loadPatientRecommendations(childDob = "") {
    const container = document.getElementById("patient-recommendations");
    if (!container) return;
    const recentSymptom = recentSymptomSearch;
    const query = new URLSearchParams();
    if (childDob) query.set("child_dob", childDob);
    if (recentSymptom) query.set("recent_symptom", recentSymptom);
    const [result, sharedData] = await Promise.all([
        apiRequest(`/api/healthcare/recommendations${query.size ? `?${query}` : ""}`),
        apiRequest("/api/healthcare/shared-guides").catch(() => null),
    ]);
    const cards = result?.recommendations || [];
    const sharedGuides = sharedData?.shared_guides || [];
    if (!cards.length && !sharedGuides.length) {
        container.innerHTML = `<p class="text-base text-[var(--text-muted)]">${escapeHtml(t("recommendations_none"))}</p>`;
        return;
    }
    const lang = ["en", "hi", "te", "ta"].includes(currentLanguage) ? currentLanguage : (result?.language || "en");
    const disclaimer = t("recommendations_educational_note", result?.educational_disclaimer || "Educational wellness reminders only — always follow your doctor's advice.");
    let html = `<p class="text-base text-[var(--text-muted)] bg-[var(--surface)] rounded-md px-3 py-2">${escapeHtml(disclaimer)}</p>`;
    html += cards.map(card => {
        const title = card[`title_${lang}`] || card.title || card.title_en;
        const body = card[`content_${lang}`] || card.content || card.content_en;
        const why = card[`why_${lang}`] || card.why || card.why_en;
        const spoken = `${title}. ${body}. ${t("recommendations_why")}: ${why}`;
        return `<article class="bg-[var(--surface)] rounded-md p-3.5 space-y-1.5"><h4 class="font-bold text-[var(--text)]">${escapeHtml(title)}</h4><p class="text-base text-[var(--text)]">${escapeHtml(body)}</p><p class="text-base text-[var(--text-muted)]"><strong>${escapeHtml(t("recommendations_why"))}:</strong> ${escapeHtml(why)}</p><div class="flex flex-wrap items-center gap-2 pt-1"><button type="button" class="btn btn-outline recommendation-listen" data-speech-text="${escapeHtml(spoken)}" data-speech-language="${lang}"><i data-lucide="volume-2" class="w-4 h-4"></i><span>${escapeHtml(t("education_listen"))}</span></button><button type="button" class="btn btn-outline audio-stop-btn" onclick="stopAllAudioPlayback()"><i data-lucide="square" class="w-4 h-4"></i><span>${escapeHtml(t("btn_stop"))}</span></button></div></article>`;
    }).join("");
    if (sharedGuides.length) {
        html += `<div class="pt-3 space-y-2"><h4 class="text-base font-bold text-[var(--text)]">${escapeHtml(t("shared_guides_heading", "Shared by your healthcare worker"))}</h4>` + sharedGuides.map(g => {
            const title = (lang === "hi" ? g.title_hi : g.title_en) || g.title_en;
            const body = (lang === "hi" ? g.content_hi : g.content_en) || g.content_en;
            return `<article class="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] space-y-1"><h5 class="font-bold text-[var(--text)]">${escapeHtml(title)}</h5><p class="text-base text-[var(--text)]">${escapeHtml(String(body || "").slice(0, 240))}</p>${g.note ? `<p class="text-base text-[var(--text-muted)]"><strong>${escapeHtml(g.shared_by || "")}:</strong> ${escapeHtml(g.note)}</p>` : ""}</article>`;
        }).join("") + `</div>`;
    }
    container.innerHTML = html;
    container.querySelectorAll(".recommendation-listen").forEach(button => button.addEventListener("click", () => speakText(button.dataset.speechText, button.dataset.speechLanguage)));
    if (window.lucide?.createIcons) lucide.createIcons();
}

async function calculateChildVaccines() {
    const dob = document.getElementById("vaccine-child-dob")?.value;
    const results = document.getElementById("vaccine-date-results");
    if (!dob || !results) return;
    const data = await apiRequest(`/api/healthcare/vaccinations?date_of_birth=${encodeURIComponent(dob)}&language=${currentLanguage === "hi" ? "hi" : "en"}`);
    if (!data) return;
    const hi = currentLanguage === "hi";
    results.innerHTML = data.dates.map(item => `<div class="border-b border-[var(--border)] py-2"><strong>${escapeHtml(item.date)}</strong> · ${escapeHtml(item.label)}<p class="text-base">${escapeHtml(item.vaccines)}</p><span class="text-base text-[var(--text-muted)]">${escapeHtml(t(item.status === "upcoming" ? "vaccine_upcoming" : item.status === "past_estimate" ? "vaccine_past_estimate" : "vaccine_estimated_due"))}</span></div>`).join("") + `<p class="text-base text-[var(--text-muted)] mt-2">${escapeHtml(hi ? data.notice_hi : data.notice_en)}</p>`;
    await loadPatientRecommendations(dob);
}

function filterGuideCategory(cat) {
    openGuideTopic(cat || "all");
}

function renderGuideCategoryButtons(guides, selected) {
    const container = document.getElementById("guide-categories-filter");
    if (!container) return;
    const categories = ["all", ...new Set(guides.map(guide => normalizeGuideCategoryKey(guide.category)))];
    container.replaceChildren();
    categories.forEach(category => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = `btn ${category === selected ? "btn-primary" : "btn-outline"} touch-target`;
        button.dataset.category = category;
        button.textContent = guideCategoryDisplayLabel(category);
        button.addEventListener("click", () => filterGuideCategory(category));
        container.appendChild(button);
    });
}

async function loadSymptomTopics() {
    const list = document.getElementById("symptom-topics");
    if (!list) return;
    try {
        const data = await apiRequest("/api/healthcare/symptoms");
        list.replaceChildren();
        (data?.topics || []).forEach(topic => {
            const option = document.createElement("option");
            option.value = currentLanguage === "hi" ? topic.title_hi : topic.title_en;
            list.appendChild(option);
        });
        await loadHealthcareEducationGuides();
    } catch (_) {
        // The symptom search still works if guide suggestions are unavailable.
    }
}

async function loadFirstAidGuides() {
    const list = document.getElementById("first-aid-guides-list");
    if (!list) return;
    try {
        const data = await apiRequest("/api/healthcare/first-aid");
        if (!data) return;
        const hindi = (currentPatientProfile?.preferred_language || selectedLanguageChoice) === "hi";
        list.replaceChildren();
        const notice = document.createElement("p");
        notice.className = "text-base text-[var(--warn-text)]";
        notice.textContent = hindi ? data.notice_hi : data.notice_en;
        list.appendChild(notice);
        data.guides.forEach(guide => {
            const details = document.createElement("details");
            details.className = "border-t border-[var(--border)] py-3";
            const summary = document.createElement("summary");
            summary.className = "text-lg font-bold cursor-pointer";
            summary.textContent = hindi ? guide.title_hi : guide.title_en;
            const steps = hindi ? guide.steps_hi : guide.steps_en;
            const ordered = document.createElement("ol");
            ordered.className = "list-decimal pl-7 mt-2 space-y-2";
            steps.forEach(step => { const item = document.createElement("li"); item.textContent = step; ordered.appendChild(item); });
            const audioRow = document.createElement("div");
            audioRow.className = "flex flex-wrap items-center gap-2 mt-3";
            const listen = document.createElement("button");
            listen.type = "button"; listen.className = "btn btn-outline";
            listen.innerHTML = `<i data-lucide="volume-2" class="w-4 h-4"></i><span>${escapeHtml(t("listen"))}</span>`;
            listen.addEventListener("click", () => window.voiceAssistant?.speak(`${hindi ? guide.title_hi : guide.title_en}. ${steps.join(". ")}`, hindi ? "hi" : "en", { cacheable: true }));
            const stopBtn = document.createElement("button");
            stopBtn.type = "button"; stopBtn.className = "btn btn-outline audio-stop-btn";
            stopBtn.innerHTML = `<i data-lucide="square" class="w-4 h-4"></i><span>${escapeHtml(t("btn_stop"))}</span>`;
            stopBtn.addEventListener("click", () => window.stopAllAudioPlayback?.());
            audioRow.append(listen, stopBtn);
            details.append(summary, ordered, audioRow); list.appendChild(details);
        });
        if (window.lucide && lucide.createIcons) lucide.createIcons();
    } catch (error) { console.error("First aid guides could not be loaded", error); }
}

async function loadFacilities(origin = null) {
    const list = document.getElementById("facility-directory-list");
    if (!list) return;
    if (origin !== null) {
        activeFacilityOrigin = origin;
    }

    const districtSelect = document.getElementById("facility-district-filter");
    const facilityTypeSelect = document.getElementById("facility-type-filter");
    const manualInput = document.getElementById("facility-manual-search");
    const radiusSelect = document.getElementById("facility-radius-select");
    const locationStatus = document.getElementById("facility-active-location");
    const radiusPrompt = document.getElementById("facility-radius-prompt");
    const radiusSummary = document.getElementById("facility-radius-summary");

    if (!navigator.onLine) {
        if (locationStatus) {
            locationStatus.textContent = t("facility_offline_notice", "You are offline. Nearby health center lookup and GPS search require an internet connection.");
        }
        list.innerHTML = `<p class="empty-state hospital-card p-5">${escapeHtml(t("facility_offline_notice", "You are offline. Nearby health center lookup and GPS search require an internet connection. For urgent medical help, call 108 or 102."))}</p>`;
        window.FacilityMap?.render("facility-map-container", [], null);
        return;
    }

    try {
        if (!facilitiesInitialized && districtSelect) {
            const allFacilities = await apiRequest("/api/healthcare/facilities");
            if (allFacilities && districtSelect.options.length <= 1) {
                [...new Set(allFacilities.map(item => item.district))].sort().forEach(name => {
                    const option = document.createElement("option");
                    option.value = name;
                    option.textContent = name;
                    districtSelect.appendChild(option);
                });
            }
            facilitiesInitialized = true;
        }

        const params = new URLSearchParams();
        const district = districtSelect?.value;
        const facilityType = facilityTypeSelect?.value;
        const query = manualInput?.value.trim();
        const radiusKm = radiusSelect?.value;

        if (district) params.set("district", district);
        if (facilityType) params.set("facility_type", facilityType);
        if (query) params.set("query", query);
        if (activeFacilityOrigin) {
            params.set("latitude", activeFacilityOrigin.latitude);
            params.set("longitude", activeFacilityOrigin.longitude);
        }
        if (radiusKm && (activeFacilityOrigin || query)) {
            params.set("radius_km", radiusKm);
        }

        const payload = await apiRequest(`/api/healthcare/facilities/search?${params.toString()}`);
        if (!payload) return;

        const facilities = Array.isArray(payload) ? payload : (payload.facilities || []);
        const resolvedOrigin = payload.origin && payload.origin.latitude != null ? payload.origin : (usingDeviceLocation && activeFacilityOrigin ? { ...activeFacilityOrigin, source: "gps", label: `${activeFacilityOrigin.latitude.toFixed(4)}, ${activeFacilityOrigin.longitude.toFixed(4)}` } : null);
        lastFacilityList = facilities;

        if (locationStatus) {
            if (usingDeviceLocation && activeFacilityOrigin) {
                locationStatus.textContent = `${t("facility_using_my_location", "Detected location")}: ${activeFacilityOrigin.latitude.toFixed(4)}°, ${activeFacilityOrigin.longitude.toFixed(4)}°`;
            } else if (resolvedOrigin?.label) {
                locationStatus.textContent = `${t("facility_manual_area_label", "Showing centers near")}: ${resolvedOrigin.label}`;
            } else if (query) {
                locationStatus.textContent = `${t("facility_manual_area_label", "Showing matching centers for")}: ${query}`;
            } else {
                locationStatus.textContent = t("facility_default_location_label");
            }
        }

        const outsideCount = Number(payload.outside_radius_count || 0);
        if (radiusPrompt && radiusSummary) {
            if (resolvedOrigin && outsideCount > 0 && radiusKm) {
                radiusSummary.textContent = `${facilities.length} found within ${radiusKm} km (${outsideCount} more outside this radius).`;
                radiusPrompt.classList.remove("hidden");
            } else {
                radiusPrompt.classList.add("hidden");
            }
        }

        window.FacilityMap?.render("facility-map-container", facilities, resolvedOrigin);

        if (!facilities.length) {
            list.innerHTML = `<div class="empty-state hospital-card p-5 space-y-3"><p>${escapeHtml(t("facility_none"))}</p>${resolvedOrigin && radiusKm ? `<button type="button" class="btn btn-outline" onclick="expandFacilityRadius()">${escapeHtml(t("facility_expand_radius", "Expand search radius"))}</button>` : ""}</div>`;
            return;
        }

        list.innerHTML = facilities.map((item, idx) => {
            const hasCoords = item.latitude != null && item.longitude != null;
            const destination = hasCoords ? `${item.latitude},${item.longitude}` : `${item.name}, ${item.address || item.locality}, ${item.district}`;
            const directions = `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(destination)}`;
            const serviceText = Array.isArray(item.services) ? item.services.join(", ") : "";
            const verifiedBadge = item.verified
                ? `<span class="badge badge-active">${escapeHtml(t("facility_verified_badge", "Verified"))}</span>`
                : `<span class="badge">${escapeHtml(t("facility_unverified_badge", "Unverified / Sample"))}</span>`;
            const phoneRow = item.phone
                ? `<p class="text-base text-[var(--text)] mt-1 flex items-center gap-2"><i data-lucide="phone" class="w-4 h-4 text-[var(--primary)]"></i><span><strong>${escapeHtml(t("facility_phone_label"))}:</strong> ${escapeHtml(item.phone)}</span></p>`
                : "";
            return `<article class="hospital-card p-5 border border-[var(--border)]">
                <div class="flex flex-wrap items-start justify-between gap-3">
                    <div class="space-y-1 min-w-0">
                        <div class="flex flex-wrap items-center gap-2">
                            ${hasCoords ? `<span class="badge badge-primary">#${idx + 1}</span>` : ""}
                            <h3 class="text-xl font-bold">${escapeHtml(item.name)}</h3>
                        </div>
                        <p class="text-base text-[var(--text)] flex items-center gap-2"><i data-lucide="map-pin" class="w-4 h-4 text-[var(--primary)]"></i><span>${escapeHtml(item.facility_type)} · ${escapeHtml(item.address || item.locality)}${item.district && !String(item.address || item.locality || "").includes(item.district) ? `, ${escapeHtml(item.district)}` : ""}</span></p>
                        ${phoneRow}
                        ${serviceText ? `<p class="text-base text-[var(--text-muted)]">${escapeHtml(serviceText)}</p>` : ""}
                        <p class="text-base text-[var(--text-muted)] flex items-center gap-2"><i data-lucide="clock" class="w-4 h-4 text-[var(--primary)]"></i><span>${item.open_24x7 ? escapeHtml(t("facility_open_24")) : escapeHtml(t("facility_hours_check"))}${item.distance_km != null ? ` · <strong>${item.distance_km} km</strong>` : ""}</span></p>
                        ${!hasCoords ? `<p class="text-base text-[var(--text-muted)]">${escapeHtml(t("facility_no_coordinates", "Map coordinates not yet provided for this entry."))}</p>` : ""}
                    </div>
                    <div class="flex flex-wrap gap-2">${verifiedBadge}</div>
                </div>
                <div class="flex flex-wrap gap-2 mt-3">
                    ${item.phone ? `<a class="btn btn-primary" href="tel:${encodeURIComponent(item.phone)}"><i data-lucide="phone" class="w-4 h-4"></i><span>${escapeHtml(t("facility_call"))}</span></a>` : ""}
                    <a class="btn btn-outline" href="${directions}" target="_blank" rel="noopener"><i data-lucide="navigation" class="w-4 h-4"></i><span>${escapeHtml(t("facility_directions"))}</span></a>
                    ${hasCoords ? `<button type="button" class="btn btn-outline" onclick="selectFacilityOnMap(${item.id})"><i data-lucide="map" class="w-4 h-4"></i><span>${escapeHtml(t("facility_show_on_map", "Show on map"))}</span></button>` : ""}
                </div>
            </article>`;
        }).join("");
        if (window.lucide && lucide.createIcons) lucide.createIcons();
    } catch (error) { console.error("Facility directory could not be loaded", error); }
}

function selectFacilityOnMap(facilityId) {
    const origin = usingDeviceLocation && activeFacilityOrigin ? { ...activeFacilityOrigin, source: "gps" } : null;
    window.FacilityMap?.selectFacility("facility-map-container", facilityId, lastFacilityList, origin);
}

function handleManualFacilitySearch(event) {
    event?.preventDefault();
    usingDeviceLocation = false;
    activeFacilityOrigin = null;
    document.getElementById("facility-location-error")?.classList.add("hidden");
    loadFacilities(null);
}

function focusManualFacilitySearch() {
    document.getElementById("facility-manual-search")?.focus();
}

function expandFacilityRadius() {
    const select = document.getElementById("facility-radius-select");
    if (!select) return;
    const steps = ["10", "25", "50", "100", ""];
    const idx = steps.indexOf(select.value);
    select.value = idx >= 0 && idx < steps.length - 1 ? steps[idx + 1] : "";
    loadFacilities();
}

function setFacilityLocatingState(loading) {
    facilityLocating = loading;
    document.getElementById("facility-location-loading")?.classList.toggle("hidden", !loading);
    const btn = document.getElementById("btn-use-current-location");
    if (btn) btn.disabled = loading;
}

function showFacilityLocationError(message) {
    const box = document.getElementById("facility-location-error");
    const text = document.getElementById("facility-location-error-text");
    if (text) text.textContent = message;
    if (box) box.classList.remove("hidden");
}

function sortFacilitiesByLocation() {
    document.getElementById("facility-location-error")?.classList.add("hidden");
    if (!navigator.onLine) {
        showFacilityLocationError(t("facility_offline_notice", "You are offline. Reconnect to use GPS nearby search."));
        return;
    }
    if (!navigator.geolocation) {
        showFacilityLocationError(t("facility_location_unavailable"));
        return;
    }
    if (facilityLocating) return;
    setFacilityLocatingState(true);
    navigator.geolocation.getCurrentPosition(
        position => {
            setFacilityLocatingState(false);
            usingDeviceLocation = true;
            const districtSelect = document.getElementById("facility-district-filter");
            if (districtSelect) districtSelect.value = "";
            const manual = document.getElementById("facility-manual-search");
            if (manual) manual.value = "";
            loadFacilities({ latitude: position.coords.latitude, longitude: position.coords.longitude });
        },
        err => {
            setFacilityLocatingState(false);
            let msg = t("facility_location_unavailable");
            if (err && err.code === 1) {
                msg = t("facility_permission_denied", "Location permission was denied. Allow browser location access to retry, or enter your village, district, or PIN code below.");
            } else if (err && err.code === 2) {
                msg = t("facility_gps_unavailable", "GPS position is unavailable right now. Retry or search manually by village, town, district, or PIN code.");
            } else if (err && err.code === 3) {
                msg = t("facility_gps_timeout", "Location request timed out. Please retry or search manually below.");
            }
            showFacilityLocationError(msg);
            showToast(msg, "warning");
        },
        { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
    );
}

function prepareAmbulanceLocationShare() {
    if (!navigator.geolocation) { showToast(t("facility_location_unavailable"), "warning"); return; }
    navigator.geolocation.getCurrentPosition(position => {
        const lat = position.coords.latitude.toFixed(5), lon = position.coords.longitude.toFixed(5);
        const maps = `https://maps.google.com/?q=${lat},${lon}`;
        const message = `${t("ambulance_share_message")} ${maps}`;
        const shareLinks = document.getElementById("ambulance-share-links");
        shareLinks.innerHTML = `<a class="btn btn-outline" href="sms:?body=${encodeURIComponent(message)}">${escapeHtml(t("ambulance_share_sms"))}</a><a class="btn btn-outline" href="https://wa.me/?text=${encodeURIComponent(message)}" target="_blank" rel="noopener">${escapeHtml(t("ambulance_share_whatsapp"))}</a>`;
        shareLinks.hidden = false;
    }, () => showToast(t("facility_location_unavailable"), "warning"), { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 });
}

function searchSymptom(query) {
    const input = document.getElementById("symptom-query");
    if (input) input.value = query;
    return runSymptomSearch(query);
}

function handleSymptomSearch(event) {
    event.preventDefault();
    return runSymptomSearch(document.getElementById("symptom-query")?.value || "");
}

async function runSymptomSearch(query) {
    const box = document.getElementById("symptom-result");
    if (!box) return;
    box.classList.remove("hidden");
    recentSymptomSearch = query.trim().slice(0, 100);
    loadPatientRecommendations();
    box.textContent = currentLanguage === "hi" ? "जानकारी खोज रहे हैं…" : "Looking for information…";
    try {
        const result = await apiRequest(`/api/healthcare/symptoms/explain?query=${encodeURIComponent(query)}`);
        if (!result) return;
        currentSymptomResult = result;
        renderSymptomResult(result);
    } catch (_) {
        box.textContent = t("symptom_error");
    }
}

function renderSymptomResult(result) {
    const box = document.getElementById("symptom-result");
    if (!box) return;
    const hi = currentLanguage === "hi";
    const title = hi ? result.title_hi : result.title_en;
    const explanation = hi ? result.explanation_hi : result.explanation_en;
    const care = hi ? result.home_care_hi : result.home_care_en;
    const warning = hi ? result.when_to_get_help_hi : result.when_to_get_help_en;
    box.replaceChildren();
    const addText = (tag, label, value) => {
        const section = document.createElement("div");
        const heading = document.createElement("h3");
        heading.className = "font-bold text-base text-[var(--text)]";
        heading.textContent = label;
        const text = document.createElement("p");
        text.className = "mt-1 text-base text-[var(--text)] whitespace-pre-line";
        text.textContent = value || "";
        section.append(heading, text);
        box.appendChild(section);
    };
    addText("h3", t("symptom_related"), title);
    addText("h3", t("symptom_result"), explanation);
    addText("h3", t("symptom_care"), care);
    addText("h3", t("symptom_help"), warning);
    const note = document.createElement("p");
    note.className = "border-t border-[var(--border)] pt-3 text-base font-semibold text-[var(--text)]";
    note.textContent = hi ? result.safety_note_hi : result.safety_note_en;
    box.appendChild(note);
}

/**
 * View 4: Dedicated Upload Management
 */
function handleDedicatedFileSelect(e) {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
        showToast("File is larger than the 10 MB upload limit.", "warning");
        e.target.value = "";
        selectedDedicatedFile = null;
        return;
    }
    selectedDedicatedFile = file;
    const badge = document.getElementById("upload-file-chosen-badge");
    const name = document.getElementById("upload-file-chosen-name");
    const size = document.getElementById("upload-file-chosen-size");
    if (name) name.textContent = file.name;
    if (size) size.textContent = `${(file.size / (1024 * 1024)).toFixed(2)} MB`;
    if (badge) badge.classList.remove("hidden");
    const label = document.getElementById("upload-zone-label");
    if (label) label.textContent = file.name;
}

async function handleDedicatedUpload(e) {
    e.preventDefault();
    if (!selectedDedicatedFile) {
        showToast("Please choose a file or capture a photo first.", "warning");
        return;
    }

    const title = document.getElementById("upload-doc-title").value.trim();
    const document_type = document.getElementById("upload-doc-type").value;
    const notes = document.getElementById("upload-doc-notes").value.trim();

    const formData = new FormData();
    formData.append("file", selectedDedicatedFile);
    formData.append("title", title);
    formData.append("document_type", document_type);
    if (notes) formData.append("notes", notes);

    const btn = document.getElementById("upload-submit-btn");
    const orig = btn.innerHTML;
    btn.innerHTML = `<i data-lucide="loader-2" class="w-4 h-4 animate-spin text-[var(--primary)]"></i> Uploading...`;

    try {
        const res = await apiRequest("/api/documents/upload", {
            method: "POST",
            body: formData
        });

        if (res && res.document_id) {
            if (res.ocr_result && res.ocr_result.raw_text) {
                showToast(t("ocr_reading_done"), "success");
                if (res.hindi_language_warning) showToast(t("ocr_hindi_missing"), "warning");
                if (res.processing_warning) showToast(t("ocr_reader_note"), "warning");
            } else {
                showToast(t("ocr_reading_failed"), "warning");
            }
            selectedDedicatedFile = null;
            const fileInput = document.getElementById("dedicated-file-input");
            if (fileInput) fileInput.value = "";
            await loadAllPrescriptions();

            // Switch directly to My Prescriptions page (NEVER to dashboard)
            switchPatientView("prescriptions");
            // Render complete clinical sheet with OCR extraction
            await renderPrescriptionClinicalSheet(res.document_id);
        }
    } catch (err) {
        // Handled
    } finally {
        btn.innerHTML = orig;
        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    }
}

let ocrPreviewZoom = 1;
let ocrPreviewRotation = 0;

function applyOcrPreviewTransform() {
    const img = document.getElementById("ocr-reader-preview");
    if (!img) return;
    img.style.transform = `scale(${ocrPreviewZoom}) rotate(${ocrPreviewRotation}deg)`;
}

function zoomOcrPreview(delta) {
    ocrPreviewZoom = Math.min(2.4, Math.max(0.6, Math.round((ocrPreviewZoom + delta) * 100) / 100));
    applyOcrPreviewTransform();
}

function resetOcrPreviewTransform() {
    ocrPreviewZoom = 1;
    ocrPreviewRotation = 0;
    applyOcrPreviewTransform();
}

function rotateOcrPreview() {
    ocrPreviewRotation = (ocrPreviewRotation + 90) % 360;
    applyOcrPreviewTransform();
}

function syncSelectedOcrFileChip(file) {
    const chip = document.getElementById("ocr-selected-file-chip");
    const nameEl = document.getElementById("ocr-selected-file-name");
    if (!chip || !nameEl) return;
    if (!file) {
        chip.classList.add("hidden");
        nameEl.textContent = "";
        return;
    }
    const kb = Math.max(1, Math.round(file.size / 1024));
    nameEl.textContent = `${file.name} (${kb} KB)`;
    chip.classList.remove("hidden");
}

function clearSelectedOcrFile() {
    const input = document.getElementById("ocr-reader-file");
    if (input) input.value = "";
    syncSelectedOcrFileChip(null);
}

function initOcrUploadDropzoneAndViewer() {
    const dropzone = document.getElementById("ocr-dropzone");
    const fileInput = document.getElementById("ocr-reader-file");
    if (fileInput) {
        fileInput.addEventListener("change", () => {
            syncSelectedOcrFileChip(fileInput.files?.[0] || null);
        });
    }
    if (dropzone && fileInput) {
        ["dragenter", "dragover"].forEach(evName => {
            dropzone.addEventListener(evName, (ev) => {
                ev.preventDefault();
                dropzone.classList.add("is-dragover");
            });
        });
        ["dragleave", "drop"].forEach(evName => {
            dropzone.addEventListener(evName, (ev) => {
                ev.preventDefault();
                dropzone.classList.remove("is-dragover");
            });
        });
        dropzone.addEventListener("drop", (ev) => {
            const dropped = ev.dataTransfer?.files?.[0];
            if (!dropped) return;
            try {
                const dt = new DataTransfer();
                dt.items.add(dropped);
                fileInput.files = dt.files;
            } catch (_) {}
            syncSelectedOcrFileChip(dropped);
        });
    }
}

/**
 * Standalone Tesseract OCR document reader.
 * OCR transcript is editable and must be reviewed against the source document.
 */
async function handleOcrReaderUpload(e) {
    e.preventDefault();
    const input = document.getElementById("ocr-reader-file");
    const file = input && input.files && input.files[0];
    if (!file) {
        showToast("Choose a prescription image or PDF first.", "warning");
        return;
    }
    if (file.size > 10 * 1024 * 1024) {
        showToast("File is larger than the 10 MB upload limit.", "warning");
        return;
    }
    const form = new FormData();
    form.append("file", file);
    form.append("title", document.getElementById("ocr-reader-title").value.trim() || file.name);
    form.append("document_type", document.getElementById("ocr-reader-type").value);
    const handwritingMode = Boolean(document.getElementById("ocr-handwriting-mode")?.checked);
    const visionConsent = Boolean(document.getElementById("vision-consent")?.checked);
    if (handwritingMode && !visionConsent) {
        showToast(t("vision_consent_required"), "warning");
        return;
    }
    form.append("handwriting_mode", String(handwritingMode));
    form.append("vision_consent", String(visionConsent));
    const button = document.getElementById("ocr-reader-upload-btn");
    const status = document.getElementById("ocr-reader-status");
    const progWrap = document.getElementById("ocr-upload-progress-wrap");
    const progFill = document.getElementById("ocr-upload-progress-fill");
    const original = button.innerHTML;
    button.disabled = true;
    button.classList.add("is-loading");
    button.textContent = t("ocr_uploading");
    if (status) status.textContent = t("ocr_uploading");
    if (progWrap && progFill) {
        progWrap.classList.remove("hidden");
        progFill.style.width = "35%";
    }
    try {
        const result = await apiRequest("/api/documents/upload", { method: "POST", body: form });
        if (progFill) progFill.style.width = "100%";
        if (!result || !result.document_id) return;
        ocrReaderDocumentId = result.document_id;
        currentDocId = result.document_id;
        resetOcrPreviewTransform();
        const workspace = document.getElementById("ocr-reader-workspace");
        if (workspace) workspace.classList.remove("hidden");
        const transcript = document.getElementById("ocr-reader-text");
        transcript.value = result.ocr_result ? (result.ocr_result.corrected_text || result.ocr_result.raw_text || "") : "";
        setOcrReaderConfidence(result.ocr_result);
        const review = document.getElementById("ocr-reader-review-state");
        if (review) review.textContent = t("transcript_unreviewed");
        const analysis = document.getElementById("ocr-reader-analysis");
        if (analysis) analysis.classList.add("hidden");
        await loadOcrReaderPreview(ocrReaderDocumentId);
        if (status) status.textContent = result.status === "failed" ? t("ocr_reading_failed") : (result.title || t("document_upload_heading"));
        renderUnclearOcrFields(result.ocr_result);
        setPrescriptionStep(2);
        if (result.hindi_language_warning) showToast(t("ocr_hindi_missing"), "warning");
        if (result.processing_warning) showToast(result.processing_warning, "warning");
        else if (result.ocr_result && result.ocr_result.raw_text) showToast(t("ocr_reading_done"), "success");
        else showToast(t("ocr_upload_saved_empty"), "warning");
        await loadAllPrescriptions();
        await loadPatientDashboardData();
        await renderPrescriptionClinicalSheet(ocrReaderDocumentId);
    } catch (err) {
        if (status) status.textContent = t("ocr_reading_failed");
    } finally {
        button.disabled = false;
        button.classList.remove("is-loading");
        button.innerHTML = original;
        setTimeout(() => {
            if (progWrap) progWrap.classList.add("hidden");
            if (progFill) progFill.style.width = "0%";
        }, 500);
        if (window.lucide && lucide.createIcons) lucide.createIcons();
    }
}

async function analyzeOcrReaderWithVision() {
    if (!ocrReaderDocumentId) return showToast("Upload a document first.", "warning");
    const consentOk = window.confirm(
        t("vision_consent_prompt", "Send this prescription image to OpenAI Vision for direct visual reading? Uncertain items will still require your review.")
    );
    if (!consentOk) return;
    const btn = document.getElementById("ocr-reader-vision-btn");
    const review = document.getElementById("ocr-reader-review-state");
    const orig = btn ? btn.innerHTML : "";
    if (btn) {
        btn.disabled = true;
        btn.classList.add("is-loading");
        btn.textContent = t("ocr_uploading");
    }
    if (review) review.textContent = t("ocr_reading_again");
    try {
        const result = await apiRequest(`/api/documents/${ocrReaderDocumentId}/analyze-vision?vision_consent=true`, { method: "POST" });
        if (!result) return;
        const transcript = document.getElementById("ocr-reader-text");
        if (transcript) transcript.value = result.corrected_text || result.raw_text || "";
        setOcrReaderConfidence(result);
        renderUnclearOcrFields(result);
        if (review) review.textContent = t("ocr_review_again");
        const analysis = document.getElementById("ocr-reader-analysis");
        if (analysis) analysis.classList.add("hidden");
        showToast(result.message || t("ocr_reading_done"), result.requires_unclear_confirmation ? "warning" : "success");
    } catch (err) {
        if (review) review.textContent = err?.message || t("ocr_reading_failed");
        showToast(err?.message || t("ocr_reading_failed"), "warning");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.classList.remove("is-loading");
            btn.innerHTML = orig;
        }
        if (window.lucide && lucide.createIcons) lucide.createIcons();
    }
}

async function retryOcrReaderProcessing() {
    if (!ocrReaderDocumentId) return showToast("Upload a document first.", "warning");
    const review = document.getElementById("ocr-reader-review-state");
    if (review) review.textContent = t("ocr_reading_again");
    try {
        const result = await apiRequest(`/api/ocr/process/${ocrReaderDocumentId}`, { method: "POST" });
        if (!result || !result.raw_text) return;
        const transcript = document.getElementById("ocr-reader-text");
        if (transcript) transcript.value = result.corrected_text || result.raw_text;
        setOcrReaderConfidence({
            confidence_score: result.confidence_score,
            is_unclear: result.is_unclear,
        });
        renderUnclearOcrFields(result);
        if (review) review.textContent = t("ocr_review_again");
        const analysis = document.getElementById("ocr-reader-analysis");
        if (analysis) analysis.classList.add("hidden");
        const status = document.getElementById("ocr-reader-status");
        if (status) status.textContent = t("ocr_record_status").replace("{id}", String(ocrReaderDocumentId));
        if (result.hindi_language_warning) showToast(t("ocr_hindi_missing"), "warning");
        if (result.warning) showToast(t("ocr_reader_note"), "warning");
        else showToast(t("ocr_reading_done"), "success");
    } catch (err) {
        if (review) review.textContent = t("ocr_reading_failed");
    }
}

function setOcrReaderConfidence(ocr) {
    const badge = document.getElementById("ocr-reader-confidence");
    if (!badge) return;
    if (!ocr) {
        badge.textContent = t("ocr_check_carefully");
        badge.className = "ocr-confidence-text is-unavailable";
        return;
    }
    const score = Number(ocr.confidence_score) || 0;
    const clear = score >= 0.75 && !ocr.is_unclear && !(ocr.structured_result?.unreadable?.length);
    badge.textContent = t(clear ? "ocr_clear" : "ocr_check_carefully");
    badge.className = `ocr-confidence-text ${clear ? "is-clear" : "is-unavailable"}`;
}

function renderHighlightedOcrWords(rawText, uncertainWords) {
    const box = document.getElementById("ocr-reader-highlight-box");
    const preview = document.getElementById("ocr-reader-highlight-preview");
    const chips = document.getElementById("ocr-reader-uncertain-chips");
    if (!box || !preview || !chips) return;
    const items = Array.isArray(uncertainWords) ? uncertainWords : [];
    if (!rawText || !items.length) {
        box.classList.add("hidden");
        preview.replaceChildren();
        chips.replaceChildren();
        return;
    }
    const uncertainSet = new Set(items.map(it => String(it.word || "").toLowerCase()).filter(Boolean));
    preview.replaceChildren();
    rawText.split(/(\s+)/).forEach(part => {
        const clean = part.replace(/^[^\w\u0900-\u0D7F]+|[^\w\u0900-\u0D7F]+$/g, "").toLowerCase();
        if (clean && uncertainSet.has(clean)) {
            const span = document.createElement("span");
            span.className = "ocr-uncertain-word";
            span.title = t("ocr_check_carefully", "Uncertain OCR reading — check original image");
            span.textContent = part;
            preview.appendChild(span);
        } else {
            preview.appendChild(document.createTextNode(part));
        }
    });
    chips.replaceChildren();
    items.slice(0, 15).forEach(it => {
        const chip = document.createElement("span");
        chip.className = "ocr-uncertain-chip";
        chip.textContent = String(it.word || "");
        chips.appendChild(chip);
    });
    box.classList.remove("hidden");
}

function renderUnclearOcrFields(ocr) {
    const panel = document.getElementById("ocr-reader-unclear-fields");
    const list = document.getElementById("ocr-reader-unclear-list");
    const confirm = document.getElementById("ocr-reader-confirm-unclear");
    const transcriptEl = document.getElementById("ocr-reader-text");
    renderHighlightedOcrWords(transcriptEl?.value || ocr?.corrected_text || ocr?.raw_text || "", ocr?.uncertain_words || []);
    if (!panel || !list) return;
    list.replaceChildren();
    const structured = ocr?.structured_result;
    const messages = [];
    (ocr?.uncertain_words || []).forEach(it => {
        messages.push(`${t("ocr_uncertain_word_label", "Uncertain reading")}: "${it.word}" (line ${it.line || "?"}) — check original prescription.`);
    });
    (structured?.unreadable || []).forEach(item => messages.push(String(item)));
    (structured?.medicines || []).forEach(medicine => {
        const status = String(medicine.readability_status || (medicine.confidence === "low" ? "uncertain" : "clear")).toLowerCase();
        const name = medicine.medicine_name || medicine.name || t("medicine_name_unclear");
        const observed = medicine.exact_text_observed ? ` | Observed: "${medicine.exact_text_observed}"` : "";
        const interp = medicine.interpreted_value ? ` | Interpreted: ${medicine.interpreted_value}` : "";
        if (medicine.possible_match) messages.push(t("possible_match_hint").replace("{name}", name).replace("{suggestion}", medicine.possible_match));
        if (status === "unreadable") {
            messages.push(`${name}: Unreadable — ask your doctor or pharmacist before taking.${observed}`);
        } else if (status === "uncertain" || medicine.requires_verification || medicine.confidence === "low") {
            messages.push(`${name}: ${medicine.uncertainty_reason || t("medicine_direction_unclear")}${observed}${interp}`);
            const missing = ["strength", "frequency", "timing", "duration_days"].filter(field => !medicine[field]);
            if (missing.length) messages.push(`${name}: ${t("unclear_fields")} ${missing.join(", ")}`);
        } else {
            const coreMissing = ["frequency"].filter(field => !medicine[field]);
            if (coreMissing.length) messages.push(`${name}: ${t("unclear_fields")} ${coreMissing.join(", ")}`);
        }
    });
    [...new Set(messages)].forEach(message => {
        const item = document.createElement("li");
        item.textContent = message;
        list.appendChild(item);
    });
    const required = Boolean(ocr?.requires_unclear_confirmation || messages.length);
    panel.classList.toggle("hidden", !required);
    if (confirm) confirm.checked = false;
}

async function loadOcrReaderPreview(docId) {
    try {
        const doc = await apiRequest(`/api/documents/${docId}`);
        if (!doc) return;
        const hindiNotice = document.getElementById("ocr-reader-hindi-notice");
        if (hindiNotice) hindiNotice.hidden = !doc.ocr_result?.hindi_language_warning;
        const title = document.getElementById("ocr-reader-current-title");
        if (title) title.textContent = `${doc.title || doc.file_name || "Medical document"} • ${doc.created_at || "Saved record"}`;
        const link = document.getElementById("ocr-reader-file-link");
        if (link) {
            link.href = "#";
            link.onclick = (event) => { event.preventDefault(); openProtectedDocumentFile(docId); };
        }
        if (doc.ocr_result) {
            const transcript = document.getElementById("ocr-reader-text");
            if (transcript && !transcript.value) transcript.value = doc.ocr_result.corrected_text || doc.ocr_result.raw_text || "";
            setOcrReaderConfidence(doc.ocr_result);
            const review = document.getElementById("ocr-reader-review-state");
            if (review) review.textContent = doc.ocr_result.is_verified ? "Transcript reviewed and saved (not medical verification)." : "Transcript needs human review against the original file.";
        }
        const image = document.getElementById("ocr-reader-preview");
        const placeholder = document.getElementById("ocr-reader-preview-placeholder");
        if (image) {
            const response = await fetch(`/api/documents/${docId}/file`, { headers: { "Authorization": `Bearer ${getToken()}` } });
            if (response.ok) {
                const blob = await response.blob();
                if (ocrReaderPreviewUrl) URL.revokeObjectURL(ocrReaderPreviewUrl);
                ocrReaderPreviewUrl = URL.createObjectURL(blob);
                if ((doc.mime_type || "").startsWith("image/")) {
                    image.src = ocrReaderPreviewUrl;
                    image.classList.remove("hidden");
                    if (placeholder) placeholder.classList.add("hidden");
                } else {
                    image.classList.add("hidden");
                    if (placeholder) placeholder.textContent = "PDF uploaded. Use 'Open file' to view the original pages.";
                    if (placeholder) placeholder.classList.remove("hidden");
                }
            }
        }
    } catch (err) {
        console.warn("Could not load OCR reader preview", err);
    }
}

async function saveOcrReaderCorrection() {
    if (!ocrReaderDocumentId) return showToast("Upload a document first.", "warning");
    const text = document.getElementById("ocr-reader-text").value.trim();
    if (!text) return showToast(t("ocr_no_text"), "warning");
    const confirm = document.getElementById("ocr-reader-confirm-unclear");
    const unclearPanel = document.getElementById("ocr-reader-unclear-fields");
    if (unclearPanel && !unclearPanel.classList.contains("hidden") && !confirm?.checked) {
        showToast(t("confirm_unclear_required"), "warning");
        return false;
    }
    try {
        const result = await apiRequest(`/api/ocr/correct/${ocrReaderDocumentId}`, {
            method: "PUT", body: JSON.stringify({ corrected_text: text, confirm_unclear_fields: Boolean(confirm?.checked) })
        });
        if (result) {
            const review = document.getElementById("ocr-reader-review-state");
            if (review) review.textContent = t("ocr_review_saved");
            return true;
        }
        return false;
    } catch (err) {
        return false;
    }
}

async function analyzeOcrReaderText() {
    if (!ocrReaderDocumentId) return showToast("Upload a document first.", "warning");
    const text = document.getElementById("ocr-reader-text").value.trim();
    if (!text) return showToast("There is no text to explain. Upload a clearer document or edit the transcript.", "warning");
    try {
        const saved = await saveOcrReaderCorrection();
        if (!saved) return;
        const result = await apiRequest(`/api/ai/process/${ocrReaderDocumentId}`, {
            method: "POST", body: JSON.stringify({ text })
        });
        if (!result) return;
        const panel = document.getElementById("ocr-reader-analysis");
        if (panel) panel.dataset.ready = "true";
        const summaryEl = document.getElementById("ocr-reader-summary");
        summaryEl.textContent = result.simplified_english || t("explanation_unavailable");
        if (typeof applyLanguageDirection === "function") applyLanguageDirection(summaryEl, "en");
        document.getElementById("ocr-reader-english").textContent = result.simplified_english || "";
        document.getElementById("ocr-reader-hindi").textContent = result.simplified_hindi || "";
        selectedPrescriptionLanguage = "en";
        document.getElementById("prescription-target-language").value = "en";
        document.querySelectorAll("[data-language-chip]").forEach(button => button.classList.toggle("active", button.dataset.languageChip === "en"));
        renderPrescriptionMedicineCards(result.medicine_cards_en || result.identified_medicines || [], "en");
        setPrescriptionStep(3);
        showToast(t("explanation_ready_check"), "warning");
        await loadAllPrescriptions();
    } catch (err) { showToast(err.message || t("explanation_unavailable"), "warning"); }
}

function togglePatientDropdown(triggerBtn) {
    if (typeof window.toggleHeaderProfileMenu === "function") {
        return window.toggleHeaderProfileMenu("patient-dropdown-menu", triggerBtn);
    }
    const m = document.getElementById("patient-dropdown-menu");
    if (m) m.classList.toggle("active");
}

/** Explicit session cleanup for the patient portal logout button. */
function handleLogout() {
    window.closeAllProfileMenus?.(false);
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    clearAuthSession();
}

async function loadTranslationLanguages() {
    const select = document.getElementById("prescription-target-language");
    const status = document.getElementById("prescription-translation-status");
    if (!select) return;
    try {
        const data = await apiRequest("/api/ai/languages");
        if (!data || !Array.isArray(data.languages)) return;
        const byCode = new Map(data.languages.map(language => [language.code, language]));
        Array.from(select.options).forEach(option => {
            const item = byCode.get(option.value);
            if (!item) return;
            option.disabled = false;
            const cleanLabel = option.textContent.replace(/ · Draft wording$/, "");
            option.textContent = `${cleanLabel} · ${t("language_draft_status")}`;
        });
        if (status) status.textContent = getLanguageReviewMessage(data.languages, select.value);
    } catch (error) {
        if (status) status.textContent = t("translation_status_check_failed");
    }
}

function getLanguageReviewMessage(languages, code) {
    const info = languages.find(item => item.code === code);
    if (info?.module3_phrase_fallback) return t("language_phrase_fallback").replace("{language}", info.name);
    return t("language_review_notice");
}

async function translateCurrentPrescription() {
    if (!ocrReaderDocumentId) return showToast("Open a saved document first.", "warning");
    const target = document.getElementById("prescription-target-language")?.value || "hi";
    const button = document.getElementById("prescription-translate-btn");
    const status = document.getElementById("prescription-translation-status");
    const box = document.getElementById("prescription-translation-output");
    const original = button ? button.innerHTML : t("btn_translate_document");
    if (button) { button.disabled = true; button.textContent = t("translation_button_working"); }
    if (status) status.textContent = t("translation_status_working");
    try {
        const result = await apiRequest(`/api/ai/translate/${ocrReaderDocumentId}`, {
            method: "POST", body: JSON.stringify({ target_language: target })
        });
        if (!result) return;
        selectedPrescriptionLanguage = target;
        const summary = document.getElementById("ocr-reader-summary");
        const activeLang = result.language_code || target;
        if (summary) {
            summary.textContent = stripPatientMarkdown(result.translated_text || t("translation_empty"));
            if (typeof applyLanguageDirection === "function") applyLanguageDirection(summary, activeLang);
        }
        renderPrescriptionMedicineCards(result.medicine_cards || [], activeLang);
        document.getElementById("prescription-translation-title").textContent = t("translation_title_pattern").replace("{language}", result.language_name);
        const translatedEl = document.getElementById("prescription-translation-text");
        translatedEl.textContent = stripPatientMarkdown(result.translated_text || t("translation_empty"));
        if (typeof applyLanguageDirection === "function") applyLanguageDirection(translatedEl, activeLang);
        document.getElementById("prescription-translation-safety").textContent = result.translation_warning
            ? t("translation_facts_note")
            : getLanguageReviewMessage((await apiRequest("/api/ai/languages"))?.languages || [], target);
        if (box) box.classList.remove("hidden");
        if (status) status.textContent = result.translation_warning ? t("translation_facts_note") : t("translation_status_done");
    } catch (error) {
        if (status) status.textContent = error.message || t("translation_status_failed");
    } finally {
        if (button) { button.disabled = false; button.innerHTML = original; }
        if (window.lucide && lucide.createIcons) lucide.createIcons();
    }
}

function copyPrescriptionTranslation() {
    const text = document.getElementById("prescription-translation-text")?.textContent || "";
    if (!text) return;
    if (!navigator.clipboard || !navigator.clipboard.writeText) {
        showToast(t("translation_copy_missing"), "warning");
        return;
    }
    navigator.clipboard.writeText(text)
        .then(() => showToast(t("translation_copy_done"), "success"))
        .catch(() => showToast(t("translation_copy_failed"), "warning"));
}

function appendPrescriptionChatMessage(role, text, language = selectedPrescriptionLanguage || currentLanguage) {
    const container = document.getElementById("ai-chat-messages");
    if (!container) return;
    const bubble = document.createElement("div");
    bubble.className = role === "user"
        ? "chat-bubble-user text-base ml-6 whitespace-pre-wrap"
        : "chat-bubble-assistant text-base text-[var(--text)] mr-6 whitespace-pre-wrap";
    if (role !== "user") {
        const label = document.createElement("strong");
        label.className = "block mb-1 text-[var(--primary)]";
        label.textContent = t("chat_assistant_label");
        bubble.appendChild(label);
    }
    const body = document.createElement("span");
    body.textContent = text;
    if (role !== "user" && typeof applyLanguageDirection === "function") {
        applyLanguageDirection(body, language);
    }
    bubble.appendChild(body);
    container.appendChild(bubble);
    container.scrollTop = container.scrollHeight;
}

async function handleAIChatSubmit(event) {
    event.preventDefault();
    const input = document.getElementById("ai-chat-input");
    const button = document.getElementById("ai-chat-send");
    const question = (input?.value || "").trim();
    if (!question) return;
    const select = document.getElementById("ai-assistant-doc-select");
    const selectedId = Number(select?.value || currentDocId || 0) || null;
    appendPrescriptionChatMessage("user", question);
    input.value = "";
    if (button) button.disabled = true;
    try {
        const result = await apiRequest("/api/ai/chat", {
            method: "POST",
            body: JSON.stringify({ question, document_id: selectedId, language: selectedPrescriptionLanguage || "en" })
        });
        appendPrescriptionChatMessage("assistant", result?.response || t("chat_retry"), result?.language || selectedPrescriptionLanguage);
    } catch (error) {
        appendPrescriptionChatMessage("assistant", error.message || t("chat_connection_error"));
    } finally {
        if (button) button.disabled = false;
        input?.focus();
    }
}

async function handlePrescriptionGuidance() {
    const record = document.getElementById("ai-assistant-doc-select");
    const focus = document.getElementById("prescription-guidance-focus");
    const button = document.getElementById("prescription-guidance-button");
    const resultBox = document.getElementById("prescription-guidance-result");
    const answer = document.getElementById("prescription-guidance-answer");
    const documentId = Number(record?.value || currentDocId || 0);
    if (!documentId) {
        showToast(t("guidance_needs_review"), "warning");
        return;
    }
    if (button) button.disabled = true;
    if (answer) answer.textContent = t("guidance_loading");
    if (resultBox) resultBox.classList.remove("hidden");
    try {
        const guidance = await apiRequest("/api/ai/guidance", {
            method: "POST",
            body: JSON.stringify({
                document_id: documentId,
                focus: focus?.value || "explain",
                language: selectedPrescriptionLanguage || "en"
            })
        });
        if (answer) {
            answer.textContent = stripPatientMarkdown(guidance?.response || t("guidance_error"));
            if (typeof applyLanguageDirection === "function") {
                applyLanguageDirection(answer, guidance?.language || selectedPrescriptionLanguage);
            }
        }
    } catch (_error) {
        if (answer) answer.textContent = t("guidance_error");
    } finally {
        if (button) button.disabled = false;
    }
}

function stripPatientMarkdown(value) {
    return String(value || "").replace(/\*\*/g, "").replace(/__/g, "").replace(/#/g, "").replace(/\x60/g, "").trim();
}

/**
 * View 2: Profile Update & Password Change Handlers
 */
async function handlePatientProfileSave(e) {
    e.preventDefault();
    const full_name = document.getElementById("prof-full-name").value.trim();
    const phone = document.getElementById("prof-phone").value.trim();
    const age = parseInt(document.getElementById("prof-age").value) || null;
    const gender = document.getElementById("prof-gender").value;
    const village = document.getElementById("prof-village").value.trim();
    const emergency_contact = document.getElementById("prof-emergency").value.trim();
    const caregiver_name = document.getElementById("prof-caregiver-name").value.trim();
    const caregiver_phone = document.getElementById("prof-caregiver-phone").value.trim();
    const caregiver_consent = Boolean(document.getElementById("prof-caregiver-consent")?.checked);

    try {
        const res = await apiRequest("/api/patient/profile", {
            method: "PUT",
            body: JSON.stringify({ full_name, phone, age, gender, village, emergency_contact, caregiver_name, caregiver_phone, caregiver_consent })
        });
        if (res) {
            showToast("Profile details updated successfully!", "success");
            await loadPatientProfileData();
        }
    } catch (e) {}
}

async function handlePatientPasswordChange(e) {
    e.preventDefault();
    const current_password = document.getElementById("prof-current-pass").value;
    const new_password = document.getElementById("prof-new-pass").value;

    try {
        const res = await apiRequest("/api/auth/change-password", {
            method: "PUT",
            body: JSON.stringify({ current_password, new_password })
        });
        if (res) {
            showToast("Password updated successfully!", "success");
            document.getElementById("patient-password-form").reset();
        }
    } catch (e) {}
}

/**
 * View 8: Language Preference Configuration (3.4)
 */
function refreshPatientVoiceSelector(lang) {
    const select = document.getElementById("patient-voice-select");
    const notice = document.getElementById("patient-voice-availability-notice");
    if (select && window.voiceAssistant) {
        window.voiceAssistant.populateVoiceSelect(select, lang || "en", notice);
    }
    const suite = document.getElementById("patient-voice-test-suite");
    if (suite && typeof window.renderSarvamVoiceTestSuite === "function" && !suite.dataset.rendered) {
        suite.dataset.rendered = "1";
        window.renderSarvamVoiceTestSuite(suite, "patient");
    }
}

function testSelectedPortalVoice() {
    const lang = selectedLanguageChoice || "en";
    const select = document.getElementById("patient-voice-select");
    if (select && select.value && window.voiceAssistant) {
        window.voiceAssistant.saveVoiceName(lang, select.value);
    }
    const sample = t("voice_sample_phrase");
    window.voiceAssistant?.speak(sample, lang, { rate: window.voiceAssistant?.getSpeechRate?.() || 1.0, cacheable: true });
}

function selectLanguageOption(lang) {
    selectedLanguageChoice = lang;
    syncLanguageUI(lang);
}

function syncLanguageUI(lang) {
    const supported = ["en", "hi", "te", "ta"];
    supported.forEach(code => {
        const card = document.getElementById(`lang-card-${code}`);
        if (!card) return;
        const selected = code === lang;
        card.classList.toggle("border-[var(--primary)]", selected);
        card.classList.toggle("bg-[var(--primary-tint)]", selected);
        card.classList.toggle("border-[var(--border)]", !selected);
        card.classList.toggle("bg-[var(--surface)]", !selected);
    });
    const flagDisplay = document.getElementById("lang-flag-display");
    const nameDisplay = document.getElementById("current-language-display-name");
    const names = {
        en: "English",
        hi: "हिंदी (Hindi)",
        te: "తెలుగు (Telugu)",
        ta: "தமிழ் (Tamil)"
    };
    if (flagDisplay) flagDisplay.innerText = (lang || "en").toUpperCase();
    if (nameDisplay) nameDisplay.innerText = names[lang] || "English";
    refreshPatientVoiceSelector(lang || "en");
}

async function saveSelectedLanguagePreference() {
    const select = document.getElementById("patient-voice-select");
    if (select && select.value && window.voiceAssistant) {
        window.voiceAssistant.saveVoiceName(selectedLanguageChoice, select.value);
    }
    await setLanguage(selectedLanguageChoice);
    refreshPatientVoiceSelector(selectedLanguageChoice);
    const names = { en: "English", hi: "Hindi", te: "Telugu", ta: "Tamil" };
    showToast(`Language updated to ${names[selectedLanguageChoice] || "English"}!`, "success");
}

function reRenderCurrentDynamicContent() {
    renderNextMedicineDue();
    if (typeof updatePatientViewHeaders === "function") updatePatientViewHeaders(activePatientView);
    if (currentAllGuides.length > 0) {
        loadHealthcareEducationGuides();
    }
    if (currentAllDocuments.length > 0) {
        loadAllPrescriptions();
    }
    if (currentAllReminders.length > 0) {
        loadAllMedicationReminders();
    }
    loadPatientRecommendations();
    loadTranslationLanguages();
    if (activePatientView === "get-help" && window.CareConnect) {
        window.CareConnect.loadPatientAssignedWorkerAndBadges();
    }
    if (activePatientView === "emergency") {
        loadFirstAidGuides();
        loadFacilities();
    }
    if (activePatientView === "health") loadSymptomTopics();
}

/**
 * Topbar Dropdown & Notifications Popover
 */
function toggleUserDropdown() {
    const m = document.getElementById("user-dropdown-menu");
    m.classList.toggle("active");
}

function toggleNotificationPopover() {
    const p = document.getElementById("notification-popover");
    p.classList.toggle("active");
}

function markAllNotificationsRead() {
    document.getElementById("notif-badge").style.display = "none";
    document.getElementById("notification-list").innerHTML = `
        <div class="p-3 text-center text-base text-[var(--text-muted)]">No unread notifications.</div>
    `;
}

/**
 * Audio Speech Synthesis Trigger
 */
function speakInstructions(lang) {
    let text = "";
    if (lang === "hi") {
        text = document.getElementById("simplified-hi-text").innerText;
    } else {
        text = document.getElementById("simplified-en-text").innerText;
    }

    if (!text || text.includes("appear after")) {
        showToast("No medical instructions available to read aloud.", "warning");
        return;
    }

    speakText(text, lang);
}

function speakText(text, lang, options = {}) {
    let decoded = text || "";
    try { decoded = decodeURIComponent(decoded); } catch (_) {}
    if (window.voiceAssistant) window.voiceAssistant.speak(decoded, lang, options);
}

/**
 * Display Upload Result Directly on Upload Page and Auto-Scroll
 */
function displayUploadResultView(doc) {
    const container = document.getElementById("upload-result-container");
    if (!container) return;

    // Show result container
    container.classList.remove("hidden");

    // 1. Original Document Preview
    const imgEl = document.getElementById("upload-preview-image");
    if (imgEl) {
        if (selectedDedicatedFile) {
            try {
                imgEl.src = URL.createObjectURL(selectedDedicatedFile);
            } catch(e) {
                imgEl.src = `/api/documents/${doc.document_id || doc.id}/file`;
            }
        } else {
            imgEl.src = `/api/documents/${doc.document_id || doc.id}/file`;
        }
    }

    // 2. Metadata Labels
    const patientName = (currentPatientProfile && currentPatientProfile.full_name) ? currentPatientProfile.full_name : "Patient";
    const nameEl = document.getElementById("upload-result-patient-name");
    if (nameEl) nameEl.textContent = patientName;

    const dateEl = document.getElementById("upload-result-date");
    if (dateEl) dateEl.textContent = new Date().toLocaleDateString();

    // 3. Extracted Tablets & Schedule
    const tabletsList = document.getElementById("upload-result-tablets-list");
    if (tabletsList) {
        const meds = (doc.ai_result && doc.ai_result.medicines) ? doc.ai_result.medicines : [];
        if (meds.length === 0) {
            tabletsList.innerHTML = `
                <div class="p-3 bg-[var(--surface)] rounded-lg border border-[var(--border)] text-base text-[var(--text-muted)]">
                    Prescription processed. Click "Go to My Prescriptions" to review details.
                </div>
            `;
        } else {
            tabletsList.innerHTML = meds.map(m => `
                <div class="p-3 bg-[var(--surface)] rounded-lg border border-[var(--border)] flex flex-col sm:flex-row sm:items-center justify-between gap-2 shadow-xs">
                    <div>
                        <div class="flex items-center gap-2">
                            <span class="w-6 h-6 rounded-lg bg-[var(--primary-tint)] text-[var(--primary)] flex items-center justify-center text-base font-bold"><i data-lucide="pill" class="w-4 h-4 text-[var(--primary)]"></i></span>
                            <h5 class="text-base font-bold text-[var(--text)]">${m.name}</h5>
                        </div>
                        <p class="text-base text-[var(--text-muted)] mt-0.5">${m.purpose ? m.purpose : 'Prescribed Medication'}</p>
                    </div>
                    <div class="flex flex-wrap items-center gap-1.5 text-base">
                        <span class="px-2 py-0.5 rounded bg-[var(--primary-tint)] text-[var(--primary)] font-bold border border-[var(--border)]">${m.frequency || 'Daily'}</span>
                        <span class="px-2 py-0.5 rounded bg-[var(--secondary-tint)] text-[var(--secondary)] font-bold border border-[var(--border)]">${m.timing || 'Not readable — confirm with doctor'}</span>
                        <span class="px-2 py-0.5 rounded bg-[var(--surface-soft)] text-[var(--text-muted)] font-medium">${m.dosage || '1 dose'}</span>
                    </div>
                </div>
            `).join("");
        }
    }

    // 4. Extracted OCR Raw Text
    const ocrEl = document.getElementById("upload-result-ocr-text");
    if (ocrEl) {
        if (doc.ocr_result && (doc.ocr_result.corrected_text || doc.ocr_result.raw_text)) {
            ocrEl.textContent = doc.ocr_result.corrected_text || doc.ocr_result.raw_text;
        } else {
            ocrEl.textContent = "Extracted text ready. See My Prescriptions for full analysis.";
        }
    }

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }

    // Smoothly scroll down to the preview section
    setTimeout(() => {
        container.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 150);
}

/**
 * Render Simple Tablets & Timing under My Prescriptions
 */
function renderPrescriptionSimpleTablets(doc) {
    if (!doc) return;

    const titleEl = document.getElementById("detail-presc-title");
    if (titleEl) titleEl.textContent = doc.title || doc.file_name || "Doctor Prescription";

    const metaEl = document.getElementById("detail-presc-meta");
    if (metaEl) metaEl.textContent = `Uploaded: ${doc.created_at || 'Recently'} • File: ${doc.file_name || 'Prescription'}`;

    const viewDocBtn = document.getElementById("detail-presc-view-doc-btn");
    if (viewDocBtn) {
        viewDocBtn.href = "#";
        viewDocBtn.onclick = (event) => {
            event.preventDefault();
            openProtectedDocumentFile(doc.id);
        };
    }

    const tabletsList = document.getElementById("tablets-simple-list");
    if (!tabletsList) return;

    const meds = (doc.ai_result && doc.ai_result.medicines) ? doc.ai_result.medicines : [];
    if (meds.length === 0) {
        tabletsList.innerHTML = `
            <div class="p-4 bg-[var(--surface-soft)] rounded-lg border border-[var(--border)] text-base text-[var(--text-muted)] text-center">
                No specific tablet instructions extracted yet. Please review the original prescription file.
            </div>
        `;
    } else {
        tabletsList.innerHTML = meds.map(m => `
            <div class="p-4 bg-[var(--surface)] rounded-lg border border-[var(--border)] shadow-xs">
                <div class="flex items-center gap-3 mb-2">
                    <span class="w-9 h-9 rounded-lg bg-[var(--primary-tint)] text-[var(--primary)] flex items-center justify-center font-bold text-base"><i data-lucide="pill" class="w-4 h-4 text-[var(--primary)]"></i></span>
                    <div>
                        <h4 class="text-base font-bold text-[var(--text)]">${escapeHtml(m.name)}</h4>
                        <p class="text-base text-[var(--text-muted)]">${escapeHtml(m.purpose ? m.purpose : 'Doctor Prescribed')}</p>
                    </div>
                </div>
                <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 mt-3 pt-3 border-t border-[var(--border)] text-base">
                    <div class="p-2 bg-[var(--surface-soft)] rounded-lg border border-[var(--border)]">
                        <span class="text-[var(--text-muted)] block font-medium">When to Take:</span>
                        <span class="font-bold text-[var(--text)] text-base">${escapeHtml(m.frequency || 'Not readable — confirm with doctor')}</span>
                    </div>
                    <div class="p-2 bg-[var(--surface-soft)] rounded-lg border border-[var(--border)]">
                        <span class="text-[var(--text-muted)] block font-medium">How to Take:</span>
                        <span class="font-bold text-[var(--secondary)] text-base">${escapeHtml(m.timing || 'Not readable — confirm with doctor')}</span>
                    </div>
                    <div class="p-2 bg-[var(--surface-soft)] rounded-lg border border-[var(--border)]">
                        <span class="text-[var(--text-muted)] block font-medium">Dosage:</span>
                        <span class="font-bold text-[var(--primary)] text-base">${escapeHtml(m.dosage || 'Not readable — confirm with doctor')}</span>
                    </div>
                </div>
            </div>
        `).join("");
    }

    const instrEl = document.getElementById("tablets-simple-instructions");
    if (instrEl) {
        if (doc.ai_result && doc.ai_result.simplified_english) {
            instrEl.textContent = doc.ai_result.simplified_english;
        } else {
            instrEl.textContent = "Take all medicines with clean drinking water as instructed above. Complete the full course as prescribed.";
        }
    }

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

/**
 * Render Complete Clinical Sheet & Tesseract OCR Information in My Prescriptions
 */
async function renderPrescriptionClinicalSheet(docId) {
    try {
        currentDocId = Number(docId);
        ocrReaderDocumentId = Number(docId);
        const doc = await apiRequest(`/api/documents/${docId}`);
        if (!doc) return;
        const workspace = document.getElementById("ocr-reader-workspace");
        if (workspace) workspace.classList.remove("hidden");
        const title = document.getElementById("ocr-reader-current-title");
        if (title) title.textContent = `${doc.title || doc.file_name || "Medical document"} • ${doc.created_at || "Saved record"}`;
        const transcript = document.getElementById("ocr-reader-text");
        if (transcript) transcript.value = doc.ocr_result ? (doc.ocr_result.corrected_text || doc.ocr_result.raw_text || "") : "";
        setOcrReaderConfidence(doc.ocr_result);
        const review = document.getElementById("ocr-reader-review-state");
        if (review) review.textContent = doc.ocr_result?.is_verified ? t("ocr_review_saved") : (doc.ocr_result ? t("transcript_unreviewed") : t("ocr_reading_failed"));
        const analysis = document.getElementById("ocr-reader-analysis");
        if (analysis) {
            analysis.dataset.ready = doc.ai_result ? "true" : "false";
            analysis.classList.toggle("hidden", !doc.ai_result);
        }
        if (doc.ai_result) {
            const baseLanguage = selectedPrescriptionLanguage === "hi" ? "hi" : "en";
            const summary = document.getElementById("ocr-reader-summary");
            if (summary) summary.textContent = doc.ai_result[`simplified_${baseLanguage}`] || doc.ai_result.simplified_english || "";
            renderPrescriptionMedicineCards(doc.ai_result[`medicine_cards_${baseLanguage}`] || doc.ai_result.identified_medicines || doc.ai_result.medicines || [], baseLanguage);
            renderClinicalEntitySummary(doc.ai_result);
            const en = document.getElementById("ocr-reader-english");
            const hi = document.getElementById("ocr-reader-hindi");
            if (en) en.textContent = doc.ai_result.simplified_english || "";
            if (hi) hi.textContent = doc.ai_result.simplified_hindi || "";
        } else {
            renderClinicalEntitySummary(null);
        }
        const translationBox = document.getElementById("prescription-translation-output");
        if (translationBox) translationBox.classList.add("hidden");
        await loadOcrReaderPreview(docId);
        renderUnclearOcrFields(doc.ocr_result);
        setPrescriptionStep(doc.ai_result ? 3 : 2);
        workspace.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
        console.error("Could not open prescription record:", err);
    }
}

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;"
    }[char]));
}

function documentTypeLabel(type) {
    const labels = {
        prescription: "document_type_prescription",
        discharge_summary: "document_type_discharge",
        medical_report: "document_type_report",
        lab_report: "document_type_lab",
        healthcare_instructions: "document_type_instructions",
        other: "document_type_other"
    };
    return t(labels[type] || "document_type_other");
}

async function openPrescriptionFromDashboard(docId) {
    switchPatientView("prescriptions");
    await renderPrescriptionClinicalSheet(docId);
}

function renderClinicalEntitySummary(aiResult) {
    const box = document.getElementById("ocr-reader-clinical-entities");
    if (!box) return;
    if (!aiResult) {
        box.classList.add("hidden");
        box.innerHTML = "";
        return;
    }
    const doctorInfo = aiResult.doctor_info || {};
    const doctorParts = [doctorInfo.doctor_name, doctorInfo.hospital, doctorInfo.document_date ? `Date: ${doctorInfo.document_date}` : "", doctorInfo.follow_up_date ? `Follow-up: ${doctorInfo.follow_up_date}` : ""].filter(Boolean);
    const symptoms = Array.isArray(aiResult.symptoms) ? aiResult.symptoms : [];
    const labs = Array.isArray(aiResult.lab_findings) ? aiResult.lab_findings : [];
    if (!doctorParts.length && !symptoms.length && !labs.length) {
        box.classList.add("hidden");
        box.innerHTML = "";
        return;
    }
    let html = `<h4 class="font-bold text-base text-[var(--text)]">${escapeHtml(t("doc_structured_details", "Extracted document details"))}</h4>`;
    if (doctorParts.length) {
        html += `<p class="text-base text-[var(--text)]"><strong>${escapeHtml(t("doc_doctor_label", "Doctor / Hospital"))}:</strong> ${escapeHtml(doctorParts.join(" · "))}</p>`;
    }
    if (symptoms.length) {
        html += `<p class="text-base text-[var(--text)]"><strong>${escapeHtml(t("doc_symptoms_label", "Symptoms noted"))}:</strong> ${escapeHtml(symptoms.join(", "))}</p>`;
    }
    if (labs.length) {
        html += `<div class="space-y-1"><strong class="text-base text-[var(--text)]">${escapeHtml(t("doc_labs_label", "Lab & vital measurements"))}:</strong><ul class="list-disc pl-5 text-base text-[var(--text)]">${labs.map(l => `<li>${escapeHtml(l.test || "")}: ${escapeHtml(l.value || "")} ${escapeHtml(l.unit || "")}</li>`).join("")}</ul></div>`;
    }
    box.innerHTML = html;
    box.classList.remove("hidden");
}



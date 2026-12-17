/**
 * VillageCare - Healthcare Worker Dashboard Logic
 * Dedicated portal for healthcare workers and health-centre staff
 */

let currentWorkerProfile = null;
let currentAllPatients = [];
let currentAllWorkerDocs = [];
let selectedRecordsPatientId = null;
let currentWorkerDocId = null;
let workerPreviewObjectUrl = null;
let searchDebounceTimer = null;
let activeWorkerView = "dashboard";
let selectedWorkerLangChoice = "en";
let workerNavDepth = 0;
let currentWorkerRoute = { view: "dashboard", fromView: null };

const WORKER_VALID_VIEWS = new Set([
    "dashboard", "profile", "patient-mgmt", "patient-reg",
    "patient-records", "rx-mgmt", "ai-trans",
    "followup", "appointments", "messages", "consultations", "emergencies", "language"
]);
const WORKER_LOGICAL_PARENTS = {
    "patient-reg": "patient-mgmt"
};

function parseWorkerHash() {
    const raw = (window.location.hash || "").replace(/^#/, "");
    if (!raw) return "dashboard";
    const view = new URLSearchParams(raw).get("view");
    return WORKER_VALID_VIEWS.has(view) ? view : "dashboard";
}

window.addEventListener("popstate", (event) => {
    workerNavDepth = Math.max(0, workerNavDepth - 1);
    const st = event?.state?.portal === "worker" ? event.state : { view: parseWorkerHash(), fromView: null };
    switchWorkerView(st.view || "dashboard", { fromView: st.fromView || null, fromHistory: true });
});

document.addEventListener("DOMContentLoaded", async () => {
    const user = getUser();
    if (!user || user.role !== "healthcare_worker") {
        window.location.href = "/";
        return;
    }

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }

    const workerVoiceSelect = document.getElementById("worker-voice-select");
    workerVoiceSelect?.addEventListener("change", () => {
        const lang = selectedWorkerLangChoice || "en";
        window.voiceAssistant?.saveVoiceName(lang, workerVoiceSelect.value);
        refreshWorkerVoiceSelector(lang);
    });

    const workerRateSlider = document.getElementById("worker-speech-rate");
    const formatWorkerRate = r => `${Number(Number(r).toFixed(2))}x`;
    const syncWorkerRateSlider = rate => {
        if (workerRateSlider) workerRateSlider.value = String(rate);
        const label = document.getElementById("worker-speech-rate-value");
        if (label) label.textContent = formatWorkerRate(rate);
    };
    syncWorkerRateSlider(window.voiceAssistant?.getSpeechRate?.() || 1.0);
    workerRateSlider?.addEventListener("input", () => {
        const rate = window.voiceAssistant?.setSpeechRate?.(workerRateSlider.value) || Number(workerRateSlider.value);
        syncWorkerRateSlider(rate);
    });
    window.addEventListener("speechRateChanged", (e) => {
        if (e?.detail?.rate) syncWorkerRateSlider(e.detail.rate);
    });
    window.voiceAssistant?.onVoicesChanged?.(() => {
        refreshWorkerVoiceSelector(selectedWorkerLangChoice || "en");
    });
    window.voiceAssistant?.fetchSarvamStatus?.().then(() => {
        refreshWorkerVoiceSelector(selectedWorkerLangChoice || "en");
    });

    selectedWorkerLangChoice = localStorage.getItem("app_lang") || "en";
    syncWorkerLanguageUI(selectedWorkerLangChoice);

    await loadWorkerProfileData();
    await loadWorkerDashboardData();
    await loadWorkerPatientsDirectory();
    await loadWorkerPrescriptions();
    await loadWorkerFollowUpAdherence();

    const initialWorkerView = parseWorkerHash();
    if (initialWorkerView !== "dashboard") {
        switchWorkerView(initialWorkerView, {
            fromView: WORKER_LOGICAL_PARENTS[initialWorkerView] || "dashboard",
            replace: true
        });
    } else {
        try {
            window.history.replaceState({ portal: "worker", view: "dashboard", fromView: null }, "", "#view=dashboard");
        } catch (_) {}
    }

    window.addEventListener("languageChanged", (e) => {
        selectedWorkerLangChoice = e.detail.lang;
        syncWorkerLanguageUI(selectedWorkerLangChoice);
        updateWorkerTopbarTitle(activeWorkerView);
        renderWorkerRecentRegistrations(currentAllPatients);
        loadWorkerPrescriptions();
        loadWorkerFollowUpAdherence();
    });
});

/**
 * Mobile Drawer Toggle
 */
let workerPreviewZoom = 1;
let workerPreviewRotation = 0;

function applyWorkerPreviewTransform() {
    const img = document.getElementById("worker-sheet-preview-img");
    if (!img) return;
    img.style.transform = `scale(${workerPreviewZoom}) rotate(${workerPreviewRotation}deg)`;
}

function zoomWorkerPreview(delta) {
    workerPreviewZoom = Math.min(2.4, Math.max(0.6, Math.round((workerPreviewZoom + delta) * 100) / 100));
    applyWorkerPreviewTransform();
}

function resetWorkerPreviewTransform() {
    workerPreviewZoom = 1;
    workerPreviewRotation = 0;
    applyWorkerPreviewTransform();
}

function rotateWorkerPreview() {
    workerPreviewRotation = (workerPreviewRotation + 90) % 360;
    applyWorkerPreviewTransform();
}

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
 * View Switcher
 */
function updateWorkerTopbarTitle(viewName) {
    const breadcrumb = document.getElementById("topbar-section-breadcrumb");
    const title = document.getElementById("topbar-section-title");
    const titles = {
        "dashboard": { b: t("nav_worker_dashboard", "Dashboard"), t: t("nav_worker_dashboard", "Worker Overview") },
        "profile": { b: t("nav_worker_profile", "My Profile"), t: t("profile_title", "Profile Management") },
        "patient-mgmt": { b: t("nav_patient_mgmt", "Patient Management"), t: t("nav_patient_mgmt", "Community Patient Management") },
        "patient-reg": { b: t("nav_patient_reg", "Registration"), t: t("um_module_patient_reg", "Patient Registration") },
        "patient-records": { b: t("nav_patient_records", "Clinical Records"), t: t("nav_patient_records", "Patient Medical Records") },
        "rx-mgmt": { b: t("nav_rx_mgmt", "Prescriptions"), t: t("nav_rx_mgmt", "Prescription Management") },
        "ai-trans": { b: t("nav_ai_trans", "Medical Translation"), t: t("nav_ai_trans", "Medical Translation") },
        "followup": { b: t("nav_followup", "Monitoring"), t: t("worker_followup_title", "Medication Adherence & Follow-Up") },
        "appointments": { b: t("nav_appointments", "Appointments"), t: t("nav_appointments", "Appointments") },
        "messages": { b: t("nav_messages", "Messages"), t: t("nav_messages", "Messages") },
        "consultations": { b: t("nav_consultations", "Consultations"), t: t("nav_consultations", "Consultations") },
        "emergencies": { b: t("nav_urgent_cases", "Urgent Cases"), t: t("nav_urgent_cases", "Urgent Cases") },
        "language": { b: t("nav_lang_settings", "Language Settings"), t: t("lang_config_title", "Language Settings") }
    };

    if (titles[viewName] && breadcrumb && title) {
        breadcrumb.innerText = titles[viewName].b;
        title.innerText = titles[viewName].t;
    }
    const backBar = document.getElementById("worker-subview-backbar");
    const backLabel = document.getElementById("worker-subview-back-label");
    if (backBar && backLabel) {
        backBar.hidden = viewName === "dashboard";
        if (viewName !== "dashboard") {
            const targetView = (currentWorkerRoute.fromView && currentWorkerRoute.fromView !== viewName)
                ? currentWorkerRoute.fromView
                : (WORKER_LOGICAL_PARENTS[viewName] || "dashboard");
            const targetTitle = titles[targetView]?.b || t("nav_worker_dashboard", "Dashboard");
            backLabel.textContent = `${t("btn_back", "Back")} · ${targetTitle}`;
        }
    }
}

function goBackWorkerView() {
    if (workerNavDepth > 0 && window.history.state?.portal === "worker") {
        window.history.back();
        return;
    }
    const fallback = (currentWorkerRoute.fromView && currentWorkerRoute.fromView !== activeWorkerView)
        ? currentWorkerRoute.fromView
        : (WORKER_LOGICAL_PARENTS[activeWorkerView] || "dashboard");
    switchWorkerView(fallback, { replace: true });
}

function switchWorkerView(viewName, options = {}) {
    if (!WORKER_VALID_VIEWS.has(viewName)) viewName = "dashboard";
    if (activeWorkerView && activeWorkerView !== viewName && typeof window.stopAllAudioPlayback === "function") {
        window.stopAllAudioPlayback();
    }
    const prevView = currentWorkerRoute.view;
    const sameView = prevView === viewName;
    let nextFromView = options.fromView !== undefined ? options.fromView : prevView;
    if (nextFromView === viewName) {
        nextFromView = WORKER_LOGICAL_PARENTS[viewName] || "dashboard";
    }
    activeWorkerView = viewName;
    currentWorkerRoute = { view: viewName, fromView: nextFromView };

    if (!options.fromHistory && !sameView) {
        const nextHash = `#view=${encodeURIComponent(viewName)}`;
        const statePayload = { portal: "worker", view: viewName, fromView: nextFromView };
        try {
            if (options.replace) window.history.replaceState(statePayload, "", nextHash);
            else {
                window.history.pushState(statePayload, "", nextHash);
                workerNavDepth += 1;
            }
        } catch (_) {
            window.location.hash = nextHash;
        }
    }

    const views = [
        "dashboard", "profile", "patient-mgmt", "patient-reg",
        "patient-records", "rx-mgmt", "ai-trans",
        "followup", "appointments", "messages", "consultations", "emergencies", "language"
    ];

    views.forEach(v => {
        const link = document.getElementById(`nav-${v}`);
        if (link) {
            if (v === viewName) {
                link.classList.add("active");
            } else {
                link.classList.remove("active");
            }
        }

        const section = document.getElementById(`view-${v}`);
        if (section) {
            if (v === viewName) {
                section.classList.add("active-view");
            } else {
                section.classList.remove("active-view");
            }
        }
    });

    updateWorkerTopbarTitle(viewName);

    const bottomKey = (viewName === "dashboard" || viewName === "patient-mgmt" || viewName === "followup")
        ? viewName
        : "more";
    document.querySelectorAll("#worker-mobile-bottom-nav [data-bottom-view]").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.bottomView === bottomKey);
    });
    toggleWorkerMoreSheet(false);
    if (window.CareConnect) {
        if (viewName === "appointments") window.CareConnect.loadWorkerAppointmentsView();
        else if (viewName === "messages") window.CareConnect.loadWorkerMessagesView();
        else if (viewName === "consultations") window.CareConnect.loadWorkerConsultationsView();
        else if (viewName === "emergencies") window.CareConnect.loadWorkerEmergenciesView();
    }

    const sidebar = document.getElementById("app-sidebar");
    if (sidebar && sidebar.classList.contains("sidebar-open")) {
        toggleMobileSidebar(false);
    }

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    window.scrollTo({ top: 0, behavior: "smooth" });
}

function toggleWorkerMoreSheet(open) {
    const sheet = document.getElementById("worker-mobile-more-sheet");
    if (!sheet) return;
    sheet.classList.toggle("active", Boolean(open));
    if (open && window.lucide?.createIcons) window.lucide.createIcons();
}

/**
 * Load Worker Profile Information
 */
async function loadWorkerProfileData() {
    try {
        const profile = await apiRequest("/api/auth/me");
        if (profile) {
            currentWorkerProfile = profile;
            const name = profile.full_name || "Health Worker";
            const initial = name.charAt(0).toUpperCase();

            document.getElementById("sidebar-worker-name").innerText = name;
            document.getElementById("sidebar-worker-code").innerText = profile.worker_code || "—";
            document.getElementById("sidebar-worker-avatar").innerText = initial;

            document.getElementById("topbar-worker-name").innerText = name;
            document.getElementById("topbar-worker-avatar").innerText = initial;
            const dropName = document.getElementById("dropdown-worker-full-name");
            const dropMeta = document.getElementById("dropdown-worker-meta");
            if (dropName) dropName.innerText = name;
            if (dropMeta) dropMeta.innerText = `${profile.qualification || 'Health Worker'} • ${profile.phc_center || 'PHC'}`;

            document.getElementById("dash-worker-name").innerText = name;
            document.getElementById("dash-worker-center-info").innerText = 
                `${profile.qualification || 'Community Health Worker'} • ${profile.phc_center || 'Primary Health Centre'} (${profile.assigned_village || 'Assigned Area'})`;

            // Profile Form
            document.getElementById("worker-profile-avatar-large").innerText = initial;
            document.getElementById("worker-card-full-name").innerText = name;
            document.getElementById("worker-card-code").innerText = profile.worker_code || "—";
            document.getElementById("worker-card-designation").innerText = profile.qualification || "Community Health Worker";
            document.getElementById("worker-card-phc").innerText = profile.phc_center || "—";
            document.getElementById("worker-card-village").innerText = profile.assigned_village || "—";

            document.getElementById("wprof-name").value = profile.full_name || "";
            document.getElementById("wprof-phone").value = profile.phone || "";
            document.getElementById("wprof-qual").value = profile.qualification || "";
            document.getElementById("wprof-phc").value = profile.phc_center || "";
            document.getElementById("wprof-village").value = profile.assigned_village || "";

            const supported = ["en", "hi", "te", "ta"];
            if (profile.preferred_language && supported.includes(profile.preferred_language)) {
                selectedWorkerLangChoice = profile.preferred_language;
                if (profile.preferred_language !== currentLanguage) {
                    await setLanguage(profile.preferred_language);
                } else {
                    syncWorkerLanguageUI(profile.preferred_language);
                }
            }
        }
    } catch (e) {
        console.error("Worker profile error:", e);
    }
}

/**
 * Load Worker Dashboard Overview
 */
async function loadWorkerDashboardData() {
    try {
        const data = await apiRequest("/api/worker/dashboard");
        if (data) {
            document.getElementById("stat-worker-patients").innerText = data.total_patients || "0";
            document.getElementById("stat-worker-docs").innerText = data.total_documents || "0";
            document.getElementById("stat-worker-schedules").innerText = data.active_schedules || "0";

            const patCount = Number(data.total_patients || 0);
            const docCount = Number(data.total_documents || 0);
            const patBadge = document.getElementById("badge-total-patients");
            if (patBadge) {
                patBadge.innerText = String(patCount);
                patBadge.hidden = patCount <= 0;
            }
            const docBadge = document.getElementById("badge-total-docs");
            if (docBadge) {
                docBadge.innerText = String(docCount);
                docBadge.hidden = docCount <= 0;
            }

            const adherenceEl = document.getElementById("stat-worker-adherence");
            if (adherenceEl) {
                try {
                    const summaries = await apiRequest("/api/reminders/adherence/weekly");
                    if (Array.isArray(summaries) && summaries.length > 0) {
                        const totalScheduled = summaries.reduce((acc, s) => acc + (s.scheduled || 0), 0);
                        const totalTaken = summaries.reduce((acc, s) => acc + (s.taken || 0), 0);
                        adherenceEl.innerText = totalScheduled > 0 ? `${Math.round((totalTaken * 100) / totalScheduled)}%` : "—";
                    } else {
                        adherenceEl.innerText = "—";
                    }
                } catch (_) {
                    adherenceEl.innerText = "—";
                }
            }

            renderRecentDocsStream(data.recent_documents || []);
        }
    } catch (e) {
        console.error("Dashboard overview error:", e);
    }
}

/**
 * Render Recent Prescriptions Activity Stream
 */
function renderRecentDocsStream(docs) {
    const container = document.getElementById("dash-recent-docs-stream");
    if (!container) return;

    if (!docs || docs.length === 0) {
        container.innerHTML = `
            <div class="empty-state py-6">
                <i data-lucide="file-text" class="w-4 h-4"></i>
                <p class="text-base text-[var(--text-muted)]">No prescription activity recorded yet.</p>
            </div>
        `;
        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
        return;
    }

    container.innerHTML = docs.map(d => `
        <div class="p-3.5 rounded-lg border border-[var(--border)] bg-[var(--surface)] hover:border-[var(--primary)] transition flex items-center justify-between gap-3">
            <div class="flex items-center gap-3 min-w-0">
                <div class="section-icon-badge ${d.status === 'processed' ? 'tone-sage' : 'tone-coral'}">
                    <i data-lucide="file-text" class="w-4 h-4"></i>
                </div>
                <div class="min-w-0">
                    <div class="flex flex-wrap items-center gap-2">
                        <span class="text-base font-bold text-[var(--text)]">${escapeWorkerHtml(d.patient_name || 'Patient')}</span>
                        <span class="badge badge-cobalt">${escapeWorkerHtml(d.patient_code)}</span>
                    </div>
                    <p class="text-base text-[var(--text-muted)] mt-0.5">${escapeWorkerHtml(d.title || d.file_name)} • ${escapeWorkerHtml(d.created_at)}</p>
                </div>
            </div>
            <span class="badge ${d.status === 'processed' ? 'badge-sage' : 'badge-coral'} shrink-0">
                ${d.status === 'processed' ? 'Instructions Ready' : 'Loaded'}
            </span>
        </div>
    `).join("");

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

/**
 * Load Community Patients Directory (View 1 & View 3)
 */
async function loadWorkerPatientsDirectory(search = "") {
    const tableBody = document.getElementById("worker-patients-table-body");
    if (tableBody && !tableBody.children.length && window.VillageCareUI?.renderSkeletonRows) {
        window.VillageCareUI.renderSkeletonRows(tableBody, 4, 8);
    }
    try {
        const url = search ? `/api/worker/patients?search=${encodeURIComponent(search)}` : "/api/worker/patients";
        const patients = await apiRequest(url);
        if (patients) {
            currentAllPatients = patients;

            // Populate dashboard mini-list
            renderDashPatientsMiniList(patients);

            // Populate View 3 table
            renderPatientMgmtTable(patients);

            // Populate View 4 recent registrations
            renderWorkerRecentRegistrations(patients);

            // Populate View 5 patient selector
            populateRecordsPatientSelector(patients);

            // Populate village filter dropdown in View 3
            populateVillageFilter(patients);
        }
    } catch (e) {
        console.error("Patients load error:", e);
    }
}

function renderDashPatientsMiniList(patients) {
    const container = document.getElementById("dash-patient-list");
    if (!container) return;

    if (!patients || patients.length === 0) {
        container.innerHTML = `<div class="p-4 text-center text-base text-[var(--text-muted)]">No matching patients found.</div>`;
        return;
    }

    container.innerHTML = patients.map((p, idx) => {
        const avatarTones = ["", "tone-teal", "tone-purple", "tone-sage"];
        const badgeTones = ["badge-cobalt", "badge-teal", "badge-purple", "badge-sage"];
        const avTone = avatarTones[idx % avatarTones.length];
        const badgeTone = badgeTones[idx % badgeTones.length];
        const ageTxt = p.age ? `, ${escapeWorkerHtml(String(p.age))} yrs` : "";
        const initial = p.full_name ? escapeWorkerHtml(p.full_name.charAt(0).toUpperCase()) : "P";
        return `
        <div onclick="openPatientRecords(${p.id})" class="worker-patient-row cursor-pointer">
            <div class="flex items-center gap-3 min-w-0">
                <div class="worker-patient-avatar ${avTone}">${initial}</div>
                <div class="min-w-0">
                    <div class="flex flex-wrap items-center gap-2">
                        <span class="text-base font-bold text-[var(--text)]">${escapeWorkerHtml(p.full_name)}${ageTxt}</span>
                        <span class="badge ${badgeTone}">${p.total_documents} Rx</span>
                    </div>
                    <p class="text-sm text-[var(--text-muted)]">${escapeWorkerHtml(p.village || "Village")} • ${escapeWorkerHtml(p.phone || "No phone")}</p>
                </div>
            </div>
            <div class="flex items-center gap-2 shrink-0" onclick="event.stopPropagation()">
                <button type="button" onclick="openPatientRecords(${p.id})" class="worker-quick-icon-btn text-sm font-semibold" title="View patient record" aria-label="View patient record">
                    <i data-lucide="folder-heart" class="w-4 h-4"></i>
                    <span>Record</span>
                </button>
                <button type="button" onclick="if(window.CareConnect && CareConnect.openWorkerMessageThread){ CareConnect.openWorkerMessageThread(${p.id}); }" class="worker-quick-icon-btn text-sm font-semibold" title="Message patient" aria-label="Message patient">
                    <i data-lucide="message-square" class="w-4 h-4"></i>
                    <span>Message</span>
                </button>
            </div>
        </div>
    `; }).join("");
    if (window.lucide && typeof lucide.createIcons === "function") lucide.createIcons();
}

function renderPatientMgmtTable(patients) {
    const tbody = document.getElementById("worker-patients-table-body");
    if (!tbody) return;

    if (!patients || patients.length === 0) {
        tbody.innerHTML = `
            <tr>
                <td colspan="8" class="text-center py-8 text-base text-[var(--text-muted)]">No registered patients found.</td>
            </tr>
        `;
        return;
    }

    tbody.innerHTML = patients.map(p => `
        <tr>
            <td class="font-bold text-[var(--primary)]">${escapeWorkerHtml(p.patient_code)}</td>
            <td class="font-semibold text-[var(--text)]">${escapeWorkerHtml(p.full_name)}</td>
            <td>${p.age || '-'} Yrs / ${p.gender || '-'}</td>
            <td>${escapeWorkerHtml(p.village || 'N/A')}</td>
            <td>${escapeWorkerHtml(p.phone || 'N/A')}</td>
            <td>
                <span class="badge ${p.total_documents > 0 ? 'badge-info' : 'badge-neutral'}">
                    ${p.total_documents} Prescriptions
                </span>
            </td>
            <td>
                <span class="badge ${p.active_reminders > 0 ? 'badge-active' : 'badge-neutral'}">
                    ${p.active_reminders} Active
                </span>
            </td>
            <td class="text-right">
                <div class="flex flex-wrap justify-end gap-2">
                    <button onclick="openPatientRecords(${p.id})" class="btn btn-outline btn-sm">
                        <i data-lucide="folder" class="w-4 h-4"></i>
                        <span>Records</span>
                    </button>
                    <button onclick="if(window.CareConnect) CareConnect.openWorkerPatientRecord(${p.id})" class="btn btn-outline btn-sm">
                        <i data-lucide="clipboard-list" class="w-4 h-4"></i>
                        <span>Clinical</span>
                    </button>
                    <button onclick="if(window.CareConnect) CareConnect.openWorkerMessageThread(${p.id})" class="btn btn-outline btn-sm">
                        <i data-lucide="message-square" class="w-4 h-4"></i>
                        <span>Message</span>
                    </button>
                </div>
            </td>
        </tr>
    `).join("");

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

function workerLanguageLabel(code) {
    return {
        en: "English",
        hi: "हिंदी (Hindi)",
        te: "తెలుగు (Telugu)",
        ta: "தமிழ் (Tamil)"
    }[code] || "English";
}

function renderWorkerRecentRegistrations(patients) {
    const tbody = document.getElementById("worker-recent-registrations-tbody");
    if (!tbody) return;

    tbody.innerHTML = patients.slice(0, 5).map(p => `
        <tr>
            <td class="font-bold text-[var(--primary)]">${escapeWorkerHtml(p.patient_code)}</td>
            <td class="font-semibold text-[var(--text)]">${escapeWorkerHtml(p.full_name)}</td>
            <td>${escapeWorkerHtml(p.village || 'N/A')}</td>
            <td>${escapeWorkerHtml(p.phone || 'N/A')}</td>
            <td>${escapeWorkerHtml(workerLanguageLabel(p.preferred_language))}</td>
        </tr>
    `).join("");
}

function populateVillageFilter(patients) {
    const select = document.getElementById("patient-mgmt-village-filter");
    if (!select) return;

    const villages = [...new Set(patients.map(p => p.village).filter(Boolean))];
    select.innerHTML = `<option value="all">All Villages</option>` + 
        villages.map(v => `<option value="${escapeWorkerHtml(v)}">${escapeWorkerHtml(v)}</option>`).join("");
}

function filterPatientMgmtByVillage() {
    const v = document.getElementById("patient-mgmt-village-filter").value;
    if (v === "all") {
        renderPatientMgmtTable(currentAllPatients);
    } else {
        const filtered = currentAllPatients.filter(p => p.village === v);
        renderPatientMgmtTable(filtered);
    }
}

function debounceDashPatientSearch() {
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = setTimeout(() => {
        const q = document.getElementById("dash-patient-search").value;
        loadWorkerPatientsDirectory(q);
    }, 250);
}

function debouncePatientMgmtSearch() {
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = setTimeout(() => {
        const q = document.getElementById("patient-mgmt-search").value;
        loadWorkerPatientsDirectory(q);
    }, 250);
}

/**
 * View 4: Register New Patient Form Handler (3.1)
 */
async function handleWorkerPatientRegister(e) {
    e.preventDefault();
    const full_name = document.getElementById("wreg-name").value.trim();
    const phone = document.getElementById("wreg-phone").value.trim();
    const age = parseInt(document.getElementById("wreg-age").value) || null;
    const gender = document.getElementById("wreg-gender").value;
    const preferred_language = document.getElementById("wreg-lang").value;
    const village = document.getElementById("wreg-village").value.trim();
    const emergency_contact = document.getElementById("wreg-emergency").value.trim();
    const password = document.getElementById("wreg-password").value;

    try {
        const res = await apiRequest("/api/worker/patients", {
            method: "POST",
            body: JSON.stringify({
                full_name,
                username: phone,
                password,
                age,
                gender,
                preferred_language,
                village,
                emergency_contact,
                phone
            })
        });

        if (res) {
            showToast(`Patient ${full_name} registered and assigned to you.`, "success");
            document.getElementById("worker-patient-reg-form").reset();
            await loadWorkerDashboardData();
            await loadWorkerPatientsDirectory();
            switchWorkerView("patient-mgmt");
        }
    } catch (e) {
        // Handled
    }
}

/**
 * View 5: Patient Medical Records Inspection & Healthcare Worker Notes
 */
function populateRecordsPatientSelector(patients) {
    const select = document.getElementById("records-patient-selector");
    if (!select) return;

    if (!patients || patients.length === 0) {
        select.innerHTML = `<option value="">No patients available</option>`;
        return;
    }

    select.innerHTML = patients.map(p => `
        <option value="${p.id}" ${selectedRecordsPatientId === p.id ? 'selected' : ''}>
            ${escapeWorkerHtml(p.full_name)} (${escapeWorkerHtml(p.patient_code)}) - ${escapeWorkerHtml(p.village || 'Village')}
        </option>
    `).join("");

    if (!selectedRecordsPatientId && patients.length > 0) {
        selectPatientForRecordsInspection(patients[0].id);
    }
}

function onRecordsPatientSelected(e) {
    const pId = parseInt(e.target.value);
    if (pId) selectPatientForRecordsInspection(pId);
}

function openPatientRecords(patientId) {
    switchWorkerView("patient-records");
    const select = document.getElementById("records-patient-selector");
    if (select) select.value = patientId;
    selectPatientForRecordsInspection(patientId);
}

async function selectPatientForRecordsInspection(patientId) {
    selectedRecordsPatientId = patientId;
    const container = document.getElementById("patient-records-file-detail");
    if (!container) return;

    try {
        const p = await apiRequest(`/api/worker/patient/${patientId}`);
        if (!p) return;

        container.innerHTML = `
            <!-- Patient Demographics Card -->
            <div class="hospital-card p-5 bg-[var(--surface-soft)] border-[var(--border)] flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                    <div class="flex items-center gap-2">
                        <h3 class="text-base font-bold text-[var(--text)]">${escapeWorkerHtml(p.full_name)}</h3>
                        <span class="badge badge-info">${escapeWorkerHtml(p.patient_code)}</span>
                    </div>
                    <p class="text-base text-[var(--text-muted)] mt-1">
                        ${escapeWorkerHtml(p.age || '-')} Yrs / ${escapeWorkerHtml(p.gender || '-')} • Village: ${escapeWorkerHtml(p.village || 'N/A')} • Phone: ${escapeWorkerHtml(p.phone || 'N/A')} • Lang: ${escapeWorkerHtml(workerLanguageLabel(p.preferred_language))}
                    </p>
                    ${p.emergency_contact ? `<p class="text-base text-[var(--danger)] mt-1"><strong>Emergency Contact:</strong> ${escapeWorkerHtml(p.emergency_contact)}</p>` : ''}
                </div>
            </div>

            <!-- Medical Documents History -->
            <div class="hospital-card p-6 space-y-4">
                <h4 class="text-base font-bold text-[var(--text)] uppercase tracking-wider flex items-center gap-2">
                    <i data-lucide="file-text" class="w-4 h-4"></i>
                    <span>Prescriptions & Medical Files (${(p.documents || []).length})</span>
                </h4>

                <div class="space-y-3">
                    ${(p.documents && p.documents.length > 0) ? p.documents.map(d => `
                        <div class="p-4 rounded-lg border border-[var(--border)] bg-[var(--surface)] flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                            <div>
                                <div class="flex flex-wrap items-center gap-2">
                                    <span class="text-base font-bold text-[var(--text)]">${escapeWorkerHtml(d.title || d.file_name)}</span>
                                    <span class="badge ${d.status === 'processed' ? 'badge-active' : 'badge-info'}">${d.status.toUpperCase()}</span>
                                </div>
                                <p class="text-base text-[var(--text-muted)] mt-0.5">Uploaded: ${escapeWorkerHtml(d.created_at)} • ${escapeWorkerHtml(d.file_name)}</p>
                                ${d.notes ? `<div class="p-3 bg-[var(--surface-soft)] rounded-lg border border-[var(--border)] mt-1.5 text-base text-[var(--text)]"><strong>Notes:</strong> ${escapeWorkerHtml(d.notes)}</div>` : ''}
                            </div>
                            <div class="flex items-center gap-2 shrink-0">
                                <button onclick="switchWorkerView('rx-mgmt'); inspectWorkerPrescription(${d.id});" class="btn btn-primary btn-sm">
                                    <span><i data-lucide="file-text" class="w-4 h-4"></i> ${t("worker_view_medicines")}</span>
                                </button>
                                <button type="button" onclick="openProtectedDocumentFile(${d.id})" class="btn btn-outline btn-sm">
                                    <span><i data-lucide="external-link" class="w-4 h-4"></i> File</span>
                                </button>
                            </div>
                        </div>
                    `).join("") : `<p class="text-base text-[var(--text-muted)] italic">No medical records uploaded for this patient yet.</p>`}
                </div>
            </div>

            <!-- Healthcare Worker Instruction Notes Form -->
            <div class="hospital-card p-6">
                <h4 class="text-base font-bold text-[var(--text)] uppercase tracking-wider mb-2 flex items-center gap-2" data-i18n="worker_home_notes">
                    <i data-lucide="edit-3" class="w-4 h-4"></i>
                    <span>Healthcare Worker Instruction Notes</span>
                </h4>
                <p class="text-base text-[var(--text-muted)] mb-3">Record clinical advice, home visit observations, and instructions for this patient.</p>
                ${p.care_notes ? `<div class="rounded-lg border border-[var(--border)] bg-[var(--surface-soft)] p-3 mb-3 text-base whitespace-pre-line">${escapeWorkerHtml(p.care_notes)}</div>` : `<p class="text-base text-[var(--text-muted)] mb-3">No visit notes recorded yet.</p>`}
                <div class="space-y-3">
                    <textarea id="worker-instruction-note" rows="3" class="form-textarea" placeholder="E.g., Visited patient at home. Advised to take antibiotic after meals with clean water..."></textarea>
                    <div class="text-right">
                        <button onclick="saveWorkerInstructionNote(${p.id})" class="btn btn-accent touch-target">
                            <i data-lucide="save" class="w-4 h-4"></i>
                            <span data-i18n="btn_save_note">Save Instruction Note</span>
                        </button>
                    </div>
                </div>
            </div>

            <!-- Share Health Guide with Patient -->
            <div class="hospital-card p-6 space-y-3">
                <h4 class="text-base font-bold text-[var(--text)] uppercase tracking-wider flex items-center gap-2">
                    <i data-lucide="book-open" class="w-4 h-4"></i>
                    <span>${escapeWorkerHtml(t("worker_share_guide_heading", "Share a health guide with this patient"))}</span>
                </h4>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <select id="worker-share-guide-select" class="form-select"><option value="">Loading guides...</option></select>
                    <input id="worker-share-guide-note" type="text" class="form-input" maxlength="500" placeholder="${escapeWorkerHtml(t("worker_guide_note_placeholder", "Optional note for the patient"))}">
                </div>
                <div class="text-right">
                    <button type="button" onclick="shareWorkerGuideWithPatient(${p.id})" class="btn btn-primary touch-target">
                        <i data-lucide="send" class="w-4 h-4"></i>
                        <span>${escapeWorkerHtml(t("worker_share_guide_btn", "Share health guide"))}</span>
                    </button>
                </div>
                <div id="worker-patient-shared-guides-list" class="space-y-2"></div>
            </div>
        `;

        populateWorkerGuideSharingOptions(p.id);
        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    } catch (e) {
        console.error("Patient details error:", e);
    }
}

function escapeWorkerHtml(value) {
    return String(value ?? "")
        .replace(/\bvillage\s+Village\s+Health\b/gi, "Village Health")
        .replace(/[&<>"']/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;"
    }[char]));
}

function workerDocumentTypeLabel(type) {
    const keys = {
        prescription: "document_type_prescription",
        discharge_summary: "document_type_discharge",
        medical_report: "document_type_report",
        lab_report: "document_type_lab",
        healthcare_instructions: "document_type_instructions",
        other: "document_type_other",
    };
    return t(keys[type] || "document_type_other");
}

async function saveWorkerInstructionNote(patientId) {
    const note = document.getElementById("worker-instruction-note").value.trim();
    if (!note) {
        showToast("Please enter an instruction note.", "warning");
        return;
    }

    try {
        const res = await apiRequest(`/api/worker/patient/${patientId}/notes?note=${encodeURIComponent(note)}`, {
            method: "POST"
        });
        if (res) {
            showToast("Instruction note recorded successfully!", "success");
            selectPatientForRecordsInspection(patientId);
        }
    } catch (e) {}
}

async function handleWorkerUploadForPatient(e) {
    if (!selectedRecordsPatientId) {
        showToast("Please select a patient first.", "warning");
        return;
    }
    const file = e.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append("file", file);
    formData.append("title", "Clinical record");
    formData.append("document_type", document.getElementById("worker-upload-doc-type")?.value || "prescription");
    formData.append("patient_id", selectedRecordsPatientId);

    try {
        const res = await apiRequest("/api/documents/upload", {
            method: "POST",
            body: formData
        });
        if (res) {
            showToast(res.ocr_result ? t("worker_upload_success") : t("worker_upload_saved_no_text"), res.ocr_result ? "success" : "warning");
            await loadWorkerDashboardData();
            await loadWorkerPrescriptions();
            if (res.document_id) {
                switchWorkerView("rx-mgmt");
                await inspectWorkerPrescription(res.document_id);
            } else {
                await selectPatientForRecordsInspection(selectedRecordsPatientId);
            }
        }
    } catch (e) {}
}

/**
 * View 6: Prescription Management
 */
async function loadWorkerPrescriptions() {
    const container = document.getElementById("worker-all-prescriptions-grid");
    if (!container) return;

    try {
        const selectedType = document.getElementById("worker-document-type-filter")?.value || "";
        const docs = await apiRequest(`/api/documents${selectedType ? `?document_type=${encodeURIComponent(selectedType)}` : ""}`);
        if (docs) {
            currentAllWorkerDocs = docs;

            if (docs.length === 0) {
                container.innerHTML = `<div class="col-span-full empty-state hospital-card"><p class="text-base text-[var(--text-muted)]">No prescriptions found.</p></div>`;
                return;
            }

            container.innerHTML = docs.map(d => `
                <div class="hospital-card p-4 flex flex-col justify-between hover:border-[var(--primary)] transition border border-[var(--border)] rounded-lg">
                    <div>
                        <div class="flex items-center justify-between mb-2">
                            <span class="badge ${d.status === 'processed' ? 'badge-active' : 'badge-info'}">
                                ${d.status.toUpperCase()}
                            </span>
                            <span class="text-base text-[var(--text-muted)]">${escapeWorkerHtml(d.created_at)}</span>
                        </div>
                        <h4 class="text-base font-bold text-[var(--text)] line-clamp-1">${escapeWorkerHtml(d.title || d.file_name)}</h4>
                        <p class="text-base font-semibold text-[var(--primary)]">${workerDocumentTypeLabel(d.document_type)}</p>
                        <p class="text-base text-[var(--primary)] font-bold mt-0.5"><i data-lucide="user" class="w-4 h-4"></i> ${escapeWorkerHtml(d.patient_name || 'Patient')} (${escapeWorkerHtml(d.patient_code || '')})</p>
                    </div>
                    <div class="pt-3 border-t-2 border-[var(--border)] mt-3 flex items-center justify-between gap-2">
                        <button onclick="inspectWorkerPrescription(${d.id})" class="btn btn-primary btn-sm flex-1">
                            <span><i data-lucide="file-text" class="w-4 h-4"></i> ${t("worker_review_medicines")}</span>
                        </button>
                    </div>
                </div>
            `).join("");

            if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
        }
    } catch (e) {}
}

async function inspectWorkerPrescription(docId) {
    try {
        const doc = await apiRequest(`/api/documents/${docId}`);
        if (!doc) return;
        currentWorkerDocId = doc.id;

        const sheet = document.getElementById("worker-rx-inspection-sheet");
        if (!sheet) return;
        sheet.classList.remove("hidden");

        const titleEl = document.getElementById("worker-sheet-doc-title");
        if (titleEl) titleEl.textContent = `${doc.title || doc.file_name || 'Prescription'} — ${doc.patient_name || 'Patient'}`;

        const metaEl = document.getElementById("worker-sheet-doc-meta");
        if (metaEl) metaEl.textContent = `Uploaded on: ${doc.created_at} • File: ${doc.file_name}`;

        const typeEl = document.getElementById("worker-sheet-doc-type");
        if (typeEl) typeEl.textContent = workerDocumentTypeLabel(doc.document_type);

        const fileLink = document.getElementById("worker-sheet-file-link");
        if (fileLink) {
            fileLink.href = "#";
            fileLink.onclick = (event) => {
                event.preventDefault();
                openProtectedDocumentFile(doc.id);
            };
        }

        const previewImg = document.getElementById("worker-sheet-preview-img");
        const previewPlaceholder = document.getElementById("worker-sheet-preview-placeholder");
        if (previewImg) {
            if (workerPreviewObjectUrl) {
                URL.revokeObjectURL(workerPreviewObjectUrl);
                workerPreviewObjectUrl = null;
            }
            if ((doc.mime_type || "").startsWith("image/")) {
                try {
                    const blob = await fetchProtectedDocumentBlob(doc.id);
                    workerPreviewObjectUrl = URL.createObjectURL(blob);
                    previewImg.src = workerPreviewObjectUrl;
                    previewImg.classList.remove("hidden");
                    if (previewPlaceholder) previewPlaceholder.classList.add("hidden");
                } catch (_) {
                    previewImg.classList.add("hidden");
                    if (previewPlaceholder) {
                        previewPlaceholder.textContent = "Preview could not be loaded. Use View original.";
                        previewPlaceholder.classList.remove("hidden");
                    }
                }
            } else {
                previewImg.classList.add("hidden");
                if (previewPlaceholder) {
                    previewPlaceholder.textContent = "PDF uploaded. Use View original to inspect pages.";
                    previewPlaceholder.classList.remove("hidden");
                }
            }
        }

        // Prescribed Tablets
        const tabletsList = document.getElementById("worker-sheet-tablets-list");
        const meds = (doc.ai_result && doc.ai_result.medicines) ? doc.ai_result.medicines : [];
        if (tabletsList) {
            if (meds.length === 0) {
                tabletsList.innerHTML = `<p class="p-3 bg-[var(--surface-soft)] border border-[var(--border)] rounded-lg text-base text-[var(--text-muted)]">${escapeWorkerHtml(t("worker_no_medicine_schedule"))}</p>`;
            } else {
                tabletsList.innerHTML = meds.map(m => `
                    <div class="p-3 bg-[var(--surface)] border border-[var(--border)] rounded-lg text-base space-y-1">
                        <div class="flex items-center justify-between font-bold text-[var(--text)]">
                            <span><i data-lucide="pill" class="w-4 h-4"></i> ${escapeWorkerHtml(m.name)}</span>
                            <span class="px-2 py-0.5 bg-[var(--primary-tint)] text-[var(--primary)] border border-[var(--border)]">${escapeWorkerHtml(m.dosage || '1 tablet')}</span>
                        </div>
                        <div class="text-[var(--text-muted)]"><i data-lucide="clock" class="w-4 h-4"></i> <strong>Timing:</strong> ${escapeWorkerHtml(m.frequency || 'As advised')} (${escapeWorkerHtml(m.timing || 'After food')})</div>
                    </div>
                `).join("");
            }
            const ai = doc.ai_result || {};
            const extraParts = [];
            const di = ai.doctor_info || {};
            const docLabelParts = [di.doctor_name, di.hospital, di.document_date ? `Date: ${di.document_date}` : "", di.follow_up_date ? `Follow-up: ${di.follow_up_date}` : ""].filter(Boolean);
            if (docLabelParts.length) extraParts.push(`<p><strong>${escapeWorkerHtml(t("doc_doctor_label", "Doctor / Hospital"))}:</strong> ${escapeWorkerHtml(docLabelParts.join(" · "))}</p>`);
            if (Array.isArray(ai.symptoms) && ai.symptoms.length) extraParts.push(`<p><strong>${escapeWorkerHtml(t("doc_symptoms_label", "Symptoms noted"))}:</strong> ${escapeWorkerHtml(ai.symptoms.join(", "))}</p>`);
            if (Array.isArray(ai.lab_findings) && ai.lab_findings.length) {
                extraParts.push(`<p><strong>${escapeWorkerHtml(t("doc_labs_label", "Lab & vital measurements"))}:</strong> ${ai.lab_findings.map(l => escapeWorkerHtml(`${l.test}: ${l.value} ${l.unit || ""}`)).join(" · ")}</p>`);
            }
            if (extraParts.length) {
                tabletsList.innerHTML += `<div class="p-3 bg-[var(--surface-soft)] border border-[var(--border)] rounded-lg text-base space-y-1">${extraParts.join("")}</div>`;
            }
        }

        // OCR Extracted Text
        const ocrTextEl = document.getElementById("worker-sheet-ocr-raw-text");
        const ocrConfEl = document.getElementById("worker-sheet-ocr-confidence");
        if (doc.ocr_result) {
            const hindiNotice = document.getElementById("worker-hindi-notice");
            if (hindiNotice) hindiNotice.hidden = !doc.ocr_result.hindi_language_warning;
            const raw = doc.ocr_result.corrected_text || doc.ocr_result.raw_text || "";
            if (ocrTextEl) ocrTextEl.value = raw;
            const structured = doc.ocr_result.structured_result;
            const hasUnclear = Boolean(doc.ocr_result.is_unclear || doc.ocr_result.requires_unclear_confirmation || structured?.unreadable?.length);
            const verifiedBy = doc.ocr_result.verified_by_role ? ` (Reviewed by ${doc.ocr_result.verified_by_role})` : "";
            if (ocrConfEl) {
                ocrConfEl.textContent = doc.ocr_result.is_verified
                    ? `${t("ocr_clear")}${verifiedBy}`
                    : (hasUnclear ? t("ocr_check_carefully") : `${t("ocr_clear")} — review before saving`);
                ocrConfEl.className = `ocr-confidence-text ${hasUnclear && !doc.ocr_result.is_verified ? "is-unavailable" : "is-clear"}`;
            }
            if (tabletsList && meds.length === 0 && structured?.medicines?.length) {
                tabletsList.innerHTML = structured.medicines.map(m => {
                    const status = String(m.readability_status || "clear").toLowerCase();
                    const badgeClass = status === "clear" ? "badge-success" : (status === "unreadable" ? "badge-danger" : "badge-warning");
                    const label = m.medicine_name || m.name || "Unreadable medicine";
                    return `
                        <div class="p-3 bg-[var(--surface)] border border-[var(--border)] rounded-lg text-base space-y-1">
                            <div class="flex flex-wrap items-center justify-between gap-2 font-bold text-[var(--text)]">
                                <span><i data-lucide="pill" class="w-4 h-4"></i> ${escapeWorkerHtml(label)}</span>
                                <span class="badge ${badgeClass}">${escapeWorkerHtml(status.toUpperCase())}</span>
                            </div>
                            ${m.exact_text_observed ? `<div class="text-sm text-[var(--text-muted)]"><strong>Observed:</strong> ${escapeWorkerHtml(m.exact_text_observed)}</div>` : ""}
                            ${m.dosage || m.frequency || m.timing ? `<div class="text-[var(--text-muted)]">${escapeWorkerHtml([m.dosage, m.frequency, m.timing, m.duration].filter(Boolean).join(" · "))}</div>` : ""}
                            ${m.uncertainty_reason ? `<div class="text-sm text-[var(--warn-text)]"><strong>Check:</strong> ${escapeWorkerHtml(m.uncertainty_reason)}</div>` : ""}
                        </div>
                    `;
                }).join("");
            }
        } else {
            const hindiNotice = document.getElementById("worker-hindi-notice");
            if (hindiNotice) hindiNotice.hidden = true;
            if (ocrTextEl) ocrTextEl.value = "";
            if (ocrConfEl) ocrConfEl.textContent = t("ocr_quality_unavailable");
        }

        const aiBox = document.getElementById("worker-sheet-ai-summary");
        const aiEn = document.getElementById("worker-sheet-ai-en");
        const aiHi = document.getElementById("worker-sheet-ai-hi");
        if (aiBox && aiEn && aiHi) {
            if (doc.ai_result && (doc.ai_result.simplified_english || doc.ai_result.simplified_hindi)) {
                aiEn.textContent = doc.ai_result.simplified_english || "";
                aiHi.textContent = doc.ai_result.simplified_hindi || "";
                aiBox.classList.remove("hidden");
            } else {
                aiBox.classList.add("hidden");
            }
        }

        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
        sheet.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
        console.error("Worker prescription inspect error:", err);
    }
}

async function analyzeWorkerPrescriptionWithVision() {
    if (!currentWorkerDocId) return;
    const ok = window.confirm("Analyze this prescription image directly with OpenAI Vision? Uncertain fields will still require healthcare worker verification.");
    if (!ok) return;
    const btn = document.getElementById("worker-vision-btn");
    const orig = btn ? btn.innerHTML : "";
    if (btn) {
        btn.disabled = true;
        btn.textContent = "Analyzing...";
    }
    try {
        const res = await apiRequest(`/api/documents/${currentWorkerDocId}/analyze-vision?vision_consent=true`, { method: "POST" });
        if (res) {
            showToast(res.message || t("ocr_reading_done"), res.requires_unclear_confirmation ? "warning" : "success");
            await inspectWorkerPrescription(currentWorkerDocId);
        }
    } catch (err) {
        showToast(err?.message || t("ocr_reading_failed"), "warning");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = orig;
        }
        if (window.lucide && lucide.createIcons) lucide.createIcons();
    }
}

async function retryWorkerPrescriptionOcr() {
    if (!currentWorkerDocId) return;
    try {
        const res = await apiRequest(`/api/ocr/process/${currentWorkerDocId}`, { method: "POST" });
        if (res) {
            showToast(t("ocr_reading_done"), "success");
            await inspectWorkerPrescription(currentWorkerDocId);
        }
    } catch (_) {}
}

async function saveAndExplainWorkerPrescription() {
    if (!currentWorkerDocId) return;
    const textEl = document.getElementById("worker-sheet-ocr-raw-text");
    const reviewedText = (textEl?.value || "").trim();
    if (!reviewedText) {
        showToast(t("ocr_no_text"), "warning");
        return;
    }
    try {
        await apiRequest(`/api/ocr/correct/${currentWorkerDocId}`, {
            method: "PUT",
            body: JSON.stringify({ corrected_text: reviewedText, confirm_unclear_fields: true })
        });
        const ai = await apiRequest(`/api/ai/process/${currentWorkerDocId}`, {
            method: "POST",
            body: JSON.stringify({ text: reviewedText })
        });
        if (ai) {
            showToast("Reviewed text saved and patient instructions generated.", "success");
            await loadWorkerDashboardData();
            await loadWorkerPrescriptions();
            await inspectWorkerPrescription(currentWorkerDocId);
            if (selectedRecordsPatientId) {
                await selectPatientForRecordsInspection(selectedRecordsPatientId);
            }
        }
    } catch (_) {}
}

async function triggerWorkerAISimplification(docId) {
    try {
        const ocr = await apiRequest(`/api/ocr/process/${docId}`, { method: "POST" });
        const reviewedText = (ocr?.corrected_text || ocr?.raw_text || "").trim();
        if (reviewedText) {
            await apiRequest(`/api/ocr/correct/${docId}`, {
                method: "PUT",
                body: JSON.stringify({ corrected_text: reviewedText, confirm_unclear_fields: true })
            });
        }
        const res = await apiRequest(`/api/ai/process/${docId}`, { method: "POST" });
        if (res) {
            showToast("AI medical simplification complete!", "success");
            await loadWorkerDashboardData();
            await loadWorkerPrescriptions();
            if (selectedRecordsPatientId) {
                await selectPatientForRecordsInspection(selectedRecordsPatientId);
            }
        }
    } catch (e) {}
}

/**
 * View 7: Medical Translation Support Tool
 */
function loadSampleTextIntoTrans() {
    document.getElementById("ai-trans-input-text").value = 
        "Rx: Tab Paracetamol 500mg 1-0-1 TDS pc 5 days for fever.\nCap Amoxicillin 500mg BD pc 5 days.\nTab Pantoprazole 40mg OD ac (empty stomach) 5 days.";
    document.getElementById("worker-sample-record-note")?.classList.remove("hidden");
}

async function runWorkerAITranslation() {
    const text = document.getElementById("ai-trans-input-text").value.trim();
    const target_language = document.getElementById("worker-trans-target-lang")?.value || "hi";
    if (!text) {
        showToast("Please enter medical text to simplify.", "warning");
        return;
    }

    try {
        const res = await apiRequest("/api/ai/quick-simplify", {
            method: "POST",
            body: JSON.stringify({ text, target_language })
        });

        if (res) {
            renderWorkerAITransResults(res, target_language);
            showToast("Prescription simplified and translated!", "success");
        }
    } catch (e) {}
}

function speakWorkerSummary(lang) {
    const id = lang === "hi" ? "worker-sheet-ai-hi" : "worker-sheet-ai-en";
    const text = document.getElementById(id)?.textContent?.trim() || "";
    if (!text) return;
    window.voiceAssistant?.speak(text, lang || currentLanguage || "en");
}

function renderWorkerAITransResults(ai, selectedTarget = "hi") {
    const container = document.getElementById("worker-ai-trans-results");
    if (!container) return;

    const targetCode = ai.language_code || selectedTarget || "hi";
    const targetTitle = ai.language_name ? `${ai.language_name} (${targetCode.toUpperCase()})` : "Translated Instructions";
    const translatedBody = ai.translated_text || (targetCode === "hi" ? ai.simplified_hindi : ai.simplified_english) || "";

    container.innerHTML = `
        <div class="hospital-card p-6 space-y-5">
            <div class="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[var(--border)]">
                <h4 class="text-base font-bold text-[var(--text)]">Simplified Instructions for Patient</h4>
                <button type="button" onclick="window.print()" class="btn btn-outline btn-sm">
                    <i data-lucide="printer" class="w-4 h-4"></i>
                    <span>Print Instruction Slip</span>
                </button>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div class="p-4 bg-[var(--surface-soft)] rounded-lg border border-[var(--border)] space-y-2">
                    <div class="flex flex-wrap items-center justify-between gap-2">
                        <span class="text-base font-bold text-[var(--primary)]">Plain English Instructions</span>
                        <div class="flex flex-wrap items-center gap-2">
                            <button type="button" class="btn btn-outline btn-sm worker-trans-listen" data-speech-text="${escapeWorkerHtml(ai.simplified_english)}" data-speech-lang="en"><i data-lucide="volume-2" class="w-4 h-4"></i> <span>${escapeWorkerHtml(t("listen", "Listen"))}</span></button>
                            <button type="button" class="btn btn-outline btn-sm audio-stop-btn" onclick="stopAllAudioPlayback()"><i data-lucide="square" class="w-4 h-4"></i> <span>${escapeWorkerHtml(t("btn_stop", "Stop"))}</span></button>
                        </div>
                    </div>
                    <p class="text-base text-[var(--text)] whitespace-pre-line leading-relaxed">${escapeWorkerHtml(ai.simplified_english)}</p>
                </div>
                <div class="p-4 bg-[var(--surface-soft)] rounded-lg border border-[var(--border)] space-y-2">
                    <div class="flex flex-wrap items-center justify-between gap-2">
                        <span class="text-base font-bold text-[var(--secondary)]">${escapeWorkerHtml(targetTitle)}</span>
                        <div class="flex flex-wrap items-center gap-2">
                            <button type="button" class="btn btn-outline btn-sm worker-trans-listen" data-speech-text="${escapeWorkerHtml(translatedBody)}" data-speech-lang="${escapeWorkerHtml(targetCode)}"><i data-lucide="volume-2" class="w-4 h-4"></i> <span>${escapeWorkerHtml(t("listen", "Listen"))}</span></button>
                            <button type="button" class="btn btn-outline btn-sm audio-stop-btn" onclick="stopAllAudioPlayback()"><i data-lucide="square" class="w-4 h-4"></i> <span>${escapeWorkerHtml(t("btn_stop", "Stop"))}</span></button>
                        </div>
                    </div>
                    <p class="text-base text-[var(--text)] whitespace-pre-line leading-relaxed">${escapeWorkerHtml(translatedBody)}</p>
                </div>
            </div>
        </div>
    `;
    container.querySelectorAll(".worker-trans-listen").forEach(btn => {
        btn.addEventListener("click", () => window.voiceAssistant?.speak(btn.dataset.speechText || "", btn.dataset.speechLang || "en"));
    });
    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

/**
 * View 8: Health Education Materials
 */
async function loadWorkerHealthEducation() {
    const container = document.getElementById("worker-health-edu-grid");
    if (!container) return;

    try {
        const guides = await apiRequest("/api/healthcare/content");
        if (guides) {
            container.innerHTML = guides.map(g => {
                const title = currentLanguage === "hi" ? g.title_hi : g.title_en;
                const content = currentLanguage === "hi" ? g.content_hi : g.content_en;

                return `
                    <div class="hospital-card p-5 flex flex-col justify-between">
                        <div>
                            <span class="text-base font-bold uppercase tracking-wider text-[var(--primary)] bg-[var(--primary-tint)] px-2.5 py-0.5 rounded-lg border border-[var(--border)]">
                                ${g.category.replace('_', ' ')}
                            </span>
                            <h4 class="text-base font-bold text-[var(--text)] mt-2 mb-1.5">${title}</h4>
                            <p class="text-base text-[var(--text)] leading-relaxed">${content}</p>
                        </div>
                    </div>
                `;
            }).join("");
            if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
        }
    } catch (e) {}
}

/**
 * View 9: Follow-Up Monitoring
 */
async function loadWorkerFollowUpAdherence() {
    const tbody = document.getElementById("worker-followup-table-body");
    if (!tbody) return;

    try {
        const followUps = await apiRequest("/api/reminders/follow-up");
        const bellBadge = document.getElementById("worker-reminder-bell-badge");
        if (bellBadge) {
            const count = Array.isArray(followUps) ? followUps.length : 0;
            bellBadge.textContent = String(count);
            bellBadge.hidden = count <= 0;
        }
        if (followUps && followUps.length > 0) {
            tbody.innerHTML = followUps.map(patient => `
                <tr>
                    <td class="font-bold text-[var(--primary)]">${escapeWorkerHtml(patient.patient_code || "")}</td>
                    <td class="font-semibold text-[var(--text)]">${escapeWorkerHtml(patient.patient_name)}</td>
                    <td>${escapeWorkerHtml(patient.village || "")}</td>
                    <td>${escapeWorkerHtml(t("worker_missed_doses").replace("{count}", patient.missed_doses))}</td>
                    <td>${escapeWorkerHtml(String(patient.adherence_percentage))}%</td>
                    <td>${escapeWorkerHtml(t("worker_followup_required"))}</td>
                    <td class="text-right">
                        <button onclick="openWorkerPatient(${patient.patient_id})" class="btn btn-outline btn-sm">
                            ${escapeWorkerHtml(t("worker_open_patient"))}
                        </button>
                    </td>
                </tr>
            `).join("");
        } else {
            tbody.innerHTML = `<tr><td colspan="7" class="text-center py-6 text-base text-[var(--text-muted)]">${escapeWorkerHtml(t("worker_no_missed_followups"))}</td></tr>`;
        }
        if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    } catch (e) {}
}

function openWorkerPatient(patientId) {
    openPatientRecords(patientId);
}

async function populateWorkerGuideSharingOptions(patientId) {
    const select = document.getElementById("worker-share-guide-select");
    const list = document.getElementById("worker-patient-shared-guides-list");
    try {
        const [guides, shared] = await Promise.all([
            apiRequest("/api/healthcare/content").catch(() => []),
            apiRequest(`/api/worker/shared-guides?patient_id=${patientId}`).catch(() => []),
        ]);
        if (select && Array.isArray(guides)) {
            select.innerHTML = guides.map(g => `<option value="${g.id}">${escapeWorkerHtml(g.title_en)}</option>`).join("") || `<option value="">No guides available</option>`;
        }
        if (list && Array.isArray(shared)) {
            list.innerHTML = shared.map(s => `<div class="p-2 rounded border border-[var(--border)] bg-[var(--surface-soft)] text-base"><strong>${escapeWorkerHtml(s.title_en)}</strong>${s.note ? ` — ${escapeWorkerHtml(s.note)}` : ""}</div>`).join("");
        }
    } catch (_) {}
}

async function shareWorkerGuideWithPatient(patientId) {
    const select = document.getElementById("worker-share-guide-select");
    const noteEl = document.getElementById("worker-share-guide-note");
    const contentId = parseInt(select?.value || "0", 10);
    if (!contentId) return;
    const res = await apiRequest(`/api/worker/patients/${patientId}/share-guide`, {
        method: "POST",
        body: JSON.stringify({ content_id: contentId, note: noteEl ? noteEl.value.trim() : "" })
    });
    if (res) {
        showToast(t("worker_shared_success", "Health guide shared with patient."), "success");
        if (noteEl) noteEl.value = "";
        await populateWorkerGuideSharingOptions(patientId);
    }
}

/**
 * View 2: Worker Profile Save Handlers
 */
async function handleWorkerProfileSave(e) {
    e.preventDefault();
    const full_name = document.getElementById("wprof-name").value.trim();
    const phone = document.getElementById("wprof-phone").value.trim();
    const qualification = document.getElementById("wprof-qual").value.trim();
    const phc_center = document.getElementById("wprof-phc").value.trim();
    const assigned_village = document.getElementById("wprof-village").value.trim();

    try {
        const res = await apiRequest("/api/auth/profile", {
            method: "PUT",
            body: JSON.stringify({ full_name, phone, qualification, phc_center, assigned_village })
        });
        if (res) {
            showToast("Worker profile updated successfully!", "success");
            await loadWorkerProfileData();
        }
    } catch (e) {}
}

async function handleWorkerPasswordChange(e) {
    e.preventDefault();
    const current_password = document.getElementById("wprof-current-pass").value;
    const new_password = document.getElementById("wprof-new-pass").value;

    try {
        const res = await apiRequest("/api/auth/change-password", {
            method: "PUT",
            body: JSON.stringify({ current_password, new_password })
        });
        if (res) {
            showToast("Password updated successfully!", "success");
            document.getElementById("worker-password-form").reset();
        }
    } catch (e) {}
}

/**
 * View 10: Worker Language Settings (3.4)
 */
function refreshWorkerVoiceSelector(lang) {
    const select = document.getElementById("worker-voice-select");
    const notice = document.getElementById("worker-voice-availability-notice");
    if (select && window.voiceAssistant) {
        window.voiceAssistant.populateVoiceSelect(select, lang || "en", notice);
    }
    const suite = document.getElementById("worker-voice-test-suite");
    if (suite && typeof window.renderSarvamVoiceTestSuite === "function" && !suite.dataset.rendered) {
        suite.dataset.rendered = "1";
        window.renderSarvamVoiceTestSuite(suite, "worker");
    }
}

function testSelectedWorkerVoice() {
    const lang = selectedWorkerLangChoice || "en";
    const select = document.getElementById("worker-voice-select");
    if (select && select.value && window.voiceAssistant) {
        window.voiceAssistant.saveVoiceName(lang, select.value);
    }
    const sample = t("voice_sample_phrase");
    window.voiceAssistant?.speak(sample, lang, { rate: window.voiceAssistant?.getSpeechRate?.() || 1.0, cacheable: true });
}

function selectWorkerLanguage(lang) {
    selectedWorkerLangChoice = lang;
    syncWorkerLanguageUI(lang);
}

function syncWorkerLanguageUI(lang) {
    const supported = ["en", "hi", "te", "ta"];
    const activeLang = supported.includes(lang) ? lang : "en";
    supported.forEach(code => {
        const card = document.getElementById(`wlang-card-${code}`);
        const radio = document.getElementById(`wradio-${code}`);
        const isSelected = code === activeLang;
        if (radio) radio.checked = isSelected;
        if (card) {
            card.classList.toggle("border-[var(--primary)]", isSelected);
            card.classList.toggle("bg-[var(--primary-tint)]", isSelected);
            card.classList.toggle("border-[var(--border)]", !isSelected);
            card.classList.toggle("bg-[var(--surface)]", !isSelected);
        }
    });

    const nameDisplay = document.getElementById("worker-current-lang-name");
    const flagDisplay = document.getElementById("worker-lang-flag");
    if (nameDisplay) nameDisplay.innerText = workerLanguageLabel(activeLang);
    if (flagDisplay) flagDisplay.innerText = activeLang.toUpperCase();
    refreshWorkerVoiceSelector(activeLang);
}

async function saveWorkerLanguagePreference() {
    const select = document.getElementById("worker-voice-select");
    if (select && select.value && window.voiceAssistant) {
        window.voiceAssistant.saveVoiceName(selectedWorkerLangChoice, select.value);
    }
    await setLanguage(selectedWorkerLangChoice);
    if (currentWorkerProfile) currentWorkerProfile.preferred_language = selectedWorkerLangChoice;
    syncWorkerLanguageUI(selectedWorkerLangChoice);
    showToast(`Language updated to ${workerLanguageLabel(selectedWorkerLangChoice)}!`, "success");
}

function toggleWorkerDropdown(triggerBtn) {
    if (typeof window.toggleHeaderProfileMenu === "function") {
        return window.toggleHeaderProfileMenu("worker-dropdown-menu", triggerBtn);
    }
    const m = document.getElementById("worker-dropdown-menu");
    if (m) m.classList.toggle("active");
}



/**
 * VillageCare - Hospital Admin Dashboard Logic
 * Full management of Users (3.1 Patient Reg, 3.2 Worker Reg, 3.3 Profile, 3.4 Language),
 * Medical Records, Healthcare Content, Analytics & System Audit Logs.
 */

let currentAdminProfile = null;
let currentAdminStats = null;
let currentAllPatients = [];
let currentAllWorkers = [];
let currentAllLogs = [];
let currentAllGuides = [];
let activeAdminView = "dashboard";
let selectedAdminLangChoice = "en";
let currentAdminFacilities = [];
let editingFacilityId = null;
let editingGuideId = null;
let recommendationRules = {};
let adminNavDepth = 0;
let currentAdminRoute = { view: "dashboard", fromView: null };

const ADMIN_VALID_VIEWS = new Set([
    "dashboard", "user-mgmt", "patient-reg", "worker-reg",
    "profile", "language-config", "patient-mgmt", "worker-mgmt",
    "content-mgmt", "facilities", "appointments", "emergencies", "communications",
    "system-logs"
]);
const ADMIN_LOGICAL_PARENTS = {
    "patient-reg": "user-mgmt",
    "worker-reg": "user-mgmt"
};

function parseAdminHash() {
    const raw = (window.location.hash || "").replace(/^#/, "");
    if (!raw) return "dashboard";
    const view = new URLSearchParams(raw).get("view");
    return ADMIN_VALID_VIEWS.has(view) ? view : "dashboard";
}

window.addEventListener("popstate", (event) => {
    adminNavDepth = Math.max(0, adminNavDepth - 1);
    const st = event?.state?.portal === "admin" ? event.state : { view: parseAdminHash(), fromView: null };
    switchAdminView(st.view || "dashboard", { fromView: st.fromView || null, fromHistory: true });
});

document.addEventListener("DOMContentLoaded", async () => {
    const user = getUser();
    if (!user || user.role !== "admin") {
        window.location.href = "/";
        return;
    }

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }

    selectedAdminLangChoice = localStorage.getItem("app_lang") || "en";
    syncAdminLanguageUI(selectedAdminLangChoice);

    await loadAdminProfileData();
    await loadAdminOverviewStats();
    await loadAdminWorkersData();
    await loadAdminPatientsData();
    await loadAdminPasswordResetRequests();
    await loadAdminHealthcareContent();
    await loadRecommendationRules();
    await loadAdminSystemLogs();
    await loadAdminOcrStatus();
    await loadAdminFacilities();

    const initialAdminView = parseAdminHash();
    if (initialAdminView !== "dashboard") {
        switchAdminView(initialAdminView, {
            fromView: ADMIN_LOGICAL_PARENTS[initialAdminView] || "dashboard",
            replace: true
        });
    } else {
        try {
            window.history.replaceState({ portal: "admin", view: "dashboard", fromView: null }, "", "#view=dashboard");
        } catch (_) {}
    }

    window.addEventListener("languageChanged", (e) => {
        selectedAdminLangChoice = e.detail.lang;
        syncAdminLanguageUI(selectedAdminLangChoice);
        loadAdminHealthcareContent();
        loadAdminOcrStatus();
        renderAdminVisualCharts();
    });
});

async function loadAdminOcrStatus() {
    const status = document.getElementById("admin-ocr-status");
    const visionStatus = document.getElementById("admin-vision-status");
    if (!status && !visionStatus) return;
    try {
        const response = await fetch("/health", { cache: "no-store" });
        const health = await response.json();
        if (status) {
            if (!health.ocr_available) {
                status.textContent = t("admin_ocr_setup_needed");
            } else {
                const languages = health.ocr_languages || [];
                status.textContent = t("admin_ocr_ready")
                    .replace("{version}", health.ocr_version || t("admin_ocr_version_unknown"))
                    .replace("{languages}", languages.join(", ") || t("admin_ocr_languages_unknown"));
                if (!languages.includes("hin")) status.textContent += ` ${t("admin_ocr_hindi_missing")}`;
            }
        }
        const vision = await apiRequest("/api/admin/vision-status", { cache: "no-store" });
        if (visionStatus && vision) {
            const engineLabel = (!vision.available && vision.engine_name === "Tesseract")
                ? "Cloud / Ollama vision provider"
                : (vision.engine_name || t("admin_vision_unavailable"));
            visionStatus.textContent = t("admin_vision_status")
                .replace("{engine}", engineLabel)
                .replace("{status}", vision.available ? t("admin_vision_available") : t("admin_vision_unavailable"));
        }
    } catch (_error) {
        if (status) status.textContent = t("admin_ocr_error");
        if (visionStatus) visionStatus.textContent = t("admin_vision_error");
    }
}

/**
 * Mobile Sidebar Drawer Toggle
 */
function toggleMobileSidebar(forceOpen = null) {
    if (window.VillageCareUI && typeof window.VillageCareUI.toggleSidebarDrawer === "function") {
        window.VillageCareUI.toggleSidebarDrawer(forceOpen);
        return;
    }
    const sidebar = document.getElementById("app-sidebar");
    const backdrop = document.getElementById("sidebar-backdrop");
    if (sidebar && backdrop) {
        sidebar.classList.toggle("sidebar-open");
        backdrop.classList.toggle("active");
    }
}

/**
 * View Switcher for All Admin Views & Submodules
 */
function goBackAdminView() {
    if (adminNavDepth > 0 && window.history.state?.portal === "admin") {
        window.history.back();
        return;
    }
    const fallback = (currentAdminRoute.fromView && currentAdminRoute.fromView !== activeAdminView)
        ? currentAdminRoute.fromView
        : (ADMIN_LOGICAL_PARENTS[activeAdminView] || "dashboard");
    switchAdminView(fallback, { replace: true });
}

function switchAdminView(viewName, options = {}) {
    if (!ADMIN_VALID_VIEWS.has(viewName)) viewName = "dashboard";
    const prevView = currentAdminRoute.view;
    const sameView = prevView === viewName;
    let nextFromView = options.fromView !== undefined ? options.fromView : prevView;
    if (nextFromView === viewName) {
        nextFromView = ADMIN_LOGICAL_PARENTS[viewName] || "dashboard";
    }
    activeAdminView = viewName;
    currentAdminRoute = { view: viewName, fromView: nextFromView };

    if (!options.fromHistory && !sameView) {
        const nextHash = `#view=${encodeURIComponent(viewName)}`;
        const statePayload = { portal: "admin", view: viewName, fromView: nextFromView };
        try {
            if (options.replace) window.history.replaceState(statePayload, "", nextHash);
            else {
                window.history.pushState(statePayload, "", nextHash);
                adminNavDepth += 1;
            }
        } catch (_) {
            window.location.hash = nextHash;
        }
    }

    // Sidebar active highlighting
    document.querySelectorAll("#app-sidebar .sidebar-link").forEach(el => el.classList.remove("active"));
    const navItems = [
        "dashboard", "user-mgmt", "patient-mgmt", "worker-mgmt",
        "content-mgmt", "facilities", "appointments", "emergencies", "communications",
        "language-config", "system-logs", "profile"
    ];

    navItems.forEach(item => {
        const link = document.getElementById(`nav-${item}`);
        if (link) {
            if (item === viewName ||
                (item === "user-mgmt" && (viewName === "patient-reg" || viewName === "worker-reg"))) {
                link.classList.add("active");
            } else {
                link.classList.remove("active");
            }
        }
    });

    // Content view sections
    const sections = [
        "dashboard", "user-mgmt", "patient-reg", "worker-reg",
        "profile", "language-config", "patient-mgmt", "worker-mgmt",
        "content-mgmt", "facilities", "appointments", "emergencies", "communications",
        "system-logs"
    ];

    sections.forEach(s => {
        const el = document.getElementById(`view-${s}`);
        if (el) {
            if (s === viewName) {
                el.classList.add("active-view");
            } else {
                el.classList.remove("active-view");
            }
        }
    });

    // Update Topbar Breadcrumb & Title
    const breadcrumb = document.getElementById("topbar-section-breadcrumb");
    const title = document.getElementById("topbar-section-title");

    const titles = {
        "dashboard": { b: t("nav_admin_dashboard", "Dashboard"), t: t("admin_overview", "Hospital Administration Overview") },
        "user-mgmt": { b: t("nav_user_mgmt", "User Management"), t: t("um_title", "User Management Hub") },
        "patient-reg": { b: t("nav_user_mgmt", "User Management"), t: t("um_module_patient_reg", "Patient Registration") },
        "worker-reg": { b: t("nav_user_mgmt", "User Management"), t: t("um_module_worker_reg", "Healthcare Worker Registration") },
        "profile": { b: t("nav_admin_profile", "Admin Profile"), t: t("um_module_profile_mgmt", "Admin Profile Management") },
        "language-config": { b: t("nav_lang_settings", "Language Settings"), t: t("um_module_lang_config", "Language Preference Configuration") },
        "patient-mgmt": { b: t("nav_patient_mgmt", "Patients"), t: t("admin_patients_list", "Patient Management Directory") },
        "worker-mgmt": { b: t("nav_worker_mgmt", "Staff"), t: t("admin_workers_list", "Healthcare Worker Directory") },
        "content-mgmt": { b: t("nav_content_mgmt", "Education"), t: t("admin_content_mgmt", "Healthcare Content Management") },
        "facilities": { b: t("facility_admin_nav"), t: t("facility_admin_title") },
        "appointments": { b: t("nav_appointments", "Appointments"), t: t("nav_appointments", "Platform Appointments Monitor") },
        "emergencies": { b: t("nav_urgent_cases", "Emergencies"), t: t("nav_urgent_cases", "Emergency Case Monitoring") },
        "communications": { b: t("admin_nav_comms", "Care Activity"), t: t("admin_nav_comms", "Care Activity Overview") },
        "lang-mgmt": { b: t("nav_lang_settings", "Settings"), t: t("lang_config_title", "Language Settings") },
        "system-logs": { b: t("nav_system_logs", "System Monitoring"), t: t("admin_activity_logs", "System Monitoring & Activity Logs") }
    };

    if (titles[viewName]) {
        breadcrumb.innerText = titles[viewName].b;
        title.innerText = titles[viewName].t;
    }
    const backBar = document.getElementById("admin-subview-backbar");
    const backLabel = document.getElementById("admin-subview-back-label");
    if (backBar && backLabel) {
        backBar.hidden = viewName === "dashboard";
        if (viewName !== "dashboard") {
            const targetView = (currentAdminRoute.fromView && currentAdminRoute.fromView !== viewName)
                ? currentAdminRoute.fromView
                : (ADMIN_LOGICAL_PARENTS[viewName] || "dashboard");
            const targetLabel = titles[targetView]?.b || t("nav_admin_dashboard", "Dashboard");
            backLabel.textContent = `${t("btn_back", "Back")} · ${targetLabel}`;
        }
    }
    if (window.CareConnect) {
        if (viewName === "dashboard") window.CareConnect.loadAdminConnectivityOverview();
        else if (viewName === "patient-mgmt") window.CareConnect.loadAdminAssignmentHistory();
        else if (viewName === "appointments") window.CareConnect.loadAdminAppointments();
        else if (viewName === "emergencies") window.CareConnect.loadAdminEmergencies();
        else if (viewName === "communications") window.CareConnect.loadAdminCommunicationsSummary();
    }

    const sidebar = document.getElementById("app-sidebar");
    if (sidebar && sidebar.classList.contains("sidebar-open")) {
        toggleMobileSidebar(false);
    }

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
    window.scrollTo({ top: 0, behavior: "smooth" });
}

async function loadAdminFacilities() {
    const tbody = document.getElementById("facility-admin-list");
    if (!tbody) return;
    const rows = await apiRequest("/api/healthcare/facilities");
    if (!rows) return;
    currentAdminFacilities = rows;
    tbody.innerHTML = rows.map(row => `<tr>
        <td class="font-semibold text-[var(--text)]">${escapeAdminHtml(row.name)}</td>
        <td><span class="badge badge-cobalt">${escapeAdminHtml(row.facility_type)}</span></td>
        <td>${escapeAdminHtml(row.district)}</td>
        <td class="max-w-xs">${escapeAdminHtml(row.address || row.locality)}</td>
        <td class="whitespace-nowrap">${escapeAdminHtml(row.phone || "—")}</td>
        <td>${row.verified ? `<span class="badge badge-sage">${escapeAdminHtml(t("facility_verified_badge", "Verified"))}</span>` : `<span class="badge badge-gold">${escapeAdminHtml(t("facility_unverified_badge", "Unverified"))}</span>`}</td>
        <td><div class="flex flex-wrap gap-1.5"><button type="button" class="btn btn-outline btn-sm" onclick="editAdminFacility(${row.id})">${escapeAdminHtml(t("facility_edit"))}</button>
        <button type="button" class="btn btn-outline btn-sm" onclick="toggleAdminFacilityVerified(${row.id}, ${row.verified ? "false" : "true"})">${escapeAdminHtml(row.verified ? t("facility_mark_unverified", "Unverify") : t("facility_mark_verified_short", "Verify"))}</button>
        <button type="button" class="btn btn-danger-outline btn-sm" onclick="deleteAdminFacility(${row.id})">${escapeAdminHtml(t("facility_delete"))}</button></div></td></tr>`).join("");
    renderAdminVisualCharts();
}

function escapeAdminHtml(value) {
    return String(value ?? "")
        .replace(/\bvillage\s+Village\s+Health\b/gi, "Village Health")
        .replace(/[&<>"']/g, character => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[character]));
}

async function toggleAdminFacilityVerified(id, nextVerified) {
    const result = await apiRequest(`/api/healthcare/facilities/${id}`, {
        method: "PUT",
        body: JSON.stringify({ verified: Boolean(nextVerified), sample_data: !nextVerified })
    });
    if (result) {
        showToast(nextVerified ? "Facility marked as verified." : "Facility marked as unverified.", "success");
        await loadAdminFacilities();
    }
}

async function saveAdminFacility(event) {
    event.preventDefault();
    const isSample = Boolean(document.getElementById("facility-admin-sample")?.checked);
    const isVerified = Boolean(document.getElementById("facility-admin-verified")?.checked) && !isSample;
    const payload = {
        name: document.getElementById("facility-admin-name").value.trim(),
        facility_type: document.getElementById("facility-admin-type").value,
        district: document.getElementById("facility-admin-district").value.trim(),
        locality: document.getElementById("facility-admin-locality").value.trim(),
        address: document.getElementById("facility-admin-address")?.value.trim() || null,
        latitude: document.getElementById("facility-admin-latitude").value ? Number(document.getElementById("facility-admin-latitude").value) : null,
        longitude: document.getElementById("facility-admin-longitude").value ? Number(document.getElementById("facility-admin-longitude").value) : null,
        phone: document.getElementById("facility-admin-phone").value.trim() || null,
        services: document.getElementById("facility-admin-services").value.split(",").map(value => value.trim()).filter(Boolean),
        open_24x7: document.getElementById("facility-admin-open").checked,
        sample_data: isSample,
        verified: isVerified
    };
    const path = editingFacilityId ? `/api/healthcare/facilities/${editingFacilityId}` : "/api/healthcare/facilities";
    const result = await apiRequest(path, { method: editingFacilityId ? "PUT" : "POST", body: JSON.stringify(payload) });
    if (result) {
        showToast(editingFacilityId ? "Facility updated." : "Facility added.", "success");
        resetFacilityForm();
        await loadAdminFacilities();
    }
}

function editAdminFacility(id) {
    const item = currentAdminFacilities.find(facility => facility.id === id);
    if (!item) return;
    editingFacilityId = id;
    document.getElementById("facility-admin-name").value = item.name;
    document.getElementById("facility-admin-type").value = item.facility_type;
    document.getElementById("facility-admin-district").value = item.district;
    document.getElementById("facility-admin-locality").value = item.locality;
    const addr = document.getElementById("facility-admin-address");
    if (addr) addr.value = item.address || "";
    document.getElementById("facility-admin-latitude").value = item.latitude ?? "";
    document.getElementById("facility-admin-longitude").value = item.longitude ?? "";
    document.getElementById("facility-admin-phone").value = item.phone || "";
    document.getElementById("facility-admin-services").value = (item.services || []).join(", ");
    document.getElementById("facility-admin-open").checked = item.open_24x7;
    document.getElementById("facility-admin-sample").checked = item.sample_data;
    const ver = document.getElementById("facility-admin-verified");
    if (ver) ver.checked = Boolean(item.verified);
    document.getElementById("facility-admin-form").scrollIntoView({ behavior: "smooth" });
}

function resetFacilityForm() {
    editingFacilityId = null;
    document.getElementById("facility-admin-form")?.reset();
    const ver = document.getElementById("facility-admin-verified");
    if (ver) ver.checked = true;
}

async function deleteAdminFacility(id) {
    if (!window.confirm(t("facility_delete_confirm"))) return;
    const result = await apiRequest(`/api/healthcare/facilities/${id}`, { method: "DELETE" });
    if (result) { if (editingFacilityId === id) resetFacilityForm(); await loadAdminFacilities(); }
}

/**
 * Load Admin Profile Data
 */
async function loadAdminProfileData() {
    try {
        const profile = await apiRequest("/api/auth/me");
        if (profile) {
            currentAdminProfile = profile;
            const name = profile.full_name || "Administrator";
            const initial = name.charAt(0).toUpperCase();

            document.getElementById("sidebar-admin-name").innerText = name;
            document.getElementById("sidebar-admin-code").innerText = profile.admin_code || "—";
            document.getElementById("sidebar-admin-avatar").innerText = initial;

            document.getElementById("topbar-admin-name").innerText = name;
            document.getElementById("topbar-admin-avatar").innerText = initial;
            document.getElementById("dropdown-admin-name").innerText = name;
            document.getElementById("dropdown-admin-dept").innerText = `${profile.department || 'Hospital Administration'} • ${profile.admin_code || ''}`;

            document.getElementById("dash-admin-name").innerText = name;
            document.getElementById("dash-admin-dept-info").innerText = `${profile.department || 'Hospital Administration'} • All Clinical & AI Services Operational`;

            // Profile view
            document.getElementById("adm-prof-avatar-large").innerText = initial;
            document.getElementById("adm-card-name").innerText = name;
            document.getElementById("adm-card-code").innerText = profile.admin_code || "—";
            document.getElementById("adm-card-dept").innerText = profile.department || "Hospital Administration";

            document.getElementById("aprof-name").value = profile.full_name || "";
            document.getElementById("aprof-email").value = profile.email || "";
            document.getElementById("aprof-phone").value = profile.phone || "";
            document.getElementById("aprof-dept").value = profile.department || "";

            if (profile.preferred_language && profile.preferred_language !== currentLanguage && ["en", "hi", "te", "ta"].includes(profile.preferred_language)) {
                await setLanguage(profile.preferred_language);
                syncAdminLanguageUI(profile.preferred_language);
            } else {
                syncAdminLanguageUI(profile.preferred_language || currentLanguage);
            }
        }
    } catch (e) {
        console.error("Admin profile error:", e);
    }
}

/**
 * Load Overview 6 Metrics
 */
async function loadAdminOverviewStats() {
    try {
        const stats = await apiRequest("/api/admin/stats");
        const adherenceSummary = await apiRequest("/api/admin/adherence-summary");
        if (adherenceSummary) document.getElementById("stat-adm-missed-patients").textContent = adherenceSummary.patients_with_missed_doses;
        if (stats) {
            currentAdminStats = stats;
            document.getElementById("stat-adm-patients").innerText = stats.total_patients || "0";
            document.getElementById("stat-adm-workers").innerText = stats.total_workers || "0";
            document.getElementById("stat-adm-docs").innerText = stats.total_documents || "0";
            document.getElementById("stat-adm-ocr").innerText = stats.total_ocr_processed || "0";
            document.getElementById("stat-adm-ai").innerText = stats.total_ai_simplified || "0";
            document.getElementById("stat-adm-reminders").innerText = stats.total_active_reminders || "0";

            const admPatCount = Number(stats.total_patients || 0);
            const admWkrCount = Number(stats.total_workers || 0);
            const admPatBadge = document.getElementById("badge-admin-patients");
            if (admPatBadge) {
                admPatBadge.innerText = String(admPatCount);
                admPatBadge.hidden = admPatCount <= 0;
            }
            const admWkrBadge = document.getElementById("badge-admin-workers");
            if (admWkrBadge) {
                admWkrBadge.innerText = String(admWkrCount);
                admWkrBadge.hidden = admWkrCount <= 0;
            }
            const docsBadge = document.getElementById("badge-admin-docs");
            if (docsBadge) docsBadge.innerText = stats.total_documents || "0";
            renderAdminVisualCharts();
        }
    } catch (e) {
        console.error("Admin stats error:", e);
    }
}

function renderAdminVisualCharts() {
    const pipelineEl = document.getElementById("admin-pipeline-chart");
    const distEl = document.getElementById("admin-distribution-chart");
    if (pipelineEl && currentAdminStats) {
        const rows = [
            { label: t("stat_registered_patients", "Patients"), val: Number(currentAdminStats.total_patients || 0), fill: "fill-cobalt", dot: "dot-cobalt" },
            { label: t("stat_total_workers", "Workers"), val: Number(currentAdminStats.total_workers || 0), fill: "fill-teal", dot: "dot-teal" },
            { label: t("stat_total_documents", "Prescriptions"), val: Number(currentAdminStats.total_documents || 0), fill: "fill-purple", dot: "dot-purple" },
            { label: t("stat_ocr_processed", "OCR Extractions"), val: Number(currentAdminStats.total_ocr_processed || 0), fill: "fill-gold", dot: "dot-gold" },
            { label: t("stat_ai_simplified", "Documents explained"), val: Number(currentAdminStats.total_ai_simplified || 0), fill: "fill-sage", dot: "dot-sage" },
            { label: t("stat_active_schedules", "Active Schedules"), val: Number(currentAdminStats.total_active_reminders || 0), fill: "fill-coral", dot: "dot-coral" }
        ];
        const maxVal = Math.max(1, ...rows.map(r => r.val));
        pipelineEl.innerHTML = rows.map(r => {
            const pct = Math.max(r.val > 0 ? 8 : 2, Math.round((r.val / maxVal) * 100));
            return `
                <div class="space-y-1">
                    <div class="flex items-center justify-between text-base">
                        <span class="font-semibold text-[var(--text)] flex items-center gap-2">
                            <span class="viz-legend-dot ${r.dot}"></span>
                            <span>${escapeAdminHtml(r.label)}</span>
                        </span>
                        <span class="font-bold text-[var(--text)]">${r.val}</span>
                    </div>
                    <svg width="100%" height="12" class="w-full h-3 block" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
                        <rect x="0" y="0" width="100" height="10" rx="5" fill="#FFFFFF" stroke="#D5DFEE" stroke-width="0.6"></rect>
                        <rect x="0" y="0" width="${pct}" height="10" rx="5" class="${r.fill}"></rect>
                    </svg>
                </div>
            `;
        }).join("");
    }

    if (distEl) {
        const langCounts = { en: 0, hi: 0, te: 0, ta: 0 };
        (currentAllPatients || []).forEach(p => {
            const code = String(p.preferred_language || "en").toLowerCase().split("-")[0];
            langCounts[langCounts[code] !== undefined ? code : "en"] += 1;
        });
        const langSegments = [
            { label: t("language_english", "English"), val: langCounts.en, stroke: "stroke-cobalt", dot: "dot-cobalt" },
            { label: t("language_hindi", "Hindi"), val: langCounts.hi, stroke: "stroke-teal", dot: "dot-teal" },
            { label: t("language_telugu", "Telugu"), val: langCounts.te, stroke: "stroke-coral", dot: "dot-coral" },
            { label: t("language_tamil", "Tamil"), val: langCounts.ta, stroke: "stroke-purple", dot: "dot-purple" }
        ];
        const totalLang = Math.max(1, langSegments.reduce((sum, s) => sum + s.val, 0));
        const circumference = 2 * Math.PI * 36;
        let offset = 0;
        const circles = langSegments.map(seg => {
            const len = (seg.val / totalLang) * circumference;
            const el = seg.val > 0
                ? `<circle cx="46" cy="46" r="36" fill="none" stroke-width="14" class="${seg.stroke}" stroke-dasharray="${len.toFixed(2)} ${(circumference - len).toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}"></circle>`
                : "";
            offset += len;
            return el;
        }).join("");

        const verifiedCount = (currentAdminFacilities || []).filter(f => f.verified).length;
        const unverifiedCount = Math.max(0, (currentAdminFacilities || []).length - verifiedCount);
        const totalFac = Math.max(1, verifiedCount + unverifiedCount);
        const verPct = Math.round((verifiedCount / totalFac) * 100);

        distEl.innerHTML = `
            <div class="flex flex-wrap items-center gap-5">
                <svg width="96" height="96" viewBox="0 0 92 92" class="shrink-0" role="img" aria-label="${escapeAdminHtml(t("admin_distribution_chart_title", "Community Languages & Facilities"))}">
                    <circle cx="46" cy="46" r="36" fill="none" stroke="#DCC6A9" stroke-width="14"></circle>
                    ${circles}
                    <text x="46" y="50" text-anchor="middle" fill="#382D25" font-size="14" font-weight="700">${(currentAllPatients || []).length}</text>
                </svg>
                <div class="flex-1 min-w-[160px] space-y-1.5">
                    ${langSegments.map(seg => `
                        <div class="flex items-center justify-between text-base">
                            <span class="flex items-center gap-2 text-[var(--text)]"><span class="viz-legend-dot ${seg.dot}"></span>${escapeAdminHtml(seg.label)}</span>
                            <span class="font-bold text-[var(--text)]">${seg.val}</span>
                        </div>
                    `).join("")}
                </div>
            </div>
            <div class="pt-3 border-t border-[var(--border)] space-y-2">
                <div class="flex flex-wrap items-center justify-between gap-2 text-base">
                    <span class="badge badge-sage">${escapeAdminHtml(t("facility_verified_badge", "Verified facility"))}: ${verifiedCount}</span>
                    <span class="badge badge-gold">${escapeAdminHtml(t("facility_unverified_badge", "Unverified / Sample"))}: ${unverifiedCount}</span>
                </div>
                <svg width="100%" height="12" class="w-full h-3 block" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
                    <rect x="0" y="0" width="100" height="10" rx="5" class="fill-gold"></rect>
                    <rect x="0" y="0" width="${verPct}" height="10" rx="5" class="fill-sage"></rect>
                </svg>
            </div>
        `;
    }
}

/**
 * Load Patients Data (View 3 & Module 3.1 table)
 */
async function loadAdminPatientsData() {
    const tbody = document.getElementById("adm-all-patients-tbody");
    if (tbody && !tbody.children.length && window.VillageCareUI?.renderSkeletonRows) {
        window.VillageCareUI.renderSkeletonRows(tbody, 4, 9);
    }
    try {
        const patients = await apiRequest("/api/admin/patients");
        if (patients) {
            currentAllPatients = patients;
            renderAdminPatientsTable(patients);
            renderModule31PatientsList(patients);
            renderAdminVisualCharts();
        }
    } catch (e) {
        console.error("Admin patients error:", e);
    }
}

function renderAdminPatientsTable(patients) {
    const tbody = document.getElementById("adm-all-patients-tbody");
    if (!tbody) return;

    if (!patients || patients.length === 0) {
        tbody.innerHTML = `<tr><td colspan="9" class="text-center py-6 text-base text-[var(--text-muted)]">No patients registered.</td></tr>`;
        renderAdminAssignmentSelectors();
        return;
    }

    tbody.innerHTML = patients.map(p => `
        <tr>
            <td class="font-bold text-[var(--primary)]">${escapeAdminHtml(p.patient_code)}</td>
            <td class="font-semibold text-[var(--text)]">${escapeAdminHtml(p.full_name)}</td>
            <td class="text-[var(--text-muted)] font-mono text-base">${escapeAdminHtml(p.username)}</td>
            <td>${escapeAdminHtml(p.village || 'N/A')}</td>
            <td class="whitespace-nowrap">${escapeAdminHtml(p.phone || 'N/A')}</td>
            <td>
                ${p.assigned_worker_name
                    ? `<span class="badge badge-cobalt">${escapeAdminHtml(p.assigned_worker_name)} (${escapeAdminHtml(p.assigned_worker_code || '')})</span>`
                    : `<span class="badge badge-gold">${escapeAdminHtml(t("admin_unassigned", "Unassigned"))}</span>`}
            </td>
            <td>${escapeAdminHtml(p.created_at)}</td>
            <td>
                <span class="badge ${p.is_active ? 'badge-active' : 'badge-alert'}">
                    ${p.is_active ? 'Active' : 'Suspended'}
                </span>
            </td>
            <td class="text-right">
                <div class="inline-flex flex-wrap justify-end gap-1.5">
                    <button onclick="toggleUserStatus(${p.user_id})" class="btn ${p.is_active ? 'btn-danger-outline' : 'btn-primary'} btn-sm">
                        ${p.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                    <button onclick="deleteAdminUser(${p.user_id}, '${escapeAdminHtml(p.full_name)}')" class="btn btn-danger-outline btn-sm" title="Delete user">
                        Delete
                    </button>
                </div>
            </td>
        </tr>
    `).join("");

    renderAdminAssignmentSelectors();
    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

function renderModule31PatientsList(patients) {
    const tbody = document.getElementById("adm-patient-reg-table-body");
    if (!tbody) return;

    tbody.innerHTML = patients.slice(0, 8).map(p => `
        <tr>
            <td class="font-bold text-[var(--primary)]">${escapeAdminHtml(p.patient_code)}</td>
            <td class="font-semibold text-[var(--text)]">${escapeAdminHtml(p.full_name)}</td>
            <td>${escapeAdminHtml(p.village || 'N/A')}</td>
            <td class="whitespace-nowrap">${escapeAdminHtml(p.phone || 'N/A')}</td>
            <td>${escapeAdminHtml(p.created_at)}</td>
            <td>
                <span class="badge ${p.is_active ? 'badge-active' : 'badge-alert'}">
                    ${p.is_active ? 'Active' : 'Suspended'}
                </span>
            </td>
        </tr>
    `).join("");
}

/**
 * Load Healthcare Workers Data (View 4 & Module 3.2 table)
 */
async function loadAdminWorkersData() {
    try {
        const workers = await apiRequest("/api/admin/workers");
        if (workers) {
            currentAllWorkers = workers;
            renderAdminWorkersTable(workers);
            renderModule32WorkersList(workers);
        }
    } catch (e) {
        console.error("Admin workers error:", e);
    }
}

function renderAdminWorkersTable(workers) {
    const tbody = document.getElementById("adm-all-workers-tbody");
    if (!tbody) return;

    if (!workers || workers.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8" class="text-center py-6 text-base text-[var(--text-muted)]">No healthcare workers found.</td></tr>`;
        return;
    }

    tbody.innerHTML = workers.map(w => `
        <tr>
            <td class="font-bold text-[var(--secondary)]">${escapeAdminHtml(w.worker_code)}</td>
            <td class="font-semibold text-[var(--text)]">${escapeAdminHtml(w.full_name)}</td>
            <td>${escapeAdminHtml(w.qualification || 'Healthcare Worker')}</td>
            <td>${escapeAdminHtml(w.phc_center || 'PHC')}</td>
            <td>${escapeAdminHtml(w.assigned_village || 'N/A')}</td>
            <td class="whitespace-nowrap">${escapeAdminHtml(w.phone || 'N/A')}</td>
            <td>
                <span class="badge ${w.is_active ? 'badge-active' : 'badge-alert'}">
                    ${w.is_active ? 'Active' : 'Suspended'}
                </span>
            </td>
            <td class="text-right">
                <div class="inline-flex flex-wrap justify-end gap-1.5">
                    <button onclick="toggleUserStatus(${w.user_id})" class="btn ${w.is_active ? 'btn-danger-outline' : 'btn-primary'} btn-sm">
                        ${w.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                    <button onclick="deleteAdminUser(${w.user_id}, '${escapeAdminHtml(w.full_name)}')" class="btn btn-danger-outline btn-sm" title="Delete user">
                        Delete
                    </button>
                </div>
            </td>
        </tr>
    `).join("");

    if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
}

function renderModule32WorkersList(workers) {
    const tbody = document.getElementById("adm-worker-reg-table-body");
    if (!tbody) return;

    tbody.innerHTML = workers.slice(0, 8).map(w => `
        <tr>
            <td class="font-bold text-[var(--secondary)]">${escapeAdminHtml(w.worker_code)}</td>
            <td class="font-semibold text-[var(--text)]">${escapeAdminHtml(w.full_name)}</td>
            <td>${escapeAdminHtml(w.qualification || 'Community Health Worker')}</td>
            <td>${escapeAdminHtml(w.phc_center || '')} (${escapeAdminHtml(w.assigned_village || '')})</td>
            <td>${escapeAdminHtml(w.phone || 'N/A')}</td>
            <td>
                <span class="badge ${w.is_active ? 'badge-active' : 'badge-alert'}">
                    ${w.is_active ? 'Active' : 'Suspended'}
                </span>
            </td>
        </tr>
    `).join("");
}

/**
 * Toggle Status of User (Patient or Worker)
 */
async function toggleUserStatus(userId) {
    try {
        const res = await apiRequest(`/api/admin/users/${userId}/toggle-status`, { method: "PUT" });
        if (res) {
            showToast(res.message, "success");
            await loadAdminOverviewStats();
            await loadAdminPatientsData();
            await loadAdminWorkersData();
            await loadAdminSystemLogs();
        }
    } catch (e) {}
}

async function deleteAdminUser(userId, displayName) {
    if (!window.confirm(`Permanently remove user "${displayName || userId}" and their portal records?`)) {
        return;
    }
    try {
        const res = await apiRequest(`/api/admin/users/${userId}`, { method: "DELETE" });
        if (res) {
            showToast(res.message || "User deleted.", "success");
            await loadAdminOverviewStats();
            await loadAdminPatientsData();
            await loadAdminWorkersData();
            await loadAdminSystemLogs();
        }
    } catch (e) {}
}

/**
 * Module 3.1: Admin Patient Registration
 */
async function handleAdminPatientRegister(e) {
    e.preventDefault();
    const full_name = document.getElementById("adm-preg-name").value.trim();
    const phone = document.getElementById("adm-preg-phone").value.trim();
    const age = parseInt(document.getElementById("adm-preg-age").value) || null;
    const gender = document.getElementById("adm-preg-gender").value;
    const preferred_language = document.getElementById("adm-preg-lang").value;
    const village = document.getElementById("adm-preg-village").value.trim();
    const emergency_contact = document.getElementById("adm-preg-emergency").value.trim();
    const password = document.getElementById("adm-preg-password").value;

    try {
        const res = await apiRequest("/api/admin/users", {
            method: "POST",
            body: JSON.stringify({
                full_name,
                username: phone,
                password,
                role: "patient",
                age,
                gender,
                preferred_language,
                village,
                emergency_contact,
                phone
            })
        });

        if (res) {
            showToast(`Patient ${full_name} registered successfully!`, "success");
            document.getElementById("admin-patient-reg-form").reset();
            await loadAdminOverviewStats();
            await loadAdminPatientsData();
        }
    } catch (e) {}
}

/**
 * Module 3.2: Admin Healthcare Worker Registration
 */
async function handleAdminWorkerRegister(e) {
    e.preventDefault();
    const full_name = document.getElementById("adm-wreg-name").value.trim();
    const phone = document.getElementById("adm-wreg-phone").value.trim();
    const email = document.getElementById("adm-wreg-email").value.trim() || null;
    const qualification = document.getElementById("adm-wreg-qual").value;
    const phc_center = document.getElementById("adm-wreg-phc").value.trim();
    const assigned_village = document.getElementById("adm-wreg-village").value.trim();
    const preferred_language = document.getElementById("adm-wreg-lang").value;
    const password = document.getElementById("adm-wreg-password").value;

    try {
        const res = await apiRequest("/api/admin/users", {
            method: "POST",
            body: JSON.stringify({
                full_name,
                username: phone,
                email,
                password,
                role: "healthcare_worker",
                qualification,
                phc_center,
                assigned_village,
                preferred_language,
                phone
            })
        });

        if (res) {
            showToast(`Healthcare Worker ${full_name} registered successfully!`, "success");
            document.getElementById("admin-worker-reg-form").reset();
            await loadAdminOverviewStats();
            await loadAdminWorkersData();
        }
    } catch (e) {}
}

/**
 * Module 3.3: Profile Management Handlers
 */
async function handleAdminProfileSave(e) {
    e.preventDefault();
    const full_name = document.getElementById("aprof-name").value.trim();
    const email = document.getElementById("aprof-email").value.trim();
    const phone = document.getElementById("aprof-phone").value.trim();
    const department = document.getElementById("aprof-dept").value.trim();

    try {
        const res = await apiRequest("/api/auth/profile", {
            method: "PUT",
            body: JSON.stringify({ full_name, email, phone, department })
        });
        if (res) {
            showToast("Admin profile updated successfully!", "success");
            await loadAdminProfileData();
        }
    } catch (e) {}
}

async function handleAdminPasswordChange(e) {
    e.preventDefault();
    const current_password = document.getElementById("aprof-current-pass").value;
    const new_password = document.getElementById("aprof-new-pass").value;

    try {
        const res = await apiRequest("/api/auth/change-password", {
            method: "PUT",
            body: JSON.stringify({ current_password, new_password })
        });
        if (res) {
            showToast("Admin password changed successfully!", "success");
            document.getElementById("adm-password-form").reset();
        }
    } catch (e) {}
}

/**
 * Module 3.4: Language Preference Configuration
 */
function selectAdminLanguage(lang) {
    selectedAdminLangChoice = lang;
    syncAdminLanguageUI(lang);
}

function syncAdminLanguageUI(lang) {
    const supported = ["en", "hi", "te", "ta"];
    const active = supported.includes(lang) ? lang : "en";
    const labels = {
        en: "English",
        hi: "हिंदी (Hindi)",
        te: "తెలుగు (Telugu)",
        ta: "தமிழ் (Tamil)"
    };
    const previews = {
        en: {
            title: "Doctor's Advice: Take 1 Paracetamol tablet after food with clean drinking water.",
            desc: "Selected language will be remembered across all dashboard sections and audio assistance."
        },
        hi: {
            title: "डॉक्टर की सलाह: 1 गोली पैरासिटामोल खाना खाने के बाद साफ़ पीने के पानी के साथ लें।",
            desc: "चयनित भाषा पूरे पोर्टल और ऑडियो सहायता में सुरक्षित रहेगी।"
        },
        te: {
            title: "డాక్టర్ సలహా: భోజనం తర్వాత 1 పారాసిటమాల్ మాత్రను శుభ్రమైన త్రాగునీటితో తీసుకోండి.",
            desc: "ఎంచుకున్న భాష అన్ని విభాగాలలో గుర్తుంచుకోబడుతుంది."
        },
        ta: {
            title: "மருத்துவர் ஆலோசனை: உணவுக்குப் பிறகு 1 பாராசிட்டமால் மாத்திரையை சுத்தமான குடிநீருடன் எடுக்கவும்.",
            desc: "தேர்ந்தெடுக்கப்பட்ட மொழி அனைத்துப் பக்கங்களிலும் நினைவில் வைக்கப்படும்."
        }
    };

    supported.forEach(code => {
        const card = document.getElementById(`adm-lang-card-${code}`);
        const radio = document.getElementById(`adm-radio-${code}`);
        const selected = code === active;
        if (radio) radio.checked = selected;
        if (card) {
            card.classList.toggle("border-[var(--primary)]", selected);
            card.classList.toggle("bg-[var(--primary-tint)]", selected);
            card.classList.toggle("border-[var(--border)]", !selected);
            card.classList.toggle("bg-[var(--surface)]", !selected);
        }
    });

    const nameDisplay = document.getElementById("adm-current-lang-name");
    const flagDisplay = document.getElementById("adm-lang-flag");
    if (nameDisplay) nameDisplay.innerText = labels[active] || "English";
    if (flagDisplay) flagDisplay.innerText = active.toUpperCase();

    const titlePrev = document.getElementById("adm-preview-title");
    const descPrev = document.getElementById("adm-preview-desc");
    if (titlePrev && descPrev) {
        const p = previews[active] || previews.en;
        titlePrev.innerText = p.title;
        descPrev.innerText = p.desc;
    }
}

async function saveAdminLanguagePreference() {
    await setLanguage(selectedAdminLangChoice);
    const labels = { en: "English", hi: "Hindi", te: "Telugu", ta: "Tamil" };
    showToast(`Language updated to ${labels[selectedAdminLangChoice] || "English"}!`, "success");
}

/**
 * View 6: Healthcare Content Management
 */
async function loadAdminHealthcareContent() {
    const grid = document.getElementById("adm-content-grid");
    if (!grid) return;

    try {
        const guides = await apiRequest("/api/healthcare/content");
        if (guides) {
            currentAllGuides = guides;
            grid.innerHTML = guides.map(g => {
                const title = currentLanguage === "hi" ? g.title_hi : g.title_en;
                const content = currentLanguage === "hi" ? g.content_hi : g.content_en;

                return `
                    <div class="hospital-card p-5 flex flex-col justify-between">
                        <div>
                            <div class="flex items-center justify-between mb-2">
                                <span class="badge badge-info">${escapeAdminHtml(t(`guide_category_${g.category}`) || g.category.replaceAll('_', ' '))}</span>
                                <div class="flex gap-2"><button type="button" onclick="editHealthcareContent(${g.id})" class="btn btn-outline">${escapeAdminHtml(t("guide_edit"))}</button>
                                <button type="button" onclick="deleteHealthcareContent(${g.id})" class="btn btn-outline" aria-label="${escapeAdminHtml(t("guide_delete"))}"><i data-lucide="trash-2" class="w-5 h-5"></i></button></div>
                            </div>
                            <h4 class="text-base font-bold text-[var(--text)] mb-1.5">${escapeAdminHtml(title)}</h4>
                            <p class="text-base text-[var(--text)] leading-relaxed line-clamp-3">${escapeAdminHtml(content)}</p>
                        </div>
                    </div>
                `;
            }).join("");

            if (window.lucide && lucide.createIcons) { lucide.createIcons(); }
        }
    } catch (e) {}
}

const RECOMMENDATION_RULE_LABELS = {
    missed_dose: "Missed dose support", follow_up: "Prescription follow-up date", vaccine_due: "Estimated child vaccine date",
    maternal: "Pregnancy care reminders", elderly: "Older adult check-ups", medicine_safety: "Reviewed medicine list",
    symptom_followup: "Recent symptom search", child: "Child health visits", chronic_followup: "Blood pressure or sugar follow-up"
};

async function loadRecommendationRules() {
    const container = document.getElementById("recommendation-rule-list");
    if (!container) return;
    const data = await apiRequest("/api/healthcare/recommendation-rules");
    if (!data) return;
    recommendationRules = data;
    container.innerHTML = Object.entries(data).map(([key, enabled]) => `<label class="flex items-center gap-3 border-b border-[var(--border)] py-2"><input type="checkbox" data-recommendation-rule="${key}" ${enabled ? "checked" : ""}><span>${escapeAdminHtml(t(`recommendation_rule_${key}`) || RECOMMENDATION_RULE_LABELS[key] || key)}</span></label>`).join("");
}

async function saveRecommendationRules() {
    const inputs = document.querySelectorAll("[data-recommendation-rule]");
    const rules = Object.fromEntries([...inputs].map(input => [input.dataset.recommendationRule, input.checked]));
    const result = await apiRequest("/api/healthcare/recommendation-rules", { method: "PUT", body: JSON.stringify({ rules }) });
    if (result) showToast(t("recommendation_rules_saved"), "success");
}

function editHealthcareContent(id) {
    const guide = currentAllGuides.find(item => item.id === id);
    if (!guide) return;
    editingGuideId = id;
    document.getElementById("guide-category").value = guide.category;
    document.getElementById("guide-title-en").value = guide.title_en;
    document.getElementById("guide-title-hi").value = guide.title_hi;
    document.getElementById("guide-content-en").value = guide.content_en;
    document.getElementById("guide-content-hi").value = guide.content_hi;
    document.getElementById("guide-warning-en").value = guide.emergency_warning_en || "";
    const warnHi = document.getElementById("guide-warning-hi");
    if (warnHi) warnHi.value = guide.emergency_warning_hi || "";
    const titleSpan = document.querySelector("#new-guide-modal .modal-title span");
    if (titleSpan) titleSpan.textContent = t("guide_edit", "Edit health guide");
    document.getElementById("new-guide-modal")?.classList.add("active");
}

function openNewGuideModal() {
    editingGuideId = null;
    document.getElementById("new-guide-form")?.reset();
    const titleSpan = document.querySelector("#new-guide-modal .modal-title span");
    if (titleSpan) titleSpan.textContent = t("admin_create_guide", "Create a health guide");
    document.getElementById("new-guide-modal")?.classList.add("active");
    document.getElementById("guide-title-en")?.focus();
}

function closeNewGuideModal() {
    editingGuideId = null;
    document.getElementById("new-guide-form")?.reset();
    document.getElementById("new-guide-modal")?.classList.remove("active");
}

document.addEventListener("click", (event) => {
    const modal = document.getElementById("new-guide-modal");
    if (modal && modal.classList.contains("active") && event.target === modal) {
        closeNewGuideModal();
    }
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
        const modal = document.getElementById("new-guide-modal");
        if (modal && modal.classList.contains("active")) {
            closeNewGuideModal();
        }
    }
});

async function handleNewGuideSubmit(e) {
    e.preventDefault();
    const category = document.getElementById("guide-category").value;
    const title_en = document.getElementById("guide-title-en").value.trim();
    const title_hi = document.getElementById("guide-title-hi").value.trim();
    const content_en = document.getElementById("guide-content-en").value.trim();
    const content_hi = document.getElementById("guide-content-hi").value.trim();
    const emergency_warning_en = document.getElementById("guide-warning-en").value.trim() || null;
    const emergency_warning_hi = (document.getElementById("guide-warning-hi")?.value.trim() || "") || null;

    try {
        const res = await apiRequest(editingGuideId ? `/api/healthcare/content/${editingGuideId}` : "/api/healthcare/content", {
            method: editingGuideId ? "PUT" : "POST",
            body: JSON.stringify({
                category,
                title_en,
                title_hi,
                content_en,
                content_hi,
                emergency_warning_en,
                emergency_warning_hi
            })
        });

        if (res) {
            showToast(editingGuideId ? "Health guide updated successfully!" : "Health guide created successfully!", "success");
            closeNewGuideModal();
            document.getElementById("new-guide-form").reset();
            editingGuideId = null;
            await loadAdminHealthcareContent();
        }
    } catch (e) {}
}

async function deleteHealthcareContent(id) {
    if (!confirm("Delete this healthcare educational guide?")) return;
    try {
        const res = await apiRequest(`/api/healthcare/content/${id}`, { method: "DELETE" });
        if (res) {
            showToast("Guide removed.", "success");
            await loadAdminHealthcareContent();
        }
    } catch (e) {}
}

/**
 * View 9 & Dashboard: System Activity Logs
 */
async function loadAdminSystemLogs() {
    const fullTable = document.getElementById("adm-full-logs-tbody");
    if (fullTable && !fullTable.children.length && window.VillageCareUI?.renderSkeletonRows) {
        window.VillageCareUI.renderSkeletonRows(fullTable, 5, 6);
    }
    try {
        const logs = await apiRequest("/api/admin/logs?limit=50");
        if (logs) {
            currentAllLogs = logs;

            const formatLogRole = (role) => {
                if (role === "healthcare_worker") return "Health Worker";
                if (role === "patient") return "Patient";
                if (role === "admin") return "Administrator";
                return role || "System";
            };

            // Dashboard stream
            const dashStream = document.getElementById("dash-recent-logs-list");
            if (dashStream) {
                dashStream.innerHTML = logs.slice(0, 6).map(l => `
                    <div class="p-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] flex items-center justify-between text-base">
                        <div class="flex items-center gap-3">
                            <span class="w-2 h-2 rounded-lg bg-[var(--primary)]"></span>
                            <div>
                                <span class="font-bold text-[var(--text)]">${escapeAdminHtml(l.action)}</span>
                                <p class="text-base text-[var(--text-muted)]">${escapeAdminHtml(l.description)}</p>
                            </div>
                        </div>
                        <span class="text-base text-[var(--text-muted)] font-mono">${escapeAdminHtml(l.timestamp)}</span>
                    </div>
                `).join("");
            }

            // View 9 Full Table
            const fullTable = document.getElementById("adm-full-logs-tbody");
            if (fullTable) {
                fullTable.innerHTML = logs.map((l, idx) => `
                    <tr>
                        <td class="font-mono text-base text-[var(--text-muted)]">${idx + 1}</td>
                        <td class="text-base font-mono">${escapeAdminHtml(l.timestamp)}</td>
                        <td>
                            <span class="font-bold text-[var(--text)]">${escapeAdminHtml(l.username)}</span>
                            <span class="text-base text-[var(--text-muted)] block">${escapeAdminHtml(formatLogRole(l.role))}</span>
                        </td>
                        <td>
                            <span class="badge badge-info">${escapeAdminHtml(l.action)}</span>
                        </td>
                        <td class="text-base text-[var(--text)] max-w-md">${escapeAdminHtml(l.description)}</td>
                        <td class="font-mono text-base text-[var(--text-muted)]">${escapeAdminHtml(l.ip_address || 'Local')}</td>
                    </tr>
                `).join("");
            }
        }
    } catch (e) {}
}

function toggleAdminDropdown(triggerBtn) {
    if (typeof window.toggleHeaderProfileMenu === "function") {
        return window.toggleHeaderProfileMenu("admin-dropdown-menu", triggerBtn);
    }
    const m = document.getElementById("admin-dropdown-menu");
    if (m) m.classList.toggle("active");
}

function renderAdminAssignmentSelectors() {
    const pSel = document.getElementById("assign-patient-select");
    const wSel = document.getElementById("assign-worker-select");
    if (pSel) {
        const curP = pSel.value;
        pSel.innerHTML = (currentAllPatients || []).map(p => {
            const wLabel = p.assigned_worker_name ? ` -> ${p.assigned_worker_name}` : ` (${t("admin_unassigned", "Unassigned")})`;
            return `<option value="${p.id}">${escapeAdminHtml(p.full_name)} (${escapeAdminHtml(p.patient_code)})${escapeAdminHtml(wLabel)}</option>`;
        }).join("") || `<option value="">No patients available</option>`;
        if (curP && Array.from(pSel.options).some(o => o.value === curP)) pSel.value = curP;
    }
    if (wSel) {
        const curW = wSel.value;
        const activeWorkers = (currentAllWorkers || []).filter(w => w.is_active);
        wSel.innerHTML = activeWorkers.map(w =>
            `<option value="${w.id}">${escapeAdminHtml(w.full_name)} (${escapeAdminHtml(w.worker_code)}) — ${escapeAdminHtml(w.assigned_village || w.phc_center || '')}</option>`
        ).join("") || `<option value="">No active workers available</option>`;
        if (curW && Array.from(wSel.options).some(o => o.value === curW)) wSel.value = curW;
    }
}

async function handleAdminAssignPatient() {
    const patientId = parseInt(document.getElementById("assign-patient-select")?.value || "0", 10);
    const workerId = parseInt(document.getElementById("assign-worker-select")?.value || "0", 10);
    if (!patientId || !workerId) return;
    try {
        const res = await apiRequest(`/api/admin/patients/${patientId}/assign`, {
            method: "PUT",
            body: JSON.stringify({ worker_id: workerId })
        });
        if (res) {
            showToast(res.message, "success");
            await loadAdminPatientsData();
            await loadAdminSystemLogs();
            if (window.CareConnect) {
                await window.CareConnect.loadAdminAssignmentHistory();
                await window.CareConnect.loadAdminConnectivityOverview();
            }
        }
    } catch (_) {}
}

async function handleAdminUnassignPatient() {
    const patientId = parseInt(document.getElementById("assign-patient-select")?.value || "0", 10);
    if (!patientId) return;
    try {
        const res = await apiRequest(`/api/admin/patients/${patientId}/assign`, {
            method: "PUT",
            body: JSON.stringify({ worker_id: null })
        });
        if (res) {
            showToast(res.message, "success");
            await loadAdminPatientsData();
            await loadAdminSystemLogs();
            if (window.CareConnect) {
                await window.CareConnect.loadAdminAssignmentHistory();
                await window.CareConnect.loadAdminConnectivityOverview();
            }
        }
    } catch (_) {}
}

async function loadAdminPasswordResetRequests() {
    const tbody = document.getElementById("adm-reset-requests-tbody");
    if (!tbody) return;
    try {
        const rows = await apiRequest("/api/admin/password-reset-requests");
        if (!Array.isArray(rows) || rows.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" class="text-center py-6 text-base text-[var(--text-muted)]">No password reset requests submitted.</td></tr>`;
            return;
        }
        tbody.innerHTML = rows.map(r => {
            const statusClass = r.status === "pending" ? "badge-gold" : (r.status === "approved" || r.status === "completed") ? "badge-sage" : "badge-alert";
            const actions = r.status === "pending"
                ? `<div class="flex justify-end gap-2"><button type="button" onclick="approvePasswordReset(${r.id})" class="btn btn-primary btn-sm">${escapeAdminHtml(t("admin_reset_approve", "Approve"))}</button><button type="button" onclick="rejectPasswordReset(${r.id})" class="btn btn-danger-outline btn-sm">${escapeAdminHtml(t("admin_reset_reject", "Reject"))}</button></div>`
                : `<span class="text-base text-[var(--text-muted)]">${escapeAdminHtml(r.reviewed_at || r.status)}</span>`;
            return `
                <tr>
                    <td class="font-mono text-base">${escapeAdminHtml(r.username)}</td>
                    <td class="font-semibold text-[var(--text)]">${escapeAdminHtml(r.full_name)}</td>
                    <td>${escapeAdminHtml(formatLogRole(r.role))}</td>
                    <td>${escapeAdminHtml(r.reason || "—")}</td>
                    <td><span class="badge ${statusClass}">${escapeAdminHtml(r.status)}</span></td>
                    <td>${escapeAdminHtml(r.created_at || "")}</td>
                    <td class="text-right">${actions}</td>
                </tr>
            `;
        }).join("");
        renderAdminAssignmentSelectors();
    } catch (_) {}
}

async function approvePasswordReset(requestId) {
    try {
        const res = await apiRequest(`/api/admin/password-reset-requests/${requestId}/approve`, {
            method: "POST",
            body: JSON.stringify({})
        });
        if (res) {
            const banner = document.getElementById("adm-reset-code-banner");
            if (banner) {
                banner.innerHTML = `<strong>One-time reset code for ${escapeAdminHtml(res.username)}:</strong> <span class="font-mono font-bold text-lg">${escapeAdminHtml(res.reset_code)}</span> — ${escapeAdminHtml(res.message)}`;
                banner.hidden = false;
            }
            showToast("Password reset request approved.", "success");
            await loadAdminPasswordResetRequests();
            await loadAdminSystemLogs();
        }
    } catch (_) {}
}

async function rejectPasswordReset(requestId) {
    try {
        const res = await apiRequest(`/api/admin/password-reset-requests/${requestId}/reject`, {
            method: "POST",
            body: JSON.stringify({})
        });
        if (res) {
            showToast(res.message, "success");
            await loadAdminPasswordResetRequests();
            await loadAdminSystemLogs();
        }
    } catch (_) {}
}



/**
 * Unified API Client with JWT Bearer Token Management & Notification Toasts
 */

const API_BASE = "";

function getToken() {
    return localStorage.getItem("auth_token");
}

function getUser() {
    try {
        const u = localStorage.getItem("auth_user");
        return u ? JSON.parse(u) : null;
    } catch (e) {
        return null;
    }
}

function setAuthSession(data) {
    if (data.access_token) {
        localStorage.setItem("auth_token", data.access_token);
        localStorage.setItem("auth_user", JSON.stringify({
            user_id: data.user_id,
            username: data.username,
            full_name: data.full_name,
            role: data.role,
            profile_id: data.profile_id,
            preferred_language: data.preferred_language
        }));
        if (data.preferred_language) {
            localStorage.setItem("app_lang", data.preferred_language);
        }
    }
}

async function fetchProtectedDocumentBlob(documentId) {
    const token = getToken();
    if (!token) throw new Error("Please sign in to view this medical record.");
    const response = await fetch(`/api/documents/${encodeURIComponent(documentId)}/file`, {
        headers: { Authorization: `Bearer ${token}` }
    });
    if (!response.ok) {
        let message = "Could not open the medical document.";
        try {
            const body = await response.json();
            message = body.detail || message;
        } catch (_) {}
        throw new Error(message);
    }
    return response.blob();
}

async function openProtectedDocumentFile(documentId) {
    // Open a same-origin placeholder synchronously so popup blockers do not
    // prevent the authenticated fetch from displaying the document.
    const popup = window.open("about:blank", "_blank");
    try {
        const blob = await fetchProtectedDocumentBlob(documentId);
        const objectUrl = URL.createObjectURL(blob);
        if (popup && !popup.closed) {
            popup.location.href = objectUrl;
        } else {
            const link = document.createElement("a");
            link.href = objectUrl;
            link.download = `medical-document-${documentId}`;
            document.body.appendChild(link);
            link.click();
            link.remove();
        }
        // Keep the object URL alive while the viewer tab is loading/reading it.
        window.setTimeout(() => URL.revokeObjectURL(objectUrl), 5 * 60 * 1000);
    } catch (error) {
        if (popup && !popup.closed) popup.close();
        showToast(error.message || "Could not open the medical document.", "error");
    }
}

function clearAuthSession() {
    localStorage.removeItem("auth_token");
    localStorage.removeItem("auth_user");
    window.location.href = "/";
}

async function apiRequest(endpoint, options = {}) {
    const token = getToken();
    const headers = options.headers || {};

    if (token) {
        headers["Authorization"] = `Bearer ${token}`;
    }

    if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
    }

    const config = {
        ...options,
        headers,
        cache: options.cache || (endpoint.startsWith("/api/") ? "no-store" : "default")
    };

    try {
        const response = await fetch(`${API_BASE}${endpoint}`, config);

        if (response.status === 401) {
            // Unauthorized or token expired
            if (!endpoint.includes("/login")) {
                showToast("Session expired. Please log in again.", "warning");
                clearAuthSession();
                return null;
            }
        }

        const data = await response.json();
        if (!response.ok) {
            const errorMsg = data.detail || data.message || "An error occurred.";
            showToast(errorMsg, "error");
            throw new Error(errorMsg);
        }

        return data;
    } catch (error) {
        if (!navigator.onLine) {
            showToast("Offline: This online feature requires an internet connection.", "warning");
        }
        console.error(`API Error on ${endpoint}:`, error);
        throw error;
    }
}

// Toast Notifications
function showToast(message, type = "info") {
    let container = document.getElementById("toast-container");
    if (!container) {
        container = document.createElement("div");
        container.id = "toast-container";
        container.className = "fixed bottom-5 right-5 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none";
        document.body.appendChild(container);
    }

    const toast = document.createElement("div");
    toast.className = `p-4 rounded-xl shadow-lg border pointer-events-auto transform transition-all duration-300 flex items-start gap-3 text-base`;

    let statusLabel = "Notice";
    let bgClasses = "bg-[var(--surface)] text-[var(--text)] border-[var(--border)]";

    if (type === "success") {
        statusLabel = "Success";
        bgClasses = "bg-[var(--secondary-tint)] text-[var(--secondary-hover)] border-[var(--secondary)]";
    } else if (type === "error") {
        statusLabel = "Error";
        bgClasses = "bg-[var(--warn-bg)] text-[var(--danger)] border-[var(--danger)]";
    } else if (type === "warning") {
        statusLabel = "Warning";
        bgClasses = "bg-[var(--warn-bg)] text-[var(--warn-text)] border-[var(--warn-text)]";
    }

    toast.className += ` ${bgClasses}`;
    const labelEl = document.createElement("span");
    labelEl.className = "text-base font-bold";
    labelEl.textContent = statusLabel;
    const msgEl = document.createElement("div");
    msgEl.className = "flex-1 font-medium";
    msgEl.textContent = String(message ?? "");
    toast.append(labelEl, msgEl);

    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = "0";
        toast.style.transform = "translateY(10px)";
        setTimeout(() => toast.remove(), 300);
    }, 4500);
}



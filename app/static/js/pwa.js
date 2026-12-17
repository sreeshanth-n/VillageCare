/**
 * VillageCare PWA Manager
 * - Registers /sw.js service worker at root scope
 * - Exposes visible "Install VillageCare" prompt only when supported by browser
 * - Shows clear offline/online banner and triggers reconnect refresh
 * - Shows browser/PWA medication reminder notifications ONLY when user opted in
 */
(function () {
    let deferredInstallPrompt = null;
    let swRegistration = null;

    function translate(key, fallback) {
        if (typeof window.t === "function") {
            const val = window.t(key);
            if (val && val !== key) return val;
        }
        return fallback;
    }

    function ensureOfflineBanner() {
        let banner = document.getElementById("pwa-offline-banner");
        if (!banner) {
            banner = document.createElement("div");
            banner.id = "pwa-offline-banner";
            banner.className = "pwa-offline-banner";
            banner.setAttribute("role", "status");
            banner.setAttribute("aria-live", "polite");
            banner.hidden = true;
            banner.innerHTML = `<span id="pwa-offline-banner-text"></span>`;
            const mainHost = document.querySelector(".app-main") || document.body;
            const topbar = mainHost.querySelector(".app-topbar") || mainHost.querySelector("header");
            if (topbar && topbar.nextSibling) {
                topbar.parentNode.insertBefore(banner, topbar.nextSibling);
            } else {
                mainHost.insertBefore(banner, mainHost.firstChild);
            }
        }
        return banner;
    }

    function syncNetworkBanner() {
        const banner = ensureOfflineBanner();
        const textEl = document.getElementById("pwa-offline-banner-text");
        const isOnline = navigator.onLine !== false;
        banner.hidden = isOnline;
        banner.style.display = isOnline ? "none" : "flex";
        if (!isOnline && textEl) {
            textEl.textContent = translate(
                "pwa_offline_banner",
                "You are offline. Saved health guides and emergency helplines (108/102/104) remain available. Assistant chat, uploads, and health center search require internet."
            );
        }
    }

    function isInstalledPwa() {
        try {
            if (window.matchMedia && (
                window.matchMedia("(display-mode: standalone)").matches
                || window.matchMedia("(display-mode: fullscreen)").matches
            )) {
                return true;
            }
            if (window.navigator && window.navigator.standalone === true) return true;
            if (document.referrer && document.referrer.startsWith("android-app://")) return true;
            if (localStorage.getItem("vc_pwa_installed") === "1") return true;
        } catch (_) {}
        return false;
    }

    function ensureInstallButtons() {
        const canShow = Boolean(deferredInstallPrompt) && !isInstalledPwa();
        document.querySelectorAll("[data-pwa-install-btn]").forEach((btn, idx) => {
            const visible = canShow && (idx === 0 || btn.id === "pwa-install-btn");
            btn.hidden = !visible;
            btn.style.display = visible ? "inline-flex" : "none";
        });

        const topbarRight = document.querySelector(".app-topbar .topbar-right")
            || document.querySelector(".app-topbar > div:last-child")
            || document.querySelector("header > div > div:last-child");
        const existingTopbarBtn = document.getElementById("pwa-install-btn");
        if (existingTopbarBtn) {
            existingTopbarBtn.hidden = !canShow;
            existingTopbarBtn.style.display = canShow ? "inline-flex" : "none";
        } else if (topbarRight && canShow) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.id = "pwa-install-btn";
            btn.setAttribute("data-pwa-install-btn", "true");
            btn.className = "btn btn-outline btn-sm pwa-install-btn";
            btn.hidden = !canShow;
            btn.style.display = canShow ? "inline-flex" : "none";
            btn.innerHTML = `<i data-lucide="download" class="w-4 h-4"></i><span>${translate("pwa_install_button", "Install VillageCare")}</span>`;
            btn.addEventListener("click", promptInstall);
            topbarRight.insertBefore(btn, topbarRight.firstChild);
            if (window.lucide?.createIcons) window.lucide.createIcons();
        }
    }

    async function promptInstall() {
        if (!deferredInstallPrompt) return false;
        deferredInstallPrompt.prompt();
        const choice = await deferredInstallPrompt.userChoice;
        if (choice && choice.outcome === "accepted") {
            deferredInstallPrompt = null;
            ensureInstallButtons();
            return true;
        }
        return false;
    }

    async function showMedicationNotification(title, body) {
        if (!("Notification" in window) || Notification.permission !== "granted") return false;
        try {
            if (swRegistration && typeof swRegistration.showNotification === "function") {
                await swRegistration.showNotification(title, {
                    body,
                    icon: "/static/icons/icon-192.png",
                    badge: "/static/icons/icon-192.png",
                    tag: "villagecare-medication-reminder",
                });
                return true;
            }
            new Notification(title, { body, icon: "/static/icons/icon-192.png" });
            return true;
        } catch (_err) {
            return false;
        }
    }

    window.addEventListener("beforeinstallprompt", (event) => {
        event.preventDefault();
        try { localStorage.removeItem("vc_pwa_installed"); } catch (_) {}
        deferredInstallPrompt = event;
        ensureInstallButtons();
    });

    window.addEventListener("appinstalled", () => {
        deferredInstallPrompt = null;
        try { localStorage.setItem("vc_pwa_installed", "1"); } catch (_) {}
        ensureInstallButtons();
        if (typeof window.showToast === "function") {
            window.showToast(translate("pwa_installed_toast", "VillageCare installed on your device."), "success");
        }
    });

    window.addEventListener("offline", () => {
        syncNetworkBanner();
        window.dispatchEvent(new CustomEvent("villagecare:offline"));
    });

    window.addEventListener("online", () => {
        syncNetworkBanner();
        if (typeof window.showToast === "function") {
            window.showToast(translate("pwa_online_reconnected", "Back online. Connection restored."), "success");
        }
        window.dispatchEvent(new CustomEvent("villagecare:reconnected"));
    });

    document.addEventListener("DOMContentLoaded", async () => {
        ensureOfflineBanner();
        syncNetworkBanner();
        ensureInstallButtons();

        if ("serviceWorker" in navigator) {
            try {
                swRegistration = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
                if (swRegistration && typeof swRegistration.update === "function") {
                    swRegistration.update().catch(() => undefined);
                }
            } catch (err) {
                console.warn("Service worker registration skipped:", err);
            }
        }
    });

    window.PwaApp = {
        promptInstall,
        showMedicationNotification,
        isOnline: () => navigator.onLine !== false,
        isInstalled: isInstalledPwa,
        canInstall: () => Boolean(deferredInstallPrompt) && !isInstalledPwa(),
    };
})();

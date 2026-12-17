/* Accessibility, Text Scaling, Off-Canvas Drawer & Shared Skeleton Utilities */
(function () {
    const TEXT_SCALE_VALUES = {
        small: 0.94,
        normal: 1.0,
        large: 1.15,
        xlarge: 1.3
    };
    const SCALE_STORAGE_KEY = "villagecare_text_scale";
    let lastDrawerTrigger = null;

    function normalizeScale(scale) {
        const key = String(scale || "").trim().toLowerCase();
        return Object.prototype.hasOwnProperty.call(TEXT_SCALE_VALUES, key) ? key : "normal";
    }

    function getTextScale() {
        try {
            return normalizeScale(localStorage.getItem(SCALE_STORAGE_KEY));
        } catch {
            return "normal";
        }
    }

    function applyTextScale(scale) {
        const key = normalizeScale(scale);
        const factor = TEXT_SCALE_VALUES[key];
        const root = document.documentElement;
        if (root) {
            root.dataset.textScale = key;
            root.style.setProperty("--text-scale", String(factor));
        }
        document.querySelectorAll(".text-scale-btn").forEach(button => {
            const active = button.dataset.scale === key;
            button.classList.toggle("btn-primary", active);
            button.classList.toggle("btn-outline", !active);
            button.setAttribute("aria-pressed", active ? "true" : "false");
        });
        return key;
    }

    function setTextScale(scale) {
        const key = applyTextScale(scale);
        try {
            localStorage.setItem(SCALE_STORAGE_KEY, key);
        } catch { /* Storage can be disabled */ }
        window.dispatchEvent(new CustomEvent("textScaleChanged", { detail: { scale: key, factor: TEXT_SCALE_VALUES[key] } }));
        return key;
    }

    function toggleSidebarDrawer(forceOpen = null) {
        const sidebar = document.getElementById("app-sidebar");
        const backdrop = document.getElementById("sidebar-backdrop");
        if (!sidebar || !backdrop) return false;

        const currentlyOpen = sidebar.classList.contains("sidebar-open");
        const nextOpen = typeof forceOpen === "boolean" ? forceOpen : !currentlyOpen;

        if (nextOpen && !currentlyOpen) {
            const trigger = document.activeElement;
            if (trigger && trigger.matches("button, a, [tabindex]")) {
                lastDrawerTrigger = trigger;
            } else {
                lastDrawerTrigger = document.querySelector(".topbar-mobile-drawer-btn, .menu-toggle-btn");
            }
        }

        sidebar.classList.toggle("sidebar-open", nextOpen);
        backdrop.classList.toggle("active", nextOpen);
        document.body?.classList?.toggle("drawer-open", nextOpen);

        const triggerBtn = document.querySelector(".topbar-mobile-drawer-btn, .menu-toggle-btn");
        if (triggerBtn) triggerBtn.setAttribute("aria-expanded", nextOpen ? "true" : "false");

        if (nextOpen) {
            const firstNav = sidebar.querySelector(".sidebar-link, button, a");
            firstNav?.focus?.({ preventScroll: true });
        } else if (currentlyOpen && lastDrawerTrigger && typeof lastDrawerTrigger.focus === "function") {
            lastDrawerTrigger.focus({ preventScroll: true });
            lastDrawerTrigger = null;
        }
        return nextOpen;
    }

    function renderSkeletonRows(tbodyEl, cols = 5, rows = 4) {
        if (!tbodyEl) return;
        const cells = Array.from({ length: cols }, () => `<td><div class="vc-skeleton vc-skeleton-line"></div></td>`).join("");
        tbodyEl.innerHTML = Array.from({ length: rows }, () => `<tr>${cells}</tr>`).join("");
    }

    function renderSkeletonCards(containerEl, count = 3) {
        if (!containerEl) return;
        containerEl.innerHTML = Array.from({ length: count }, () => `<div class="vc-skeleton vc-skeleton-card"></div>`).join("");
    }

    let activeProfileTrigger = null;

    function closeAllProfileMenus(restoreFocus = false) {
        document.querySelectorAll(".header-profile-dropdown.active, .app-topbar .popover-menu.active").forEach(menu => {
            menu.classList.remove("active");
            menu.setAttribute("aria-hidden", "true");
        });
        document.querySelectorAll("[aria-controls]").forEach(btn => {
            if (btn.getAttribute("aria-haspopup") === "menu") {
                btn.setAttribute("aria-expanded", "false");
            }
        });
        if (restoreFocus && activeProfileTrigger && typeof activeProfileTrigger.focus === "function") {
            activeProfileTrigger.focus({ preventScroll: true });
        }
        activeProfileTrigger = null;
    }

    function toggleHeaderProfileMenu(menuId, triggerEl = null) {
        const menu = document.getElementById(menuId);
        if (!menu) return false;
        const willOpen = !menu.classList.contains("active");
        closeAllProfileMenus(false);
        if (willOpen) {
            const btn = triggerEl || document.querySelector(`[aria-controls="${menuId}"]`);
            menu.classList.add("active");
            menu.setAttribute("aria-hidden", "false");
            if (btn) {
                btn.setAttribute("aria-expanded", "true");
                activeProfileTrigger = btn;
            }
        }
        return willOpen;
    }

    function stampResponsiveTableLabels(root = document) {
        root.querySelectorAll("table.hospital-table").forEach(table => {
            const headers = Array.from(table.querySelectorAll("thead th")).map(th =>
                (th.innerText || th.textContent || "").trim().replace(/\s+/g, " ")
            );
            if (!headers.length) return;
            table.querySelectorAll("tbody tr").forEach(tr => {
                const cells = Array.from(tr.children).filter(el => el.tagName === "TD");
                if (cells.length === 1 && cells[0].hasAttribute("colspan")) {
                    cells[0].removeAttribute("data-label");
                    return;
                }
                cells.forEach((td, idx) => {
                    const lbl = headers[idx] || "";
                    if (lbl && td.getAttribute("data-label") !== lbl) {
                        td.setAttribute("data-label", lbl);
                    }
                });
            });
        });
    }

    window.getTextScale = getTextScale;
    window.setTextScale = setTextScale;
    window.applyTextScale = applyTextScale;
    window.toggleHeaderProfileMenu = toggleHeaderProfileMenu;
    window.closeAllProfileMenus = closeAllProfileMenus;
    window.VillageCareUI = {
        toggleSidebarDrawer,
        renderSkeletonRows,
        renderSkeletonCards,
        toggleHeaderProfileMenu,
        closeAllProfileMenus,
        stampResponsiveTableLabels,
    };

    // Apply immediately before paint to avoid size flash across routes.
    applyTextScale(getTextScale());

    function ensureAriaLabels(root = document) {
        root.querySelectorAll("button, a, .sidebar-link, .nav-link").forEach(control => {
            const visibleText = (control.innerText || control.textContent || "").trim().replace(/\s+/g, " ");
            const icon = control.querySelector("[data-lucide]")?.getAttribute("data-lucide") || "";
            const label = control.getAttribute("aria-label") || visibleText || icon.replaceAll("-", " ");
            if (icon && !visibleText && label && !control.hasAttribute("aria-label")) {
                control.setAttribute("aria-label", label);
            }
            if (control.hasAttribute("data-tip")) {
                control.removeAttribute("data-tip");
            }
        });
    }

    document.addEventListener("keydown", (event) => {
        if (event.key !== "Escape") return;
        if (document.querySelector(".header-profile-dropdown.active, .app-topbar .popover-menu.active")) {
            closeAllProfileMenus(true);
            return;
        }
        const sidebar = document.getElementById("app-sidebar");
        if (sidebar?.classList.contains("sidebar-open")) {
            toggleSidebarDrawer(false);
            return;
        }
        document.querySelectorAll(".mobile-more-sheet.active").forEach(sheet => {
            sheet.classList.remove("active");
        });
        document.querySelectorAll(".modal-overlay.active").forEach(modal => {
            modal.classList.remove("active");
        });
    });

    document.addEventListener("click", (event) => {
        const target = event.target;
        if (!(target instanceof Element)) return;
        if (!target.closest(".topbar-profile-wrap, .popover-menu, .header-profile-dropdown")) {
            closeAllProfileMenus(false);
        }
    });

    function animateStatValue(el) {
        if (!el || el.dataset.vcCounted === "1") return;
        const motionOk = !window.matchMedia || window.matchMedia("(prefers-reduced-motion: no-preference)").matches;
        if (!motionOk) {
            el.dataset.vcCounted = "1";
            return;
        }
        const raw = (el.textContent || "").trim();
        const match = raw.match(/^(\d+)(%?)$/);
        if (!match) return;
        const target = parseInt(match[1], 10);
        const suffix = match[2] || "";
        if (!target || target <= 0) return;

        el.dataset.vcCounted = "1";
        el.dataset.vcAnimating = "1";
        const duration = 800;
        const start = performance.now();
        function step(now) {
            const progress = Math.min(1, (now - start) / duration);
            const eased = 1 - Math.pow(1 - progress, 3);
            const current = Math.round(target * eased);
            el.textContent = `${current}${suffix}`;
            if (progress < 1) {
                requestAnimationFrame(step);
            } else {
                el.textContent = `${target}${suffix}`;
                delete el.dataset.vcAnimating;
            }
        }
        requestAnimationFrame(step);
    }

    function initStatCountUp() {
        const els = document.querySelectorAll(".stat-value");
        if (!els.length) return;
        if ("IntersectionObserver" in window) {
            const io = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        const raw = (entry.target.textContent || "").trim();
                        if (/^[1-9]\d*%?$/.test(raw)) {
                            animateStatValue(entry.target);
                            io.unobserve(entry.target);
                        }
                    }
                });
            }, { threshold: 0.25 });
            els.forEach(el => io.observe(el));
        }
    }

    document.addEventListener("DOMContentLoaded", () => {
        applyTextScale(getTextScale());
        ensureAriaLabels();
        stampResponsiveTableLabels();
        initStatCountUp();
        new MutationObserver(changes => changes.forEach(change => {
            if (change.target.nodeType === Node.ELEMENT_NODE) {
                if (change.target.classList?.contains("stat-value") && change.target.dataset.vcAnimating !== "1") {
                    animateStatValue(change.target);
                }
                ensureAriaLabels(change.target);
                stampResponsiveTableLabels(change.target.closest("table")?.parentElement || change.target);
            }
            if (change.target.nodeType === Node.TEXT_NODE && change.target.parentElement?.classList?.contains("stat-value")) {
                const statEl = change.target.parentElement;
                if (statEl.dataset.vcAnimating !== "1") {
                    animateStatValue(statEl);
                }
            }
            change.addedNodes.forEach(node => {
                if (node.nodeType === Node.ELEMENT_NODE) {
                    ensureAriaLabels(node);
                    stampResponsiveTableLabels(node.closest?.("table")?.parentElement || node);
                }
            });
        })).observe(document.body, { childList: true, subtree: true, characterData: true });
    });
})();

(function () {
    const body = document.body;
    if (!body || !body.classList.contains("landing-body")) return;

    const backdrop = document.createElement("div");
    backdrop.className = "landing-backdrop";
    backdrop.setAttribute("aria-hidden", "true");
    body.insertBefore(backdrop, body.firstChild);

    const motionPreference = window.matchMedia("(prefers-reduced-motion: reduce)");
    const canObserve = "IntersectionObserver" in window;
    const motionEnabled = () => !motionPreference.matches;

    if (canObserve && motionEnabled()) {
        body.classList.add("landing-motion-ready");
        const revealTargets = [
            ...document.querySelectorAll(".landing-reveal"),
            ...document.querySelectorAll(".tour-screenshot-frame")
        ];
        revealTargets.forEach((target) => {
            target.classList.add("landing-preview-reveal", "is-pending");
        });

        const revealObserver = new IntersectionObserver((entries, observer) => {
            entries.forEach((entry) => {
                if (!entry.isIntersecting) return;
                entry.target.classList.remove("is-pending");
                entry.target.classList.add("is-visible");
                observer.unobserve(entry.target);
            });
        }, { threshold: 0.12, rootMargin: "0px 0px -5% 0px" });

        revealTargets.forEach((target) => revealObserver.observe(target));
    }

    const supportsParallax = () => motionEnabled() && window.innerWidth > 900;
    let targetY = 0;
    let currentY = 0;
    let frameId = 0;

    function animateBackdrop() {
        frameId = 0;
        currentY += (targetY - currentY) * 0.06;
        if (Math.abs(targetY - currentY) < 0.08) currentY = targetY;
        backdrop.style.setProperty("--landing-parallax-y", `${currentY.toFixed(2)}px`);
        if (currentY !== targetY) frameId = requestAnimationFrame(animateBackdrop);
    }

    function updateParallaxTarget() {
        targetY = supportsParallax() ? Math.min(window.scrollY * 0.012, 9) : 0;
        if (!frameId && currentY !== targetY) frameId = requestAnimationFrame(animateBackdrop);
    }

    if (window.innerWidth > 900 && motionEnabled()) {
        window.addEventListener("scroll", updateParallaxTarget, { passive: true });
        window.addEventListener("resize", updateParallaxTarget, { passive: true });
        motionPreference.addEventListener?.("change", updateParallaxTarget);
    }
})();

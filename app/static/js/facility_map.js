/**
 * Interactive offline-safe SVG Facility Map for VillageCare
 * Plots patient current/search origin and registered facilities using actual coordinates.
 */
(function () {
    const MAP_WIDTH = 720;
    const MAP_HEIGHT = 360;
    const PADDING = 44;

    let currentState = {
        origin: null,
        facilities: [],
        selectedId: null,
        zoom: 1,
    };

    function escapeMapHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, ch => ({
            "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;"
        }[ch]));
    }

    function haversineKm(lat1, lon1, lat2, lon2) {
        const toRad = d => (d * Math.PI) / 180;
        const dLat = toRad(lat2 - lat1);
        const dLon = toRad(lon2 - lon1);
        const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
        return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    }

    function projectPoints(points) {
        let minLat = Math.min(...points.map(p => p.lat));
        let maxLat = Math.max(...points.map(p => p.lat));
        let minLon = Math.min(...points.map(p => p.lon));
        let maxLon = Math.max(...points.map(p => p.lon));

        const midLat = (minLat + maxLat) / 2;
        const midLon = (minLon + maxLon) / 2;
        const baseSpanLat = Math.max(maxLat - minLat, 0.04);
        const baseSpanLon = Math.max(maxLon - minLon, 0.04);
        const spanLat = (baseSpanLat * 1.35) / Math.max(currentState.zoom, 0.5);
        const spanLon = (baseSpanLon * 1.35) / Math.max(currentState.zoom, 0.5);

        minLat = midLat - spanLat / 2;
        maxLat = midLat + spanLat / 2;
        minLon = midLon - spanLon / 2;
        maxLon = midLon + spanLon / 2;

        const plotW = MAP_WIDTH - PADDING * 2;
        const plotH = MAP_HEIGHT - PADDING * 2;

        return {
            minLat, maxLat, minLon, maxLon,
            scaleKm: Math.max(1, Math.round(haversineKm(midLat, minLon, midLat, maxLon) * 0.25)),
            toXY(lat, lon) {
                const x = PADDING + ((lon - minLon) / (maxLon - minLon || 1)) * plotW;
                const y = MAP_HEIGHT - PADDING - ((lat - minLat) / (maxLat - minLat || 1)) * plotH;
                return {
                    x: Math.max(18, Math.min(MAP_WIDTH - 18, x)),
                    y: Math.max(18, Math.min(MAP_HEIGHT - 18, y)),
                };
            }
        };
    }

    function renderSelectedDetail(container, facility) {
        const card = container.querySelector("#facility-map-detail");
        if (!card) return;
        if (!facility) {
            card.hidden = true;
            card.replaceChildren();
            return;
        }
        const directions = facility.latitude != null && facility.longitude != null
            ? `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(`${facility.latitude},${facility.longitude}`)}`
            : `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(`${facility.name}, ${facility.address || facility.locality || ""}, ${facility.district || ""}`)}`;
        const translate = typeof window.t === "function" ? window.t : (_k, fb) => fb || _k;
        const verifiedLabel = facility.verified
            ? translate("facility_verified_badge", "Verified facility")
            : translate("facility_unverified_badge", "Unverified / sample entry");

        card.hidden = false;
        card.innerHTML = `
            <div class="flex flex-wrap items-start justify-between gap-3">
                <div class="space-y-1 min-w-0">
                    <div class="flex flex-wrap items-center gap-2">
                        <h4 class="text-base font-bold text-[var(--text)]">${escapeMapHtml(facility.name)}</h4>
                        <span class="badge ${facility.verified ? "badge-active" : ""}">${escapeMapHtml(verifiedLabel)}</span>
                    </div>
                    <p class="text-base text-[var(--text-muted)]">${escapeMapHtml(facility.facility_type)} · ${escapeMapHtml(facility.address || facility.locality || "")}</p>
                    <p class="text-base text-[var(--text)]">${facility.distance_km != null ? `${facility.distance_km} km` : escapeMapHtml(translate("facility_distance_unavailable", "Distance shown after location search"))}${facility.phone ? ` · ${escapeMapHtml(facility.phone)}` : ""}</p>
                </div>
                <div class="flex flex-wrap gap-2">
                    ${facility.phone ? `<a class="btn btn-primary btn-sm" href="tel:${encodeURIComponent(facility.phone)}"><i data-lucide="phone" class="w-4 h-4"></i><span>${escapeMapHtml(translate("facility_call", "Call"))}</span></a>` : ""}
                    <a class="btn btn-outline btn-sm" href="${directions}" target="_blank" rel="noopener"><i data-lucide="navigation" class="w-4 h-4"></i><span>${escapeMapHtml(translate("facility_directions", "Open directions"))}</span></a>
                </div>
            </div>
        `;
        if (window.lucide?.createIcons) window.lucide.createIcons();
    }

    function render(containerId, facilities, origin = null) {
        const container = document.getElementById(containerId);
        if (!container) return;
        const translate = typeof window.t === "function" ? window.t : (_k, fb) => fb || _k;

        const mappable = (Array.isArray(facilities) ? facilities : []).filter(
            item => typeof item.latitude === "number" && typeof item.longitude === "number"
        );
        const hasOrigin = origin && typeof origin.latitude === "number" && typeof origin.longitude === "number";

        currentState.origin = hasOrigin ? origin : null;
        currentState.facilities = mappable;
        if (currentState.selectedId && !mappable.some(f => f.id === currentState.selectedId)) {
            currentState.selectedId = null;
        }
        if (!currentState.selectedId && mappable.length) {
            currentState.selectedId = mappable[0].id;
        }

        const points = [];
        if (hasOrigin) points.push({ lat: origin.latitude, lon: origin.longitude });
        mappable.forEach(item => points.push({ lat: item.latitude, lon: item.longitude }));

        if (!points.length) {
            container.innerHTML = `<div class="facility-map-empty">${escapeMapHtml(translate("facility_map_empty", "No facility coordinates to display yet. Use your location or search a city, district, or PIN code."))}</div>`;
            return;
        }

        const proj = projectPoints(points);
        const gridLines = [];
        for (let i = 1; i <= 3; i += 1) {
            const gx = Math.round((MAP_WIDTH / 4) * i);
            const gy = Math.round((MAP_HEIGHT / 4) * i);
            gridLines.push(`<line x1="${gx}" y1="0" x2="${gx}" y2="${MAP_HEIGHT}" class="facility-map-grid" />`);
            gridLines.push(`<line x1="0" y1="${gy}" x2="${MAP_WIDTH}" y2="${gy}" class="facility-map-grid" />`);
        }

        const originMarker = hasOrigin ? (() => {
            const pos = proj.toXY(origin.latitude, origin.longitude);
            const title = origin.source === "gps"
                ? translate("facility_you_are_here", "Your location")
                : (origin.label || translate("facility_search_center", "Search area"));
            return `
                <g class="facility-map-origin" transform="translate(${pos.x.toFixed(1)}, ${pos.y.toFixed(1)})">
                    <circle r="15" class="facility-origin-halo"></circle>
                    <circle r="7" class="facility-origin-dot"></circle>
                    <rect x="12" y="-12" width="128" height="24" rx="5" class="facility-label-box"></rect>
                    <text x="18" y="4" class="facility-label-text">${escapeMapHtml(title.slice(0, 18))}</text>
                </g>
            `;
        })() : "";

        const facilityMarkers = mappable.map((item, idx) => {
            const pos = proj.toXY(item.latitude, item.longitude);
            const selected = item.id === currentState.selectedId;
            const radius = selected ? 14 : 11;
            const markerClass = item.verified ? "facility-pin-verified" : "facility-pin-unverified";
            return `
                <g class="facility-map-pin ${markerClass} ${selected ? "is-selected" : ""}" data-facility-id="${item.id}" role="button" tabindex="0" aria-label="${escapeMapHtml(item.name)}" transform="translate(${pos.x.toFixed(1)}, ${pos.y.toFixed(1)})">
                    <circle r="${radius}"></circle>
                    <text text-anchor="middle" y="5" class="facility-pin-num">${idx + 1}</text>
                </g>
            `;
        }).join("");

        const externalMapHref = hasOrigin
            ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${origin.latitude},${origin.longitude}`)}`
            : `https://www.google.com/maps/search/${encodeURIComponent(mappable[0] ? `${mappable[0].name} ${mappable[0].district}` : "hospitals")}`;

        container.innerHTML = `
            <div class="facility-map-shell">
                <div class="facility-map-toolbar">
                    <div class="flex flex-wrap items-center gap-3">
                        <span class="facility-legend-item"><span class="facility-legend-dot is-origin"></span><span>${escapeMapHtml(translate("facility_legend_origin", "Your / Search Location"))}</span></span>
                        <span class="facility-legend-item"><span class="facility-legend-dot is-verified"></span><span>${escapeMapHtml(translate("facility_verified_badge", "Verified"))}</span></span>
                        <span class="facility-legend-item"><span class="facility-legend-dot is-unverified"></span><span>${escapeMapHtml(translate("facility_unverified_badge", "Unverified / Sample"))}</span></span>
                    </div>
                    <div class="flex flex-wrap items-center gap-1.5">
                        <button type="button" class="btn btn-outline btn-sm" data-map-action="zoom-in" aria-label="Zoom in">+</button>
                        <button type="button" class="btn btn-outline btn-sm" data-map-action="zoom-out" aria-label="Zoom out">-</button>
                        <button type="button" class="btn btn-outline btn-sm" data-map-action="zoom-reset">${escapeMapHtml(translate("facility_map_reset", "Reset"))}</button>
                        <a class="btn btn-outline btn-sm" href="${externalMapHref}" target="_blank" rel="noopener">${escapeMapHtml(translate("facility_open_maps_app", "Open Maps"))}</a>
                    </div>
                </div>
                <div class="facility-map-viewport">
                    <svg viewBox="0 0 ${MAP_WIDTH} ${MAP_HEIGHT}" class="facility-map-svg" role="img" aria-label="Interactive map of nearby healthcare centers">
                        <rect width="${MAP_WIDTH}" height="${MAP_HEIGHT}" class="facility-map-bg"></rect>
                        ${gridLines.join("")}
                        ${originMarker}
                        ${facilityMarkers}
                        <g transform="translate(16, ${MAP_HEIGHT - 22})">
                            <line x1="0" y1="0" x2="72" y2="0" class="facility-scale-line"></line>
                            <text x="0" y="-6" class="facility-scale-text">~${proj.scaleKm} km</text>
                        </g>
                    </svg>
                </div>
                <div id="facility-map-detail" class="facility-map-detail" hidden></div>
            </div>
        `;

        container.querySelectorAll(".facility-map-pin").forEach(pin => {
            const selectHandler = () => {
                currentState.selectedId = Number(pin.dataset.facilityId);
                render(containerId, facilities, origin);
            };
            pin.addEventListener("click", selectHandler);
            pin.addEventListener("keydown", e => {
                if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    selectHandler();
                }
            });
        });

        container.querySelector('[data-map-action="zoom-in"]')?.addEventListener("click", () => {
            currentState.zoom = Math.min(4, Number((currentState.zoom + 0.5).toFixed(2)));
            render(containerId, facilities, origin);
        });
        container.querySelector('[data-map-action="zoom-out"]')?.addEventListener("click", () => {
            currentState.zoom = Math.max(0.5, Number((currentState.zoom - 0.5).toFixed(2)));
            render(containerId, facilities, origin);
        });
        container.querySelector('[data-map-action="zoom-reset"]')?.addEventListener("click", () => {
            currentState.zoom = 1;
            render(containerId, facilities, origin);
        });

        const selected = mappable.find(item => item.id === currentState.selectedId) || mappable[0] || null;
        renderSelectedDetail(container, selected);
        if (window.lucide?.createIcons) window.lucide.createIcons();
    }

    function selectFacility(containerId, facilityId, facilities, origin) {
        currentState.selectedId = Number(facilityId);
        render(containerId, facilities, origin);
        document.getElementById(containerId)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    window.FacilityMap = { render, selectFacility };
})();

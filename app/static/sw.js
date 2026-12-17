/* VillageCare Conservative Service Worker v1
 * Caches static UI assets & non-PII public healthcare education guides ONLY.
 * Strictly NEVER caches auth tokens, prescriptions, patient/worker/admin data,
 * reminders, OCR results, or private API responses.
 */
const SW_VERSION = "villagecare-v23";
const STATIC_CACHE = `${SW_VERSION}-static`;
const GUIDES_CACHE = `${SW_VERSION}-guides`;

const ESSENTIAL_ASSETS = [
  "/",
  "/register",
  "/static/offline.html",
  "/manifest.webmanifest",
  "/static/favicon.svg",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
  "/static/css/style.css",
  "/static/css/theme.css",
  "/static/css/utilities.css",
  "/static/js/lucide.min.js",
  "/static/js/api.js",
  "/static/js/i18n.js",
  "/static/js/landing_i18n.js",
  "/static/js/ui_accessibility.js",
  "/static/js/navigation_guide.js",
  "/static/js/tts.js",
  "/static/js/pwa.js",
  "/static/js/facility_map.js",
  "/static/js/webrtc_call.js",
  "/static/js/care_connect.js"
];

const PUBLIC_GUIDE_PATHS = [
  "/api/healthcare/content",
  "/api/healthcare/first-aid",
  "/api/healthcare/symptoms",
  "/api/healthcare/emergency"
];

const SENSITIVE_API_PREFIXES = [
  "/api/auth/",
  "/api/patient/",
  "/api/worker/",
  "/api/admin/",
  "/api/documents/",
  "/api/ocr/",
  "/api/ai/",
  "/api/reminders/",
  "/api/voice/",
  "/api/appointments",
  "/api/messages",
  "/api/consultations",
  "/api/emergencies",
  "/api/healthcare/recommendations",
  "/api/healthcare/shared-guides",
  "/api/healthcare/facilities",
  "/uploads/"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then((cache) => cache.addAll(ESSENTIAL_ASSETS)).catch(() => undefined)
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key.startsWith("villagecare-") && key !== STATIC_CACHE && key !== GUIDES_CACHE)
          .map((oldKey) => caches.delete(oldKey))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "SKIP_WAITING") {
    self.skipWaiting();
  }
});

function isSensitiveRequest(request, url) {
  if (request.headers && request.headers.get("Authorization")) return true;
  if (request.method !== "GET") return true;
  return SENSITIVE_API_PREFIXES.some((prefix) => url.pathname.startsWith(prefix));
}

function isPublicGuideRequest(url) {
  return PUBLIC_GUIDE_PATHS.some((path) => url.pathname === path || url.pathname.startsWith(`${path}/`));
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);

  if (url.origin !== self.location.origin) return;
  if (isSensitiveRequest(request, url)) return;

  // Public healthcare education guides: network-first, cache only public non-PII JSON
  if (isPublicGuideRequest(url)) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok && response.status === 200) {
            const copy = response.clone();
            caches.open(GUIDES_CACHE).then((cache) => cache.put(request, copy)).catch(() => undefined);
          }
          return response;
        })
        .catch(() => caches.match(request))
    );
    return;
  }

  // Never cache other API routes
  if (url.pathname.startsWith("/api/")) return;

  // Navigation requests (HTML pages): fetch fresh HTML from server; do not serve stale authenticated portal HTML from cache
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request, { cache: "no-store" })
        .catch(async () => (await caches.match(request)) || (await caches.match("/static/offline.html")))
    );
    return;
  }

  // Static JS/CSS/icons/manifest: network-first (non-aggressive during active development) with cache fallback
  if (url.pathname.startsWith("/static/") || url.pathname === "/manifest.webmanifest") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok) {
            const copy = response.clone();
            caches.open(STATIC_CACHE).then((cache) => cache.put(request, copy)).catch(() => undefined);
          }
          return response;
        })
        .catch(() => caches.match(request))
    );
  }
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      if (clients.length > 0) {
        return clients[0].focus();
      }
      return self.clients.openWindow("/patient");
    })
  );
});

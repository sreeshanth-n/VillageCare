const assert = require("assert");
const fs = require("fs");
const vm = require("vm");

function createMockSwEnv(fetchImpl) {
  const listeners = {};
  const stores = new Map();
  const makeCache = (name) => {
    if (!stores.has(name)) stores.set(name, new Map());
    const map = stores.get(name);
    return {
      async addAll(urls) {
        for (const u of urls) map.set(u, { ok: true, status: 200, url: u, clone() { return this; } });
      },
      async put(req, res) {
        const key = typeof req === "string" ? req : req.url;
        map.set(key, res);
      },
      async match(req) {
        const key = typeof req === "string" ? req : req.url;
        return map.get(key);
      },
    };
  };

  const sandbox = {
    URL,
    Promise,
    self: {
      location: { origin: "http://127.0.0.1:8000" },
      addEventListener(type, fn) {
        listeners[type] = fn;
      },
      skipWaiting: () => Promise.resolve(),
      clients: { claim: () => Promise.resolve(), matchAll: () => Promise.resolve([]), openWindow: () => Promise.resolve() },
    },
    caches: {
      async open(name) { return makeCache(name); },
      async keys() { return [...stores.keys()]; },
      async delete(name) { return stores.delete(name); },
      async match(req) {
        const key = typeof req === "string" ? req : req.url;
        for (const m of stores.values()) {
          if (m.has(key)) return m.get(key);
        }
        return undefined;
      },
    },
    fetch: fetchImpl,
    console,
  };

  const swCode = fs.readFileSync("app/static/sw.js", "utf8");
  vm.runInNewContext(swCode, sandbox);
  return { listeners, stores, caches: sandbox.caches };
}

(async () => {
  let online = true;
  const mockFetch = async (req) => {
    if (!online) throw new Error("Network offline");
    return {
      ok: true,
      status: 200,
      url: req.url,
      clone() { return { ...this }; },
    };
  };

  const env = createMockSwEnv(mockFetch);

  // Install precaches static assets
  let installDone = Promise.resolve();
  env.listeners.install({ waitUntil(p) { installDone = p; } });
  await installDone;
  const staticStoreName = [...env.stores.keys()].find((k) => k.endsWith("-static"));
  assert.ok(staticStoreName);
  assert.ok(env.stores.get(staticStoreName).has("http://127.0.0.1:8000/static/offline.html") || env.stores.get(staticStoreName).has("/static/offline.html"));

  // Public healthcare guides GET is cached online and served offline
  let publicResPromise = null;
  env.listeners.fetch({
    request: { url: "http://127.0.0.1:8000/api/healthcare/content", method: "GET", headers: new Map(), mode: "cors" },
    respondWith(p) { publicResPromise = p; },
  });
  const res1 = await publicResPromise;
  assert.strictEqual(res1.status, 200);
  const guidesStoreName = [...env.stores.keys()].find((k) => k.endsWith("-guides"));
  assert.ok(guidesStoreName && env.stores.get(guidesStoreName).has("http://127.0.0.1:8000/api/healthcare/content"));

  // Private patient data & auth & voice & connectivity & facility endpoints MUST NOT be intercepted or cached
  for (const sensitiveUrl of [
    "http://127.0.0.1:8000/api/patient/profile",
    "http://127.0.0.1:8000/api/documents/1",
    "http://127.0.0.1:8000/api/auth/me",
    "http://127.0.0.1:8000/api/reminders",
    "http://127.0.0.1:8000/api/voice/query",
    "http://127.0.0.1:8000/api/appointments",
    "http://127.0.0.1:8000/api/messages/1",
    "http://127.0.0.1:8000/api/consultations/unified-record/1",
    "http://127.0.0.1:8000/api/emergencies",
    "http://127.0.0.1:8000/api/healthcare/facilities/search?latitude=17.3&longitude=78.4",
  ]) {
    let intercepted = false;
    env.listeners.fetch({
      request: { url: sensitiveUrl, method: "GET", headers: new Map([["Authorization", "Bearer secret"]]), mode: "cors" },
      respondWith() { intercepted = true; },
    });
    assert.strictEqual(intercepted, false, `Sensitive URL must bypass SW cache: ${sensitiveUrl}`);
  }

  // Going offline returns previously cached public health guides and offline fallback for navigation
  online = false;
  let offlineGuidePromise = null;
  env.listeners.fetch({
    request: { url: "http://127.0.0.1:8000/api/healthcare/content", method: "GET", headers: new Map(), mode: "cors" },
    respondWith(p) { offlineGuidePromise = p; },
  });
  const offlineGuide = await offlineGuidePromise;
  assert.strictEqual(offlineGuide.status, 200);

  let offlineNavPromise = null;
  env.listeners.fetch({
    request: { url: "http://127.0.0.1:8000/patient", method: "GET", headers: new Map(), mode: "navigate" },
    respondWith(p) { offlineNavPromise = p; },
  });
  const offlinePage = await offlineNavPromise;
  assert.ok(offlinePage && offlinePage.url === "/static/offline.html");

  console.log("SW cache versioning, privacy bypass, and offline fallback tests passed");
})();

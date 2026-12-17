const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

(async () => {
  const storageMap = new Map();
  const localStorage = {
    getItem: key => (storageMap.has(key) ? storageMap.get(key) : null),
    setItem: (key, val) => storageMap.set(key, String(val)),
    removeItem: key => storageMap.delete(key),
  };

  let synthSpeakCount = 0;
  let synthCancelCount = 0;
  const spokenUtterances = [];
  const mockSynth = {
    speaking: false,
    pending: false,
    paused: false,
    getVoices: () => [
      { name: "Microsoft Heera - English (India)", lang: "en-IN" },
      { name: "Microsoft Kalpana - Hindi (India)", lang: "hi-IN" },
    ],
    speak(utt) {
      synthSpeakCount += 1;
      this.speaking = true;
      spokenUtterances.push(utt);
    },
    cancel() {
      synthCancelCount += 1;
      this.speaking = false;
      this.pending = false;
    },
    resume() { this.paused = false; },
    addEventListener() {},
    removeEventListener() {},
  };

  function SpeechSynthesisUtterance(text) {
    this.text = text;
  }

  const audioInstances = [];
  class MockAudio {
    constructor(src) {
      this.src = src;
      this.paused = true;
      this.currentTime = 0;
      this.playCount = 0;
      this.pauseCount = 0;
      audioInstances.push(this);
    }
    removeAttribute(attr) {
      if (attr === "src") this.src = "";
    }
    play() {
      this.paused = false;
      this.playCount += 1;
      setTimeout(() => { this.onplay && this.onplay(); }, 0);
      return Promise.resolve();
    }
    pause() {
      this.paused = true;
      this.pauseCount += 1;
    }
  }

  let objectUrlSeq = 0;
  const activeUrls = new Set();
  const revokedUrls = [];
  const URLMock = {
    createObjectURL(blob) {
      objectUrlSeq += 1;
      const u = `blob:sarvam-${objectUrlSeq}-${blob.size}`;
      activeUrls.add(u);
      return u;
    },
    revokeObjectURL(u) {
      activeUrls.delete(u);
      revokedUrls.push(u);
    },
  };

  const fetchCalls = [];
  let nextFetchBehavior = () => ({
    ok: true,
    status: 200,
    blob: async () => ({ size: 128 }),
  });

  async function fetchMock(url, opts = {}) {
    fetchCalls.push({ url, opts, body: opts.body ? JSON.parse(opts.body) : null });
    return nextFetchBehavior(url, opts);
  }

  const window = {
    speechSynthesis: mockSynth,
    SpeechSynthesisUtterance,
    setTimeout,
    clearTimeout,
    localStorage,
    dispatchEvent: () => {},
    addEventListener: () => {},
    t: k => k,
    showToast: () => {},
  };

  const document = {
    hidden: false,
    body: null,
    documentElement: { dataset: {}, style: { setProperty: () => {} } },
    querySelectorAll: () => [],
    getElementById: () => null,
    addEventListener: () => {},
  };

  const context = {
    window,
    SpeechSynthesisUtterance,
    Audio: MockAudio,
    URL: URLMock,
    AbortController,
    fetch: fetchMock,
    getToken: () => "fake_jwt_token",
    document,
    localStorage,
    CustomEvent: function CustomEvent(n, init) { this.type = n; this.detail = init?.detail; },
    console,
    setTimeout,
    clearTimeout,
  };

  vm.runInNewContext(fs.readFileSync("app/static/js/tts.js", "utf8"), context);
  const va = window.voiceAssistant;

  // 1. User-triggered Sarvam playback with speed 1.25x & Telugu
  va.setSpeechRate(1.25);
  const started = await va.speak("శుభ్రమైన నీరు త్రాగండి.", "te", { cacheable: false });
  assert.equal(started, true);
  assert.equal(fetchCalls.length, 1);
  assert.equal(fetchCalls[0].url, "/api/voice/tts");
  assert.deepEqual(fetchCalls[0].body, {
    text: "శుభ్రమైన నీరు త్రాగండి.",
    language: "te-IN",
    pace: 1.25,
    cacheable: false,
  });
  assert.equal(audioInstances.length, 1);
  assert.equal(audioInstances[0].playCount, 1);
  assert.equal(activeUrls.size, 1);

  // 2. Starting new playback stops prior clip and revokes its Object URL (prevents overlapping audio)
  await va.speak("Take rest and drink clean water.", "en", { cacheable: true });
  assert.equal(audioInstances[0].pauseCount, 1);
  assert.equal(revokedUrls.length, 1);
  assert.equal(audioInstances.length, 2);

  // 3. Cacheable public guide hits client cache on repeat click (no duplicate Sarvam request)
  const callsBeforeRepeat = fetchCalls.length;
  await va.speak("Take rest and drink clean water.", "en", { cacheable: true });
  assert.equal(fetchCalls.length, callsBeforeRepeat);
  assert.equal(audioInstances.length, 3);

  // 4. Stop immediately halts playback and revokes URL
  window.stopAllAudioPlayback();
  assert.equal(va.isPlaying, false);
  assert.equal(audioInstances[2].pauseCount, 1);
  assert.equal(activeUrls.size, 0);

  // 5. Background non-user-initiated poll NEVER hits Sarvam cloud endpoint
  const callsBeforePoll = fetchCalls.length;
  await va.speak("Reminder due now", "hi", { silentIfUnavailable: true, useBrowserOnly: true });
  assert.equal(fetchCalls.length, callsBeforePoll);
  assert.equal(synthSpeakCount >= 1, true);

  // 6. When Sarvam returns 503 not_configured, falls back cleanly to browser speechSynthesis
  va.stop();
  const prevSynthCount = synthSpeakCount;
  nextFetchBehavior = () => ({
    ok: false,
    status: 503,
    json: async () => ({ code: "not_configured", detail: "Missing key" }),
  });
  const fallbackStarted = await va.speak("Drink boiled water.", "en");
  assert.equal(fallbackStarted, true);
  assert.equal(va.sarvamConfigured, false);
  assert.equal(synthSpeakCount, prevSynthCount + 1);
  assert.equal(spokenUtterances[spokenUtterances.length - 1].rate, 1.25);

  console.log("Sarvam frontend TTS integration, stop/abort, caching, and fallback tests passed");
})();

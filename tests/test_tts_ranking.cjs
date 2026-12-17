const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const storageMap = new Map();
const localStorage = {
  getItem: key => (storageMap.has(key) ? storageMap.get(key) : null),
  setItem: (key, val) => storageMap.set(key, String(val)),
  removeItem: key => storageMap.delete(key),
};
let cancelCount = 0;
const spokenQueue = [];
const mockSynth = {
  speaking: false,
  pending: false,
  paused: false,
  getVoices: () => [
    { name: "Microsoft Heera - English (India)", lang: "en-IN" },
    { name: "Microsoft Kalpana - Hindi (India)", lang: "hi-IN" },
    { name: "Google Telugu", lang: "te-IN" },
    { name: "Google Tamil", lang: "ta-IN" },
    { name: "Google US English", lang: "en-US" },
  ],
  speak(utt) {
    this.speaking = true;
    spokenQueue.push(utt);
  },
  cancel() {
    cancelCount += 1;
    this.speaking = false;
    this.pending = false;
    spokenQueue.length = 0;
  },
  resume() { this.paused = false; },
  addEventListener() {},
  removeEventListener() {},
};
function SpeechSynthesisUtterance(text) {
  this.text = text;
}
const dispatchedEvents = [];
const docRoot = { dataset: {}, style: { setProperty: (k, v) => { docRoot.style[k] = v; } } };
const window = {
  speechSynthesis: mockSynth,
  SpeechSynthesisUtterance,
  setTimeout,
  clearTimeout,
  localStorage,
  dispatchEvent: ev => dispatchedEvents.push(ev),
  addEventListener: () => {},
};
function CustomEvent(name, init) {
  this.type = name;
  this.detail = init?.detail;
}
const document = {
  hidden: false,
  documentElement: docRoot,
  querySelectorAll: () => [],
  getElementById: () => null,
  addEventListener: () => {},
};
const context = { window, SpeechSynthesisUtterance, document, localStorage, CustomEvent, console, setTimeout, clearTimeout };
vm.runInNewContext(fs.readFileSync("app/static/js/tts.js", "utf8"), context);
vm.runInNewContext(fs.readFileSync("app/static/js/ui_accessibility.js", "utf8"), context);

const va = window.voiceAssistant;
const rank = va.constructor.rankVoices;
const sampleVoices = [
  { name: "Google Hindi", lang: "hi-IN" },
  { name: "Microsoft Hindi Online Natural", lang: "hi-IN" },
  { name: "Local Hindi", lang: "hi" },
  { name: "Hindi Online", lang: "hi" },
  { name: "Google Hindi UK", lang: "hi-GB" },
  { name: "English Natural", lang: "en-IN" },
];
assert.deepEqual(rank(sampleVoices, "hi-IN").map(v => v.name), [
  "Microsoft Hindi Online Natural", "Google Hindi", "Hindi Online", "Google Hindi UK", "Local Hindi"
]);
assert.deepEqual(rank(sampleVoices, "en-IN").map(v => v.name), ["English Natural"]);

// Verify foreign en-US voice is NOT treated as an Indian voice
const onlyUS = [{ name: "Google US English", lang: "en-US" }];
const enMissing = va.inspectLanguageVoices(onlyUS, "en");
assert.equal(enMissing.languageVoiceMissing, true);
assert.equal(enMissing.selectedVoice, null);

// Verify strict Indian selection for Telugu & Tamil when missing vs installed
const noSouthVoices = [
  { name: "Microsoft Heera - English (India)", lang: "en-IN" },
  { name: "Microsoft Kalpana - Hindi (India)", lang: "hi-IN" },
];
const teMissing = va.inspectLanguageVoices(noSouthVoices, "te");
assert.equal(teMissing.locale, "te-IN");
assert.equal(teMissing.languageVoiceMissing, true);
assert.equal(teMissing.selectedVoice, null);

const tePresent = va.inspectLanguageVoices(mockSynth.getVoices(), "te");
assert.equal(tePresent.languageVoiceMissing, false);
assert.equal(tePresent.selectedVoice.name, "Google Telugu");

// Verify global speech speed range (0.75x - 1.5x, default 1.0x) & immediate playback usage
assert.equal(va.getSpeechRate(), 1.0);
async function runAudioChecks() {
  for (const rate of [0.75, 1.0, 1.5]) {
    va.setSpeechRate(rate);
    assert.equal(va.getSpeechRate(), rate);
    const startedTe = await va.speak("తెలుగు పరీక్ష వాక్యం. రెండవ వాక్యం.", "te");
    assert.equal(startedTe, true);
    assert.equal(va.isPlaying, true);
    assert.equal(spokenQueue[0].rate, rate);
    assert.equal(spokenQueue[0].lang, "te-IN");

    // Consecutive Stop cancels immediately, clears queue, and resets state
    window.stopAllAudioPlayback();
    assert.equal(va.isPlaying, false);
    assert.equal(va.queue.length, 0);
    assert.equal(mockSynth.speaking, false);
  }
  assert.ok(cancelCount >= 6);

  // Global text scaling options
  window.setTextScale("large");
  assert.equal(window.getTextScale(), "large");
  assert.equal(docRoot.dataset.textScale, "large");
  assert.equal(docRoot.style["--text-scale"], "1.15");
  window.setTextScale("xlarge");
  assert.equal(docRoot.style["--text-scale"], "1.3");

  console.log("TTS voice ranking, stop playback, Indian voice filtering, rate, and scaling tests passed");
}

runAudioChecks().catch(err => {
  console.error(err);
  process.exit(1);
});


// Run the production reader against synthetic controls and a silent browser voice.
// There is no DOM library, real microphone, operating-system speech or saved data.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

// Each target stores one listener per event, matching the small surface of the reader.
function target(properties = {}) {
    const listeners = new Map();
    return {
        ...properties,
        addEventListener(name, handler) { listeners.set(name, handler); },
        emit(name, event = {}) { listeners.get(name)(event); },
    };
}

const notice = "test warning";
const field = {value: "synthetic text\n" + notice, getClientRects: () => [{}]};
const page = target();
const panel = target({closest: () => page, querySelector: () => field});
const button = target({setAttribute(key, value) { this[key] = value; }});
const hint = {};
const preference = {checked: true};
const document = target({hidden: false, querySelector: () => preference, querySelectorAll: () => []});
const local = {localService: true, lang: "zh-TW"};
const remote = {localService: false, lang: "zh-TW"};
const spoken = [];
let cancellations = 0;
let checkResult;
class Utterance { constructor(text) { this.text = text; } }
const speech = {
    getVoices: () => [remote, local],
    speak(utterance) { spoken.push(utterance); },
    cancel() { cancellations++; },
};
const window = target({speechSynthesis: speech, SpeechSynthesisUtterance: Utterance});
const element = {closest: () => panel, querySelector: selector => selector === "button" ? button : hint};
const reader = fs.readFileSync(path.join(__dirname, "../../src/findsee/app/assets/ocr-reader.js"), "utf8");
vm.runInNewContext(reader.replace("__NOTICE__", notice), {
    window, document, element, SpeechSynthesisUtterance: Utterance,
    requestAnimationFrame(callback) { checkResult = callback; return 1; },
    cancelAnimationFrame() { checkResult = null; },
});

// A success signal alone, an untrusted click or a late preference change cannot play.
function tap(isTrusted = true, selector = "#read-ocr-button") {
    page.emit("click", {isTrusted, target: {closest: query => query.includes(selector) || query.includes("#read-actions")}});
}
function ready() { panel.emit("findsee-ocr-ready"); }
ready();
tap(false);
ready();
preference.checked = false;
tap();
preference.checked = true;
ready();
tap();
preference.checked = false;
ready();
assert.equal(spoken.length, 0);

// Manual replay still works with automatic answers off. Read the warning first,
// once, and choose an installed voice even when a remote voice comes first.
button.emit("click", {isTrusted: true});
assert.equal(spoken.length, 1);
assert.equal(spoken[0].voice, local);
assert.ok(spoken[0].text.startsWith(notice) && spoken[0].text.endsWith("synthetic text"));
assert.equal(spoken[0].text.lastIndexOf(notice), 0);
button.emit("click", {isTrusted: true});
assert.equal(cancellations, 1);

// One requested reading, including repeat OCR of the same text, starts at most once.
preference.checked = true;
tap();
ready();
ready();
assert.equal(spoken.length, 2);
assert.equal(button["aria-pressed"], "true");
document.emit("findsee-stop-reading");
assert.equal(cancellations, 2);
tap();
ready();
assert.equal(spoken.length, 3);
field.value = "replacement";
checkResult();
assert.equal(cancellations, 3);

// Reject empty, warning-only and unlabelled results, hidden pages, late replies
// after navigation, and browsers that can offer only an online voice.
for (const value of ["", notice, "unlabelled"]) {
    field.value = value;
    tap();
    ready();
}
field.value = "second result\n" + notice;
tap();
document.hidden = true;
document.emit("visibilitychange");
document.hidden = false;
ready();
tap();
tap(true, "[role=tab]");
ready();
tap();
document.emit("findsee-stop-reading");
ready();
speech.getVoices = () => [remote];
tap();
ready();
assert.equal(spoken.length, 3);
assert.equal(button["aria-pressed"], "false");
assert.ok(!hint.hidden && hint.textContent);

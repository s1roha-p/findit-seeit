// Exercise the same two scripts Gradio combines in the voice-enabled search.
// Only geometry, focus and the animation clock are simulated. No browser,
// microphone, models or third-party JavaScript dependencies are required.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assets = path.resolve(__dirname, "../../src/findsee/app/assets");
const source = ["search.js", "recorder.js"].map(file =>
    fs.readFileSync(path.join(assets, file), "utf8")).join("\n");

// Only the search rows are measured. Keep their controls distinct so a voice
// state change can be checked independently from a row fading out.
const nodes = new Map();
function node(selector, bottom = 0, height = 56) {
    const entry = Object.assign(new EventTarget(), {
        id: selector.slice(1), dataset: {}, inert: false, isConnected: true, offsetHeight: height, scrollTop: 0,
        style: {setProperty() {}, removeProperty() {}}, classList: {toggle() {}, remove() {}},
        append() {}, setAttribute() {}, hasAttribute: () => false, getClientRects: () => [1],
        getBoundingClientRect: () => ({top: bottom - height, bottom, height}),
        focus() { document.activeElement = this; }, select() {},
        querySelector: key => nodes.get(key), closest: key => nodes.get(key),
        querySelectorAll: keys => keys.split(", ").map(key => nodes.get(key)).filter(Boolean),
    });
    nodes.set(selector, entry);
    return entry;
}
const card = node("#find-hero", 250, 250);
nodes.set("#find-hero, #read-voice", card);
const form = node("#find-form");
const title = node("#find-title", 60);
const question = node("#mode1-question-row", 130);
const quick = node("#mode1-quick-row", 195);
const audio = node("#find-voice, #mode2-command", 245);
const input = node("#find-query");
const submit = node("#find-submit");
const picker = node("#find-quick");
const toggle = node("[data-find-toggle]");
const reopen = node("[data-find-reopen]");
const tab = node('[role="tabpanel"]');
node("[data-switch-audio]");
node(".gradio-container");
nodes.set("textarea", input);
card.querySelectorAll = keys => keys.includes("#find-form")
    ? [title, question, quick, audio] : form.querySelectorAll(keys);

// Advance one clock tick at a time so the test can interrupt a real fold before
// focus moves. The voice events use the same path as a completed recording.
const document = Object.assign(new EventTarget(), {
    body: {}, createElement: tag => tag === "button" ? reopen : node("span"),
});
const preference = Object.assign(new EventTarget(), {matches: true});
const window = Object.assign(new EventTarget(), {scrollY: 0, matchMedia: () => preference});
let frame;
let now = 0;
vm.runInNewContext(source, {
    document, window, element: title, performance: {now: () => now},
    getComputedStyle: () => ({paddingTop: "5px"}),
    MutationObserver: class { observe() {} },
    requestAnimationFrame(next) { frame = next; return 1; },
    cancelAnimationFrame() { frame = null; },
});
function step() {
    const next = frame;
    frame = null;
    next(now += 30);
}
async function finish() {
    for (let i = 0; frame && i < 20; ++i) step();
    assert.ok(!frame, "transition should settle");
    await Promise.resolve();
}

async function checkSearch() {
    // A partially collapsed row must stay unavailable even if ASR just finished.
    window.scrollY = 144;
    window.dispatchEvent(new Event("scroll"));
    await finish();
    assert.ok(quick.inert && question.inert);
    card.dispatchEvent(new Event("speech-start"));
    card.dispatchEvent(new Event("speech-end"));
    assert.ok(quick.inert && question.inert, "voice completion exposed a faded search row");
    reopen.dispatchEvent(new Event("click"));
    await finish();
    assert.equal(document.activeElement, input);
    assert.ok(!question.inert && !quick.inert);
    card.dispatchEvent(new Event("speech-start"));
    assert.ok(input.inert && picker.inert && submit.inert, "ASR must protect editing");
    card.dispatchEvent(new Event("speech-end"));
    assert.ok(!input.inert && !picker.inert && !submit.inert);

    // A browser drops focus to the document when the focused heading goes inert.
    toggle.focus();
    toggle.dispatchEvent(new Event("click"));
    step();
    document.activeElement = document.body;
    await finish();
    assert.equal(document.activeElement, reopen, "keyboard collapse lost focus");
    reopen.dispatchEvent(new Event("click"));
    await finish();
    toggle.focus();
    toggle.dispatchEvent(new Event("click"));
    tab.focus();
    await finish();
    assert.equal(document.activeElement, tab, "a completed fold stole focus");

    // With reduced motion, both actions finish without requesting animation frames.
    preference.matches = false;
    reopen.dispatchEvent(new Event("click"));
    assert.ok(!frame);
    await finish();
    assert.equal(document.activeElement, input);
    toggle.focus();
    toggle.dispatchEvent(new Event("click"));
    assert.ok(!frame);
    await finish();
    assert.equal(document.activeElement, reopen);
}
checkSearch().catch(error => { console.error(error.message); process.exitCode = 1; });

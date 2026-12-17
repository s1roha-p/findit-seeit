// Speech is local to this browser. Only a tap on the speaker or the completion of a
// user-requested OCR read may play text. Voice commands cannot start this reader.
const panel = element.closest("#read-ocr");
const button = element.querySelector("button");
const hint = element.querySelector("p");
const speech = window.speechSynthesis;
const notice = "__NOTICE__";
const autoplay = document.querySelector("#auto-answer");
let requested = false; // One trusted OCR tap can authorize at most one automatic reading.
let current = null; // Only cancel speech started by this panel.
let checkFrame = 0;

// Voice lists often arrive asynchronously. Ask once at mount and recheck on each tap.
speech?.getVoices();
function showHint(message) {
    hint.hidden = !message;
    hint.textContent = message;
}
function pressed(active) {
    button.setAttribute("aria-pressed", String(active));
    button.title = active ? "停止朗讀" : "播放辨識結果";
    button.setAttribute("aria-label", button.title);
}
function stop() {
    requested = false;
    if (!current) return;
    current = null;
    cancelAnimationFrame(checkFrame);
    pressed(false);
    speech.cancel();
}
// Stop on a new result, a hidden document or a different voice action. Do not let a
// previous photo keep playing after the visible text has been cleared or replaced.
window.addEventListener("pagehide", stop);
document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); });
document.addEventListener("findsee-stop-reading", stop);
panel.closest(".gradio-container").addEventListener("click", event => {
    if (event.target.closest("#mode2-command, #find-voice, #mode2-sample-row, #read-source, #read-actions, [role=tab]")) {
        stop();
        showHint("");
    }
    // Do not speak an old or background result if the preference is enabled later.
    if (event.isTrusted && event.target.closest("#read-ocr-button") && autoplay?.checked && !document.hidden) {
        requested = true;
    }
}, true);
panel.addEventListener("findsee-ocr-ready", () => {
    const play = requested && autoplay?.checked && !document.hidden;
    requested = false;
    if (play && !current) readVisibleResult();
});
button.addEventListener("click", event => {
    // Replay and stop always work independently of the autoplay preference.
    if (!event.isTrusted) return;
    requested = false;
    if (current) return stop();
    readVisibleResult();
});
function readVisibleResult() {
    showHint("");
    const field = panel.querySelector("#read-text textarea");
    const visible = field?.value.trim();
    if (!visible || !field.getClientRects().length || !visible.includes(notice)) {
        return showHint("請先按「辨識文字」，再播放結果。");
    }
    const text = visible.endsWith(notice) ? visible.slice(0, -notice.length).trim() : visible;
    if (!text) return showHint("沒有辨識到文字，請換一張清楚的照片。");
    const voices = speech?.getVoices().filter(voice => voice.localService === true) || [];
    const voice = voices.find(v => /^zh[-_]TW$/i.test(v.lang)) ||
        voices.find(v => /^(zh[-_](CN|Hans|Hant)|cmn)([-_]|$)/i.test(v.lang));
    if (!voice || !window.SpeechSynthesisUtterance) {
        return showHint("找不到本機中文語音，請確認裝置已安裝中文語音。");
    }
    // Lead with the same warning given on screen. Read the result as recognized, without
    // inferring, correcting or generating medication instructions.
    const utterance = new SpeechSynthesisUtterance(notice + "。以下是文字辨識結果，可能有誤。" + text);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = 0.9;
    const finish = failed => {
        if (current !== utterance) return;
        current = null;
        cancelAnimationFrame(checkFrame);
        pressed(false);
        if (failed) showHint("無法播放，請按喇叭重試，或確認本機中文語音設定。");
    };
    utterance.onend = () => finish(false);
    utterance.onerror = () => finish(true);
    document.querySelectorAll(".answer-heading button").forEach(other => other.player?.pause());
    current = utterance;
    pressed(true);
    // Textarea value changes are properties, not DOM mutations. Watch only during playback.
    function checkResult() {
        if (current !== utterance) return;
        if (!field.getClientRects().length || field.value.trim() !== visible) return stop();
        checkFrame = requestAnimationFrame(checkResult);
    }
    checkResult();
    try { speech.speak(utterance); } catch { finish(true); }
}

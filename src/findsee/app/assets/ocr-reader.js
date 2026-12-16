// This control is independent of the microphone and automatic voice replies. Never use
// a remote or unspecified voice, create an audio file, or send OCR text to the server.
const panel = element.closest("#read-ocr");
const button = element.querySelector("button");
const hint = element.querySelector("p");
const speech = window.speechSynthesis;
const notice = "__NOTICE__";
let current = null; // Only the utterance started by this specific button can be stopped here.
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
    if (event.target.closest("#mode2-command, #find-voice, #mode2-sample-row, #read-actions, [role=tab]")) {
        stop();
        showHint("");
    }
}, true);
button.addEventListener("click", event => {
    // Only a deliberate pointer, keyboard or assistive-technology activation starts speech.
    if (!event.isTrusted) return;
    if (current) return stop();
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
        if (failed) showHint("無法播放，請確認本機中文語音設定。");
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
});

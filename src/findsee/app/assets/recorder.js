// Both tabs use Gradio's native recording and file validation. This view never starts
// a microphone. It exposes one accessible button during recording and a same-size wait label.
function connectRecorder() {
    const region = element.closest("#find-hero, #read-voice");
    const switchAudio = element.querySelector("[data-switch-audio]");
    if (!switchAudio) return true; // Text-only mode.
    const audio = region?.querySelector("#find-voice, #mode2-command");
    if (!audio) return false; // On the hidden magnifier tab components can arrive out of order.
    const tab = region.closest('[role="tabpanel"]');
    const toggle = region.querySelector("[data-find-toggle]");
    // A native modal contains focus and supports Escape. Keep the actual Gradio input and actions
    // together so edits always reach the existing private command handler without copying the text.
    const review = region.querySelector("#command-review");
    const fields = region.querySelector("#command-confirm");
    const cancel = region.querySelector("#command-cancel");
    if (review && (!fields || !cancel)) return false;
    if (review) {
        review.append(fields);
        cancel.addEventListener("click", () => review.close());
        review.addEventListener("close", () => {
            audio.querySelector(".record-button")?.focus({preventScroll: true});
        });
    }
    const pending = document.createElement("span");
    pending.setAttribute("role", "status");
    pending.className = "speech-pending";
    audio.append(pending);
    let processing = false;
    let active = false;

    // A clip is transcribed immediately after stop. It never needs its own playback toolbar.
    function reflect() {
        const stop = audio.querySelector(".stop-button");
        active = stop?.style.display === "flex";
        // Gradio creates its playback controls one render before the audio element on some browsers.
        const busy = processing || (!active && !!audio.querySelector("audio, .play-pause-button"));
        audio.classList.toggle("recording", !!active);
        audio.classList.toggle("transcribing", busy);
        const progress = busy ? "正在辨識…" : "";
        if (pending.textContent !== progress) pending.textContent = progress;
        // Playback and waveform updates can trigger many refreshes. Compare live
        // properties so newly mounted Gradio controls still get labels and locks.
        const record = audio.querySelector(".record-button");
        if (record && record.getAttribute("aria-label") !== "語音輸入") record.setAttribute("aria-label", "語音輸入");
        if (stop && stop.getAttribute("aria-label") !== "錄音中，按一下停止") {
            stop.setAttribute("aria-label", "錄音中，按一下停止");
        }
        // Protect edits during the handoff. Only the explicit submission button triggers a search or command.
        const locked = active || busy;
        if (toggle && toggle.disabled !== locked) toggle.disabled = locked;
        // Search motion owns the outer rows. Lock just the controls inside them
        // so finishing a transcription cannot reactivate a still-faded row.
        for (const control of region.querySelectorAll("#find-query, #find-submit, #find-quick, #command-text, #command-run")) {
            if (control.inert !== locked) control.inert = locked;
        }
        const label = audio.querySelector(".upload-container") ? "改用麥克風" : "上傳語音檔";
        if (switchAudio.textContent !== label) switchAudio.textContent = label;
        if (switchAudio.disabled !== locked) switchAudio.disabled = locked;
        if (active && !audio.getClientRects().length) stop.click();
    }
    region.addEventListener("speech-start", () => { processing = true; reflect(); });
    region.addEventListener("speech-end", event => {
        // A tab switch during ASR cancels the prompt. An empty transcript only shows the error hint.
        const ready = processing && review && event.detail?.trim() && region.getClientRects().length;
        processing = false;
        reflect();
        if (ready && !document.hidden && !review.open) {
            review.showModal();
            cancel.focus({preventScroll: true}); // Do not open the on-screen keyboard until the user edits.
        }
    });
    switchAudio.addEventListener("click", () => {
        audio.querySelector(".source-selection button:not(.selected)")?.click();
    });
    // Gradio changes the stop button's display and inserts playback controls.
    // Ignore the outer audio row's per-frame sizing styles when the mic is idle.
    const observer = new MutationObserver(changes => {
        if (active || changes.some(change => change.target !== audio || change.attributeName !== "style")) reflect();
    });
    observer.observe(audio, {childList: true, subtree: true, attributes: true, attributeFilter: ["style", "hidden"]});
    if (tab) observer.observe(tab, {attributes: true, attributeFilter: ["style", "hidden"]});
    // End capture when the user leaves the tab or hides the app.
    const close = () => {
        if (active && document.hidden) audio.querySelector(".stop-button")?.click();
        if (!region.isConnected) document.removeEventListener("visibilitychange", close);
    };
    document.addEventListener("visibilitychange", close);
    reflect();
    return true;
}
if (!connectRecorder()) {
    const mount = new MutationObserver(() => {
        if (connectRecorder()) mount.disconnect();
    });
    mount.observe(document.body, {childList: true, subtree: true});
}

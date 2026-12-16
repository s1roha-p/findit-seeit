// One control toggles the floating form. Keep all Gradio inputs mounted, so a
// user can correct a word or reuse a recording without starting over.
const card = element.closest("#find-hero");
const toggle = element.querySelector("[data-find-toggle]");
const label = toggle.querySelector("span");
const heading = label.textContent;
function fold(collapsed) {
    card.classList.toggle("folded", collapsed);
    toggle.setAttribute("aria-expanded", String(!collapsed));
    label.textContent = collapsed ? "重新查詢" : heading;
    toggle.title = collapsed ? "展開查詢" : "收合查詢";
    if (!collapsed) {
        const input = card.querySelector("textarea");
        input?.focus({preventScroll: true});
        input?.select();
    }
}
toggle.addEventListener("click", () => fold(!card.classList.contains("folded")));
// The request runs through Gradio as before. The view change touches no submitted values.
card.addEventListener("find-start", () => {
    fold(true);
    const result = document.querySelector("#find-results");
    result.dataset.pending = "yes";
    result.scrollIntoView({block: "start", behavior: "instant"});
});

// Reuse the native Gradio recorder and its file-validation path. Start and Stop are
// mutually exclusive. The timer and permission state still come from the browser.
const switchAudio = element.querySelector("[data-switch-audio]");
if (switchAudio) {
    const source = () => card.querySelector("#find-voice");
    let recording = false;
    // Until recognition succeeds, the previous question is still recoverable. Keep the status
    // outside the inert form so assistive technology can announce the wait.
    const pending = document.createElement("p");
    pending.className = "speech-pending";
    pending.setAttribute("role", "status");
    card.append(pending);
    card.addEventListener("speech-start", () => {
        card.querySelector("#find-form").inert = true;
        pending.textContent = "正在辨識語音，請稍候…";
    });
    card.addEventListener("speech-end", () => {
        card.querySelector("#find-form").inert = false;
        pending.textContent = "";
    });
    const reflect = () => {
        const audio = source();
        if (!audio) return;
        const stop = audio.querySelector(".stop-button");
        const active = stop?.style.display === "flex";
        const ready = !!audio.querySelector("audio");
        recording = active;
        audio.classList.toggle("recording", active);
        audio.classList.toggle("ready", ready);
        // Provide the same accessible name as the visible recording state.
        audio.querySelector(".record-button")?.setAttribute("aria-label", "語音輸入");
        stop?.setAttribute("aria-label", "錄音中，按一下停止");
        const clear = audio.querySelector('.icon-button-wrapper button[title="Clear"]');
        clear?.setAttribute("aria-label", "清除語音");
        toggle.disabled = switchAudio.disabled = active;
        for (const row of card.querySelectorAll("#mode1-quick-row, #mode1-question-row")) row.inert = active;
        const label = audio.querySelector(".upload-container") ? "改用麥克風" : "上傳語音檔";
        if (switchAudio.textContent !== label) switchAudio.textContent = label;
        switchAudio.hidden = ready;
        // A tab switch must never leave an invisible recording running.
        if (active && (!card.getClientRects().length || document.hidden)) stop.click();
    };
    switchAudio.addEventListener("click", () => {
        source()?.querySelector(".source-selection button:not(.selected)")?.click();
    });
    const observer = new MutationObserver(reflect);
    observer.observe(card, {childList: true, subtree: true, attributes: true, attributeFilter: ["style"]});
    const tab = card.closest("[role=tabpanel]");
    if (tab) observer.observe(tab, {attributes: true, attributeFilter: ["style", "hidden"]});
    // Avoid keeping the panel alive if Gradio unmounts or rebuilds it.
    const close = () => {
        if (recording && document.hidden) source()?.querySelector(".stop-button")?.click();
        if (!card.isConnected) document.removeEventListener("visibilitychange", close);
    };
    document.addEventListener("visibilitychange", close);
    reflect();
}
card.addEventListener("find-finish", () => {
    const result = document.querySelector("#find-results");
    delete result.dataset.pending;
    const expanded = toggle.getAttribute("aria-expanded") === "true";
    // A late answer must not interrupt someone editing their next query.
    if (!expanded && result.getClientRects().length) {
        result.setAttribute("tabindex", "-1");
        result.focus({preventScroll: true});
        result.scrollIntoView({block: "start", behavior: "instant"});
    }
});

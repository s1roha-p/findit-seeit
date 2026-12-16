(...args) => {
    // Gradio runs this before submitting the request. Give immediate feedback even on a cold CPU.
    const output = document.querySelector("#mode2-result");
    const actions = document.querySelector("#read-actions");
    const notice = output.querySelector("#read-progress p");
    // A new task gets its own status. A previous error must not leave the next success open.
    output.querySelector("#read-status-toggle button")?.setAttribute("aria-expanded", "false");
    output.dataset.pending = "__TASK__";
    actions.inert = true;
    notice.textContent = "__TASK__" === "ocr" ? "正在辨識文字，請稍候…" : "正在增強影像，請稍候…";
    notice.focus({preventScroll: true});
    // Begin moving before inference, even on the first request. Respect the device motion setting.
    notice.dispatchEvent(new CustomEvent("findsee-scroll", {bubbles: true, detail: "center"}));
    return args;
}

(...args) => {
    // Gradio runs this before submitting the request. Give immediate feedback even on a cold CPU.
    const output = document.querySelector("#mode2-result");
    const actions = document.querySelector("#read-actions");
    const notice = output.querySelector("#read-progress p");
    output.dataset.pending = "__TASK__";
    actions.inert = true;
    notice.textContent = "__TASK__" === "ocr" ? "正在辨識文字，請稍候…" : "正在增強影像，請稍候…";
    notice.focus({preventScroll: true});
    notice.scrollIntoView({block: "center", behavior: "instant"});
    return args;
}

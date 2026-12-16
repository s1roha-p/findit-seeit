// Gradio supplies a component-scoped server object. The scheduled monitor can
// read existing captures only. The browser demo has no file upload action.
const panel = element.querySelector(".camera");
const monitor = panel.dataset.mode === "scheduled";
const status = panel.querySelector(".camera-status");
const stage = panel.querySelector(".camera-stage");
const start = panel.querySelector("[data-camera-start]");
const stop = panel.querySelector("[data-camera-stop]");
const expand = panel.querySelector("[data-camera-expand]");
const video = panel.querySelector("video");
const frame = panel.querySelector(".camera-result img");
const legend = panel.querySelector(".camera-legend");
const wait = panel.querySelector(".camera-wait");
let generation = 0; // Ignore late media and inference responses after a stop, restart, or tab change.
let stream;
let revision = -1;
let timer;

function showResults(result) {
    // Treat the detector's legend as plain text. Never insert it as markup.
    if (result.clear) {
        discardFrame();
    } else if (result.image) {
        frame.src = result.image;
        frame.hidden = false;
        legend.textContent = result.legend;
        wait.hidden = true;
        stage.hidden = false;
        expand.hidden = !document.fullscreenEnabled;
    }
}

function discardFrame() {
    stage.hidden = true;
    expand.hidden = frame.hidden = true;
    frame.removeAttribute("src");
    legend.textContent = "";
    wait.hidden = false;
    if (document.fullscreenElement === panel) document.exitFullscreen().catch(() => {});
}

function finish(message) {
    // Stop each device track immediately, including while the first frame is pending.
    ++generation;
    clearTimeout(timer);
    stream?.getTracks().forEach(track => track.stop());
    stream = null;
    video.srcObject = null;
    start.hidden = false;
    stop.hidden = true;
    discardFrame();
    status.textContent = message;
}

function visible() {
    return panel.isConnected && !document.hidden && panel.getClientRects().length > 0;
}

async function poll() {
    // A single timer per panel. Do not encode a new JPEG while the last capture is still current.
    if (!panel.isConnected) return;
    if (visible()) {
        try {
            const result = await server.latest_capture(revision);
            revision = result.revision;
            status.textContent = result.status;
            showResults(result);
        } catch {
            revision = -1;
            discardFrame();
            status.textContent = "暫時無法更新拍攝結果，正在重試。";
        }
    } else {
        revision = -1;
        discardFrame();
    }
    timer = setTimeout(poll, 1500);
}

function sample() {
    // Scale both axes together. Send raw pixels so the server can bound allocation before decoding.
    const scale = Math.min(1, 640 / Math.max(video.videoWidth, video.videoHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
    canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
    const ctx = canvas.getContext("2d");
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
    let bytes = "";
    // Bounded chunks prevent argument-list limits on large camera frames.
    for (let offset = 0; offset < pixels.length; offset += 16384) {
        bytes += String.fromCharCode(...pixels.subarray(offset, offset + 16384));
    }
    return {width: canvas.width, height: canvas.height, rgba: btoa(bytes)};
}

async function update(token) {
    // Schedule the next sample only after inference returns. A slow CPU cannot accumulate a frame queue.
    if (token !== generation) return;
    if (!visible()) return finish("已停止預覽。");
    try {
        const result = await server.preview_frame(sample());
        if (token !== generation) return;
        if (result.error) return finish(result.error);
        if (!result.busy) showResults(result);
        timer = setTimeout(() => update(token), 500);
    } catch {
        if (token === generation) finish("無法更新偵測結果，請重新開啟預覽。");
    }
}

async function begin() {
    // Leave room for the preview on a phone. A folded search bar stays one tap away.
    document.querySelector("#find-hero:not(.folded) [data-find-toggle]")?.click();
    // Match the search and magnifier navigation, including reduced motion preferences.
    panel.dispatchEvent(new CustomEvent("findsee-scroll", {bubbles: true}));
    const token = ++generation;
    start.hidden = true;
    stop.hidden = false;
    status.textContent = "正在開啟相機，請允許瀏覽器使用相機。";
    try {
        // Explicit user gesture only. Never request a microphone or start a second fixed camera.
        const media = await navigator.mediaDevices.getUserMedia({audio: false, video: {facingMode: "environment"}});
        if (token !== generation || !visible()) {
            media.getTracks().forEach(track => track.stop());
            return;
        }
        stream = media;
        stream.getVideoTracks()[0].onended = () => {
            if (token === generation) finish("相機已中斷，請重新開啟預覽。");
        };
        video.srcObject = stream;
        await video.play();
        if (token !== generation) return;
        status.textContent = "相機使用中。偵測框會在每次辨識完成後更新。";
        stage.hidden = false;
        update(token);
    } catch {
        if (token === generation) finish("無法開啟相機。請檢查相機與瀏覽器權限，或改用照片。");
    }
}

// The preview is an ordinary part of the page until someone explicitly enlarges it.
expand.addEventListener("click", async () => {
    try {
        if (document.fullscreenElement === panel) await document.exitFullscreen();
        else await panel.requestFullscreen();
    } catch {
        expand.hidden = true; // Some embedded browsers allow the inline view only.
    }
});
const lifetime = new AbortController();
const options = {signal: lifetime.signal};
document.addEventListener("fullscreenchange", () => {
    expand.textContent = document.fullscreenElement === panel ? "退出全螢幕" : "全螢幕";
}, options);

if (monitor) {
    poll();
} else {
    start.addEventListener("click", begin);
    stop.addEventListener("click", () => finish("已停止預覽。"));
    // Stop on navigation, even when inference is busy or permission has not resolved yet.
    const leave = () => { if (!stop.hidden) finish("已停止預覽。"); };
    document.addEventListener("visibilitychange", () => { if (document.hidden) leave(); }, options);
    window.addEventListener("pagehide", leave, options);
    const tab = panel.closest("[role=tabpanel]");
    if (tab) new MutationObserver(() => { if (!visible()) leave(); })
        .observe(tab, {attributes: true, attributeFilter: ["style", "hidden", "class"]});
}

// A rebuilt Gradio component must not leave a stream or document listeners behind.
const removed = new MutationObserver(() => {
    if (!panel.isConnected) {
        finish("");
        lifetime.abort();
        removed.disconnect();
    }
});
removed.observe(document.body, {childList: true, subtree: true});

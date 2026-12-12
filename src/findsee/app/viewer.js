// Gradio supplies the HTML component's root as element. Keep each viewer's
// transform local to this tab and leave the source image and server data alone.
const viewer = document.getElementById("mode2-enhanced");
const output = element.querySelector("output");
const buttons = element.querySelectorAll("[data-zoom]");
const maxScale = 8;
let image = null;
let scale = 1;
let x = 0;
let y = 0;
let drag = null;

// Clamp translation in CSS pixels so dragging cannot lose the image offscreen.
function renderView() {
    output.textContent = Math.round(scale * 100) + "%";
    for (const button of buttons) {
        button.disabled = !image || (button.dataset.zoom === "in" ? scale >= maxScale : scale <= 1);
    }
    if (!image) return;
    const limitX = image.clientWidth * (scale - 1) / 2;
    const limitY = image.clientHeight * (scale - 1) / 2;
    x = Math.max(-limitX, Math.min(limitX, x));
    y = Math.max(-limitY, Math.min(limitY, y));
    image.style.transformOrigin = "center";
    image.style.transform = "translate(" + x + "px," + y + "px) scale(" + scale + ")";
    image.style.cursor = drag ? "grabbing" : scale > 1 ? "grab" : "default";
    image.style.touchAction = scale > 1 ? "none" : "auto";
}

// Keep the point beneath the cursor stationary. Buttons zoom about the viewport center.
function zoom(factor, pointer) {
    if (!image) return;
    const rect = image.getBoundingClientRect();
    const next = Math.max(1, Math.min(maxScale, scale * factor));
    const dx = pointer ? pointer.clientX - rect.left - rect.width / 2 : -x;
    const dy = pointer ? pointer.clientY - rect.top - rect.height / 2 : -y;
    x += dx * (1 - next / scale);
    y += dy * (1 - next / scale);
    scale = next;
    renderView();
}

// Gradio may replace the image node or update its URL in place after a new
// enhancement, a handoff, or a clear. Reset only for a changed output.
let source = "";
function syncImage() {
    const next = viewer.querySelector("img");
    const url = next?.getAttribute("src") || "";
    if (next === image && source === url) return;
    image = next;
    source = url;
    scale = 1;
    x = y = 0;
    drag = null;
    if (image) image.parentElement.style.overflow = "hidden";
    renderView();
}
new MutationObserver(syncImage).observe(viewer, {
    childList: true, subtree: true, attributes: true, attributeFilter: ["src"],
});
syncImage();

// A non-passive wheel listener intercepts browser page zoom only over the result.
viewer.addEventListener("wheel", (event) => {
    if (!image || !(event.ctrlKey || event.metaKey) || !event.deltaY) return;
    event.preventDefault();
    const pixels = event.deltaY * (event.deltaMode === 0 ? 1 : 16);
    zoom(Math.exp(-Math.max(-120, Math.min(120, pixels)) / 500), event);
}, { passive: false });
for (const button of buttons) {
    button.addEventListener("click", () => {
        const action = button.dataset.zoom;
        zoom(action === "reset" ? 0 : action === "in" ? 1.25 : 0.8);
    });
}

// Pointer capture preserves drag continuity at the edge of the clipped viewport.
viewer.addEventListener("pointerdown", (event) => {
    if (scale <= 1 || event.target !== image || event.button !== 0 || drag) return;
    event.preventDefault();
    drag = { id: event.pointerId, left: event.clientX - x, top: event.clientY - y };
    image.setPointerCapture(event.pointerId);
    renderView();
});
viewer.addEventListener("pointermove", (event) => {
    if (drag?.id !== event.pointerId) return;
    x = event.clientX - drag.left;
    y = event.clientY - drag.top;
    renderView();
});
viewer.addEventListener("lostpointercapture", (event) => {
    if (drag?.id !== event.pointerId) return;
    drag = null;
    renderView();
});

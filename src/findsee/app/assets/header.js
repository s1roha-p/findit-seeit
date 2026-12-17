// Gradio passes the HTML component's root as element. Never send display preferences to the server.
const page = element.closest(".gradio-container");
const sizeButton = element.querySelector("[data-size]");
const guide = element.querySelector('[aria-labelledby="guide-title"]');
const settings = element.querySelector('[aria-labelledby="settings-title"]');
// Keep the same width even when one tab is shorter than the viewport. The
// browser owns the only page scrollbar, including in the narrow desktop preview.
document.scrollingElement.style.scrollbarGutter = "stable";
page.lang = "zh-TW";

// Give mouse, touch and keyboard activation the same brief press and release. Capture before
// Gradio disables a busy control, without delaying its action or reacting to scripted clicks.
const allowMotion = window.matchMedia("(prefers-reduced-motion: no-preference)");
page.addEventListener("click", event => {
    const button = event.target.closest("button, [role=button]");
    if (!event.isTrusted || !allowMotion.matches || !button?.animate ||
        button.matches(':disabled, [aria-disabled="true"]')) return;
    // Animate scale independently of existing icon rotation, tab positioning and focus rings.
    button.animate([{scale: "1"}, {scale: ".975", offset: .32}, {scale: "1"}],
        {duration: 180, easing: "ease-out"});
}, true);

// This host can complete a native smooth scroll in one frame even with motion enabled.
// Run one short scroll for the whole app, always yielding to a new user gesture.
let travelFrame = 0;
function cancelTravel() {
    cancelAnimationFrame(travelFrame);
    travelFrame = 0;
    delete page.dataset.navigating;
}
for (const gesture of ["pointerdown", "wheel", "touchstart", "keydown"]) {
    page.addEventListener(gesture, cancelTravel, {capture: true, passive: true});
}
page.addEventListener("findsee-scroll", event => {
    cancelTravel();
    const target = event.target;
    const block = event.detail === "center" ? "center" : "start";
    // Scrolling to an answer can move the document upwards. Ignore those synthetic offsets
    // for search resizing until the browser dispatches its final scroll event next frame.
    page.dataset.navigating = "";
    if (!allowMotion.matches) {
        target.scrollIntoView({block, behavior: "instant"});
        travelFrame = requestAnimationFrame(cancelTravel);
        return;
    }
    // Both pages move in the same coordinate system. Only the settings sheet
    // has an independent vertical scroll area for its detailed controls.
    const root = document.scrollingElement;
    const from = root.scrollTop;
    const start = performance.now();
    const margin = parseFloat(getComputedStyle(target).scrollMarginTop) || 0;
    function step(now) {
        // Another tab may be showing, or the result may already have replaced the spinner.
        if (!target.getClientRects().length) return cancelTravel();
        const box = target.getBoundingClientRect();
        const reserve = Math.max(0, parseFloat(getComputedStyle(page).getPropertyValue("--measured-dock")) || 0);
        const inset = block === "center" ? (root.clientHeight - reserve - box.height) / 2 : margin;
        // Follow the final position as the search card folds and the bottom controls compact.
        const end = Math.max(0, Math.min(root.scrollHeight - root.clientHeight,
            root.scrollTop + box.top - inset));
        const progress = Math.min(1, Math.max(0, (now - start) / 290));
        root.scrollTop = from + (end - from) * (1 - (1 - progress) ** 3);
        travelFrame = requestAnimationFrame(progress < 1 ? step : cancelTravel);
    }
    travelFrame = requestAnimationFrame(step);
});

// Gradio's change notification can precede creation of the image. Capture its
// actual load, including a sample, file, camera still or a replacement photo.
// No duplicate upload or server callback is needed to navigate the page.
page.addEventListener("load", event => {
    const image = event.target;
    if (!image.matches?.("#read-source .image-frame img")) return;
    document.dispatchEvent(new Event("findsee-stop-reading"));
    const source = image.currentSrc;
    requestAnimationFrame(() => {
        // Leave a newer task, image or tab in control if it overtook rendering.
        if (image.currentSrc !== source || !image.naturalWidth || !image.getClientRects().length ||
            page.querySelector("#mode2-result[data-pending]")) return;
        image.closest("#read-workspace")?.dispatchEvent(new CustomEvent("findsee-scroll", {bubbles: true}));
    });
}, true);

// One pressed state drives both the font scale and the accessible state of the toggle.
sizeButton.addEventListener("click", () => {
    const large = page.classList.toggle("large-print");
    sizeButton.setAttribute("aria-pressed", String(large));
});

// Native modal navigation keeps focus inside help until the user closes it.
element.querySelector("[data-guide]").addEventListener("click", () => guide.showModal());
element.querySelector("[data-settings]").addEventListener("click", () => settings.showModal());
for (const close of element.querySelectorAll("[data-close]")) {
    close.addEventListener("click", () => close.closest("dialog").close());
}

// These preferences contain no media, questions or OCR. Storage may be disabled on a shared PC.
function remember(key, value) {
    try { localStorage.setItem("findsee." + key, value); } catch { /* Keep using the page preference. */ }
}
function recall(key) {
    try { return localStorage.getItem("findsee." + key); } catch { return null; }
}
const autoplay = settings.querySelector("#auto-answer");
const voiceFiles = settings.querySelector("#allow-voice-files");
voiceFiles.checked = recall("voiceFiles") === "on";
page.classList.toggle("voice-files", voiceFiles.checked);
voiceFiles.addEventListener("change", () => {
    page.classList.toggle("voice-files", voiceFiles.checked);
    remember("voiceFiles", voiceFiles.checked ? "on" : "off");
    if (!voiceFiles.checked) {
        // Return any open audio file picker to the recorder. Do not disturb an active microphone.
        for (const audio of page.querySelectorAll("#find-voice, #mode2-command")) {
            const picker = audio.querySelector(".source-selection");
            if (picker?.firstElementChild?.classList.contains("selected")) picker.lastElementChild.click();
        }
    }
});
autoplay.checked = recall("autoAnswer") !== "off";
autoplay.addEventListener("change", () => {
    remember("autoAnswer", autoplay.checked ? "on" : "off");
    if (!autoplay.checked) {
        document.dispatchEvent(new Event("findsee-stop-reading"));
        for (const button of page.querySelectorAll("[data-answer-play], [data-command-play]")) button.player?.pause();
    }
});
element.querySelector("[data-settings]").addEventListener("click", () => {
    autoplay.parentElement.hidden = !page.querySelector("#answer-heading");
    voiceFiles.parentElement.hidden = !page.querySelector("#find-voice, #read-voice");
});

// Only accept values from the actual radio group. A disabled or stale store uses the HTML defaults.
// Recolor the controls in place so the magnified photo, current question and camera stay untouched.
for (const key of ["layout", "theme"]) {
    const choices = Array.from(settings.querySelectorAll('input[name="findsee-' + key + '"]'));
    const saved = recall(key);
    const initial = choices.find(choice => choice.value === saved) || choices.find(choice => choice.defaultChecked);
    initial.checked = true;
    page.dataset[key] = initial.value;
    for (const choice of choices) {
        choice.addEventListener("change", () => {
            if (!choice.checked) return;
            page.dataset[key] = choice.value;
            remember(key, choice.value);
        });
    }
}

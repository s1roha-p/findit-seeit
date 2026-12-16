// Gradio passes the HTML component's root as element. Never send display preferences to the server.
const page = element.closest(".gradio-container");
const sizeButton = element.querySelector("[data-size]");
const guide = element.querySelector('[aria-labelledby="guide-title"]');
const settings = element.querySelector('[aria-labelledby="settings-title"]');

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

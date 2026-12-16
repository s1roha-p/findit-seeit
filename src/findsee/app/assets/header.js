// Gradio passes the HTML component's root as element. Keep reading preferences in this page only.
const page = element.closest(".gradio-container");
const sizeButton = element.querySelector("[data-size]");
const guide = element.querySelector("dialog");

// One pressed state drives both the font scale and the accessible state of the toggle.
sizeButton.addEventListener("click", () => {
    const large = page.classList.toggle("large-print");
    sizeButton.setAttribute("aria-pressed", String(large));
});

// Native modal navigation keeps focus inside help until the user closes it.
element.querySelector("[data-guide]").addEventListener("click", () => guide.showModal());
element.querySelector("[data-close]").addEventListener("click", () => guide.close());

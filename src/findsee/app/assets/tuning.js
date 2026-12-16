// An initially hidden Gradio tab can mount the arrow before its peers. Bind only after
// the original controls are present, then remove the one-time mount observer.
function bindTuning() {
    const panel = document.querySelector("#mode2-settings");
    const gear = panel?.querySelector("#mode2-settings-toggle");
    const done = panel?.querySelector("[data-tuning-close]");
    const tab = panel?.closest('[role="tabpanel"]');
    const dock = element.closest("#read-actions");
    const arrow = element.querySelector("button");
    if (!panel || !gear || !done || !tab || !dock || !arrow) return false;
    gear.setAttribute("aria-controls", "mode2-tuning");
    gear.setAttribute("aria-expanded", "false");
    gear.addEventListener("click", () => {
        const expanded = panel.classList.toggle("inline-details");
        gear.setAttribute("aria-expanded", String(expanded));
    });

    // Measure the dock itself so a wrapped label, zoom, or a phone's safe area cannot cover a slider.
    function positionPanel() {
        const bottom = window.innerHeight - dock.getBoundingClientRect().top + 10;
        panel.style.setProperty("--panel-bottom", Math.ceil(bottom) + "px");
    }
    const sizeObserver = new ResizeObserver(positionPanel);
    let listeners = null;
    function dismiss(restoreFocus) {
        if (!listeners) return;
        listeners.abort();
        listeners = null;
        sizeObserver.disconnect();
        panel.classList.remove("floating-details");
        panel.removeAttribute("role");
        panel.removeAttribute("aria-labelledby");
        arrow.setAttribute("aria-expanded", "false");
        arrow.setAttribute("aria-label", "展開影像設定");
        if (restoreFocus) arrow.focus({preventScroll: true});
    }
    function showPanel() {
        positionPanel();
        panel.classList.add("floating-details");
        panel.setAttribute("role", "region");
        panel.setAttribute("aria-labelledby", "tuning-title");
        arrow.setAttribute("aria-expanded", "true");
        arrow.setAttribute("aria-label", "收合影像設定");
        panel.scrollTop = 0;
        done.focus({preventScroll: true});
        // Register document events only for the lifetime of the open panel. The two inference
        // buttons must continue to receive their original click and move focus to the result.
        listeners = new AbortController();
        const options = {signal: listeners.signal};
        sizeObserver.observe(dock);
        window.addEventListener("resize", positionPanel, options);
        document.addEventListener("keydown", event => {
            if (event.key === "Escape" && !event.defaultPrevented) dismiss(true);
        }, options);
        const outside = event => {
            if (!panel.contains(event.target) && !arrow.contains(event.target)) dismiss(false);
        };
        document.addEventListener("pointerdown", outside, options);
        document.addEventListener("focusin", outside, options);
        // Keyboard navigation or a programmatic tab switch can also hide the entire tab.
        const visibility = new MutationObserver(() => {
            if (!tab.getClientRects().length) dismiss(false);
        });
        visibility.observe(tab, {attributes: true, attributeFilter: ["hidden", "style"]});
        listeners.signal.addEventListener("abort", () => visibility.disconnect());
    }
    arrow.addEventListener("click", () => listeners ? dismiss(false) : showPanel());
    done.addEventListener("click", () => dismiss(true));
    dock.addEventListener("click", event => {
        if (!element.contains(event.target)) dismiss(false);
    }, true);
    return true;
}
if (!bindTuning()) {
    const mount = new MutationObserver(() => {
        if (bindTuning()) mount.disconnect();
    });
    mount.observe(document.body, {childList: true, subtree: true});
}

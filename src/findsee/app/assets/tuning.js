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
    // The same gear owns all six controls. Folding them must never reset the picture settings.
    function setDetails(expanded) {
        panel.classList.toggle("details-open", expanded);
        gear.setAttribute("aria-expanded", String(expanded));
        gear.title = expanded ? "收合詳細影像設定" : "展開詳細影像設定";
        gear.setAttribute("aria-label", gear.title);
    }
    setDetails(false);
    gear.addEventListener("click", () => {
        // On desktop the preset row sits beside the action buttons. Open above them to preserve the dock.
        if (!listeners && getComputedStyle(panel).position === "fixed") showPanel(true);
        else setDetails(!panel.classList.contains("details-open"));
    });

    // Measure the dock itself so a wrapped label, zoom, or a phone's safe area cannot cover a slider.
    function positionPanel() {
        const bottom = window.innerHeight - dock.getBoundingClientRect().top + 10;
        panel.style.setProperty("--panel-bottom", Math.ceil(bottom) + "px");
    }
    // Reserve enough room for either group even at large print or 200% zoom. A floating
    // settings sheet is transient and must never shrink the scrolling image area to zero.
    const page = panel.closest(".gradio-container");
    const sizeObserver = new ResizeObserver(() => {
        if (!dock.getClientRects().length) return;
        const pinned = !listeners && getComputedStyle(panel).position === "fixed";
        const top = Math.min(dock.getBoundingClientRect().top, pinned ? panel.getBoundingClientRect().top : Infinity);
        page.style.setProperty("--measured-dock", Math.ceil(window.innerHeight - top + 12) + "px");
        if (listeners) positionPanel();
    });
    sizeObserver.observe(dock);
    sizeObserver.observe(panel);
    let listeners = null;
    let inlineOpen = false; // Restore the main form when the floating preset picker closes.
    function dismiss(restoreFocus) {
        if (!listeners) return;
        listeners.abort();
        listeners = null;
        panel.classList.remove("floating-details");
        setDetails(inlineOpen);
        panel.removeAttribute("role");
        panel.removeAttribute("aria-labelledby");
        arrow.setAttribute("aria-expanded", "false");
        arrow.setAttribute("aria-label", "展開影像設定");
        if (restoreFocus) arrow.focus({preventScroll: true});
    }
    function showPanel(withDetails = false) {
        positionPanel();
        inlineOpen = panel.classList.contains("details-open");
        setDetails(withDetails); // The arrow always opens a compact preset picker first.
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

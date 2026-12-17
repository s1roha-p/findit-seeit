// An initially hidden Gradio tab can mount the arrow before its peers. Bind only after
// the original controls are present, then remove the one-time mount observer.
function bindTuning() {
    const panel = document.querySelector("#mode2-settings");
    const body = panel?.querySelector("#mode2-settings-body");
    const gear = panel?.querySelector("#mode2-settings-toggle");
    const done = panel?.querySelector("[data-tuning-close]");
    const tab = panel?.closest('[role="tabpanel"]');
    const dock = element.closest("#read-actions");
    const arrow = element.querySelector("button");
    if (!panel || !body || !gear || !done || !tab || !dock || !arrow) return false;
    gear.setAttribute("aria-controls", "mode2-tuning");
    const page = panel.closest(".gradio-container");
    let listeners = null; // Document listeners only exist while the settings sheet is open.
    let opener = arrow; // Keyboard focus returns to the gear or arrow that opened the sheet.
    const motion = window.matchMedia("(prefers-reduced-motion: no-preference)");
    let sheetMotion = null; // A second tap may reverse a moving sheet.
    let detailMotion = null; // The gear animates just the change in measured panel height.
    let closing = false;

    // Unfold above the arrow without scaling the text or moving the fixed buttons. Clip the
    // panel from its bottom edge, preserving the rounded silhouette throughout the reveal.
    function moveSheet(opening) {
        const style = getComputedStyle(panel);
        const shut = {clipPath: "inset(98% 8% 0 round 20px)", opacity: 0};
        // Include the soft backdrop as the sheet opens instead of clipping it at the edges.
        const open = {clipPath: "inset(-30px -26px round 20px)", opacity: 1};
        const current = sheetMotion?.playState === "running"
            ? {clipPath: style.clipPath, opacity: style.opacity} : (opening ? shut : open);
        sheetMotion?.cancel();
        if (!motion.matches || !panel.animate || !panel.getClientRects().length) return null;
        sheetMotion = panel.animate([current, opening ? open : shut],
            {duration: opening ? 320 : 230, easing: "cubic-bezier(.32,0,.2,1)"});
        return sheetMotion;
    }

    // Unlike the search card, these controls must always be usable. Only collapse spare vertical
    // space while the magnifier scrolls. The two thresholds avoid bouncing when the usable height changes.
    function followScroll() {
        if (!dock.getClientRects().length) return;
        if (window.scrollY <= 2) page.toggleAttribute("data-compact-dock", false);
        else if (window.scrollY > 48) page.toggleAttribute("data-compact-dock", true);
    }
    window.addEventListener("scroll", followScroll, {passive: true});
    // The same gear owns all six controls. Folding them must never reset the picture settings.
    function setDetails(expanded) {
        panel.classList.toggle("details-open", expanded);
        gear.setAttribute("aria-expanded", String(expanded));
        gear.title = expanded ? "收合詳細影像設定" : "展開詳細影像設定";
        gear.setAttribute("aria-label", gear.title);
    }
    setDetails(false);
    gear.addEventListener("click", () => {
        // On desktop the preset group expands upwards from its own position beside the action buttons.
        if (!listeners && getComputedStyle(panel).position === "fixed") return showPanel(true);
        const from = panel.getBoundingClientRect().height;
        detailMotion?.cancel();
        setDetails(!panel.classList.contains("details-open"));
        const to = panel.getBoundingClientRect().height;
        if (motion.matches && panel.animate && from !== to) {
            detailMotion = panel.animate([{height: from + "px", overflow: "clip"},
                {height: to + "px", overflow: "clip"}], {duration: 310, easing: "cubic-bezier(.32,0,.2,1)"});
        }
    });

    // Measure the dock itself so a wrapped label, zoom, or a phone's safe area cannot cover a slider.
    function positionPanel() {
        const bottom = window.innerHeight - dock.getBoundingClientRect().top + 10;
        panel.style.setProperty("--panel-bottom", Math.ceil(bottom) + "px");
    }
    // Reserve enough room for either group even at large print or 200% zoom. A floating
    // settings sheet is transient and must never shrink the scrolling image area to zero.
    function measureDock() {
        measureFrame = 0;
        if (!dock.getClientRects().length) return;
        followScroll(); // A tab switch can restore the scroll position without a new scroll event.
        const pinned = !panel.classList.contains("floating-details") && getComputedStyle(panel).position === "fixed";
        // An inline tablet form can become the desktop tray during a resize. Only the
        // bounded scrolling sheet can display sliders there. Preserve values, not expansion.
        if (pinned && panel.classList.contains("details-open")) {
            detailMotion?.cancel();
            setDetails(false);
        }
        const top = Math.min(dock.getBoundingClientRect().top, pinned ? panel.getBoundingClientRect().top : Infinity);
        const reserve = Math.ceil(window.innerHeight - top + 12) + "px";
        if (page.style.getPropertyValue("--measured-dock") !== reserve) {
            page.style.setProperty("--measured-dock", reserve);
        }
        if (listeners) positionPanel();
    }
    // Both trays can resize on the same frame. Updating their parent's padding
    // inside ResizeObserver itself can re-enter layout while it is being delivered.
    let measureFrame = 0;
    const sizeObserver = new ResizeObserver(() => {
        if (!measureFrame) measureFrame = requestAnimationFrame(measureDock);
    });
    sizeObserver.observe(dock);
    sizeObserver.observe(panel);
    function restoreInline() {
        // Release the original controls after the closing animation, including on a tab switch.
        closing = false;
        panel.inert = false;
        panel.classList.remove("floating-details");
        setDetails(false);
        panel.removeAttribute("role");
        panel.removeAttribute("aria-labelledby");
    }
    function dismiss(restoreFocus) {
        if (!listeners) return;
        listeners.abort();
        listeners = null;
        detailMotion?.cancel();
        arrow.setAttribute("aria-expanded", "false");
        arrow.setAttribute("aria-label", "展開影像設定");
        // Ignore clicks on the disappearing sheet. Return focus only when explicitly dismissed.
        closing = true;
        panel.inert = true;
        const finish = () => {
            if (!closing || (change && sheetMotion !== change)) return;
            restoreInline();
            if (restoreFocus && tab.getClientRects().length) {
                // A rotation or a layout change can replace the arrow with the gear while open.
                const visibleOpener = opener.getClientRects().length ? opener :
                    (arrow.getClientRects().length ? arrow : gear);
                visibleOpener.focus({preventScroll: true});
            }
        };
        const change = moveSheet(false);
        // A tab change or a cancelled browser animation must never leave the tray inert.
        if (change) change.onfinish = change.oncancel = finish;
        else finish();
    }
    function showPanel(withDetails = false) {
        positionPanel();
        opener = withDetails ? gear : arrow;
        closing = false;
        panel.inert = false;
        detailMotion?.cancel();
        setDetails(withDetails); // The arrow always opens a compact preset picker first.
        panel.classList.add("floating-details");
        panel.setAttribute("role", "region");
        panel.setAttribute("aria-labelledby", "tuning-title");
        arrow.setAttribute("aria-expanded", "true");
        arrow.setAttribute("aria-label", "收合影像設定");
        body.scrollTop = 0;
        moveSheet(true);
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

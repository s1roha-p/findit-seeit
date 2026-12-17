() => {
    // A successful callback can still report a handled error or an empty image.
    const result = document.querySelector("#mode2-result");
    const actions = document.querySelector("#read-actions");
    if (!result || !actions) return [];
    const task = result.dataset.pending;
    delete result.dataset.pending;
    requestAnimationFrame(() => requestAnimationFrame(() => {
        // Keep the dock locked through the paint. A second tap must not arm
        // autoplay for the preceding request while its result is settling.
        actions.inert = false;
        // A hidden tab has no layout rectangles. Look for actual output so a background
        // failure can open its guidance without stealing focus from the active tab.
        const text = result.querySelector("#read-text");
        const image = result.querySelector("#mode2-enhanced");
        const status = result.querySelector("#read-status");
        const target = task === "ocr" && text?.querySelector("textarea")?.value.trim() ? text :
            task === "image" && image?.querySelector("img") ? image : status;
        // When there is no result, the status is the only guidance. Reveal it before
        // navigating, even if this user never opens routine completion messages.
        const toggle = result.querySelector("#read-status-toggle button");
        if (target === status) toggle?.setAttribute("aria-expanded", "true");
        if (!result.getClientRects().length || !target?.getClientRects().length) {
            document.dispatchEvent(new Event("findsee-stop-reading"));
            return;
        }
        if (target === status) toggle?.focus({preventScroll: true});
        else {
            target.setAttribute("tabindex", "-1");
            target.focus({preventScroll: true});
        }
        // The result can expand after the progress notice. Ease to its final position once laid out.
        const destination = target.closest("#read-status-panel") || target;
        destination.dispatchEvent(new CustomEvent("findsee-scroll", {bubbles: true}));
        // Only the browser reader sees the text. The event contains no image or OCR payload.
        if (task === "ocr" && target === text) text.dispatchEvent(new Event("findsee-ocr-ready", {bubbles: true}));
        else document.dispatchEvent(new Event("findsee-stop-reading"));
    }));
    return [];
}

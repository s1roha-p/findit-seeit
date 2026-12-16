() => {
    // Clear the busy state on success and on failure. No OCR data enters this handler.
    const result = document.querySelector("#mode2-result");
    const actions = document.querySelector("#read-actions");
    if (!result || !actions) return [];
    const task = result.dataset.pending;
    delete result.dataset.pending;
    actions.inert = false;
    requestAnimationFrame(() => requestAnimationFrame(() => {
        // Stay in the active tab if the user switched away while the CPU was busy.
        if (!result.getClientRects().length) return;
        const text = result.querySelector("#read-text");
        const image = result.querySelector("#mode2-enhanced");
        const status = result.querySelector("#read-status");
        const target = task === "ocr" && text.getClientRects().length ? text :
            task === "image" && image.querySelector("img") ? image : status;
        // When there is no result, the status is the only guidance. Reveal it before
        // navigating, even if this user never opens routine completion messages.
        if (target === status) {
            const toggle = result.querySelector("#read-status-toggle button");
            toggle?.setAttribute("aria-expanded", "true");
            toggle?.focus({preventScroll: true});
        }
        if (!target?.getClientRects().length) return;
        if (target !== status) {
            target.setAttribute("tabindex", "-1");
            target.focus({preventScroll: true});
        }
        // The result can expand after the progress notice. Ease to its final position once laid out.
        target.dispatchEvent(new CustomEvent("findsee-scroll", {bubbles: true}));
    }));
    return [];
}

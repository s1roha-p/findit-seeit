() => {
    // Wait for the Gradio value and the empty-state CSS to settle. The server may
    // have returned a status alone. Never send the recognized text to speech.
    requestAnimationFrame(() => requestAnimationFrame(() => {
        const result = document.querySelector("#read-text");
        const target = result?.getClientRects().length ? result : document.querySelector("#read-status");
        // Someone who left the tab during recognition should stay where they are.
        if (!target?.getClientRects().length) return;
        target.setAttribute("tabindex", "-1");
        target.focus({preventScroll: true});
        target.scrollIntoView({block: "start", behavior: "instant"});
    }));
    return [];
}

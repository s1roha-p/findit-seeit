// One control toggles the floating form. Keep all Gradio inputs mounted, so a
// user can correct a word or reuse a recording without starting over.
const card = element.closest("#find-hero");
const toggle = element.querySelector("[data-find-toggle]");
const label = toggle.querySelector("span");
const heading = label.textContent;
const motion = window.matchMedia("(prefers-reduced-motion: no-preference)");
// Let Gradio move the highlighted option. Suppress the browser's simultaneous page scroll
// so a keyboard user can dismiss the list and resume typing at the same place.
card.addEventListener("keydown", event => {
    if (event.target.matches('#find-quick [role=combobox][aria-expanded="true"]') &&
        (event.key === "ArrowDown" || event.key === "ArrowUp")) event.preventDefault();
}, true);

// Each library section uses Gradio's own toggle. Closing a sibling this way preserves the
// mounted fields and selections, including unsaved names and the editable quick list.
const searchTab = card.closest('[role="tabpanel"]');
const resizing = new WeakMap(); // One reversible height change per section, no copies of user inputs.
function resizeSection(trigger, opening) {
    const body = trigger.nextElementSibling;
    if (!body?.matches('[data-testid="accordion-content"]')) return;
    trigger.setAttribute("aria-expanded", String(opening));
    body.inert = !opening;
    // Read the in-flight dimensions first. A second click can reverse a half-open section.
    const current = body.getBoundingClientRect().height;
    const opacity = current ? getComputedStyle(body).opacity : "0";
    resizing.get(body)?.cancel();
    resizing.delete(body);
    delete body.dataset.resizing;
    if (!motion.matches || !body.animate) return;
    body.dataset.resizing = "";
    // Gradio mounts each panel's fields on its first open. Wait for that update before
    // measuring, still within the first paint. Measuring in the click handler would
    // animate just the padding and then snap to the height of the newly mounted form.
    if (opening) {
        requestAnimationFrame(() => {
            if (trigger.classList.contains("open") && !resizing.has(body)) {
                animateSection(body, true, current, opacity);
            }
        });
    } else {
        animateSection(body, false, current, opacity);
    }
}
function animateSection(body, opening, current, opacity) {
    // The actual Gradio content stays mounted when the collapsed body is hidden again.
    const full = body.getBoundingClientRect().height;
    const style = getComputedStyle(body);
    // Collapse padding with the content, avoiding a last-frame snap on either layout.
    const frame = (height, alpha) => ({
        height: height + "px", opacity: alpha,
        paddingTop: parseFloat(style.paddingTop) * height / (full || 1) + "px",
        paddingBottom: parseFloat(style.paddingBottom) * height / (full || 1) + "px"
    });
    const change = body.animate([frame(current, opacity), frame(opening ? full : 0, opening ? 1 : 0)],
        {duration: 300, easing: "cubic-bezier(.35,0,.2,1)"});
    resizing.set(body, change);
    change.onfinish = () => {
        if (resizing.get(body) !== change) return;
        delete body.dataset.resizing;
        resizing.delete(body);
    };
}
searchTab.addEventListener("click", event => {
    const trigger = event.target.closest("#find-library > .gr-accordion > button.label-wrap");
    if (!trigger) return;
    const opening = !trigger.classList.contains("open");
    resizeSection(trigger, opening);
    if (!opening) return;
    for (const other of searchTab.querySelectorAll("#find-library > .gr-accordion > button.label-wrap.open")) {
        other.click();
    }
    // A tall section above this one can collapse past the sticky search card. Once both
    // sections settle, bring the chosen heading back only if it would be hidden.
    requestAnimationFrame(async () => {
        const library = trigger.closest("#find-library");
        if (!library) return;
        const bodies = library.querySelectorAll("[data-resizing]");
        await Promise.allSettled(Array.from(bodies, body => resizing.get(body)?.finished));
        if (!trigger.classList.contains("open") || !trigger.getClientRects().length) return;
        const bounds = trigger.getBoundingClientRect();
        if (bounds.top < card.getBoundingClientRect().bottom || bounds.bottom > window.innerHeight) {
            trigger.dispatchEvent(new CustomEvent("findsee-scroll", {bubbles: true}));
        }
    });
}, true);

let resize = null; // Only the latest request can own the height while a user changes direction.
let reveal = null; // Keep the label and fields aligned with the moving edge of the card.
function fold(collapsed, focusInput = false) {
    // Read the actual height on each device, including wrapped large text and optional voice controls.
    const smooth = motion.matches && card.animate && collapsed !== card.classList.contains("folded");
    const frame = () => ({
        height: card.getBoundingClientRect().height + "px",
        paddingBlock: getComputedStyle(card).paddingBlock,
        borderRadius: getComputedStyle(card).borderRadius,
        overflow: "clip"
    });
    const start = smooth ? frame() : null;
    resize?.cancel();
    reveal?.cancel();
    card.classList.toggle("folded", collapsed);
    toggle.setAttribute("aria-expanded", String(!collapsed));
    label.textContent = collapsed ? "重新查詢" : heading;
    toggle.title = collapsed ? "展開查詢" : "收合查詢";
    if (smooth) {
        // Measure both endpoints, including large text. The compact button stays centered while
        // shrinking and the full form unfolds from its top edge on the way back.
        const end = frame();
        const frames = [start, end].map(value => ({...value, alignItems: collapsed ? "center" : "start"}));
        resize = card.animate(frames, {duration: 330, easing: "cubic-bezier(.32,0,.2,1)"});
        const content = collapsed ? toggle : card.querySelector("#find-form");
        reveal = content.animate([{opacity: .35, translate: "0 -5px"}, {opacity: 1, translate: "0 0"}],
            {duration: 260, easing: "ease-out"});
    }
    if (!collapsed && focusInput) {
        const input = card.querySelector("textarea");
        input?.focus({preventScroll: true});
        input?.select();
    }
}
toggle.addEventListener("click", () => fold(!card.classList.contains("folded"), true));
// Start while the header is leaving the screen. Use separate thresholds so reversing a
// gesture can ease back to full size without a bounce or opening the mobile keyboard.
let previousScroll = window.scrollY;
function followScroll() {
    if (!card.isConnected) {
        window.removeEventListener("scroll", followScroll);
        return;
    }
    const position = window.scrollY;
    const delta = position - previousScroll;
    previousScroll = position;
    if (!card.getClientRects().length || toggle.disabled || !delta) return;
    const collapsed = card.classList.contains("folded");
    if (position <= 12 && delta < 0 && collapsed) {
        fold(false);
    } else if (!collapsed && delta > 0 && position > 48) {
        // Leave a held-open quick picker available until the user actually selects a row.
        if (!card.querySelector('[role="combobox"][aria-expanded="true"]')) fold(true);
    }
}
window.addEventListener("scroll", followScroll, {passive: true});
// Search starts immediately. Wait only for the card height to settle before measuring the
// scroll destination. A fast answer supersedes the pending notice during the same fold.
async function showAnswer(pending) {
    const result = document.querySelector("#find-results");
    if (pending) {
        result.dataset.pending = "yes";
        fold(true);
    } else {
        delete result.dataset.pending;
    }
    if (resize?.playState === "running") {
        try { await resize.finished; } catch { return; } // Reopening the form cancels this navigation.
    }
    if (result.hasAttribute("data-pending") !== pending || !card.classList.contains("folded") ||
        !result.getClientRects().length) return;
    if (!pending) {
        result.setAttribute("tabindex", "-1");
        result.focus({preventScroll: true});
    }
    result.dispatchEvent(new CustomEvent("findsee-scroll", {bubbles: true}));
}
card.addEventListener("find-start", () => showAnswer(true));
card.addEventListener("find-finish", () => showAnswer(false));

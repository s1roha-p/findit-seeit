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
searchTab.addEventListener("click", event => {
    const trigger = event.target.closest("#find-library > .gr-accordion > button.label-wrap");
    if (!trigger || trigger.classList.contains("open")) return;
    for (const other of searchTab.querySelectorAll("#find-library > .gr-accordion > button.label-wrap.open")) {
        other.click();
    }
    // A tall section above this one can collapse past the sticky search card. Once both
    // sections settle, bring the chosen heading back only if it would be hidden.
    requestAnimationFrame(async () => {
        const library = trigger.closest("#find-library");
        if (!library) return;
        const changes = library.getAnimations({subtree: true}).filter(a => a.transitionProperty === "height");
        await Promise.allSettled(changes.map(a => a.finished));
        if (!trigger.classList.contains("open") || !trigger.getClientRects().length) return;
        const bounds = trigger.getBoundingClientRect();
        if (bounds.top < card.getBoundingClientRect().bottom || bounds.bottom > window.innerHeight) {
            trigger.dispatchEvent(new CustomEvent("findsee-scroll", {bubbles: true}));
        }
    });
}, true);

let resize = null; // Only the latest request can own the height while a user changes direction.
function fold(collapsed, focusInput = false) {
    // Read the actual height on each device, including wrapped large text and optional voice controls.
    const smooth = motion.matches && card.animate && collapsed !== card.classList.contains("folded");
    const start = smooth ? card.getBoundingClientRect().height : 0;
    resize?.cancel();
    card.classList.toggle("folded", collapsed);
    toggle.setAttribute("aria-expanded", String(!collapsed));
    label.textContent = collapsed ? "重新查詢" : heading;
    toggle.title = collapsed ? "展開查詢" : "收合查詢";
    if (smooth) {
        // Clip only during the short transition. Restore natural sizing and open dropdowns afterwards.
        const end = card.getBoundingClientRect().height;
        resize = card.animate([
            {height: start + "px", overflow: "clip", alignItems: "start"},
            {height: end + "px", overflow: "clip", alignItems: "start"}
        ], {duration: 190, easing: "cubic-bezier(.2,.7,.3,1)"});
    }
    if (!collapsed && focusInput) {
        const input = card.querySelector("textarea");
        input?.focus({preventScroll: true});
        input?.select();
    }
}
toggle.addEventListener("click", () => fold(!card.classList.contains("folded"), true));
// Fold once the card reaches the top. Use separate thresholds for expanding and collapsing so
// the height change cannot repeatedly toggle the panel. Never summon a mobile keyboard on scroll.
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
    if (position <= 2 && delta < 0 && collapsed) {
        fold(false);
    } else if (!collapsed && delta > 0 && position > 48 && card.getBoundingClientRect().top <= 10) {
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

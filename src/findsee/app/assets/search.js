// One control toggles the floating form. Keep all Gradio inputs mounted, so a
// user can correct a word or reuse a recording without starting over.
const card = element.closest("#find-hero");
const toggle = element.querySelector("[data-find-toggle]");
const label = toggle.querySelector("span");
const heading = label.textContent;
const motion = window.matchMedia("(prefers-reduced-motion: no-preference)");
let resize = null; // Only the latest request can own the height while a user changes direction.
function fold(collapsed, focusInput = false, animate = true) {
    // Read the actual height on each device, including wrapped large text and optional voice controls.
    const smooth = animate && motion.matches && card.animate && collapsed !== card.classList.contains("folded");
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
// The request runs through Gradio as before. The view change touches no submitted values.
card.addEventListener("find-start", () => {
    fold(true, false, false); // Settle immediately so the pending result scrolls to its final position.
    const result = document.querySelector("#find-results");
    result.dataset.pending = "yes";
    result.scrollIntoView({block: "start", behavior: "instant"});
});


card.addEventListener("find-finish", () => {
    const result = document.querySelector("#find-results");
    delete result.dataset.pending;
    const expanded = toggle.getAttribute("aria-expanded") === "true";
    // A late answer must not interrupt someone editing their next query.
    if (!expanded && result.getClientRects().length) {
        result.setAttribute("tabindex", "-1");
        result.focus({preventScroll: true});
        result.scrollIntoView({block: "start", behavior: "instant"});
    }
});

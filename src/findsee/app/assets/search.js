// One control toggles the floating form. Keep all Gradio inputs mounted, so a
// user can correct a word or reuse a recording without starting over.
const card = element.closest("#find-hero");
const searchPage = card.closest(".gradio-container");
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
            } else if (!resizing.has(body)) delete body.dataset.resizing;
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
    // The browser can cancel a transition when a parent disappears. Only the current
    // animation may return the panel's pointer handling and overflow to Gradio.
    change.onfinish = change.oncancel = () => {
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
let progress = 0; // The card moves continuously between full height (0) and compact (1).
let target = 0; // Scroll position determines the destination, including intermediate heights.
let frameId = 0;
let previousTime = 0;
let sizes = null; // Measure once per gesture, never repeatedly force layout in a scroll event.
let origin = 24; // Start changing size after the header has begun moving out of view.

function showCompactLabel(collapsed) {
    card.classList.toggle("folded", collapsed);
    toggle.setAttribute("aria-expanded", String(!collapsed));
    label.textContent = collapsed ? "重新查詢" : heading;
    toggle.title = collapsed ? "展開查詢" : "收合查詢";
}
function clearScrollSize() {
    cancelAnimationFrame(frameId);
    frameId = previousTime = 0;
    sizes = null;
    card.style.removeProperty("--query-height");
    card.style.removeProperty("--query-padding");
    delete card.dataset.sizing;
}
function fold(collapsed, focusInput = false) {
    // Read the actual height on each device, including wrapped large text and optional voice controls.
    const smooth = motion.matches && card.animate && (sizes || collapsed !== card.classList.contains("folded"));
    const frame = () => ({
        height: card.getBoundingClientRect().height + "px",
        paddingBlock: getComputedStyle(card).paddingBlock,
        borderRadius: getComputedStyle(card).borderRadius,
        overflow: "clip"
    });
    const start = smooth ? frame() : null;
    resize?.cancel();
    reveal?.cancel();
    clearScrollSize();
    progress = target = collapsed ? 1 : 0;
    // An explicit reopen lower down starts a new scroll range at the current position.
    origin = collapsed ? 24 : Math.max(24, window.scrollY);
    showCompactLabel(collapsed);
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
// Follow small scroll increments exactly. Ease large wheel steps over several frames so
// even a fast swipe or Home key cannot replace the full card with a one-frame collapse.
function renderScrollSize(now) {
    frameId = 0;
    if (!card.getClientRects().length) return clearScrollSize();
    if (!sizes) {
        resize?.cancel();
        reveal?.cancel();
        const compact = card.classList.contains("folded");
        card.classList.remove("folded");
        const full = card.getBoundingClientRect().height;
        const padding = parseFloat(getComputedStyle(card).paddingTop);
        card.classList.add("folded");
        const small = card.getBoundingClientRect().height;
        card.classList.toggle("folded", compact);
        sizes = {full, small, padding};
        card.dataset.sizing = "";
    }
    const elapsed = previousTime ? Math.min(50, now - previousTime) : 16;
    previousTime = now;
    const gap = target - progress;
    progress += Math.abs(gap) < .002 ? gap : gap * (1 - Math.exp(-elapsed / 60));
    const ratio = progress * progress * (3 - 2 * progress);
    const height = sizes.full + (sizes.small - sizes.full) * ratio;
    card.style.setProperty("--query-height", height + "px");
    card.style.setProperty("--query-padding", (sizes.padding + (6 - sizes.padding) * ratio) + "px");
    // The compact label and the real controls share one button. Keep a little hysteresis
    // around their cross-over so a shaky finger does not repeatedly replace the label.
    const compact = card.classList.contains("folded");
    if (compact ? progress < .44 : progress > .56) {
        showCompactLabel(!compact);
        reveal?.cancel();
        reveal = card.querySelector("#find-form").animate(
            [{opacity: .15, translate: "0 6px"}, {opacity: 1, translate: "0 0"}],
            {duration: 180, easing: "ease-out"});
    }
    if (progress !== target) frameId = requestAnimationFrame(renderScrollSize);
    else if (progress === 0 || progress === 1) clearScrollSize();
}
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
    // Preserve the compact card while a result scrolls into view, even when that means
    // moving upwards past the normal expansion threshold. Track the offset either way.
    if (searchPage.hasAttribute("data-navigating") || resize?.playState === "running") return;
    // Leave open lists, recordings and their focus alone until an action actually completes.
    if (card.querySelector('[role="combobox"][aria-expanded="true"], .recording')) return;
    if (delta < 0) origin = Math.max(24, Math.min(origin, position));
    const fraction = Math.min(1, Math.max(0, (position - origin) / 144));
    // A manual search folds the card immediately. Its downward trip to the result must
    // never reopen it. Scrolling back towards the header again follows the same range.
    target = delta > 0 ? Math.max(target, fraction) : Math.min(target, fraction);
    if (target === progress && !sizes) return;
    if (!motion.matches || !card.animate) {
        if (target === 0 || target === 1) fold(target === 1);
        return;
    }
    if (!frameId) frameId = requestAnimationFrame(renderScrollSize);
}
// Recalculate natural heights when the device rotates or the reader changes text size.
function resetScrollSize() {
    if (sizes) fold(card.classList.contains("folded"));
}
window.addEventListener("resize", resetScrollSize, {passive: true});
searchPage.querySelector("[data-size]")?.addEventListener("click", resetScrollSize);
searchPage.addEventListener("change", event => {
    if (event.target.matches('input[name="findsee-layout"]')) resetScrollSize();
});
// Keep the recording and its stop control fully visible if the user paused mid-scroll.
card.addEventListener("click", event => {
    if (sizes && event.target.closest("#find-voice, #find-query, #find-quick")) fold(false);
}, true);
// Keyboard navigation should never leave the focused input or action below a clipped edge.
card.addEventListener("focusin", event => {
    if (sizes && event.target.closest("#find-form") && !event.target.closest("[data-find-toggle]")) fold(false);
});
window.addEventListener("scroll", followScroll, {passive: true});
// Gradio can reset the document to the top while this tab is hidden. That scroll event
// cannot measure the hidden form. Restore it on return without focusing the phone keyboard.
const tabVisibility = new MutationObserver(() => {
    if (!searchTab.getClientRects().length) return;
    previousScroll = window.scrollY;
    if (previousScroll <= 24 && (progress || sizes || card.classList.contains("folded"))) fold(false);
});
tabVisibility.observe(searchTab, {attributes: true, attributeFilter: ["style", "hidden"]});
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

// Keep the real Gradio fields mounted so typing, a picked item and a recording
// survive the transition. A separate button can fade in as the form recedes.
const card = element.closest("#find-hero");
const searchPage = card.closest(".gradio-container");
const form = element.closest("#find-form");
const toggle = element.querySelector("[data-find-toggle]");
const reopen = document.createElement("button");
reopen.type = "button";
reopen.dataset.findReopen = "";
reopen.textContent = "重新查詢";
reopen.setAttribute("aria-controls", form.id);
reopen.setAttribute("aria-expanded", "false");
reopen.inert = true;
card.append(reopen);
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
    // Make room for the selected section even when its heading was already visible.
    // The microphone and its stop button must remain reachable during capture.
    if (toggle.disabled) return;
    fold(true);
    const folding = manual?.finished;
    requestAnimationFrame(async () => {
        const library = trigger.closest("#find-library");
        if (!library) return;
        const bodies = library.querySelectorAll("[data-resizing]");
        await Promise.allSettled(Array.from(bodies, body => resizing.get(body)?.finished));
        if (folding && !await folding) return;
        if (!trigger.classList.contains("open") || !trigger.getClientRects().length) return;
        // On long screens the final section may otherwise run out of scroll range.
        // Only grow the end of the library. The paired desktop headings stay put.
        const offset = trigger.getBoundingClientRect().top - library.getBoundingClientRect().top;
        const margin = parseFloat(getComputedStyle(trigger).scrollMarginTop) || 0;
        library.style.setProperty("--library-height", "calc(100dvh + " + offset + "px - " + margin + "px)");
        trigger.dispatchEvent(new CustomEvent("findsee-scroll", {bubbles: true}));
    });
}, true);

// Scroll gestures, searches and manual reopens share one reversible timeline. Its
// position never resets when a gesture changes direction or turns into a click.
let progress = 0; // 0 is the natural, fully expanded card. 1 is the single button.
let target = 0;
let frameId = 0;
let previousTime = 0;
let sizes = null; // Measure the real controls once per gesture, outside scroll events.
let manual = null; // An explicit action owns motion until it finishes or is reversed.
let origin = 24; // Leave a little travel before scrolling starts to change the card.

function clearMeasurements() {
    // Release only our row styles. Gradio can change the set of visible fields while
    // the user adjusts the layout or activates the optional audio file control.
    if (!sizes) return;
    for (const {node} of sizes.rows) {
        node.style.removeProperty("--query-row");
        if (node.inert) node.inert = false;
    }
    sizes = null;
    delete card.dataset.sizing;
    for (const name of ["height", "padding", "lift", "button", "fold"]) {
        card.style.removeProperty("--query-" + name);
    }
}
function settle(compact) {
    // Hand layout back to the grid at rest. The open dropdown needs visible overflow
    // and a newly enabled microphone or a wrapped large label can change its height.
    progress = target = compact ? 1 : 0;
    // After an explicit reopen lower down, a complete fold restores the original
    // threshold so scrolling up only expands the form near the page header.
    if (compact) origin = 24;
    card.classList.toggle("folded", compact);
    clearMeasurements();
    if (reopen.inert !== !compact) reopen.inert = !compact;
    toggle.setAttribute("aria-expanded", String(!compact));
    const action = manual;
    manual = null;
    action?.finish(true);
}
function measureSearch() {
    // The desktop illustration, large-print title and optional microphone all have
    // different heights. Capture each row's natural lower edge once before shrinking.
    card.classList.remove("folded");
    const box = card.getBoundingClientRect();
    const padding = parseFloat(getComputedStyle(card).paddingTop);
    const rows = [];
    for (const node of card.querySelectorAll("#find-form > *, #find-art")) {
        const row = node.getBoundingClientRect();
        if (row.height && !node.inert) {
            rows.push({node, bottom: row.bottom - box.top - padding, height: row.height});
        }
    }
    sizes = {full: box.height, small: reopen.offsetHeight, padding, rows, offset: card.scrollTop, painted: {}};
    card.dataset.sizing = "";
}
// Keep the last numeric values with this measurement. A resize or new gesture
// starts with a fresh cache, so every variable is restored before the next paint.
function paintCardValue(name, value, unit = "") {
    if (sizes.painted[name] === value) return;
    sizes.painted[name] = value;
    card.style.setProperty("--query-" + name, value + unit);
}
function paintSearch(ratio) {
    // Reserve space from the bottom up. The microphone and action row recede first,
    // leaving the input and the rising reopen button visible at the halfway point.
    const clamp = value => Math.min(1, Math.max(0, value));
    const height = sizes.full + (sizes.small - sizes.full) * ratio;
    const padding = sizes.padding * Math.max(.6, 1 - ratio);
    const button = clamp((ratio - .30) / .25);
    const lift = (height - sizes.small) * .5 * clamp((ratio - .5) / .36);
    const room = height - padding - lift - sizes.small * clamp((ratio - .19) / .20);
    paintCardValue("height", height, "px");
    paintCardValue("padding", padding, "px");
    // Keep the button anchored to the visible bottom of a short landscape card
    // even when the user scrolled inside it to get to the microphone first.
    paintCardValue("lift", lift - sizes.offset, "px");
    paintCardValue("button", button);
    paintCardValue("fold", ratio);
    // Every control stays usable until it fades. Hidden rows must not intercept a
    // touch intended for the compact label or receive keyboard focus under it.
    for (const row of sizes.rows) {
        // Shrink from the top edge by exactly the space lost. Fade across the
        // first 60% of that shrink, including the illustration on a wide screen.
        const fit = clamp(1 + (room - row.bottom) / row.height);
        const visible = Math.min(clamp((1 - ratio) * 4), clamp((fit - .4) / .6));
        // Fully shown or hidden rows often stay there for most of the gesture.
        // In particular, avoid waking the recorder's style observer each tick.
        if (row.visible === visible) continue;
        row.visible = visible;
        row.node.style.setProperty("--query-row", String(visible));
        if (row.node.inert !== (visible < .45)) row.node.inert = visible < .45;
    }
    if (reopen.inert !== (button < .45)) reopen.inert = button < .45;
}
function renderScrollSize(now) {
    frameId = 0;
    if (!card.getClientRects().length) return settle(target >= .5);
    if (!sizes) measureSearch();
    // Limit travel per frame even after a long task or a full wheel notch. Ease at
    // both ends, with the same curve backwards, including an interrupted swipe.
    const elapsed = Math.max(0, Math.min(32, now - previousTime));
    previousTime = now;
    const gap = target - progress;
    const step = elapsed / 420;
    progress = Math.abs(gap) <= step ? target : progress + Math.sign(gap) * step;
    // The resting grid already draws the endpoint. Avoid setting every inline
    // value only to clear it again before the browser has a chance to paint.
    if (progress === target && (progress === 0 || progress === 1)) return settle(progress === 1);
    paintSearch(progress * progress * (3 - 2 * progress));
    if (progress !== target) frameId = requestAnimationFrame(renderScrollSize);
}
function moveCard() {
    // A user who requests reduced motion keeps the two resting layouts and no
    // animation. Scrolling through their boundary doesn't leave a clipped form.
    if (!motion.matches) {
        cancelAnimationFrame(frameId);
        frameId = 0;
        return settle(target >= .5);
    }
    if (frameId) return;
    if (target === progress && (target === 0 || target === 1)) return settle(target === 1);
    previousTime = performance.now();
    frameId = requestAnimationFrame(renderScrollSize);
}
async function fold(collapsed, moveFocus = false) {
    // Cancel just the previous action's focus/navigation. Keep its on-screen size.
    manual?.finish(false);
    const previousFocus = document.activeElement;
    const action = {};
    action.finished = new Promise(resolve => { action.finish = resolve; });
    manual = action;
    target = collapsed ? 1 : 0;
    origin = collapsed ? 24 : Math.max(24, window.scrollY);
    moveCard();
    if (!await action.finished || !moveFocus) return;
    // Hiding the focused heading can leave focus on the document. Hand it to
    // the other control unless the user already tabbed to another part of the app.
    if (document.activeElement !== previousFocus && document.activeElement !== document.body) return;
    if (collapsed) {
        reopen.focus({preventScroll: true});
    } else {
        const input = form.querySelector("textarea");
        input?.focus({preventScroll: true});
        input?.select();
    }
}
// A camera launch can also trigger this button. Keep focus on the camera then.
toggle.addEventListener("click", () => fold(true, document.activeElement === toggle));
reopen.addEventListener("click", () => fold(false, true));
let previousScroll = window.scrollY;
function followScroll() {
    if (!card.isConnected) {
        window.removeEventListener("scroll", followScroll);
        return;
    }
    const position = window.scrollY;
    const delta = position - previousScroll;
    previousScroll = position;
    if (toggle.disabled || !delta) return;
    // A deliberate trip to the answer may scroll upwards past the usual expansion
    // threshold. Track its position without treating it as a gesture to reopen.
    if (searchPage.hasAttribute("data-navigating") || manual || !card.getClientRects().length) return;
    if (card.querySelector('[role="combobox"][aria-expanded="true"], .recording')) return;
    if (delta < 0) origin = Math.max(24, Math.min(origin, position));
    const fraction = Math.min(1, Math.max(0, (position - origin) / 144));
    // Leave a manual fold in place on the way down to results. In reduced motion
    // mode wait for an endpoint, as before, avoiding a toggle at every tiny reversal.
    const next = delta > 0 ? Math.max(target, fraction) : Math.min(target, fraction);
    if (next === target || (!motion.matches && next > 0 && next < 1)) return;
    target = next;
    moveCard();
}
// A phone's browser bars can resize the viewport during a swipe. Remeasure
// without treating that resize as a request to finish the gesture.
function resetScrollSize() {
    if (!sizes) return;
    // Reapply the same fraction synchronously, before a full-height frame can paint.
    clearMeasurements();
    if (!card.getClientRects().length) return settle(target >= .5);
    measureSearch();
    paintSearch(progress * progress * (3 - 2 * progress));
}
motion.addEventListener("change", moveCard);
window.addEventListener("resize", resetScrollSize, {passive: true});
// Measure after the header has applied its new font or optional file controls.
searchPage.addEventListener("click", event => {
    if (event.target.closest("[data-size]")) resetScrollSize();
});
searchPage.addEventListener("change", event => {
    if (event.target.matches('input[name="findsee-layout"], #allow-voice-files')) resetScrollSize();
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
// A tab change can reset the document while this form is hidden. Restore it
// on return without opening the phone keyboard.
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
    // If a user has already reopened the card, an older answer must not steal focus.
    if (manual && !await manual.finished) return;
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

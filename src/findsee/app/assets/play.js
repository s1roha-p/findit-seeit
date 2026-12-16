(answer) => {
    // Only this tab's Audio.change event supplies a locally synthesized reply. Stop a previous
    // answer immediately, including when a new photo or history navigation clears it.
    const button = document.querySelector("[data-answer-play]");
    if (!button) return [];
    button.player?.pause();
    button.player = null;
    button.hidden = true;
    if (!answer?.url) return [];
    const source = new URL(answer.url, location.href);
    if (source.origin !== location.origin) return [];

    // Native media playback respects the browser's autoplay policy. A blocked
    // attempt leaves the replay button enabled for a deliberate tap.
    const audio = new Audio(source.href);
    button.player = audio;
    const label = button.querySelector("span");
    const update = () => {
        if (button.player === audio) label.textContent = audio.paused ? "播放語音回答" : "停止播放";
    };
    const play = () => {
        // A manual OCR reading must stop before a separate command or location reply begins.
        document.dispatchEvent(new Event("findsee-stop-reading"));
        // Do not let a location and a command confirmation play over one another.
        document.querySelectorAll(".answer-heading button").forEach(other => {
            if (other !== button) other.player?.pause();
        });
        audio.play().catch(update);
    };
    audio.onplay = audio.onpause = audio.onended = update;
    button.onclick = () => {
        if (audio.paused) play();
        else audio.pause();
    };
    button.hidden = false;
    update();
    if (document.querySelector("#auto-answer")?.checked && button.getClientRects().length) play();
    return [];
}

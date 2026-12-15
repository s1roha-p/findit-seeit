"""Write a spoken Mandarin answer to WAV with installed, offline voices."""

import shutil
import subprocess
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

# The script and arguments are fixed. Answer text travels as UTF-8 file data, never as shell code.
_WINDOWS_SCRIPT = r"""
param([string]$TextPath, [string]$WavPath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speaker = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $voice = $speaker.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'zh-TW'
    } | Select-Object -First 1
    if ($null -eq $voice) { exit 2 }
    $speaker.SelectVoice($voice.VoiceInfo.Name)
    $speaker.Rate = -2
    $speaker.SetOutputToWaveFile($WavPath)
    $speaker.Speak([System.IO.File]::ReadAllText($TextPath, [System.Text.Encoding]::UTF8))
} finally {
    $speaker.Dispose()
}
"""


def _run(command: list[str], *, text: str | None = None) -> bool:
    """Limit synthesizer execution time and allow the caller to try the second engine.

    ``text`` is sent as UTF-8 bytes on stdin. The engines' stdout and stderr are discarded unread: decoding them
    would fail on non-UTF-8 output (e.g. CP950 PowerShell errors on zh-TW Windows) and abort the fallback
    (Gemini PR #3 review, finding 2). Only the exit status matters.
    """
    try:
        result = subprocess.run(
            command, input=None if text is None else text.encode("utf-8"),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _has_audio(path: Path) -> bool:
    """Reject incomplete or empty audio before publishing a new answer file."""
    try:
        with wave.open(str(path), "rb") as audio:
            return audio.getnframes() > 0 and bool(audio.readframes(1))
    except (OSError, EOFError, wave.Error):
        return False


def speak(text: str, out_path: Path | str) -> Path:
    """Use Windows zh-TW when available, or eSpeak NG Mandarin, and publish a complete WAV."""
    output = Path(out_path).absolute()
    if not text.strip() or output.suffix.lower() != ".wav":
        raise ValueError("Pass non-empty answer text and a .wav output path")

    # Keep partial files outside the visible output and rename only after successful synthesis.
    with TemporaryDirectory(prefix="speech-", dir=output.parent) as temporary:
        folder = Path(temporary)
        wav = folder / "answer.wav"
        powershell = shutil.which("powershell.exe")
        if powershell:
            script = folder / "speak.ps1"
            source = folder / "text.txt"
            script.write_text(_WINDOWS_SCRIPT, encoding="ascii")
            source.write_text(text, encoding="utf-8")
            # Stock Windows clients default to the Restricted policy, which refuses any .ps1 file. Bypass applies
            # to this one child process only; the script is the fixed ASCII text above (Gemini review, finding 1).
            command = [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                       "-File", str(script), str(source), str(wav)]
            if _run(command):
                if _has_audio(wav):
                    return wav.replace(output)

        wav.unlink(missing_ok=True)
        fallback = shutil.which("espeak-ng")
        if fallback and _run([fallback, "-v", "cmn", "-s", "135", "-b", "1", "-w", str(wav), "--stdin"], text=text):
            if _has_audio(wav):
                return wav.replace(output)
    raise RuntimeError("No working offline Mandarin voice. Install a Windows zh-TW SAPI voice or eSpeak NG.")

"""One fixed synthetic Mandarin dev session. Save aggregate ASR and command results, never OCR or audio."""

import hashlib  # Bind the private synthetic WAV sequence to the record.
import json  # Print only aggregate metrics and neutral failed row numbers.
import platform  # Non-personal OS and CPU identifiers.
import subprocess  # Resolve the tracked synthetic case manifest at the measured commit.
from importlib.metadata import version  # Actual local engine versions.
from pathlib import Path  # Portable command and manifest paths.
from statistics import median, quantiles  # Summarize recognition wall time, including the cold start.

from eval.eval_voice import _cer_text  # Same spoken-text normalization as the Mode 1 evaluation.
from eval.ocr import compute_cer_details  # Edit distance only. This function invokes no OCR engine.
from eval.records import file_sha256, get_git_revision, make_record_id, write_record
from findsee.config import REPO_ROOT, get_private_data_dir
from findsee.mode2.presets import get_preset
from findsee.voice.asr import DEFAULT_MODEL, transcribe
from findsee.voice.mode2_commands import Command, apply_command, parse_command
from findsee.voice.tts import speak

# Expected action and value are fixed independently of recognition, one command per WAV.
CASES = [
    ("\u767d\u5167\u969c\u6a21\u5f0f", "preset", "cataract"), ("\u9ec3\u6591\u90e8\u75c5\u8b8a", "preset", "amd"),
    ("\u653e\u5927\u4e00\u9ede", "zoom", 1), ("\u7e2e\u5c0f", "zoom", -1), ("\u653e\u5927\u4e09\u500d", "factor", 3),
    ("\u653e\u5927\u5169\u500d", "factor", 2), ("\u5c0d\u6bd4\u9ad8\u4e00\u9ede", "clahe_clip", 1), ("\u5c0d\u6bd4\u4f4e\u4e00\u9ede", "clahe_clip", -1),
    ("\u92b3\u5229\u5ea6\u9ad8\u4e00\u9ede", "sharpen_amount", 1), ("\u92b3\u5229\u5ea6\u4f4e\u4e00\u9ede", "sharpen_amount", -1),
    ("\u9ad8\u5c0d\u6bd4", "display", "binary_dark"), ("\u4e00\u822c\u6a21\u5f0f", "display", "plain"),
    ("\u9ed1\u5e95\u9ec3\u5b57", "display", "binary_dark"), ("\u6e1b\u9ec3\u88dc\u511f", "display", "color_precomp"),
    ("\u95dc\u9589\u53bb\u96dc\u8a0a", "denoise", "none"), ("\u53bb\u9846\u7c92\u96dc\u9ede", "denoise", "median"),
    ("\u67d4\u5316\u4e26\u4fdd\u7559\u5b57\u908a", "denoise", "bilateral"), ("\u7d30\u7dfb\u53bb\u96dc\u8a0a", "denoise", "nlm"),
    ("\u6e1b\u9ec3\u88dc\u511f\u9ad8\u4e00\u9ede", "blue_gain", 1), ("\u6e1b\u9ec3\u88dc\u511f\u4f4e\u4e00\u9ede", "blue_gain", -1),
    ("\u8f09\u5165\u793a\u7bc4\u85e5\u888b", "sample", ""), ("\u589e\u5f37\u5f71\u50cf", "enhance", ""), ("\u770b\u6e05\u695a", "enhance", ""),
    ("\u5ff5\u51fa\u4e0a\u9762\u7684\u5b57", None, ""), ("\u4eca\u5929\u5929\u6c23\u5982\u4f55", None, ""),
]


def main():
    """Reuse only this session's synthetic files for paired dev runs and preserve every result."""
    script = Path(__file__).resolve()
    folder = get_private_data_dir() / "commands01"  # Dedicated ignored folder, no household recordings.
    folder.mkdir(parents=True, exist_ok=True)
    revision = get_git_revision()  # Include the dirty marker if local hand-back notes are present.
    digest = hashlib.sha256()  # Ordered sequence of fixed-size input file digests.
    failed, durations = [], []  # One-based dev row IDs and ASR times in seconds.
    edits = characters = 0  # Micro-average CER across all prompts.
    for row, (reference, action, value) in enumerate(CASES, 1):
        expected = Command(action, value) if action else None
        assert parse_command(reference) == expected  # Text-only reference must map to the declared action.
        path = folder / f"q{row:02}.wav"
        if not path.exists():
            speak(reference, path)  # First enabled zh-TW SAPI voice at rate -2.
        digest.update(bytes.fromhex(file_sha256(path)))
        result = transcribe(path, magnifier=True)  # Local small int8, Mandarin and command prompt.
        durations.append(result.asr_seconds)
        cer = compute_cer_details(_cer_text(reference), _cer_text(result.text))
        edits += cer["edit_distance"]
        characters += cer["ref_len"]
        actual = parse_command(result.text)
        if actual != expected:
            failed.append(row)
            print(row, ascii(result.text), flush=True)  # Synthetic diagnostics only, never written to the record.
        _, reply = apply_command(actual, get_preset("cataract"))
        if reply:
            speak(reply, folder / "confirmation.wav")  # Exercise safe confirmation generation, no image text.
    metrics = {"asr_cer": edits / characters, "command_accuracy_reference": 1.0,
               "command_accuracy_asr": 1 - len(failed) / len(CASES), "failed_rows": failed,
               "asr_median_seconds": median(durations),
               "asr_p90_seconds": quantiles(durations, n=10, method="inclusive")[8]}
    relative = script.relative_to(REPO_ROOT).as_posix()  # Public code manifest contains synthetic cases only.
    blob = subprocess.check_output(["git", "rev-parse", f"HEAD:{relative}"], cwd=REPO_ROOT, text=True).strip()
    record = write_record({
        "id": make_record_id("B", "magnifier-commands"), "part": "B", "tier": "E1", "git_commit": revision,
        "machine": f"{platform.platform()}, i7-11370H CPU, no GPU",
        "environment": f"conda findsee Python {platform.python_version()}, faster-whisper {version('faster-whisper')}, "
                       f"ctranslate2 {version('ctranslate2')}, Microsoft Hanhan Desktop zh-TW rate -2",
        "dataset": {"manifest": relative, "manifest_sha256": file_sha256(script), "manifest_git_blob": blob,
                    "audio_digest_sequence_sha256": digest.hexdigest(), "session_count": 1,
                    "synthetic": True, "split": "dev", "n": len(CASES)},
        "config": {"model": DEFAULT_MODEL.name, "weights_sha256": file_sha256(DEFAULT_MODEL / "model.bin"),
                   "language": "zh", "compute": "int8", "magnifier": True},
        "metrics": metrics, "runs": 1, "command": f"python {relative}",
        "limitations": "Single synthetic voice, no elder speech or noise. Exact action and value including two "
                       "rejections. ASR timing includes first model load. No UI, image, OCR or playback scoring.",
    })
    print(record.name, json.dumps(metrics))


if __name__ == "__main__":
    main()

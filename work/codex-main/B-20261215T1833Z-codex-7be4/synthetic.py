"""Render one isolated synthetic dev session using the application's offline Mandarin voice."""

import csv  # Match the private evaluator schema exactly.

from eval.records import file_sha256  # Bind each row to the generated WAV bytes.
from findsee.config import TARGET_ITEMS, get_private_data_dir  # Use the selected private root.
from findsee.voice.tts import speak  # Same Windows SAPI rate and voice selection as the answers.

# Four fixed question forms per target, plus one unknown and one ambiguous request.
forms = ("\u6211\u7684{}\u5728\u54ea\u88e1", "\u8acb\u5e6b\u6211\u627e{}",
         "\u4f60\u6709\u770b\u5230\u6211\u7684{}\u55ce", "\u6211\u627e\u4e0d\u5230{}")
questions = [(form.format(item), item) for form in forms for item in TARGET_ITEMS]
questions.extend([("\u6211\u7684\u96e8\u5098\u5728\u54ea\u88e1", ""),
                  ("\u624b\u6a5f\u548c\u9322\u5305\u5728\u54ea\u88e1", "")])

# Never replace an earlier session, including a partial synthesis run.
folder = get_private_data_dir() / "sapi01"
folder.mkdir(parents=True, exist_ok=False)
with (folder / "dev.csv").open("x", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream)  # Keep transcripts and audio together outside git.
    writer.writerow(("file", "session", "split", "sha256", "reference", "expected_item"))
    for index, (reference, expected) in enumerate(questions, 1):
        audio = speak(reference, folder / f"q{index:02}.wav")  # Neutral, stable file numbering.
        writer.writerow((f"sapi01/{audio.name}", "sapi01", "dev", file_sha256(audio), reference, expected))

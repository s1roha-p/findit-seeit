"""The web app's ``--mode1-rescue`` option reaches the detector (user decision 2026-12-12: on by default).

No model is loaded: ``Detector`` is replaced by a Mock (as in ``test_upload_modes.py``) and
``Detector(rescue=True)`` is checked separately with a fake CLIP classifier.
"""

from pathlib import Path  # tmp_path type.
from unittest.mock import Mock  # Detector stand-in.

import gradio as gr  # Block launches.
import numpy as np  # Fake model output arrays.
import pytest  # Fixtures and parametrization.
from types import SimpleNamespace  # Fake ultralytics result objects.

import findsee.app.main as app_main  # CLI under test.
from findsee.mode1 import detect  # Detector, ClipRescue and the CLIP loader seam.


@pytest.fixture
def detector(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mock:
    """Isolate runtime storage, forbid launches and intercept the detector constructor."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))  # Never touch real sightings.
    monkeypatch.setattr(gr.Blocks, "launch", pytest.fail)  # --no-launch must not start a server.
    factory = Mock()  # Records constructor keyword arguments.
    monkeypatch.setattr(detect, "Detector", factory)
    return factory


def test_voice_preserves_detector(detector: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    """The main CLI mounts the real speech backend with the configured detector, without inference."""
    from findsee.voice.backend import VoiceBackend  # Real type, no model import at construction.

    builder = Mock()  # Inspect the controller passed to the UI without opening a browser.
    monkeypatch.setattr(app_main, "build_app", builder)
    assert app_main.main(["--voice", "--no-launch"]) == 0
    backend = builder.call_args.kwargs["controller"].backend
    assert isinstance(backend, VoiceBackend)
    assert backend._detector is detector.return_value  # Reuse the detector already checked at startup.
    assert backend.vision_model is None


@pytest.mark.parametrize("options", [["--mode1", "demo"], ["--share"], ["--host", "0.0.0.0"]])
def test_voice_is_local_only(detector: Mock, options: list[str]) -> None:
    """Refuse incompatible speech options before any detector download or database access."""
    with pytest.raises(SystemExit) as error:
        app_main.main(["--voice", "--no-launch", *options])
    assert error.value.code == 2
    detector.assert_not_called()


@pytest.mark.parametrize("argv, expected", [([], True), (["--mode1-rescue", "on"], True),
                                            (["--mode1-rescue", "off"], False)])
def test_rescue_option_reaches_detector(detector: Mock, capsys, argv: list[str], expected: bool) -> None:
    """Default and explicit values are passed as Detector(rescue=...) and printed as the effective option."""
    assert app_main.main(["--no-launch", *argv]) == 0
    kwargs = detector.call_args.kwargs  # Keyword arguments of the single construction.
    assert kwargs["rescue"] is expected and kwargs["download_weights"] is True
    assert f"Mode 1 CLIP rescue {'on' if expected else 'off'}" in capsys.readouterr().out


@pytest.mark.parametrize("argv, fused", [
    ([], True), (["--mode1-ranking", "standard"], False),
    (["--mode1-rescue", "off"], False), (["--mode1-ranking", "fused"], True),
])
def test_local_ranking_default_and_overrides(detector: Mock, capsys, argv: list[str], fused: bool) -> None:
    """Keep the temporary Small Fused default reversible and preserve detector-only commands."""
    assert app_main.main(["--no-launch", *argv]) == 0
    options = detector.call_args.kwargs
    assert options["medium"] is False and options["fused"] is fused
    assert f"Mode 1 ranking {'fused' if fused else 'standard'}" in capsys.readouterr().out


def test_detector_rescue_true_builds_clip_rescue(monkeypatch: pytest.MonkeyPatch) -> None:
    """rescue=True builds a ClipRescue over the detector's items; False and None leave it off."""
    monkeypatch.setattr(detect, "_clip_classifier", lambda prompts: (lambda crop: np.ones(len(prompts)) / len(prompts)))
    model = Mock()  # Injected model: no weights read.
    model.predict.return_value = [SimpleNamespace(boxes=SimpleNamespace(
        xyxy=np.zeros((0, 4)), conf=np.zeros(0), cls=np.zeros(0)))]
    built = detect.Detector(model=model, rescue=True)
    # Standalone and evaluation callers must continue to opt in explicitly.
    assert not built.fused and not detect.Detector(model=model).fused
    assert isinstance(built.rescue, detect.ClipRescue) and built.rescue.items == built.items
    assert detect.Detector(model=model, rescue=False).rescue is None
    assert detect.Detector(model=model).rescue is None


@pytest.mark.parametrize("argv, synonyms", [
    ([], True), (["--mode1-prompts", "synonyms"], True), (["--mode1-prompts", "single"], False),
    (["--mode1-rescue", "off"], False), (["--mode1-ranking", "standard"], False),
])
def test_prompt_option_reaches_detector(detector: Mock, capsys, argv: list[str], synonyms: bool) -> None:
    """Synonyms are the fused default, single prompts remain available, and standard ranking never uses them."""
    assert app_main.main(["--no-launch", *argv]) == 0
    assert detector.call_args.kwargs["synonyms"] is synonyms
    assert f"Mode 1 prompts {'synonyms' if synonyms else 'single'}" in capsys.readouterr().out


def test_synonym_prompts_require_fused_ranking(detector: Mock) -> None:
    """Standard ranking has no synonym prompts: an explicit conflict is a usage error before any loading."""
    with pytest.raises(SystemExit):
        app_main.main(["--no-launch", "--mode1-ranking", "standard", "--mode1-prompts", "synonyms"])
    detector.assert_not_called()

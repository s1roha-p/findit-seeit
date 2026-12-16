"""Synthetic tests for the Mode 1 detector's CPU / CUDA / auto device selection.

No real model, weights or GPU: YOLO-World is a ``Mock``, the CUDA availability probe is injected or
monkeypatched, and the CLIP classifier test uses a fake ``clip`` module with real CPU torch tensors (the CUDA
transfer is recorded by patching ``torch.Tensor.to``, so the CPU-only torch build here can run it).
"""

from __future__ import annotations

import sys
import types
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from findsee.mode1 import detect


def _model() -> Mock:
    """YOLO-World stand-in: every predict call returns one result without boxes."""
    model = Mock()  # Records to(), set_classes() and predict() calls with their arguments.
    boxes = Mock()  # Like Results.boxes: xyxy (n, 4), conf (n,), cls (n,) tensors; here n = 0.
    boxes.xyxy.tolist.return_value = []
    boxes.conf.tolist.return_value = []
    boxes.cls.tolist.return_value = []
    model.predict.return_value = [SimpleNamespace(boxes=boxes)]  # One image in, one result out.
    return model


def _usable() -> None:
    """Probe stand-in: CUDA works."""
    return None


def _broken() -> str:
    """Probe stand-in: CUDA does not work, with an ASCII reason like the real probe's."""
    return "torch 2.15.0+cpu is a CPU-only build"


# ---------------------------------------------------------------------------------------------------------
# resolve_device
# ---------------------------------------------------------------------------------------------------------

def test_cpu_never_probes():
    """The default path must not import torch or touch a GPU."""
    probe = Mock(side_effect=AssertionError("probe must not run for cpu"))
    assert detect.resolve_device("cpu", probe=probe) == ("cpu", None)


def test_auto_prefers_cuda_and_falls_back_with_reason():
    """auto -> cuda when usable; otherwise cpu plus the reason."""
    assert detect.resolve_device("auto", probe=_usable) == ("cuda", None)
    assert detect.resolve_device("auto", probe=_broken) == ("cpu", _broken())


def test_explicit_cuda_fails_cleanly():
    """An explicit GPU request never silently runs on the CPU; the error is ASCII and actionable."""
    assert detect.resolve_device("cuda", probe=_usable) == ("cuda", None)
    with pytest.raises(detect.CudaUnavailableError) as info:
        detect.resolve_device("cuda", probe=_broken)
    message = str(info.value)
    assert isinstance(info.value, RuntimeError)  # callers may catch RuntimeError
    assert message.isascii()
    assert "CPU-only build" in message and "torchvision" in message and "auto or cpu" in message


@pytest.mark.parametrize("bad", ["gpu", "CUDA", "", None, True, "cuda:1"])
def test_unknown_device_is_a_value_error(bad):
    """Only the three documented names are accepted (no silent mapping of other spellings)."""
    with pytest.raises(ValueError):
        detect.resolve_device(bad, probe=_usable)


def test_real_probe_reports_this_cpu_build():
    """On the CPU-only torch of the project env the real probe returns a reason, and never raises."""
    torch = pytest.importorskip("torch")
    pytest.importorskip("torchvision")
    if getattr(torch.version, "cuda", None) is not None:
        pytest.skip("CUDA build of torch installed; the probe result depends on the machine")
    reason = detect._cuda_problem()
    assert reason is not None and reason.isascii() and "CPU-only" in reason


# ---------------------------------------------------------------------------------------------------------
# Detector
# ---------------------------------------------------------------------------------------------------------

def test_detector_default_stays_on_cpu(monkeypatch):
    """Old callers (evaluations, camera CLI) keep the exact CPU behaviour: no probe, no model.to()."""
    monkeypatch.setattr(detect, "_cuda_problem", Mock(side_effect=AssertionError("no probe for cpu")))
    model = _model()
    detector = detect.Detector(model=model)
    assert (detector.device, detector.requested_device, detector.device_reason) == ("cpu", "cpu", None)
    model.to.assert_not_called()
    detector.detect(np.zeros((32, 32, 3), dtype=np.uint8))
    kwargs = model.predict.call_args.kwargs
    assert kwargs["device"] == "cpu" and "half" not in kwargs


def test_detector_cuda_moves_model_before_text_prompts(monkeypatch):
    """The model is on the GPU before set_classes (text encoder), and every predict targets the GPU."""
    monkeypatch.setattr(detect, "_cuda_problem", _usable)
    model = _model()
    order = []  # Call order of the two set-up steps.
    model.to.side_effect = lambda device: order.append(("to", device))
    model.set_classes.side_effect = lambda prompts: order.append(("set_classes", len(prompts)))
    detector = detect.Detector(model=model, device="cuda")
    assert detector.device == "cuda" and detector.device_reason is None
    assert order == [("to", "cuda:0"), ("set_classes", 7)]
    detector.detect(np.zeros((32, 32, 3), dtype=np.uint8), detailed=True)  # 640 px and 960 px passes
    devices = {call.kwargs["device"] for call in model.predict.call_args_list}
    assert devices == {"cuda:0"}
    assert all("half" not in call.kwargs for call in model.predict.call_args_list)


def test_detector_cuda_failure_happens_before_any_weight_load(monkeypatch):
    """With device="cuda" on a CPU-only install nothing is loaded or downloaded."""
    monkeypatch.setattr(detect, "_cuda_problem", _broken)
    monkeypatch.setattr(detect, "_load_world", Mock(side_effect=AssertionError("must not load weights")))
    with pytest.raises(detect.CudaUnavailableError):
        detect.Detector(device="cuda", download_weights=True)


def test_detector_auto_falls_back_and_keeps_the_reason(monkeypatch):
    """auto on a CPU-only install runs on the CPU and keeps the reason for the caller to report."""
    monkeypatch.setattr(detect, "_cuda_problem", _broken)
    model = _model()
    detector = detect.Detector(model=model, device="auto")
    assert (detector.device, detector.requested_device, detector.device_reason) == ("cpu", "auto", _broken())
    model.to.assert_not_called()


def test_detector_rejects_unknown_device():
    """Typos are configuration errors, raised before the model is touched."""
    model = _model()
    with pytest.raises(ValueError):
        detect.Detector(model=model, device="gpu")
    model.set_classes.assert_not_called()


def test_rescue_true_builds_clip_on_the_detector_device(monkeypatch):
    """rescue=True passes the resolved device (not "auto") to the CLIP classifier."""
    probe = Mock(return_value=None)  # CUDA usable.
    monkeypatch.setattr(detect, "_cuda_problem", probe)
    built = []  # (n_prompts, device) per classifier build.
    monkeypatch.setattr(detect, "_clip_classifier",
                        lambda prompts, device="cpu": built.append((len(prompts), device)) or (lambda crop: None))
    detector = detect.Detector(model=_model(), rescue=True, fused=True, device="auto")
    assert detector.device == "cuda" and detector.rescue.device == "cuda"
    assert built == [(7, "cuda")]  # 7 target items, CLIP on the GPU


def test_injected_classifiers_are_not_probed(monkeypatch):
    """A custom classify function (tests, offline tools) keeps its own device and triggers no probe."""
    monkeypatch.setattr(detect, "_cuda_problem", Mock(side_effect=AssertionError("no probe")))
    rescue = detect.ClipRescue(("cup",), classify=lambda crop: np.array([1.0]), device="cuda")
    verifier = detect.ClipVerifier(("cup",), classify=lambda crop: np.array([1.0]), device="cuda")
    assert rescue.device is None and verifier.device is None


# ---------------------------------------------------------------------------------------------------------
# CLIP classifier device and precision
# ---------------------------------------------------------------------------------------------------------

class _FakeClipModel:
    """CLIP stand-in recording precision changes and the inputs it receives (real CPU tensors)."""

    def __init__(self, torch):
        """Start in FP16, like ``clip.load`` on CUDA."""
        self.torch = torch
        self.calls = []  # ("float"|"eval"|"text"|"image", detail)

    def float(self):
        """Record the FP32 cast."""
        self.calls.append(("float", None))
        return self

    def eval(self):
        """Record inference mode."""
        self.calls.append(("eval", None))
        return self

    def encode_text(self, tokens):
        """One deterministic, non-zero 4-d feature per prompt (prompt 0 points along axis 0)."""
        self.calls.append(("text", tuple(tokens.shape)))
        # +0.1 keeps every row non-zero (eye(7, 4) has zero rows 4-6, whose unit-normalisation would be NaN).
        return self.torch.eye(tokens.shape[0], 4) + 0.1

    def encode_image(self, images):
        """Every crop looks like prompt 0."""
        self.calls.append(("image", tuple(images.shape)))
        feature = self.torch.zeros(images.shape[0], 4)
        feature[:, 0] = 1.0
        return feature


@pytest.mark.parametrize("device, target", [("cpu", "cpu"), ("cuda", "cuda:0")])
def test_clip_classifier_uses_fp32_and_the_device(monkeypatch, tmp_path, device, target):
    """Model cast to FP32 on every device; tokens and image batches are sent to the chosen device."""
    torch = pytest.importorskip("torch")
    weights = tmp_path / "clip" / "ViT-B-32.pt"
    weights.parent.mkdir()
    weights.write_bytes(b"synthetic")  # Only its presence is checked; the fake loader never reads it.
    monkeypatch.setattr(detect, "MODELS_DIR", tmp_path)
    model = _FakeClipModel(torch)
    loads = []  # (path name, device) per clip.load call.

    def load(path, device):
        """Fake clip.load: record the device, return the model and a fixed-size preprocess."""
        loads.append((path.rsplit("ViT", 1)[-1], device))
        return model, lambda image: torch.zeros(3, 8, 8)

    fake_clip = types.SimpleNamespace(load=load, tokenize=lambda texts: torch.zeros(len(texts), 77,
                                                                                     dtype=torch.long))
    monkeypatch.setitem(sys.modules, "clip", fake_clip)
    moved = []  # Devices passed to Tensor.to (tokens, then each image batch).
    real_to = torch.Tensor.to

    def record_to(tensor, *args, **kwargs):
        """Record the requested device; stay on the CPU (this torch build has no CUDA)."""
        moved.append(args[0] if args else kwargs.get("device"))
        return tensor if target != "cpu" else real_to(tensor, *args, **kwargs)

    monkeypatch.setattr(torch.Tensor, "to", record_to)
    classify = detect._clip_classifier(["cup", "wallet"], device)
    probs = classify(np.zeros((10, 10, 3), dtype=np.uint8))
    batch = classify([np.zeros((10, 10, 3), dtype=np.uint8)] * 2, detailed=True)
    assert loads == [("-B-32.pt", target)]
    assert model.calls[:2] == [("float", None), ("eval", None)]
    assert moved == [target, target, target]  # tokens, single crop, batch
    assert isinstance(probs, np.ndarray) and probs.shape == (2,) and probs.argmax() == 0
    assert batch.shape == (2, 7) and np.allclose(batch.sum(axis=1), 1.0)  # 2 items + 5 distractors

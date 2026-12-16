"""Offline device-selection tests using synthetic frames and stub Paddle modules."""

import logging  # Exercise the standard logging path without redirecting process streams.
import sys  # Replace both optional imports before any recognition request.
from types import SimpleNamespace  # Minimal Paddle CUDA and prediction APIs.

import numpy as np  # Synthetic BGR input only.
import pytest  # Per-test cache isolation and error assertions.

from eval import ocr

# Minimum valid uint8 BGR frame; no real images or model weights are required.
FRAME = np.zeros((8, 8, 3), dtype=np.uint8)


@pytest.fixture
def engines(monkeypatch):
    """Record constructor choices with one simulated CUDA device and a fresh cache."""
    devices = []
    cuda = SimpleNamespace(device_count=lambda: 1)
    paddle = SimpleNamespace(is_compiled_with_cuda=lambda: True, device=SimpleNamespace(cuda=cuda))

    def create(*, device, **kwargs):
        """Emit startup diagnostics and echo the selected engine through a fake prediction."""
        devices.append(device)
        channel = logging.getLogger("paddlex")
        channel.info("Model files already exist. Using cached files. /private/cache")
        channel.warning("keep this warning")
        return SimpleNamespace(predict=lambda image: [{"rec_texts": ["private-text-" + device]}])

    # Never import installed Paddle packages or reuse an engine from another test.
    monkeypatch.setattr(ocr, "_OCR_INSTANCES", {})
    monkeypatch.setitem(sys.modules, "paddle", paddle)
    monkeypatch.setitem(sys.modules, "paddleocr", SimpleNamespace(PaddleOCR=create))
    return devices


def test_device_cache_and_logging(engines, caplog):
    """Share an auto GPU with explicit CUDA while keeping CPU and other languages separate."""
    caplog.set_level(logging.INFO)
    assert ocr.read_text(FRAME) == "private-text-cpu"
    for policy in ("auto", "auto", "cuda"):
        assert ocr.read_text(FRAME, device=policy) == "private-text-gpu:0"
    assert ocr.read_text(FRAME, lang="en", device="cuda") == "private-text-gpu:0"
    assert engines == ["cpu", "gpu:0", "gpu:0"]
    # Only the cold start logs a policy; sensitive payloads and routine paths stay out.
    assert caplog.text.count("requested=auto effective=gpu:0") == 1
    assert "keep this warning" in caplog.text
    assert "/private" not in caplog.text and "private-text" not in caplog.text
    assert ocr._keep_paddlex_record not in logging.getLogger("paddlex").filters


@pytest.mark.parametrize("condition", ["cpu-build", "no-device", "driver-failure"])
def test_cuda_unavailable(engines, condition, caplog):
    """Only auto downgrades on unavailable CUDA, without logging system exception details."""
    caplog.set_level(logging.INFO)
    paddle = sys.modules["paddle"]

    def broken_driver():
        """Simulate a driver diagnostic containing a private filesystem path."""
        raise RuntimeError("/private/driver")

    # Exercise compilation, visibility and runtime checks independently.
    paddle.is_compiled_with_cuda = lambda: condition != "cpu-build"
    paddle.device.cuda.device_count = broken_driver if condition == "driver-failure" else lambda: 0
    assert ocr.read_text(FRAME, device="auto") == "private-text-cpu"
    assert "requested=auto effective=cpu" in caplog.text and "/private" not in caplog.text
    with pytest.raises(RuntimeError, match="CUDA.*device='cpu'"):
        ocr.read_text(FRAME, device="cuda")
    assert engines == ["cpu"]


def test_legacy_constructor(engines):
    """Never claim CUDA for a legacy CPU constructor even with a successful device probe."""
    def legacy(*, lang, use_angle_cls):
        """Accept the historical signature without a device keyword."""
        return SimpleNamespace(ocr=lambda image, cls: [])

    sys.modules["paddleocr"].PaddleOCR = legacy
    assert ocr.read_text(FRAME, device="auto") == ""
    with pytest.raises(RuntimeError, match="CUDA"):
        ocr.read_text(FRAME, device="cuda")


def test_model_failure_is_not_a_device_fallback(engines):
    """Propagate unrelated setup failures and allow a clean retry after repair."""
    module = sys.modules["paddleocr"]
    original = module.PaddleOCR

    def broken_model(**kwargs):
        """Simulate a failure after the CUDA probe succeeded."""
        raise RuntimeError("model initialization failed")

    # A failed construction must leave no cache entry or lingering logging filter.
    module.PaddleOCR = broken_model
    with pytest.raises(RuntimeError, match="model initialization failed"):
        ocr.read_text(FRAME, device="auto")
    assert not ocr._OCR_INSTANCES
    assert ocr._keep_paddlex_record not in logging.getLogger("paddlex").filters
    module.PaddleOCR = original
    assert ocr.read_text(FRAME, device="auto") == "private-text-gpu:0"
    assert engines == ["gpu:0"]


def test_injected_backend_bypasses_paddle(monkeypatch):
    """Validate policy but leave execution entirely to the injected backend."""
    monkeypatch.setitem(sys.modules, "paddle", None)
    monkeypatch.setitem(sys.modules, "paddleocr", None)
    assert ocr.read_text(FRAME, device="cuda", backend=lambda image: "ok") == "ok"
    with pytest.raises(ValueError, match="device"):
        ocr.read_text(FRAME, device="gpu", backend=lambda image: "unused")

"""Mode 2 - smart magnifier (Part C): low-vision image pre-compensation for cataract and AMD.

Public interface (``work/claude-main/C-20261122T1606Z-claude-0984/LANES.md`` section 1):

- ``enhance(image, preset) -> np.ndarray``: BGR ``uint8`` (H, W, 3) in, BGR ``uint8`` of the same shape out.
- ``PRESETS``: the named draft presets (``"cataract"``, ``"amd"``).
- ``get_preset(name)``: preset lookup; unknown names raise ``KeyError``.
- ``make_custom(base, *, zoom=None, clahe_clip=None, sharpen_amount=None, display=None, name="custom")``: a new,
  unregistered preset for the demo's sliders (round 2, LANES.md section 2R).
- ``MEDICATION_DISCLAIMER``, ``MEDICATION_DISCLAIMER_ASCII``, ``format_ocr_output``: medication safety OCR disclaimer
  constants and formatter (round 3, ``work/gemini-main/C-20261129T1720Z-gemini-9a4e/LANES.md`` section 1.1).
- ``crop_box``, ``enhance_roi``: Mode 1 -> Mode 2 sighting-box ROI cropping and enhancement helpers
  (round 6, ``work/gemini-main/C-20261129T2327Z-gemini-e722/LANES.md`` section 1.1).

The live camera path is ``findsee.mode2.live`` (``FpsMeter``, ``draw_status``, ``fit_frame_size``, ``open_camera``,
``run_live``). It is deliberately NOT imported here, so importing this package never needs a camera, a display or a
GUI backend; import ``findsee.mode2.live`` explicitly where the live loop is wanted.

Importing this package imports ``numpy`` and ``cv2`` (through ``pipeline``); it performs no I/O.
"""

from __future__ import annotations

from findsee.mode2.pipeline import enhance  # the enhancement pipeline
from findsee.mode2.presets import PRESETS, get_preset, make_custom  # preset table, lookup, slider presets
from findsee.mode2.roi import crop_box, enhance_roi  # Mode 1 -> Mode 2 sighting-box ROI helpers
from findsee.mode2.safety import (  # medication safety disclaimer constants and OCR output formatter
    MEDICATION_DISCLAIMER,
    MEDICATION_DISCLAIMER_ASCII,
    format_ocr_output,
)

# Names exported by ``from findsee.mode2 import *``.
__all__ = [
    "MEDICATION_DISCLAIMER",
    "MEDICATION_DISCLAIMER_ASCII",
    "PRESETS",
    "crop_box",
    "enhance",
    "enhance_roi",
    "format_ocr_output",
    "get_preset",
    "make_custom",
]

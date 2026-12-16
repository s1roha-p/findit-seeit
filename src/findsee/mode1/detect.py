"""Convert YOLO-World open-vocabulary predictions to FindSee detections."""

from collections.abc import Callable, Sequence  # Callable: injected CLIP classifier type.
import logging
import math
import os

import numpy as np

from findsee.config import CACHE_DIR, DEFAULT_DETECTION_SCORE_THRESHOLD, MODELS_DIR, TARGET_ITEMS
from findsee.mode2.pipeline import _validate_image
from findsee.types import Detection

# Package code reports the effective device through logging (CLAUDE.md 5.9); the CLI decides what to print.
_LOGGER = logging.getLogger(__name__)

# Accepted ``Detector(device=...)`` values: "cpu" (default, the evaluated baseline), "cuda" (must work or fail
# loudly) and "auto" (CUDA when the installed torch and torchvision can really use it, otherwise CPU).
DEVICE_CHOICES: tuple[str, ...] = ("cpu", "cuda", "auto")

# Resolved device name -> the torch / Ultralytics device string. "cuda:0" is the first visible GPU (honours
# CUDA_VISIBLE_DEVICES); Ultralytics strips "cuda:" and selects GPU index 0, torch and CLIP take it as is.
_TORCH_DEVICE: dict[str, str] = {"cpu": "cpu", "cuda": "cuda:0"}


class CudaUnavailableError(RuntimeError):
    """``Detector(device="cuda")`` was requested but this Python environment cannot run Mode 1 on CUDA.

    Raised before any weight is loaded or downloaded, so an explicit GPU request never silently runs on the
    CPU (CLAUDE.md 5.8: report requested and effective options). The message is ASCII, names the reason and the
    fix, and contains no file paths.
    """


def _cuda_problem() -> str | None:
    """Return ``None`` when CUDA inference can run here, otherwise a short ASCII reason (no paths).

    Checks, cheapest first: torch and torchvision import; both are CUDA builds (a ``+cpu`` wheel of either
    one cannot run the detector's NMS on the GPU); torch sees a device; and one tiny ``torchvision.ops.nms``
    call on that device succeeds, which also catches a GPU architecture the installed build has no kernels
    for. The smoke test allocates two tiny tensors on GPU 0 and is reached only after the build checks pass.
    """
    try:
        import torch
        import torchvision
    except ImportError as exc:  # Partial installs: report the class only, the message can hold paths.
        return f"torch/torchvision cannot be imported ({type(exc).__name__})"
    if getattr(torch.version, "cuda", None) is None:
        return f"torch {torch.__version__} is a CPU-only build"
    # torchvision.version.cuda is None for CPU wheels; an unknown layout (attribute missing) is left to the
    # smoke test below instead of being guessed.
    tv_version = getattr(torchvision, "version", None)
    if tv_version is not None and hasattr(tv_version, "cuda") and tv_version.cuda is None:
        return f"torchvision {torchvision.__version__} is a CPU-only build"
    if not torch.cuda.is_available():
        return "torch sees no CUDA device (check the NVIDIA driver and CUDA_VISIBLE_DEVICES)"
    try:
        box = torch.tensor([[0.0, 0.0, 1.0, 1.0]], device=_TORCH_DEVICE["cuda"])  # (1, 4) xyxy float32.
        torchvision.ops.nms(box, torch.ones(1, device=_TORCH_DEVICE["cuda"]), 0.5)  # The kernel YOLO needs.
    except (RuntimeError, NotImplementedError) as exc:  # e.g. "no kernel image", missing CUDA op.
        return f"torchvision CUDA operators failed ({type(exc).__name__})"
    return None


def resolve_device(requested: str, *, probe: Callable[[], str | None] | None = None) -> tuple[str, str | None]:
    """Turn a requested Mode 1 device into the effective one.

    Args:
        requested: one of ``DEVICE_CHOICES``.
        probe: injected ``() -> reason or None`` for tests; ``None`` uses the real torch/torchvision check.
            Not called for ``"cpu"``, so the CPU path never imports torch here.

    Returns:
        ``(device, reason)``: device is ``"cpu"`` or ``"cuda"``; reason is the ASCII cause when ``"auto"``
        fell back to the CPU, else ``None``.

    Raises:
        ValueError: ``requested`` is not one of ``DEVICE_CHOICES``.
        CudaUnavailableError: ``requested == "cuda"`` and the probe found a problem.
    """
    if not isinstance(requested, str) or requested not in DEVICE_CHOICES:
        raise ValueError(f"device must be one of {', '.join(DEVICE_CHOICES)}")
    if requested == "cpu":
        return "cpu", None
    problem = (probe or _cuda_problem)()  # None = CUDA usable.
    if problem is None:
        return "cuda", None
    if requested == "cuda":
        raise CudaUnavailableError(
            f"Mode 1 device=cuda requested but unavailable: {problem}. Install matching CUDA builds of torch "
            "and torchvision in this environment, or use device auto or cpu."
        )
    return "cpu", problem  # "auto": fall back, and say why.

# Map shared zh-TW labels to English prompts while keeping model class indices stable.
_PROMPTS = dict(zip(TARGET_ITEMS, (
    "reading glasses", "prescription medicine bag", "remote control",
    "keys", "wallet", "cell phone", "cup",
), strict=True))


# Opt-in prompt ensembles for the fused proposal prompts (Detector(synonyms=True)): YOLO-World's text feature for
# an item becomes the renormalised mean of its synonyms' CLIP text embeddings, a standard zero-shot prompt-
# ensembling technique. Computed once at start-up, so inference cost is unchanged. E0 only (change log
# 2026-12-13_16-10): upright web AP50 0.8869 -> 0.9038 and 1 -> 0 false hits at 0.30, but the mean over
# four rotations fell 0.6482 -> 0.6142. Off in Detector itself (evaluations, camera CLI); the web app turns it
# on with fused ranking (user decision 2026-12-13, temporary until the B-01 team photos).
PROMPT_SYNONYMS: dict[str, tuple[str, ...]] = {
    "glasses": ("glasses", "eyeglasses"),
    "medicine bag": ("medicine bag", "pill pouch"),
    "remote control": ("remote control", "television remote"),
    "key": ("key", "keys"),
    "wallet": ("wallet", "billfold"),
    "smartphone": ("smartphone", "cell phone"),
    "cup": ("cup", "mug"),
}


def _load_world(*, download: bool = False, medium: bool = False):
    """Load the local detector only when requested, before opening the camera.

    Args:
        medium: choose the larger verified YOLO-World checkpoint for this process.
        download: fetch missing weight files first (verified; see ``findsee.mode1.weights``). A failed or
            mismatched download is reported as ``FileNotFoundError`` naming the file, like a missing one.
    """
    from findsee.mode1 import weights as weight_files

    # Resolve just the selected model and its shared local text encoder.
    selected = weight_files.MEDIUM_WORLD if medium else weight_files.WEIGHT_FILES[0]
    weights = MODELS_DIR / selected.relative
    clip_weights = MODELS_DIR / "clip" / "ViT-B-32.pt"
    if download:
        try:
            for weight in (selected, weight_files.WEIGHT_FILES[1]):
                if not (MODELS_DIR / weight.relative).is_file():
                    weight_files.download(weight, MODELS_DIR)
        except (OSError, ValueError) as exc:  # URLError and FileExistsError are OSErrors.
            raise FileNotFoundError(
                f"Mode 1 requires local weights at {MODELS_DIR / weight.relative}; automatic download failed: {exc}"
            ) from exc
    for path in (weights, clip_weights):
        if not path.is_file():
            raise FileNotFoundError(f"Mode 1 requires local weights at {path}")

    # Keep framework caches inside the project and disable dependency auto-install.
    os.environ.setdefault("YOLO_CONFIG_DIR", str(CACHE_DIR / "ultralytics"))
    os.environ.setdefault("YOLO_AUTOINSTALL", "False")
    os.environ.setdefault("YOLO_OFFLINE", "True")
    from ultralytics import YOLOWorld, settings

    # Ultralytics looks for its text encoder in weights_dir/clip.
    settings.update({"weights_dir": str(MODELS_DIR)})
    return YOLOWorld(str(weights))


# Minimum CLIP probability (in [0, 1], softmax over this detector's item prompts) needed to overrule the
# detector's label. Chosen on the nine public web reference photos only (E0, change log 2026-12-12_15-26):
# it relabelled two remotes the detector called "phone" (CLIP 1.00, 0.94) and left a tiny distant phone alone
# (CLIP said glasses at 0.78). Off by default until B-01 dev photos decide.
CLIP_RELABEL_MIN_PROB: float = 0.9


def _clip_classifier(prompts: Sequence[str], device: str = "cpu") -> Callable[[np.ndarray], np.ndarray]:
    """Build a CLIP ViT-B/32 zero-shot classifier over ``prompts`` from the local weights only.

    Args:
        prompts: English prompt per item, in the detector's item order.
        device: resolved ``"cpu"`` or ``"cuda"`` (see ``resolve_device``). The model, the text tokens and the
            image batches all live there. On CUDA, ``clip.load`` keeps the weights in FP16; they are cast back
            to FP32 so the probabilities match the CPU runs the 0.9 thresholds were chosen on.

    Returns:
        ``classify(crop_bgr) -> probabilities`` mapping one uint8 BGR crop (h, w, 3) to a float array of
        shape ``(len(prompts),)`` that sums to 1.

    Raises:
        FileNotFoundError: ``models/clip/ViT-B-32.pt`` is missing (nothing is downloaded).
    """
    weights = MODELS_DIR / "clip" / "ViT-B-32.pt"
    if not weights.is_file():
        raise FileNotFoundError(f"CLIP re-check requires local weights at {weights}")
    # Heavy imports only when the optional re-check is requested.
    import clip
    import cv2
    from PIL import Image
    import torch

    # Pass the checked file itself, not the registry name, so a damaged cache can never trigger a download
    # (Codex review C-A3 #5); clip.load reads a path directly.
    target = _TORCH_DEVICE[device]  # "cpu" or "cuda:0"; KeyError would mean an unresolved request.
    model, preprocess = clip.load(str(weights), device=target)
    # clip.load returns FP32 on the CPU but FP16 on CUDA. FP32 everywhere keeps scores comparable with the
    # CPU evaluations (ViT-B/32 is about 600 MB in FP32, well within a 6 GB laptop GPU) and avoids FP16
    # softmax saturation at CLIP's logit scale of 100.
    model = model.float().eval()
    # Extra alternatives let the optional detailed check reject a non-target crop.
    # The ordinary classifier still normalizes only over the original prompts.
    distractors = ["keychain charm", "notebook", "laptop computer", "empty desk", "decorative pendant"]
    # int64 token ids (n_prompts, 77), on the model's device.
    tokens = clip.tokenize([f"a photo of a {prompt}" for prompt in [*prompts, *distractors]]).to(target)
    with torch.no_grad():
        text = model.encode_text(tokens).float()
        text /= text.norm(dim=-1, keepdim=True)  # (n_items, 512) unit vectors, kept on the device.

    def classify(crop_bgr: np.ndarray | list[np.ndarray], *, detailed: bool = False) -> np.ndarray:
        """Encode a single crop or a bounded group of differently sized BGR crops."""
        batch = isinstance(crop_bgr, list)
        crops = crop_bgr if batch else [crop_bgr]
        # Preprocess separately to the encoder's fixed input size before stacking.
        tensors = [preprocess(Image.fromarray(cv2.cvtColor(c, cv2.COLOR_BGR2RGB))) for c in crops]
        with torch.no_grad():
            # (n_crops, 3, 224, 224) float32, preprocessed on the CPU and moved in one transfer.
            images = torch.stack(tensors).to(target)
            feature = model.encode_image(images).float()
            feature /= feature.norm(dim=-1, keepdim=True)  # One unit vector per crop.
            # CLIP's logit scale of 100 turns cosine similarities into a sharp softmax.
            choices = text if detailed else text[:len(prompts)]
            # Back to host memory for NumPy: (n_crops, n_choices) float32 rows summing to 1.
            probabilities = (100.0 * feature @ choices.T).softmax(dim=-1).cpu().numpy()
            return probabilities if batch else probabilities[0]

    return classify


class ClipVerifier:
    """Optionally overrule a detector label when CLIP confidently names a different item for the box crop."""

    def __init__(self, items: Sequence[str], *, classify: Callable[[np.ndarray], np.ndarray] | None = None,
                 min_prob: float = CLIP_RELABEL_MIN_PROB, device: str = "cpu") -> None:
        """Prepare one classifier for ``items`` (canonical labels in detector order).

        Args:
            items: labels in the same order as the probabilities returned by ``classify``.
            classify: injected ``crop_bgr -> probabilities`` for tests; ``None`` loads local CLIP.
            min_prob: probability in (0, 1] CLIP's top item needs to replace a different detector label.
            device: ``"cpu"`` (default), ``"cuda"`` or ``"auto"`` for the local CLIP model, resolved by
                ``resolve_device``; ignored (and not probed) when ``classify`` is injected.
        """
        self.items = tuple(items)  # Label per probability index.
        if not 0 < min_prob <= 1:
            raise ValueError("min_prob must be in (0, 1]")
        self.min_prob = float(min_prob)
        # Effective CLIP device ("cpu"/"cuda"); None when a custom classifier decides for itself.
        self.device = resolve_device(device)[0] if classify is None else None
        self.classify = (_clip_classifier([_PROMPTS.get(i, i) for i in self.items], self.device)
                         if classify is None else classify)

    def relabel(self, image: np.ndarray, detections: Sequence[Detection]) -> list[Detection]:
        """Return detections with the same boxes and scores, relabelled where CLIP disagrees confidently."""
        result = []
        for det in detections:
            x1, y1, x2, y2 = det.box
            probs = np.asarray(self.classify(image[y1:y2, x1:x2]), dtype=float)  # (n_items,) probabilities.
            if probs.shape != (len(self.items),):
                raise ValueError("classifier returned the wrong number of probabilities")
            best = int(probs.argmax())  # CLIP's preferred item index.
            label = self.items[best]
            # Keep the detector's label unless CLIP names another item with high confidence.
            if label != det.label and probs[best] >= self.min_prob:
                det = Detection(label, det.score, det.box)
            result.append(det)
        return result


# "CLIP rescue" band (round A4 glasses probe): YOLO-World often draws the right box around an object it does not
# recognise, with a tiny score and a wrong label (glasses as "keys" at 0.031 while CLIP says reading glasses
# 1.000). Boxes scoring in [RESCUE_FLOOR, RESCUE_BELOW) are shown to CLIP; only a confident CLIP answer turns
# one into a detection. RESCUE_BELOW is the app's operating threshold, so the band is the same for the app and
# for the evaluation's threshold sweep. RESCUE_MAX_CANDIDATES bounds the CLIP work per frame (highest scores
# first); RESCUE_MIN_SIDE skips crops too small for CLIP's 224 px input to mean anything.
RESCUE_FLOOR: float = 0.02
RESCUE_BELOW: float = DEFAULT_DETECTION_SCORE_THRESHOLD
RESCUE_MAX_CANDIDATES: int = 30
RESCUE_MIN_SIDE: int = 8


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    """Intersection over union of two half-open (x1, y1, x2, y2) pixel boxes."""
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))  # Overlap width in pixels.
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))  # Overlap height in pixels.
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


class ClipRescue:
    """Turn low-score YOLO boxes into detections when CLIP confidently names one of the items in the crop.

    Off by default (``Detector(rescue=None)``); an experiment for the B-01 dev comparison and member demos.
    A rescued detection takes CLIP's label and CLIP's probability as its score (always >= ``min_prob``);
    a candidate CLIP does not confirm keeps its raw YOLO label and score.
    """

    def __init__(self, items: Sequence[str], *, classify: Callable[[np.ndarray], np.ndarray] | None = None,
                 min_prob: float = CLIP_RELABEL_MIN_PROB, floor: float = RESCUE_FLOOR,
                 below: float = RESCUE_BELOW, max_candidates: int = RESCUE_MAX_CANDIDATES,
                 fused: bool = False, device: str = "cpu") -> None:
        """Prepare one CLIP classifier for ``items`` (canonical labels in detector order).

        Args:
            items: labels in the same order as the probabilities returned by ``classify``.
            classify: injected ``crop_bgr -> probabilities`` for tests; ``None`` loads local CLIP.
            min_prob: CLIP probability in (0, 1] its top item needs for a rescue.
            floor: lowest YOLO score in (0, below) considered a candidate.
            below: candidates score strictly below this (the app's operating threshold).
            max_candidates: at most this many candidates (highest YOLO score first) per frame, >= 1.
            fused: use crop descriptions for joint ranking instead of the legacy rescue prompts.
            device: ``"cpu"`` (default), ``"cuda"`` or ``"auto"`` for the local CLIP model, resolved by
                ``resolve_device``; ignored (and not probed) when ``classify`` is injected.
        """
        if not 0 < min_prob <= 1:
            raise ValueError("min_prob must be in (0, 1]")
        if not 0 < floor < below <= 1:
            raise ValueError("need 0 < floor < below <= 1")
        if isinstance(max_candidates, bool) or not isinstance(max_candidates, int) or max_candidates < 1:
            raise ValueError("max_candidates must be a positive int")
        self.items = tuple(items)  # Label per probability index.
        self.min_prob, self.floor, self.below = float(min_prob), float(floor), float(below)
        self.max_candidates = max_candidates
        # Custom classifiers retain their one-argument interface in tests and offline tools.
        self._builtin = classify is None
        # CLIP sees a tight crop. The detector sees the whole scene and uses shorter names.
        descriptions = dict(zip(TARGET_ITEMS, (
            "glasses", "medicine bag", "television remote", "set of keys",
            "wallet", "smartphone", "cup",
        ), strict=True)) if fused else _PROMPTS
        # Effective CLIP device ("cpu"/"cuda"); None when a custom classifier decides for itself.
        self.device = resolve_device(device)[0] if classify is None else None
        self.classify = (_clip_classifier([descriptions.get(i, i) for i in self.items], self.device)
                         if classify is None else classify)

    @staticmethod
    def _square(image: np.ndarray, det: Detection) -> np.ndarray:
        """Pad a full object crop for the square CLIP input."""
        x1, y1, x2, y2 = det.box
        crop = image[y1:y2, x1:x2]
        # Preserve the ends of elongated objects through CLIP's square center crop.
        height, width = crop.shape[:2]
        side = max(height, width)
        # Bound the padding allocation for very wide or tall phone panoramas.
        if side > 1280:
            import cv2  # Resize only the verification crop, never the stored frame.

            width, height = max(1, width * 1280 // side), max(1, height * 1280 // side)
            crop = cv2.resize(crop, (width, height), interpolation=cv2.INTER_AREA)
            side = 1280
        square = np.full((side, side, 3), 114, dtype=np.uint8)
        top, left = (side - height) // 2, (side - width) // 2
        square[top:top + height, left:left + width] = crop
        return square

    def score_crops(self, image: np.ndarray, boxes: list[Detection]) -> Sequence[np.ndarray]:
        """Use one encoder call per scale while retaining single-crop test classifiers."""
        if not boxes:
            return []
        crops = [self._square(image, det) for det in boxes]
        if self._builtin:
            return self.classify(crops, detailed=True)
        return [self.classify(crop) for crop in crops]

    def check_crop(self, image: np.ndarray, det: Detection) -> str | None:
        """Return a confident target, an empty string for a distractor, or None if uncertain."""
        probs = self.score_crops(image, [det])[0]
        best = int(np.argmax(probs))
        if probs[best] < self.min_prob:
            return None
        return self.items[best] if best < len(self.items) else ""

    def rescue(self, image: np.ndarray, candidates: Sequence[Detection]) -> list[Detection]:
        """Return the candidates CLIP confirms (relabelled, score = CLIP probability) and the rest unchanged.

        Args:
            image: the uint8 BGR frame the boxes refer to.
            candidates: YOLO detections scoring in ``[floor, below)``.

        Returns:
            Same length and order as ``candidates``; confirmed entries replaced.
        """
        # Only the highest-scoring candidates are worth CLIP's time (about 15-50 ms each on CPU).
        order = sorted(range(len(candidates)), key=lambda i: candidates[i].score, reverse=True)
        chosen = set(order[: self.max_candidates])  # Indices CLIP will look at.
        result = []
        for index, det in enumerate(candidates):
            x1, y1, x2, y2 = det.box
            if index in chosen and min(x2 - x1, y2 - y1) >= RESCUE_MIN_SIDE:
                probs = np.asarray(self.classify(image[y1:y2, x1:x2]), dtype=float)  # (n_items,)
                if probs.shape != (len(self.items),):
                    raise ValueError("classifier returned the wrong number of probabilities")
                best = int(probs.argmax())  # CLIP's preferred item index.
                if probs[best] >= self.min_prob:
                    det = Detection(self.items[best], float(probs[best]), det.box)
            result.append(det)
        return result


class Detector:
    """Configure prompts once and run inference (CPU by default, optionally CUDA) on one BGR frame at a time."""

    def __init__(self, items: Sequence[str] = TARGET_ITEMS, *, model=None, verifier=None,
                 download_weights: bool = False, rescue: ClipRescue | bool | None = None,
                 medium: bool = False, fused: bool = False, synonyms: bool = False,
                 device: str = "cpu") -> None:
        """Use project prompts for known labels and literal text for custom items.

        Args:
            items: canonical labels to detect.
            model: injected YOLO-World-like model for tests; ``None`` loads the local weights.
            medium: load YOLOv8m-WorldV2 instead of the small checkpoint.
            fused: rank proposals by joint detector and CLIP support, including strong boxes.
            verifier: optional object with ``relabel(image, detections)``, e.g. ``ClipVerifier`` (off by default).
            download_weights: fetch missing weight files (SHA-256 verified, ``findsee.mode1.weights``) before
                loading; only the web app's startup asks for this. ``False`` keeps the offline rule: a
                missing file is a ``FileNotFoundError`` (camera CLI, evaluations, tests).
            rescue: optional ``ClipRescue`` for low-score boxes (off by default); ``True`` builds one with the
                local CLIP weights after the model (and any download) is ready, ``False``/``None`` means off.
            synonyms: fused ranking only; average each item's ``PROMPT_SYNONYMS`` text embeddings into its
                YOLO-World text feature (off by default; see ``PROMPT_SYNONYMS``).
            device: ``"cpu"`` (default; every recorded evaluation ran on the CPU), ``"cuda"`` or ``"auto"``.
                Resolved before any weight is loaded or downloaded: ``"auto"`` picks CUDA only when the
                installed torch and torchvision can run on the GPU, else the CPU (reason in
                ``self.device_reason``); ``"cuda"`` raises ``CudaUnavailableError`` instead of falling back.
                The same device serves YOLO-World's text encoder, its predictor and a ``rescue=True`` CLIP.

        Raises:
            ValueError: invalid items, option combination or device name.
            CudaUnavailableError: ``device="cuda"`` but CUDA cannot be used (see ``resolve_device``).
            FileNotFoundError: missing weights (and no successful download).
        """
        if synonyms and not fused:
            raise ValueError("prompt synonyms apply to fused ranking only")
        if isinstance(items, (str, bytes)) or not items:
            raise ValueError("items must be a non-empty sequence of labels")
        if any(not isinstance(item, str) or not item.strip() for item in items):
            raise ValueError("each item must be a non-empty string")
        self.items = tuple(item.strip() for item in items)
        prompts = [_PROMPTS.get(item, item) for item in self.items]
        # Keep the original prompts and verifier semantics for ordinary searches.
        self.fused = fused
        if fused:
            if verifier is not None or not (rescue is True or isinstance(rescue, ClipRescue)):
                raise ValueError("fused ranking requires CLIP rescue and no separate verifier")
            if isinstance(rescue, ClipRescue) and rescue.items != self.items:
                raise ValueError("fused ranking requires matching label order")
            # These are proposal prompts only. The output vocabulary remains unchanged.
            aliases = {"reading glasses": "glasses", "keys": "key", "cell phone": "smartphone",
                       "prescription medicine bag": "medicine bag"}
            prompts = [aliases.get(prompt, prompt) for prompt in prompts]
        if len(set(prompts)) != len(prompts):
            raise ValueError("duplicate detector prompts")
        # Resolve the device first, so an unusable explicit "cuda" fails before a model load or download.
        self.requested_device = device  # As asked: "cpu", "cuda" or "auto".
        # Effective "cpu"/"cuda", and the ASCII reason when "auto" fell back to the CPU (else None).
        self.device, self.device_reason = resolve_device(device)
        if self.device_reason:
            _LOGGER.info("Mode 1 device requested=%s effective=%s (%s)", device, self.device, self.device_reason)
        self._torch_device = _TORCH_DEVICE[self.device]  # "cpu" or "cuda:0" for torch and Ultralytics.
        self.model = _load_world(download=download_weights, medium=medium) if model is None else model
        if self.device != "cpu":
            # Move the network before set_classes: WorldModel.get_text_pe builds its CLIP text encoder on the
            # device of the model's parameters, so the prompt features are computed on (and stay on) the GPU.
            # The CPU path skips this call, exactly as before.
            self.model.to(self._torch_device)
        self.model.set_classes(prompts)
        self.synonyms = synonyms  # Effective option, reported by the app at start-up.
        if synonyms:
            self._average_synonyms(prompts)
        self.verifier = verifier  # None keeps the detector's own labels (app default).
        if rescue is True:
            # Uses the checked local text encoder on the detector's resolved device ("cpu" needs no probe; a
            # resolved "cuda" is re-checked once more, a few microseconds, so ClipRescue stays self-contained).
            rescue = ClipRescue(self.items, fused=fused, device=self.device)
        elif rescue is False:
            rescue = None
        # None: low-score boxes are simply below the threshold; otherwise a ClipRescue-like object.
        self.rescue = rescue

    def _average_synonyms(self, prompts: Sequence[str]) -> None:
        """Replace YOLO-World's (1, n_items, 512) text features with per-item synonym means.

        Uses the model's own text encoder (``WorldModel.get_text_pe``, unit-length rows) so the features stay
        in the space ``set_classes`` produced; items without an entry keep their single prompt.
        """
        import torch  # Only reached with a real YOLO-World model, which already imported torch.

        groups = [PROMPT_SYNONYMS.get(prompt, (prompt,)) for prompt in prompts]  # Synonyms per item.
        world = self.model.model  # Ultralytics WorldModel inside the YOLOWorld wrapper.
        feats = world.get_text_pe([text for group in groups for text in group])[0]  # (n_texts, 512).
        rows, start = [], 0
        for group in groups:
            mean = feats[start:start + len(group)].mean(dim=0)  # (512,) average direction.
            rows.append(mean / mean.norm())  # Back to unit length, like a single prompt's feature.
            start += len(group)
        # (1, n_items, 512), the shape set_classes produced; the predictor reads it at every forward pass.
        world.txt_feats = torch.stack(rows)[None]

    def detect(self, image: np.ndarray, *, score_threshold: float | None = None,
               detailed: bool = False) -> list[Detection]:
        """Clip continuous pixel predictions to half-open integer boxes in the source image.

        Args:
            image: uint8 BGR array of shape (H, W, 3), validated by the Mode 2 pipeline check.
            score_threshold: minimum confidence in (0, 1]; ``None`` uses the app default
                ``DEFAULT_DETECTION_SCORE_THRESHOLD`` (0.30). The evaluation harness passes a lower
                floor once per image and filters the result per threshold afterwards.
            detailed: use a finer input grid for small objects and recheck uncertain accepted
                boxes with the existing CLIP classifier when rescue is enabled.

        Returns:
            Detections with ``score >= score_threshold``, labelled with this detector's items.

        Raises:
            ValueError: invalid image, a threshold that is bool, non-numeric, non-finite or outside
                (0, 1], or an unknown class index from the model.
        """
        _validate_image(image)
        # None keeps the app's operating point; any explicit value is checked before inference.
        threshold = DEFAULT_DETECTION_SCORE_THRESHOLD if score_threshold is None else score_threshold
        # bool is an int subclass, so reject it explicitly before the numeric range check.
        if (isinstance(threshold, bool) or not isinstance(threshold, (int, float))
                or not math.isfinite(threshold) or not 0 < threshold <= 1):
            raise ValueError("score_threshold must be a finite number in (0, 1]")
        # With a rescue, also ask the model for the low-score band the rescue examines.
        floor = min(threshold, self.rescue.floor) if self.rescue is not None else threshold
        if self.fused:
            # Fixed proposal floor keeps the ordering independent of the caller's
            # output threshold. Filtering after fusion makes a sweep reproducible.
            ranked = self._rank(image, detailed, threshold)
            return [box for box in ranked if box.score >= threshold]
        detections = self._predict(image, floor, 640)
        return self._resolve(image, detections, threshold, detailed)

    def _rank(self, image: np.ndarray, detailed: bool, threshold: float = RESCUE_FLOOR) -> list[Detection]:
        """Reclassify confident crops and suppress overlapping duplicates across scales.

        Args:
            image: uint8 BGR frame (H, W, 3).
            detailed: also run the 960 px pass and merge its confirmed new labels.
            threshold: the caller's output threshold in (0, 1]. Without ``detailed`` it only prunes work:
                the fused score sqrt(yolo * clip) is at most sqrt(yolo), so a box with yolo < threshold**2
                can never reach ``threshold``; it also cannot suppress a box that does, because suppression
                only removes lower-ranked boxes. Dropping those boxes before CLIP leaves every returned
                detection at or above ``threshold`` unchanged (at the app's 0.30: YOLO scores below 0.09).
        """
        rescue = self.rescue
        assert isinstance(rescue, ClipRescue)
        scales = []
        # Lossless pruning floor for the single-scale path only. The detailed path keeps the fixed floor:
        # its 640 px boxes below the threshold still decide which 960 px boxes are new.
        floor = rescue.floor if detailed else max(rescue.floor, threshold * threshold)
        # Limit CPU work per scale. Repeated boxes share a crop classification.
        cache = {}
        for size in ((640, 960) if detailed else (640,)):
            proposals = []
            boxes = self._predict(image, floor, size)
            # Discard slivers before allocating the twelve available slots.
            eligible = [d for d in boxes if min(d.box[2] - d.box[0], d.box[3] - d.box[1]) >= RESCUE_MIN_SIDE]
            chosen = sorted(eligible, key=lambda d: -d.score)[:min(12, rescue.max_candidates)]
            missing = {d.box: d for d in chosen if d.box not in cache}
            cache.update(zip(missing, rescue.score_crops(image, list(missing.values())), strict=True))
            for det in chosen:
                probabilities = cache[det.box]
                best = int(np.argmax(probabilities))
                label = self.items.index(det.label)
                # Only add new fine-scale objects when both models agree on identity.
                if size == 960 and (best != label or probabilities[best] < rescue.min_prob):
                    continue
                if probabilities[best] >= rescue.min_prob:
                    if best >= len(self.items):
                        continue  # A confident distractor should never become a sighting.
                    label = best
                # A confident crop alone cannot turn a tiny proposal into a top hit.
                # This geometric mean is a ranking score, not a calibrated probability.
                score = math.sqrt(det.score * float(probabilities[label]))
                proposals.append(Detection(self.items[label], score, det.box))
            scales.append(self._suppress(proposals))
        if not detailed:
            return scales[0]
        # Preserve every primary score. A shifted duplicate must not add another
        # sighting for an already accepted label or replace the primary box.
        combined = scales[0]
        for det in scales[1]:
            if det.score < DEFAULT_DETECTION_SCORE_THRESHOLD:
                continue
            if any((d.label == det.label and d.score >= DEFAULT_DETECTION_SCORE_THRESHOLD)
                   or _iou(d.box, det.box) > 0.5 for d in combined):
                continue
            combined.append(det)
        return sorted(combined, key=lambda d: -d.score)

    @staticmethod
    def _suppress(proposals: list[Detection]) -> list[Detection]:
        """Keep the highest-ranked label at each location, preserving separate instances."""
        kept = []
        for candidate in sorted(proposals, key=lambda d: -d.score):
            # Separate instances of the same item are valid even in one frame.
            if not any(_iou(candidate.box, other.box) > 0.5 for other in kept):
                kept.append(candidate)
        return kept

    def _predict(self, image: np.ndarray, floor: float, size: int) -> list[Detection]:
        """Translate a single model pass to clipped boxes in original pixel coordinates."""
        height, width = image.shape[:2]
        # Open-vocabulary prompts can assign two labels to the very same object.
        # Keep the best-scoring label at high overlap, retaining separate nearby objects.
        # Specify both sizes because Ultralytics reuses predictor settings between calls.
        # Keep the predictor's FP32 default on both devices. Passing the obsolete half option
        # emits a warning on every frame in current Ultralytics.
        result, = self.model.predict(
            imgsz=size,
            source=image, conf=floor, device=self._torch_device, verbose=False,
            agnostic_nms=True, iou=0.8,
        )
        detections = []
        # Each row is one independent box. Round outward to retain edge pixels.
        boxes = result.boxes
        for coords, score, index in zip(
            boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.tolist(), strict=True
        ):
            if score < floor:
                continue
            if not 0 <= index < len(self.items) or int(index) != index:
                raise ValueError("detector returned an unknown class index")
            left, top, right, bottom = coords
            x1, y1 = max(0, math.floor(left)), max(0, math.floor(top))
            x2, y2 = min(width, math.ceil(right)), min(height, math.ceil(bottom))
            if x1 < x2 and y1 < y2:
                detections.append(Detection(self.items[int(index)], score, (x1, y1, x2, y2)))
        return detections

    def _resolve(self, image: np.ndarray, detections: list[Detection], threshold: float,
                 detailed: bool) -> list[Detection]:
        """Retain the standard rescue path and optionally cross-check a second scale."""
        candidates: list[Detection] = []  # Rescue band [rescue.floor, rescue.below); empty without a rescue.
        if self.rescue is not None:
            candidates = [d for d in detections if self.rescue.floor <= d.score < self.rescue.below]
            detections = [d for d in detections if not self.rescue.floor <= d.score < self.rescue.below]
        # Optional second opinion on each box's label; boxes and scores never change.
        if self.verifier is not None:
            detections = self.verifier.relabel(image, detections)
        elif detailed and isinstance(self.rescue, ClipRescue):
            # The regular rescue band ends at 0.30. A weak accepted box (e.g. 0.36)
            # otherwise bypasses CLIP entirely. Reuse loaded weights and preserve YOLO scores.
            checked = []
            for index, det in enumerate(detections):
                if det.score < 0.5 and index < self.rescue.max_candidates:
                    label = self.rescue.check_crop(image, det)
                    if label == "":
                        continue
                    if label:
                        det = Detection(label, det.score, det.box)
                checked.append(det)
            detections = checked
        if candidates:
            kept = list(detections)  # Detections at or above the band, the reference for duplicates.
            for raw, det in zip(candidates, self.rescue.rescue(image, candidates), strict=True):
                # A rescued box that repeats a kept detection of the same item adds nothing; unconfirmed
                # candidates stay exactly as the model gave them (the threshold sweep sees raw scores).
                if det is not raw and any(k.label == det.label and _iou(k.box, det.box) > 0.5 for k in kept):
                    continue
                detections.append(det)
        # Avoid rescuing a flood of marginal proposals at high resolution. Only add
        # a missing label when the second pass and independent crop check agree.
        accepted = [d for d in detections if d.score >= threshold]
        if detailed:
            for det in self._predict(image, threshold, 960)[:RESCUE_MAX_CANDIDATES]:
                if any(k.label == det.label or _iou(k.box, det.box) > 0.5 for k in accepted):
                    continue
                if isinstance(self.rescue, ClipRescue):
                    if self.rescue.check_crop(image, det) != det.label:
                        continue
                elif det.score < 0.5:
                    continue
                accepted.append(det)
        return accepted

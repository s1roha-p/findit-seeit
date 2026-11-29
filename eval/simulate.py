"""Versioned cataract and AMD visual-impairment simulation filters (Part D harness).

Interface (frozen): ``work/gemini-main/C-20261129T1535Z-gemini-5c9e/LANES.md`` section 1.

Provides deterministic, version-pinned degradation filters used to evaluate Mode 2 enhancement presets
(``docs/project/EVALUATION_PROTOCOL.md`` section 3):

- ``"cataract"``: Gaussian blur (lens scatter), contrast compression, blue/green attenuation (brunescent yellowing),
  and a warm glare veil.
- ``"amd"``: mild peripheral blur combined with a feathered central scotoma occlusion.

Contract summary:

- input: ``np.ndarray``, BGR, ``uint8``, shape ``(H, W, 3)`` with ``H, W >= 8``; anything else raises ``ValueError``;
- condition / params_version: looked up in ``SIMULATION_PARAMS``; unknown values raise ``KeyError``;
- output: a NEW contiguous BGR ``uint8`` array of exact shape ``image.shape``; input is never mutated;
- deterministic, zero disk I/O, no logging above ``DEBUG``.
"""

from __future__ import annotations

import logging  # package-style logging (DEBUG only; never prints)

import cv2  # OpenCV Gaussian blur for lens scatter and mild peripheral blur
import numpy as np  # array math, radial mask generation, rounding and clipping

from findsee.mode2.pipeline import _validate_image  # shared BGR uint8 (H, W, 3) H, W >= 8 validator

# Public API exported by ``from eval.simulate import *``.
__all__ = [
    "DEFAULT_PARAMS_VERSION",
    "SIMULATION_PARAMS",
    "SUPPORTED_CONDITIONS",
    "get_simulation_params",
    "simulate",
]

# Module logger; used only at DEBUG level per contract.
logger = logging.getLogger(__name__)

# Default parameter version used when callers omit ``params_version``.
DEFAULT_PARAMS_VERSION: str = "v1"

# Supported low-vision simulation conditions in canonical order.
SUPPORTED_CONDITIONS: tuple[str, ...] = ("cataract", "amd")

# Mid-gray anchor in 8-bit intensity units [0, 255] used for cataract contrast compression.
_MID_GRAY: float = 128.0

# Minimum scotoma core radius in pixels so small images (down to 8x8) still occlude the center pixel.
_MIN_SCOTOMA_RADIUS_PX: float = 1.0

# Minimum scotoma feather width in pixels to keep the transition smooth and avoid division by zero.
_MIN_SCOTOMA_FEATHER_PX: float = 0.5

# Versioned simulation parameter tables; fixed before tuning so evaluation runs remain reproducible.
# Every leaf mapping is flat (str -> float | int) and returned by copy via ``get_simulation_params``.
SIMULATION_PARAMS: dict[str, dict[str, dict[str, float | int]]] = {
    "v1": {
        "cataract": {
            # Gaussian blur sigma in pixels modeling forward light scatter in a cloudy lens.
            "blur_sigma": 1.4,
            # Contrast compression factor in (0, 1); pulls pixel intensities toward mid-gray (128).
            "contrast_scale": 0.55,
            # Short-wavelength (blue) transmission factor in (0, 1); models brunescent yellowing.
            "blue_attenuation": 0.62,
            # Mid-wavelength (green) transmission factor in (0, 1); slight warm shift.
            "green_attenuation": 0.94,
            # Long-wavelength (red) reference scale factor.
            "red_scale": 1.0,
            # Glare veiling blend weight in (0, 1); mixes a bright warm veil across the frame.
            "veil_strength": 0.22,
            # Warm glare veil blue channel intensity in [0, 255] (lower than red for warm cast).
            "veil_b": 195,
            # Warm glare veil green channel intensity in [0, 255].
            "veil_g": 225,
            # Warm glare veil red channel intensity in [0, 255].
            "veil_r": 235,
        },
        "amd": {
            # Mild Gaussian blur sigma in pixels applied across the field before central scotoma occlusion.
            "peripheral_blur_sigma": 0.6,
            # Inner opaque scotoma radius as a fraction of min(H, W); 0.20 keeps radius + feather < half-diagonal.
            "scotoma_radius_ratio": 0.20,
            # Feather transition width as a fraction of min(H, W) outside the inner scotoma radius.
            "scotoma_feather_ratio": 0.12,
            # Peak occlusion opacity in (0, 1] at the center of the scotoma.
            "scotoma_opacity": 0.85,
            # Neutral gray fill intensity in [0, 255] representing central vision loss.
            "scotoma_fill_val": 110,
        },
    },
}


def get_simulation_params(
    condition: str,
    params_version: str = DEFAULT_PARAMS_VERSION,
) -> dict[str, float | int]:
    """Return a fresh copy of the simulation parameter dictionary for ``(params_version, condition)``.

    Args:
        condition: visual impairment condition name (one of ``SUPPORTED_CONDITIONS``).
        params_version: parameter set version key in ``SIMULATION_PARAMS`` (default ``"v1"``).

    Returns:
        A newly allocated ``dict[str, float | int]`` copy; mutating the returned dict never alters
        ``SIMULATION_PARAMS``.

    Raises:
        KeyError: ``params_version`` or ``condition`` is unknown (or not a valid string key).
    """
    # Reject non-string or unknown version keys with KeyError (handles unhashable inputs safely).
    if not isinstance(params_version, str) or params_version not in SIMULATION_PARAMS:
        known_versions = sorted(SIMULATION_PARAMS)
        raise KeyError(
            f"unknown simulation params_version {params_version!r}; known versions: {known_versions}"
        )
    # Look up the condition table for the requested version.
    version_table = SIMULATION_PARAMS[params_version]
    # Reject non-string or unknown condition names with KeyError.
    if not isinstance(condition, str) or condition not in version_table:
        known_conditions = list(SUPPORTED_CONDITIONS)
        raise KeyError(
            f"unknown simulation condition {condition!r} for version {params_version!r}; "
            f"known conditions: {known_conditions}"
        )
    # Return a shallow copy (values are immutable float/int scalars) so callers cannot mutate module state.
    return dict(version_table[condition])


def _simulate_cataract(img: np.ndarray, params: dict[str, float | int]) -> np.ndarray:
    """Apply cataract degradation: blur, contrast loss, yellowing, and warm glare veil.

    Args:
        img: contiguous BGR ``uint8`` array of shape ``(H, W, 3)`` (private copy owned by caller).
        params: flat parameter dictionary from ``SIMULATION_PARAMS[version]["cataract"]``.

    Returns:
        A new contiguous BGR ``uint8`` array of shape ``img.shape``.
    """
    # Extract scalar parameters as float32/float for deterministic OpenCV and NumPy arithmetic.
    blur_sigma = float(params["blur_sigma"])
    contrast_scale = np.float32(params["contrast_scale"])
    blue_attenuation = np.float32(params["blue_attenuation"])
    green_attenuation = np.float32(params["green_attenuation"])
    red_scale = np.float32(params["red_scale"])
    veil_strength = np.float32(params["veil_strength"])
    # Warm glare veil color in BGR order, shape (1, 1, 3), float32 in [0, 255].
    veil_bgr = np.array(
        [[[float(params["veil_b"]), float(params["veil_g"]), float(params["veil_r"])]]],
        dtype=np.float32,
    )

    # 1. Optical scatter / defocus via Gaussian blur (kernel size derived automatically from sigma).
    if blur_sigma > 0.0:
        blurred = cv2.GaussianBlur(img, (0, 0), sigmaX=blur_sigma, sigmaY=blur_sigma)
    else:
        blurred = img

    # 2. Promote to float32 (H, W, 3) in [0.0, 255.0] for contrast, color, and veil steps.
    work = blurred.astype(np.float32)

    # 3. Contrast compression toward mid-gray (reduces grayscale standard deviation).
    work = np.float32(_MID_GRAY) + (work - np.float32(_MID_GRAY)) * contrast_scale

    # 4. Brunescent lens yellowing: attenuate blue strongly, green slightly, keep red reference.
    work[..., 0] = work[..., 0] * blue_attenuation
    work[..., 1] = work[..., 1] * green_attenuation
    work[..., 2] = work[..., 2] * red_scale

    # 5. Additive/blended glare veiling luminance across the frame.
    work = work * (np.float32(1.0) - veil_strength) + veil_bgr * veil_strength

    # 6. Round to nearest integer, clip to valid uint8 range [0, 255], and return contiguous uint8.
    out = np.clip(np.rint(work), 0.0, 255.0).astype(np.uint8)
    return np.ascontiguousarray(out)


def _simulate_amd(img: np.ndarray, params: dict[str, float | int]) -> np.ndarray:
    """Apply AMD degradation: mild peripheral blur and a feathered central scotoma.

    Args:
        img: contiguous BGR ``uint8`` array of shape ``(H, W, 3)`` (private copy owned by caller).
        params: flat parameter dictionary from ``SIMULATION_PARAMS[version]["amd"]``.

    Returns:
        A new contiguous BGR ``uint8`` array of shape ``img.shape``.
    """
    # Input height and width in pixels (both >= 8 by caller validation).
    h, w = img.shape[:2]
    # Extract scalar parameters for blur and radial scotoma geometry.
    peripheral_blur_sigma = float(params["peripheral_blur_sigma"])
    radius_ratio = float(params["scotoma_radius_ratio"])
    feather_ratio = float(params["scotoma_feather_ratio"])
    opacity = np.float32(params["scotoma_opacity"])
    fill_val = np.float32(params["scotoma_fill_val"])

    # 1. Mild peripheral blur across the frame.
    if peripheral_blur_sigma > 0.0:
        blurred = cv2.GaussianBlur(
            img, (0, 0), sigmaX=peripheral_blur_sigma, sigmaY=peripheral_blur_sigma
        )
    else:
        blurred = img

    # 2. Compute Euclidean distance of every pixel (y, x) from the geometric image center ((h-1)/2, (w-1)/2).
    # Using (h-1)/2 and (w-1)/2 centers the scotoma symmetrically on both even and odd dimensions.
    cy = np.float32((h - 1) / 2.0)
    cx = np.float32((w - 1) / 2.0)
    # 1-D coordinate vectors promoted to (H, 1) and (1, W) for broadcast distance computation.
    yy = np.arange(h, dtype=np.float32)[:, None]
    xx = np.arange(w, dtype=np.float32)[None, :]
    # Radial distance grid in pixels, shape (H, W), float32.
    dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)

    # 3. Scale scotoma inner radius and feather width relative to the shorter image side.
    # For 8x8 with 0.20 / 0.12: radius = 1.6 px, feather = 0.96 px, radius + feather = 2.56 < corner dist (~4.95 px).
    short_side = float(min(h, w))
    radius = np.float32(max(_MIN_SCOTOMA_RADIUS_PX, short_side * radius_ratio))
    feather = np.float32(max(_MIN_SCOTOMA_FEATHER_PX, short_side * feather_ratio))

    # 4. Smoothstep radial weight in [0.0, 1.0]: 1.0 inside core radius, 0.0 beyond radius + feather.
    t = np.clip((dist - radius) / feather, np.float32(0.0), np.float32(1.0))
    smooth_falloff = np.float32(1.0) - (
        np.float32(3.0) * t * t - np.float32(2.0) * t * t * t
    )
    # Effective per-pixel scotoma blend alpha in [0.0, opacity], expanded to (H, W, 1) for BGR broadcast.
    alpha = (smooth_falloff * opacity)[..., None]

    # 5. Blend blurred image toward neutral gray scotoma fill according to the radial alpha mask.
    work = blurred.astype(np.float32) * (np.float32(1.0) - alpha) + fill_val * alpha

    # 6. Round, clip to [0, 255], cast to uint8, and guarantee contiguous memory layout.
    out = np.clip(np.rint(work), 0.0, 255.0).astype(np.uint8)
    return np.ascontiguousarray(out)


def simulate(
    image: np.ndarray,
    condition: str,
    params_version: str = DEFAULT_PARAMS_VERSION,
) -> np.ndarray:
    """Apply a versioned low-vision degradation filter to a BGR ``uint8`` image.

    Args:
        image: BGR ``uint8`` array of shape ``(H, W, 3)`` with ``H, W >= 8``. Never mutated.
        condition: visual impairment condition name (``"cataract"`` or ``"amd"``).
        params_version: version key in ``SIMULATION_PARAMS`` (default ``"v1"``).

    Returns:
        A new contiguous BGR ``uint8`` array with shape equal to ``image.shape`` sharing no memory with
        ``image``. Deterministic for a given ``(image, condition, params_version)``.

    Raises:
        ValueError: ``image`` fails ``findsee.mode2.pipeline._validate_image`` checks.
        KeyError: ``condition`` or ``params_version`` is unknown.
    """
    # Validate input array type, dtype, rank, channels, and minimum spatial dimensions.
    _validate_image(image)
    # Resolve a fresh copy of the versioned parameters (raises KeyError on unknown version or condition).
    params = get_simulation_params(condition, params_version)
    # Copy into a private contiguous buffer so neither OpenCV nor NumPy can ever alias or mutate the input.
    src = np.ascontiguousarray(image).copy()
    # Emit debug-only trace (contract forbids logging above DEBUG).
    logger.debug(
        "simulate condition=%s params_version=%s shape=%s",
        condition,
        params_version,
        src.shape,
    )

    # Dispatch to the requested condition filter.
    if condition == "cataract":
        out = _simulate_cataract(src, params)
    elif condition == "amd":
        out = _simulate_amd(src, params)
    else:
        # Defensive guard: unreachable when SUPPORTED_CONDITIONS matches SIMULATION_PARAMS keys.
        raise KeyError(f"unsupported simulation condition {condition!r}")

    # Defensive contract invariant check (shape, dtype, contiguity, and no memory aliasing).
    assert out.shape == image.shape and out.dtype == np.uint8, (out.shape, out.dtype)
    assert out.flags["C_CONTIGUOUS"] and not np.shares_memory(out, image)
    return out

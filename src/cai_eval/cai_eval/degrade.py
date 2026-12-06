"""M7: what smoke, dust and a fast pass do to a clean Gazebo render (ADR-0011).

Gazebo renders the scene; this adds the viewing conditions, driven by the SAME per-route
visibility v as the synthetic fixture (fixture.visibility), so the two observers face the same
conditions. Assumed model, not measured; labelled "synthetic haze" in every result.

  survey pass k: haze, drifting smoke blobs (can hide debris), blur and sensor noise, all
                 scaled by (1 - v); a fresh draw per pass (the drone sees it again later).
  focused look:  the drone slows down over the route: v = 1 (no haze), noise only.

Deterministic: (seed, route, kind, k) -> same pixels. No ground truth is used.
"""
import random

import numpy as np
from PIL import Image, ImageFilter

HAZE_GREY = 190.0


def frame_rng(seed: int, route: str, kind: str, k: int) -> random.Random:
    return random.Random(f'{seed}:{route}:{kind}:{k}')


def degrade(img: Image.Image, v: float, rng: random.Random) -> Image.Image:
    """Return a degraded copy of img for visibility v in [0, 1] (1 = perfect)."""
    bad = max(0.0, min(1.0, 1.0 - v))
    nrng = np.random.default_rng(rng.getrandbits(32))
    a = np.asarray(img.convert('RGB'), dtype=np.float32)
    h, w, _ = a.shape

    # 1. Haze: blend everything towards grey (loses contrast, debris and ground look alike).
    haze = 0.85 * bad * rng.uniform(0.7, 1.0)
    a = a * (1 - haze) + HAZE_GREY * haze

    # 2. Smoke blobs: soft grey patches that can cover the debris completely.
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for _ in range(int(round(5 * bad * rng.uniform(0.0, 1.5)))):
        cx, cy = rng.uniform(0, w), rng.uniform(0, h)
        sig = rng.uniform(40, 130)
        op = min(0.97, rng.uniform(0.5, 1.0) * (0.4 + bad))
        m = op * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * sig ** 2))
        a = a * (1 - m[..., None]) + HAZE_GREY * m[..., None]

    # 3. Brightness drift (auto-exposure), then 4. sensor noise.
    a = a * rng.uniform(0.85, 1.1)
    a = a + nrng.normal(0.0, 3.0 + 18.0 * bad, a.shape)
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))

    # 5. Motion/defocus blur.
    radius = 3.0 * bad * rng.uniform(0.5, 1.0)
    if radius > 0.3:
        out = out.filter(ImageFilter.GaussianBlur(radius))
    return out


def survey_frame(clean: Image.Image, seed: int, route: str, k: int, v: float) -> Image.Image:
    return degrade(clean, v, frame_rng(seed, route, 'survey', k))


def focused_frame(clean: Image.Image, seed: int, route: str, k: int = 0) -> Image.Image:
    return degrade(clean, 1.0, frame_rng(seed, route, 'focused', k))

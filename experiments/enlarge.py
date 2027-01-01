"""Generate blind proof U for an sRGB original that needs enlargement."""

import argparse
import random
from pathlib import Path

import numpy as np
from proofs import OUT, H, W, proof, rgb16

from canonprint.colour import is_srgb, transform
from canonprint.model import Layout
from canonprint.render import load, pixels16, resample


def lanczos_axis(a, axis, origin, length, scale):
    # Match the phase of libvips resize enlargement (verified with a ramp).
    pos = np.arange(origin, origin + length) / scale - 0.5
    taps = np.floor(pos).astype(int)[:, None] + np.arange(-2, 4)
    d = pos[:, None] - taps
    weights = np.sinc(d) * np.sinc(d / 3)
    weights = (weights / weights.sum(1, keepdims=True)).astype("f")
    taps = np.clip(taps, 0, a.shape[axis] - 1)
    src = np.moveaxis(a, axis, 0)
    out = np.zeros((length, *src.shape[1:]), dtype="f")
    for idx, coeff in zip(taps.T, weights.T, strict=True):
        out += src[idx] * coeff[:, None, None]
    return np.moveaxis(out, 0, axis)


def panels(path, center):
    im, profile = load(path)
    if not is_srgb(profile) or not profile:
        raise ValueError("Use a tagged sRGB original")
    g = Layout(borderless=True, fit="Fill").geometry(im.width, im.height)
    target = g.pixels[::-1] if g.landscape else g.pixels

    def dimension(i):
        start = g.photo[i] - g.raster[i]
        scale = target[i] / g.raster[i + 2]
        return round((start + g.photo[i + 2]) * scale) - round(start * scale)

    w, h = dimension(0), dimension(1)
    sx, sy = w / im.width, h / im.height
    if min(sx, sy) <= 1:
        raise ValueError("Use a smaller original for this test")
    x, y = round(w * center[0]) - W // 2, round(h * center[1]) - H // 2
    print("Enlargement", im.width, im.height, "to", w, h, "crop", x, y)
    original, _ = resample((im, profile), w, h)
    choices = {"Encoded bicubic (current)": pixels16(original.crop(x, y, W, H))}
    srgb = im.icc_transform("srgb", embedded=True, depth=16, intent="relative")
    light = srgb.colourspace("scrgb")
    with transform(bytes(srgb.get("icc-profile-data")), profile, bpc=False) as back:
        for name, k in [("Linear bicubic", "cubic"), ("Linear triangle", "linear")]:
            patch = light.resize(sx, vscale=sy, kernel=k).crop(x, y, W, H)
            choices[name] = back(pixels16(patch))
        # libvips maps its Lanczos option to bicubic for enlargement.
        rows = lanczos_axis(light.numpy(), 1, x, W, sx)
        choices["Linear Lanczos3"] = back(rgb16(lanczos_axis(rows, 0, y, H, sy)))
    assert len({a.tobytes() for a in choices.values()}) == 4
    return choices, profile


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("photo", type=Path)
    parser.add_argument("--center", nargs=2, type=float, default=(0.465, 0.577))
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    photos, profile = panels(args.photo, args.center)
    key = proof("U", photos, profile, random.Random(54932))
    (OUT / "U-key.txt").write_text("\n".join(key) + "\n")

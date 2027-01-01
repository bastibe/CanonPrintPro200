"""Generate blind proof U for an sRGB original that needs enlargement."""

import argparse
import random
from pathlib import Path

import numpy as np
from proofs import BANDS, OUT, PAD, PPMM, H, W, proof, proof_correction, rgb16

from canonprint.colour import is_srgb, transform
from canonprint.model import Layout
from canonprint.render import load, pixels16, resample


def mks2013(d):
    """Quadratic B-spline convolved with the Sharp 2013 prefilter."""

    def spline(x):
        u = np.abs(x)
        return np.where(u < 0.5, 0.75 - u * u, 0.5 * np.maximum(1.5 - u, 0) ** 2)

    return 1.5 * spline(d) - 0.25 * (spline(d - 1) + spline(d + 1))


def resize_axis(a, axis, origin, length, scale, offset=0, *, magic=False):
    # Match the phase of libvips resize enlargement (verified with a ramp).
    pos = np.arange(origin, origin + length) / scale - 0.5
    taps = np.floor(pos).astype(int)[:, None] + np.arange(-2, 4)
    d = pos[:, None] - taps
    weights = mks2013(d) if magic else np.sinc(d) * np.sinc(d / 3)
    weights = (weights / weights.sum(1, keepdims=True)).astype("f")
    taps = np.clip(taps - offset, 0, a.shape[axis] - 1)
    src = np.moveaxis(a, axis, 0)
    out = np.zeros((length, *src.shape[1:]), dtype="f")
    for idx, coeff in zip(taps.T, weights.T, strict=True):
        out += src[idx] * coeff[:, None, None]
    return np.moveaxis(out, 0, axis)


def panels(
    path, center, size, crop24=False, panel_size=(W, H), *, sharpen=False, magic=False
):
    width, height = panel_size
    im, profile = load(path)
    if not is_srgb(profile) or not profile:
        raise ValueError("Use a tagged sRGB original")
    if crop24:
        # Keep original photosites and express the ROI in cropped coordinates.
        if im.width < 6000 or im.height < 4000:
            raise ValueError("A native 6000 × 4000 crop requires a larger source")
        left, top = (im.width - 6000) // 2, (im.height - 4000) // 2
        center = (
            (center[0] * im.width - left) / 6000,
            (center[1] * im.height - top) / 4000,
        )
        im = im.crop(left, top, 6000, 4000)
    if size == "A3+":
        size = "329x483mm"
    g = Layout(size=size, borderless=True, fit="Fill").geometry(im.width, im.height)
    target = g.pixels[::-1] if g.landscape else g.pixels

    def dimension(i):
        start = g.photo[i] - g.raster[i]
        scale = target[i] / g.raster[i + 2]
        return round((start + g.photo[i + 2]) * scale) - round(start * scale)

    w, h = dimension(0), dimension(1)
    sx, sy = w / im.width, h / im.height
    if min(sx, sy) <= 1:
        raise ValueError("Use a smaller original for this test")
    x, y = round(w * center[0]) - width // 2, round(h * center[1]) - height // 2
    if not (0 <= x <= w - width and 0 <= y <= h - height):
        raise ValueError("Move the crop centre farther from the image boundary")
    print("Enlargement", im.width, im.height, "to", w, h, "crop", x, y)
    srgb = im.icc_transform("srgb", embedded=True, depth=16, intent="relative")
    light = srgb.colourspace("scrgb")

    def custom_patch(magic=False):
        # libvips substitutes bicubic for both kernels during enlargement.
        start = max(0, int(y / sy - 0.5) - 2)
        stop = min(im.height, int((y + height - 1) / sy - 0.5) + 4)
        src = light.crop(0, start, im.width, stop - start).numpy()
        rows = resize_axis(src, 1, x, width, sx, magic=magic)
        return resize_axis(rows, 0, y, height, sy, start, magic=magic)

    with transform(bytes(srgb.get("icc-profile-data")), profile, bpc=False) as back:
        if sharpen or magic:
            # Filter with neighbouring image data, not a reflected crop boundary.
            rgb = (
                light.resize(sx, vscale=sy, kernel="cubic")
                .crop(x - PAD, y - PAD, width + 2 * PAD, height + 2 * PAD)
                .numpy()
            )
            lum = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype="f")

            def panel(a):
                return back(rgb16(a[PAD:-PAD, PAD:-PAD]))

            choices = {"Linear bicubic": panel(rgb)}
            if magic:
                choices["Linear MKS2013"] = back(rgb16(custom_patch(magic=True)))
            for band in BANDS[1:] if magic else BANDS:
                freq = PPMM * np.sqrt(
                    np.log(9) / (2 * np.pi**2 * (band[1] ** 2 - band[0] ** 2))
                )
                delta = proof_correction(lum, band, gain=0.30)
                ratio = np.clip(1 + delta / np.maximum(lum, 0.001), 0.75, 1.25)
                choices[f"Linear bicubic + {freq:.2f} cycles/mm at 30%"] = panel(
                    rgb * ratio[:, :, None]
                )
            return choices, profile
        original, _ = resample((im, profile), w, h, unmanaged=True)
        choices = {
            "Encoded bicubic": pixels16(original.crop(x, y, width, height))
        }
        for name, k in [("Linear bicubic", "cubic"), ("Linear triangle", "linear")]:
            patch = light.resize(sx, vscale=sy, kernel=k).crop(x, y, width, height)
            choices[name] = back(pixels16(patch))
        choices["Linear Lanczos3"] = back(rgb16(custom_patch()))
    assert len({a.tobytes() for a in choices.values()}) == 4
    return choices, profile


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("photo", type=Path)
    parser.add_argument("--center", nargs=2, type=float, default=(0.495, 0.51))
    parser.add_argument("--size", choices=["4x6", "A3", "A3+"], default="A3")
    parser.add_argument(
        "--crop24", action="store_true", help="Use a native central 6000 × 4000 crop"
    )
    parser.add_argument(
        "--portrait-panels",
        action="store_true",
        help="Use tall comparison crops on a portrait sheet",
    )
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    photos, profile = panels(
        args.photo,
        args.center,
        args.size,
        args.crop24,
        (1040, 1610) if args.portrait_panels else (W, H),
    )
    tag, seed = {"A3+": ("U6", 1039246), "A3": ("U3", 930127), "4x6": ("U", 54932)}[
        args.size
    ]
    if args.portrait_panels:
        tag, seed = ("U7", 1174247) if args.size == "A3+" else (tag + "P", seed + 1)
    key = proof(tag, photos, profile, random.Random(seed))
    (OUT / f"{tag}-key.txt").write_text("\n".join(key) + "\n")

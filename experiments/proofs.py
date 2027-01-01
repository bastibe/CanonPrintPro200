"""Blind, one-photo-per-sheet comparisons. No printer connection."""

import argparse
import random
from pathlib import Path

import numpy as np
import pyvips as v
from print_detail import PPMM, blur, encoded

from canonprint.model import Layout, Paper
from canonprint.render import load, strips

OUT = Path(".private/proofs")
W, H = 1656, 1000
PAD = 80
PAGE = Layout().geometry(3, 2).pixels[::-1]
assert PAGE == (3411, 2239)
BANDS = [(3.0, 9.0), (1.5, 4.5), (0.75, 2.25)]


def rgb16(a):
    return np.rint(65535 * np.clip(encoded(a), 0, 1)).astype("uint16")


def proof_correction(y, band, gain=0.30):
    # Exaggerated peak for discrimination, not a production default.
    small, large = band
    base = blur(y, large)
    detail = blur(y, small) - base
    rms2 = blur(detail**2, large) / (np.maximum(base, 0) + 0.025) ** 2
    gate = rms2 / (rms2 + 0.015**2) / (1 + rms2 / 0.30**2)
    raw = gain * detail * gate / (9 ** (-1 / 8) - 9 ** (-9 / 8))
    # Cap overshoot relative to local input extrema, not fine texture energy.
    src = v.Image.new_from_array(y)
    low = src.rank(5, 5, 0).numpy()
    high = src.rank(5, 5, 24).numpy()
    return np.clip(raw, low - y, high - y)


def render(photo, center, triangle=False):
    im = v.Image.new_from_file(str(photo)).autorot()
    if not im.get_typeof("icc-profile-data") or im.bands != 3:
        raise ValueError("Use tagged RGB input")
    g = Layout(borderless=True, fit="Fill").geometry(im.width, im.height)
    target = g.pixels[::-1] if g.landscape else g.pixels

    # Match render.strips' rounding at both ends of each axis.
    def bounds(i):
        start = g.photo[i] - g.raster[i]
        scale = target[i] / g.raster[i + 2]
        return round((start + g.photo[i + 2]) * scale) - round(start * scale)

    w, h = bounds(0), bounds(1)
    left = round(center[0] * w) - W // 2 - PAD
    top = round(center[1] * h) - H // 2 - PAD
    print(
        "Input, scaled, padded ROI origin:", (im.width, im.height), (w, h), (left, top)
    )

    def crop(a, kernel):
        return a.resize(w / im.width, vscale=h / im.height, kernel=kernel).crop(
            left, top, W + 2 * PAD, H + 2 * PAD
        )

    # Use the same sRGB primaries for all panels. Retain the output profile.
    srgb = im.icc_transform("srgb", embedded=True, depth=16, intent="relative")
    profile = srgb.get("icc-profile-data")
    light = srgb.colourspace("scrgb")
    if triangle:
        rgb = crop(light, "linear").numpy()
        y = rgb @ np.array([0.2126, 0.7152, 0.0722], dtype="f")
        variants = {"Linear triangle": rgb16(rgb)}
        for band, gain in [((3.0, 9.0), 0.30), ((6.0, 18.0), 0.30), ((3.0, 9.0), 0.50)]:
            freq = PPMM * np.sqrt(
                np.log(9) / (2 * np.pi**2 * (band[1] ** 2 - band[0] ** 2))
            )
            d = proof_correction(y, band, gain)
            ratio = np.clip(1 + d / np.maximum(y, 0.001), 0.75, 1.25)
            variants[f"Linear triangle + {freq:.2f} cycles/mm at {gain:.0%}"] = rgb16(
                rgb * ratio[:, :, None]
            )
        return {k: a[PAD:-PAD, PAD:-PAD].copy() for k, a in variants.items()}, profile
    baseline = crop(srgb, "lanczos3").numpy()
    lanczos = crop(light, "lanczos3").numpy()
    tent = crop(light, "linear")
    # Constrain each channel to the local envelope of a non-ringing reference.
    limited = np.clip(lanczos, tent.rank(3, 3, 0).numpy(), tent.rank(3, 3, 8).numpy())
    variants = {
        "Encoded Lanczos3": baseline,
        "Linear Lanczos3": rgb16(lanczos),
        "Linear triangle": rgb16(tent.numpy()),
        "Linear Lanczos3 + envelope limiter": rgb16(limited),
    }
    y = lanczos @ np.array([0.2126, 0.7152, 0.0722], dtype="f")
    for band in BANDS:
        freq = PPMM * np.sqrt(
            np.log(9) / (2 * np.pi**2 * (band[1] ** 2 - band[0] ** 2))
        )
        d = proof_correction(y, band)
        ratio = np.clip(1 + d / np.maximum(y, 0.001), 0.75, 1.25)
        variants[f"Linear Lanczos3 + {freq:.2f} cycles/mm"] = rgb16(
            lanczos * ratio[:, :, None]
        )
    return {k: a[PAD:-PAD, PAD:-PAD].copy() for k, a in variants.items()}, profile


def proof(tag, photos, profile, rng):
    order = list(photos)
    rng.shuffle(order)
    ph, pw = photos[order[0]].shape[:2]
    portrait = ph > pw
    size = PAGE[::-1] if portrait else PAGE
    page = np.full((size[1], size[0], 3), 65535, "uint16")
    key = []
    for i, name in enumerate(order):
        label = "ABCD"[i]
        x = 53 + (i % 2) * 1093 if portrait else 32 + (i % 2) * 1691
        y = 78 + (i // 2) * 1705 if portrait else 86 + (i // 2) * 1110
        page[y : y + ph, x : x + pw] = photos[name]
        text = v.Image.text(
            f"{tag}   /   {label}", font="DejaVu Sans Bold 7", dpi=600
        ).numpy()
        ty = y - 20 - text.shape[0]
        page[ty : ty + text.shape[0], x : x + text.shape[1]] = (
            65535 - 170 * text.astype("uint16")
        )[:, :, None]
        key.append(f"{tag} {label}   {name}")
    path = OUT / f"{tag}.tif"
    sheet = v.Image.new_from_array(page, interpretation="rgb16")
    sheet.set_type(v.GValue.blob_type, "icc-profile-data", profile)
    sheet.tiffsave(
        str(path), compression="deflate", xres=PPMM, yres=PPMM, resunit="inch"
    )
    sheet.colourspace("srgb").resize(0.30).write_to_file(str(OUT / f"{tag}.jpg"), Q=94)
    # Verify a bordered Fit job has no second resampling, offset or rotation error.
    image = load(path)
    assert image[1] == profile
    layout = Layout()
    g = layout.geometry(*size)
    seen = 0
    expected = page if portrait else np.rot90(page, -1)
    for block in strips(image, Paper(mode="Unmanaged"), layout, g, lambda n: None):
        assert np.array_equal(expected[seen : seen + len(block)], block)
        seen += len(block)
    assert seen == expected.shape[0]
    print(path, "pixel-exact through layout")
    return key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("photo", type=Path)
    parser.add_argument("--center", nargs=2, type=float, default=(0.465, 0.577))
    parser.add_argument("--triangle", action="store_true", help="Generate sheet T only")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    photos, profile = render(args.photo, args.center, args.triangle)
    if args.triangle:
        key = proof("T", photos, profile, random.Random(893110))
        (OUT / "T-key.txt").write_text("\n".join(key) + "\n")
        return
    rng = random.Random(27496)
    keys = list(photos)
    for tag, indices in [("S", [1, 4, 5, 6]), ("R", [0, 1, 2, 3])]:
        group = {keys[i]: photos[keys[i]] for i in indices}
        key = proof(tag, group, profile, rng)
        (OUT / f"{tag}-key.txt").write_text("\n".join(key) + "\n")
    ref = photos[keys[1]].astype("f")
    for name, panel in photos.items():
        diff = np.abs(panel.astype("f") - ref) / 257
        print(
            name,
            "mean, p99, max abs difference / 255",
            round(float(diff.mean()), 3),
            np.round(np.percentile(diff, [99, 100]), 3),
        )


if __name__ == "__main__":
    main()

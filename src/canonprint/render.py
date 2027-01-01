from contextlib import nullcontext

import numpy as np
import pyvips as v

from .colour import is_srgb, transform


def load(path):
    im = v.Image.new_from_file(str(path), fail_on="error").autorot()
    if im.format not in ("uchar", "ushort") or im.interpretation not in (
        "srgb",
        "rgb16",
        "rgb",
    ):
        raise ValueError("Choose an 8/16-bit RGB photograph")
    profile = (
        bytes(im.get("icc-profile-data")) if im.get_typeof("icc-profile-data") else None
    )
    if im.hasalpha():
        im = im.flatten(background=[255 if im.format == "uchar" else 65535] * 3)
    if im.bands != 3:
        raise ValueError("Expected three colour channels")
    return im, profile


def rgb16(im):
    if im.format == "uchar":
        im = (im * 257).cast("ushort")
    return im.copy(interpretation="rgb16")


def resample(image, width, height, *, unmanaged=False):
    """Return a lazy raster and the profile for its encoded RGB16 pixels.

    Float scRGB stays linear until the final strip read. The XYZ path
    returns to the embedded profile before the normal print transform.
    """
    im, profile = image
    scale = width / im.width
    vertical = height / im.height
    if width == im.width and height == im.height:
        return rgb16(im), profile
    if unmanaged or (scale >= 1 and vertical >= 1):
        # Preserve the existing diagnostic path and bicubic enlargement.
        return rgb16(im).resize(scale, vscale=vertical, kernel="lanczos3"), profile

    if is_srgb(profile):
        if profile is not None:
            im = im.icc_transform("srgb", embedded=True, depth=16, intent="relative")
            profile = bytes(im.get("icc-profile-data"))
        light = im.colourspace("scrgb")
        return light.resize(scale, vscale=vertical, kernel="linear"), profile

    xyz = im.icc_import(embedded=True, pcs="xyz", intent="relative")
    reduced = xyz.resize(scale, vscale=vertical, kernel="linear")
    return reduced.icc_export(pcs="xyz", intent="relative", depth=16), profile


def pixels16(im):
    """Match the proof's sRGB transfer and rounding without a full-frame copy."""
    a = im.numpy()
    if im.interpretation != "scrgb":
        return a
    a = np.clip(a, 0, 1)
    encoded = np.where(a <= 0.0031308, 12.92 * a, 1.055 * a ** (1 / 2.4) - 0.055)
    return np.rint(65535 * encoded).astype("uint16")


def rotate(im, n):
    return im.rot(["d0", "d90", "d180", "d270"][n % 4])


def strips(image, paper, layout, g, progress):
    im, profile = image
    im = rotate(im, layout.turns)
    w, h = g.pixels
    if g.landscape:
        w, h = h, w
    l, t, rw, rh = g.raster
    sx, sy = w / rw, h / rh

    def bounds(rect):
        x, y, a, b = rect
        return (
            round((x - l) * sx),
            round((y - t) * sy),
            round((x + a - l) * sx),
            round((y + b - t) * sy),
        )

    x, y, x2, y2 = bounds(g.photo)
    a, b, right, bottom = bounds(g.clip)
    i, j = max(x, a), max(y, b)
    cw, ch = min(right, x2) - i, min(bottom, y2) - j
    if min(cw, ch) < 1:
        raise ValueError("Empty image")
    im, profile = resample(
        (im, profile), x2 - x, y2 - y, unmanaged=paper.mode == "Unmanaged"
    )
    im = im.crop(i - x, j - y, cw, ch)
    if g.landscape:
        im = rotate(im, 1)
        i, j = h - j - ch, i
    w, h = g.pixels
    target = paper.profile if paper.mode == "ICC" else None
    convert = (
        nullcontext(lambda a: a)
        if paper.mode == "Unmanaged"
        else transform(profile, target, paper.intent, paper.bpc)
    )
    with convert as apply:
        for top in range(0, h, 64):
            progress(top * 100 // h)
            end = min(top + 64, h)
            block = np.full((end - top, w, 3), 65535, np.uint16)
            lo, hi = max(top, j), min(end, j + im.height)
            if lo < hi:
                pixels = pixels16(im.crop(0, lo - j, im.width, hi - lo))
                block[lo - top : hi - top, i : i + im.width] = apply(pixels)
            yield block

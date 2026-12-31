from contextlib import nullcontext

import numpy as np
import pyvips as v

from .colour import transform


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
    if im.format == "uchar":
        im = (im * 257).cast("ushort")
    return im.copy(interpretation="rgb16"), profile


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
    im = im.resize((x2 - x) / im.width, vscale=(y2 - y) / im.height, kernel="lanczos3")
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
                pixels = im.crop(0, lo - j, im.width, hi - lo).numpy()
                block[lo - top : hi - top, i : i + im.width] = apply(pixels)
            yield block

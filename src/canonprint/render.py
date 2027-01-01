from contextlib import nullcontext
from pathlib import Path

import numpy as np
import pyvips as v

from .colour import is_srgb, transform


class Svg:
    """Keep the original artwork for independent preview and print renders."""

    def __init__(self, path):
        # Buffer loading gives the document no base path for external files.
        self.data = Path(path).read_bytes()
        self.large_xml = False
        try:
            header = self._open(1)
        except v.Error as exc:
            # A single base64 image can exceed libxml2's attribute buffer.
            # Only retry this specific limit, never malformed XML or entities.
            if (
                "Buffer size limit exceeded" not in str(exc)
                or b"data:image/" not in self.data
                or b"<!ENTITY" in self.data
                or b"\x00" in self.data
            ):
                raise
            self.large_xml = True
            header = self._open(1)
        # libvips rounds SVG dimensions to whole pixels. Probe a larger
        # header for fractional viewBoxes and physical units without drawing.
        self.scale = max(1, 20000 / max(header.width, header.height))
        header = self._open(self.scale)
        self.width, self.height = header.width, header.height

    def _open(self, scale):
        return v.Image.svgload_buffer(
            self.data, scale=scale, fail_on="error", unlimited=self.large_xml
        )

    def render(self, width, height, turns=0):
        if turns % 2:
            width, height = height, width
        scale = max(width / self.width, height / self.height)
        im = self._open(self.scale * scale)
        # Account for rounding of the independent layout edges.
        im = im.gravity("centre", width, height).flatten(background=[255] * 3)
        return rotate(im, turns)


def load(path):
    if Path(path).suffix.lower() == ".svg":
        return Svg(path), None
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


def _sharpen(light):
    """U11 C at 600 dpi. Keep the neighbourhood operations lazy across strips."""
    if light.interpretation == "xyz":
        y = light[1] / 100
    else:
        y = light[0] * 0.2126 + light[1] * 0.7152 + light[2] * 0.0722

    def blur(a, sigma):
        return a.gaussblur(sigma, precision="float", min_ampl=0.002)

    # Difference of Gaussians peaking at 1.86 cycles/mm. Suppress both
    # low-energy noise and high-contrast edges using local RMS contrast.
    base = blur(y, 4.5)
    detail = blur(y, 1.5) - base
    denom = (base < 0).ifthenelse(0, base) + 0.025
    rms2 = blur(detail * detail, 4.5) / (denom * denom)
    gate = rms2 / (rms2 + 0.015**2) / (1 + rms2 / 0.30**2)
    peak = 9 ** (-1 / 8) - 9 ** (-9 / 8)
    delta = 0.30 * detail * gate / peak

    # Limit overshoot to existing local extrema and apply one gain to all channels.
    low = y.rank(5, 5, 0) - y
    high = y.rank(5, 5, 24) - y
    delta = (delta < low).ifthenelse(low, delta)
    delta = (delta > high).ifthenelse(high, delta)
    gain = 1 + delta / (y < 0.001).ifthenelse(0.001, y)
    gain = (gain < 0.75).ifthenelse(0.75, gain)
    return light * (gain > 1.25).ifthenelse(1.25, gain)


def resample(image, width, height, *, unmanaged=False, turns=0):
    """Return a lazy raster and the profile for its encoded RGB16 pixels.

    Float scRGB stays linear until the final strip read. The XYZ path
    returns to the embedded profile before the normal print transform.
    """
    im, profile = image
    if isinstance(im, Svg):
        return rgb16(im.render(width, height, turns)), None
    if turns:
        im = rotate(im, turns)
    scale = width / im.width
    vertical = height / im.height
    if width == im.width and height == im.height:
        return rgb16(im), profile
    if unmanaged:
        return rgb16(im).resize(scale, vscale=vertical, kernel="lanczos3"), profile

    def resize(light):
        if scale >= 1 and vertical >= 1:
            return _sharpen(light.resize(scale, vscale=vertical, kernel="cubic"))
        return light.resize(scale, vscale=vertical, kernel="linear")

    if is_srgb(profile):
        if profile is not None:
            im = im.icc_transform("srgb", embedded=True, depth=16, intent="relative")
            profile = bytes(im.get("icc-profile-data"))
        light = im.colourspace("scrgb")
        return resize(light), profile

    xyz = im.icc_import(embedded=True, pcs="xyz", intent="relative")
    return resize(xyz).icc_export(pcs="xyz", intent="relative", depth=16), profile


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


def _rasterize(artwork, progress):
    # Exceptions cannot propagate through the libvips signal callback.
    failure = None

    def report(image, stats):
        nonlocal failure
        try:
            progress(stats.percent // 2)
        except Exception as exc:  # noqa: BLE001
            failure = exc
            image.set_kill(True)

    artwork.set_progress(True)
    artwork.signal_connect("eval", report)
    try:
        raster = artwork.copy_memory()
    except v.Error:
        if failure is not None:
            raise failure from None
        raise
    finally:
        artwork.set_progress(False)
    if failure is not None:
        raise failure
    return raster


def strips(image, paper, layout, g, progress):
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
    crop = (i - x, j - y, cw, ch)
    start = 0
    if isinstance(image[0], Svg):
        # Render the visible artwork once, before the printer rotation and
        # RGB16 conversion. A zoomed page still needs at most one sheet of RGB8.
        progress(0)
        artwork = image[0].render(x2 - x, y2 - y, layout.turns)
        im = rgb16(_rasterize(artwork.crop(*crop), progress))
        start = 50
        profile = None
    else:
        im, profile = resample(
            image,
            x2 - x,
            y2 - y,
            unmanaged=paper.mode == "Unmanaged",
            turns=layout.turns,
        )
        im = im.crop(*crop)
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
            progress(start + top * (100 - start) // h)
            end = min(top + 64, h)
            block = np.full((end - top, w, 3), 65535, np.uint16)
            lo, hi = max(top, j), min(end, j + im.height)
            if lo < hi:
                pixels = pixels16(im.crop(0, lo - j, im.width, hi - lo))
                block[lo - top : hi - top, i : i + im.width] = apply(pixels)
            yield block

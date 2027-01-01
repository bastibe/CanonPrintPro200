from pathlib import Path

import numpy as np
import pytest
import pyvips as v

from canonprint.preview import thumbnail
from canonprint.render import pixels16, resample, rgb16


def checker(dtype):
    a = (np.indices((64, 64)).sum(axis=0) % 2) * np.iinfo(dtype).max
    return v.Image.new_from_array(
        np.repeat(a[..., None], 3, axis=2).astype(dtype),
        interpretation="srgb" if dtype == np.uint8 else "rgb16",
    )


@pytest.mark.parametrize("dtype", [np.uint8, np.uint16])
def test_half_light(dtype):
    out, _ = resample((checker(dtype), None), 32, 32)
    expected = round((1.055 * 0.5 ** (1 / 2.4) - 0.055) * 65535)
    np.testing.assert_allclose(pixels16(out)[4:-4, 4:-4], expected, atol=1)


def test_triangle_impulse():
    a = np.zeros((32, 32, 3), np.uint8)
    a[:, 16] = 255
    im = v.Image.new_from_array(a, interpretation="srgb")
    out, _ = resample((im, None), 16, 16)
    assert out.interpretation == "scrgb"
    np.testing.assert_allclose(out.numpy()[8, 6:10, 0], [0, 0.125, 0.375, 0], atol=1e-5)


def test_native_and_diagnostics():
    im = checker(np.uint8)
    for n, raw in [(64, False), (97, True), (32, True)]:
        out, _ = resample((im, None), n, n, unmanaged=raw)
        expected = rgb16(im).resize(n / 64, kernel="lanczos3")
        np.testing.assert_array_equal(pixels16(out), expected.numpy())


def test_preview_linear(tmp_path):
    im = checker(np.uint8).replicate(47, 1).crop(0, 0, 3000, 64)
    path = tmp_path / "check.png"
    im.write_to_file(str(path))
    preview, size, _ = thumbnail(path)
    assert size == (3000, 64)
    assert abs(preview.pixelColor(100, 15).red() - 188) <= 1


def test_other_profile_uses_its_own_transfer_function():
    path = Path("/usr/share/color/icc/scRGB-v2.icc")
    if not path.exists():
        pytest.skip("optional linear RGB profile unavailable")
    p = path.read_bytes()
    im = checker(np.uint16)
    im.set_type(v.GValue.blob_type, "icc-profile-data", p)
    out, profile = resample((im, p), 32, 32)
    assert profile == p
    np.testing.assert_allclose(pixels16(out)[4:-4, 4:-4], 32768, atol=32)


@pytest.mark.parametrize("size", [129, 256])
def test_enlargement_full_gain_and_strip_continuity(size):
    # Moderate contrast sinusoid at the U11 C band centre in the output.
    wave = 150 + 10 * np.cos(
        2 * np.pi * np.arange(128) * size / 128 * 1.86 * 25.4 / 600
    )
    im = v.Image.new_from_array(
        np.broadcast_to(wave[:, None, None], (128, 32, 3)).round().astype("uint8"),
        interpretation="srgb",
    )
    out, _ = resample((im, None), size // 4, size)
    base = im.colourspace("scrgb").resize(size / 128, kernel="cubic")

    def amplitude(image):
        return image.numpy()[32:-32, 10, 0].std()

    assert out.interpretation == "scrgb"
    # The 5x5 extrema limiter holds the peaks, reducing RMS gain to ~12%.
    assert 1.11 < amplitude(out) / amplitude(base) < 1.14
    strips = [
        pixels16(out.crop(0, y, out.width, min(64, size - y)))
        for y in range(0, size, 64)
    ]
    np.testing.assert_array_equal(np.concatenate(strips), pixels16(out))

import base64

import numpy as np
import pytest
import pyvips as v

from canonprint.job import export
from canonprint.model import Layout, Paper
from canonprint.preview import thumbnail
from canonprint.render import load, pixels16, resample


@pytest.fixture
def artwork(tmp_path):
    path = tmp_path / "drawing.SVG"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 1">'
        '<rect width="1" height="1" fill="red"/>'
        '<rect x="1.5" width=".001" height="1"/></svg>'
    )
    return path


def test_vector_detail_and_rotation(artwork):
    preview, _, embedded = thumbnail(artwork)
    assert (preview.width(), preview.height()) == (1500, 750)
    assert not embedded
    out, profile = resample(load(artwork), 2000, 4000, turns=1)
    assert profile is None
    column = pixels16(out.crop(999, 0, 1, 4000))[:, 0]
    np.testing.assert_array_equal(column[:2000], np.tile([65535, 0, 0], (2000, 1)))
    np.testing.assert_array_equal(column[2000:3000], 65535)
    np.testing.assert_array_equal(column[3000:3002], 0)
    np.testing.assert_array_equal(column[3002:], 65535)


def test_svg_job(artwork, tmp_path):
    dest = tmp_path / "art.job"
    export(dest, artwork, Paper(mode="Printer"), Layout(turns=1))
    assert dest.read_bytes().endswith(b"</cmd>\0")


def test_svg_mm(tmp_path):
    path = tmp_path / "metric.svg"
    path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="20mm"/>'
    )
    im, _ = load(path)
    assert im.width / im.height == pytest.approx(0.5, abs=0.0001)


def large_svg(path, comments):
    # Valid JPEG comment segments push one attribute above 10 MB without
    # depending on a large photo fixture or decoding millions of pixels.
    jpeg = (v.Image.black(2, 2, bands=3) + [255, 0, 0]).cast("uchar").jpegsave_buffer()
    comment = bytes.fromhex("ff fe ff ff") + b"a" * 65533
    jpeg = jpeg[:2] + comment * comments + jpeg[2:]
    path.write_bytes(
        b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="100" height="100">'
        b'<image width="100" height="100" xlink:href="data:image/jpeg;base64,'
        + base64.b64encode(jpeg)
        + b'"/></svg>'
    )


def test_large_embedded_jpeg(tmp_path):
    path = tmp_path / "embedded.svg"
    large_svg(path, 120)
    preview, _, _ = thumbnail(path)
    assert preview.pixelColor(750, 750).red() > 250
    assert preview.pixelColor(750, 750).green() < 5
    out, _ = resample(load(path), 2000, 2000)
    np.testing.assert_allclose(out(1000, 1000), [65535, 0, 0], atol=514)


def test_svg_zoom_rasterizes_only_visible_sheet_once(artwork, monkeypatch):
    from canonprint import render

    calls = []
    original = render._rasterize

    def record(image, progress):
        calls.append((image.width, image.height, image.format))
        return original(image, progress)

    monkeypatch.setattr(render, "_rasterize", record)
    layout = Layout(fit="Fill", zoom=3, turns=1)
    image = load(artwork)
    g = layout.geometry(image[0].width, image[0].height)
    progress = []
    rows = render.strips(image, Paper(mode="Unmanaged"), layout, g, progress.append)
    assert sum(strip.shape[0] for strip in rows) == g.pixels[1]
    assert calls == [(*g.pixels, "uchar")]
    assert progress == sorted(progress)
    assert 50 in progress


def test_svg_cancel_during_rasterization():
    from types import SimpleNamespace
    from unittest.mock import Mock

    from canonprint.render import _rasterize

    # libvips may skip progress events on fast machines. Simulate one.
    image = Mock()

    def evaluate():
        callback = image.signal_connect.call_args.args[1]
        callback(image, SimpleNamespace(percent=30))
        image.set_kill.assert_called_once_with(True)
        raise v.Error("killed")

    def cancel(n):
        assert n == 15
        raise InterruptedError("cancelled")

    image.copy_memory.side_effect = evaluate
    with pytest.raises(InterruptedError, match="cancelled"):
        _rasterize(image, cancel)

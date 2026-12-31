import pytest
import pyvips as v

from canonprint.job import export
from canonprint.model import Layout, Paper, validate_job


def test_save(tmp_path):
    im = tmp_path / "image.tif"
    (v.Image.black(60, 40, bands=3) + 30000).cast("ushort").copy(
        interpretation="rgb16"
    ).write_to_file(str(im))
    out = tmp_path / "output.job"
    args = (out, im, Paper(mode="Printer"), Layout(borderless=True, fit="Fill"))
    export(*args)
    raw = out.read_bytes()
    assert raw.endswith(b"</cmd>\0")
    assert raw.count(b"<ivec:continue>OFF") == 1
    assert b"<ivec:printarea_left>-187" in raw
    assert b"<ivec:printcolormode_intent>pro" in raw

    def stop(n):
        raise InterruptedError()

    with pytest.raises(InterruptedError):
        export(*args, stop)
    assert out.read_bytes() == raw


def test_feed():
    with pytest.raises(ValueError):
        validate_job(Paper(mode="Printer", feed="MANUAL03"), Layout())


def test_asymmetric_margins_and_rotation(tmp_path):
    import numpy as np

    from canonprint.render import load, strips

    photo = tmp_path / "portrait.png"
    v.Image.black(60, 40, bands=3).copy(interpretation="srgb").write_to_file(str(photo))
    l = Layout(fit="Fill", margins=(10, 15, 12, 16))
    g = l.geometry(60, 40)
    actual = np.concatenate(
        list(strips(load(photo), Paper(mode="Unmanaged"), l, g, lambda n: None))
    )
    assert actual.shape == (g.pixels[1], g.pixels[0], 3)
    y, x = np.where(actual[:, :, 0] == 0)
    # Landscape view rotates clockwise into the printer's portrait coordinate system.
    assert x.min() == round((1200 - 340) * g.pixels[0] / 9480)
    assert y.min() == round((1500 - 300) * g.pixels[1] / 14440)
    assert actual[0, 0].tolist() == [65535] * 3

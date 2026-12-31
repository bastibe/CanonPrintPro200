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

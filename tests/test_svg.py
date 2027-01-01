import numpy as np
import pytest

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

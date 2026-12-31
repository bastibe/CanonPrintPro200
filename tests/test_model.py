import pytest

from canonprint.model import Layout, Paper


def test_reference():
    g = Layout(borderless=True, fit="Fill").geometry(1620, 1080)
    assert g.area == (-187, -133, 10534, 15706)
    assert g.pixels == (2488, 3710)
    assert g.raster == (-133, -187, 15706, 10534)
    assert g.photo[0] < g.raster[0]


def test_edges():
    assert Layout().geometry(800, 1200).area == (340, 300, 9480, 14440)
    with pytest.raises(ValueError):
        Layout(size="A5", borderless=True).geometry(1, 1)
    with pytest.raises(ValueError):
        Layout(margins=(100, 100, 100, 100)).geometry(1, 1)


def test_preset(tmp_path):
    p = Paper(name='New "paper"', profile="", mode="Printer")
    p.save(tmp_path / "p.toml")
    assert Paper.load(tmp_path / "p.toml") == p


@pytest.mark.parametrize("orientation", ["Portrait", "Landscape"])
@pytest.mark.parametrize("fit", ["Fit", "Fill"])
def test_sheet_centre_and_pan(orientation, fit):
    from dataclasses import replace

    layout = Layout(borderless=True, orientation=orientation, fit=fit)
    g = layout.geometry(1620, 1080)
    moved = replace(layout, pan=(0.1, -0.1)).geometry(1620, 1080)
    for i, offset in enumerate((0.1, -0.1)):
        assert g.photo[i] + g.photo[i + 2] / 2 == pytest.approx(g.sheet[i] / 2)
        assert moved.photo[i] - g.photo[i] == pytest.approx(offset * g.travel(i))
    if orientation == "Landscape":
        assert not g.white_edges
        assert moved.white_edges

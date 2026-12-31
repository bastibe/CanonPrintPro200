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

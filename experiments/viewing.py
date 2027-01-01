"""Contrast of neutral patches after the print transform, before any spatial blur."""

import argparse
from pathlib import Path

import numpy as np
import pyvips as v
from print_detail import encoded

from canonprint.colour import transform


def simulate(path):
    # 10% Michelson contrast around each linear pedestal, sampled from sRGB.
    means = np.array([0.01, 0.03, 0.1, 0.18, 0.3, 0.5, 0.8])
    y = means[:, None] * np.array([0.9, 1.1])
    rgb = np.repeat(np.rint(encoded(y) * 65535).astype("uint16")[:, :, None], 3, axis=2)
    with transform(None, str(path), intent="relative", bpc=True) as apply:
        device = apply(rgb)
    # Profile's forward characterisation. No reverse BPC: keep predicted black floor.
    xyz = (
        v.Image.new_from_array(device, interpretation="rgb16")
        .icc_import(
            input_profile=str(path),
            embedded=False,
            pcs="xyz",
            intent="relative",
            black_point_compensation=False,
        )
        .numpy()
        / 100
    )
    out = xyz[:, :, 1]
    print("Input Y, predicted Y, retained contrast (%), with added 1% white veil (%)")
    for mean, (lo, hi) in zip(means, out, strict=True):
        print(
            f"{mean:.2f} {(lo + hi) / 2:.4f} {1000 * (hi - lo) / (hi + lo):.1f} {1000 * (hi - lo) / (hi + lo + 0.02):.1f}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", type=Path)
    simulate(parser.parse_args().profile)

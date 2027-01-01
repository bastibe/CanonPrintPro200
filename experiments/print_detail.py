"""Offline print detail experiments. No job builder or transport."""

import argparse
from pathlib import Path

import numpy as np
import pyvips as v

PPMM = 600 / 25.4
# Gaussian sigma pairs in 600 ppi raster pixels.
MID = (1.5, 4.5)
FINE = (0.55, 1.65)
STRENGTH = 0.15


def blur(a, s):
    return (
        v.Image.new_from_array(np.ascontiguousarray(a, dtype="f"))
        .gaussblur(s, precision="float", min_ampl=0.002)
        .numpy()
    )


def resize(a, w, h, k="lanczos3"):
    return (
        v.Image.new_from_array(np.ascontiguousarray(a, dtype="f"))
        .resize(w / a.shape[1], vscale=h / a.shape[0], kernel=k)
        .numpy()
    )


def linear(x):
    return np.where(
        x <= 0.04045, x / 12.92, ((np.maximum(x, 0) + 0.055) / 1.055) ** 2.4
    )


def encoded(x):
    return np.where(
        x <= 0.0031308, 12.92 * x, 1.055 * np.maximum(x, 0) ** (1 / 2.4) - 0.055
    )


def correction(y, band=MID, mask=True):
    """Additive linear Y increment. No lowpass replacement or paper model."""
    fine, coarse = band
    base = blur(y, coarse)
    detail = blur(y, fine) - base
    # Normalise at the continuous DoG maximum for sigma ratio 3.
    peak = 9 ** (-1 / 8) - 9 ** (-9 / 8)
    delta = detail * (STRENGTH / peak)
    if not mask:
        return delta
    # Contrast energy floors are hypotheses, not a sensor noise model.
    denom = (np.maximum(base, 0) + 0.025) ** 2
    energy = blur(detail**2, coarse) / denom
    contrast = blur((y - base) ** 2, coarse) / denom
    return delta * (energy / (energy + 0.015**2)) / (1 + (contrast / 0.14**2) ** 2)


def bench():
    rng = np.random.default_rng(42)
    w = 2400
    x = np.arange(w, dtype="f") + 0.5

    def tile(line):
        return np.tile(line, (64, 1))

    print("Linear 2:1, amplitude at cycles per OUTPUT pixel")
    f = np.array([0.08, 0.25, 0.4, 0.6, 0.75], dtype="f")
    waves = np.sin(2 * np.pi * f[:, None] * (np.arange(2 * w) + 0.5) / 2)
    for k in ("area", "lanczos3", "mks2021", "lanczos2", "linear"):
        a = (
            waves.reshape(len(f), w, 2).mean(-1)
            if k == "area"
            else resize(waves, w, len(f), k)
        )
        print(k, np.round(np.std(a[:, 100:-100], axis=1) * np.sqrt(2), 4))
    # Compare brightness after a complete two-pixel cycle in every output sample.
    check = (np.indices((128, 128)).sum(0) % 2).astype("f")
    for method in (False, True):
        out = resize(linear(check) if method else check, 64, 64)[8:-8, 8:-8]
        print(
            "checker",
            "linear" if method else "encoded",
            np.mean(encoded(out) if method else out) * 255,
        )
    print(
        "Raster frequency (cycles/mm), additional contrast in %: mid, protected mid, protected fine"
    )

    def core(a):
        return a[16:-16, 100:-100]

    def results(y):
        return [
            y + correction(y, b, m)
            for b, m in ((MID, False), (MID, True), (FINE, True))
        ]

    curve = []
    for n in (10, 30, 60, 100, 160, 240, 320, 480, 640, 880):
        y = tile(0.3 * (1 + 0.1 * np.sin(2 * np.pi * n * x / w)))
        row = [
            round(n / w * PPMM, 3),
            *[round(100 * (core(z).std() / core(y).std() - 1), 2) for z in results(y)],
        ]
        curve.append(row)
        print(*row)
    print("Noise RMS change %, before and after resampling")
    for scale in (0.5, 1, 2.3):
        for rms in (0.02, 0.05):
            a = 0.3 * (
                1 + rms * rng.standard_normal((round(128 / scale), round(w / scale)))
            )
            y = resize(a, w, 128) if scale != 1 else a.astype("f")
            print(
                scale,
                rms,
                *[
                    round(100 * (core(z).std() / core(y).std() - 1), 3)
                    for z in results(y)
                ],
            )
    y = tile(0.1 + 0.8 * x / w)
    print("Ramp max change", *[float(abs(core(z - y)).max()) for z in results(y)])
    print(
        "2:1 slanted edge worst overshoot % of step, original, mid, protected mid, protected fine"
    )
    for k in ("area", "lanczos3", "mks2021", "lanczos2", "linear"):
        yy, xx = np.indices((512, 512))
        a = np.where(xx > 246 + yy / 23, 0.8, 0.1)
        y = (
            a.reshape(256, 2, 256, 2).mean((1, 3)).astype("f")
            if k == "area"
            else resize(a, 256, 256, k)
        )
        print(
            k,
            *[
                round(100 * float(z[24:-24].max() - 0.8) / 0.7, 3)
                for z in [y, *results(y)]
            ],
        )
    print(
        "Complete pipeline: 10% sinusoid, 1.77 cycles/mm, gain % relative to continuous input"
    )
    for scale in (0.5, 0.6, 1, 2.3):
        ow = round(w / scale)
        a = tile(0.3 * (1 + 0.1 * np.sin(2 * np.pi * 180 * (np.arange(ow) + 0.5) / ow)))
        y = resize(a, w, 64) if scale != 1 else a.astype("f")
        print(
            scale,
            *[
                round(100 * (core(z).std() * np.sqrt(2) / 0.03 - 1), 2)
                for z in [y, *results(y)]
            ],
        )

    print(
        "2:1 high contrast step test as a function of contrast, raw / protected mid overshoot %"
    )
    for amp in (0.05, 0.10, 0.20, 0.4, 0.75):
        y = resize(
            np.where(xx > 246 + yy / 23, 0.4 * (1 + amp), 0.4 * (1 - amp)), 256, 256
        )
        print(
            amp,
            *[
                round(100 * float(z[24:-24].max() - 0.4 * (1 + amp)) / (0.8 * amp), 2)
                for z in (y, y + correction(y))
            ],
        )
    print("Combined response relative to input (%), at 0.6x and 2.3x")
    for scale in (0.6, 2.3):
        for k in ("lanczos3", "linear", "mks2021"):
            ow = round(w / scale)
            gains = []
            for n in (60, 180, 320, 480):
                a = tile(
                    0.3 * (1 + 0.1 * np.sin(2 * np.pi * n * (np.arange(ow) + 0.5) / ow))
                )
                y = resize(a, w, 64, k)
                gains.append(
                    round(
                        100 * (core(y + correction(y)).std() * np.sqrt(2) / 0.03 - 1), 2
                    )
                )
            print(scale, k, gains)
    return curve


def photo(path, dest):
    """Render the reference sRGB JPEG as high-precision linear XYZ via Little CMS."""
    im = v.Image.new_from_file(str(path)).autorot()
    if im.bands != 3 or not im.get_typeof("icc-profile-data"):
        raise ValueError("Specify an ICC tagged RGB photograph")
    xyz = im.icc_import(embedded=True, pcs="xyz", intent="relative").numpy() / 100

    def display(a):
        return (
            v.Image.new_from_array(
                np.ascontiguousarray(100 * a, dtype="f"), interpretation="xyz"
            )
            .icc_export(output_profile="srgb", pcs="xyz", intent="relative")
            .numpy()
        )

    width = round(im.width * 2.3)
    height = round(im.height * 2.3)
    # ROI centres on the reference JPEG, in fractional image coordinates.
    sites = [("Tower", 0.546, 0.23), ("Foliage", 0.293, 0.604), ("Sky", 0.23, 0.2)]
    patches = []
    for scale in (0.6, 2.3):
        w, h = round(im.width * scale), round(im.height * scale)
        a = resize(xyz, w, h)
        y = a[:, :, 1]
        print(
            "photo scale",
            scale,
            "mean Y change and correction RMS in % of diffuse white",
        )
        changes = [correction(y, b) for b in (MID, FINE)]
        for label, x, t in [("whole", 0.5, 0.5), *sites]:
            region = (
                np.s_[:, :]
                if label == "whole"
                else np.s_[
                    round((t - 0.05) * h) : round((t + 0.05) * h),
                    round((x - 0.05) * w) : round((x + 0.05) * w),
                ]
            )
            print(
                label,
                [
                    (
                        round(float(100 * d[region].mean()), 5),
                        round(float(100 * np.sqrt(np.mean(d[region] ** 2))), 4),
                    )
                    for d in changes
                ],
            )
        if scale == 0.6:
            continue
        for label, x, t in sites:
            i, j = round(x * width), round(t * height)
            roi = np.s_[j - 125 : j + 125, i - 200 : i + 200]
            original = a[roi]
            row = [display(original)]
            for d in changes:
                ratio = 1 + d[roi] / np.maximum(y[roi], 0.001)
                row.append(display(original * np.clip(ratio, 0.75, 1.25)[:, :, None]))
            patches.append(np.hstack(row))
    sheet = v.Image.new_from_array(np.vstack(patches)).copy(interpretation="srgb")
    sheet.write_to_file(str(dest / "crops.png"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--photo", type=Path)
    parser.add_argument("--out", type=Path, default=Path(".private/detail"))
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    data = bench()
    np.savetxt(
        args.out / "gain.csv",
        data,
        delimiter=",",
        fmt="%.4f",
        header="cycles/mm,open mid %,protected mid %,protected fine %",
    )
    if args.photo:
        photo(args.photo, args.out)

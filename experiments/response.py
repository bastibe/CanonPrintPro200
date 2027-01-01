"""Measure the fundamental separately from aliases and nonlinear harmonics."""

from pathlib import Path

import numpy as np
import pyvips as v
from print_detail import FINE, MID, PPMM, correction, resize


def measure(scale, cycles, contrast):
    w = 2400
    n = round(w / scale)
    a = 0.3 * (1 + contrast * np.sin(2 * np.pi * cycles * (np.arange(n) + 0.5) / n))
    y = resize(np.tile(a, (8, 1)), w, 8)
    d = correction(y, MID)
    out = [y, y + d * (8 / 15), y + d, y + correction(y, FINE)]
    # Central 2000 samples span whole periods for multiples of six.
    phase = 2 * np.pi * cycles * (np.arange(w) + 0.5) / w
    phasor = np.exp(-1j * phase[200:-200])
    return np.array(
        [2 * abs(np.mean(z[4, 200:-200] * phasor)) / (0.3 * contrast) for z in out]
    )


def plot(dest):
    width, height = 1060, 450
    colors = ["#556678", "#007e72", "#915118", "#7052aa"]
    labels = ["Resize only", "Mid 8%", "Mid 15%", "Fine 15%"]
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="DejaVu Sans" font-size="14" fill="#192e42"><rect width="100%" height="100%" fill="#f8fafc"/>'
    ]

    def label(x, y, t, size=14, anchor="start"):
        lines.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}">{t}</text>'
        )

    def line(x, y, x1, y1, color, weight=1):
        lines.append(
            f'<path d="M{x},{y}L{x1},{y1}" stroke="{color}" stroke-width="{weight}"/>'
        )

    label(
        26,
        32,
        "Fundamental amplitude relative to input  ·  10% contrast, linear light, 600 ppi",
        20,
    )
    for i, name in enumerate(labels):
        x = 30 + i * 205
        line(x, 60, x + 30, 60, colors[i], 3)
        label(x + 39, 65, name)
    rows = []
    for panel, (scale, end, title) in enumerate(
        [
            (0.6, 9, "Reduction to 60%  ·  Lanczos3"),
            (2.3, 5, "Enlargement to 230%  ·  bicubic"),
        ]
    ):
        start = 68 + panel * 520
        label(start, 102, title, 17)

        def xp(f, start=start, end=end):
            return start + f / end * 426

        def yp(g):
            return 120 + (1.2 - g) * 330

        for g in (0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.2):
            line(start, yp(g), xp(end), yp(g), "#8595a3" if g == 1 else "#dae1e7")
            label(start - 9, yp(g) + 5, f"{g:.1f}", 13, "end")
        for f in range(end + 1):
            label(xp(f), 381, f, 13, "middle")
        label(start + 213, 409, "Cycles / mm on paper", 14, "middle")
        paths = [[] for _ in colors]
        for cycles in range(6, int(end * 2400 / PPMM), 6):
            freq = cycles * PPMM / 2400
            values = measure(scale, cycles, 0.1)
            rows.append([scale, freq, *values])
            for i, g in enumerate(values):
                paths[i].append(f"{xp(freq):.2f},{yp(g):.2f}")
        for i in [3, 2, 1, 0]:
            lines.append(
                f'<polyline points="{" ".join(paths[i])}" stroke="{colors[i]}" stroke-width="2.4" fill="none"/>'
            )
    label(
        26,
        437,
        "Digital raster only. Each graph stops below the lower of the input and output Nyquist frequencies.",
        12,
    )
    lines.append("</svg>")
    v.Image.svgload_buffer("".join(lines).encode()).write_to_file(
        str(dest / "response.png")
    )
    np.savetxt(
        dest / "response.csv",
        rows,
        delimiter=",",
        header="scale,cycles/mm,resize,mid8,mid15,fine15",
    )
    for s in (0.6, 2.3):
        for contrast in (0.01, 0.03, 0.1, 0.3, 0.6):
            print(s, contrast, np.round(measure(s, 180, contrast), 4))


if __name__ == "__main__":
    dest = Path(".private/detail")
    dest.mkdir(exist_ok=True, parents=True)
    plot(dest)

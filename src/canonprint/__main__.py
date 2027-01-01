"""The command line can render but cannot send."""

import argparse

from .model import EXTENSIONS, SIZES, Layout, Paper, papers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo", nargs="?")
    parser.add_argument("--export", metavar="FILE.job")
    parser.add_argument("--preset", help="Paper name or TOML file")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--size", choices=SIZES, default="4x6")
    parser.add_argument("--borderless", action="store_true")
    parser.add_argument("--extension", choices=EXTENSIONS, default="Standard")
    parser.add_argument("--fit", choices=["Fit", "Fill", "Width"], default="Fit")
    parser.add_argument("--width", type=float, default=100)
    parser.add_argument(
        "--orientation", choices=["Auto", "Portrait", "Landscape"], default="Auto"
    )
    parser.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0)
    parser.add_argument("--margin", type=float, default=0)
    args = parser.parse_args()
    if args.list:
        for p in papers():
            print(p.name, p.mode)
        print("Sheets", ", ".join(SIZES))
        return
    try:
        p = next((p for p in papers() if p.name == args.preset), None)
        if p is None:
            p = Paper.load(args.preset) if args.preset else Paper()
        l = Layout(
            args.size,
            args.borderless,
            args.extension,
            args.orientation,
            args.fit,
            (args.margin,) * 4,
            args.width,
            turns=args.rotate // 90,
        )
        if args.export:
            if not args.photo:
                parser.error("Choose an input photo")
            from .job import export

            g = export(args.export, args.photo, p, l)
            source = (
                "SVG" if args.photo.lower().endswith(".svg") else f"{g.ppi:.0f} ppi"
            )
            print(f"Saved {args.export} • {g.pixels} • {source}")
        else:
            from .ui import run

            return run(args.photo, p, l)
    except Exception as e:  # noqa: BLE001
        parser.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())

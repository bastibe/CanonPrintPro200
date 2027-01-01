"""The command line can render but cannot send."""

import argparse

from .model import EXTENSIONS, SIZES, Layout, Paper, papers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo", nargs="?")
    parser.add_argument("--export", metavar="FILE.job")
    parser.add_argument("--preset", help="Paper name or TOML file")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--size", choices=SIZES)
    parser.add_argument("--borderless", action="store_true", default=None)
    parser.add_argument("--extension", choices=EXTENSIONS)
    parser.add_argument("--fit", choices=["Fit", "Fill", "Width"])
    parser.add_argument("--width", type=float)
    parser.add_argument("--orientation", choices=["Auto", "Portrait", "Landscape"])
    parser.add_argument("--rotate", type=int, choices=[0, 90, 180, 270])
    parser.add_argument("--margin", type=float)
    args = parser.parse_args()
    if args.list:
        for p in papers():
            print(p.name, p.mode)
        print("Sheets", ", ".join(SIZES))
        return
    try:
        p = next((p for p in papers() if p.name == args.preset), None)
        if p is None:
            p = Paper.load(args.preset) if args.preset else None
        options = {
            key: value
            for key, value in vars(args).items()
            if key in {"size", "borderless", "extension", "orientation", "fit", "width"}
            and value is not None
        }
        if args.margin is not None:
            options["margins"] = (args.margin,) * 4
        if args.rotate is not None:
            options["turns"] = args.rotate // 90
        if args.export:
            if not args.photo:
                parser.error("Choose an input photo")
            from .job import export

            g = export(args.export, args.photo, p or Paper(), Layout(**options))
            source = (
                "SVG" if args.photo.lower().endswith(".svg") else f"{g.ppi:.0f} ppi"
            )
            print(f"Saved {args.export} • {g.pixels} • {source}")
        else:
            from .ui import run

            return run(args.photo, p, options)
    except Exception as e:  # noqa: BLE001
        parser.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())

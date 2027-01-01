"""Blind A3+ proof of travellers and station signs."""

import argparse
import random
from pathlib import Path

from enlarge import panels
from proofs import OUT, proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--sharpen",
        action="store_true",
        help="Compare three sharpening bands against plain linear bicubic",
    )
    group.add_argument(
        "--magic",
        action="store_true",
        help="Replace U10's broadest band with linear MKS2013",
    )
    args = parser.parse_args()
    sharpen = args.sharpen
    tag, seed = ("U10", 834231) if sharpen else ("U9", 1174824)
    if args.magic:
        tag, seed = "U11", 834231
    photo = Path("experiments/2026-05-25-R0001174_2.jpg")
    photos, profile = panels(
        photo,
        (2645 / 5960, 2884 / 3973),
        "A3+",
        panel_size=(1040, 1610),
        sharpen=sharpen,
        magic=args.magic,
    )
    OUT.mkdir(exist_ok=True, parents=True)
    key = proof(tag, photos, profile, random.Random(seed))
    (OUT / f"{tag}-key.txt").write_text("\n".join(key) + "\n")


if __name__ == "__main__":
    main()

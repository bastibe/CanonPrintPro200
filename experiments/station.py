"""Blind A3+ proof of travellers and station signs."""

import random
from pathlib import Path

from enlarge import panels
from proofs import OUT, proof


def main():
    photo = Path("experiments/2026-05-25-R0001174_2.jpg")
    photos, profile = panels(
        photo, (2645 / 5960, 2884 / 3973), "A3+", panel_size=(1040, 1610)
    )
    OUT.mkdir(exist_ok=True, parents=True)
    key = proof("U9", photos, profile, random.Random(1174824))
    (OUT / "U9-key.txt").write_text("\n".join(key) + "\n")


if __name__ == "__main__":
    main()

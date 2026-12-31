"""Extract only geometry, protocol identifiers and supported RGB12 modes."""

import json
import re
import sys
from pathlib import Path

base = Path(sys.argv[1])
ppd = (base / "ppd/canon-pro200.ppd").read_text()
sizes = {}
for key, values in re.findall(r'\*CNPaperSize (\S+): "([^"]+)"', ppd):
    if key.startswith(("Env", "Disc", "Double")):
        continue
    tag, *values, mode = values.split()
    if mode == "borderless":
        sizes[key.removesuffix(".Fullbleed")]["bleed"] = True
    else:
        w, h, *edges = map(int, values)
        sizes[key] = {"tag": tag, "w": w, "h": h, "edges": edges, "bleed": False}
for key, sheet in sizes.items():
    sheet["manual"] = (
        f"*UIConstraints: *InputSlot ManualFeed *PageSize {key}\n" not in ppd
    )
media = {}
for m in json.loads((base / "data/media200.json").read_text())["media"]:
    modes = m["modes"].get("color", {}).get("quality", {})
    valid = {
        k: v["icc"]
        for k, v in modes.items()
        if v["bits"] == 12 and str(v["dpi"]) == "600"
    }
    if valid and m["installed_in_printer"]:
        media[m["names"]["EN"]] = {
            "uuid": m["uuid"],
            "feeds": m["inputbins"],
            "quality": valid,
        }
Path("src/canonprint/catalog.json").write_text(
    json.dumps([sizes, media], indent=2) + "\n"
)

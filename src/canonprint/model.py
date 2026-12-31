import json
import math
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

SIZES, MEDIA = json.loads(Path(__file__).with_name("catalog.json").read_text())
EXTENSIONS = {
    "Standard": (-133, -187, -333, -187),
    "Medium": (-130, -180, -334, -180),
    "Small": (-67, -100, -167, -100),
    "None": (0, 0, 0, 0),
}
FEEDS = {"AUTO": "Top feed", "MANUAL03": "Manual feed"}
INTENTS = ["relative", "perceptual", "absolute", "saturation"]
PROFILE = (
    "~/.config/darktable/color/out/HFAPhoto_CanPro200_PK_HahnemuhlePhotoLuster.icc"
)


@dataclass(frozen=True)
class Paper:
    name: str = "Hahnemühle Photo Luster"
    media: str = "Photo Paper Pro Platinum"
    profile: str = PROFILE
    quality: str = "2"
    feed: str = "AUTO"
    intent: str = "relative"
    bpc: bool = True
    mode: str = "ICC"

    def validate(self):
        if any(
            not isinstance(value, str)
            for k, value in asdict(self).items()
            if k != "bpc"
        ):
            raise ValueError("Invalid preset fields")
        m = MEDIA[self.media]
        if self.feed not in m["feeds"] or self.quality not in m["quality"]:
            raise ValueError("Unsupported feed or quality")
        if (
            self.intent not in INTENTS
            or self.mode not in ["ICC", "Printer", "Unmanaged"]
            or type(self.bpc) != bool
        ):
            raise ValueError("Invalid colour settings")
        if not self.name.strip():
            raise ValueError("Enter a preset name")
        if self.mode == "ICC" and not Path(self.profile).expanduser().is_file():
            raise ValueError("Choose an installed RGB printer profile")

    def save(self, path):
        self.validate()
        Path(path).write_text(
            "".join(
                f"{k} = {json.dumps(v, ensure_ascii=False)}\n"
                for k, v in asdict(self).items()
            )
        )

    @classmethod
    def load(cls, path):
        data = tomllib.loads(Path(path).read_text())
        if set(data) != set(cls.__annotations__):
            raise ValueError("Incomplete paper preset")
        paper = cls(**data)
        paper.validate()
        return paper


def papers():
    yield Paper()
    for name, m in MEDIA.items():
        path = Path("/usr/share/color/icc/canon-pro200") / m["quality"]["2"]
        yield Paper(
            name,
            name,
            str(path),
            feed="AUTO" if "AUTO" in m["feeds"] else m["feeds"][0],
            mode="ICC" if path.is_file() else "Printer",
        )


@dataclass(frozen=True)
class Layout:
    size: str = "4x6"
    borderless: bool = False
    extension: str = "Standard"
    orientation: str = "Auto"
    fit: str = "Fit"
    margins: tuple = (0, 0, 0, 0)  # mm, top left bottom right, from sheet edge
    width: float = 100
    zoom: float = 1
    pan: tuple = (0.0, 0.0)  # -1..1 across available travel
    turns: int = 0

    def geometry(self, iw, ih):
        if self.turns % 2:
            iw, ih = ih, iw
        s = SIZES[self.size]
        if self.borderless and not s["bleed"]:
            raise ValueError("Borderless unavailable for this sheet")
        t, l, b, r = EXTENSIONS[self.extension] if self.borderless else s["edges"]
        w, h = s["w"], s["h"]
        area = (l, t, w - l - r, h - t - b)
        landscape = self.orientation == "Landscape" or (
            self.orientation == "Auto" and iw > ih
        )
        if landscape:
            w, h = h, w
            t, l, b, r = r, t, l, b
        if not all(math.isfinite(x) and x >= 0 for x in self.margins):
            raise ValueError("Invalid margins")
        mt, ml, mb, mr = [
            max(edge, round(mm * 100)) if mm else edge
            for edge, mm in zip((t, l, b, r), self.margins, strict=True)
        ]
        cw, ch = w - ml - mr, h - mt - mb
        if min(cw, ch) <= 0:
            raise ValueError("Margins leave no room for the photo")
        scale = {
            "Fit": min(cw / iw, ch / ih),
            "Fill": max(cw / iw, ch / ih) * self.zoom,
            "Width": self.width * 100 / iw,
        }[self.fit]
        if (
            not 0 < scale
            or not 1 <= self.zoom <= 5
            or not 1 <= self.width <= 1000
            or any(not abs(p) <= 1 for p in self.pan)
        ):
            raise ValueError("Invalid placement")
        pw, ph = iw * scale, ih * scale

        # Centre on the visible sheet inside the margins. The printer's
        # asymmetric overhang is extra raster space, not visible paper.
        def position(start, end, length, photo, offset):
            low = max(0, start)
            high = length - max(0, end)
            if high <= low:
                raise ValueError("Margins leave no visible image")
            return (low + high - photo) / 2 + offset * max(photo, high - low) / 2

        x = position(ml, mr, w, pw, self.pan[0])
        y = position(mt, mb, h, ph, self.pan[1])
        return Geometry(
            area,
            landscape,
            (w, h),
            (l, t, w - l - r, h - t - b),
            (ml, mt, cw, ch),
            (x, y, pw, ph),
            2540 / scale,
        )


@dataclass(frozen=True)
class Geometry:
    area: tuple  # printer coordinates in 0.01 mm
    landscape: bool
    sheet: tuple
    raster: tuple  # remaining rectangles in preview orientation
    clip: tuple
    photo: tuple
    ppi: float

    def travel(self, axis):
        start = self.clip[axis]
        visible = min(self.sheet[axis], start + self.clip[axis + 2]) - max(0, start)
        return max(visible, self.photo[axis + 2]) / 2

    @property
    def white_edges(self):
        for i, length in enumerate(self.sheet):
            for rect in (self.photo, self.clip):
                if rect[i] > 0.01 or rect[i] + rect[i + 2] < length - 0.01:
                    return True
        return False

    @property
    def pixels(self):
        return tuple(v * 600 // 2540 for v in self.area[2:])


def validate_job(paper, layout):
    paper.validate()
    if paper.feed == "MANUAL03" and not SIZES[layout.size]["manual"]:
        raise ValueError("This sheet is too small for manual feed")

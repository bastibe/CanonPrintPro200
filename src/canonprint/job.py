import time
from pathlib import Path
from tempfile import NamedTemporaryFile

from .ivec import JOB_ID, _cmd, _el, start_job
from .model import MEDIA, SIZES, validate_job
from .raster import EXIT, encode, planes
from .render import load, strips


def cmd(op, **fields):
    body = _el("ivec:jobID", JOB_ID)
    for k, v in fields.items():
        if k == "color_adjustment":
            body += (
                "<ivec:color_adjustment>"
                + "".join(
                    f'<ivec:color_adjustment_item name="{item}">0</ivec:color_adjustment_item>'
                    for item in [
                        "cyan",
                        "magenta",
                        "yellow",
                        "brightness",
                        "contrast",
                        "tone_x",
                        "tone_y",
                    ]
                )
                + "</ivec:color_adjustment>"
            )
        else:
            body += _el("ivec:" + k, v)
    return _cmd(op, "print", body, vcn=False)


def configuration(p, l, g):
    x, y, w, h = g.area
    return cmd(
        "SetConfiguration",
        inputbin="inputbin_p1" if p.feed == "AUTO" else "inputbin_p2",
        papertype="custom-media-type-canon-custom",
        custom_papertype=MEDIA[p.media]["uuid"],
        printquality=p.quality,
        print_purpose="photo",
        printcolormode="color",
        printcolormode_intent="pro" if p.mode == "Printer" else "none",
        color_adjustment=True,
        papersize=SIZES[l.size]["tag"],
        printarea_left=x,
        printarea_top=y,
        printarea_width=w,
        printarea_height=h,
        borderlessprint="ON" if l.borderless else "OFF",
        dryingtime_between_pages="auto",
        grayscale_through_mode="OFF",
    )


def write(out, path, paper, layout, progress=lambda n: None):
    validate_job(paper, layout)
    image = load(path)
    g = layout.geometry(image[0].width, image[0].height)
    out.write(start_job())
    out.write(
        cmd(
            "SetJobConfiguration",
            datetime=time.strftime("%Y%m%d%H%M%S"),
            paper_size_detection="auto",
        )
    )
    out.write(configuration(paper, layout, g))
    rows = planes(strips(image, paper, layout, g, progress))
    for block in encode(rows, g.pixels[0]):
        out.write(
            cmd(
                "SendData",
                format="SGRaster",
                datasize=len(block),
                **{"continue": "OFF" if block == EXIT else "ON"},
            )
        )
        out.write(block)
    out.write(cmd("EndJob", impression_num=1) + b"\0")
    progress(100)
    return g


def export(dest, *args):
    dest = Path(dest)
    if dest.suffix != ".job":
        raise ValueError("Use a .job destination")
    with NamedTemporaryFile(dir=dest.parent, delete_on_close=False) as out:
        g = write(out, *args)
        out.flush()
        dest.hardlink_to(out.name)
    return g

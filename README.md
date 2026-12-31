# CanonPrint PRO-200

**Based on [canoptic-vis/canon-pro300-linux](https://github.com/canoptic-vis/canon-pro300-linux)
and the [PRO-200 adaptation](https://github.com/bastibe/canon-pro300-linux/tree/pro200).**

CanonPrint is a personal Linux project written by a large language model (LLM).
It prints one photograph per sheet
on the Canon PIXMA PRO-200. It combines paper presets, ICC colour management
and 12-bit SGRaster output. It is independent of Canon.

![CanonPrint showing a bordered 4×6 photo with the Hahnemühle Photo Luster preset](docs/canonprint.png)

CanonPrint adapts the driver's IVEC job commands and CHMP printer communication
and uses the PRO-200 paper and media data from that work. It prints directly
over the network. Preview, soft proofing and job export work offline.
Sending a photo requires explicit confirmation.

## Run from source

You need Python 3.12 or newer, [uv](https://docs.astral.sh/uv/), make,
GCC or Clang, the Little CMS 2 runtime (`liblcms2.so.2`) and the system
libraries for Qt on Wayland or X11. The `make` step builds the small C
encoder alongside the Python code.

    git clone https://github.com/bastibe/CanonPrintPro200.git
    cd CanonPrintPro200
    uv sync --locked
    make
    .venv/bin/canonprint

To open a photograph with the reference layout, run

    .venv/bin/canonprint photo.jpg --size 4x6 --borderless --fit Fill

Run the offline tests with `.venv/bin/pytest -q`. Optionally run
`make desktop` to add a user-local launcher for this checkout.

The app prefers Wayland when WAYLAND_DISPLAY is set. X11 needs Qt's xcb
runtime dependencies. Discovery optionally uses ippfind. A manual hostname
or IPv4 address works without it. No CUPS queue or Windows installer is needed.

## One photograph per page

Open or drop one RGB JPEG, TIFF or PNG anywhere on the window. EXIF orientation is applied first.
The renderer accepts 8 or 16 bits per channel, flattens transparency on
white, resizes with Lanczos3 and processes RGB16 strips before 12-bit output.
There is no sharpening stage.

* Choose a paper preset, then a size and orientation. Auto follows the rotated photo.
* Fit starts at a scale that fits the entire image. Fill covers the available rectangle and
  permits zooming. Width sets the physical photo width before clipping.
  Drag freely in either direction, or use Centre to align with the visible sheet inside the margins. Moving the image can crop it or expose white edges. The dimensions below the preview
  describe the scaled photograph, including any parts that get cropped.
* Margins are in millimetres from the visible sheet edges. Zero uses the
  printer limit, including overhang in borderless mode. Positive margins
  reserve whitespace. A dotted line shows the printable limit on bordered
  pages. A dashed line marks the sheet edge on borderless pages. Use Fill
  with zero margins for full coverage.
* Standard extension matches the measured 4x6 geometry. Small and Medium
  are estimates. None removes overhang and can leave white slivers. The
  same offsets are used for other sizes provisionally. Large is omitted
  pending measurement.
* Soft proof converts the preview into the selected paper profile and back
  to sRGB. It assumes an sRGB display and does not simulate paper illumination.
  It never changes output pixels.

## Paper recipes

The built-in Hahnemühle Photo Luster recipe uses Photo Paper Pro Platinum,
Top feed, High, relative colorimetric and black point compensation. It looks
for HFAPhoto_CanPro200_PK_HahnemuhlePhotoLuster.icc in
~/.config/darktable/color/out. Canon presets look for their installed ICC
files in /usr/share/color/icc/canon-pro200 and default to Printer mode if
absent. No ICC files or photographs are bundled.

For a new third-party stock, follow the paper supplier's recommendation for
base media, feed and quality. Choose ICC, select the matching RGB printer
profile and set intent and black point compensation. Save as a new TOML file.
The filename becomes the preset name. Load TOML imports an existing recipe.
Saved and imported paths are remembered locally. If moving a recipe to
another computer, adjust its profile path. A recipe never sets sheet size,
crop, margins or extension. Changing base media alone keeps the chosen
profile, so check that pairing before printing.

ICC mode uses Little CMS with the embedded profile (untagged input is assumed
sRGB) and disables printer correction. Printer mode converts input to sRGB
and requests Canon matching. Unmanaged bypasses both, for diagnostic use.
Only 600 dpi RGB12 photo modes are offered. The catalog checks media/feed,
quality, small manual-feed sheets, and borderless availability by size.
It does not establish that every stock is safe for every layout. Check
the paper manufacturer's instructions, particularly for heavy stocks.

## Offline export and direct printing

    .venv/bin/canonprint --list
    .venv/bin/canonprint photo.jpg --preset paper.toml --size A4 --fit Fit --margin 12 --export proof.job

Save job writes a complete unencrypted IVEC stream to a new .job file.
It contains the photograph. Existing destinations are refused. This is
printer input, not a document to open in a print dialog.

Discover requests local IPP advertisements. Check status requests Canon
status and displays reported inks and trays. Use only a trusted LAN and
verify the printer address yourself. The protocol is unencrypted and
capability checks cannot authenticate the model. Print requires a separate
confirmation for one sheet. Rendering runs first and can be cancelled.
The app then checks idle state and SGRaster capability over HTTP port 80.
Check status shows ink gauges and registered tray details. Differences from
the last reported registration are advisory in the print confirmation.
They do not change your selected paper or prevent submission. Printer-side
checks remain under the control of the printer. After transmission begins on TCP 9100, use
the printer panel to stop the job. No retries occur. Sent means the bytes
were handed to the socket, not that a physical print succeeded.

## Validation and provenance

The offline tests use synthetic photos, Qt offscreen and loopback sockets.
The independent decoder in canon-pro300-linux/tools/decode_sgraster.py
can read exported jobs. Before the visible-sheet centering update, a local comparison used the same 1620 × 1080 JPEG
and installed Hahnemühle profile as Canon Professional Print & Layout.

* Re-encoding the decoded Mac planes reproduced the 19,024,164-byte
  SGRaster payload exactly, with 294 data blocks. The full job wrapper
  differs, including Linux host identity, timestamp and job description.
* Rendering from the JPEG yielded the same SetConfiguration elements,
  values and ordering, and a 2488 × 3710 raster at 600 dpi. Mean absolute
  RGB channel differences against the Mac raster were 2.38, 1.87 and 1.87
  on a 0–255 scale. These are printer RGB values, not perceptual colour
  differences. In a subsequent physical comparison on the PRO-200,
  the photographer found the Linux and macOS prints visually identical.
  This result applies to the tested photograph, paper and settings.

GPL-3.0-or-later. The IVEC and CHMP primitives in ivec.py are adapted from
canon-pro300-linux under GPL-2.0-or-later. The checked-in device table
contains geometry and protocol facts. Regenerate it with

    .venv/bin/python tools/catalog.py ../canon-pro300-linux

The other repository and personal reference captures are not runtime
dependencies.

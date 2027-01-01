# CanonPrint PRO-200

**Based on [canoptic-vis/canon-pro300-linux](https://github.com/canoptic-vis/canon-pro300-linux)
and the [PRO-200 adaptation](https://github.com/bastibe/canon-pro300-linux/tree/pro200).**

CanonPrint is a personal Linux project written by a large language model (LLM).
It prints one photograph per sheet on a networked Canon PIXMA PRO-200. You can
preview the crop, save settings for each paper and print with an ICC profile.
This project is independent of Canon.

![CanonPrint showing a bordered 4×6 photo with the Hahnemühle Photo Luster preset](docs/canonprint.png)

## User manual

[Install](#installation) · [First print](#your-first-print) · [Paper presets](#paper-presets) ·
[Layout](#sheet-and-placement) · [Colour](#colour-management) ·
[Printer](#printer-and-job-status) · [Command line](#command-line) ·
[Troubleshooting](#troubleshooting) · [Updates](#updates-and-removal)

CanonPrint sends jobs directly to the printer. You don't need a CUPS queue,
the original driver project, a Windows installer or Darktable. You can work
offline until you're ready to check the printer or send a job.

## Installation

### 1. Install the prerequisites

Run CanonPrint from a Git checkout. You'll need Git, [uv](https://docs.astral.sh/uv/getting-started/installation/),
Python 3.12 or newer, Make, a C compiler, Little CMS 2 and a Linux desktop
with Wayland or X11. The Python dependencies include Qt through PySide6,
NumPy and libvips through pyvips. The build compiles a small C encoder for
Canon's 12-bit raster format.

On a Debian or Ubuntu desktop, install the build tools and runtime libraries
from a terminal.

```sh
sudo apt install git build-essential liblcms2-2 libgl1 libegl1 libxkbcommon0
```

For optional printer discovery, install `cups-ipp-utils` for its `ippfind`
command. You can skip it and enter the printer's address by hand.

```sh
sudo apt install cups-ipp-utils
```

If `uv --version` fails, follow the [uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/)
and open a new terminal. If you need a compatible Python, run
`uv python install 3.12`.

### 2. Download, build and launch

Run these commands as your normal user in the directory where you want
to keep the project. The first setup needs internet access.

```sh
git clone https://github.com/bastibe/CanonPrintPro200.git
cd CanonPrintPro200
uv sync --locked
make
.venv/bin/canonprint
```

`uv sync` creates a private Python environment in `.venv`. The `make` step
builds `src/canonprint/_sg.so`. Keep the checkout in place. All commands
below assume you're in the `CanonPrintPro200` directory.

**Already installed?** Launch again with `.venv/bin/canonprint`. To add
**CanonPrint PRO-200** to your desktop's application menu, run
`make desktop` once. The launcher points to this checkout.

### 3. Check the installation offline

Run `.venv/bin/canonprint --list` to see the built-in presets and sheet sizes.
For a more complete check, run `.venv/bin/pytest -q`. The tests use synthetic
photos and a simulated printer on the local machine.

## Your first print

This walkthrough makes a bordered 4×6 print. You can stop after step 4
to try the entire rendering process without using paper or ink.

1. **Open a photo.** Click **Open photo…**, press **Ctrl+O** or drop one
   local JPEG, TIFF, PNG or SVG anywhere on the window. Export a RAW file
   from your photo editor first. Embed the image's colour profile if possible.
2. **Choose the paper.** Select the stock you're using under **Paper preset**.
   The initial Hahnemühle preset needs a [separate ICC profile](#paper-presets).
   If you're using Canon paper without a profile, select the matching Canon
   preset and set **Colour → Managed by** to **Printer**.
3. **Set the layout.** Under **Sheet**, choose **4x6**, **Auto** and leave
   **Borderless** unchecked. Under **Placement**, choose **Fit**, set all
   margins to zero and click **Centre**. Check the preview and the dimensions
   below it. Zero keeps the printer's minimum margins.
4. **Optional offline check.** Click **Save job…** and choose a new filename
   ending in `.job`. This renders the same type of data that would be sent
   to the printer. It does not send anything. You can print later from the
   open photo without saving a job first.
5. **Connect.** Scroll to **PRO-200** at the bottom of the right panel.
   Click **Discover** and choose the printer, or enter its hostname or
   IPv4 address. Click **Check status**. Verify the destination, load the
   selected paper in the indicated feed and check the printer panel.
6. **Print one sheet.** Click **Print…**. Review the address, photo, paper,
   size, quality and colour settings. **Cancel** returns to the layout.
   **Yes** starts rendering and sends the job when the printer is ready.

## Paper presets

A preset answers the question “How should I print on this paper?” It stores
the base medium, feed, quality, colour mode, ICC path, rendering intent and
black point compensation. You can use one preset for several sheet sizes.
Size, orientation, borderless extension, margins and cropping stay with the
current layout.

### Set up third-party paper

1. Obtain the manufacturer's **RGB printer profile for the PRO-200 and
   the exact paper**. Extract the `.icc` or `.icm` file to a permanent
   folder in your home directory. Read the supplier's printing instructions.
2. Start from a similar preset. Set **Base media** to the Canon medium the
   supplier specifies. This controls the printer's treatment of the paper.
   It may have a different name from the paper in the box.
3. Choose **Feed** and **Quality** after selecting the base medium. Changing
   the medium resets those choices and keeps the existing profile path.
4. Under **Colour**, choose **ICC**, click **…** beside **Profile** and
   select the downloaded file. Check **Intent** and **Black point compensation**.
5. Under **Paper preset**, click **Save as…** and give the file a descriptive
   name such as `Photo Luster High.toml`. The filename becomes the preset name.

When you close the window, CanonPrint remembers the printer address, paper
and colour settings, sheet size, borderless options, orientation, scale and
margins. It restores even unsaved changes without writing to your preset file.
The photo, rotation, pan and soft proof reset on startup. Explicit launch
options override the remembered settings. Command-line exports always use
the documented defaults for unspecified options.

**Modified preset** means the controls differ from the selected preset.
Save your changes before choosing another preset. **Load TOML…** opens a
saved preset. CanonPrint remembers saved and imported file paths. A TOML file
contains a reference to the ICC file. When moving a preset, copy the ICC file
too and correct its path in the TOML file before loading it.

### Example: Hahnemühle Photo Luster

These are the settings used for the comparison with Canon Professional
Print & Layout on macOS.

| Control | Setting |
| --- | --- |
| Base media | Photo Paper Pro Platinum |
| Feed / Quality | Top feed / High |
| Managed by | ICC |
| Profile | `HFAPhoto_CanPro200_PK_HahnemuhlePhotoLuster.icc` |
| Intent | `relative` |
| Black point compensation | On |
| Sheet / Placement | 4×6, Borderless, Standard, Fill, 100% zoom |

The example preset looks in `~/.config/darktable/color/out/`. You can
browse to another location and save your own preset. Canon presets look
in `/usr/share/color/icc/canon-pro200/` and start in **Printer** mode if the
corresponding file is absent. No ICC profiles are bundled.

## Sheet and placement

**Orientation** controls the sheet. **Auto** follows the photo after EXIF
orientation and any additional **Rotate 90°** turns. Rotation also recentres
the photo. The preview shows the sheet dimensions along its lower edge.

| Goal | Controls | What to check |
| --- | --- | --- |
| Keep the whole photo | Bordered, **Fit**, **Centre** | Different aspect ratios leave extra space on two sides. |
| Print edge to edge | **Borderless**, **Standard**, **Fill**, zero margins | Keep important details inside the dashed line. |
| Make a tighter crop | **Fill**, increase **Zoom** from 100% up to 500%, then drag | The part outside the sheet won't appear on paper. |
| Print at a measured size | **Width**, then enter **Photo width** in mm | Height follows the aspect ratio. Check for clipping. |
| Leave space for a signature | Clear **Link margins** and increase the bottom margin | Click **Centre** to centre within the remaining space. |

Drag in either direction to reposition the image. **Centre** resets the
offset without changing zoom or margins. The size below the preview is the
scaled photo size *before* clipping. For example, a 3:2 landscape photo at
120 mm wide is 80 mm high. If you want all 120 × 80 mm on paper, make sure
that rectangle fits inside the printable area.

### Margins and borderless extension

The **two-tone dashed line** marks the physical paper edge in both modes.
On a bordered sheet, the **dotted line** marks the printer's printable limit.
Margins are measured from the sheet edge in millimetres. A requested margin
smaller than the printer's minimum uses that minimum. **Link margins** changes
all four together. Clear it to adjust top, bottom, left and right separately.

On a borderless sheet, the preview can show image content beyond the dashed line. This extra image helps
cover the edges if the paper shifts slightly. A zero margin allows extension.
A positive margin reserves white space on that side.

| Extension | Effect |
| --- | --- |
| **Standard** | Start here. Based on the measured 4×6 Canon job. |
| **Medium** or **Small** | Reduce overhang to retain more of the frame. These offsets are estimates. |
| **None** | Stop at the sheet edge. Small feed variations can leave white slivers. |

Other sizes currently use the same offsets as 4×6. **Large** is unavailable.
The app checks sheet support for borderless printing and rejects some
incompatible feed and size combinations. Check the paper supplier's margin
and feed requirements as well, especially for heavy and fine-art papers.

### Read the summary below the preview

- **ppi** measures source pixels per inch at the chosen print size.
  **Low source resolution** appears below 200 ppi. Use a smaller print,
  reduce zoom or export a higher-resolution photo.
- **600 dpi / RGB12** describes the raster sent to the printer. Enlarging
  a low-resolution image to this raster cannot restore missing detail.
- **Cropped** means the image extends beyond the layout rectangle. In
  borderless mode, also check the dashed line for content lost to overhang.
- **White edges on sheet** means part of the borderless sheet is uncovered.
  Try **Fill**, zero margins and **Centre**. Increase zoom if needed.

## SVG artwork

Open a self-contained SVG just like a photo. Use **Width** to set an exact
print width in millimetres. **Fit** and **Fill** scale the artwork to the
available area. CanonPrint renders the SVG directly at the selected print
size at 600 dpi, independently of the preview. It treats the result as sRGB,
flattens transparency onto white and skips photographic sharpening.

For SVG jobs, the first half of the progress bar covers rasterizing the
visible artwork once in memory. The second half covers colour conversion
and job encoding. A full A3 sheet needs about 199 MiB for the RGB buffer,
plus memory for the SVG, embedded images and processing.

Embed linked images and install the fonts used by the artwork, or convert
text to paths. Embedded bitmaps still have their original resolution.

## Colour management

The image loader accepts 8- and 16-bit RGB, applies EXIF orientation and
flattens transparency onto white. Untagged input is assumed to be sRGB.
When shrinking a photo for ICC or Printer output, CanonPrint averages in
linear light with a triangular filter. The preview uses the same reduction
method. Native-size images bypass resizing. For any enlargement, CanonPrint uses
linear-light bicubic interpolation followed by masked luminance sharpening
at 1.86 cycles/mm with 30% nominal gain. The mask reduces sharpening in
smooth areas and at strong edges. The preview omits output sharpening.
Unmanaged mode keeps its previous
encoded-value resampling for diagnostics.

For a normal ICC workflow, export with the source colour profile embedded
and let CanonPrint perform the printer conversion once.

| Managed by | When to use it | Processing |
| --- | --- | --- |
| **ICC** | You have a profile for this printer and paper. | Little CMS converts to the selected printer profile. Printer colour correction is disabled. |
| **Printer** | You want Canon matching without a paper ICC file. | CanonPrint converts to sRGB and requests printer colour matching. |
| **Unmanaged** | You are testing prepared RGB values. | Bypasses the application colour transform and disables printer correction. |

In **ICC** mode, start with the paper supplier's recommended intent.
**relative** with black point compensation is a useful starting point.
Try **perceptual** for colours outside the printer's range. The result
depends on the profile. **absolute** and **saturation** are also available.
Black point compensation maps dark tones to the paper's available black.

**Soft proof · sRGB display** previews the conversion to the paper profile
and back to sRGB. Toggle it to compare with the original preview. It assumes
an sRGB display and cannot predict the viewing light or surface texture.
If **Refresh soft proof** appears, switch proofing off and back on.
Proofing never changes the print.

## Printer and job status

Use a trusted local network. The protocol is unencrypted and a capability
check cannot authenticate the printer model. **Discover** searches local
IPP advertisements. For a manual connection, enter just a hostname or IPv4
address, without a URL scheme, port or queue name.

**Check status** shows the printer state, ink levels and registered trays.
It is a snapshot. Click again after changing paper. The registration is
advisory. For example, the printer may report Pro Luster while a third-party
preset requests Pro Platinum. Check the actual stock and the supplier's
instructions. CanonPrint uses your selection and leaves the printer's own
mismatch settings alone.

After confirmation, CanonPrint renders locally, checks the idle state and
SGRaster support over HTTP port 80, then sends one job over TCP port 9100.

- **Rendering** — Click **Cancel** to stop before transmission.
- **Sending** — Use the printer panel to stop the job.
- **Sent** — The computer finished sending bytes. Check the printer for
  physical completion. If the connection breaks, inspect the printer before
  trying again. CanonPrint does not retry automatically.

## Command line

Run `.venv/bin/canonprint --help` for all options and
`.venv/bin/canonprint --list` for exact built-in names and sheet identifiers.
Names are case-sensitive. Quote names containing spaces. Replace `photo.jpg`
with the path to your image.

Open the window with a 4×6 borderless layout and a Canon paper preset.

```sh
.venv/bin/canonprint photo.jpg --preset "Photo Paper Pro Luster" \
    --size 4x6 --borderless --fit Fill
```

Export an A4 job with 12 mm margins using a saved preset, without opening
the window or contacting a printer.

```sh
.venv/bin/canonprint photo.jpg --preset "Photo Luster High.toml" \
    --size A4 --fit Fit --margin 12 --export proof.job
```

| Option | Values |
| --- | --- |
| `--preset` | Built-in name or TOML path. Defaults to Hahnemühle Photo Luster. |
| `--size`, `--orientation` | Sheet identifier, then `Auto`, `Portrait` or `Landscape` for orientation. Defaults are `4x6` and `Auto`. |
| `--borderless`, `--extension` | Enable borderless printing and optionally choose `Standard`, `Medium`, `Small` or `None`. |
| `--fit`, `--width` | `Fit` (default), `Fill` or `Width`. Use `--fit Width --width 120` for 120 mm. |
| `--rotate`, `--margin` | Rotate by 0, 90, 180 or 270 degrees. Margin is in mm on all sides. |
| `--export` | Write a new `.job` file and exit. Existing files are refused. |

**Save job…** and `--export` produce an unencrypted IVEC stream containing
the photograph. Treat it as private. It is raw printer data. To edit or
reprint, reopen the original photo and preset. There is no command-line send
option.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `uv`, `make` or `cc` missing | Check the prerequisites. For Clang, run `make CC=clang`. |
| Encoder missing or incompatible | Run `make -B` in the checkout to rebuild for this machine. |
| Qt reports a missing platform plugin | Check the desktop session. On X11, check the xcb libraries listed below. |
| Blank preview or “Choose an installed RGB printer profile” | Check the profile path under **Colour**. Choose the correct ICC file or switch to **Printer**. |
| **Save job…** and **Print…** disabled | Open a supported photo, then read the message below the preview. Check margins, paper feed and profile. |
| Only **Print…** disabled | Enter a printer address in the **PRO-200** section at the bottom of the sidebar. |
| Discovery returns nothing | Enter the printer's IPv4 address manually. Check that the printer is awake and reachable on the same network. |
| Printer busy or status unavailable | Check its panel and any active jobs. Confirm the address and access to ports 80 and 9100. |
| Unexpected colours | Check the source profile, base medium, quality and output profile. Avoid applying the printer profile in both the editor and CanonPrint. |
| Preset missing after restart | Check that both the TOML file and its referenced ICC file still exist. Load it again with **Load TOML…**. |

CanonPrint prefers Wayland when available. On a Debian or Ubuntu X11 desktop
with missing Qt xcb dependencies, these packages cover common missing libraries.

```sh
sudo apt install libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxkbcommon-x11-0
```

## Updates and removal

To update an unmodified checkout, close CanonPrint and run these commands
from the project directory.

```sh
git pull --ff-only
uv sync --locked
make
```

If you move the checkout, recreate the virtual environment and rerun
`make desktop` to update the launcher. To remove the app, keep any personal
presets and profiles you want, then remove the checkout and, if installed,
`~/.local/share/applications/canonprint-pro200.desktop`. No printer queue
needs to be removed.

## Validation and provenance

CanonPrint adapts the original driver’s IVEC job commands and CHMP printer
communication and uses the paper and media data from the PRO-200 adaptation.

The offline tests use synthetic photos, Qt offscreen and loopback sockets.
The independent decoder in `canon-pro300-linux/tools/decode_sgraster.py`
can read exported jobs. Before the visible-sheet centering update,
a local comparison used the same 1620 × 1080 JPEG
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

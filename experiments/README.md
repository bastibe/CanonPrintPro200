# Output detail experiments

Run from the repository root with the usual editable environment. No printer
connection, driver installation or job generation is involved.

    .venv/bin/python experiments/print_detail.py
    .venv/bin/python experiments/response.py
    .venv/bin/python experiments/viewing.py /path/to/printer.icc

Optionally add `--photo /path/to/photo.jpg` to the first command for an
embedded-profile RGB photo. The sample regions assume the 1620×1080 church
composition. The private output in `.private/detail/crops.png` shows
unmodified resize, protected mid and protected fine, left to right, at
2.3×. The display conversion uses sRGB. No paper simulation is applied.
The CSV files and response plot are in the same ignored directory.

## Method

The synthetic fixtures use floating-point linear light. The photograph
uses Little CMS via libvips to obtain floating-point XYZ, then resizes
before adding detail in Y and scaling XYZ together. The preview limits
the scale factor to 0.75–1.25 at very dark or extreme pixels. The
reported correction statistics precede that limit. A production path
would still need out-of-gamut handling and consistent preview and export.

Use a difference of two Gaussian filters, sigma 1.5 and 4.5 pixels at
600 ppi for mid, or 0.55 and 1.65 for fine. Normalise by the continuous
peak response. For each pixel, measure the local RMS of the band and
the broader residual (input minus coarse blur), both relative to the
coarse signal plus 0.025 of reference white. The former raises gain above
a 1.5% floor and the latter suppresses it at high contrast (14% knee).
The floors are heuristics. Neither estimates camera noise. There is no
paper inversion, global tone curve or viewing-distance adaptation.

The bench reports RMS including any nonlinear products. For precise
sinusoidal measurements use response.py, which projects onto the input
frequency over an integral number of periods after trimming the edges.
Its gain includes resampling. The graph uses 10% Michelson contrast at
Y=0.3. The 8% and 15% labels are nominal peak gains before masking.
At 30 cm, multiply cycles/mm by 5.24 for cycles/degree.

## Observations with libvips 8.18.8

* At 1.77 cycles/mm, 0.6× Lanczos3 gives amplitude ratios of 1.001,
  1.070 and 1.131 for resize alone, mid 8% and mid 15%. At 2.3× the
  corresponding bicubic results are 0.984, 1.053 and 1.112.
* At 2:1 reduction, 2% white noise increases in RMS by 0.018% with
  protected mid 15%, versus 0.918% for protected fine 15%, relative to
  resized noise. At 2.3× enlargement, these become 1.283% and 3.240%.
  Interpolation correlates noise. Grain and JPEG artefacts need separate tests.
* Across the sampled phases of one slanted 0.1 to 0.8 step at 2:1,
  Lanczos3 alone overshoots by 9.30% of step height, rising to 9.37%
  with protected mid 15% or 12.61% without masking. A triangular
  resampler starts at zero but retains more aliased energy. These are
  pre-clipping results for this edge, not universal bounds.
* The Hahnemühle Photo Luster profile round trip retained about 70%,
  97% and 99% of neutral contrast at Y=0.01, 0.18 and 0.5. This uses
  relative colorimetric with BPC into device RGB and reads XYZ back
  without undoing black point compensation. The optional 1% additive
  veil is an illustrative assumption. No spatial MTF or human observer
  is encoded in these measurements.

The starting candidate for a controlled viewing comparison is mid 8%.
No conclusion about perceived sharpness follows from digital tests alone.
Keep size, illumination and viewing distance fixed and randomise crop order
when comparing the unmodified linear resize, mid and fine variants.

## Matched 4×6 proof sheets

    .venv/bin/python experiments/proofs.py experiments/*2768*.jpg

This offline command expects the full-resolution 7551 × 5036 tagged church
JPEG. Use `--center 0.465 0.577` to specify the crop centre in fractional
image coordinates. The default is centred between tree and tower. Each
panel covers 1656 × 1000 pixels (70.1 × 42.3 mm at 600 ppi) from a full
Standard borderless Fill render. Processing includes 80 pixels of context
before cropping. The sheets themselves are bordered so labels survive.

* S compares linear Lanczos3 with three masked detail bands at nominal
  0.93, 1.86 and 3.72 cycles/mm. The original gate largely rejected the
  church texture. This discrimination test uses 30% nominal gain, soft
  suppression based on band energy, a 5×5 luminance extrema constraint
  and a ±25% limit on multiplicative correction. This is intentionally
  stronger than the initial 8% candidate.
* R compares encoded Lanczos3, linear Lanczos3, linear triangular filtering
  and linear Lanczos3 constrained to the per-channel extrema of a 3×3
  neighbourhood of the triangular result. No sharpening is applied.

Each sheet has its own deterministic permutation. Before reading the keys,
rank A–D at normal viewing distance, allowing ties. Then inspect stonework,
leaves, the roof silhouette and sky for halos or false texture. Compare
the common unsharpened linear reference across sheets after unblinding.

Use the 16-bit tagged TIFFs in `.private/proofs/` with 4x6, bordered,
Auto, Fit, zero added margins and no rotation. The generator verifies
pixel identity through the layout stage. JPEGs are only layout previews.
The generator replaces the TIFFs, previews and key files on each run.
It never sends a job or updates previously exported .job files.

### Sheet T

Run `.venv/bin/python experiments/proofs.py --triangle experiments/*2768*.jpg`
to generate T alone. It uses the same crop and layout as R. All panels use
linear-light triangular downsampling. Compare the untreated reference with
0.93 cycles/mm at 30% and 50% nominal gain and 0.46 cycles/mm at 30%.
The gain is applied before the local extrema and multiplicative limits.
The independently shuffled key is saved in `.private/proofs/T-key.txt`.

### Sheet U3

Run `.venv/bin/python experiments/enlarge.py experiments/2026-11-06-DSCF3230_4.jpg`.
The default target is A3 landscape, borderless Standard Fill. DSCF3230
scales from 7723 × 5149 to 10655 × 7104 before clipping. The 4×6 bordered
proof contains four identical 70.1 × 42.3 mm regions at the full A3 scale.
Use `--center X Y` to change the fractional crop centre. The earlier
small-image test is available with `--size 4x6 --center 0.465 0.577`
and uses the separate U filename and key.

Compare the current
encoded bicubic resize with linear-light bicubic, triangle and Lanczos3.
The last uses a separate six-tap separable implementation since libvips
resize switches to bicubic for Lanczos enlargement. No sharpening is used.
The layout, private outputs and blind assessment procedure match sheet T.

### Sheet U6

    .venv/bin/python experiments/enlarge.py experiments/2026-05-26-DSCF1039_2.jpg --size A3+ --crop24 --center .595 .410

The central 6000 × 4000 pixels simulate a 24 MP original without prefiltering.
The coordinates refer to the full input, keeping the centre of U5. At A3+
(329 × 483 mm), borderless Standard Fill gives a 11790 × 7860 image before
clipping, a 1.965× enlargement. The four independently shuffled crops on
the 4×6 proof use the same interpolators as U5. No sharpening is applied.

### Sheet U7

    .venv/bin/python experiments/enlarge.py experiments/2026-05-25-R0001174_2.jpg --size A3+ --portrait-panels --center .458 .631

Use the full 5960 × 3973 image for A3+ Standard borderless Fill. Portrait
panels cover 1040 × 1610 raster pixels each, keeping the statue and both
tiers of arches in the comparison. The sheet itself remains bordered 4×6.

### Sheet U10

Run `.venv/bin/python experiments/station.py --sharpen` for the same station
crop as U9. Each panel starts with linear-light bicubic enlargement at
A3+ scale. Compare the untreated reference with the three masked bands
from sheet S at 30% nominal gain. The 80-pixel context is removed after
filtering. The independently shuffled key stays in the private directory.

### Sheet U11

Run `.venv/bin/python experiments/station.py --magic` to replace only the
0.93 cycles/mm panel of U10 with linear-light Magic Kernel Sharp 2013.
The separable reconstruction uses a quadratic B-spline with the discrete
[-1, 6, -1]/4 prefilter, following [Costella](https://johncostella.com/magic/mks.pdf).
No additional output sharpening is applied to that panel. The seed and
remaining crops are unchanged, so do not reveal either key before judging.

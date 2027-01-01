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

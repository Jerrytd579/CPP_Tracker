# Validation record — CPP Tracker 0.2.0

## Environment

- Python 3.12.16, Linux, offscreen Qt GUI.
- PySide6 6.12.1, opencv-python-headless 4.14.0.94, av 16.1.0, numpy 2.3.5.
- Hardware Windows camera testing and a Windows executable build were not performed.

## Automated checks

40 tests passed. They cover the following behaviors.

- Half-open shared boundaries, outside/lost states and invalid overlapping zones.
- Centroid segmentation for light/dark rats, empty-arena subtraction, stationary animals and multiple candidate objects.
- Exact fractional interval accounting, CSV exports and lost-capture gaps.
- Variable-frame-rate MP4 presentation timestamps, file duration, arbitrary start/end clipping, seek behavior, cancellation and preserved camera-gap sidecars.
- GUI setup, threaded analysis, interval-only replay that stops at its end, and invalidation after a setup edit.
- Live acquisition with a simulated camera, automatic stopping and all four export files.
- File finalization at the deadline even when a simulated camera read blocks.
- Brightness samples from original pixels, background-difference measurements, reversed drags, single-pixel clicks, sampled cutoff suggestions and overlapping brightness distributions.
- Sampling a frozen live-preview frame and using the mouse on the video with the mask previously enabled.
- White window, table and video surround. Click-to-jump detection sliders, exact values, odd-width filters, imported time ranges and live duration controls.
- Shared vertical and horizontal room edges, repair of a 0.400-second gap artifact, preserved Outside and Untracked classifications, snapping opt-out, redrawing and undo.
- Opening an earlier saved result, recovering its settings and time window, editing its rooms and rerunning. Reviewing an older background-based result and relinking the reference image.

Run `python -m unittest discover -s tests -v` to reproduce these checks. The command output is included in `tests/last_test_run.txt`.

## Independent synthetic-video comparison

The animation body-origin trajectory supplies independent labels; the image tracker is not used to make those labels.

| Measurement | Result |
|---|---:|
| Video duration | 90.000 s |
| Measured frame intervals | 2160 |
| Correct ordered room visits | 7 of 7 |
| Detected duration | 100.0% |
| Maximum visit-boundary error | 0.041667 s (one frame at 24 fps) |
| Mean distance from animation body origin | 2.813 px |
| 95th percentile distance | 3.315 px |
| Striped measured occupancy | 47.958333 s |
| Gray measured occupancy | 42.041667 s |
| Total measured occupancy | 90.000000 s |
| Analysis restricted to 10–70 s | 60.000000 s |

Run `python tools/validate_demo.py` to reproduce the comparison. Renderer origin and segmented centroid are different definitions of center, so a small spatial and transition-time offset is expected.

## Two-minute check on a real recording

We analyzed the first 120 seconds of Video 1 (preconditioning) from Urien et al., *Bio-protocol* (2017). This overhead 640 × 360 recording shows one rat and includes the original tracking overlays. [Publication](https://pmc.ncbi.nlm.nih.gov/articles/PMC5718366/) · [MP4 used for this check](https://cdn.ncbi.nlm.nih.gov/pmc/blobs/e891/8438376/7ee20ec6342a/BioProtoc-7-21-2595-m001-pmcvs_normal.mp4).

At 01:00 the selected body patch had a median of 160 over 238 pixels. The nearby floor patch had a median of 32 over 580 pixels. The sampler suggested 92 as the light-rat cutoff for these patches. The detector used a body area of 250–30,000 px² and a 7-pixel tail/noise filter.

We drew two rooms spanning y = 16–340, with the left room spanning x = 14–303 and the right room spanning x = 311–626. Applying **Snap selected edges** to the right room moved its left edge from x = 311 to x = 303. The video, tracking parameters and analyzed interval stayed the same.

| ROI layout | Left | Right | Outside | Outside visits | Total |
|---|---:|---:|---:|---:|---:|
| 8-pixel doorway gap | 66.00 s | 53.00 s | 1.00 s | 5 | 120.00 s |
| Shared edge | 66.00 s | 54.00 s | 0.00 s | 0 | 120.00 s |

Both runs accounted for all 3,000 frame intervals. The real-video check verifies the effect of changing a doorway boundary. Estimating tracking accuracy on research footage still requires independently scored centers or visits from the apparatus being used.

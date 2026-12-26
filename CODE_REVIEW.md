# CPP Tracker 0.2.0 code review

[User guide](README.md) · [Original source snapshot](https://github.com/Jerrytd579/CPP_Tracker/tree/4aa6b074c7914fca6789d295a5c1e189a7d5d842) · [Check an export](#check-an-export)

This review covers all 50 files in the original Windows archive. The source snapshot preserves the application, launchers, demo assets, test fixtures, test code, generation tools, dependency pins and original documentation. The findings describe the existing implementation. Suggested fixes below have **not** been applied to the tracker.

**Main finding.** A complete run on the synthetic video is reproducible. The highest-priority risks are in error recovery during recording and in exporting an earlier time window after the operator changes the controls. The main risk during saved review is a one-frame mismatch between an image and its overlaid measurement.

## Checks performed

| Check | Observed result |
| --- | --- |
| Archive import | All 50 staged files matched the ZIP entries byte for byte. The package contained 19 Python files, including tests and tools. |
| Windows environment | 64-bit CPython 3.12.10, Windows build 26300, pinned dependencies from [requirements.txt](requirements.txt). `pip check` reported no broken requirements. |
| Automated suite | All 40 tests passed with the Qt offscreen platform. Both camera tests used fake frames. |
| Full demo | 2,160 intervals, 90.000 s, seven ordered visits. All three regenerated tracker CSV files matched the originals byte for byte. Session and validation JSON matched as parsed data. |
| Independent comparison of the two frame tables | Equal lengths and matching start and end columns. Four room disagreements at 14.000000, 34.041667, 50.000000 and 75.000000 s. Maximum visit-boundary error 0.041667 s. |
| CLI crop from 10 to 70 s | 1,440 intervals, 60.000 s, five visits. Striped 26.958333 s and Gray 33.041667 s. |
| Additional checks | Generated and analyzed a one-second synthetic clip. Ran a separate one-second background-mode CLI analysis. Reopened the included session against decoded frame times. Simulated a detector error on the second camera frame. |
| Windows packaging | Ran the PyInstaller command from the build script with PyInstaller 6.22.3 in a separate copy. All 24 demo files were present. A `--demo` process loaded Qt, OpenCV and FFmpeg libraries and remained running for an eight-second offscreen startup check. |

The startup check does not establish that every packaged control works or that the build runs on another computer. This review did not operate a physical camera, render new Blender sprites, independently score experimental recordings or repeat the external real-video comparison in [VALIDATION.md](VALIDATION.md). The Linux test log and the earlier real-video observations there are historical.

## How data moves through the application

| Path | Implementation | Consequence |
| --- | --- | --- |
| Desktop file analysis | [MainWindow and AnalysisWorker](cpp_tracker/app.py#L170-L191) → [analyze](cpp_tracker/video.py#L74-L126) → [Detector](cpp_tracker/core.py#L81-L127) → [visits and export](cpp_tracker/core.py#L148-L215) | The worker processes source timestamps and reports progress to Qt. Display throttling does not skip analysis frames. |
| Command line | [CLI](cpp_tracker/cli.py#L9-L31) → same video and core functions | The scoring path is shared. Setup loading, defaults and metadata are handled separately. |
| Live capture | [Acquisition and recording](cpp_tracker/capture.py#L111-L209) → [live interval accounting](cpp_tracker/capture.py#L52-L59) and [timestamped writer](cpp_tracker/capture.py#L15-L49) → shared exporter | Original camera pixels drive the live score. The saved video is compressed. Reanalysis is a new measurement. |
| Review | [Open results](cpp_tracker/app.py#L724-L772) → [saved-sample lookup or detector preview](cpp_tracker/app.py#L633-L656) → [playback](cpp_tracker/app.py#L774-L836) | The table is rebuilt from saved intervals. Playback can show saved centroids, or a new measurement when the mask is enabled. |
| Synthetic comparison | [Animation trajectory](tools/generate_demo.py#L17-L48) → [labels and output](tools/generate_demo.py#L118-L139) → [validator](tools/validate_demo.py#L11-L40) | The labels originate independently of the detector. Both sides reuse the same exporter and visit grouping. |

Several choices make the results easier to inspect. The [geometry rules](cpp_tracker/core.py#L22-L54) give shared edges one owner. The [calibration functions](cpp_tracker/calibration.py) measure original pixels. File analysis accounts for the portion of each presentation interval inside the requested window. Visits preserve brief changes, and interval rows retain detection reasons. The application provides enough information to check timing independently of the display.

## Findings in priority order

### 1. A live detection failure can count the last interval twice

**High impact on affected partial sessions. Reproduced with a fake camera.** The [recording loop](cpp_tracker/capture.py#L181-L191) writes and appends the previous frame before detecting the current one. If detection raises, `previous` still points to the frame already committed. [Error cleanup](cpp_tracker/capture.py#L202-L206) calls [`_finish`](cpp_tracker/capture.py#L86-L108), which tries to commit it again.

Using the existing [FakeCamera](tests/test_capture.py#L13-L22), the first detection succeeded and the second raised a synthetic error. The export contained the same interval twice, both from 0.000000 to 0.016000 s. It reported 0.032 s of analysis for 0.016 s of elapsed time. The precise timing depends on scheduling. The duplication is the defect. Normal completed demo and simulated deadline runs did not exhibit it.

**For existing recordings**, inspect `stop_reason` and the frame interval order. Quarantine overlapping exports. Keep the original files intact. Inspect the MP4 and its gap record before attempting a fresh analysis.

**Suggested fix and regression check.** Give each pending frame a single commit step. Retire it as soon as the write and append succeed, before trying to detect another frame. On failure, account explicitly for any remaining unknown time. Force a second-frame exception in a test and assert unique, ordered intervals, agreement with elapsed time and no duplicate video packet.

### 2. Editing only the time window leaves an older result exportable

**High impact on interval selection. Reproduced in Qt.** After opening the 90-second demo result, changing the start and end to 10 and 70 left the 90-second total visible and Export enabled. The [timing controls](cpp_tracker/app.py#L280-L296) update their fields without calling [result invalidation](cpp_tracker/app.py#L378-L400). The [export handler](cpp_tracker/app.py#L712-L722) correctly writes the existing samples, which still belong to the earlier run.

**Workaround.** Run analysis after each time change. Check the displayed duration and the exported request and effective end fields. Full video changes playback only.

**Suggested fix and regression check.** Store the analyzed range alongside the displayed results, mark them stale after a user edit and guard export until the edit is reversed or analysis finishes. Test slider edits, text edits and restoration of a saved session. Programmatic restoration must leave the imported scores available.

### 3. Saved replay can show the preceding frame's center or room

**Affects visual review. Reproduced across the demo.** [CSV export](cpp_tracker/core.py#L193-L204) rounds interval edges to six decimal places. [Reload](cpp_tracker/app.py#L735-L740) parses those rounded numbers, while [lookup](cpp_tracker/app.py#L633-L638) uses the original decoder time with a much smaller tolerance and a strict interval check.

Calling `detection_at(t)` at every decoded timestamp after opening `demo/tracker_results/session.json` selected the preceding row at **720 of 2,160 timestamps**. At five of these timestamps the room label also differed from the intended saved row. This counts lookups at every PTS. A real-time player may skip some redraws. For example, 14.041666… s is just before the rounded start 14.041667 s. In the other direction, [seeking](cpp_tracker/video.py#L59-L72) to 34.083333 s returned the frame at 34.041666… s.

These five overlay discrepancies are separate from the four detector-versus-animation differences. The lookup issue leaves the original analyzed totals intact. For an important transition, compare the saved rows and neighboring images, or review a fresh in-memory run.

**Suggested fix and regression check.** Use a common time representation for CSV lookup, seeking and playback bounds. Preserve source timing precision in future exports and handle existing six-decimal exports explicitly. Reopen a 24 fps result and compare every lookup, visit seek and exclusive end with its in-memory counterpart.

### 4. Source identity and live gap history depend on filenames

**Risk of assigning measurements to the wrong video or counting a camera stall. Confirmed by code inspection and the existing sidecar test.** [Open results](cpp_tracker/app.py#L724-L757) resolves the stored path or asks for a replacement, then checks whether the rooms fit the video. It cannot establish that a replacement is the original recording. A different recording with compatible dimensions can display unrelated saved results.

[Gap lookup](cpp_tracker/video.py#L129-L159) recognizes a same-stem directory and the live acquisition timing string. It does not verify the identity of that file against the video. Losing this directory omits recorded gaps during reanalysis. An unrelated sidecar can introduce false gaps. The live hold limit does not apply to ordinary long video PTS intervals.

**Workaround.** Preserve each original MP4 and same-stem result folder as a unit. Verify the video and setup visually when relinking. Use a separate output directory for reanalysis.

**Suggested fix and regression check.** Persist a recording identifier or content fingerprint with the dimensions and duration. Verify it during relink and gap import. Test a renamed pair, a missing sidecar and an unrelated same-size video.

### 5. A final write error can leave only part of a session

**High consequence if storage or encoding fails. Identified by inspection.** [Finalization](cpp_tracker/capture.py#L86-L108) clears `self.record` before the pending frame, encoder close and result writes finish. If one of these raises, the outer cleanup no longer has the record. [The exporter](cpp_tracker/core.py#L186-L215) writes four files in sequence. A failure may leave an MP4, incomplete files or no usable metadata.

**Workaround.** Use a writable destination with sufficient free space. Confirm that the video decodes and all four files exist. Do not treat a recording error as a completed session.

**Suggested fix and regression check.** Keep recoverable sample state until finalization succeeds. Separate encoder close from metadata recovery and write a clear completion marker only when all files are durable. Inject failures at the final write, encoder close and each export stage. Check that partial work remains identifiable without repeating a committed interval.

### 6. CLI success, setup portability and provenance have gaps

- [CLI output](cpp_tracker/cli.py#L24-L29) prints `Saved` after export even when [analysis](cpp_tracker/video.py#L114-L126) ends with `completed=false`. Automated callers should check the JSON time range and completion flag. An explicit partial-run exit status would let batch callers distinguish a short decode from success.
- A one-second CLI run in background mode produced 24 intervals and stored its tracking settings but omitted `background_path`. The [GUI](cpp_tracker/app.py#L681-L683) saves that path. Preserve the setup and reference with CLI results. Make both entry points use the same metadata builder and test round trips.
- [Save setup](cpp_tracker/app.py#L599-L607) can write fewer than two rooms. [Load setup](cpp_tracker/app.py#L613-L631) rejects those files. Both loaders try to open a nonempty background path even if light or dark mode is active. Validate before saving and load the reference only when needed.
- [Re-export](cpp_tracker/core.py#L210-L214) records the current software version and generic center definition. Keep original exports for provenance. The [animation metadata](demo/cpp_demo_90s_ground_truth/session.json) reports 0.1.0 and includes both an animation label definition and generic centroid text. Use `label_definition` for these synthetic labels. Track the scoring and exporting versions separately.

### 7. Demo checks can miss alignment errors

[validate_demo.py](tools/validate_demo.py#L14-L40) rewrites tracker output before validating it. It pairs frames by `zip` without first checking equal lengths or timestamps. It sets `tracked_percent` to 100 in the report, and Python optimization removes its assertions. The supplied tables were independently checked for length, boundaries and blank centers in this review.

Write candidate results to a temporary directory, check counts and timestamps, compute coverage from measured duration and use explicit failures before replacing reference data. Include a missing-row case and a one-row timing shift. Test the visit calculation separately because the two sides share the same visit code.

## Check an export

This read-only Python example checks the interval order, continuity, span and totals for a tracker export. Save it as `audit_export.py` outside the repository and run `python audit_export.py path/to/results`. It accepts the folder containing `session.json`. It flags a partial run for review, including a legitimate manual stop. It does not assess whether the detector followed the correct object.

```python
import csv
import json
import math
import sys
from pathlib import Path

folder = Path(sys.argv[1])
meta = json.loads((folder / "session.json").read_text(encoding="utf-8"))
with (folder / "frames.csv").open(encoding="utf-8-sig", newline="") as file:
    rows = list(csv.DictReader(file))
if not rows:
    raise SystemExit("No intervals to check")

first = float(rows[0]["start_video_s"])
previous = first
for line, row in enumerate(rows, 2):
    start = float(row["start_video_s"])
    end = float(row["end_video_s"])
    if not (math.isfinite(start) and math.isfinite(end) and end > start):
        raise SystemExit(f"Invalid interval at CSV line {line}")
    if abs(start - previous) > 0.000001:
        raise SystemExit(f"Gap or overlap at CSV line {line}")
    previous = end

span = previous - first
checks = {
    "session total": meta["analyzed_seconds"],
    "sum of zones": math.fsum(meta["totals_seconds"].values()),
}
if "actual_end_s" in meta:
    checks["live elapsed time"] = meta["actual_end_s"]
elif meta.get("completed"):
    checks["effective window"] = meta["effective_end_s"] - meta["requested_start_s"]
if abs(first - meta["requested_start_s"]) > 0.000001:
    raise SystemExit("Unexpected first timestamp")
for name, seconds in checks.items():
    if not math.isclose(span, seconds, rel_tol=0, abs_tol=0.000002):
        raise SystemExit(f"Span {span:.6f} disagrees with {name} {seconds:.6f}")

print(f"{len(rows)} consecutive intervals covering {span:.6f} seconds")
if not meta.get("completed"):
    print("Review partial run", meta.get("stop_reason", "incomplete file analysis"))
```

The script compares the first and last endpoints with the unrounded metadata. Adding many independently rounded durations can accumulate error. For a CLI run also compare `requested_end_s` with `effective_end_s` if your analysis requires a fixed-length window.

## Test coverage and next checks

| Existing module | Tests | Coverage |
| --- | ---: | --- |
| [test_core.py](tests/test_core.py) | 10 | Geometry, stationary and dark targets, ambiguity, time parsing, live gaps and exports |
| [test_calibration.py](tests/test_calibration.py) | 7 | Original pixel statistics, direction, overlap, background difference and snapping |
| [test_video.py](tests/test_video.py) | 7 | Variable frame rate, cropping, clamping, seeking, cancellation, invalid intervals and sidecar gaps |
| [test_capture.py](tests/test_capture.py) | 2 | Automatic completion and a blocked camera read |
| [test_controls.py](tests/test_controls.py) | 11 | Mouse input, sampling, color palette, sliders, setup restoration, reference relinking and geometry changes |
| [test_ui.py](tests/test_ui.py) | 3 | Drawing, threaded analysis, visit replay and detector-edit invalidation |

Before a research deployment, prioritize capture-error handling, stale time windows and saved replay alignment. Then test the intended camera, recording duration and storage destination. Compare a held-out set of sessions against human labels, including brief crossings and lost detections. The synthetic benchmark and these automated tests answer narrower questions about software behavior.

# CPP Tracker

**Measure how long one rat spends in each chamber of a conditioned place preference (CPP) apparatus.** CPP Tracker follows the center of the visible body in overhead video, lists each visit in order, and lets you click a visit to check the footage. Use a recorded video or a live Windows camera. Analysis runs locally.

[What is CPP?](#what-is-a-cpp-experiment) · [Install on Windows](#install-on-windows) · [Try the demo](#try-the-demo) · [Score a recording](#score-a-recording) · [Record live](#record-live) · [Command line](#command-line) · [Exports](#read-the-exports) · [Code review](CODE_REVIEW.md)

[Scoring rules](#how-scoring-works) · [Setup files](#setup-files) · [Tests](#testing-and-reproducibility) · [Windows build](#build-a-windows-application) · [Troubleshooting](#troubleshooting) · [Source guide](#source-guide)

## Tracking real footage

https://github.com/user-attachments/assets/eddbf0f7-21d0-49db-8e31-340ea9451bd1

[Download the 36-second walkthrough (MP4)](docs/real-footage.mp4?raw=1) · [Reproduce this run](#check-real-footage)

Watch the pink cross at the doorway. At **15.52 s** in the source recording, it enters the right chamber and the second visit begins. Over the first two minutes, CPP Tracker measured **66 s on the left** and **54 s on the right** across **six visits**.

<details>
<summary>Watch the first crossing as a GIF (6.8 seconds)</summary>

![CPP Tracker follows the rat from Left to Right. The pink cross passes the shared boundary and the room label changes at 15.52 seconds.](docs/real-footage.gif)

</details>

*Footage from [Urien et al., Video 1 (2017)](https://bio-protocol.org/en/bpdetail?id=2595&type=0), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The orange dot is in the original video. CPP Tracker adds the pink cross and colored room outlines.*

The tracker measures **position, occupancy and visits**. A rat that stays still can continue to be detected. A chamber entry means the **center** crossed the boundary, even if some of the animal is still in the other chamber. This version does not estimate pose or distinguish multiple animals. Path length, velocity, preference indices and statistical comparisons require separate analysis.

> [!IMPORTANT]
> This is a research prototype. Compare its room calls and crossing times against independent manual scores on representative recordings from your apparatus. The synthetic demo tests the software under controlled conditions. Its results cannot establish accuracy for your recordings.

## What is a CPP experiment?

Imagine a rat exploring two connected chambers. One has striped walls and the other has plain gray walls. If the rat later spends more time on the striped side, was it attracted to the stripes all along, or did something it experienced there change its choice?

**Conditioned place preference (CPP)** is a behavioral neuroscience experiment that asks how an animal learns to associate a place with an experience. In this form of Pavlovian learning, features such as wall patterns and floor textures can become cues that predict an outcome. Researchers use the animal's later choices to study how memories of reward or aversion guide approach and avoidance. [Bardo and Bevins review the neuroscience and limitations of CPP](https://pubmed.ncbi.nlm.nih.gov/11255927/).

| Phase | What happens | Why it matters for scoring |
| --- | --- | --- |
| **Pretest** | The animal explores the connected chambers freely. | Measure any initial side preference before pairing. |
| **Conditioning** | One distinctive chamber is paired with an experience, such as access to a food reward. A comparison chamber is associated with a control condition. | Record which chamber was paired for each animal. Time spent in a closed chamber cannot establish a free choice. |
| **Test** | The animal can choose between the chambers again, typically without the original reward present. | Compare time in the paired chamber with baseline and the relevant control condition. |

A shift toward the paired chamber can support an interpretation of conditioned preference. A shift away can suggest **conditioned place aversion (CPA)**. Existing side bias, novelty, differences in exploration and tracking loss can affect the result. The video records where the rat spent time. It cannot directly measure pleasure, dopamine release or the activity of a neural circuit. See the [NINDS overview of a CPP screen](https://pspp.ninds.nih.gov/TestDescription/TestCPP) and [review of methods for quantifying CPP](https://pmc.ncbi.nlm.nih.gov/articles/PMC10484009/).

**Worked example with hypothetical data.** Suppose Striped was the paired chamber for one rat. In two fully tracked 600-second sessions, it spent 240 seconds there before conditioning and 330 seconds there afterward. The change was **+90 seconds**, from 40% to 55% of the session, or **+15 percentage points**. This describes one animal. A study-level conclusion requires the experimental design, controls and analysis plan.

CPP Tracker provides the room times for each recording. Keep a separate key mapping each animal and session to its paired chamber, especially if assignments are counterbalanced. Compare the corresponding `summary.csv` rows and check `Outside` and `Untracked` before interpreting a difference. The demo contains one simulated session with no conditioning history. Its room totals alone say nothing about learned preference.

## Install on Windows

Use Windows 10 or 11 with **64-bit Python 3.12**. The launcher accepts Python 3.11 through 3.13. The source package includes a Windows launcher, a build script, test data and screenshots. No camera, GPU, Blender installation or model download is required to analyze the demo.

### Double-click setup

1. Install [Python for Windows](https://www.python.org/downloads/windows/) with the Python launcher enabled.
2. [Download the repository ZIP](https://github.com/Jerrytd579/CPP_Tracker/archive/refs/heads/main.zip) and extract it to a writable folder. Open the folder containing `app.py` and `START_WINDOWS.bat`. Keep `cpp_tracker/` and `demo/` beside them.
3. Double-click **`START_WINDOWS.bat`**. The first launch creates `.venv` and downloads [the pinned dependencies](requirements.txt). Wait for the main window to appear. Subsequent launches can run offline.
4. Select **Try demo**, then **Analyze selected interval**. Click any visit to replay it.

You can also open [START_HERE.html](START_HERE.html) locally in a browser for an illustrated quick start.

### PowerShell setup

Run these commands from a directory where you want to put the project. If you downloaded the ZIP, skip the first two lines and open PowerShell inside the extracted folder.

```powershell
git clone https://github.com/Jerrytd579/CPP_Tracker.git
Set-Location CPP_Tracker
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py --demo
```

If `py` cannot find Python but `python --version` shows a supported interpreter, substitute `python -m venv .venv`. Calling the virtual environment's interpreter directly avoids having to activate a PowerShell script. Omit `--demo` to start with an empty workspace.

| Runtime dependency | Pinned version | Role |
| --- | --- | --- |
| PySide6 | 6.12.1 | Qt desktop interface, playback controls and worker signals |
| opencv-python-headless | 4.14.0.94 | Camera access, grayscale conversion, masks, contours and centroids |
| av | 16.1.0 | PyAV decoding, frame timestamps and H.264 MP4 encoding |
| numpy | 2.3.5 | Frame arrays, grayscale sample statistics and demo generation |

The OpenCV package is headless because Qt draws the application window. The launcher tries `py -3.12`, then `py -3`. It checks the interpreter version and uses `.venv\cpp_dependencies_ready` as an installation marker. After a requirements change, run the explicit `pip install -r requirements.txt` command above. The marker alone cannot tell whether package versions changed.

## Try the demo

The [90-second MP4](demo/cpp_demo_90s.mp4) is a 1280 × 720 simulation at 24 frames per second. It shows an animated rat pausing, moving and crossing a central doorway. **Try demo** loads the movie and [matching setup](demo/demo_setup.json) together.

![CPP Tracker showing the two chambers, the detected center in Gray, room totals and a seven-visit table](demo/app_screenshot.png)

*Version 0.2.0, showing the included synthetic recording. The pink cross marks the centroid used for scoring. The colored outlines are the room boundaries.*

1. Select **Analyze selected interval**. A complete run covers 2,160 frame intervals and seven visits.
2. Click the second row, **Gray**. Playback starts near 14.042 s and pauses near 34.083 s. Use **0.25×** or **Next frame** to inspect the crossing.
3. Select **Full video** to leave visit playback. To change which part gets scored, use **Timing** and run the analysis again.
4. Choose **Export CSV + session** and select a parent directory. Open the new `cpp_results_YYYYMMDD_HHMMSS` folder. Compare its summary with the [included results](demo/tracker_results/summary.csv).

| Room | Visits | Tracker time | Share of 90 s | Animation origin time |
| --- | ---: | ---: | ---: | ---: |
| Striped | 4 | 47.958333 s | 53.2870% | 47.875000 s |
| Gray | 3 | 42.041667 s | 46.7130% | 42.125000 s |
| Outside, Untracked and Ambiguous combined | 0 | 0 s | 0% | 0 s |

**What the comparison shows.** The detector found a center on every interval. Its room labels agreed with the independent animation positions on 2,156 of 2,160 intervals. The four disagreements occurred at doorway crossings. The largest visit-boundary difference was one frame (41.7 ms). The mean distance between the measured centroid and the animation origin was 2.81 pixels. Those two centers are defined differently.

See the [measured visits](demo/tracker_results/visits.csv), [animation visits](demo/cpp_demo_90s_ground_truth/visits.csv), [validation metrics](demo/validation.json) and [original validation record](VALIDATION.md). To inspect the saved run without rescoring, choose **Open results** and select `demo/tracker_results/session.json`.

## Score a recording

### 1. Import the video

Select **Import video**. The file picker lists MP4, AVI, MOV, MKV, M4V and WMV, plus an all-files option. Decoding depends on the codecs in the installed PyAV build. The first video stream must have a usable duration and strictly increasing presentation timestamps.

Use footage from a fixed overhead camera with a clear view of the floor. Check for reflections, shadows, moving cables, timestamps, existing tracking marks and objects that look like the animal. They can become extra foreground objects. A setup only transfers reliably when the crop, viewpoint, resolution and lighting still match.

### 2. Define the rooms

On **Rooms**, choose **Draw room rectangle** and drag over the first chamber floor. Name it and repeat for every scored chamber. At least two non-overlapping, axis-aligned rectangles are required. Each must lie inside the image. The drawing tool accepts rectangles at least five video pixels wide and high. Names must be unique and nonempty. `Outside`, `Untracked` and `Ambiguous` are reserved.

| Control | Effect |
| --- | --- |
| **Snap edges while drawing** | Aligns nearby edges within 16 **display** pixels. Green guides mark the proposed coordinates. Turn it off to leave a deliberate gap. |
| **Snap selected edges** | Moves the selected rectangle's nearby edges to match its neighbors. Inspect the top and bottom as well as the doorway. |
| **Redraw selected** | Replaces the rectangle while keeping its name. |
| **Rename** and **Remove** | Edit the selected room. |
| **Undo room change** | Restores previous geometry or names. The window keeps up to 30 changes. |
| **Escape** or right-click | Cancels a pending selection. |

The origin is the top-left pixel. The x coordinate increases to the right and y increases downward. A room contains the center when `x1 ≤ x < x2` and `y1 ≤ y < y2`. In the demo, Striped ends at x = 640 and Gray begins there. A center at (640, 360) belongs to Gray. A shared horizontal boundary belongs to the lower room.

**A doorway is a scoring choice.** A gap between rooms produces `Outside` time when the center is in that gap. If the passage is a separate chamber in your scoring scheme, draw and name it as a third room. If two chambers should meet, snap the edges together. Keep the same rule across recordings and preserve the original setup with the results.

### 3. Calibrate detection

Choose a method on **Detection**. The comparison runs on 8-bit grayscale values from the source image.

| Method | Foreground test | Useful when |
| --- | --- | --- |
| **Light rat / dark floor** | Brightness > threshold | The body is consistently brighter than the floor. |
| **Dark rat / light floor** | Brightness ≤ threshold | The body is consistently darker than the floor. |
| **Empty-arena difference** | Absolute change from the reference > threshold | The arena has fixed patterns that are hard to separate by brightness alone. |

For difference mode, choose **Load empty-arena image** and supply a still frame with the same dimensions, viewpoint, lighting and empty arena. Loading the image switches to difference mode. Switching into this mode interactively initializes the cutoff to 30. A shifted camera or altered lighting can make a large part of the floor appear to change.

![Detection tab showing separate rat and floor samples, a grayscale scale, current threshold and suggested cutoff](demo/detection_screenshot.png)

1. Pause on a representative frame. Choose **Sample rat** and drag a patch entirely inside the torso, away from the tail and boundary. Choose **Sample floor** and sample nearby floor. A click measures a single pixel.
2. Read the sample medians, means, ranges and pixel counts. The app freezes the original frame during selection and hides the mask and overlays. In difference mode the values represent change from the reference. The tooltip also shows the original brightness.
3. Choose **Use suggested cutoff**. This applies the suggestion and turns on **Show detection mask**. White should cover the body, and the pink center should stay on it.
4. Check several frames in **each** room, at the doorway, near the walls and during a stationary period. Adjust the threshold, minimum and maximum area, and tail filter. Recheck the center after each change.

The suggested cutoff falls halfway between the darker sample's 90th percentile and the brighter sample's 10th percentile, rounded down and clipped to 1–254. If the middle 80% ranges touch or overlap, the app uses the two medians instead and warns about overlap. It rejects samples whose medians contradict the chosen method. A suggested cutoff is a starting point. The screenshot shows a suggestion of 134 while the active demo threshold is still 155.

### 4. Choose the interval and run

On **Timing**, set **Video start** and **Video end**. Both refer to the original video timeline. A new import starts at zero and initially ends at 20 minutes or the video duration, whichever is shorter, displayed to milliseconds. A saved setup can supply different values.

| Desired portion | Start | End |
| --- | --- | --- |
| First 20 minutes | `00:00` | `20:00` |
| 20 minutes beginning five minutes in | `05:00` | `25:00` |
| A 600 ms crossing | `13.8` | `14.4` |
| A short segment after an hour | `01:00:00` | `01:00:30.5` |

Type seconds, `MM:SS` or `HH:MM:SS`, including fractional seconds. Components after a colon must be below 60. Start must be inside the video and earlier than end. The analysis clips an end beyond the file to the available duration.

Select **Analyze selected interval**. The worker decodes and analyzes the interval in the background. **Stop** keeps the finished intervals in memory. Export them before switching sources if you need a partial run.

> [!WARNING]
> In 0.2.0, changing only the start or end field leaves the previous results available for export. Run **Analyze selected interval** again and check the displayed total before exporting. Editing room geometry or detection settings clears existing results.

### 5. Review and save

Click a visit row to play that interval. Review at 0.25×, 0.5×, 1×, 2× or 4×. **Next frame** advances within the playback range. **Full video** and releasing the seek bar reset the playback range. They leave the analysis time fields alone.

Use **Rooms → Save setup** to preserve a reusable configuration. Use **Export CSV + session** to save a specific result. Keep both if you intend to repeat the analysis. In particular, retain the original video and any reference image. Neither is embedded in the JSON.

To inspect a previous result, choose **Open results** and select its `session.json`. Keep `frames.csv` beside it. The app reconstructs visits from these rows. Locate the exact original video if prompted. Turn off **Show detection mask** to see saved detections. The mask recomputes detection on the current image. During saved replay a rounded timestamp can shift the overlay by one frame at a crossing. See the [review and workarounds](CODE_REVIEW.md).

## Record live

1. Connect the overhead camera and close other applications using it. Choose **Camera 0** and **Connect**. Indices 0–20 are available. On Windows the app uses OpenCV DirectShow and requests 1280 × 720. Check the actual dimensions in **Video source**. Both dimensions must be even for the MP4 encoder.
2. Draw the rooms and calibrate against the live preview. Sampling freezes the displayed frame until you complete or cancel the selection.
3. Set **Timing → Live duration**. The default is 20 minutes. The slider uses whole minutes. The text field also accepts fractional seconds and values over an hour.
4. Click **Start live recording** and choose a new MP4 name in a writable directory outside this repository. Both the video filename and the matching results directory must be unused.
5. Wait for the recording indicator. Time zero is the first qualifying frame after the worker accepts the start request. **Stop** before that first frame cancels the pending recording. After recording begins, **Stop** finalizes a partial session. Reaching the duration finalizes a complete session.
6. Let the application finish writing. It disconnects the preview and opens the recording for review. Check the video, all four files, `stop_reason`, `actual_end_s` and `analyzed_seconds` before relying on the result.

For a recording named `trial_01.mp4`, keep the following together when moving or archiving the run.

```text
trial_01.mp4
trial_01/
    session.json
    frames.csv
    visits.csv
    summary.csv
```

The MP4 contains H.264 video without audio or tracking overlays. The app scores the acquired frames **before** lossy compression. Reanalyzing the MP4 can therefore give slightly different detections. Open the original results to review the live scores.

**Camera timing.** The acquisition thread reads the camera, then timestamps the frame with a monotonic computer clock. This is a software acquisition time. Sensor exposure time and external trigger synchronization are unavailable. The recording worker uses a three-frame queue and can discard the oldest queued frame under load. The preview refreshes at roughly 10 Hz at most. Preview speed does not determine the stored frame times.

**Capture gaps.** By default the last measurement holds for at most 0.5 seconds. If a frame at 12.0 s is followed by one at 12.8 s, the measurement covers [12.0, 12.5) and `Untracked` covers [12.5, 12.8). The recording worker can close at the deadline even if a camera read stalls after recording begins. The driver may take longer to release the camera.

> [!IMPORTANT]
> During reanalysis the app looks for `<video-stem>/session.json` beside the MP4. That original file records gaps the video alone cannot identify. Moving or renaming only the video can silently change occupancy. If a capture reports an error, check for overlapping intervals and incomplete output before using it. See [known issues](CODE_REVIEW.md).

## How scoring works

### From pixels to a room

1. Convert the frame to grayscale. In background mode, take the absolute difference from the empty-arena grayscale image.
2. Threshold the image and mask it to the **smallest rectangle enclosing all rooms**. This includes internal gaps and any unassigned corners inside the rectangle. Objects entirely beyond this search region cannot be followed.
3. Apply an elliptical morphological opening to reduce thin features and noise, then a 3 × 3 closing to fill small gaps. The tail filter can change the measured centroid. It does not guarantee that the whole tail disappears.
4. Find external contours and keep those whose area falls within the inclusive limits. Rank them by contour area. If a second candidate is at least `ambiguity_ratio` times the largest, the detector withholds the position.
5. Compute the largest accepted contour's centroid using image moments, `x = m10 / m00` and `y = m01 / m00`. Classify that point with the room rectangles. There is no trained model, motion requirement or interpolation from the previous frame.

| Exported `zone` | Meaning | First thing to inspect |
| --- | --- | --- |
| A room name | Exactly one rectangle contains the center. | Check that the marker follows the body through crossings. |
| `Outside` | A center exists but lies in no room. | Look for a deliberate neutral area, a gap or a false foreground object. |
| `Untracked` | No usable center, multiple similar candidates, missing initial footage or a recorded capture gap. | Read `status` in `frames.csv` for the reason. |
| `Ambiguous` | The same center belongs to multiple rooms. | Inspect the geometry. Normal setup validation rejects overlaps. |

Two similarly sized objects produce **Untracked** with status `Multiple similar-size objects`. This is distinct from overlapping room geometry.

### From timestamps to visits

The file analyzer uses frame presentation timestamps (PTS) relative to the video stream start. It works with variable frame rates. A frame owns the time from its timestamp to the next timestamp. The last frame uses its encoded duration when present, with the nominal frame period as a fallback. Missing or non-increasing timestamps raise an error.

Intervals follow **[start, end)**. The start is included and the end is excluded. Only the portion inside the selected window counts. If a frame spans 10.00–10.04 s and scoring starts at 10.025 s, that frame contributes 0.015 s. A leading interval without a frame is marked `Untracked`. A file that ends early can produce a partial analysis. Ordinary imported videos do not apply the live 0.5-second gap rule to long frame durations.

Adjacent intervals with the same label form one visit when their endpoints differ by less than one microsecond. A one-frame excursion is retained. There is no minimum dwell time or smoothing. For example, `Striped → Untracked → Striped` gives two Striped visits separated by a lost interval.

**Percent of analyzed time** = 100 × seconds in the label / sum of all visit durations. The denominator includes the three special states. In a complete 60-second run with 30 s Striped, 27 s Gray and 3 s Untracked, the summary shows 50%, 45% and 5%. Dropping lost time would change the question being answered.

## Setup files

A setup describes **how to analyze** a recording. A session describes **what a run produced**. Open a video or connect the camera before using **Rooms → Load setup**. The setup's `image_size` must match exactly, in width–height order. Save after creating at least two valid rooms.

This compact version of the [demo setup](demo/demo_setup.json) makes the optional snapping preference explicit.

```json
{
  "version": 1,
  "image_size": [1280, 720],
  "zones": [
    {"name": "Striped", "x1": 80, "y1": 82, "x2": 640, "y2": 638},
    {"name": "Gray", "x1": 640, "y1": 82, "x2": 1200, "y2": 638}
  ],
  "tracking": {
    "mode": "light",
    "threshold": 155,
    "min_area": 600,
    "max_area": 20000,
    "opening": 9,
    "ambiguity_ratio": 0.7,
    "max_gap_s": 0.5
  },
  "background_path": null,
  "start": "00:00",
  "end": "90",
  "live_duration": "20:00",
  "snap_edges": true
}
```

| `tracking` field | Fresh default | Demo | Interpretation |
| --- | ---: | ---: | --- |
| `mode` | `light` | `light` | `light`, `dark` or `background` |
| `threshold` | 155 | 155 | Integer cutoff from 1 to 254 |
| `min_area` | 250 | 600 | Smallest accepted contour area in video pixels² |
| `max_area` | 30000 | 20000 | Largest accepted area. Must exceed the positive minimum. |
| `opening` | 7 | 9 | Odd kernel width from 1 to 51. Width 1 leaves the opening inactive. |
| `ambiguity_ratio` | 0.70 | 0.70 | Ratio of second-largest area to largest area that triggers a lost detection. Must be greater than zero and at most one. |
| `max_gap_s` | 0.5 | 0.5 | Positive hold time in seconds for live measurements |

The last two settings are editable in JSON or Python. The GUI preserves them on setup load. The area sliders are logarithmic. Type exact values for reproducibility. If both image dimensions double while the field of view stays fixed, a body can occupy roughly four times as many square pixels. Recheck the limits against actual frames.

For background mode, set `background_path` to a matching image. Relative paths resolve from the setup's directory. A portable example is `"background_path": "empty_arena.png"`. Clear unused paths to `null` because both loaders attempt to open any nonempty path. Use strings for time fields and JSON numbers for coordinates and detector parameters.

## Command line

The CLI processes one video per invocation without opening the Qt window. Run it from the repository root. The following example analyzes exactly 60 seconds of the demo.

```powershell
.\.venv\Scripts\python.exe -m cpp_tracker.cli demo\cpp_demo_90s.mp4 --setup demo\demo_setup.json --start 10 --end 70 --output results\demo_10_to_70
```

| Argument | Meaning |
| --- | --- |
| `video` | Path to the input recording |
| `--setup` | Required path to a setup JSON with matching dimensions |
| `--start` | Overrides setup `start`. If neither exists, start at zero. |
| `--end` | Overrides setup `end`. If neither exists, use the file duration. |
| `--output` | Required new results directory. Even an existing empty directory is rejected. |
| `--help` | Show the accepted arguments. |

The example produces **1,440 intervals** totaling **60.000 s**. Striped accounts for 26.958333 s across three visits and Gray for 33.041667 s across two. The first visit begins at video time 10 s and session time 0 s. Use a fresh output path on each run. Quoting paths with spaces works in PowerShell.

For the full demo, leave the time overrides out.

```powershell
.\.venv\Scripts\python.exe -m cpp_tracker.cli demo\cpp_demo_90s.mp4 --setup demo\demo_setup.json --output results\demo_full
Import-Csv .\results\demo_full\summary.csv | Format-Table
Get-Content -Raw .\results\demo_full\session.json | ConvertFrom-Json | Select-Object completed, cancelled, requested_start_s, requested_end_s, effective_end_s, analyzed_seconds
```

A `Saved` message confirms that files were written. Check `completed` and the actual time covered before using a run in a batch. Preserve the setup and reference separately for CLI background runs, since the CLI omits the reference path from the exported metadata.

## Read the exports

Each run produces four files. The CSV files are UTF-8 with a byte-order mark. In Python, open them with `encoding="utf-8-sig"`. The JSON is plain UTF-8.

| File | Row or record | Fields and interpretation |
| --- | --- | --- |
| [summary.csv](demo/tracker_results/summary.csv) | One row per room and reserved state, including zeros | `zone`, `seconds`, `percent_of_analyzed_time`, `visits` |
| [visits.csv](demo/tracker_results/visits.csv) | One row per uninterrupted label | `visit` is one-based. `zone`, `start_video_s`, `end_video_s`, `duration_s`, `start_timecode`, `end_timecode` and `start_session_s` describe the interval. |
| [frames.csv](demo/tracker_results/frames.csv) | One row per measured interval | `start_video_s`, `end_video_s`, `duration_s`, `center_x_px`, `center_y_px`, `zone`, `body_area_px2`, `status`. Coordinates are blank when the center is unknown. |
| [session.json](demo/tracker_results/session.json) | One analysis or capture | Source, dimensions, timing method, requested interval, completion flags, settings, room geometry, gaps, total seconds, software version and measurement definitions |

**Video time vs. session time.** Numeric CSV times are in seconds with six decimal places. Timecodes show milliseconds. The first visit's `start_session_s` is zero even for a crop. Center coordinates use three decimal places and area uses two. A recorded capture gap can split one frame into multiple rows. The row count need not match the encoded frame count.

**Totals and rounding.** Use `summary.csv` or `session.json` for totals. Adding independently rounded `duration_s` values in the demo's `frames.csv` yields 90.000720 s. The full-precision run is 90.000000 s. For timing checks compare adjacent endpoints and the full span. A meaningful overlap is a different issue from rounding.

**Session metadata.** File runs include `requested_start_s`, `requested_end_s`, `effective_end_s`, `nominal_fps`, `completed` and `cancelled`. For a complete file run, compare `analyzed_seconds` with `effective_end_s - requested_start_s`. A request past the end of the file may still report completion for the clipped window. Live runs use `actual_end_s` and `stop_reason`. A normal manual stop sets `completed` to false. Check the [timing audit](CODE_REVIEW.md#check-an-export) if a capture ended unexpectedly.

**Keep experimental data separate.** Video paths and reference paths in setups or sessions can include a local username and directory names. Store data outside the source tree, especially outside `demo/`. The [ignore rules](.gitignore) cover common outputs but cannot recognize every custom name. Check staged paths and metadata before sharing. Keep an unchanged copy of the video, room setup, reference and exported files for each run.

## Testing and reproducibility

Run the tests from the repository root. They use offscreen Qt and simulated cameras. They do not open a physical camera.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The 40 tests cover segmentation, boundaries, calibration, timestamp handling, capture, the Qt controls and visit replay. See [the original test log](tests/last_test_run.txt) and [the Windows review](CODE_REVIEW.md) for the environments and checks performed.

### Compare against the synthetic trajectory

```powershell
.\.venv\Scripts\python.exe tools\validate_demo.py
```

Run this in a disposable checkout if you need to preserve the bundled outputs. The validator **rewrites** `demo/tracker_results/` and `demo/validation.json`. It checks the ordered visits, transition differences, total coverage and a 10–70 s crop. Run without Python's `-O` option because the checks use assertions.

The independent labels come from the animated body's position in [generate_demo.py](tools/generate_demo.py). The tracker sees only the decoded pixels. The two paths share the visit and export code. This comparison tests image detection against known positions while the unit tests separately check the accounting.

### Generate a separate test movie

```powershell
.\.venv\Scripts\python.exe tools\generate_demo.py --seconds 90 --output scratch\short\trial.mp4
.\.venv\Scripts\python.exe tools\generate_demo.py --seconds 1500 --output scratch\long\trial.mp4
```

Long movies repeat the same 90-second trajectory with continuous timestamps. Each command writes the MP4, an empty arena, a preview, a setup and a `<stem>_ground_truth` directory. Use a different directory for every generation because several companion filenames are fixed. Newly generated label metadata can contain an absolute source path.

The eight [rendered sprites](demo/assets/) are included. Rebuilding them is optional. [render_rat.py](tools/render_rat.py) clears the active Blender scene and writes into `demo/assets/`. Use a fresh background process in a disposable checkout with a Blender build supporting the script's particle and rendering APIs.

```powershell
blender -b -t 4 --python tools/render_rat.py
```

### Check real footage

The [walkthrough](#tracking-real-footage) uses the preconditioning phase of a conditioned place aversion study by [Urien et al., *Bio-protocol* (2017)](https://pmc.ncbi.nlm.nih.gov/articles/PMC5718366/). To repeat the analysis, use the original overhead video as input. The walkthrough includes the desktop controls and tracking overlays.

1. Download [Video 1 from the authors (MP4, 148 MB)](https://cdn.ncbi.nlm.nih.gov/pmc/blobs/e891/8438376/7ee20ec6342a/BioProtoc-7-21-2595-m001-pmcvs_normal.mp4) and select **Import video**. Check that the source is 640 × 360.
2. Choose **Rooms → Load setup** and open [`demo/real_video_setup.json`](demo/real_video_setup.json). The rooms share an edge at x = 303.
3. On **Timing**, check that the interval runs from **00:00** to **02:00**. Select **Analyze selected interval**. The run covers 3,000 frames at 25 fps and produces three visits per room.
4. Click **visit 4** to replay the right chamber from **49.28 s** to **64.84 s**. Choose **Export CSV + session** to save the measurements.

The [original validation record](VALIDATION.md) reports that an eight-pixel gap at the doorway yielded 1.00 s of `Outside` across five visits. Snapping the right room to the left room moved that second into the right chamber. Both layouts accounted for 120 seconds. This illustrates how a scoring boundary changes the measurement. No independent manual labels accompany the real clip.

For your own data, compare the automated center and label with independent scoring using the same entry rule. Include crossings in both directions, long pauses, partial occlusions and changes in lighting. Report lost time separately, inspect disagreements and document any setup edits. A center-based scorer and an observer using an all-paws rule can disagree even with a perfect body mask.

## Build a Windows application

After the source app runs successfully, close it and double-click **`BUILD_WINDOWS_EXE.bat`**. The script installs PyInstaller 6.11 or later within the 6.x series, then builds a windowed folder using `--onedir`. It includes PyAV and everything under `demo/`. The build uses `--clean --noconfirm`, so keep any prior build you want to preserve elsewhere.

Launch `dist\CPP_Tracker\CPP_Tracker.exe`. Copy the **entire** `dist\CPP_Tracker\` directory when moving it. Verify **Try demo**, playback and export on the destination machine, then check a short live recording if a camera will be used. Building an executable does not test its camera driver.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `py` is missing or selects an unsupported version | Check `python --version`. Use the explicit virtual environment commands with a supported 64-bit interpreter. |
| Imports fail after switching versions | Run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.\.venv\Scripts\python.exe -m pip check`. Check that the project interpreter is in use. |
| Setup fails to load | Import the video first. Check the exact width and height, room count, unique names, overlap and any saved reference path. |
| Most time is Untracked | Inspect `frames.csv` status, turn on the mask, check the foreground direction and area limits, then reduce the opening if the torso disappears. |
| The marker jumps to a reflection | Check the entire bounding rectangle, including space between rooms. Exclude glare, tighten the area limits or compare with a matched empty arena. |
| Unexpected short Outside visits | Inspect the doorway. Use **Snap selected edges** only if the gap is unintended. Reanalyze and compare both exports. |
| Saved overlay disagrees at a crossing | Inspect the frames on both sides, disable the mask and compare the saved interval endpoints with a fresh analysis. |
| Video will not decode | Confirm that the first video stream has a duration and increasing timestamps. If converting a copy, verify that the new timeline still matches the original. |
| Camera will not open or recording stays pending | Close competing camera apps, check Windows desktop camera access and try another index. The timer starts with the first qualifying frame. |
| CLI rejects the output directory | Supply a path that does not exist. The CLI protects earlier results. |
| Window stays open after closing | Wait for the active worker to finish, then close again. Export partial file-analysis results first if needed. |

## Source guide

| Entry point or module | Responsibility |
| --- | --- |
| [app.py](app.py) and [cpp_tracker/app.py](cpp_tracker/app.py) | Start Qt, display the canvas, manage rooms and settings, run background analysis, replay visits and reopen sessions |
| [core.py](cpp_tracker/core.py) | Validate rectangles and tracking settings, detect contours, classify centers, form visits, parse time and write exports |
| [calibration.py](cpp_tracker/calibration.py) | Measure grayscale patches, suggest thresholds and snap rectangle edges |
| [video.py](cpp_tracker/video.py) | Probe and seek video, decode PTS, clip intervals and reapply capture gaps |
| [capture.py](cpp_tracker/capture.py) | Acquire camera frames, encode timestamped MP4, enforce deadlines and finalize live results |
| [cli.py](cpp_tracker/cli.py) | Apply a saved setup to one file from the command line |
| [widgets.py](cpp_tracker/widgets.py) and [theme.py](cpp_tracker/theme.py) | Implement time fields, sliders, the brightness scale, room colors and Qt styling |
| [`__init__.py`](cpp_tracker/__init__.py) | Supply the application version used by the GUI and exports |
| [tools/](tools/) and [demo/](demo/) | Render sprites, generate synthetic video and labels, compare results and provide examples |
| [tests/](tests/) | Run the six automated test modules and retain the original test log |

For implementation details, limitations, reproducible failure cases and proposed regression tests, see the [full code review](CODE_REVIEW.md).

## License

CPP Tracker is licensed under the [MIT License](LICENSE). Third-party dependencies retain their own licenses.

The [walkthrough and GIF](#tracking-real-footage) include excerpts from Video 1 by [Urien et al. (2017)](https://doi.org/10.21769/BioProtoc.2595), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Both show CPP Tracker’s overlays. The walkthrough also adds captions and close-ups.

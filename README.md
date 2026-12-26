# CPP Tracker — Windows desktop app

CPP Tracker 0.2.0 measures room occupancy for **one rat under a fixed overhead camera**. Video processing runs on your computer. The interface uses white panels with dark text.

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

## Start on Windows

1. Install **64-bit Python 3.12** from https://www.python.org/downloads/windows/ . Include the Python launcher when installing. Python 3.11 and 3.13 are also supported by the launcher.
2. Extract the entire `CPP_Tracker_Windows.zip` archive. Do not run the app inside the ZIP.
3. Open the extracted `CPP_Tracker` folder and double-click **`START_WINDOWS.bat`**.
4. The first launch installs the pinned dependencies into this folder's `.venv`; it needs internet access. Later launches work offline.
5. Click **Try demo → Analyze selected interval**. Click a visit row to replay just that interval.

If you used the earlier release, extract this version into a new folder and launch its copy of `START_WINDOWS.bat`. Open a previous `session.json` using **Open results**, or import the video and choose **Rooms → Load setup** for a saved room layout.

This package contains the Python application and a Windows launcher. A compiled Windows executable is not included. `BUILD_WINDOWS_EXE.bat` can build a portable application folder on a Windows PC after the first successful launch. The complete folder under `dist/CPP_Tracker` must stay together.

## What it does

- Import MP4, MOV, AVI, MKV and other formats supported by the bundled FFmpeg libraries.
- Connect a Windows camera through OpenCV's DirectShow backend.
- Draw and name two or more **rectangular** room boundaries. Snap neighboring edges together as you draw or repair a gap in a saved layout.
- Sample the brightness of the rat and the floor directly from a paused video frame or live preview. Compare the two patches on a grayscale scale.
- Automatically segment a light rat on a dark floor, a dark rat on a light floor, or changes from an empty-arena reference image.
- Show the center of the detected body. Narrow tail/whisker pixels are reduced by a configurable morphological filter.
- Count occupancy when that center enters a room, without requiring the whole animal to enter it.
- Analyze a chosen video interval; record live for a chosen maximum duration.
- List each consecutive visit with start time, end time and duration.
- Play a selected visit only, with automatic pause at its end; review at 0.25×–4× and step through frames.
- Export room totals, visit intervals, every measured frame interval, and session metadata.
- Save/load room and tracking setups. Reopen exported sessions with their original videos.

## First test

The included `demo/cpp_demo_90s.mp4` is a **90-second, 1280 × 720, 24 fps simulation** created for this app. A textured 3-D albino rat moves, pauses and crosses a doorway between a striped-wall room and a gray-wall room. It is not a recording of a real animal.

The independent animation trajectory produces seven visits:

| Visit | Room | Approximate video interval |
|---|---|---|
| 1 | Striped | 00:00–00:14 |
| 2 | Gray | 00:14–00:34 |
| 3 | Striped | 00:34–00:50 |
| 4 | Gray | 00:50–01:03 |
| 5 | Striped | 01:03–01:15 |
| 6 | Gray | 01:15–01:24 |
| 7 | Striped | 01:24–01:30 |

The intended occupancy is approximately **48 seconds striped / 42 seconds gray**. Exact frame-level ground truth is in `demo/cpp_demo_90s_ground_truth/`; detected results are in `demo/tracker_results/`. Small differences are expected because the renderer's body origin and the segmented body centroid are different center definitions. The measured errors are recorded in `demo/validation.json` and `VALIDATION.md`.

## Analyze your own video

To test with the real two-chamber recording from Urien et al., download Video 1 below. Import the MP4, open **Rooms → Load setup**, select `demo/real_video_setup.json`, and click **Analyze selected interval**. This setup uses the first two minutes. [Download the real recording](https://cdn.ncbi.nlm.nih.gov/pmc/blobs/e891/8438376/7ee20ec6342a/BioProtoc-7-21-2595-m001-pmcvs_normal.mp4) · [Source article](https://pmc.ncbi.nlm.nih.gov/articles/PMC5718366/).

1. Click **Import video**. On **Rooms**, click **Draw room rectangle** and drag across the floor of the first chamber. Name it and repeat for the second chamber.
2. Leave **Snap edges while drawing** checked to join the rooms at their doorway. A green guide appears when the edges are within 16 pixels on your screen. Releasing the mouse gives both rectangles the exact same boundary coordinate.
3. On **Detection**, choose **Light rat / dark floor** or **Dark rat / light floor**. Click **Sample rat** and drag a small patch inside the torso. Click **Sample floor** and drag a patch of nearby floor. The video pauses during each selection. A click measures one pixel. Escape cancels.
4. Read the median, mean and range on a scale from 0 (black) to 255 (white). **Use suggested cutoff** applies a value between the samples and shows the detection mask. Check frames from both rooms. The white foreground should cover the torso and the center marker should move with the rat. Click **Show detection mask** again to return to the video.
5. Drag the sliders for **Threshold**, **Minimum body area**, **Maximum body area** and **Tail / noise filter**, or enter an exact value beside a slider. The area limits are in square video pixels. Increasing the odd-width filter can remove thin tail pixels. Reduce it if the torso disappears.
6. On **Timing**, drag **Video start** and **Video end**, or enter exact times. Click **Analyze selected interval**. Click any visit to play from its start until its end. Use **Export CSV + session** to save the results.

### Fix short Outside intervals in an existing recording

1. Choose **Open results** and select the previous result folder's `session.json`. Its rooms, saved detection settings and analyzed interval are restored. Or open your original video and use **Rooms → Load setup**.
2. On **Rooms**, select one of the two rooms in the list. Click **Snap selected edges**. The neighboring room stays in place. For a larger gap, click **Redraw selected** and drag the room edge close to its neighbor. **Undo room change** restores the prior rectangles.
3. Click **Analyze selected interval** again and review the doorway crossings. A shared border assigns each detected center to one side. A center in an intentionally unassigned part of the tracking arena still counts as **Outside** for its full duration, even for a single frame. You can uncheck **Snap edges while drawing** to keep a doorway gap.

### When to use an empty-arena image

**Light rat / dark floor** and **Dark rat / light floor** both work with just the video. When floor markings or reflections have a similar brightness to the rat, **Empty-arena difference** compares each frame with a still image from the same camera position, image size and lighting, taken while the arena was empty. In that mode, the sampler measures the size of the brightness *change* from the reference. Hover over a sample readout to see its original pixel brightness.

The app starts with a 20-minute end time, clamped to the length of shorter files. You can use seconds, `MM:SS`, or `HH:MM:SS`, including fractional seconds.

| Goal | Video start | Video end |
|---|---|---|
| First 20 minutes of a 25-minute file | `00:00` | `20:00` |
| A 20-minute session starting 5 minutes in | `05:00` | `25:00` |
| Review a 30-second portion starting at 2 minutes | `02:00` | `02:30` |

All visit timestamps refer to the **original video timeline**. The export also includes session-relative start times.

## Live recording

1. Plug in the overhead USB camera and close other apps using it.
2. Select `Camera 0` and click **Connect**. Try `Camera 1`, etc., if needed. The app requests 1280 × 720; the actual camera size appears in the source panel. Draw boundaries at that actual size.
3. Define the rooms and adjust detection from the live preview.
4. Open **Timing** and set **Live duration** to, for example, `20:00`. The slider moves in whole minutes. The field also accepts fractional seconds and sessions longer than an hour.
5. Click **Start live recording**, choose a new MP4 filename, and begin. Timing starts on the first acquired frame after the start request.
6. The app stops and saves automatically at the duration, then opens the saved video and results for review. **Stop** ends early and saves the partial session.

The saved MP4 is raw camera video without the tracking overlay or audio. A folder with the same stem holds the CSV files and `session.json`. Keep that folder beside its video: it contains camera gap information used if the recording is analyzed again.

Capture timestamps come from the computer's monotonic clock. They reflect frame acquisition, not an external hardware trigger or the exact sensor exposure time. Encoding preserves those timestamps; it does not assume every camera frame arrives at 30 fps. Acquisition runs independently from the recording deadline so a stalled camera read cannot indefinitely delay file finalization. A device driver may still hold the camera until its blocked read returns.

A gap longer than 0.5 seconds is held for at most 0.5 seconds and then counted as `Untracked`. The limit is available as `max_gap_s` in the saved tracking setup/core API. Frame samples shorter than that remain limited by the camera's actual sampling rate. No behavioral transitions can be inferred between captured frames.

## How time is counted

- The segmented body center determines room membership. This is an image-mask centroid, **not a pose-model anatomical center**.
- Imported video uses frame presentation timestamps (PTS), including variable-frame-rate files. A frame's classification covers the interval until the next frame. The last frame uses its encoded duration when present, otherwise the nominal frame period.
- Start and end times clip these intervals exactly. Frame-level boundary changes still have the temporal resolution of the source video.
- Intervals are `[start, end)`. A center exactly on a shared vertical edge belongs to the room to its right; a shared horizontal edge belongs to the room below it.
- Consecutive samples in the same state form one visit. There is **no smoothing, minimum dwell threshold or automatic deletion of short visits**.
- No valid body, or multiple similarly sized candidate bodies, is recorded as `Untracked` with a reason. The previous room is not silently extended through lost detection.
- A valid center in an unassigned part of the tracking arena is `Outside`. Room times plus Outside/Untracked/Ambiguous sum to the analyzed duration. Total percentages use that whole duration as the denominator.

## Export files

| File | Contents |
|---|---|
| `visits.csv` | Sequential visits, room/status, source-video start/end, duration, timecodes, session-relative start |
| `summary.csv` | Seconds, percentage of all analyzed time, and visit count per room/status |
| `frames.csv` | Start/end/duration, center coordinates, zone, body area and detection reason for every measured interval |
| `session.json` | Source-video path, dimensions, requested/effective interval, completion state, timing method, zones, settings and any capture gaps |

Use **Open results** and select `session.json` to reload a session. If its source video has moved, the app asks you to locate it. A previous empty-arena analysis can be reviewed with just the video and the results folder. If its reference image has moved, load it again under **Detection** before reanalyzing.

## Limits of this version

This is a working prototype, with synthetic and automated tests, **not a validated behavioral-scoring instrument**. Compare it against manual scoring on representative footage from your actual apparatus before using its totals for research.

It assumes one animal, a stationary overhead camera, sufficient contrast, and reasonably steady lighting. Reflections, striped floors, shadows, occlusion, a moving camera, low contrast or a second bright/dark object can cause a false detection. Rectangle drawing is supported; arbitrary polygons, multiple-animal identity tracking and manual rescoring are not included. Camera audio is not recorded. A sudden process/computer crash can leave an MP4 unfinished; normal Stop and auto-stop finalize it.

The GUI, analysis, decoding/encoding and synthetic camera behavior were tested in Linux with offscreen Qt. A physical Windows camera and a packaged Windows executable were not available for direct testing. Use a short recording on your Windows PC before a full experiment.

## Reproduce the demo and tests

From a terminal in the extracted folder, after first setup:

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe tools\validate_demo.py
```

Regenerate the 90-second demo using the included original rat sprites:

```bat
.venv\Scripts\python.exe tools\generate_demo.py
```

Generate a 25-minute test file (the 90-second behavior repeats; video timestamps and frame labels cover the full 25 minutes). Use a separate folder so the shipped 90-second setup is preserved:

```bat
.venv\Scripts\python.exe tools\generate_demo.py --seconds 1500 --output demo_long\cpp_demo_25min.mp4
```

To recreate the 3-D sprites themselves, install Blender and run `blender -b -t 4 --python tools/render_rat.py`. Blender is **not needed to run the tracker or use the supplied demo**.

Headless analysis is also available:

```bat
.venv\Scripts\python.exe -m cpp_tracker.cli demo\cpp_demo_90s.mp4 --setup demo\demo_setup.json --start 10 --end 70 --output my_analysis
```

## Troubleshooting

- **`py` not found:** reinstall Python 3.12 with its launcher, then reopen the batch file.
- **Dependencies fail to install:** confirm 64-bit Python 3.11–3.13 and internet access. The exact tested versions are in `requirements.txt`.
- **Camera cannot open:** close Teams/Zoom/the Windows Camera app and try another camera number. Check Windows camera access for desktop apps.
- **All time is Untracked:** inspect the detection mask; adjust contrast method, threshold, filter size and body-area limits.
- **Wrong object is tracked:** tighten room boundaries to the arena floor, adjust area limits, or use an empty-arena reference. Check representative positions in both rooms.
- **Finding a control.** Choose **Rooms**, **Detection** or **Timing**. Each tab scrolls independently. Analyze, Record, Stop and Export stay below the tabs.
- **Video fails to decode / lacks duration or timestamps:** convert or remux it to a standard MP4 preserving timing, then retry.

## Source layout and references

`cpp_tracker/core.py` contains geometry, segmentation and accounting; `video.py` handles timestamp-based import; `capture.py` handles camera acquisition and timestamped MP4; `app.py` is the Qt desktop interface; `cli.py` offers headless analysis. Original synthetic-video assets and renderer scripts are included.

Implementation references: [Qt for Python](https://doc.qt.io/qtforpython-6/quickstart.html), [OpenCV contour moments](https://docs.opencv.org/4.x/dd/d49/tutorial_py_contour_features.html), [PyAV video frames](https://pyav.org/docs/stable/api/video.html). Dependencies retain their own licenses.

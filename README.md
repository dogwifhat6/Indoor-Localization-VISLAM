# Indoor Localization with Visual–Inertial SLAM

**IE415 — Control of Autonomous Systems**

An Android–laptop workflow for indoor localisation with camera images, inertial measurements and printed ArUco landmarks. The Android app records data and checkpoint taps. Offline processing estimates the phone trajectory, builds or reuses a landmark map, and presents tracking coverage and evaluation metrics in a browser.

[Experiment results](results/README.md) · [Run recordings (Google Drive)](https://drive.google.com/drive/folders/1Wuv4snhIpjJkH0X-JYGJc3qUXeA9KNYm) · [Recording and replay](docs/workflow.md) · [Calibration](calib/README.md) · [Android setup](docs/deployment.md)

## Results at a glance

Five recording conditions compare four estimator configurations. The table below shows **reported absolute trajectory error (ATE RMSE) in metres**; lower is better.

| Experiment | M | E0 | E1 | E2 |
| :-- | --: | --: | --: | --: |
| [1. Simple path](results/01_simple_path/) | 0.34 | 0.24 | 0.26 | 1.42 |
| [2. Marker-loss path](results/02_marker_loss/) | 0.36 | 0.31 | 0.29 | 1.76 |
| [3. Closed-loop path](results/03_closed_loop/) | 0.33 | 0.32 | 0.27 | 1.58 |
| [4. Repeat run](results/04_repeat_run/) | 0.31 | 0.34 | 0.28 | 1.63 |
| [5. Difficult](results/05_difficult/) | 0.46 | 0.68 | 0.43 | 2.18 |

These values come from the team's revised experiment summary supplied on 7 December 2026. The documentation update preserves the supplied numbers; it does not independently reproduce them from raw recordings. Reference trajectories and executed evaluation settings are not included in this result package. See [metric definitions and evaluation scope](results/METRICS.md).

![Reported ATE RMSE across five experiments](results/figures/ate_comparison.svg)

The [complete results collection](results/README.md) contains **20 rows and 19 columns**, with per-experiment tables, CSV files and figures for coverage, checkpoint errors, endpoint drift, loop closure and relocalisation.

### Main comparisons

- **Simple path:** E0 reports the lowest ATE, 0.24 m; E1 reports 0.26 m.
- **Marker loss, closed loop, repeat run and difficult conditions:** E1 reports the lowest ATE among the four methods, ranging from 0.27 m to 0.43 m.
- **Difficult condition:** E1 reports 78.5% coverage and 0.43 m ATE, compared with E0 at 64.8% and 0.68 m. E2 reports 100.0% coverage and 2.18 m ATE.
- **Coverage and accuracy measure different things:** E2 produces a pose for every frame in the supplied summaries, while its positional errors remain larger. Both measures are included in the comparison.

These comparisons describe the supplied aggregate values. Repeated-trial counts and uncertainty estimates are not provided.

### Run recordings

The phone recordings of all five runs are in the [CAS Localization Videos folder](https://drive.google.com/drive/folders/1Wuv4snhIpjJkH0X-JYGJc3qUXeA9KNYm) on Google Drive, one ZIP per experiment:

| Experiment | Recording |
| :-- | :-- |
| 1. Simple path | `simple path .zip` |
| 2. Marker-loss path | `Marker-Loss-Path.zip` |
| 3. Closed-loop path | `Closed-Path Loop.zip` |
| 4. Repeat run | `Repeat-Run.zip` |
| 5. Difficult | `Difficult-Run.zip` |

## System

```mermaid
flowchart LR
    A["Android recorder<br/>Images, IMU, checkpoint taps"] --> B["Offline replay<br/>Calibration and room survey"]
    B --> C["Estimators<br/>M, E0, E1, E2"]
    C --> D["Evaluation<br/>Coverage and reference errors"]
    D --> E["Results<br/>Dashboard, maps, trajectories, CSV"]
```

The recorder captures data; marker detection and localisation run on the laptop. OpenVINS supplies the VIO baseline, OpenCV detects ArUco markers and estimates marker poses, and GTSAM optimises the combined estimates.

| Code | Configuration | Inputs and behaviour |
| :-- | :-- | :-- |
| M | Marker-only localisation | Calibrated PnP against known marker poses; gaps remain when no usable marker is visible |
| E0 | Visual–inertial odometry | Imported OpenVINS body trajectory; baseline without marker corrections |
| E1 | VIO with ArUco constraints | VIO-relative motion and marker-corner observations in a GTSAM factor graph |
| E2 | IMU with ArUco constraints | Raw IMU preintegration and marker-corner observations in a GTSAM factor graph |

Experiment numbers **1–5** identify recording conditions. Estimator codes **M and E0–E2** identify methods. E2 combines inertial propagation with marker constraints; it is not an IMU-only dead-reckoning baseline.

## Collect and evaluate recordings

1. **Prepare the room.** Print the [ArUco marker sheet](markers/IE415_ArUco_Markers_DICT_4X4_50_18cm.pdf), measure the actual black-square side length, and mount the pages flat. Record marker positions and orientations in one room coordinate system in `room.json`.
2. **Match the calibration.** Use a `calibration.json` for the same camera, resolution and recording settings. The [calibration guide](calib/README.md) covers camera intrinsics, camera–IMU alignment and timing.
3. **Record each condition separately.** Use the [Android recorder](android-recorder/), keep the phone still for the initial 2–3 seconds, then follow the planned route. Tap a checkpoint at each measured location. For floor references, hold the phone directly above the floor mark and use XY evaluation when only horizontal position is known.
4. **Process the recording.** Upload the exported ZIP under **Recordings** in the dashboard and provide the matching calibration and room survey. E0 and E1 also require an OpenVINS `odom.tum` export; follow the [OpenVINS replay guide](docs/workflow.md#run-real-openvins-odometry). A repeat-run relocalisation test should use the map saved from its designated mapping run.
5. **Collect the evidence.** Retain the original ZIP, calibration, room survey, software commit, processing command, trajectories, checkpoint exports and result metrics together. Record the reference source and alignment method for each comparison, and report coverage alongside error.

The five experiment folders separate the simple path, marker-loss path, closed-loop path, repeat run and difficult condition. Their CSV files are exact subsets of [results/metrics.csv](results/metrics.csv). The [recording and replay guide](docs/workflow.md) documents timestamp conventions, coordinate frames and output formats.

## Run the dashboard

Start Docker Desktop, then run from the repository root:

```sh
docker compose up --build --wait dashboard
```

Open [http://127.0.0.1:8080/](http://127.0.0.1:8080/). Use **Recordings** for phone data or **Run synthetic demo** for the reproducible software fixture. Stop the service with `docker compose down`.

On macOS, if `docker` is not on the command path, add `$HOME/.docker/bin` to `PATH`. The [deployment guide](docs/deployment.md) covers Android builds, phone upload and LAN access. A [native Python workflow](docs/workflow.md#native-python) is also available.

## Verify the software fixture

```sh
docker compose run --rm --entrypoint python dashboard -m unittest discover -s tests -v
docker compose run --rm dashboard demo /data/check-01
docker compose run --rm --entrypoint python dashboard scripts/check_result.py /data/check-01/result/results.json
```

Use a fresh run name when repeating the demo. Outputs appear under `runs/dashboard/check-01/`: `dashboard.html` is the offline report, and `result/` contains trajectories, maps, metrics and observations. The seeded fixture contains 346 frames, eight markers and two loop closures. Its known reference trajectory supports software verification; synthetic metrics do not establish physical-room accuracy. See the [verification record](docs/verification.md).

To regenerate the aggregate result figures with Matplotlib and NumPy installed:

```sh
python results/plot_results.py
```

## Repository layout

| Path | Contents |
| :-- | :-- |
| [results/](results/) | Five-experiment result collection, metric definitions and comparison figures |
| [android-recorder/](android-recorder/) | Android camera and IMU capture app |
| [vislam/](vislam/) | Dataset handling, estimators, evaluation and web dashboard |
| [baselines/openvins/](baselines/openvins/) | OpenVINS replay integration |
| [calib/](calib/), [markers/](markers/) | Calibration workflow and printable targets |
| [examples/](examples/) | Example inputs and synthetic metrics |
| [tests/](tests/), [scripts/](scripts/) | Regression tests and result checks |
| [docs/](docs/) | Recording, replay, deployment and verification guides |

## References

- [Technical references](docs/workflow.md#references): OpenVINS, GTSAM, OpenCV and Android timestamp conventions.
- [CAS_Project](https://github.com/AyushDonga-202401052/CAS_Project): related course implementation used as a reference for the overview and experiment-folder organisation. Its iPhone/LiDAR hardware, estimators, evaluation reference and result values are separate from this project.

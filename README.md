# Indoor Localization with Visual–Inertial SLAM

This project records camera and inertial data on an Android phone, estimates the phone's path on a laptop, maps printed ArUco markers, and displays trajectories and errors in a browser. A reproducible synthetic room loop exercises the complete processing pipeline. Physical accuracy still needs to be measured with a calibrated phone and surveyed room.

## Quick start

Install Docker Desktop, start its engine, and run these commands from the repository root:

```sh
docker compose up --build --wait dashboard
```

Open [http://127.0.0.1:8080/](http://127.0.0.1:8080/) and select **Run synthetic demo**. Stop the service with `docker compose down`. On macOS, if the Docker command is not on your path, add `$HOME/.docker/bin` to `PATH`.

## Verify the synthetic demo

```sh
docker compose run --rm --entrypoint python dashboard -m unittest discover -s tests -v
docker compose run --rm dashboard demo /data/check-01
docker compose run --rm --entrypoint python dashboard scripts/check_result.py /data/check-01/result/results.json
```

Use a new name instead of `check-01` when repeating the demo. The files appear in `runs/dashboard/check-01/`: `dashboard.html` is the offline report, and `result/` contains trajectories, map, metrics and observations. The seeded run has 346 frames, eight markers and two loop closures. Its known reference trajectory makes algorithm comparisons possible; these synthetic errors do **not** establish phone or room accuracy. See the [verification record](docs/verification.md) for the latest executed checks.

## Process a phone recording

1. Print and measure the [marker sheet](markers/IE415_ArUco_Markers_DICT_4X4_50_18cm.pdf). Mount the markers flat and survey their positions in one room coordinate system.
2. Calibrate the phone camera and IMU using the [calibration guide](calib/README.md). Record a walk with the [Android recorder](android-recorder/) and export its ZIP.
3. Start the dashboard, upload the ZIP under **Recordings**, and supply the matching `calibration.json` and surveyed `room.json`. E0 and E1 also require an OpenVINS body trajectory in `odom.tum`; the [replay guide](docs/workflow.md#run-real-openvins-odometry) explains how to produce it.
4. Process the recording, inspect tracking coverage and marker detections, then compare estimated positions with measured checkpoints. Save the report, CSV files, layout measurements and raw recording together.

The recorder captures images and IMU samples; marker detection and localization happen during laptop replay. The [recording and replay guide](docs/workflow.md) specifies file formats, coordinate frames, estimators and commands. The [deployment guide](docs/deployment.md) covers Android builds and LAN upload.

## Estimators

| ID | Method |
| --- | --- |
| E0 | Imported OpenVINS visual–inertial odometry baseline |
| E1 | E0 relative motion plus ArUco corner observations in a GTSAM factor graph |
| E2 | IMU preintegration plus ArUco corner observations in a GTSAM factor graph |
| M | Marker-only pose estimates from known landmarks on visible frames |

E1 and E2 use marker observations to constrain drift. M has gaps when no usable marker is visible. For the demo, E0 includes deliberately injected drift. Real-room comparisons require a measured reference and must report tracking coverage as well as error.

## Repository layout

| Path | Contents |
| --- | --- |
| `android-recorder/` | Android camera and IMU recorder |
| `calib/`, `markers/` | Calibration instructions and printable targets |
| `vislam/` | Dataset handling, geometry, estimators, evaluation and web service |
| `baselines/openvins/` | OpenVINS replay integration |
| `examples/` | Example inputs and simulated metrics |
| `tests/`, `scripts/` | Regression tests and result checker |
| `docs/` | Recording, deployment and verification guides |

Current implementation and remaining physical work are summarized in [project status](PROJECT_PROGRESS.md). OpenCV, OpenVINS, GTSAM and Plotly provide the underlying computer vision, odometry, optimization and plotting routines; the [technical guide](docs/workflow.md#references) links their sources.

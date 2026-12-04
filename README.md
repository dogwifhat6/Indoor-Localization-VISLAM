# Scooty Diva trajectory

A phone records camera and IMU data. A laptop estimates the trajectory, maps ArUco landmarks, and displays the results in a browser. This checkpoint is verified with synthetic data. Calibrated phone and measured-room experiments are pending.

See [team integration](docs/team-guide.md), [current progress](PROJECT_PROGRESS.md), [recording and replay](docs/workflow.md), and [deployment](docs/deployment.md).

## Run locally

Start Docker Desktop. From the completed repository after all three patches have merged, run the following commands.

```sh
docker compose up --build --wait dashboard
docker compose ps dashboard
```

Open [the local dashboard](http://127.0.0.1:8080/) and select **Run synthetic demo**. Upload a recording through **Recordings**. Stop the service with `docker compose down`. On macOS, if Docker is missing from the terminal path, run `export PATH="$HOME/.docker/bin:$PATH"` first.

## Verify

```sh
docker compose run --rm --entrypoint python dashboard -m unittest discover -s tests -v
docker compose run --rm dashboard demo /data/check-01
docker compose run --rm --entrypoint python dashboard scripts/check_result.py /data/check-01/result/results.json
```

Choose a new output folder for each replay. The seeded loop contains 346 frames, eight landmarks and two loop closures. The HTML report and CSV are saved under `runs/dashboard/check-01/`. The [verification record](docs/verification.md) lists checks performed for this package.

## Process a phone recording

Upload a ZIP with `cam0/data.csv`, camera images and `imu0/data.csv`. Supply the phone's calibration. E0 and E1 also require an OpenVINS body trajectory in `odom.tum`. A measured `room.json` supports anchored mapping and checkpoint evaluation. Select the estimators and start processing. A saved map can be loaded for a subsequent walk.

| Estimator | Method |
| --- | --- |
| E0 | Imported OpenVINS visual–inertial odometry. The one-click fixture uses deliberately injected drift. |
| E1 | Relative odometry and ArUco corner factors in a GTSAM graph. |
| E2 | IMU preintegration and ArUco corner factors. |
| M | Marker-only pose estimation against known landmarks. |

## Source layout

| Location | Responsibility |
| --- | --- |
| `android-recorder/`, `calib/` | Phone capture and calibration workflow |
| `vislam/dataset.py`, `geometry.py`, `synthetic.py` | Data contracts, coordinate transforms and reproducible inputs |
| `vislam/markers.py`, `graph.py`, `pipeline.py`, `evaluation.py` | Estimation, map construction and quantitative evaluation |
| `baselines/openvins/` | Replay integration with upstream OpenVINS |
| `vislam/server.py`, `vislam/web/` | Upload API, jobs, dashboard and offline report interface |
| `tests/`, `scripts/` | Regression checks and synthetic result verification |
| `docs/issues/`, `docs/pull-requests/` | Twelve issue briefs and three PR descriptions |

OpenCV, OpenVINS, GTSAM and Plotly provide the underlying vision, odometry, optimization and plotting routines. Project-specific code supplies capture, data handling, graph integration, the processing workflow and the interface. See [technical details and references](docs/workflow.md).

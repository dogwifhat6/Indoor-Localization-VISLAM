# Project status

The repository contains an Android recorder, calibration and data validation tools, OpenVINS replay integration, GTSAM estimators, ArUco mapping, a browser dashboard, Docker configuration and quantitative evaluation.

## Verified in software

On 6 December 2026, the Docker synthetic demo completed from GitHub `main` at commit `5ee75fd2f32aaca36d3947293d808596c566c437`. The result checker found four estimators, 346 frames, eight markers and two loop closures. All 16 Docker regression tests passed. See [verification](docs/verification.md) for commands and outputs.

| Estimator | Synthetic position RMSE | Coverage |
| --- | ---: | ---: |
| E0 | 0.598 m | 100% |
| E1 | 0.138 m | 100% |
| E2 | 0.018 m | 100% |
| M | 0.100 m | 70.5% |

The fixture deliberately injects E0 drift. These numbers describe generated data and are not measurements of the Android phone in a room.

## Physical verification still required

1. Install the Android recorder on a suitable phone and confirm camera, IMU and timestamp rates on the device.
2. Calibrate that phone using the same capture settings as the experiment.
3. Print targets at 100%, measure the actual marker squares, mount them flat, and survey marker and checkpoint coordinates.
4. Record a room loop and a separate revisit. Run OpenVINS, process all applicable estimators, and check coverage, drift, checkpoint error and saved-map relocalization.
5. Repeat the course-required experiments and prepare the technical report, video, presentation and live demonstration with real measurements.

The [README](README.md) gives the shortest run path. The [recording workflow](docs/workflow.md) contains the physical data contract and replay commands.

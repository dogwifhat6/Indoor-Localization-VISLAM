# Verification record

## Current GitHub `main` check — 6 December 2026

Commit tested: `5ee75fd2f32aaca36d3947293d808596c566c437`. Platform: Docker Desktop on macOS, Linux ARM64 container, Python 3.11. The run used the repository's generated room loop, not Android hardware.

```sh
docker compose run --build --rm dashboard demo /data/check-20261206
docker compose run --rm --entrypoint python dashboard scripts/check_result.py /data/check-20261206/result/results.json
docker compose run --rm --entrypoint python dashboard -m unittest discover -s tests -v
```

| Check | Observed result |
| --- | --- |
| Docker image build and synthetic replay | Completed |
| ArUco detections | 346 frames |
| Result checker | Passed: four estimators, 346 frames, eight markers, two loop closures |
| Regression tests | 16 passed |

| Estimator | Position RMSE | Endpoint drift | Coverage |
| --- | ---: | ---: | ---: |
| E0 | 0.598 m | 1.097 m | 100% |
| E1 | 0.138 m | 0.010 m | 100% |
| E2 | 0.018 m | 0.012 m | 100% |
| M | 0.100 m | 0.000 m | 70.5% |

The output includes `dashboard.html`, `result/results.json`, `result/metrics.csv`, `result/map.json` and trajectory files under `runs/dashboard/check-20261206/`. This directory is ignored by Git and can be regenerated with the commands above. A test emitted a dependency deprecation warning from Starlette about `httpx`; all assertions passed.

E0 drift is deliberately injected into this one-click fixture. These errors are simulation results, not evidence of measured-room accuracy. Earlier checks of saved-map revisit, imported OpenVINS output and dashboard interactions are separate from the current run and are not claimed as rerun here.

## Physical checks outstanding

The Android APK has been built previously, but a phone recording and physical accuracy study have not been verified in this check. Required evidence includes phone camera/IMU calibration, measured marker and checkpoint positions, a raw room recording, OpenVINS output, estimator coverage and errors, a revisit using the saved map, and the course-required experiment comparisons. See the [recording workflow](workflow.md) and [project status](../PROJECT_PROGRESS.md).

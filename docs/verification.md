# Verification record

Prepared 27 November 2026. This record concerns the supplied source and synthetic fixtures. Hardware accuracy remains pending.

| Check | Result |
| --- | --- |
| Native Python regression suite | 16 tests passed |
| Docker image build | Passed on Linux ARM64 with Python 3.11 |
| Docker regression suite | 16 tests passed |
| Docker synthetic replay | Four estimators, 346 frames, eight mapped markers and two loop closures |
| Synthetic-result checker | Passed with a 0.02 m absolute tolerance around the recorded RMSE values |
| Saved-map revisit | E1 and M completed on a separate simulated walk |
| Existing OpenVINS trajectory import | E0 and E1 completed with 91.3% coverage |
| Native dashboard browser checks | Desktop at 1440 px and mobile at 390 px, navigation, playback, 3D map and CSV download passed |
| Docker dashboard health check | Healthy on local port 8386 |
| Docker browser workflow | ZIP upload, processing, seeking, Escape-to-close and reduced-motion rendering passed at 390 px |
| Reload during replay | Restored the active job and displayed its completed result |
| Standalone HTML | Opened through a file URL, displayed map and evaluation |
| Patch integration | Applied all three patches to a fresh starter, ran each stage's tests and matched the completed project byte for byte |

Docker dependencies resolved to NumPy 2.4.6, SciPy 1.17.1, OpenCV 4.14.0.94, GTSAM 4.3.0, FastAPI 0.165.0 and Plotly 6.9.0 during this check. Dependency ranges allow future compatible releases. The test client emits an upstream deprecation warning about httpx. All API assertions pass with the installed version.

## Synthetic metrics

| Estimator | Position RMSE | Coverage |
| --- | ---: | ---: |
| E0 | 0.598 m | 100% |
| E1 | 0.138 m | 100% |
| E2 | 0.018 m | 100% |
| M | 0.100 m | 70.5% |

The one-click fixture deliberately injects E0 drift. The separate OpenVINS trajectory replay produces 3.329 m for E0 and 2.327 m for E1 at 91.3% coverage. The saved-map revisit produces about 0.128 m for E1. These figures describe simulated recordings.

## Remaining verification

The Android recorder previously built successfully. This update includes its source and build instructions. Physical capture, phone calibration, camera–IMU alignment and measured-room accuracy require a device session. The optional OpenVINS container build and an AMD64 Docker build were not rerun during this preparation. The native OpenVINS executable was previously exercised, and this update rechecked its saved trajectory through the current pipeline.

Follow `team-guide.md` for stage-specific commands and the README for the complete Docker workflow. Use a fresh result directory for each replay. Record both the platform and the data source when publishing new results.

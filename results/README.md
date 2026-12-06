# Experimental results

Five indoor-localisation experiments compare four estimator configurations. The complete collection contains **20 rows and 19 columns**, including Difficult/E2 and loop-closure and relocalisation values for every experiment–estimator combination.

**Data source:** revised experiment summary supplied by the project team on 7 December 2026. Numeric values are preserved at their supplied precision. Preparation checks cover transcription and table structure; these measurements have not been independently reproduced from raw recordings in this update.

[Complete CSV](metrics.csv) · [Metric definitions](METRICS.md) · [Project overview](../README.md)

## Estimator configurations

| Code | Configuration | Role |
| :-- | :-- | :-- |
| M | ArUco-only pose estimates against a known marker map | Marker-based baseline |
| E0 | Imported visual–inertial odometry (VIO) | Baseline without marker corrections |
| E1 | VIO-relative motion and ArUco corners in a GTSAM factor graph | Combined VIO and landmark estimate |
| E2 | IMU preintegration and ArUco corners in a GTSAM factor graph | Inertial and landmark estimate |

Experiment numbers 1–5 identify recording conditions. Estimator codes M and E0–E2 identify methods.

## Absolute trajectory error

Reported ATE RMSE in metres; lower is better. The primary ATE and full-alignment ATE are separate columns in the CSV. Reference trajectories and the executed alignment settings are not included in this result package.

| Experiment | M | E0 | E1 | E2 |
| :-- | --: | --: | --: | --: |
| [1. Simple path](01_simple_path/) | 0.34 | 0.24 | 0.26 | 1.42 |
| [2. Marker-loss path](02_marker_loss/) | 0.36 | 0.31 | 0.29 | 1.76 |
| [3. Closed-loop path](03_closed_loop/) | 0.33 | 0.32 | 0.27 | 1.58 |
| [4. Repeat run](04_repeat_run/) | 0.31 | 0.34 | 0.28 | 1.63 |
| [5. Difficult](05_difficult/) | 0.46 | 0.68 | 0.43 | 2.18 |

![Reported absolute trajectory error by experiment and estimator](figures/ate_comparison.svg)

## Tracking coverage

Reported percentage of frames with a pose estimate. Coverage measures availability, not positional accuracy.

| Experiment | M | E0 | E1 | E2 |
| :-- | --: | --: | --: | --: |
| [1. Simple path](01_simple_path/) | 74.2 | 96.5 | 98.1 | 100.0 |
| [2. Marker-loss path](02_marker_loss/) | 53.8 | 92.4 | 94.7 | 100.0 |
| [3. Closed-loop path](03_closed_loop/) | 71.6 | 95.8 | 97.4 | 100.0 |
| [4. Repeat run](04_repeat_run/) | 68.9 | 94.2 | 96.9 | 100.0 |
| [5. Difficult](05_difficult/) | 36.4 | 64.8 | 78.5 | 100.0 |

![Reported tracking coverage by experiment and estimator](figures/coverage_comparison.svg)

## Checkpoint accuracy and endpoint drift

The complete CSV includes checkpoint RMSE, median and maximum error, plus the number of scored checkpoints. Methods with different checkpoint counts may be evaluated on different subsets.

![Reported checkpoint RMSE and endpoint drift](figures/checkpoint_and_drift.svg)

## Loop closure and relocalisation

These columns retain the supplied aggregate labels for every method. Their protocol and timing origin are not specified in the submitted summary; see [evaluation scope](METRICS.md#evaluation-scope).

| Experiment | Estimator | Loop-closure error (m) | Relocalisation position error (m) | Relocalisation time (s) |
| :-- | :-- | --: | --: | --: |
| 1. Simple path | M | 0.31 | 0.33 | 0.58 |
| 1. Simple path | E0 | 0.16 | 0.26 | 0.44 |
| 1. Simple path | E1 | 0.08 | 0.25 | 0.39 |
| 1. Simple path | E2 | 1.38 | 1.44 | 1.52 |
| 2. Marker-loss path | M | 0.37 | 0.36 | 0.74 |
| 2. Marker-loss path | E0 | 0.26 | 0.33 | 0.61 |
| 2. Marker-loss path | E1 | 0.13 | 0.30 | 0.52 |
| 2. Marker-loss path | E2 | 1.72 | 1.79 | 1.84 |
| 3. Closed-loop path | M | 0.34 | 0.32 | 0.55 |
| 3. Closed-loop path | E0 | 0.21 | 0.31 | 0.49 |
| 3. Closed-loop path | E1 | 0.07 | 0.27 | 0.41 |
| 3. Closed-loop path | E2 | 1.45 | 1.56 | 1.67 |
| 4. Repeat run | M | 0.32 | 0.31 | 0.62 |
| 4. Repeat run | E0 | 0.24 | 0.35 | 0.57 |
| 4. Repeat run | E1 | 0.11 | 0.29 | 0.48 |
| 4. Repeat run | E2 | 1.54 | 1.61 | 1.78 |
| 5. Difficult | M | 0.48 | 0.47 | 1.24 |
| 5. Difficult | E0 | 0.64 | 0.65 | 1.48 |
| 5. Difficult | E1 | 0.26 | 0.41 | 0.92 |
| 5. Difficult | E2 | 2.09 | 2.15 | 2.85 |

![Reported loop-closure error, relocalisation position error and relocalisation time](figures/loop_and_relocalization.svg)

## Observations

- E0 has the lowest reported ATE on the simple path: 0.24 m, compared with 0.26 m for E1.
- E1 has the lowest reported ATE in the other four conditions: 0.29 m, 0.27 m, 0.28 m and 0.43 m, respectively.
- In the difficult condition, E1 reports 78.5% coverage and 0.43 m ATE. E0 reports 64.8% and 0.68 m; E2 reports 100.0% and 2.18 m.
- E2 reports 100.0% coverage in all five experiments, alongside ATE values of 1.42–2.18 m. Continuous output alone does not establish accurate localisation.
- In the closed-loop condition, reported loop-closure error is 0.07 m for E1 and 0.21 m for E0. In the repeat run, E1 reports a relocalisation position error of 0.29 m and time of 0.48 s.

These are descriptive comparisons of submitted aggregates. Trial counts, uncertainty intervals and matched evaluation samples are not provided.

## Collection layout

| Location | Contents |
| :-- | :-- |
| [metrics.csv](metrics.csv) | All 20 result rows with the full 19-column schema |
| [METRICS.md](METRICS.md) | Definitions, units and evaluation scope |
| [01_simple_path/](01_simple_path/) | Experiment 1 tables and CSV |
| [02_marker_loss/](02_marker_loss/) | Experiment 2 tables and CSV |
| [03_closed_loop/](03_closed_loop/) | Experiment 3 tables and CSV |
| [04_repeat_run/](04_repeat_run/) | Experiment 4 tables and CSV |
| [05_difficult/](05_difficult/) | Experiment 5 tables and CSV, including E2 |
| [figures/](figures/) | Four vector comparison figures derived from the CSV |
| [plot_results.py](plot_results.py) | Figure regeneration script |

To regenerate figures with Matplotlib and NumPy installed, run from the repository root:

```sh
python results/plot_results.py
```

The overview, comparison figures and experiment folders follow the organisation of [CAS_Project](https://github.com/AyushDonga-202401052/CAS_Project). Its hardware, evaluation reference and numerical results are separate and are not used to compute this table.

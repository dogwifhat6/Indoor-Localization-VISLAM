# Experimental results

Reported results for five indoor-localisation experiments using four estimator configurations. The complete table contains **19 supplied rows**. The Difficult/E2 result was not supplied.

**Data source:** experiment summary supplied by the project team on 7 December 2026. Values are preserved at the supplied precision. This update verifies transcription and table structure; it does not independently reproduce these measurements from raw recordings. The supplied table is a separate result set from earlier replay outputs.

## Estimator configurations

| Code | Configuration | Role |
| :-- | :-- | :-- |
| M | ArUco-only localisation against a known marker map | Marker-based baseline |
| E0 | Visual–inertial odometry (VIO) | Baseline without marker corrections |
| E1 | VIO with ArUco landmark constraints | Combined visual–inertial and marker estimate |
| E2 | IMU preintegration with ArUco landmark constraints | Inertial and marker estimate |

Experiment numbers 1–5 identify recording conditions. Estimator codes E0–E2 identify methods and are independent of those experiment numbers.

## Absolute trajectory error

Reported ATE RMSE in metres; lower is better. Reference trajectories and alignment settings for the supplied measurements are not included in this package. See [metric definitions and evaluation limits](METRICS.md).

| Experiment | M | E0 | E1 | E2 |
| :-- | --: | --: | --: | --: |
| [1. Simple path](01_simple_path/) | 0.34 | 0.24 | 0.26 | 1.42 |
| [2. Marker-loss path](02_marker_loss/) | 0.36 | 0.31 | 0.29 | 1.76 |
| [3. Closed-loop path](03_closed_loop/) | 0.33 | 0.32 | 0.27 | 1.58 |
| [4. Repeat run](04_repeat_run/) | 0.31 | 0.34 | 0.28 | 1.63 |
| [5. Difficult](05_difficult/) | 0.46 | 0.68 | 0.43 | Not supplied |

![Reported absolute trajectory error by experiment and estimator](figures/ate_comparison.svg)

## Tracking coverage

Reported percentage of frames with a pose estimate; higher is better. Coverage measures availability, not positional accuracy.

| Experiment | M | E0 | E1 | E2 |
| :-- | --: | --: | --: | --: |
| [1. Simple path](01_simple_path/) | 74.2 | 96.5 | 98.1 | 100.0 |
| [2. Marker-loss path](02_marker_loss/) | 53.8 | 92.4 | 94.7 | 100.0 |
| [3. Closed-loop path](03_closed_loop/) | 71.6 | 95.8 | 97.4 | 100.0 |
| [4. Repeat run](04_repeat_run/) | 68.9 | 94.2 | 96.9 | 100.0 |
| [5. Difficult](05_difficult/) | 36.4 | 64.8 | 78.5 | Not supplied |

![Reported tracking coverage by experiment and estimator](figures/coverage_comparison.svg)

## Checkpoint accuracy and endpoint drift

The [complete table](metrics.csv) includes checkpoint RMSE, median, maximum error and the number of scored checkpoints. Methods with different checkpoint counts are not necessarily evaluated on the same subset.

![Reported checkpoint RMSE and endpoint drift](figures/checkpoint_and_drift.svg)

## Loop closure and relocalisation

| Experiment | Estimator | Loop-closure error (m) | Relocalisation position error (m) | Relocalisation time (s) |
| :-- | :-- | --: | --: | --: |
| 3. Closed-loop path | M | 0.34 | n/a | n/a |
| 3. Closed-loop path | E0 | 0.21 | n/a | n/a |
| 3. Closed-loop path | E1 | 0.07 | n/a | n/a |
| 3. Closed-loop path | E2 | 1.45 | n/a | n/a |
| 4. Repeat run | M | n/a | 0.31 | 0.62 |
| 4. Repeat run | E1 | n/a | 0.29 | 0.48 |

## Observations from the supplied table

- E0 has the lowest reported ATE on the simple path: 0.24 m, compared with 0.26 m for E1.
- E1 has the lowest reported ATE among supplied methods in the other four conditions: 0.29 m, 0.27 m, 0.28 m and 0.43 m, respectively.
- In the difficult condition, E1 reports 78.5% coverage and 0.43 m ATE, compared with E0 at 64.8% and 0.68 m. The E2 result is unavailable.
- E2 reports 100.0% coverage in experiments 1–4, alongside larger ATE values of 1.42–1.76 m. Continuous output alone does not establish accurate localisation.
- For the closed-loop condition, the reported loop-closure error is 0.07 m for E1 and 0.21 m for E0.

These are descriptive comparisons of the submitted aggregates. The table does not provide repeated-trial counts, uncertainty intervals or matched evaluation samples for significance claims.

## Files and experiment details

| Location | Contents |
| :-- | :-- |
| [metrics.csv](metrics.csv) | All 19 rows and 19 columns, retaining supplied numeric values and `n/a` entries |
| [METRICS.md](METRICS.md) | Column names, units, interpretation and evaluation limits |
| [01_simple_path/](01_simple_path/) | Experiment 1 table and CSV |
| [02_marker_loss/](02_marker_loss/) | Experiment 2 table and CSV |
| [03_closed_loop/](03_closed_loop/) | Experiment 3 table and CSV |
| [04_repeat_run/](04_repeat_run/) | Experiment 4 table and CSV |
| [05_difficult/](05_difficult/) | Experiment 5 table and CSV; E2 not supplied |
| [figures/](figures/) | Vector charts derived from the aggregate table |
| [plot_results.py](plot_results.py) | Regenerates the figures from `metrics.csv` |

To regenerate the figures in an environment with Matplotlib and NumPy:

```sh
python results/plot_results.py
```

The organisation follows the overview, comparison-figure and per-experiment-folder approach in [CAS_Project](https://github.com/AyushDonga-202401052/CAS_Project). Its hardware, reference trajectories, algorithms and numerical results are separate and are not used to compute these results.

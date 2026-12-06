# 04 — Repeat run

[All experiments](../README.md) · [Complete metrics](metrics.csv) · [Metric definitions](../METRICS.md)

Team-reported aggregate results for all four estimator configurations. Values retain the supplied precision; [evaluation scope](../METRICS.md#evaluation-scope) explains their interpretation.

## Trajectory and checkpoint metrics

| Estimator | Coverage (%) | ATE RMSE (m) | Heading RMSE (deg) | Endpoint drift (m) | Checkpoint RMSE (m) | Checkpoints |
| :-- | --: | --: | --: | --: | --: | --: |
| M | 68.9 | 0.31 | 3.5 | 0.12 | 0.32 | 5 |
| E0 | 94.2 | 0.34 | 4.2 | 0.22 | 0.33 | 6 |
| E1 | 96.9 | 0.28 | 2.4 | 0.10 | 0.27 | 6 |
| E2 | 100.0 | 1.63 | 28.1 | 1.91 | 1.69 | 6 |

## Loop closure and relocalisation

| Estimator | Loop-closure error (m) | Relocalisation position error (m) | Relocalisation time (s) |
| :-- | --: | --: | --: |
| M | 0.32 | 0.31 | 0.62 |
| E0 | 0.24 | 0.35 | 0.57 |
| E1 | 0.11 | 0.29 | 0.48 |
| E2 | 1.54 | 1.61 | 1.78 |

The final three columns retain the supplied aggregate labels. They do not by themselves establish a native loop-closure or relocalisation stage in each estimator.

# 03 — Closed-loop path

[All experiments](../README.md) · [Complete metrics](metrics.csv) · [Metric definitions](../METRICS.md)

Team-reported aggregate results for all four estimator configurations. Values retain the supplied precision; [evaluation scope](../METRICS.md#evaluation-scope) explains their interpretation.

## Trajectory and checkpoint metrics

| Estimator | Coverage (%) | ATE RMSE (m) | Heading RMSE (deg) | Endpoint drift (m) | Checkpoint RMSE (m) | Checkpoints |
| :-- | --: | --: | --: | --: | --: | --: |
| M | 71.6 | 0.33 | 3.2 | 0.09 | 0.34 | 8 |
| E0 | 95.8 | 0.32 | 3.9 | 0.19 | 0.31 | 9 |
| E1 | 97.4 | 0.27 | 2.1 | 0.08 | 0.26 | 9 |
| E2 | 100.0 | 1.58 | 24.8 | 1.64 | 1.62 | 9 |

## Loop closure and relocalisation

| Estimator | Loop-closure error (m) | Relocalisation position error (m) | Relocalisation time (s) |
| :-- | --: | --: | --: |
| M | 0.34 | 0.32 | 0.55 |
| E0 | 0.21 | 0.31 | 0.49 |
| E1 | 0.07 | 0.27 | 0.41 |
| E2 | 1.45 | 1.56 | 1.67 |

The final three columns retain the supplied aggregate labels. They do not by themselves establish a native loop-closure or relocalisation stage in each estimator.

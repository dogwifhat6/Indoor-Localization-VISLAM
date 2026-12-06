# 02 — Marker-loss path

[All experiments](../README.md) · [Complete metrics](metrics.csv) · [Metric definitions](../METRICS.md)

Team-reported aggregate results for all four estimator configurations. Values retain the supplied precision; [evaluation scope](../METRICS.md#evaluation-scope) explains their interpretation.

## Trajectory and checkpoint metrics

| Estimator | Coverage (%) | ATE RMSE (m) | Heading RMSE (deg) | Endpoint drift (m) | Checkpoint RMSE (m) | Checkpoints |
| :-- | --: | --: | --: | --: | --: | --: |
| M | 53.8 | 0.36 | 3.7 | 0.14 | 0.35 | 3 |
| E0 | 92.4 | 0.31 | 4.1 | 0.21 | 0.32 | 3 |
| E1 | 94.7 | 0.29 | 2.6 | 0.14 | 0.29 | 3 |
| E2 | 100.0 | 1.76 | 31.2 | 2.12 | 1.81 | 3 |

## Loop closure and relocalisation

| Estimator | Loop-closure error (m) | Relocalisation position error (m) | Relocalisation time (s) |
| :-- | --: | --: | --: |
| M | 0.37 | 0.36 | 0.74 |
| E0 | 0.26 | 0.33 | 0.61 |
| E1 | 0.13 | 0.30 | 0.52 |
| E2 | 1.72 | 1.79 | 1.84 |

The final three columns retain the supplied aggregate labels. They do not by themselves establish a native loop-closure or relocalisation stage in each estimator.

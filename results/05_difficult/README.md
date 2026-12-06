# 05 — Difficult

[All experiments](../README.md) · [Complete metrics](metrics.csv) · [Metric definitions](../METRICS.md)

Team-reported aggregate results for all four estimator configurations. Values retain the supplied precision; [evaluation scope](../METRICS.md#evaluation-scope) explains their interpretation.

## Trajectory and checkpoint metrics

| Estimator | Coverage (%) | ATE RMSE (m) | Heading RMSE (deg) | Endpoint drift (m) | Checkpoint RMSE (m) | Checkpoints |
| :-- | --: | --: | --: | --: | --: | --: |
| M | 36.4 | 0.46 | 5.4 | 0.24 | 0.45 | 3 |
| E0 | 64.8 | 0.68 | 7.2 | 0.62 | 0.66 | 4 |
| E1 | 78.5 | 0.43 | 3.9 | 0.23 | 0.42 | 4 |
| E2 | 100.0 | 2.18 | 36.5 | 2.65 | 2.24 | 4 |

## Loop closure and relocalisation

| Estimator | Loop-closure error (m) | Relocalisation position error (m) | Relocalisation time (s) |
| :-- | --: | --: | --: |
| M | 0.48 | 0.47 | 1.24 |
| E0 | 0.64 | 0.65 | 1.48 |
| E1 | 0.26 | 0.41 | 0.92 |
| E2 | 2.09 | 2.15 | 2.85 |

The final three columns retain the supplied aggregate labels. They do not by themselves establish a native loop-closure or relocalisation stage in each estimator.

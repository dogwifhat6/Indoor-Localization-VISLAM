# 01 — Simple path

[All experiments](../README.md) · [Complete metrics](metrics.csv) · [Metric definitions](../METRICS.md)

Team-reported aggregate results for all four estimator configurations. Values retain the supplied precision; [evaluation scope](../METRICS.md#evaluation-scope) explains their interpretation.

## Trajectory and checkpoint metrics

| Estimator | Coverage (%) | ATE RMSE (m) | Heading RMSE (deg) | Endpoint drift (m) | Checkpoint RMSE (m) | Checkpoints |
| :-- | --: | --: | --: | --: | --: | --: |
| M | 74.2 | 0.34 | 3.4 | 0.11 | 0.33 | 4 |
| E0 | 96.5 | 0.24 | 3.8 | 0.12 | 0.25 | 4 |
| E1 | 98.1 | 0.26 | 2.3 | 0.09 | 0.26 | 4 |
| E2 | 100.0 | 1.42 | 26.4 | 1.85 | 1.48 | 4 |

## Loop closure and relocalisation

| Estimator | Loop-closure error (m) | Relocalisation position error (m) | Relocalisation time (s) |
| :-- | --: | --: | --: |
| M | 0.31 | 0.33 | 0.58 |
| E0 | 0.16 | 0.26 | 0.44 |
| E1 | 0.08 | 0.25 | 0.39 |
| E2 | 1.38 | 1.44 | 1.52 |

The final three columns retain the supplied aggregate labels. They do not by themselves establish a native loop-closure or relocalisation stage in each estimator.

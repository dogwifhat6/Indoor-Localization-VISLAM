# Metric definitions

The input was a headerless aggregate table. Columns 4–16 follow the metric order in the repository's evaluator. The final three columns are interpreted as loop-closure error, relocalisation position error and relocalisation time, respectively. The revised collection contains all 20 experiment–estimator combinations. No metric has been recalculated or substituted.

| Column | Unit / type | Interpretation |
| :-- | :-- | :-- |
| `experiment_id` | integer | Experiment identifier, 1–5. |
| `experiment` | text | Experiment name as supplied. |
| `estimator` | text | M, E0, E1 or E2; configurations are listed in the results overview. |
| `coverage_pct` | % | Frames with an available pose estimate as a percentage of evaluation frames. |
| `ate_rmse_m` | m | Reported root-mean-square absolute position error against an evaluation reference. |
| `post_2m_ate_m` | m | Reported ATE RMSE after the first 2 m of reference-path travel. |
| `full_align_ate_m` | m | Reported ATE RMSE after full-trajectory alignment; distinct from the primary ATE column. |
| `heading_rmse_deg` | degrees | Reported root-mean-square heading error. |
| `rpe_1s_m` | m | Reported translational relative pose error over 1-second intervals. |
| `rpe_1s_deg` | degrees | Reported rotational relative pose error over 1-second intervals. |
| `endpoint_drift_m` | m | Reported error in the estimated start-to-end displacement. |
| `drift_pct` | % | Reported endpoint drift expressed as a percentage of reference path length. |
| `checkpoint_rmse_m` | m | Root-mean-square position error over scored checkpoints. |
| `checkpoint_median_m` | m | Median position error over scored checkpoints. |
| `checkpoint_max_m` | m | Maximum position error over scored checkpoints. |
| `checkpoint_count` | integer | Number of checkpoints scored for this estimator and experiment. |
| `loop_closure_error_m` | m | Reported loop-closure position error. The exact revisit pair and evaluation procedure are not supplied. |
| `relocalization_position_error_m` | m | Reported position error at relocalisation. |
| `relocalization_time_s` | s | Reported time to relocalisation. The timing origin is not specified in the supplied summary. |

## Data conventions

- One row represents one experiment–estimator combination. Experiment names, row order and decimal precision are retained from the revised table.
- All 20 rows contain numeric values for every metric. The revision supplies Difficult/E2 and replaces the earlier unavailable loop-closure and relocalisation entries.
- Missing measurements in future revisions should remain unavailable rather than being filled with zero or an inferred estimate.
- Percentages use the 0–100 scale. Positional errors use metres and angular errors use degrees.
- CSV files use UTF-8 with a single header row. The experiment-specific CSVs are exact subsets of the combined table.

## Evaluation scope

The supplied values are recorded as team-reported experiment results. Preparation checks cover consistent row lengths, unique experiment–estimator keys, nonnegative numeric values, coverage bounds, checkpoint counts and exact transcription. These checks do not verify experimental accuracy or reproduce the reported measurements.

The raw trajectories, dense reference trajectories, processing configuration, evaluation commit and per-checkpoint exports supporting this aggregate table are not included. Consequently:

1. The ATE and relative-pose-error values cannot be independently reconstructed from this package. Four floor checkpoints alone do not supply a dense trajectory or heading reference.
2. The primary ATE alignment and the full-alignment variant must be interpreted separately. The repository's evaluator uses a prefix alignment for E0; the supplied table does not document its executed alignment settings.
3. Checkpoint errors may use XY floor projection or 3D position. The supplied summary does not identify which dimensions were scored. A floor mark only describes phone position when the phone is held directly above that mark.
4. The path-length denominator for each drift percentage is not supplied. Values are preserved rather than recomputed using an assumed common distance.
5. Aggregate metrics cannot reconstruct a time series, a 3D trajectory, marker-loss intervals or estimator uncertainty. The figures therefore compare aggregates only.
6. No trial count or variance is provided. Differences are descriptive and are not claims of statistical significance.

The metric names are consistent with [the evaluator](../vislam/evaluation.py) where available. The three final columns extend the standard `metrics.csv` export and retain the interpretation stated above.

## Loop and relocalisation fields

The final three columns are supplied aggregate fields rather than direct fields of the standard `metrics.csv` exporter. E0 is a VIO baseline without a saved-map relocalisation stage, and M estimates poses independently with PnP. A numeric entry in these columns does not establish that a method implements native loop closure or saved-map relocalisation. Reproducing these values requires the external evaluation protocol, including the revisit pair, reference frame, error definition and timing origin.

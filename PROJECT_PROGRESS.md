# Prepared project progress

Repository integration is at the capture/data stage. Estimation and dashboard modules are supplied as later patches. This document records the complete prepared package and its previous checks.

This checkpoint contains the Android recorder, calibration and recording checks, OpenVINS replay integration, GTSAM estimation and mapping, a browser dashboard, Docker setup and quantitative evaluation. Simulation exercises all four estimator paths and saved-map relocalization. Real-phone accuracy and the five physical experiments in the course handout remain pending.

| Member | Current implementation ownership | Review responsibility |
| --- | --- | --- |
| Shivam Thanki (@ThankiShivam) | Phone recorder, calibration, data contracts, geometry and synthetic inputs | Review Person 3's integration and dashboard |
| Person 2 | OpenVINS integration, ArUco mapping, graph estimation, evaluation and command line | Review Person 1's recording contracts |
| Person 3 | API, dashboard, job recovery, Docker and reproducible delivery | Review Person 2's estimator outputs |

Each member owns four issue briefs and one PR. These are ownership assignments for supplied implementation and verification. Replace placeholders with team members and record their actual work. See [team workflow](docs/team-guide.md).

The default synthetic fixture gives trajectory RMSE of approximately 0.598 m for E0, 0.138 m for E1, 0.018 m for E2 and 0.100 m for M. M covers about 70.5% of frames, and the other three cover 100%. E0 in this fixture has deliberately injected drift. A separate historical OpenVINS replay of simulated imagery gives 3.329 m for E0 and 2.327 m for E1 at 91.3% coverage. See the CSVs in `examples/`.

The Android APK was previously built and checked, with hardware capture pending. The current preparation validates the Python workflow and dashboard locally. See [verification](docs/verification.md) for the exact scope of this checkpoint.

Remaining course deliverables include a calibrated physical dataset with measured reference points, the five required experiments, a technical report, a demo video, a final presentation and a live demonstration. The provided design document supports the architecture. Confirm the proposal and final named responsibilities with the team.

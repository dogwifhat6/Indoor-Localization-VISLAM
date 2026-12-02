# Scooty Diva trajectory

IE415 Group 20 visual-inertial mapping project.

This first contribution provides the Android camera/IMU recorder, recording format validation, calibration helpers, coordinate transforms and synthetic camera/IMU inputs. Shivam Thanki (@ThankiShivam) owns capture and data contracts. Estimation and the dashboard follow in two sequential PRs.

## Verify this stage

Use Python 3.11 from the repository root.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m unittest discover -s tests -v
python -c 'from vislam.synthetic import generate; generate("runs/capture-check")'
python -c 'from vislam.dataset import Dataset; print(Dataset.load("runs/capture-check").sync_report())'
```

Expected output is six passing tests and a generated recording with 346 camera frames. Use a fresh output directory for each generation. The Android source and build instructions are included. Actual phone capture and calibration remain pending.

## Continue integration

Person 2 adds estimation, mapping and evaluation. Person 3 adds the browser dashboard, job API and Docker configuration. Follow [the contributor handoff](docs/next-contributors.md) for the four issues, patch application, review and merge steps for each person.

The technical workflow and verification notes describe the complete prepared package. Availability in this branch is limited to the capture/data stage until the later PRs merge.

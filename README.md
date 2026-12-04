# Scooty Diva trajectory

IE415 Group 20 visual-inertial mapping project.

Capture, calibration, synthetic inputs, OpenVINS integration, marker mapping and quantitative evaluation are integrated. The dashboard and Docker service arrive with the next contribution.

## Verify this stage

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
python -m unittest discover -s tests -v
vislam generate runs/stage2-recording
vislam process runs/stage2-recording runs/stage2-result
python scripts/check_result.py runs/stage2-result/results.json
```

Expect ten tests and the default 346-frame synthetic result. Choose fresh output paths for repeated checks. Actual phone calibration and room experiments remain pending.

Vishwam follows [the repository handoff](docs/next-contributors.md) after this PR merges. See [the technical workflow](docs/workflow.md) for estimation and coordinate conventions.

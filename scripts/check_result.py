"""Check the default seed-415 synthetic loop after a replay."""
import json
import math
import sys
from pathlib import Path

result = json.loads(Path(sys.argv[1]).read_text())
assert result["synthetic"] and result["odometry_fixture"]
assert result["sync"]["camera"]["samples"] == 346
assert set(result["tracks"]) == {"E0", "E1", "E2", "M"}, result["unavailable"]
assert len(result["graphs"]["E1"]["markers"]) == 8
assert result["graphs"]["E1"]["loops"] == 2
for estimator, expected in {"E0": 0.598, "E1": 0.138, "E2": 0.018, "M": 0.100}.items():
    measured = result["tracks"][estimator]["metrics"]["ate_rmse_m"]
    assert math.isclose(measured, expected, abs_tol=0.02), (estimator, measured)
assert result["tracks"]["M"]["metrics"]["coverage_pct"] < 80
print("Synthetic loop verified: four estimators, 346 frames, eight markers and two loop closures.")

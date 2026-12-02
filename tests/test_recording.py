"""Recording format checks that run after the first patch."""
import json
import tempfile
import unittest
from pathlib import Path

from vislam.dataset import Calibration, Dataset


class RecordingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "cam0/data").mkdir(parents=True)
        (self.root / "imu0").mkdir()
        for name in ("a.png", "b.png"):
            (self.root / "cam0/data" / name).touch()
        (self.root / "cam0/data.csv").write_text("100,a.png\n200,b.png\n")
        (self.root / "imu0/data.csv").write_text("90,0,0,0,0,0,9.81\n210,0,0,0,0,0,9.81\n")

    def test_valid_index_and_overlap(self):
        report = Dataset.load(self.root).sync_report()
        self.assertEqual(report["camera"]["samples"], 2)
        self.assertEqual(report["imu_overlap_pct"], 100)

    def test_bad_camera_row_explains_format(self):
        (self.root / "cam0/data.csv").write_text("100\n200,b.png\n")
        with self.assertRaisesRegex(ValueError, "Camera rows"):
            Dataset.load(self.root)

    def test_duplicate_camera_timestamp(self):
        (self.root / "cam0/data.csv").write_text("100,a.png\n100,b.png\n")
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            Dataset.load(self.root)

    def test_frame_path_cannot_escape(self):
        (self.root / "cam0/data.csv").write_text("100,../a.png\n200,b.png\n")
        with self.assertRaisesRegex(ValueError, "local PNG or JPEG"):
            Dataset.load(self.root)

    def test_nonfinite_imu_is_rejected(self):
        (self.root / "imu0/data.csv").write_text("90,nan,0,0,0,0,9.81\n210,0,0,0,0,0,9.81\n")
        with self.assertRaisesRegex(ValueError, "finite"):
            Dataset.load(self.root)

    def test_fractional_calibration_resolution_is_rejected(self):
        calibration = json.loads(Path("examples/calibration.json").read_text())
        calibration["resolution"] = [640.5, 400]
        path = self.root / "calibration.json"
        path.write_text(json.dumps(calibration))
        with self.assertRaisesRegex(ValueError, "integer pixel"):
            Calibration.load(path)

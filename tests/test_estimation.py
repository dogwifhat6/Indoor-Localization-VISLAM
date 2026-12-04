"""Coverage and result publication contracts for replay."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from vislam.geometry import NS, PoseSeries
from vislam.pipeline import process


class EstimationTests(unittest.TestCase):
    def test_interpolation_does_not_fill_tracking_gaps(self):
        poses = np.repeat(np.eye(4)[None], 2, axis=0)
        poses[1, 0, 3] = 5
        series = PoseSeries(np.array([0, 5 * NS]), poses)
        result = series.sample([0, NS, 5 * NS, 6 * NS], max_gap=0.5)
        self.assertTrue(np.isfinite(result[[0, 2]]).all())
        self.assertTrue(np.isnan(result[[1, 3]]).all())

    def test_failed_processing_leaves_no_partial_result(self):
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "result"
            with patch("vislam.pipeline._run", side_effect=ValueError("invalid input")):
                with self.assertRaisesRegex(ValueError, "invalid input"):
                    process("unused", destination)
            self.assertFalse(destination.exists())
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_existing_results_are_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            destination = Path(root) / "result"
            destination.mkdir()
            evidence = destination / "metrics.csv"
            evidence.write_text("saved evidence")
            with self.assertRaisesRegex(ValueError, "already exists"):
                process("unused", destination)
            self.assertEqual(evidence.read_text(), "saved evidence")

    def test_invalid_mode_fails_before_processing(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(ValueError, "Unknown anchor mode"):
                process("unused", Path(root) / "result", mode="typo")

"""Replay API validation and recovery after a restart."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from fastapi.testclient import TestClient
from vislam.server import create_app, extract_recording


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.client = TestClient(create_app(self.root))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_empty_workspace_loads(self):
        self.assertEqual(self.client.get("/api/datasets").json(), [])
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_unknown_mode_is_rejected_before_job_creation(self):
        identifier = "a" * 32
        (self.root / "datasets" / identifier).mkdir()
        response = self.client.post("/api/jobs", data={"dataset_id": identifier, "mode": "typo"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(list((self.root / "jobs").iterdir()), [])

    def test_interrupted_job_reports_recovery(self):
        identifier = "b" * 32
        folder = self.root / "jobs" / identifier
        folder.mkdir()
        (folder / "job.json").write_text(json.dumps({"id": identifier, "status": "running", "log": []}))
        result = self.client.get(f"/api/jobs/{identifier}").json()
        self.assertEqual(result["status"], "failed")
        self.assertIn("restarted", result["error"])

    def test_failed_job_survives_restart(self):
        identifier = "c" * 32
        folder = self.root / "jobs" / identifier
        folder.mkdir()
        manifest = {"id": identifier, "status": "failed", "error": "Missing calibration", "log": []}
        (folder / "job.json").write_text(json.dumps(manifest))
        self.assertEqual(self.client.get(f"/api/jobs/{identifier}").json(), manifest)

    def test_complete_result_takes_precedence_over_interrupted_manifest(self):
        identifier = "d" * 32
        folder = self.root / "jobs" / identifier
        (folder / "result").mkdir(parents=True)
        (folder / "result/results.json").write_text("{}")
        (folder / "job.json").write_text(json.dumps({"status": "running"}))
        self.assertEqual(self.client.get(f"/api/jobs/{identifier}").json()["status"], "done")

    def test_archive_traversal_is_rejected(self):
        archive = io.BytesIO()
        with ZipFile(archive, "w") as zipped:
            zipped.writestr("../escape.txt", "invalid")
        with self.assertRaisesRegex(ValueError, "unsafe path"):
            extract_recording(archive, self.root)

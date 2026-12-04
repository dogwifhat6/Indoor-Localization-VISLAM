"""Local FastAPI workbench for recordings and replay jobs."""

import re
import shutil
import stat
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from threading import Lock
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from plotly.offline import get_plotlyjs

from .dataset import Dataset, read_json, write_json
from .pipeline import WEB_DIR, process
from .synthetic import generate

IDENTIFIER = re.compile(r"[0-9a-f]{32}")
ARTIFACT = re.compile(r"(?:map(?:_e2)?\.json|results\.json|metrics\.csv|checkpoints\.csv|marker-errors\.csv|"
                      r"observations_e[12]\.csv|trajectory_(?:e[012]|m)\.tum)")
UPLOAD_LIMIT = 1_250_000_000


def extract_recording(source, folder):
    if source.seek(0, 2) > UPLOAD_LIMIT:
        raise ValueError("Recording ZIP exceeds 1.25 GB")
    source.seek(0)
    with ZipFile(source) as zip_file:
        entries = zip_file.infolist()
        if len(entries) > 16000 or sum(x.file_size for x in entries) > 3_000_000_000:
            raise ValueError("Recording ZIP expands beyond 3 GB or 16,000 entries")
        seen = set()
        for entry in entries:
            path = PurePosixPath(entry.filename)
            if (path.parts and path.parts[0] == "__MACOSX") or path.name == ".DS_Store":
                continue
            if (not path.parts or path.is_absolute() or "\\" in entry.filename
                    or ".." in path.parts or stat.S_ISLNK(entry.external_attr >> 16)):
                raise ValueError("Recording ZIP includes an unsafe path or symlink")
            canonical = str(path).casefold()
            if canonical in seen:
                raise ValueError("Recording ZIP includes duplicate paths")
            seen.add(canonical)
            target = folder.joinpath(*path.parts)
            if entry.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zip_file.open(entry) as src, target.open("xb") as out:
                    shutil.copyfileobj(src, out)
    candidates = [p.parent.parent for p in folder.rglob("cam0/data.csv") if (p.parent.parent / "imu0/data.csv").is_file()]
    if len(candidates) != 1:
        raise ValueError("Upload one EuRoC-style recording with cam0/data.csv and imu0/data.csv")
    return candidates[0]


def create_app(workspace):
    workspace = Path(workspace).resolve()
    datasets_dir, jobs_dir = workspace / "datasets", workspace / "jobs"
    datasets_dir.mkdir(parents=True, exist_ok=True)
    jobs_dir.mkdir(parents=True, exist_ok=True)
    state, lock = {}, Lock()

    @asynccontextmanager
    async def lifespan(app):
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="vislam-job") as executor:
            app.state.executor = executor
            yield

    app = FastAPI(title="VISLAM Replay", lifespan=lifespan)
    app.mount("/assets", StaticFiles(directory=WEB_DIR), name="assets")

    def register(folder, label, from_zip=False):
        identifier = uuid4().hex
        dataset = Dataset.load(folder, inputs=False)
        entry = {"id": identifier, "name": str(dataset.meta.get("name", label)), "sync": dataset.sync_report(),
                 "layout_id": dataset.meta.get("layout_id"), "synthetic": dataset.meta.get("synthetic") is True,
                 "has_calibration": bool(dataset.calibration), "has_odom": (dataset.root / "odom.tum").is_file(),
                 "has_room": (dataset.root / "room.json").is_file()}
        write_json(dataset.root / "registry.json", entry)
        if from_zip:
            dataset.root.rename(datasets_dir / identifier)
        else:
            dataset.root.replace(datasets_dir / identifier)
        return entry

    def validate_id(value, root):
        if not IDENTIFIER.fullmatch(value) or not (root / value).is_dir():
            raise HTTPException(404, "Run not found")
        return root / value

    def save_job(identifier):
        # Replace the complete manifest so a restart cannot expose half-written JSON.
        job = jobs_dir / identifier
        temporary = job / "job.tmp"
        write_json(temporary, state[identifier])
        temporary.replace(job / "job.json")

    def queue(identifier, fn):
        with lock:
            state[identifier] = {"id": identifier, "status": "queued", "log": ["Queued for replay"]}
            save_job(identifier)

        def update(message):
            with lock:
                state[identifier]["log"].append(str(message))

        def worker():
            with lock:
                state[identifier]["status"] = "running"
                save_job(identifier)
            try:
                dataset_id = fn(update)
                with lock:
                    state[identifier].update(status="done", dataset_id=dataset_id)
                    save_job(identifier)
            except Exception as error:
                update(f"Replay failed · {error}")
                with lock:
                    state[identifier].update(status="failed", error=str(error))
                    save_job(identifier)

        app.state.executor.submit(worker)
        return {"id": identifier}

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/plotly.js", include_in_schema=False)
    def plotly_script():
        return Response(get_plotlyjs(), media_type="text/javascript", headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/datasets")
    def datasets():
        files = sorted(datasets_dir.glob("*/registry.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [read_json(file) for file in files if IDENTIFIER.fullmatch(file.parent.name)]

    @app.post("/api/datasets", status_code=201)
    def upload(file: UploadFile = File(...)):
        try:
            with TemporaryDirectory(prefix=".upload-", dir=workspace) as tmp:
                folder = extract_recording(file.file, Path(tmp))
                return register(folder, Path(file.filename or "recording.zip").stem, from_zip=True)
        except (OSError, BadZipFile, ValueError, KeyError, IndexError, RuntimeError) as error:
            raise HTTPException(422, str(error)) from error

    @app.post("/api/sample", status_code=202)
    def sample():
        identifier = uuid4().hex
        job = jobs_dir / identifier
        job.mkdir()

        def run_sample(update):
            update("Rendering the synthetic room and generating timed IMU samples")
            entry = register(generate(job / "sample"), "Room loop")
            process(datasets_dir / entry["id"], job / "result", progress=update)
            return entry["id"]

        return queue(identifier, run_sample)

    @app.post("/api/jobs", status_code=202)
    def start_job(dataset_id: str = Form(...), estimators: str = Form("E0,E1,E2,M"),
                  mode: str = Form("auto"), marker_ids: str = Form(""),
                  calibration: UploadFile | None = File(None), room: UploadFile | None = File(None),
                  odometry: UploadFile | None = File(None), saved_map: UploadFile | None = File(None)):
        dataset = validate_id(dataset_id, datasets_dir)
        keys = [x.strip().upper() for x in estimators.split(",") if x.strip()]
        try:
            ids = [int(x.strip()) for x in marker_ids.split(",") if x.strip()] or None
        except ValueError as error:
            raise HTTPException(422, "Use comma-separated integer marker IDs") from error
        if not keys or any(k not in ("E0", "E1", "E2", "M") for k in keys):
            raise HTTPException(422, "Choose at least one valid estimator")
        if mode not in ("auto", "survey", "landmark", "saved"):
            raise HTTPException(422, "Choose a valid anchor mode")
        if (mode == "saved") != bool(saved_map and saved_map.filename):
            raise HTTPException(422, "A map is required exactly when saved map mode is selected")

        identifier = uuid4().hex
        job = jobs_dir / identifier
        job.mkdir()
        attachments = {}
        try:
            for key, file in (("calibration", calibration), ("room", room),
                              ("odometry", odometry), ("saved_map", saved_map)):
                if file is None or not file.filename:
                    continue
                limit = 40_000_000 if key == "odometry" else 2_000_000
                data = file.file.read(limit + 1)
                if len(data) > limit:
                    raise HTTPException(422, f"{key} attachment exceeds {limit // 1_000_000} MB")
                attachments[key] = job / f"{key}.input"
                attachments[key].write_bytes(data)
        except Exception:
            shutil.rmtree(job)
            raise

        def run(update):
            process(dataset, job / "result", estimators=keys, mode=mode, ids=ids,
                    progress=update, **attachments)
            return dataset_id

        return queue(identifier, run)

    @app.get("/api/jobs/{identifier}")
    def job_status(identifier: str):
        job = validate_id(identifier, jobs_dir)
        with lock:
            if identifier in state:
                entry = state[identifier]
                return {**entry, "log": entry["log"][-100:]}
        if (job / "result/results.json").is_file():
            return {"id": identifier, "status": "done", "log": ["Saved result"]}
        manifest = job / "job.json"
        if manifest.is_file():
            entry = read_json(manifest)
            if entry["status"] in ("queued", "running"):
                entry.update(status="failed", error="Server restarted during replay. Process the recording again.")
                entry["log"].append(entry["error"])
            return entry
        raise HTTPException(404, "Replay job state unavailable")

    @app.get("/api/jobs/{identifier}/{filename}")
    def artifact(identifier: str, filename: str):
        job = validate_id(identifier, jobs_dir)
        file = job / "result" / filename
        if not ARTIFACT.fullmatch(filename) or not file.is_file():
            raise HTTPException(404, "Export not found")
        return FileResponse(file, filename=filename if filename != "results.json" else None)

    return app

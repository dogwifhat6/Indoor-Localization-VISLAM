"""Read and validate EuRoC-style recordings and their calibration."""

import csv
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from .geometry import NS, PoseSeries, check_pose


def read_json(path):
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream)


def write_json(path, data):
    with Path(path).open("w", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def csv_rows(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        for row in csv.reader(stream):
            if row and row[0].strip() and not row[0].lstrip().startswith("#"):
                if row[0].strip().lower() not in ("timestamp_ns", "t_ns", "timestamp"):
                    yield [value.strip() for value in row]


def check_times(times, label):
    if len(times) < 2:
        raise ValueError(f"{label} needs at least two samples")
    if np.any(times < 0) or np.any(np.diff(times) <= 0):
        raise ValueError(f"{label} timestamps must be nonnegative and strictly increasing")


def read_tum(path):
    times, poses = [], []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 8:
            raise ValueError(f"{path.name} requires TUM rows (timestamp_s tx ty tz qx qy qz qw)")
        try:
            timestamp = int((Decimal(parts[0]) * NS).to_integral_value())
        except (InvalidOperation, OverflowError) as error:
            raise ValueError(f"{path.name} contains an invalid timestamp") from error
        values = np.array(parts[1:], dtype=float)
        if not np.isfinite(values).all() or np.linalg.norm(values[3:]) < 1e-9:
            raise ValueError(f"{path.name} contains an invalid pose")
        pose = np.eye(4)
        pose[:3, :3] = Rotation.from_quat(values[3:]).as_matrix()
        pose[:3, 3] = values[:3]
        times.append(timestamp)
        poses.append(pose)
    times = np.array(times, dtype=np.int64)
    check_times(times, path.name)
    return PoseSeries(times, np.asarray(poses))


def write_tum(path, series):
    quaternions = Rotation.from_matrix(series.poses[:, :3, :3]).as_quat()
    with Path(path).open("w", encoding="utf-8") as stream:
        stream.write("# timestamp_s tx ty tz qx qy qz qw\n")
        for timestamp, pose, quat in zip(series.times, series.poses, quaternions):
            seconds, ns = divmod(int(timestamp), NS)
            values = " ".join(f"{v:.10f}" for v in [*pose[:3, 3], *quat])
            stream.write(f"{seconds}.{ns:09d} {values}\n")


@dataclass(frozen=True)
class Calibration:
    K: np.ndarray
    distortion: np.ndarray
    resolution: tuple[int, int]
    body_cam: np.ndarray
    shift_ns: int
    imu_noise: dict

    @classmethod
    def load(cls, path):
        data = read_json(path)
        K = np.asarray(data["K"], dtype=float)
        distortion = np.asarray(data.get("distortion", [0] * 5), dtype=float)
        dimensions = data["resolution"]
        if (not isinstance(dimensions, list) or len(dimensions) != 2
                or any(type(n) is not int or n <= 0 for n in dimensions)):
            raise ValueError("resolution must contain two positive integer pixel dimensions")
        resolution = tuple(dimensions)
        if (K.shape != (3, 3) or not np.isfinite(K).all() or K[0, 0] <= 0 or K[1, 1] <= 0
                or not np.allclose(K, [[K[0, 0], 0, K[0, 2]], [0, K[1, 1], K[1, 2]], [0, 0, 1]])):
            raise ValueError("K must be a finite OpenCV pinhole intrinsics matrix with positive focal lengths")
        if distortion.shape not in ((4,), (5,), (8,)) or not np.isfinite(distortion).all():
            raise ValueError("distortion must contain 4, 5, or 8 finite OpenCV radtan coefficients")
        if len(resolution) != 2 or min(resolution) <= 0:
            raise ValueError("resolution must contain positive [width, height]")
        shift = float(data["camera_to_imu_offset_s"])
        if not np.isfinite(shift) or abs(shift) > 10:
            raise ValueError("camera_to_imu_offset_s must be finite and within ±10 seconds")
        noise = {key: float(value) for key, value in data.get("imu", {}).items()}
        if any(not np.isfinite(value) or value <= 0 for value in noise.values()):
            raise ValueError("IMU noise densities and random walks must be positive and finite")
        return cls(K, distortion, resolution, check_pose(data["T_body_cam"], "T_body_cam"),
                   round(shift * NS), noise)


@dataclass
class Dataset:
    root: Path
    camera_times: np.ndarray
    frames: list[Path]
    imu_times: np.ndarray
    imu: np.ndarray
    meta: dict
    calibration: Calibration | None
    room: dict
    events: list
    odometry: PoseSeries | None
    truth: PoseSeries | None

    @classmethod
    def load(cls, path, calibration=None, room=None, odometry=None, *, inputs=True):
        root = Path(path)
        if not (root / "cam0/data.csv").is_file() and (root / "mav0/cam0/data.csv").is_file():
            root = root / "mav0"
        cam_times, frames = [], []
        for row in csv_rows(root / "cam0/data.csv"):
            if len(row) != 2:
                raise ValueError("Camera rows must be timestamp_ns, filename")
            timestamp, name = int(row[0]), row[1]
            if (name in (".", "..") or "/" in name or "\\" in name
                    or Path(name).suffix.lower() not in (".jpg", ".jpeg", ".png")):
                raise ValueError("Camera index must reference local PNG or JPEG filenames")
            frame_dir = root / "cam0/data"
            frame = frame_dir / name
            if not frame.is_file() or not frame.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"Camera image is missing or outside the recording ({name})")
            cam_times.append(timestamp)
            frames.append(frame)
        imu_times, imu = [], []
        for row in csv_rows(root / "imu0/data.csv"):
            if len(row) != 7:
                raise ValueError("IMU rows must be t_ns, gx, gy, gz, ax, ay, az")
            imu_times.append(int(row[0]))
            imu.append([float(value) for value in row[1:]])
        cam_times = np.array(cam_times, dtype=np.int64)
        imu_times = np.array(imu_times, dtype=np.int64)
        imu = np.array(imu)
        check_times(cam_times, "Camera")
        check_times(imu_times, "IMU")
        if not np.isfinite(imu).all():
            raise ValueError("IMU values must be finite")

        def optional(name, load, override=None, default=None):
            file = Path(override) if override else root / name
            if override or file.is_file():
                return load(file)
            return default

        meta = optional("meta.json", read_json, default={})
        if not isinstance(meta, dict):
            raise ValueError("meta.json must contain a JSON object")
        return cls(
            root, cam_times, frames, imu_times, imu, meta,
            optional("calibration.json", Calibration.load, calibration),
            optional("room.json", read_json, room, {}) if inputs else {},
            optional("events.csv", lambda file: [(int(row[0]), row[1]) for row in csv_rows(file)], default=[]),
            optional("odom.tum", read_tum, odometry) if inputs else None,
            optional("groundtruth.tum", read_tum) if inputs else None,
        )

    @property
    def frame_times(self):
        return self.camera_times + (self.calibration.shift_ns if self.calibration else 0)

    @property
    def origin(self):
        return int(self.frame_times[0])

    def sync_report(self):
        def stream(times, expected_hz=None):
            delta_ms = np.diff(times) / 1e6
            period = np.median(delta_ms)
            try:
                expected_period = 1000 / float(expected_hz) if float(expected_hz) > 0 else period
            except (TypeError, ValueError):
                expected_period = period
            gaps = np.flatnonzero(delta_ms > 1.5 * expected_period)
            return {
                "samples": len(times), "rate_hz": float(1000 / period),
                "interval_jitter_ms": float(np.std(delta_ms)),
                "max_gap_ms": float(np.max(delta_ms)), "gap_count": len(gaps),
                "gaps": [[float((times[i] - self.origin) / NS), float(delta_ms[i])] for i in gaps[:200]],
            }

        coverage = (self.frame_times >= self.imu_times[0]) & (self.frame_times <= self.imu_times[-1])
        return {
            "camera": stream(self.camera_times, self.meta.get("fps")),
            "imu": stream(self.imu_times, self.meta.get("imu_hz")),
            "duration_s": float((self.camera_times[-1] - self.camera_times[0]) / NS),
            "timestamp_source": self.meta.get("timestamp_source", "unspecified"),
            "camera_to_imu_offset_ms": self.calibration.shift_ns / 1e6 if self.calibration else None,
            "imu_overlap_pct": float(np.mean(coverage) * 100),
        }

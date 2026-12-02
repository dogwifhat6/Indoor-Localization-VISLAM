"""ChArUco intrinsics, Allan deviation, and Kalibr file conversion."""

import csv
from tempfile import NamedTemporaryFile
from pathlib import Path

import cv2
import numpy as np
import yaml

from .dataset import Calibration, csv_rows, write_json
from .geometry import NS, check_pose, inverse
from .markers import marker_dictionary

IMU_FIELDS = ("gyroscope_noise_density", "gyroscope_random_walk",
              "accelerometer_noise_density", "accelerometer_random_walk")


def calibrate_charuco(images, squares, square_m, marker_m, dictionary, output):
    if min(squares) < 3 or not 0 < marker_m < square_m:
        raise ValueError("Provide board dimensions of at least 3×3 and 0 < marker side < square side")
    board = cv2.aruco.CharucoBoard(squares, square_m, marker_m, marker_dictionary(dictionary))
    detector = cv2.aruco.CharucoDetector(board)
    pairs, labels, resolution = [], [], None
    for file in sorted(Path(images).iterdir()):
        if file.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            continue
        frame = cv2.imread(str(file), cv2.IMREAD_GRAYSCALE)
        if frame is None:
            raise ValueError(f"Cannot decode {file.name}")
        if resolution is None:
            resolution = frame.shape[::-1]
        if resolution != frame.shape[::-1]:
            raise ValueError("ChArUco source images must share one resolution")
        corners, ids, _, _ = detector.detectBoard(frame)
        if ids is not None and len(ids) >= 8 and not board.checkCharucoCornersCollinear(ids):
            pairs.append(board.matchImagePoints(corners, ids))
            labels.append(file.name)
    if len(pairs) < 8:
        raise ValueError("At least eight usable views are required. Capture 30–50 varied views for the actual calibration.")
    object_points, image_points = zip(*pairs)
    rms, K, dist, _, _, _, _, per_view = cv2.calibrateCameraExtended(
        object_points, image_points, resolution, None, None, flags=cv2.CALIB_FIX_K3)
    write_json(output, {"K": K.tolist(), "distortion": dist.ravel().tolist(), "resolution": resolution,
                        "rms_px": float(rms), "meets_0_5_px_target": bool(rms < 0.5),
                        "views": dict(zip(labels, per_view.ravel().tolist()))})
    return rms


def import_kalibr(camchain, imu_config, output):
    with Path(camchain).open() as stream:
        camera = yaml.safe_load(stream)["cam0"]
    with Path(imu_config).open() as stream:
        imu = yaml.safe_load(stream)
    if camera.get("camera_model") != "pinhole" or camera.get("distortion_model") != "radtan":
        raise ValueError("Kalibr must use a pinhole-radtan camera model for this project")
    fx, fy, cx, cy = camera["intrinsics"]
    result = {"K": [[fx, 0, cx], [0, fy, cy], [0, 0, 1]], "distortion": camera["distortion_coeffs"],
              "resolution": camera["resolution"], "T_body_cam": inverse(
                  check_pose(camera["T_cam_imu"], "Kalibr T_cam_imu")).tolist(),
              "camera_to_imu_offset_s": float(camera["timeshift_cam_imu"]),
              "imu": {key: float(imu[key]) for key in IMU_FIELDS}}
    # Validate the converted calibration before committing to the destination.
    output = Path(output)
    with NamedTemporaryFile(prefix=".calibration-", dir=output.parent, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        write_json(tmp, result)
        Calibration.load(tmp)
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)


def export_kalibr(dataset, folder):
    folder = Path(folder)
    if folder.exists():
        raise ValueError("Choose a new folder for the Kalibr input")
    (folder / "cam0").mkdir(parents=True)
    for timestamp, image in zip(dataset.camera_times, dataset.frames):
        frame = cv2.imread(str(image), cv2.IMREAD_GRAYSCALE)
        if frame is None or not cv2.imwrite(str(folder / "cam0" / f"{timestamp}.png"), frame):
            raise ValueError(f"Could not convert calibration image {image.name}")
    with (folder / "imu0.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["timestamp", "omega_x", "omega_y", "omega_z", "alpha_x", "alpha_y", "alpha_z"])
        writer.writerows([int(t), *row] for t, row in zip(dataset.imu_times, dataset.imu))


def allan_deviation(csv_path, output, white_range=None, walk_range=None):
    raw = list(csv_rows(csv_path))
    times = np.array([int(r[0]) for r in raw], dtype=np.int64)
    readings = np.array([r[1:] for r in raw], dtype=float)
    if len(times) < 128 or readings.shape != (len(times), 6) or not np.isfinite(readings).all():
        raise ValueError("Allan analysis needs at least 128 samples of six finite IMU axes")
    t = (times - times[0]) / NS
    dt = np.median(np.diff(t))
    if dt <= 0 or np.any(np.diff(t) <= 0) or np.max(np.diff(t)) > 3 * dt:
        raise ValueError("Allan analysis needs a monotonic recording without substantial gaps")
    uniform = np.arange(0, t[-1], dt)
    regular = np.column_stack([np.interp(uniform, t, axis) for axis in readings.T])
    accumulated = np.vstack([np.zeros(6), np.cumsum(regular, axis=0)])
    clusters = np.unique(np.geomspace(1, len(regular) // 10, 55).round().astype(int))
    deviations = []
    for m in clusters:
        diff = (accumulated[2*m:] - 2*accumulated[m:-m] + accumulated[:-2*m]) / m
        deviations.append(np.sqrt(0.5 * np.mean(diff**2, axis=0)))
    tau, deviations = clusters * dt, np.asarray(deviations)

    def fit(bounds, slope, factor):
        if bounds is None:
            return None
        mask = (tau >= bounds[0]) & (tau <= bounds[1])
        if mask.sum() < 3:
            raise ValueError(f"Choose an Allan fit interval with at least three tau samples ({bounds})")
        values = factor * np.median(deviations[mask] / tau[mask, None]**slope, axis=0)
        return values.tolist()

    write_json(output, {"axes": ["gx", "gy", "gz", "ax", "ay", "az"], "sample_hz": float(1 / dt),
                        "duration_s": float(t[-1]), "tau_s": tau.tolist(), "allan_deviation": deviations.tolist(),
                        "noise_density": fit(white_range, -0.5, 1),
                        "bias_random_walk": fit(walk_range, 0.5, np.sqrt(3))})

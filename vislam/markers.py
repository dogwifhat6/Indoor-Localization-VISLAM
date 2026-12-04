"""ArUco measurements, marker maps, and calibrated pose initializers."""

from dataclasses import dataclass

import cv2
import numpy as np

from .dataset import read_json
from .geometry import apply, check_pose, inverse, marker_corners, transform


@dataclass(frozen=True)
class Marker:
    id: int
    pose: np.ndarray
    anchor: bool = False
    covariance: np.ndarray | None = None


@dataclass(frozen=True)
class MarkerLayout:
    side: float
    dictionary: str
    identifier: str | None
    surveyed: dict
    bounds: list | None

    @classmethod
    def load(cls, data):
        if not isinstance(data, dict):
            raise ValueError("room.json must contain an object")
        side = float(data.get("marker_size_m", 0.18))
        if not np.isfinite(side) or side <= 0:
            raise ValueError("marker_size_m must be positive and finite")
        dictionary = data.get("dictionary", "DICT_4X4_50")
        marker_dictionary(dictionary)
        markers = parse_markers(data)
        available = marker_dictionary(dictionary).bytesList.shape[0]
        if any(not 0 <= i < available for i in markers):
            raise ValueError("Room marker IDs must belong to the configured ArUco dictionary")
        bounds = data.get("bounds_m")
        if bounds is not None:
            bounds = np.asarray(bounds, dtype=float)
            if bounds.shape != (6,) or not np.isfinite(bounds).all() or np.any(bounds[1::2] <= bounds[::2]):
                raise ValueError("bounds_m must contain xmin,xmax,ymin,ymax,zmin,zmax")
            bounds = bounds.tolist()
        return cls(side, dictionary, data.get("layout_id"), markers, bounds)

    def saved_priors(self, path):
        saved = read_json(path)
        if (saved.get("frame") != "room_z_up" or saved.get("dictionary") != self.dictionary
                or not np.isclose(float(saved.get("marker_size_m", -1)), self.side)
                or (self.identifier and saved.get("layout_id") != self.identifier)):
            raise ValueError("Saved map frame, layout ID, dictionary, or marker size does not match the run")
        markers = parse_markers(saved)
        if not markers:
            raise ValueError("Saved map contains no markers")
        capacity = marker_dictionary(self.dictionary).bytesList.shape[0]
        if any(i >= capacity for i in markers):
            raise ValueError("Saved map marker IDs must belong to the configured dictionary")
        origin = saved.get("coordinate_origin", "survey")
        if origin not in ("survey", "landmark"):
            raise ValueError("Saved map coordinate_origin must be survey or landmark")
        return markers, origin


def parse_markers(data):
    markers = {}
    for entry in data.get("markers", []):
        marker_id = int(entry["id"])
        if marker_id < 0 or marker_id in markers:
            raise ValueError(f"Invalid or duplicate marker ID {marker_id}")
        covariance = entry.get("covariance")
        if covariance is not None:
            covariance = np.asarray(covariance, dtype=float)
            if (covariance.shape != (6, 6) or not np.isfinite(covariance).all()
                    or not np.allclose(covariance, covariance.T, atol=1e-8)
                    or np.min(np.linalg.eigvalsh(covariance)) < -1e-10):
                raise ValueError(f"Marker {marker_id} covariance must be a PSD 6×6 matrix")
        markers[marker_id] = Marker(marker_id, check_pose(entry["T_world_marker"], f"Marker {marker_id} pose"),
                                   bool(entry.get("anchor", False)), covariance)
    return markers


def marker_dictionary(name):
    if not isinstance(name, str) or not name.startswith("DICT_") or not hasattr(cv2.aruco, name):
        raise ValueError(f"Unknown ArUco dictionary {name}")
    return cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, name))


@dataclass(frozen=True)
class Observation:
    frame: int
    id: int
    pixels: np.ndarray
    sigma: float


def detect(dataset, layout, ids, progress):
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    params.cornerRefinementWinSize = 4
    detector = cv2.aruco.ArucoDetector(marker_dictionary(layout.dictionary), params)
    frames = []
    height_width = dataset.calibration.resolution[::-1]
    for frame, path in enumerate(dataset.frames):
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if image is None or image.shape != height_width:
            raise ValueError(f"Could not read {path.name} at the calibrated resolution {height_width[::-1]}")
        corners, found, _ = detector.detectMarkers(image)
        unique = {}
        if found is not None:
            for marker_id, pixels in zip(found.ravel(), corners):
                marker_id = int(marker_id)
                if ids is not None and marker_id not in ids:
                    continue
                pixels = pixels.reshape(4, 2).astype(float)
                edges = np.linalg.norm(np.roll(pixels, -1, axis=0) - pixels, axis=1)
                if edges.min() < 7:
                    continue
                sigma = float(np.clip(1.1 + 13 / edges.min() + 0.4 * (edges.max() / edges.min() - 1), 1.1, 4.5))
                if marker_id not in unique or sigma < unique[marker_id].sigma:
                    unique[marker_id] = Observation(frame, marker_id, pixels, sigma)
        frames.append(list(unique.values()))
        if frame % 80 == 0:
            progress(f"ArUco detection {frame + 1}/{len(dataset.frames)} frames")
    return frames


def pnp_candidates(points, pixels, calibration, flags):
    points = np.ascontiguousarray(points, dtype=float)
    pixels = np.ascontiguousarray(pixels, dtype=float)
    try:
        solved, rotations, shifts, _ = cv2.solvePnPGeneric(
            points, pixels, calibration.K, calibration.distortion, flags=flags)
    except cv2.error:
        return []
    candidates = []
    if solved:
        for rvec, shift in zip(rotations, shifts):
            pose = transform(cv2.Rodrigues(rvec)[0], shift.ravel())
            if not np.isfinite(pose).all() or np.any(apply(pose, points)[:, 2] <= 0.015):
                continue
            reprojection, _ = cv2.projectPoints(points, rvec, shift, calibration.K, calibration.distortion)
            rmse = float(np.sqrt(np.mean(np.sum((pixels - reprojection.reshape(-1, 2))**2, axis=1))))
            candidates.append((pose, rmse))
    return candidates


def initialize_marker(world_body, observation, calibration, corners):
    world_camera = world_body @ calibration.body_cam
    choices = pnp_candidates(corners, observation.pixels, calibration, cv2.SOLVEPNP_IPPE_SQUARE)
    ranked = []
    for cam_marker, error in choices:
        world_marker = world_camera @ cam_marker
        if cam_marker[:3, 3] @ cam_marker[:3, 2] >= 0 or error > 7:
            continue
        # Wall-mounted markers normally have their printed top pointing up.
        score = error + 2.0 * abs(world_marker[2, 2]) + 2.0 * (1.0 - world_marker[2, 1])
        ranked.append((score, world_marker))
    return min(ranked, key=lambda item: item[0])[1] if ranked else None


def pose_from_map(observations, markers, calibration, corners, up_in_body=None, *, retry=True):
    matches = [obs for obs in observations if obs.id in markers]
    if not matches:
        return None
    if len(matches) == 1:
        obs = matches[0]
        map_marker = markers[obs.id].pose
        choices = [(pose @ inverse(map_marker), error) for pose, error in
                   pnp_candidates(corners, obs.pixels, calibration, cv2.SOLVEPNP_IPPE_SQUARE)]
    else:
        points = np.concatenate([apply(markers[o.id].pose, corners) for o in matches])
        pixels = np.concatenate([o.pixels for o in matches])
        choices = pnp_candidates(points, pixels, calibration, cv2.SOLVEPNP_SQPNP)
        if np.linalg.matrix_rank(points - points.mean(axis=0), tol=1e-6) == 2:
            choices += pnp_candidates(points, pixels, calibration, cv2.SOLVEPNP_IPPE)
    ranked = []
    for camera_world, error in choices:
        world_camera = inverse(camera_world)
        if error > 6 or any((world_camera[:3, 3] - markers[o.id].pose[:3, 3])
                           @ markers[o.id].pose[:3, 2] <= 0 for o in matches):
            continue
        world_body = world_camera @ inverse(calibration.body_cam)
        score = error
        if up_in_body is not None:
            cosine = np.clip(world_body[2, :3] @ up_in_body, -1.0, 1.0)
            score += 12.0 * np.arccos(cosine)
        ranked.append((score, world_body, error, [o.id for o in matches]))
    if not ranked and retry and len(matches) > 2:
        candidates = [pose_from_map([obs for obs in matches if obs is not omit], markers,
                                    calibration, corners, up_in_body, retry=False) for omit in matches]
        ranked = [result for result in candidates if result is not None]
        if ranked:
            return min(ranked, key=lambda result: result[1])
    if not ranked:
        return None
    _, world_body, error, ids = min(ranked, key=lambda item: item[0])
    return world_body, error, ids

"""Transforms T_a_b map coordinates in frame b into frame a."""

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

NS = 1_000_000_000


def transform(rotation=None, position=None):
    pose = np.eye(4)
    if rotation is not None:
        pose[:3, :3] = rotation
    if position is not None:
        pose[:3, 3] = position
    return pose


def inverse(pose):
    result = np.zeros_like(pose, dtype=float)
    rotation = np.swapaxes(pose[..., :3, :3], -1, -2)
    result[..., :3, :3] = rotation
    result[..., :3, 3] = -(rotation @ pose[..., :3, 3, None])[..., 0]
    result[..., 3, 3] = 1
    return result


def apply(pose, points):
    return np.asarray(points) @ pose[:3, :3].T + pose[:3, 3]


def angle(rotation):
    return float(Rotation.from_matrix(rotation).magnitude())


def yaw_of(rotation):
    return np.arctan2(rotation[..., 1, 0], rotation[..., 0, 0])


def align_gravity_frames(target, source):
    """Keep the odometry Z axis vertical while matching position and yaw."""
    relative = target[:3, :3] @ source[:3, :3].T
    yaw = np.arctan2(relative[1, 0] - relative[0, 1], relative[0, 0] + relative[1, 1])
    rotation = Rotation.from_rotvec([0, 0, yaw]).as_matrix()
    return transform(rotation, target[:3, 3] - rotation @ source[:3, 3])


def check_pose(value, field):
    pose = np.asarray(value, dtype=float)
    if (pose.shape != (4, 4) or not np.isfinite(pose).all()
            or not np.allclose(pose[3], [0, 0, 0, 1], atol=1e-6)
            or not np.allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=2e-4)
            or not np.isclose(np.linalg.det(pose[:3, :3]), 1, atol=2e-4)):
        raise ValueError(f"{field} must be a rigid 4×4 transform")
    return pose


@dataclass
class PoseSeries:
    times: np.ndarray
    poses: np.ndarray

    def sample(self, query, max_gap=None):
        """Interpolate on supported intervals and return NaNs outside coverage."""
        query = np.atleast_1d(np.asarray(query, dtype=np.int64))
        result = np.full((len(query), 4, 4), np.nan)
        if not len(self.times):
            return result
        right = np.searchsorted(self.times, query, side="left")
        clipped = np.clip(right, 0, len(self.times) - 1)
        exact = (right < len(self.times)) & (query == self.times[clipped])
        result[exact] = self.poses[clipped[exact]]
        valid = (right > 0) & (right < len(self.times)) & ~exact
        if max_gap is not None:
            spans = self.times[clipped] - self.times[np.maximum(clipped - 1, 0)]
            valid &= spans <= int(max_gap * NS)
        if np.any(valid):
            origin = self.times[0]
            x = (self.times - origin) / NS
            xq = (query[valid] - origin) / NS
            rotations = Slerp(x, Rotation.from_matrix(self.poses[:, :3, :3]))
            result[valid] = np.eye(4)
            result[valid, :3, :3] = rotations(xq).as_matrix()
            for axis in range(3):
                result[valid, axis, 3] = np.interp(xq, x, self.poses[:, axis, 3])
        return result


def marker_corners(side):
    """IPPE square order, with marker y up and z out of its front face."""
    a = side / 2
    return np.array([[-a, a, 0], [a, a, 0], [a, -a, 0], [-a, -a, 0]])

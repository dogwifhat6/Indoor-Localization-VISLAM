"""Generate a reproducible room recording and a labelled drifting odometry fixture."""

import csv
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from .dataset import write_json, write_tum
from .geometry import NS, PoseSeries, apply, inverse, marker_corners, transform

WIDTH, HEIGHT = 640, 400
ORIGIN = 54 * NS
SHIFT = 2_400_000
SIZE = 0.18
K = np.array([[470.0, 0, WIDTH / 2], [0, 468.0, HEIGHT / 2], [0, 0, 1]])
BODY_CAM = transform([[0, 0, 1], [-1, 0, 0], [0, -1, 0]], [0.029, 0.011, 0.016])


def room_layout():
    placements = [
        (8, 2.45, -1, 0), (8, 3.55, -1, 0),
        (4.65, 6, 0, -1), (3.35, 6, 0, -1),
        (0, 3.55, 1, 0), (0, 2.45, 1, 0),
        (3.35, 0, 0, 1), (4.65, 0, 0, 1),
    ]
    markers = []
    for marker_id, (x, y, nx, ny) in enumerate(placements):
        normal, up = np.array([nx, ny, 0]), np.array([0, 0, 1])
        pose = transform(np.column_stack((np.cross(up, normal), up, normal)),
                         [x, y, 1.48 + 0.14 * (marker_id % 2)])
        markers.append({"id": marker_id, "T_world_marker": pose.tolist(), "anchor": marker_id in (0, 1)})
    return {"layout_id": "sim-room-8x6", "dictionary": "DICT_4X4_50", "marker_size_m": SIZE,
            "bounds_m": [0, 8, 0, 6, 0, 2.8], "markers": markers}


def motion(t, variant):
    phase = np.clip((t - 2) / 19, 0, 1)
    progress = phase**3 * (10 - 15 * phase + 6 * phase**2)
    theta = progress * 2 * np.pi
    if variant == "revisit":
        theta = 0.035 - theta
    x = 4 + 2.15 * np.cos(theta)
    y = 3 + 1.55 * np.sin(theta)
    z = 1.48 + 0.06 * np.sin(2 * theta)
    yaw = theta + 0.08 * np.sin(3 * theta)
    pitch = 0.05 * np.sin(2 * theta)
    roll = 0.035 * np.sin(4 * theta)
    rotation = Rotation.from_euler("ZYX", np.column_stack((yaw, pitch, roll))).as_matrix()
    poses = np.tile(np.eye(4), (len(t), 1, 1))
    poses[:, :3, :3] = rotation
    poses[:, :3, 3] = np.column_stack((x, y, z))
    return poses


def render_frame(world_body, wall_points, patterns, rng, hide_markers, dim):
    world_cam = world_body @ BODY_CAM
    cam_world = inverse(world_cam)
    frame = np.repeat(np.linspace(157, 220, HEIGHT, dtype=np.uint8)[:, None], WIDTH, axis=1)
    wall = apply(cam_world, wall_points)
    wall = wall[wall[:, 2] > 0.2]
    pixels = (wall @ K.T)
    pixels = pixels[:, :2] / pixels[:, 2, None]
    for (u, v), distance in zip(pixels.astype(int), wall[:, 2]):
        if 3 <= u < WIDTH - 3 and 3 <= v < HEIGHT - 3:
            radius = int(np.clip(5 / distance, 1, 5))
            cv2.rectangle(frame, (u - radius, v - radius), (u + radius, v + radius),
                          int(118 + 11 * (u % 4)), -1)
    if not hide_markers:
        for world_marker, glyph in patterns:
            if (world_cam[:3, 3] - world_marker[:3, 3]) @ world_marker[:3, 2] <= 0:
                continue
            points = apply(cam_world @ world_marker, marker_corners(SIZE * (132 / 100)))
            if np.any(points[:, 2] < 0.10):
                continue
            dst = (points @ K.T)[:, :2] / points[:, 2, None]
            if (np.any(dst[:, 0] < 2) or np.any(dst[:, 0] >= WIDTH - 2)
                    or np.any(dst[:, 1] < 2) or np.any(dst[:, 1] >= HEIGHT - 2)):
                continue
            pad = 16
            src = np.float32([[-0.5, -0.5], [131.5, -0.5], [131.5, 131.5], [-0.5, 131.5]])
            x, y, w, h = cv2.boundingRect(dst.astype(np.float32))
            if min(w, h) < 10:
                continue
            warp = cv2.getPerspectiveTransform(src, (dst - [x, y]).astype(np.float32))
            tile = cv2.copyMakeBorder(glyph, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=246)
            region = frame[y:y+h, x:x+w]
            cv2.warpPerspective(tile, warp, (w, h), dst=region, flags=cv2.INTER_LINEAR,
                                borderMode=cv2.BORDER_TRANSPARENT)
    if dim:
        frame = cv2.GaussianBlur(frame, (5, 5), 1.1)
    noise = rng.normal(0, 2.0 if not dim else 5.0, frame.shape)
    return np.clip(frame * (0.58 if dim else 1) + noise, 0, 255).astype(np.uint8)


def generate(root, seed=415, variant="loop"):
    if variant not in ("loop", "revisit", "dim"):
        raise ValueError("Choose loop, revisit, or dim")
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / "cam0/data").mkdir(parents=True, exist_ok=True)
    (root / "imu0").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    room = room_layout()
    fps, imu_hz, duration = 15, 200, 23
    time = np.arange(duration * fps + 1) / fps
    timestamps = ORIGIN + np.round(time * NS).astype(np.int64)
    truth = motion(time, variant)
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    patterns = [(np.array(marker["T_world_marker"]),
                 cv2.aruco.generateImageMarker(dictionary, marker["id"], 100))
                for marker in room["markers"]]

    points = rng.uniform([0.04, 0.04, 0.06], [7.96, 5.96, 2.7], (800, 3))
    points[:200, 0], points[200:400, 0] = 0.035, 7.965
    points[400:600, 1], points[600:, 1] = 0.035, 5.965
    with (root / "cam0/data.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["#timestamp [ns]", "filename"])
        for t, timestamp, pose in zip(time, timestamps - SHIFT, truth):
            image = render_frame(pose, points, patterns, rng, 9.45 <= t <= 10.90, variant == "dim")
            name = f"{timestamp}.jpg"
            if not cv2.imwrite(str(root / "cam0/data" / name), image, [cv2.IMWRITE_JPEG_QUALITY, 87]):
                raise OSError(f"Could not write {name}")
            writer.writerow([timestamp, name])

    dt = 1 / imu_hz
    imu_ticks = np.arange(-imu_hz // 3, duration * imu_hz + imu_hz // 3 + 1)
    imu_time = imu_ticks / imu_hz
    left, center, right = (motion(imu_time + step, variant) for step in (-dt, 0, dt))
    acceleration = (right[:, :3, 3] - 2 * center[:, :3, 3] + left[:, :3, 3]) / dt**2
    rotation = center[:, :3, :3]
    specific_force = np.einsum("nji,nj->ni", rotation, acceleration + [0, 0, 9.81])
    omega = Rotation.from_matrix(np.swapaxes(left[:, :3, :3], 1, 2) @ right[:, :3, :3]).as_rotvec() / (2 * dt)
    accel_bias = np.array([0.028, -0.023, 0.035]) + imu_time[:, None] * [0.003, -0.001, 0.0]
    gyro_bias = np.array([0.003, -0.002, 0.0015]) + imu_time[:, None] * [0.00013, 0.00008, 0.0]
    samples = np.column_stack((omega + gyro_bias + rng.normal(0, 0.012, omega.shape),
                               specific_force + accel_bias + rng.normal(0, 0.075, specific_force.shape)))
    with (root / "imu0/data.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["#timestamp [ns]", "gx", "gy", "gz", "ax", "ay", "az"])
        for tick, row in zip(imu_ticks, samples):
            writer.writerow([ORIGIN + int(tick) * (NS // imu_hz), *(f"{v:.8f}" for v in row)])

    progression = np.clip((time - 2) / 19, 0, 1)
    odom = truth.copy()
    drift = progression**1.35
    odom[:, :3, 3] += drift[:, None] * [0.87, -0.62, 0.16]
    odom[:, :3, 3] += (0.035 * progression * np.sin(0.9 * time))[:, None] * [1, 0.6, 0.2]
    drift_rotation = Rotation.from_euler("z", 0.145 * drift[:, None]).as_matrix()
    odom[:, :3, :3] = drift_rotation @ odom[:, :3, :3]
    odom = transform(Rotation.from_euler("z", -0.34).as_matrix(), [-2.7, 0.45, -0.9]) @ odom
    write_tum(root / "groundtruth.tum", PoseSeries(timestamps, truth))
    write_tum(root / "odom.tum", PoseSeries(timestamps, odom))

    room["checkpoints"] = []
    with (root / "events.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["#timestamp [ns]", "checkpoint_id"])
        for i, t in enumerate([0, 5, 8, 11, 14, 17, 21, 23]):
            j = int(t * fps)
            writer.writerow([timestamps[j], str(i + 1)])
            room["checkpoints"].append({"id": str(i + 1), "position_m": truth[j, :3, 3].tolist()})
    write_json(root / "room.json", room)
    write_json(root / "calibration.json", {
        "K": K.tolist(), "distortion": [0.0] * 4, "resolution": [WIDTH, HEIGHT],
        "T_body_cam": BODY_CAM.tolist(), "camera_to_imu_offset_s": SHIFT / NS,
        "imu": {"accelerometer_noise_density": 0.008, "gyroscope_noise_density": 0.0014,
                "accelerometer_random_walk": 0.006, "gyroscope_random_walk": 0.0006},
    })
    write_json(root / "meta.json", {
        "name": {"loop": "Room loop", "revisit": "Map revisit", "dim": "Low-light loop"}[variant],
        "layout_id": room["layout_id"], "synthetic": True, "variant": variant, "seed": seed,
        "odometry_source": "synthetic drift fixture", "timestamp_source": "simulated shared clock",
        "fps": fps, "imu_hz": imu_hz, "deliberate_marker_gap_s": [9.45, 10.90],
        "notes": "Camera images and IMU samples are simulated. The E0 fixture injects known drift.",
    })
    return root

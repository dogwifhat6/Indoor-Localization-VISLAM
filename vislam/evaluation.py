"""Room-frame evaluation and a prefix-only alignment for the VIO baseline."""

import numpy as np
from scipy.spatial.transform import Rotation

from .geometry import NS, PoseSeries, angle, inverse, transform


def covered(poses):
    return np.isfinite(poses[:, 0, 0])


def rms(values):
    return float(np.sqrt(np.mean(np.square(values)))) if len(values) else None


def position_stats(values):
    if not len(values):
        return {"rmse_m": None, "median_m": None, "max_m": None, "samples": 0}
    return {"rmse_m": rms(values), "median_m": float(np.median(values)),
            "max_m": float(np.max(values)), "samples": len(values)}


def horizontal_distance(poses):
    return np.r_[0, np.cumsum(np.linalg.norm(np.diff(poses[:, :2, 3], axis=0), axis=1))]


def prefix_alignment(estimate, reference, distance_limit=None):
    """Fit yaw and XYZ translation with unit scale and no roll/pitch correction."""
    estimated_xy, reference_xy = estimate[:, :2, 3], reference[:, :2, 3]
    if distance_limit is not None:
        keep = horizontal_distance(reference) <= distance_limit
        estimate, reference = estimate[keep], reference[keep]
        estimated_xy, reference_xy = estimated_xy[keep], reference_xy[keep]
    if (len(estimate) < 2 or np.max(np.linalg.norm(reference_xy - reference_xy[0], axis=1)) < 0.08
            or np.max(np.linalg.norm(estimated_xy - estimated_xy[0], axis=1)) < 0.08):
        return None
    a, b = estimated_xy - estimated_xy.mean(axis=0), reference_xy - reference_xy.mean(axis=0)
    dot = np.sum(a * b)
    cross = a[:, 0] @ b[:, 1] - a[:, 1] @ b[:, 0]
    yaw = np.arctan2(cross, dot)
    rotation = Rotation.from_rotvec([0, 0, yaw]).as_matrix()
    return transform(rotation, reference[:, :3, 3].mean(axis=0) - rotation @ estimate[:, :3, 3].mean(axis=0))


def checkpoint_pairs(dataset, series):
    entries = {str(row["id"]): row for row in dataset.room.get("checkpoints", [])}
    selected = sorted([(t, marker, entries[marker]) for t, marker in dataset.events if marker in entries])
    times = np.array([t for t, _, _ in selected], dtype=np.int64)
    poses = series.sample(times, max_gap=1.6 * np.median(np.diff(dataset.frame_times)) / NS)
    rows = []
    for (timestamp, name, point), pose in zip(selected, poses):
        reference = np.asarray(point["position_m"], dtype=float)
        if reference.shape not in ((2,), (3,)) or not np.isfinite(reference).all():
            raise ValueError(f"Checkpoint {name} must have a 2D or 3D position_m")
        if not np.isfinite(pose).all():
            continue
        rows.append((timestamp, name, pose, reference, point.get("heading_deg")))
    return rows


def align_baseline(dataset, series):
    if dataset.truth is not None:
        matched = series.sample(dataset.truth.times, max_gap=0.5)
        valid = covered(matched)
        estimated, reference = matched[valid], dataset.truth.poses[valid]
        prefix_mask = valid & (horizontal_distance(dataset.truth.poses) <= 2.0)
        prefix = prefix_alignment(matched[prefix_mask], dataset.truth.poses[prefix_mask])
    else:
        rows = checkpoint_pairs(dataset, series)
        estimated = np.array([row[2] for row in rows]).reshape(-1, 4, 4)
        reference = np.tile(np.eye(4), (len(rows), 1, 1))
        for index, (_, _, pose, point, _) in enumerate(rows):
            reference[index, :3, 3] = pose[:3, 3]
            reference[index, :len(point), 3] = point
        prefix = prefix_alignment(estimated, reference, 2.0)
    full = prefix_alignment(estimated, reference) if dataset.truth is not None else None
    if prefix is not None:
        series = PoseSeries(series.times, prefix @ series.poses)
    full_rmse = None
    if full is not None:
        error = (full @ estimated)[:, :3, 3] - reference[:, :3, 3]
        full_rmse = rms(np.linalg.norm(error, axis=1))
    return series, prefix is not None, full_rmse


def heading_error(camera_axis, estimate, reference):
    def heading(poses):
        forward = poses[:, :3, :3] @ camera_axis
        return np.arctan2(forward[:, 1], forward[:, 0])

    delta = heading(estimate) - heading(reference)
    return np.abs(np.degrees(np.arctan2(np.sin(delta), np.cos(delta))))


def metrics(dataset, series, frame_mode, full_rmse=None):
    times = dataset.frame_times
    max_frame_gap = 1.6 * np.median(np.diff(times)) / NS
    poses = series.sample(times, max_gap=max_frame_gap)
    coverage = covered(poses)
    out = {"coverage_pct": 100.0 * float(np.mean(coverage)), "ate_rmse_m": None,
           "post_2m_ate_m": None, "full_align_ate_m": full_rmse, "heading_rmse_deg": None, "rpe_1s_m": None, "rpe_1s_deg": None,
           "endpoint_drift_m": None, "drift_pct": None, "checkpoint_rmse_m": None,
           "checkpoint_median_m": None, "checkpoint_max_m": None, "checkpoint_count": 0}
    error_chart = [None] * len(times)
    headings_chart = [None] * len(times)
    check = []
    if frame_mode != "room":
        return out, error_chart, headings_chart, check

    axis = dataset.calibration.body_cam[:3, 2]
    if dataset.truth is not None:
        truth = dataset.truth.sample(times, max_gap=0.5)
        valid = coverage & covered(truth)
        ids = np.flatnonzero(valid)
        errors = np.linalg.norm(poses[valid, :3, 3] - truth[valid, :3, 3], axis=1)
        headings = heading_error(axis, poses[valid], truth[valid])
        out["ate_rmse_m"] = rms(errors)
        after_prefix = np.flatnonzero(horizontal_distance(dataset.truth.poses) > 2.0)
        if len(after_prefix):
            cutoff = dataset.truth.times[after_prefix[0]]
            out["post_2m_ate_m"] = rms(errors[times[ids] >= cutoff])
        out["heading_rmse_deg"] = rms(headings)
        for index, error, heading in zip(ids, errors, headings):
            error_chart[index], headings_chart[index] = float(error), float(heading)
        if valid[0] and valid[-1]:
            truth_difference = truth[-1, :3, 3] - truth[0, :3, 3]
            out["endpoint_drift_m"] = float(np.linalg.norm(poses[-1, :3, 3] - poses[0, :3, 3] - truth_difference))
            distances = np.linalg.norm(np.diff(truth[:, :3, 3], axis=0), axis=1)
            if np.isfinite(distances).all() and distances.sum() > 1e-6:
                out["drift_pct"] = 100 * out["endpoint_drift_m"] / float(distances.sum())
        next_pose = series.sample(times + NS, max_gap=max_frame_gap)
        next_truth = dataset.truth.sample(times + NS, max_gap=0.5)
        start = np.flatnonzero(valid & covered(next_pose) & covered(next_truth))
        if len(start):
            end = np.minimum(np.searchsorted(times, times[start] + NS), len(times) - 1)
            missing = np.r_[0, np.cumsum(~valid)]
            start = start[missing[end + 1] == missing[start]]
        if len(start):
            delta = inverse(inverse(truth[start]) @ next_truth[start]) @ (inverse(poses[start]) @ next_pose[start])
            out["rpe_1s_m"] = rms(np.linalg.norm(delta[:, :3, 3], axis=1))
            out["rpe_1s_deg"] = rms(np.degrees(Rotation.from_matrix(delta[:, :3, :3]).magnitude()))
    pairs = checkpoint_pairs(dataset, series)
    if dataset.truth is None and len(pairs) >= 2:
        first, last = pairs[0], pairs[-1]
        if first[0] - times[0] <= NS and times[-1] - last[0] <= NS:
            dims = min(len(row[3]) for row in pairs)
            estimate_delta = last[2][:dims, 3] - first[2][:dims, 3]
            survey_delta = last[3][:dims] - first[3][:dims]
            out["endpoint_drift_m"] = float(np.linalg.norm(estimate_delta - survey_delta))
            surveyed_path = np.array([row[3][:dims] for row in pairs])
            distance = float(np.linalg.norm(np.diff(surveyed_path, axis=0), axis=1).sum())
            if distance > 1e-6:
                out["drift_pct"] = 100 * out["endpoint_drift_m"] / distance
    for timestamp, label, pose, point, ref_heading in pairs:
        values = pose[:len(point), 3]
        checkpoint = {"id": label, "time_s": (timestamp - dataset.origin) / NS,
                      "error_m": float(np.linalg.norm(values - point)), "dimensions": len(point)}
        if ref_heading is not None:
            forward = pose[:3, :3] @ axis
            heading = np.degrees(np.arctan2(forward[1], forward[0]))
            checkpoint["heading_error_deg"] = float(abs((heading - float(ref_heading) + 180) % 360 - 180))
        check.append(checkpoint)
    stats = position_stats([row["error_m"] for row in check])
    out.update(checkpoint_rmse_m=stats["rmse_m"], checkpoint_median_m=stats["median_m"],
               checkpoint_max_m=stats["max_m"], checkpoint_count=stats["samples"])
    if out["heading_rmse_deg"] is None:
        out["heading_rmse_deg"] = rms([r["heading_error_deg"] for r in check if "heading_error_deg" in r])
    return out, error_chart, headings_chart, check


def marker_errors(estimate, surveyed):
    rows = []
    for marker in estimate:
        marker_id = marker["id"]
        if marker_id in surveyed and marker["source"] == "estimated":
            actual = surveyed[marker_id].pose
            found = np.asarray(marker["T_world_marker"])
            rows.append({"id": marker_id,
                         "position_cm": 100.0 * float(np.linalg.norm(found[:3, 3] - actual[:3, 3])),
                         "orientation_deg": float(np.degrees(angle(actual[:3, :3].T @ found[:3, :3])))})
    return rows


def gap_intervals(times, visible):
    indices, results = np.flatnonzero(~np.asarray(visible)), []
    if len(indices):
        period = np.median(np.diff(times))
        for block in np.split(indices, np.flatnonzero(np.diff(indices) > 1) + 1):
            a, b = float(times[block[0]]), min(float(times[-1]), float(times[block[-1]] + period))
            if b - a > 0.5:
                results.append([a, b])
    return results

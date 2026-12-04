"""Offline ingest, estimation, diagnostics and portable result exports."""

import base64
import csv
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import cv2
import numpy as np

from .dataset import Dataset, write_json, write_tum
from .evaluation import align_baseline, covered, gap_intervals, marker_errors, metrics, rms
from .geometry import NS, PoseSeries, align_gravity_frames, marker_corners
from .graph import optimize
from .markers import MarkerLayout, detect, marker_dictionary, pose_from_map

LABELS = {"E0": "VIO baseline", "E1": "VIO + ArUco", "E2": "IMU + ArUco", "M": "ArUco only"}
WEB_DIR = Path(__file__).with_name("web")


def thumbnails(dataset, observations):
    n = len(dataset.frames)
    indices = set(np.linspace(0, n - 1, min(12, n), dtype=int).tolist())
    if observations:
        for sequence in ([i for i, row in enumerate(observations) if row],
                         [i for i, row in enumerate(observations) if not row]):
            if sequence:
                indices.add(sequence[len(sequence) // 2])
    result = []
    for index in sorted(indices):
        frame = cv2.imread(str(dataset.frames[index]))
        if frame is None:
            continue
        ids = []
        for item in observations[index]:
            pixels = np.round(item.pixels).astype(np.int32)
            cv2.polylines(frame, [pixels], True, (102, 245, 175), 2, cv2.LINE_AA)
            cv2.putText(frame, str(item.id), tuple(pixels[0] + [0, -6]), cv2.FONT_HERSHEY_SIMPLEX,
                        0.52, (102, 245, 175), 2, cv2.LINE_AA)
            ids.append(item.id)
        scale = min(1, 560 / frame.shape[1])
        frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        success, image = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 72])
        if success:
            result.append({"frame": index, "marker_ids": ids,
                           "jpeg": "data:image/jpeg;base64," + base64.b64encode(image).decode("ascii")})
    return result


def marker_only(times, observations, markers, calibration, corners):
    results = []
    for i, observation in enumerate(observations):
        if fix := pose_from_map(observation, markers, calibration, corners):
            results.append((i, fix[0]))
    if not results:
        raise ValueError("No frame could localize against the markers available to M")
    indices, poses = zip(*results)
    return PoseSeries(times[list(indices)], np.array(poses))


def rows_for_display(series, frame_times):
    max_gap = 1.6 * np.median(np.diff(frame_times)) / NS
    poses = series.sample(frame_times, max_gap=max_gap)
    return [[round(float(x), 5) for x in pose[:3, 3]] if np.isfinite(pose[0, 0]) else None for pose in poses]


def save_csv(path, rows, fields):
    with Path(path).open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _run(dataset_path, dst, *, estimators, mode, ids, saved_map, calibration, room, odometry, progress):
    started = perf_counter()
    dataset = Dataset.load(dataset_path, calibration, room, odometry)
    if dataset.calibration is None:
        raise ValueError("Add calibration.json or pass --calibration before processing this recording")
    times = dataset.frame_times
    timeline = (times - dataset.origin) / NS
    sync = dataset.sync_report()
    layout = MarkerLayout.load(dataset.room)
    if layout.identifier and dataset.meta.get("layout_id") not in (None, "", layout.identifier):
        raise ValueError("The recording layout_id does not match room.json")
    available = marker_dictionary(layout.dictionary).bytesList.shape[0]
    if ids is not None:
        ids = set(ids)
        if not ids or any(i < 0 or i >= available for i in ids):
            raise ValueError("Selected marker IDs must belong to the configured dictionary")
    known, saved_origin = layout.saved_priors(saved_map) if saved_map else ({}, "survey")
    if mode == "saved" and not known:
        raise ValueError("Select a map.json for saved-map relocalization")
    if known and mode != "saved":
        raise ValueError("Select saved mode when providing a map")
    if ids is None and (layout.surveyed or known):
        ids = set(layout.surveyed) | set(known)
    surveyed = {i: m for i, m in layout.surveyed.items() if ids is None or i in ids}
    known = {i: m for i, m in known.items() if ids is None or i in ids}
    priors = known if mode == "saved" else {i: m for i, m in surveyed.items()
                                          if m.anchor and mode != "landmark"}
    if mode in ("survey", "saved") and not priors:
        raise ValueError("This anchor mode requires at least one selected anchor in the room survey or saved map")
    prior_kind = "saved map" if mode == "saved" else "survey anchor"
    corners = marker_corners(layout.side)
    stage = {"ingest": perf_counter() - started}
    if any(key != "E0" for key in estimators):
        start = perf_counter()
        observations = detect(dataset, layout, ids, progress)
        stage["detection"] = perf_counter() - start
    else:
        observations = [[] for _ in times]

    sync["warnings"] = []
    if sync["timestamp_source"] not in ("REALTIME", "simulated shared clock"):
        sync["warnings"].append("The recording does not declare a shared camera and IMU timestamp source.")
    if sync["imu_overlap_pct"] < 99.99:
        sync["warnings"].append("Some corrected camera timestamps fall outside the recorded IMU interval.")
    tracks, graphs, failures, truth = {}, {}, {}, None
    estimated_series = {}
    synthetic = dataset.meta.get("synthetic") is True
    fixture = synthetic and not odometry and dataset.meta.get("odometry_source") == "synthetic drift fixture"
    if dataset.truth is not None:
        truth = rows_for_display(dataset.truth, times)
    for key in estimators:
        start = perf_counter()
        progress(f"Processing {key} · {LABELS[key]}")
        src, frame, full_rmse, graph = LABELS[key], "room", None, None
        try:
            if key == "E0":
                if dataset.odometry is None:
                    raise ValueError("Provide odom.tum on the IMU clock to run the VIO baseline")
                poses = dataset.odometry.sample(times, max_gap=0.5)
                supported = covered(poses)
                if supported.sum() < 2:
                    raise ValueError("The odometry export overlaps fewer than two camera frames")
                series = PoseSeries(times[supported], poses[supported])
                series, aligned, full_rmse = align_baseline(dataset, series)
                frame = "room" if aligned else "odometry"
                src = "Synthetic drift fixture" if fixture else (dataset.meta.get("odometry_source") if not odometry else None) or "Imported body poses"
            elif key in ("E1", "E2"):
                graph = optimize(dataset, observations, corners, key, priors, prior_kind, progress)
                series = graph.series
                graph.local_frame |= mode == "saved" and saved_origin == "landmark"
                frame = "local" if graph.local_frame else "room"
                src = ("GTSAM with synthetic E0" if fixture else "GTSAM with imported VIO") if key == "E1" else "GTSAM IMU preintegration"
            else:
                series = marker_only(times, observations, known or surveyed, dataset.calibration, corners)
                frame = "local" if mode == "saved" and saved_origin == "landmark" else "room"
                src = "Calibrated PnP against the known map"
            summary, errors, headings, checkpoints = metrics(dataset, series, frame, full_rmse)
        except (ValueError, RuntimeError) as error:
            failures[key] = str(error)
            progress(f"{key} unavailable · {error}")
            continue
        if graph is not None:
            graphs[key] = graph
        tracks[key] = {"label": LABELS[key], "source": src, "frame": frame, "metrics": summary,
                       "position_error_m": errors, "heading_error_deg": headings,
                       "checkpoints": checkpoints}
        estimated_series[key] = series
        write_tum(dst / f"trajectory_{key.lower()}.tum", series)
        stage[key] = perf_counter() - start

    if not tracks:
        raise ValueError("; ".join(f"{key}: {failure}" for key, failure in failures.items()))
    for key, series in estimated_series.items():
        tracks[key]["points"] = rows_for_display(series, times)
    if "E0" in tracks and tracks["E0"]["frame"] == "odometry":
        for match_key in ("E1", "E2"):
            if match_key in estimated_series:
                reference = estimated_series[match_key]
                native = estimated_series["E0"].sample(reference.times, max_gap=0.5)
                matches = np.flatnonzero(covered(native))
                if len(matches):
                    i = matches[0]
                    display = align_gravity_frames(reference.poses[i], native[i]) @ estimated_series["E0"].poses
                    tracks["E0"]["points"] = rows_for_display(PoseSeries(estimated_series["E0"].times, display), times)
                    tracks["E0"]["frame"] = tracks[match_key]["frame"]
                    tracks["E0"]["display_alignment"] = f"First common pose of {match_key}, for display"
                    break

    summaries = {}
    for key, graph in graphs.items():
        result = {"frame": "room_z_up", "coordinate_origin": "landmark" if graph.local_frame else "survey",
                  "layout_id": layout.identifier or dataset.meta.get("layout_id"), "marker_size_m": layout.side,
                  "dictionary": layout.dictionary, "estimator": key, "covariance_order": "rx ry rz tx ty tz",
                  "markers": graph.markers}
        map_path = "map.json" if key == "E1" or "E1" not in graphs else "map_e2.json"
        write_json(dst / map_path, result)
        accepted = [row for row in graph.observations if row["accepted"]]
        loops = [row for row in accepted if row["loop_closure"]]
        for row in graph.observations:
            row["time_s"] = float(timeline[row["frame"]])
        relocalization = graph.relocalization
        if relocalization is not None and dataset.truth is not None and not graph.local_frame:
            estimate = np.asarray(relocalization["initial_pose"])
            truth_pose = dataset.truth.sample([times[relocalization["frame"]]], max_gap=0.5)[0]
            if np.isfinite(truth_pose).all():
                relocalization["position_error_m"] = float(np.linalg.norm(estimate[:3, 3] - truth_pose[:3, 3]))
        summaries[key] = {
            "markers": graph.markers, "map_path": map_path, "observations": graph.observations,
            "keyframes": len(graph.keyframes), "accepted": len(accepted),
            "rejected": len(graph.observations) - len(accepted),
            "loops": len(loops), "reprojection_rmse_px": rms([r["after_px"] for r in accepted if r["after_px"] is not None]),
            "loop_before_px": rms([r["before_px"] for r in loops if r["before_px"] is not None]),
            "loop_after_px": rms([r["after_px"] for r in loops if r["after_px"] is not None]),
            "cost_before": graph.initial_cost, "cost_after": graph.final_cost,
            "relocalization": relocalization, "marker_errors": marker_errors(graph.markers, surveyed)
            if not graph.local_frame else [],
        }
        save_csv(dst / f"observations_{key.lower()}.csv", graph.observations,
                 ["time_s", "frame", "marker_id", "accepted", "chi2", "before_px", "after_px", "loop_closure", "reason"])

    visibility = [[obs.id for obs in frame] for frame in observations]
    observed_frames = sum(bool(ids) for ids in visibility)
    samples = np.arange(0, len(dataset.imu), max(1, len(dataset.imu) // 800))
    result = {
        "name": str(dataset.meta.get("name", dataset.root.name)), "synthetic": synthetic, "odometry_fixture": fixture, "mode": mode,
        "layout_id": layout.identifier or dataset.meta.get("layout_id"), "bounds": layout.bounds,
        "marker_size_m": layout.side, "dictionary": layout.dictionary, "sync": sync,
        "timeline_s": timeline.round(5).tolist(), "tracks": tracks, "graphs": summaries, "truth": truth,
        "visibility": visibility, "observed_frame_pct": 100 * observed_frames / len(times),
        "marker_gaps": gap_intervals(timeline, [bool(row) for row in visibility]) if any(k != "E0" for k in estimators) else [],
        "photos": thumbnails(dataset, observations),
        "survey_markers": [{"id": m.id, "T_world_marker": m.pose.tolist(), "anchor": m.anchor,
                            "source": "saved map" if known else "room survey", "covariance": None} for m in (known or surveyed).values()],
        "imu": {"time_s": ((dataset.imu_times[samples] - dataset.origin) / NS).round(5).tolist(),
                "gyro": dataset.imu[samples, :3].tolist(), "accel": dataset.imu[samples, 3:].tolist()},
        "unavailable": failures, "runtime_s": stage,
    }
    stage["total"] = perf_counter() - started
    rows = [{"estimator": key, "source": track["source"], **track["metrics"]} for key, track in tracks.items()]
    save_csv(dst / "metrics.csv", rows, list(rows[0]))
    save_csv(dst / "checkpoints.csv", ({"estimator": key, **r} for key, tr in tracks.items() for r in tr["checkpoints"]),
             ["estimator", "id", "time_s", "error_m", "dimensions", "heading_error_deg"])
    save_csv(dst / "marker-errors.csv", ({"estimator": key, **r} for key, gr in summaries.items() for r in gr["marker_errors"]),
             ["estimator", "id", "position_cm", "orientation_deg"])
    write_json(dst / "results.json", result)
    return result


def process(dataset, destination, *, estimators=("E0", "E1", "E2", "M"), mode="auto", ids=None,
            saved_map=None, calibration=None, room=None, odometry=None, progress=print):
    destination = Path(destination)
    if destination.exists():
        raise ValueError(f"Result path already exists ({destination}). Choose a new output directory.")
    if mode not in ("auto", "survey", "landmark", "saved"):
        raise ValueError("Unknown anchor mode")
    if not estimators or any(key not in LABELS for key in estimators):
        raise ValueError("Select any of E0, E1, E2, M")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".processing-", dir=destination.parent) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        result = _run(dataset, stage, estimators=tuple(dict.fromkeys(estimators)), mode=mode, ids=ids,
                      saved_map=saved_map, calibration=calibration, room=room, odometry=odometry, progress=progress)
        os.replace(stage, destination)
    return result

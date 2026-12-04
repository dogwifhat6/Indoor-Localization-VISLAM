"""Batch pose graphs with native GTSAM odometry and IMU factors."""

from dataclasses import dataclass

import cv2
import gtsam
import numpy as np
from gtsam.symbol_shorthand import B, L, V, X
from scipy.spatial.transform import Rotation

from .geometry import NS, PoseSeries, align_gravity_frames, angle, apply, inverse, transform
from .markers import Marker, initialize_marker, pose_from_map

CHI2_8_99 = 20.090235
ROTATION_STEP = np.deg2rad(15)
ANCHOR_SIGMAS = np.r_[np.full(3, np.deg2rad(2)), np.full(3, 0.02)]
UP = np.array([0.0, 0.0, 1.0])


def skew(v):
    x, y, z = v
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])


def corner_residual(world_body, world_marker, calibration, corners, pixels, jacobians=False):
    body_marker = inverse(world_body) @ world_marker
    cam_body = inverse(calibration.body_cam)
    body_points = apply(body_marker, corners)
    camera_points = apply(cam_body, body_points)
    behind = camera_points[:, 2] <= 0.015
    camera_points[:, 2] = np.maximum(camera_points[:, 2], 0.015)
    projected, cv_jacobian = cv2.projectPoints(
        camera_points, np.zeros(3), np.zeros(3), calibration.K, calibration.distortion)
    residual = (projected.reshape(4, 2) - pixels).flatten()
    if not jacobians:
        return residual, bool(behind.any())
    body_jacobian = np.zeros((8, 6), order="F")
    marker_jacobian = np.zeros((8, 6), order="F")
    for j in range(4):
        image_jacobian = cv_jacobian[2*j:2*j+2, 3:6].copy()
        if behind[j]:
            image_jacobian[:, 2] = 0
        jac = image_jacobian @ cam_body[:3, :3]
        body_jacobian[2*j:2*j+2] = jac @ np.column_stack((skew(body_points[j]), -np.eye(3)))
        marker_jacobian[2*j:2*j+2] = (
            jac @ body_marker[:3, :3] @ np.column_stack((-skew(corners[j]), np.eye(3))))
    return residual, bool(behind.any()), body_jacobian, marker_jacobian


def corner_factor(body_key, marker_key, observation, calibration, corners):
    pixel_noise = gtsam.noiseModel.Isotropic.Sigma(8, observation.sigma)
    robust = gtsam.noiseModel.Robust.Create(gtsam.noiseModel.mEstimator.Huber.Create(3.0), pixel_noise)

    def error(factor, values, jacobians):
        body = values.atPose3(body_key).matrix()
        marker = values.atPose3(marker_key).matrix()
        computed = corner_residual(body, marker, calibration, corners, observation.pixels,
                                   jacobians=jacobians is not None)
        if jacobians is not None:
            jacobians[0], jacobians[1] = computed[2:]
        return computed[0]

    return gtsam.CustomFactor(robust, [body_key, marker_key], error)


def gravity_prior(key, orientation):
    body_up = orientation.T @ UP

    def error(factor, values, jacobians):
        predicted = values.atPose3(key).rotation().matrix().T @ UP
        if jacobians is not None:
            jacobians[0] = np.asfortranarray(np.column_stack((skew(predicted), np.zeros((3, 3)))))
        return predicted - body_up

    return gtsam.CustomFactor(gtsam.noiseModel.Isotropic.Sigma(3, np.deg2rad(2)), [key], error)


def keyframes(times, poses, observations, inertial=False):
    selected = [0]
    for i in range(1, len(times) - 1):
        previous = selected[-1]
        changed = False
        if not inertial:
            delta = inverse(poses[previous]) @ poses[i]
            changed = (np.linalg.norm(delta[:3, 3]) >= 0.25
                       or angle(delta[:3, :3]) >= ROTATION_STEP)
        if changed or observations[i] or times[i] - times[previous] >= NS // 2:
            selected.append(i)
    return np.array([*selected, len(times) - 1])


def first_fix(frames, bodies, observations, priors, calibration, corners):
    if not priors:
        return None
    for position, (frame, body) in enumerate(zip(frames, bodies)):
        if fix := pose_from_map(observations[frame], priors, calibration, corners, body[2, :3]):
            return position, fix[0], fix[2]
    raise ValueError("No selected frame could localize against the surveyed or saved markers")


def preintegrate(dataset, times, first_up):
    c = dataset.calibration
    imu_time = (dataset.imu_times - dataset.origin) / NS
    times = (times - dataset.origin) / NS
    if times[0] < imu_time[0] or times[-1] > imu_time[-1]:
        raise ValueError("The IMU stream does not cover these camera keyframes")
    active = imu_time[(imu_time >= times[0] - 0.15) & (imu_time <= times[-1] + 0.15)]
    if len(active) < 2 or np.max(np.diff(active)) > 0.10:
        raise ValueError("An IMU gap longer than 100 ms prevents reliable preintegration")
    n = c.imu_noise
    density_a = n.get("accelerometer_noise_density", 0.025)
    density_g = n.get("gyroscope_noise_density", 0.006)
    walk = np.r_[np.repeat(n.get("accelerometer_random_walk", 0.012), 3),
                 np.repeat(n.get("gyroscope_random_walk", 0.0015), 3)]
    params = gtsam.PreintegrationParams.MakeSharedU(9.81)
    params.setAccelerometerCovariance(np.eye(3) * density_a**2)
    params.setGyroscopeCovariance(np.eye(3) * density_g**2)
    params.setIntegrationCovariance(np.eye(3) * 1e-7)
    still = dataset.imu[(imu_time >= times[0]) & (imu_time <= times[0] + 0.6)]
    accel_bias = np.zeros(3)
    gyro_bias = np.zeros(3)
    if len(still) >= 12 and np.linalg.norm(np.std(still[:, :3], axis=0)) < 0.06:
        gyro_bias = np.mean(still[:, :3], axis=0)
        accel_bias = np.mean(still[:, 3:], axis=0) - 9.81 * first_up
    bias = gtsam.imuBias.ConstantBias(accel_bias, gyro_bias)
    integrations = []
    for start, stop in zip(times[:-1], times[1:]):
        local = imu_time[np.searchsorted(imu_time, start, "right"):np.searchsorted(imu_time, stop)]
        steps = np.diff(np.r_[start, local, stop])
        mid = np.r_[start, local] + steps / 2
        values = np.column_stack([np.interp(mid, imu_time, channel) for channel in dataset.imu.T])
        measurements = gtsam.PreintegratedImuMeasurements(params, bias)
        for dt, reading in zip(steps, values):
            measurements.integrateMeasurement(reading[3:], reading[:3], dt)
        integrations.append(measurements)
    return bias, walk, integrations


def inertial_initializer(dataset, times):
    mask = (dataset.imu_times >= times[0] - 10_000_000) & (dataset.imu_times <= times[0] + 450_000_000)
    if mask.sum() < 12:
        raise ValueError("E2 initialization needs IMU data at the beginning of the recording")
    acceleration = np.mean(dataset.imu[mask, 3:], axis=0)
    magnitude = np.linalg.norm(acceleration)
    if not 7.5 < magnitude < 12 or np.linalg.norm(np.mean(dataset.imu[mask, :3], axis=0)) > 0.2:
        raise ValueError("E2 requires an initially stationary recording to initialize gravity and gyro bias")
    up_in_body = acceleration / magnitude
    rotation, _ = Rotation.align_vectors([UP], [up_in_body])
    bias, walk, integrations = preintegrate(dataset, times, up_in_body)
    initial_state = gtsam.NavState(gtsam.Pose3(transform(rotation.as_matrix())), np.zeros(3))
    states = [initial_state]
    for measurements in integrations:
        states.append(measurements.predict(states[-1], bias))
    return np.array([state.pose().matrix() for state in states]), states, bias, walk, integrations


def choose_origin(frames, bodies, observations, calibration, corners):
    for frame, body in zip(frames, bodies):
        for observation in sorted(observations[frame], key=lambda o: o.sigma):
            candidate = initialize_marker(body, observation, calibration, corners)
            if candidate is None:
                continue
            normal = candidate[:2, 2]
            yaw = -np.arctan2(normal[1], normal[0])
            rotation = Rotation.from_euler("z", yaw).as_matrix()
            gauge = transform(rotation, -rotation @ candidate[:3, 3])
            return gauge, Marker(observation.id, gauge @ candidate)
    raise ValueError("Landmark mode needs at least one usable ArUco sighting to set its local origin")


def diagonal(sigmas):
    return gtsam.noiseModel.Diagonal.Sigmas(np.asarray(sigmas))


def prior_covariance(marker, kind):
    if kind == "local origin":
        return np.diag(np.full(6, 1e-8))
    if marker.covariance is None:
        return np.diag(ANCHOR_SIGMAS**2)
    # A small covariance floor allows for survey and calibration uncertainty.
    return marker.covariance + np.diag(np.r_[np.full(3, np.deg2rad(0.4)**2), np.full(3, 0.004**2)])


@dataclass
class GraphResult:
    series: PoseSeries
    markers: list
    observations: list
    keyframes: list
    initial_cost: float
    final_cost: float
    relocalization: dict | None
    local_frame: bool


def optimize(dataset, observations, corners, estimator, priors, prior_kind, progress):
    c = dataset.calibration
    times = dataset.frame_times
    inertial = estimator == "E2"
    if inertial:
        valid = np.flatnonzero((times >= dataset.imu_times[0]) & (times <= dataset.imu_times[-1]))
        raw = None
    else:
        if dataset.odometry is None:
            raise ValueError("E1 requires an OpenVINS body trajectory in odom.tum")
        raw = dataset.odometry.sample(times, max_gap=0.5)
        valid = np.flatnonzero(np.isfinite(raw[:, 0, 0]))
    if not len(valid):
        raise ValueError(f"{estimator} has no trajectory overlapping the camera timestamps")
    blocks = np.split(valid, np.flatnonzero(np.diff(valid) > 1) + 1)
    frames = max(blocks, key=len)
    if len(frames) < 2:
        raise ValueError(f"{estimator} needs at least two consecutive supported camera frames")
    times_f = times[frames]
    relative_keys = keyframes(times_f, raw[frames] if raw is not None else None,
                              [observations[i] for i in frames], inertial)
    keys = frames[relative_keys]
    times_k = times[keys]
    progress(f"{estimator} selected {len(keys)} keyframes in {len(frames)} supported frames")

    if inertial:
        odom_k, states, bias, bias_walk, integrations = inertial_initializer(dataset, times_k)
    else:
        odom_k = raw[keys]
    fix = first_fix(keys, odom_k, observations, priors, c, corners)
    local_frame = fix is None
    if fix is not None:
        i, seed, fix_ids = fix
        world_odom = align_gravity_frames(seed, odom_k[i])
    else:
        world_odom, anchor = choose_origin(keys, odom_k, observations, c, corners)
        priors, prior_kind = {anchor.id: anchor}, "local origin"
    alignment = np.repeat(world_odom[None, :, :], len(keys), axis=0)
    if inertial and fix is not None:
        # Use marker fixes to seed dead reckoning. The IMU and corners remain the graph's measurements.
        knot = [fix[0]]
        offsets = [world_odom]
        have_multiple = len(fix[2]) >= 2
        for i in range(fix[0] + 1, len(keys)):
            if times_k[i] - times_k[knot[-1]] < NS:
                continue
            candidate = pose_from_map(observations[keys[i]], priors, c, corners, odom_k[i, 2, :3])
            if candidate and (not have_multiple or len(candidate[2]) >= 2):
                knot.append(i)
                offsets.append(align_gravity_frames(candidate[0], odom_k[i]))
        query = np.clip(times_k, times_k[knot[0]], times_k[knot[-1]])
        alignment = PoseSeries(times_k[knot], np.array(offsets)).sample(query)
    seed_poses = alignment @ odom_k

    graph, initial, entries = gtsam.NonlinearFactorGraph(), gtsam.Values(), []
    marker_seeds, marker_covariances, sources = {}, {}, {}
    for marker in priors.values():
        key = L(marker.id)
        marker_seeds[marker.id] = marker.pose
        sources[marker.id] = prior_kind
        cov = prior_covariance(marker, prior_kind)
        marker_covariances[marker.id] = cov
        pose = gtsam.Pose3(marker.pose)
        initial.insert(key, pose)
        graph.add(gtsam.PriorFactorPose3(key, pose, gtsam.noiseModel.Gaussian.Covariance(cov)))

    if inertial:
        graph.add(gtsam.PriorFactorVector(V(0), np.zeros(3), diagonal([0.22] * 3)))
        graph.add(gtsam.PriorFactorConstantBias(B(0), bias, diagonal([0.17] * 3 + [0.028] * 3)))
    else:
        graph.add(gravity_prior(X(0), seed_poses[0, :3, :3]))
    for i, pose in enumerate(seed_poses):
        initial.insert(X(i), gtsam.Pose3(pose))
        if inertial:
            initial.insert(V(i), alignment[i, :3, :3] @ states[i].velocity())
            initial.insert(B(i), bias)
        if i == 0:
            continue
        dt = (times_k[i] - times_k[i-1]) / NS
        if inertial:
            graph.add(gtsam.ImuFactor(X(i-1), V(i-1), X(i), V(i), B(i-1), integrations[i-1]))
            graph.add(gtsam.BetweenFactorConstantBias(B(i-1), B(i), gtsam.imuBias.ConstantBias(),
                                                       diagonal(bias_walk * np.sqrt(dt))))
        else:
            motion = inverse(odom_k[i-1]) @ odom_k[i]
            distance = np.linalg.norm(motion[:3, 3])
            rotation_sigma = np.sqrt(0.006**2 * dt + (0.065 * angle(motion[:3, :3]))**2 + 0.0012**2)
            position_sigma = np.sqrt(0.023**2 * dt + (0.14 * distance)**2 + 0.0032**2)
            graph.add(gtsam.BetweenFactorPose3(
                X(i-1), X(i), gtsam.Pose3(motion), diagonal([rotation_sigma] * 3 + [position_sigma] * 3)))

    last_seen = {}
    for i, frame in enumerate(keys):
        world_body = seed_poses[i]
        elapsed = (times_k[i] - times_k[0]) / NS
        if inertial:
            # Track an approximate covariance that widens with time under inertial dead reckoning.
            pose_cov = np.diag([(.035 + .014 * elapsed)**2] * 3
                               + [(.045 + .045 * elapsed**1.55)**2] * 3)
        else:
            pose_cov = np.diag([(.016 + .005 * elapsed)**2] * 3 + [(.06 + .043 * elapsed)**2] * 3)
        for obs in observations[frame]:
            marker = marker_seeds.get(obs.id)
            new = marker is None
            if new:
                marker = initialize_marker(world_body, obs, c, corners)
            record = {"frame": int(frame), "marker_id": obs.id, "accepted": False, "chi2": None,
                      "before_px": None, "after_px": None, "loop_closure": False, "reason": None}
            entries.append((i, obs, record))
            if marker is None:
                record["reason"] = "initialization failed"
                continue
            residual, behind, jac_body, jac_marker = corner_residual(
                world_body, marker, c, corners, obs.pixels, jacobians=True)
            if not behind:
                record["before_px"] = float(np.linalg.norm(residual) / 2)
            if new:
                marker_cov = np.diag([np.deg2rad(14)**2] * 3 + [0.22**2] * 3) + pose_cov
            else:
                marker_cov = marker_covariances[obs.id]
                covariance = (np.eye(8) * obs.sigma**2 + jac_body @ pose_cov @ jac_body.T
                              + jac_marker @ marker_cov @ jac_marker.T)
                if not behind:
                    record["chi2"] = float(residual @ np.linalg.solve(covariance, residual))
            if behind or (record["chi2"] is not None and record["chi2"] > CHI2_8_99):
                record["reason"] = "behind camera" if behind else "innovation gate"
                continue
            if new:
                marker_seeds[obs.id], marker_covariances[obs.id] = marker, marker_cov
                sources[obs.id] = "estimated"
                initial.insert(L(obs.id), gtsam.Pose3(marker))
            previous = last_seen.get(obs.id)
            record["loop_closure"] = previous is not None and int(times[frame] - times[previous]) > 1.5 * NS
            last_seen[obs.id] = frame
            record["accepted"] = True
            graph.add(corner_factor(X(i), L(obs.id), obs, c, corners))

    if not (last_seen.keys() & priors.keys()):
        raise ValueError(f"{estimator} found no accepted corners connecting the trajectory to the map origin")
    progress(f"{estimator} optimizing {graph.size()} factors")
    params = gtsam.LevenbergMarquardtParams()
    params.setMaxIterations(45)
    params.setRelativeErrorTol(1e-7)
    final = gtsam.LevenbergMarquardtOptimizer(graph, initial, params).optimize()
    solution = np.array([final.atPose3(X(i)).matrix() for i in range(len(keys))])
    positions = {marker: final.atPose3(L(marker)).matrix() for marker in marker_seeds}
    try:
        marginals = gtsam.Marginals(graph, final)
    except RuntimeError:
        marginals = None
    saved_markers = []
    for marker_id in sorted(positions):
        try:
            cov = marginals.marginalCovariance(L(marker_id)) if marginals else None
        except RuntimeError:
            cov = None
        if cov is not None and not np.isfinite(cov).all():
            cov = None
        saved_markers.append({
            "id": marker_id, "T_world_marker": positions[marker_id].tolist(),
            "source": sources[marker_id], "anchor": marker_id in priors,
            "covariance": ((cov + cov.T) / 2).tolist() if cov is not None else None,
            "observations": sum(record["accepted"] and obs.id == marker_id for _, obs, record in entries),
        })
    for i, obs, record in entries:
        if record["accepted"]:
            residual, behind = corner_residual(solution[i], positions[obs.id], c, corners, obs.pixels)
            if not behind:
                record["after_px"] = float(np.linalg.norm(residual) / 2)

    relocalization = None
    if fix and prior_kind == "saved map":
        seed_position, seed_pose, seed_ids = fix
        records = {(r["frame"], r["marker_id"]): r for _, _, r in entries}
        seed_frame = int(keys[seed_position])
        accepted_ids = [m for m in seed_ids if records.get((seed_frame, m), {}).get("accepted")]
        if accepted_ids:
            relocalization = {"time_s": (int(times[seed_frame]) - dataset.origin) / NS,
                              "frame": seed_frame, "marker_ids": accepted_ids,
                              "initial_pose": seed_pose.tolist()}
        else:
            for frame in keys[seed_position+1:]:
                accepted = [o for o in observations[frame] if records.get((int(frame), o.id), {}).get("accepted")]
                if pose := pose_from_map(accepted, priors, c, corners):
                    relocalization = {"time_s": (int(times[frame]) - dataset.origin) / NS,
                                      "frame": int(frame), "marker_ids": pose[2],
                                      "initial_pose": pose[0].tolist()}
                    break

    if inertial:
        dense = PoseSeries(times_k, solution).sample(times_f)
    else:
        corrections = solution @ inverse(odom_k)
        dense = PoseSeries(times_k, corrections).sample(times_f) @ raw[frames]
    return GraphResult(PoseSeries(times_f, dense), saved_markers, [record for _, _, record in entries],
                       keys.tolist(), graph.error(initial), graph.error(final), relocalization, local_frame)

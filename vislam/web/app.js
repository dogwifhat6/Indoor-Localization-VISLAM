"use strict";

const $ = id => document.getElementById(id);
const embedded = $("embedded-run");
const isOffline = Boolean(embedded);
const colors = { E0: "#b46b22", E1: "#245fdc", E2: "#7b58bd", M: "#2b9376", truth: "#6f8297" };
const mapNames = { E0: "E0 · VIO", E1: "E1 · VIO + markers", E2: "E2 · IMU + markers", M: "M · Markers only", truth: "Ground truth" };
const chartFont = { family: "Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", color: "#526780", size: 12 };
const plotOptions = { displayModeBar: false, responsive: true, displaylogo: false };
const metricFields = [
  ["ate_rmse_m", "Absolute trajectory RMSE", "m", 3],
  ["post_2m_ate_m", "Trajectory RMSE after first 2 m", "m", 3],
  ["checkpoint_rmse_m", "Checkpoint RMSE", "m", 3],
  ["checkpoint_median_m", "Checkpoint median", "m", 3],
  ["checkpoint_max_m", "Checkpoint max", "m", 3],
  ["checkpoint_count", "Checkpoints scored", "", 0],
  ["endpoint_drift_m", "Endpoint drift", "m", 3],
  ["drift_pct", "Drift per distance", "%", 2],
  ["heading_rmse_deg", "Heading RMSE", "°", 2],
  ["rpe_1s_m", "Relative position RMSE · 1 s", "m", 3],
  ["rpe_1s_deg", "Relative rotation RMSE · 1 s", "°", 2],
  ["full_align_ate_m", "Full-alignment RMSE", "m", 3],
  ["coverage_pct", "Trajectory coverage", "%", 1],
];

let run;
let datasets = [];
let currentView = "overview";
let graphId;
let dimension = 2;
let layers = new Set();
let playing = null;
let frameNumber = 0;
let nearestPhoto = -1;
let mapCursor = -1;
let sightline = -1;
let uncertainty = false;
let signal = "accel";
let errorSignal = "position_error_m";
let busy = false;
let chartVersion = 0;

function node(tag, text, className) {
  const el = document.createElement(tag);
  if (text !== undefined && text !== null) el.textContent = text;
  if (className) el.className = className;
  return el;
}

const number = (value, digits = 2) => Number.isFinite(value) ? value.toFixed(digits) : "—";
const unit = (value, suffix, digits = 2) => Number.isFinite(value) ? number(value, digits) + (suffix ? " " + suffix : "") : "—";
const graph = () => run?.graphs[graphId];
const primaryTrack = () => run.tracks[graphId] ?? run.tracks[Object.keys(run.tracks)[0]];
const fmtId = id => String(id).padStart(2, "0");
const markerIdList = ids => ids.map(fmtId).join(", ");

function setNotice(message, warning = false) {
  $("global-notice").hidden = !message;
  $("global-notice").textContent = message || "";
  $("global-notice").classList.toggle("warn", warning);
}

function statRows(element, rows) {
  element.replaceChildren(...rows.map(([name, value]) => {
    const row = node("div");
    row.append(node("dt", name), node("dd", value));
    return row;
  }));
}

function card(label, value, suffix, detail, success = false, digits = 2) {
  const el = node("div", null, "card kpi");
  const val = node("span", number(value, digits), "kpi-value");
  if (Number.isFinite(value) && suffix) val.append(node("small", suffix, "kpi-unit"));
  el.append(node("p", label, "kpi-label"), val, node("p", detail, "kpi-detail" + (success ? " good" : "")));
  return el;
}

function selectedMarkers() {
  return graph()?.markers ?? run.survey_markers ?? [];
}

function showOverviewStats() {
  const gr = graph();
  const m = primaryTrack().metrics;
  const baseline = run.tracks.E0?.metrics.ate_rmse_m;
  const baselineCoverage = run.tracks.E0?.metrics.coverage_pct;
  const improvement = Number.isFinite(baseline) && baseline > 0 && Number.isFinite(m.ate_rmse_m)
    && baselineCoverage > 99.9 && m.coverage_pct > 99.9 && m.ate_rmse_m < baseline && graphId !== "E0";
  const markers = selectedMarkers();
  const detail = improvement ? `${Math.round((1 - m.ate_rmse_m / baseline) * 100)}% below E0 (${number(baseline)} m)`
    : `Trajectory coverage ${number(m.coverage_pct, 1)}%`;
  const driftDetail = Number.isFinite(m.drift_pct) ? `${number(m.drift_pct)}% of reference path` : "Start-to-end pose displacement error";
  $("kpis").replaceChildren(
    card("Absolute trajectory RMSE", m.ate_rmse_m, "m", detail, improvement),
    card("Endpoint drift", m.endpoint_drift_m, "m", driftDetail, false, 3),
    card(gr ? "Mapped markers" : "Known markers", markers.length, "", `${markers.filter(x => x.anchor).length} constrained landmarks`, false, 0),
    card("Corner reprojection RMSE", gr?.reprojection_rmse_px, "px", gr ? `${gr.accepted} accepted sightings` : "Available after graph optimization")
  );
  statRows($("overview-diagnostics"), [
    ["Camera stream", unit(run.sync.camera.rate_hz, "Hz", 1)],
    ["IMU stream", unit(run.sync.imu.rate_hz, "Hz", 0)],
    ["Frames with a marker", unit(run.observed_frame_pct, "%", 1)],
    ["Loop closures", gr ? String(gr.loops) : "—"],
  ]);
  $("export-map").disabled = !gr;
  $("export-observations").disabled = !gr;
}

function changeView(view) {
  if (!run) return;
  currentView = view;
  stopPlayback();
  for (const item of document.querySelectorAll(".view")) item.hidden = item.id !== view;
  for (const button of document.querySelectorAll("[data-view]")) {
    const selected = button.dataset.view === view;
    button.classList.toggle("selected", selected);
    if (selected) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  requestAnimationFrame(() => {
    if (currentView !== view) return;
    if (view === "overview") renderMap();
    else if (view === "diagnostics") renderDiagnostics();
    else renderEvaluation();
  });
}

function showRun(result) {
  run = result;
  graphId = Object.hasOwn(run.graphs, "E1") ? "E1" : Object.keys(run.graphs)[0];
  frameNumber = 0;
  nearestPhoto = -1;
  layers = new Set(["E0", graphId ?? Object.keys(run.tracks)[0], "truth", "sightlines"]);
  const maps = Object.keys(run.graphs);
  $("map-estimator").replaceChildren(...maps.map(key => {
    const option = node("option", `${key} map`);
    option.value = key;
    return option;
  }));
  $("map-estimator").hidden = maps.length < 2;
  if (graphId) $("map-estimator").value = graphId;
  $("seek").max = run.timeline_s.length - 1;
  $("run-meta").textContent = run.layout_id ? `Layout · ${run.layout_id}` : "Offline replay";
  $("run-title").textContent = run.name;
  $("run-caption").textContent = `${unit(run.sync.duration_s, "s", 1)} recording  ·  ${run.sync.camera.samples} frames  ·  ${run.sync.imu.samples.toLocaleString()} IMU samples`;
  $("data-badge").hidden = false;
  $("data-badge").lastElementChild.textContent = run.synthetic ? "Synthetic data" : "Recorded data";
  $("navigation").hidden = false;
  $("empty").hidden = true;
  $("run").hidden = false;
  document.title = `${run.name} · VISLAM`;
  const fix = graph()?.relocalization;
  setNotice(fix ? `Relocalized at ${unit(fix.time_s, "s")} using marker${fix.marker_ids.length > 1 ? "s" : ""} ${markerIdList(fix.marker_ids)}.` : "");
  showOverviewStats();
  updateReplay(0, false);
  changeView("overview");
}

function layerButton(name, label, active, color, action) {
  const button = node("button", label, "layer");
  button.type = "button";
  button.dataset.layer = name;
  button.setAttribute("aria-pressed", active);
  button.style.setProperty("--series", color);
  button.addEventListener("click", action);
  return button;
}

function sceneContext() {
  const base = primaryTrack();
  const keys = Object.keys(run.tracks).filter(k => run.tracks[k].frame === base.frame);
  const canShowRoom = base.frame !== "odometry";
  const markers = canShowRoom ? selectedMarkers() : [];
  const tracks = keys.map(key => [key, run.tracks[key].points]);
  if (base.frame === "room" && run.truth) tracks.unshift(["truth", run.truth]);
  const bounds = base.frame === "room" ? run.bounds : null;
  return { base, markers, tracks, bounds };
}

function buildMapToolbar(context) {
  const names = [...context.tracks].sort(([a], [b]) =>
    ["E1", "E0", "E2", "M", "truth"].indexOf(a) - ["E1", "E0", "E2", "M", "truth"].indexOf(b));
  const buttons = names.map(([name]) => layerButton(name, mapNames[name], layers.has(name), colors[name], () => {
    if (layers.has(name)) layers.delete(name);
    else layers.add(name);
    renderMap();
  }));
  if (context.markers.length && graph()) buttons.push(layerButton("sightlines", "Sightlines", layers.has("sightlines"), "#699894", () => {
    if (layers.has("sightlines")) layers.delete("sightlines");
    else layers.add("sightlines");
    renderMap();
  }));
  if (dimension === 3 && context.markers.some(marker => marker.covariance)) buttons.push(layerButton("uncertainty", "Uncertainty", uncertainty, "#64a9b0", () => {
    uncertainty = !uncertainty;
    renderMap();
  }));
  $("layers").replaceChildren(...buttons);
}

function trace(points, props) {
  const coordinates = { x: points.map(p => p?.[0] ?? null), y: points.map(p => p?.[1] ?? null) };
  if (dimension === 3) coordinates.z = points.map(p => p?.[2] ?? null);
  return { type: dimension === 3 ? "scatter3d" : "scatter", ...coordinates, ...props };
}

function markerPosition(marker) {
  return marker.T_world_marker.slice(0, 3).map(row => row[3]);
}

function mesh(marker) {
  const covariance = marker.covariance.slice(3).map(row => row.slice(3));
  const lower = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
  for (let row = 0; row < 3; row += 1) {
    for (let col = 0; col <= row; col += 1) {
      let value = covariance[row][col];
      for (let k = 0; k < col; k += 1) value -= lower[row][k] * lower[col][k];
      lower[row][col] = row === col ? Math.sqrt(Math.max(value, 1e-10)) : value / lower[col][col];
    }
  }
  const points = [];
  const pose = marker.T_world_marker;
  for (let a = 0; a <= 9; a += 1) {
    const phi = Math.PI * a / 9;
    for (let b = 0; b < 18; b += 1) {
      const theta = 2 * Math.PI * b / 18;
      const sphere = [Math.sin(phi) * Math.cos(theta), Math.sin(phi) * Math.sin(theta), Math.cos(phi)];
      const local = lower.map(row => 2 * row.reduce((sum, v, i) => sum + v * sphere[i], 0));
      points.push(pose.slice(0, 3).map(row => row[3] + local.reduce((sum, v, i) => sum + v * row[i], 0)));
    }
  }
  return { type: "mesh3d", x: points.map(p => p[0]), y: points.map(p => p[1]), z: points.map(p => p[2]),
    alphahull: 0, color: "#55a9b1", opacity: .20, hoverinfo: "skip", showlegend: false };
}

function roomEdges(bounds) {
  const [x, X, y, Y, z, Z] = bounds;
  const base = [[x, y, z], [X, y, z], [X, Y, z], [x, Y, z], [x, y, z]];
  if (dimension === 2) return base;
  const ceiling = base.map(([a, b]) => [a, b, Z]);
  const edges = [...base, null, ...ceiling];
  for (let i = 0; i < 4; i += 1) edges.push(null, base[i], ceiling[i]);
  return edges;
}

function sightPoints(current) {
  if (!graph() || !layers.has("sightlines") || !current) return [];
  const seen = graph().observations.filter(row => row.frame === frameNumber && row.accepted);
  const markers = new Map(selectedMarkers().map(marker => [marker.id, marker]));
  return seen.filter(row => markers.has(row.marker_id)).flatMap(row => [current, markerPosition(markers.get(row.marker_id)), null]);
}

function plotLayout() {
  return { font: chartFont, paper_bgcolor: "white", plot_bgcolor: "white", showlegend: false,
    margin: { t: 12, r: 20, b: 43, l: 58 }, hoverlabel: { bgcolor: "#152638", font: { color: "#fff" } } };
}

function axis(title, extra = {}) {
  return { title: { text: title, standoff: 8 }, gridcolor: "#e6edf4", zerolinecolor: "#d5e0ea", ...extra };
}

async function renderMap() {
  if (!run || currentView !== "overview") return;
  const version = ++chartVersion;
  const context = sceneContext();
  const { base, tracks, markers, bounds } = context;
  buildMapToolbar(context);
  const frameLabel = base.frame === "room" ? "Room frame" : base.frame === "local" ? "Local marker frame" : "Odometry frame";
  $("map-subtitle").textContent = `${frameLabel} · ${bounds ? `${number(bounds[1] - bounds[0], 1)} × ${number(bounds[3] - bounds[2], 1)} m` : "positions in metres"}`;
  $("view-plan").setAttribute("aria-pressed", dimension === 2);
  $("view-3d").setAttribute("aria-pressed", dimension === 3);
  $("map-key").replaceChildren(...[
    ...(markers.length ? [["Anchor", "#117c68", "1px"], ["Landmark", "#68b7af", "1px"]] : []),
    ...(graph()?.loops ? [["Loop closure", "#8449b7", "5px"]] : []),
    ["Current position", "#245fdc", "8px"],
  ].map(([label, color, shape]) => {
    const el = node("span", label);
    el.style.setProperty("--key", color);
    el.style.setProperty("--shape", shape);
    return el;
  }));

  const traces = [];
  if (bounds) traces.push(trace(roomEdges(bounds), { mode: "lines", line: { width: 2, color: "#a3b6c8" }, hoverinfo: "skip" }));
  for (const [name, points] of tracks) {
    if (!layers.has(name)) continue;
    const isPrimary = name === graphId;
    traces.push(trace(points, { name: mapNames[name], mode: name === "M" ? "lines+markers" : "lines",
      line: { width: isPrimary ? (dimension === 3 ? 6 : 3.5) : 2.3, color: colors[name], dash: name === "E0" || name === "truth" ? "dash" : "solid" },
      marker: { size: 4, color: colors[name] }, connectgaps: false, text: run.timeline_s,
      hovertemplate: `%{text:.2f} s · %{x:.2f}, %{y:.2f}<extra>${mapNames[name]}</extra>` }));
  }
  for (const anchor of [true, false]) {
    const group = markers.filter(marker => marker.anchor === anchor);
    if (!group.length) continue;
    traces.push(trace(group.map(markerPosition), {
      mode: "markers+text", text: group.map(m => fmtId(m.id)),
      textposition: dimension === 3 ? "top center" : group.map(m => {
        const [x, y] = markerPosition(m);
        if (!bounds) return "top center";
        if (x < bounds[0] + .4) return "middle left";
        if (x > bounds[1] - .4) return "middle right";
        if (y < bounds[2] + .4) return "bottom center";
        return "top center";
      }),
      textfont: { color: anchor ? "#146452" : "#427975", size: 12 },
      marker: { size: dimension === 3 ? 5 : 10, symbol: "square", color: anchor ? "#117c68" : "#68b7af",
        line: { width: dimension === 3 ? 0 : 1.2, color: "white" } },
      customdata: group.map(m => m.source),
      hovertemplate: "Marker %{text} · %{customdata}<extra></extra>",
    }));
  }
  if (dimension === 3) {
    for (let ax = 0; ax < 3; ax += 1) {
      const points = markers.flatMap(m => {
        const center = markerPosition(m);
        return [center, center.map((p, i) => p + .18 * m.T_world_marker[i][ax]), null];
      });
      if (points.length) traces.push(trace(points, { mode: "lines", hoverinfo: "skip",
        line: { color: ["#b35548", "#398651", "#477bc8"][ax], width: 2 } }));
    }
    if (uncertainty) traces.push(...markers.filter(x => x.covariance).map(mesh));
  }
  const closures = graph()?.observations.filter(r => r.loop_closure) ?? [];
  if (closures.length) traces.push(trace(closures.map(row => base.points[row.frame]), {
    mode: "markers", name: "Loop closure", marker: { symbol: "diamond", size: dimension === 3 ? 5 : 10,
      color: "#8449b7", line: { color: "white", width: 1 } },
    text: closures.map(row => `Marker ${fmtId(row.marker_id)} · ${number(row.time_s)} s`),
    hovertemplate: "%{text}<extra>Loop closure</extra>",
  }));
  const initial = base.points[frameNumber];
  sightline = traces.length;
  traces.push(trace(sightPoints(initial), { mode: "lines", line: { color: "#699894", width: 1.5, dash: "dot" }, hoverinfo: "skip" }));
  mapCursor = traces.length;
  traces.push(trace(initial ? [initial] : [], { mode: "markers", marker: { size: dimension === 3 ? 6 : 12,
    color: "#245fdc", symbol: "circle", line: { width: 2, color: "#fff" } }, hoverinfo: "skip" }));
  const layout = { ...plotLayout(), paper_bgcolor: "#f9fbfd", plot_bgcolor: "#f9fbfd",
    uirevision: `${dimension}-${graphId}` };
  if (dimension === 2) {
    layout.margin = { t: 22, r: 33, b: 44, l: 51 };
    layout.xaxis = axis("X (m)", bounds ? { range: [bounds[0] - .65, bounds[1] + .65] } : {});
    layout.yaxis = axis("Y (m)", { ...(bounds ? { range: [bounds[2] - .55, bounds[3] + .55] } : {}),
      scaleanchor: "x", scaleratio: 1 });
  } else {
    layout.margin = { t: 0, r: 0, b: 0, l: 0 };
    layout.scene = { xaxis: axis("X (m)"), yaxis: axis("Y (m)"), zaxis: axis("Z (m)"),
      bgcolor: "#f9fbfd", aspectmode: "data",
      camera: { eye: { x: 1.33, y: -1.50, z: 1.1 } } };
  }
  try {
    await Plotly.react($("map"), traces, layout, plotOptions);
    if (version === chartVersion && currentView === "overview") updateMapCursor();
  } catch (error) {
    setNotice(`Map view could not render. ${error.message}`, true);
  }
}

function updateMapCursor() {
  const plot = $("map");
  if (!plot.data || mapCursor < 0 || currentView !== "overview") return;
  const position = primaryTrack().points[frameNumber];
  const lines = sightPoints(position);
  const values = { x: [lines.map(p => p?.[0] ?? null), position ? [position[0]] : []],
    y: [lines.map(p => p?.[1] ?? null), position ? [position[1]] : []] };
  if (dimension === 3) values.z = [lines.map(p => p?.[2] ?? null), position ? [position[2]] : []];
  Plotly.restyle(plot, values, [sightline, mapCursor]).catch(() => {});
}

function updateReplay(index, updateChart = true) {
  frameNumber = Math.max(0, Math.min(run.timeline_s.length - 1, Number(index)));
  $("seek").value = frameNumber;
  const time = run.timeline_s[frameNumber];
  $("play-time").value = `${number(time, 1)} / ${number(run.sync.duration_s, 1)} s`;
  $("seek").setAttribute("aria-valuetext", `${number(time, 2)} seconds`);
  let best = -1;
  run.photos.forEach((p, i) => {
    if (best < 0 || Math.abs(p.frame - index) < Math.abs(run.photos[best].frame - index)) best = i;
  });
  if (best !== nearestPhoto) {
    nearestPhoto = best;
    if (best >= 0) {
      const photo = run.photos[best];
      $("frame-image").src = photo.jpeg;
      $("frame-image").alt = `Camera frame at ${number(run.timeline_s[photo.frame], 1)} seconds`;
      $("frame-caption").textContent = `${number(run.timeline_s[photo.frame], 1)} s · frame ${photo.frame + 1}`;
      $("frame-markers").replaceChildren(...(photo.marker_ids.length
        ? [node("span", "IDs"), ...photo.marker_ids.map(id => node("span", fmtId(id), "marker-chip"))]
        : [node("span", "No markers detected")]));
    }
  }
  $("camera-preview").hidden = best < 0;
  $("photo-prev").disabled = best <= 0;
  $("photo-next").disabled = best < 0 || best >= run.photos.length - 1;
  if (updateChart) updateMapCursor();
}

function stopPlayback() {
  cancelAnimationFrame(playing);
  playing = null;
  $("play").textContent = "▶";
  $("play").setAttribute("aria-label", "Play recording");
  $("play").setAttribute("aria-pressed", "false");
}

function togglePlayback() {
  if (playing) { stopPlayback(); return; }
  if (frameNumber >= run.timeline_s.length - 1) updateReplay(0);
  const start = performance.now() - run.timeline_s[frameNumber] * 1000;
  $("play").textContent = "Ⅱ";
  $("play").setAttribute("aria-label", "Pause recording");
  $("play").setAttribute("aria-pressed", "true");
  function step() {
    const elapsed = (performance.now() - start) / 1000;
    let next = frameNumber;
    while (next < run.timeline_s.length - 1 && run.timeline_s[next + 1] <= elapsed) next += 1;
    if (next !== frameNumber) updateReplay(next);
    if (next === run.timeline_s.length - 1) stopPlayback();
    else playing = requestAnimationFrame(step);
  }
  playing = requestAnimationFrame(step);
}

function gapShapes() {
  return run.marker_gaps.map(([start, end]) => ({ type: "rect", x0: start, x1: end, y0: 0, y1: 1,
    xref: "x", yref: "paper", fillcolor: "#e6b55c", opacity: .16, line: { width: 0 }, layer: "below" }));
}

function showChart(target, traces, vertical, options = {}) {
  const layout = { ...plotLayout(), xaxis: axis("Time (s)"), yaxis: axis(vertical), ...options };
  Plotly.react($(target), traces, layout, plotOptions).catch(error => setNotice(error.message, true));
}

function renderDiagnostics() {
  const sync = run.sync;
  const warning = $("diag-warnings");
  warning.replaceChildren(...(sync.warnings ?? []).map(message => node("p", message, "notice warn")));
  const detected = run.visibility.flatMap((ids, i) => ids.map(id => [run.timeline_s[i], id]));
  const gr = graph();
  const rejected = gr?.observations.filter(o => !o.accepted) ?? [];
  const closures = gr?.observations.filter(o => o.loop_closure) ?? [];
  showChart("visibility-chart", [
    { x: detected.map(x => x[0]), y: detected.map(x => x[1]), mode: "markers",
      name: "Detected", marker: { size: 5, color: "#258874" } },
    { x: rejected.map(o => o.time_s), y: rejected.map(o => o.marker_id), mode: "markers",
      name: "Rejected", text: rejected.map(o => o.reason), hovertemplate: "%{text}<extra>Rejected</extra>",
      marker: { size: 8, color: "#b53d43", symbol: "x" } },
    { x: closures.map(o => o.time_s), y: closures.map(o => o.marker_id), mode: "markers",
      name: "Loop closure", marker: { size: 9, color: "#8449b7", symbol: "diamond" } },
  ], "Marker ID", { shapes: gapShapes(), yaxis: axis("Marker ID", { dtick: 1 }), showlegend: true,
    legend: { orientation: "h", x: 0, y: 1.20 } });
  statRows($("sync-list"), [
    ["Timestamp source", sync.timestamp_source],
    ["Camera offset", unit(sync.camera_to_imu_offset_ms, "ms")],
    ["Camera / IMU overlap", unit(sync.imu_overlap_pct, "%")],
    ["Camera jitter (interval SD)", unit(sync.camera.interval_jitter_ms, "ms", 3)],
    ["IMU jitter (interval SD)", unit(sync.imu.interval_jitter_ms, "ms", 3)],
    ["Camera / IMU gaps", `${sync.camera.gap_count} / ${sync.imu.gap_count}`],
    ["Largest camera interval", unit(sync.camera.max_gap_ms, "ms", 1)],
    ["Largest IMU interval", unit(sync.imu.max_gap_ms, "ms", 1)],
  ]);
  const rows = gr ? [
    ["Graph keyframes", String(gr.keyframes)],
    ["Accepted / rejected", `${gr.accepted} / ${gr.rejected}`],
    ["Loop closures", String(gr.loops)],
    ["Loop residual before / after", Number.isFinite(gr.loop_before_px) ?
      `${number(gr.loop_before_px)} / ${unit(gr.loop_after_px, "px")}` : "—"],
    ["Relocalization time", unit(gr.relocalization?.time_s, "s")],
    ["Relocalization position error", unit(gr.relocalization?.position_error_m, "m", 3)],
  ] : [];
  rows.push(["Marker detection", unit(run.runtime_s.detection, "s", 3)],
    ...Object.keys(run.tracks).map(key => [`${key} processing`, unit(run.runtime_s[key], "s", 3)]),
    ["Total replay", unit(run.runtime_s.total, "s")]);
  $("graph-subtitle").textContent = gr ? `${graphId} · ${run.tracks[graphId].source}` : "Offline processing stages";
  statRows($("graph-list"), rows);
  renderImu();
}

function renderImu() {
  const acceleration = signal === "accel";
  $("imu-subtitle").textContent = acceleration ? "Acceleration in m/s²" : "Angular velocity in rad/s";
  for (const button of document.querySelectorAll("[data-imu]")) button.setAttribute("aria-pressed", button.dataset.imu === signal);
  const traces = ["X", "Y", "Z"].map((axis, i) => ({
    x: run.imu.time_s, y: run.imu[signal].map(r => r[i]), name: axis, mode: "lines",
    line: { color: ["#2d65cf", "#15816f", "#a66c35"][i], width: 1.4 },
  }));
  showChart("imu-chart", traces, acceleration ? "m/s²" : "rad/s", {
    showlegend: true, legend: { orientation: "h", x: 0, y: 1.16 },
  });
}

function tableRows(headings, rows) {
  const head = node("thead");
  const header = node("tr");
  for (const value of headings) {
    const cell = node("th", value);
    cell.scope = "col";
    header.append(cell);
  }
  head.append(header);
  const body = node("tbody");
  for (const row of rows) {
    const tr = node("tr");
    const label = node("th", row[0]);
    label.scope = "row";
    tr.append(label, ...row.slice(1).map(x => node("td", x)));
    body.append(tr);
  }
  return [head, body];
}

function renderEvaluation() {
  const keys = Object.keys(run.tracks);
  const comparable = keys.includes("E0") && run.tracks.E0.metrics.ate_rmse_m !== null;
  $("evaluation-note").textContent = [
    run.odometry_fixture ? "Synthetic ground truth and injected E0 drift." : "",
    comparable ? "E0 uses the first 2 m for alignment." : "",
    "Errors use each estimator’s supported samples.",
  ].filter(Boolean).join(" ");
  $("metrics-table").replaceChildren(...tableRows(["Measure", ...keys.map(key => mapNames[key])],
    metricFields.map(([name, label, suffix, digits]) => [
      label, ...keys.map(key => unit(run.tracks[key].metrics[name], suffix, digits)),
    ])));
  const unavailable = Object.entries(run.unavailable);
  $("unavailable").hidden = !unavailable.length;
  $("unavailable").textContent = unavailable.map(([key, reason]) => `${key} · ${reason}`).join("  /  ");
  const errors = graph()?.marker_errors ?? [];
  const markerTable = node("table");
  if (errors.length) {
    markerTable.append(...tableRows(["Marker", "Position", "Orientation"], errors.map(m => [
      fmtId(m.id), unit(m.position_cm, "cm", 1), unit(m.orientation_deg, "°", 1),
    ])));
    $("marker-errors").replaceChildren(markerTable);
  } else {
    $("marker-errors").replaceChildren(node("p", "No surveyed poses for the estimated landmarks.", "muted"));
  }
  renderErrors();
}

function renderErrors() {
  for (const button of document.querySelectorAll("[data-error]")) button.setAttribute("aria-pressed", button.dataset.error === errorSignal);
  const field = errorSignal === "position_error_m" ? "error_m" : "heading_error_deg";
  const traces = Object.entries(run.tracks).flatMap(([key, track]) => {
    const dense = track[errorSignal].some(v => v !== null);
    const sparse = track.checkpoints.filter(point => Number.isFinite(point[field]));
    if (!dense && !sparse.length) return [];
    return [{
      x: dense ? run.timeline_s : sparse.map(point => point.time_s),
      y: dense ? track[errorSignal] : sparse.map(point => point[field]),
      name: key, mode: dense ? "lines" : "markers", connectgaps: false,
      marker: { color: colors[key], size: 6 },
      line: { color: colors[key], width: key === graphId ? 2.7 : 1.65 },
    }];
  });
  const title = errorSignal === "position_error_m" ? "Position error (m)" : "Heading error (°)";
  showChart("error-chart", traces, title, {
    shapes: gapShapes(), showlegend: traces.length > 0, legend: { orientation: "h", x: 0, y: 1.20 },
    ...(!traces.length ? {annotations: [{text: "No comparable reference samples",
      xref: "paper", yref: "paper", x: .5, y: .5, showarrow: false}]} : {}),
  });
}

function download(filename, data, type) {
  const url = URL.createObjectURL(new Blob([data], { type }));
  const a = node("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function csv(rows, fields) {
  const quote = value => value === null || value === undefined ? "" : `"${String(value).replaceAll('"', '""')}"`;
  return [fields.map(quote).join(","), ...rows.map(row => fields.map(field => quote(row[field])).join(","))].join("\n") + "\n";
}

function exportMetrics() {
  const rows = Object.entries(run.tracks).map(([estimator, track]) => ({ estimator, source: track.source, ...track.metrics }));
  download("metrics.csv", csv(rows, Object.keys(rows[0])), "text/csv");
}

function exportMap() {
  if (!graph()) return;
  const map = {
    frame: "room_z_up", coordinate_origin: primaryTrack().frame === "local" ? "landmark" : "survey",
    layout_id: run.layout_id, marker_size_m: run.marker_size_m, dictionary: run.dictionary,
    estimator: graphId, covariance_order: "rx ry rz tx ty tz", markers: graph().markers,
  };
  download(graph().map_path, JSON.stringify(map, null, 2), "application/json");
}

async function request(path, init) {
  const response = await fetch(path, init);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : `Request failed (HTTP ${response.status})`);
  }
  return response.json();
}

function setBusy(value, message = "") {
  busy = value;
  $("process-form").setAttribute("aria-busy", String(value));
  $("active-job").hidden = !value;
  $("active-job-message").textContent = message;
  $("workspace-status").textContent = message;
  $("process-run").disabled = value || !datasets.length;
  $("run-sample").disabled = value;
  $("empty-sample").disabled = value;
  $("dataset-zip").disabled = value;
}

function showDataset() {
  const selected = datasets.find(x => x.id === $("recording-select").value);
  $("dataset-description").textContent = selected ? [
    unit(selected.sync.duration_s, "s", 1),
    `${selected.sync.camera.samples} camera frames`,
    selected.has_calibration ? "Calibration included" : "Calibration needed",
    selected.has_odom ? "Odometry included" : "Attach odometry for E0/E1",
  ].join(" · ") : "Upload a recording to process it.";
  $("process-run").disabled = busy || !selected;
}

async function refreshDatasets(prefer) {
  const previous = prefer ?? $("recording-select").value;
  datasets = await request("/api/datasets");
  $("recording-select").replaceChildren(...datasets.map(dataset => {
    const option = node("option", dataset.name + (dataset.synthetic ? " · Synthetic" : ""));
    option.value = dataset.id;
    return option;
  }));
  if (datasets.some(dataset => dataset.id === previous)) $("recording-select").value = previous;
  showDataset();
}

function openWorkspace() {
  if (!$("workspace").open) $("workspace").showModal();
  refreshDatasets().catch(error => { $("workspace-status").textContent = error.message; });
}

async function pollJob(identifier) {
  const jobUrl = new URL(window.location.href);
  jobUrl.searchParams.set("job", identifier);
  history.replaceState(null, "", jobUrl);
  while (true) {
    const status = await request(`/api/jobs/${identifier}`);
    $("active-job-message").textContent = status.status === "queued" ? "Waiting for the current replay to finish…" : "Processing recording…";
    $("process-log").hidden = false;
    $("process-log").textContent = status.log.join("\n");
    $("process-log").scrollTop = $("process-log").scrollHeight;
    if (status.status === "failed") throw new Error(status.error);
    if (status.status === "done") {
      const result = await request(`/api/jobs/${identifier}/results.json`);
      const url = new URL(window.location.href);
      url.searchParams.set("job", identifier);
      history.replaceState(null, "", url);
      showRun(result);
      $("workspace").close();
      refreshDatasets(status.dataset_id).catch(() => {});
      return;
    }
    await new Promise(resolve => setTimeout(resolve, 600));
  }
}

async function startSample() {
  if (busy) return;
  openWorkspace();
  setBusy(true, "Generating and processing the synthetic recording…");
  try {
    const job = await request("/api/sample", { method: "POST" });
    await pollJob(job.id);
    setBusy(false);
  } catch (error) {
    setBusy(false, error.message);
  }
}

function setupServer() {
  $("view-job").addEventListener("click", openWorkspace);
  $("open-workspace").addEventListener("click", openWorkspace);
  $("empty-upload").addEventListener("click", openWorkspace);
  $("close-workspace").addEventListener("click", () => $("workspace").close());
  $("empty-sample").addEventListener("click", startSample);
  $("run-sample").addEventListener("click", startSample);
  $("recording-select").addEventListener("change", showDataset);
  $("anchor-mode").addEventListener("change", () => {
    $("saved-field").hidden = $("anchor-mode").value !== "saved";
    $("saved-field").querySelector("input").required = !$("saved-field").hidden;
  });
  $("dataset-zip").addEventListener("change", async event => {
    const file = event.target.files[0];
    if (!file || busy) return;
    const body = new FormData();
    body.append("file", file);
    setBusy(true, "Uploading and checking timestamps…");
    try {
      const dataset = await request("/api/datasets", { method: "POST", body });
      await refreshDatasets(dataset.id);
      setBusy(false, `Uploaded ${dataset.name}.`);
    } catch (error) { setBusy(false, error.message); }
    event.target.value = "";
  });
  $("process-form").addEventListener("submit", async event => {
    event.preventDefault();
    if (busy) return;
    const body = new FormData(event.target);
    const selected = body.getAll("estimator");
    if (!selected.length) { setBusy(false, "Choose at least one estimator."); return; }
    body.delete("estimator");
    body.set("estimators", selected.join(","));
    if (body.get("mode") !== "saved") body.delete("saved_map");
    for (const key of ["saved_map", "calibration", "room", "odometry"]) {
      if (!body.get(key)?.name) body.delete(key);
    }
    setBusy(true, "Processing this recording…");
    try {
      const job = await request("/api/jobs", { method: "POST", body });
      await pollJob(job.id);
      setBusy(false);
    } catch (error) { setBusy(false, error.message); }
  });

  const previous = new URLSearchParams(window.location.search).get("job");
  if (previous && /^[a-f0-9]{32}$/.test(previous)) {
    $("empty").hidden = false;
    setBusy(true, "Restoring replay…");
    pollJob(previous).then(() => setBusy(false)).catch(error => {
      setBusy(false, error.message);
      setNotice(error.message, true);
    });
  } else $("empty").hidden = false;
}

for (const button of document.querySelectorAll("[data-view], [data-open-view]")) {
  button.addEventListener("click", () => changeView(button.dataset.view ?? button.dataset.openView));
}
$("view-plan").addEventListener("click", () => { dimension = 2; renderMap(); });
$("view-3d").addEventListener("click", () => { dimension = 3; renderMap(); });
$("map-estimator").addEventListener("change", () => {
  const prior = graphId;
  graphId = $("map-estimator").value;
  layers.delete(prior);
  layers.add(graphId);
  showOverviewStats();
  renderMap();
});
$("seek").addEventListener("input", event => { stopPlayback(); updateReplay(event.target.valueAsNumber); });
$("play").addEventListener("click", togglePlayback);
$("photo-prev").addEventListener("click", () => { stopPlayback(); updateReplay(run.photos[nearestPhoto - 1].frame); });
$("photo-next").addEventListener("click", () => { stopPlayback(); updateReplay(run.photos[nearestPhoto + 1].frame); });
for (const button of document.querySelectorAll("[data-imu]")) button.addEventListener("click", () => {
  signal = button.dataset.imu; renderImu();
});
for (const button of document.querySelectorAll("[data-error]")) button.addEventListener("click", () => {
  errorSignal = button.dataset.error; renderErrors();
});
$("export-metrics").addEventListener("click", exportMetrics);
$("export-eval").addEventListener("click", exportMetrics);
$("export-map").addEventListener("click", exportMap);
$("export-observations").addEventListener("click", () => {
  const fields = ["frame", "time_s", "marker_id", "accepted", "chi2", "before_px", "after_px", "loop_closure", "reason"];
  download(`observations_${graphId.toLowerCase()}.csv`, csv(graph().observations, fields), "text/csv");
});
$("export-png").addEventListener("click", () => Plotly.downloadImage($("map"), {
  format: "png", filename: "vislam-room-map", width: 1500, height: 1050, scale: 1,
}).catch(error => setNotice(error.message, true)));

document.addEventListener("visibilitychange", () => {
  if (document.hidden) stopPlayback();
});

if (isOffline) {
  for (const button of document.querySelectorAll(".server-only")) button.hidden = true;
  showRun(JSON.parse(embedded.textContent));
} else setupServer();

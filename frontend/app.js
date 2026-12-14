/* Delhi Metro Route Planner & Statistical Analytics Frontend */

let networkData = null;
let lastPlan = null;
let activeCategory = "direct";
let metroMap = null;
let baseLayerGroup = null;
let highlightLayerGroup = null;
let outlierChart = null;
let histChart = null;
let lastAnalytics = null;

// ─── Tab Switching ──────────────────────────────────────────
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "planner" && metroMap) {
      setTimeout(() => metroMap.invalidateSize(), 120);
    }
    if (btn.dataset.tab === "analytics" && !lastAnalytics) {
      loadDemoAnalytics();
    }
    if (btn.dataset.tab === "kb") {
      loadKB();
    }
  });
});

document.querySelectorAll(".subtab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".subtab-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    activeCategory = btn.dataset.cat;
    renderRouteList();
  });
});

// ─── Map Initialization ─────────────────────────────────────
function initMap() {
  metroMap = L.map("metro-map", { zoomControl: true }).setView([28.6139, 77.2090], 11);
  L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
    attribution: "&copy; OpenStreetMap &copy; CARTO",
    maxZoom: 18,
  }).addTo(metroMap);
  baseLayerGroup = L.layerGroup().addTo(metroMap);
  highlightLayerGroup = L.layerGroup().addTo(metroMap);
}

function drawBaseNetwork() {
  baseLayerGroup.clearLayers();
  const legend = document.getElementById("line-legend");
  legend.innerHTML = "";

  networkData.lines.forEach((line) => {
    const coords = line.stops.map((s) => [s.lat, s.lon]);
    L.polyline(coords, { color: line.color, weight: 3.5, opacity: 0.72 }).addTo(baseLayerGroup);

    const item = document.createElement("div");
    item.className = "legend-item";
    item.innerHTML = `<span class="legend-swatch" style="background:${line.color}"></span><span>${line.short_name}</span>`;
    legend.appendChild(item);
  });

  networkData.stops.forEach((s) => {
    const isInterchange = s.routes.length > 1;
    const marker = L.circleMarker([s.lat, s.lon], {
      radius: isInterchange ? 6.5 : 4,
      color: isInterchange ? "#ffffff" : "#94a3b8",
      weight: isInterchange ? 2 : 1,
      fillColor: isInterchange ? "#38bdf8" : "#1e293b",
      fillOpacity: 0.95,
    }).addTo(baseLayerGroup);
    marker.bindTooltip(
      `<strong>${s.stop_name}</strong> (#${s.stop_id})${isInterchange ? " &bull; Interchange" : ""}`,
      { direction: "top" }
    );
  });
}

function highlightRouteOnMap(routeObj) {
  highlightLayerGroup.clearLayers();
  if (!routeObj) return;

  const bounds = [];
  routeObj.legs.forEach((leg) => {
    const coords = leg.stops.map((s) => [s.lat, s.lon]);
    coords.forEach((c) => bounds.push(c));
    L.polyline(coords, { color: "#ffffff", weight: 9, opacity: 0.35 }).addTo(highlightLayerGroup);
    L.polyline(coords, { color: leg.route.color, weight: 5.5, opacity: 1.0 }).addTo(highlightLayerGroup);

    leg.stops.forEach((s, idx) => {
      const isEndpoint = idx === 0 || idx === leg.stops.length - 1;
      L.circleMarker([s.lat, s.lon], {
        radius: isEndpoint ? 8 : 5,
        color: "#ffffff",
        weight: 2,
        fillColor: isEndpoint ? "#22c55e" : leg.route.color,
        fillOpacity: 1,
      })
        .bindTooltip(`<strong>${s.stop_name}</strong> (${leg.route.short_name})`)
        .addTo(highlightLayerGroup);
    });
  });

  if (routeObj.transfer_stops) {
    routeObj.transfer_stops.forEach((ts) => {
      L.circleMarker([ts.lat, ts.lon], {
        radius: 10,
        color: "#facc15",
        weight: 3,
        fillColor: "#0b1120",
        fillOpacity: 1,
      })
        .bindTooltip(`<strong>Transfer: ${ts.stop_name}</strong>`)
        .addTo(highlightLayerGroup);
    });
  }

  if (bounds.length) {
    metroMap.fitBounds(bounds, { padding: [45, 45] });
  }
}

// ─── Route Planning ─────────────────────────────────────────
async function loadNetwork() {
  const res = await fetch("/api/network");
  networkData = await res.json();

  document.getElementById("kpi-lines").textContent = networkData.stats.total_lines;
  document.getElementById("kpi-stops").textContent = networkData.stats.total_stops;
  document.getElementById("kpi-interchanges").textContent = networkData.stats.total_interchanges;
  document.getElementById("kpi-fares").textContent = networkData.stats.total_fare_rules;
  document.getElementById("kpi-night").textContent = networkData.stats.late_night_trips;

  const originSel = document.getElementById("origin-select");
  const destSel = document.getElementById("dest-select");
  const avoidSel = document.getElementById("avoid-select");

  const sortedStops = [...networkData.stops].sort((a, b) => a.stop_name.localeCompare(b.stop_name));
  sortedStops.forEach((s) => {
    const label = `${s.stop_name} (#${s.stop_id})`;
    originSel.add(new Option(label, s.stop_id));
    destSel.add(new Option(label, s.stop_id));
    avoidSel.add(new Option(label, s.stop_id));
  });

  originSel.value = "112"; // Hauz Khas
  destSel.value = "105";   // Kashmere Gate
  drawBaseNetwork();
  planRoute();
}

async function planRoute() {
  const origin_id = parseInt(document.getElementById("origin-select").value, 10);
  const dest_id = parseInt(document.getElementById("dest-select").value, 10);
  const avoidVal = document.getElementById("avoid-select").value;
  const avoid_stop_id = avoidVal ? parseInt(avoidVal, 10) : null;

  if (origin_id === dest_id) {
    document.getElementById("route-results").innerHTML =
      `<p class="empty-state">Origin and destination must be different stations.</p>`;
    return;
  }

  const res = await fetch("/api/routes/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ origin_id, dest_id, avoid_stop_id, limit: 5 }),
  });
  lastPlan = await res.json();

  document.getElementById("cnt-direct").textContent = lastPlan.direct.length;
  document.getElementById("cnt-t1").textContent = lastPlan.transfer_1.length;
  document.getElementById("cnt-t2").textContent = lastPlan.transfer_2.length;
  document.getElementById("cnt-avoid").textContent = lastPlan.avoid_stop_direct.length;

  // Auto-select first non-empty category
  if (avoid_stop_id && lastPlan.avoid_stop_direct.length) {
    activeCategory = "avoid_stop_direct";
  } else if (lastPlan.direct.length) {
    activeCategory = "direct";
  } else if (lastPlan.transfer_1.length) {
    activeCategory = "transfer_1";
  } else {
    activeCategory = "transfer_2";
  }
  document.querySelectorAll(".subtab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.cat === activeCategory);
  });

  renderRouteList();
}

function renderRouteList() {
  const container = document.getElementById("route-results");
  if (!lastPlan) return;
  const items = lastPlan[activeCategory] || [];
  if (!items.length) {
    container.innerHTML = `<p class="empty-state">No routes found in this category.</p>`;
    highlightLayerGroup.clearLayers();
    return;
  }

  container.innerHTML = "";
  items.forEach((routeObj, idx) => {
    const el = document.createElement("div");
    el.className = "route-item" + (idx === 0 ? " selected" : "");
    const legsHtml = routeObj.legs
      .map(
        (leg) =>
          `<span class="line-badge" style="background:${leg.route.color}">${leg.route.short_name}</span>`
      )
      .join(" &rarr; ");
    const transferText =
      routeObj.transfer_stops && routeObj.transfer_stops.length
        ? `Transfer via: ${routeObj.transfer_stops.map((t) => t.stop_name).join(" &rarr; ")}`
        : `Direct (${routeObj.legs[0].stop_count} stops)`;

    el.innerHTML = `
      <div class="route-top">
        <div class="leg-badges">${legsHtml}</div>
        <span class="fare-pill">&#8377;${routeObj.total_fare.toFixed(0)}</span>
      </div>
      <div class="transfer-note">${transferText}</div>
      <div class="tuple-code">Tuple: (${routeObj.raw_tuple.join(", ")})</div>
    `;
    el.addEventListener("click", () => {
      document.querySelectorAll(".route-item").forEach((c) => c.classList.remove("selected"));
      el.classList.add("selected");
      highlightRouteOnMap(routeObj);
    });
    container.appendChild(el);
  });

  highlightRouteOnMap(items[0]);
}

document.getElementById("plan-btn").addEventListener("click", planRoute);
document.getElementById("swap-btn").addEventListener("click", () => {
  const o = document.getElementById("origin-select");
  const d = document.getElementById("dest-select");
  [o.value, d.value] = [d.value, o.value];
  planRoute();
});
document.getElementById("reset-map-btn").addEventListener("click", () => {
  highlightLayerGroup.clearLayers();
  metroMap.setView([28.6139, 77.2090], 11);
});
document.querySelectorAll(".preset-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    document.getElementById("origin-select").value = chip.dataset.o;
    document.getElementById("dest-select").value = chip.dataset.d;
    document.getElementById("avoid-select").value = chip.dataset.a;
    planRoute();
  });
});

// ─── Analytics Lab (Q1) ─────────────────────────────────────
async function loadDemoAnalytics() {
  const thresh = parseFloat(document.getElementById("corr-threshold").value) || 0.9;
  const res = await fetch(`/api/analytics/demo?corr_threshold=${thresh}`);
  const data = await res.json();
  renderAnalytics(data);
}

async function uploadCsvAnalytics() {
  const fileInput = document.getElementById("csv-file");
  if (!fileInput.files.length) {
    alert("Choose a .csv file first.");
    return;
  }
  const thresh = parseFloat(document.getElementById("corr-threshold").value) || 0.9;
  const fd = new FormData();
  fd.append("file", fileInput.files[0]);
  fd.append("corr_threshold", String(thresh));
  const res = await fetch("/api/analytics/upload", { method: "POST", body: fd });
  if (!res.ok) {
    const err = await res.json();
    alert(err.detail || "Upload failed");
    return;
  }
  renderAnalytics(await res.json());
}

function renderAnalytics(data) {
  lastAnalytics = data;
  document.getElementById("outlier-col-name").textContent = data.outlier_column;
  document.getElementById("thresh-label").textContent = data.corr_threshold.toFixed(2);

  // Task 1: Missing table
  const mt = document.querySelector("#missing-table tbody");
  mt.innerHTML = data.missing_report
    .map(
      (r) =>
        `<tr><td>${r.column}</td><td>${r.missing_count}</td><td>${r.missing_pct}%</td><td>${r.imputed_median}</td></tr>`
    )
    .join("");

  // Task 2 & 3: IQR summary & before/after chart
  const b = data.outliers.before;
  const a = data.outliers.after;
  document.getElementById("iqr-summary").innerHTML = `
    <div class="pill">Bounds: <strong>[${b.lower_bound}, ${b.upper_bound}]</strong></div>
    <div class="pill">IQR: <strong>${b.iqr}</strong></div>
    <div class="pill">Outliers Before: <strong>${b.outlier_count}</strong></div>
    <div class="pill">Outliers After: <strong>${a.outlier_count}</strong></div>
    <div class="pill">Range: <strong>${b.min}..${b.max} &rarr; ${a.min}..${a.max}</strong></div>
  `;

  if (outlierChart) outlierChart.destroy();
  outlierChart = new Chart(document.getElementById("outlier-chart"), {
    type: "bar",
    data: {
      labels: data.outliers.before_histogram.labels,
      datasets: [
        {
          label: "Before IQR Capping",
          data: data.outliers.before_histogram.counts,
          backgroundColor: "rgba(239, 68, 68, 0.55)",
        },
        {
          label: "After IQR Capping",
          data: data.outliers.after_histogram.counts,
          backgroundColor: "rgba(34, 197, 94, 0.65)",
        },
      ],
    },
    options: {
      plugins: { legend: { labels: { color: "#cbd5e1" } } },
      scales: {
        x: { ticks: { color: "#94a3b8", maxRotation: 45 } },
        y: { ticks: { color: "#94a3b8" } },
      },
    },
  });

  // Task 3 & 4: Feature histogram selector
  const fSel = document.getElementById("hist-feature-select");
  fSel.innerHTML = "";
  data.feature_stats.forEach((fs) => fSel.add(new Option(fs.column, fs.column)));
  fSel.onchange = () => renderFeatureHistogram(fSel.value);
  renderFeatureHistogram(data.feature_stats[0].column);

  // Task 5: Dropped features & correlation heatmap
  const dropBox = document.getElementById("dropped-features");
  if (data.dropped_features.length) {
    dropBox.innerHTML =
      `<span>Dropped:</span>` +
      data.dropped_features.map((f) => `<span class="drop-tag">${f}</span>`).join("") +
      `<span>Retained:</span>` +
      data.retained_features.map((f) => `<span class="keep-tag">${f}</span>`).join("");
  } else {
    dropBox.innerHTML = `<span class="keep-tag">No features exceeded |r| &gt; ${data.corr_threshold}</span>`;
  }

  const cols = data.numeric_columns;
  let hHtml = `<table class="heatmap-table"><thead><tr><th></th>${cols.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>`;
  cols.forEach((c1) => {
    hHtml += `<tr><th>${c1}</th>`;
    cols.forEach((c2) => {
      const r = data.correlation_matrix[c1][c2];
      const absR = Math.abs(r);
      const bg =
        c1 === c2
          ? "rgba(56, 189, 248, 0.25)"
          : absR > data.corr_threshold
          ? "rgba(239, 68, 68, 0.45)"
          : `rgba(99, 102, 241, ${(absR * 0.45).toFixed(2)})`;
      hHtml += `<td style="background:${bg}">${r.toFixed(2)}</td>`;
    });
    hHtml += `</tr>`;
  });
  hHtml += `</tbody></table>`;
  document.getElementById("corr-heatmap").innerHTML = hHtml;

  // Clean preview table
  const thead = document.querySelector("#clean-preview-table thead");
  const tbody = document.querySelector("#clean-preview-table tbody");
  thead.innerHTML = `<tr>${data.retained_features.map((c) => `<th>${c}</th>`).join("")}</tr>`;
  tbody.innerHTML = data.clean_preview
    .map((row) => `<tr>${data.retained_features.map((c) => `<td>${row[c]}</td>`).join("")}</tr>`)
    .join("");
}

function renderFeatureHistogram(colName) {
  const fs = lastAnalytics.feature_stats.find((x) => x.column === colName);
  if (!fs) return;
  document.getElementById("feature-stat-pills").innerHTML = `
    <div class="pill">Mean: <strong>${fs.mean}</strong></div>
    <div class="pill">Median: <strong>${fs.median}</strong></div>
    <div class="pill">Manual Variance: <strong>${fs.variance}</strong></div>
    <div class="pill">Std Dev: <strong>${fs.std_dev}</strong></div>
  `;
  if (histChart) histChart.destroy();
  histChart = new Chart(document.getElementById("hist-chart"), {
    type: "bar",
    data: {
      labels: fs.histogram.labels,
      datasets: [
        {
          label: `${fs.column} Distribution`,
          data: fs.histogram.counts,
          backgroundColor: "rgba(56, 189, 248, 0.65)",
        },
      ],
    },
    options: {
      plugins: { legend: { labels: { color: "#cbd5e1" } } },
      scales: {
        x: { ticks: { color: "#94a3b8", maxRotation: 45 } },
        y: { ticks: { color: "#94a3b8" } },
      },
    },
  });
}

document.getElementById("run-demo-btn").addEventListener("click", loadDemoAnalytics);
document.getElementById("upload-csv-btn").addEventListener("click", uploadCsvAnalytics);

// ─── Knowledge Base Inspector ───────────────────────────────
async function loadKB() {
  const res = await fetch("/api/kb");
  const kb = await res.json();
  document.getElementById("kb-rules").innerHTML = kb.rules.map((r) => `<li>${r}</li>`).join("");
  document.getElementById("kb-counts").innerHTML = `
    <div class="pill">RouteHasStop facts: <strong>${kb.facts.RouteHasStop}</strong></div>
    <div class="pill">TripFare facts: <strong>${kb.facts.TripFare}</strong></div>
  `;
  document.querySelector("#kb-fares-table tbody").innerHTML = kb.sample_trip_fare
    .map((f) => `<tr><td>${f.route_id}</td><td>${f.origin_id}</td><td>${f.dest_id}</td><td>&#8377;${f.fare}</td></tr>`)
    .join("");
}

// Boot
initMap();
loadNetwork();

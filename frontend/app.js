/* DMRC Transit Studio — Interactive Frontend */

let networkData = null;
let routeColorMap = {};
let lastPlan = null;
let activeCategory = "direct";
let selectedLineFilter = null;

let originId = 112;      // Hauz Khas
let destId = 105;        // Kashmere Gate
let avoidId = null;

let metroMap = null;
let baseLayerGroup = null;
let highlightLayerGroup = null;
let isDarkMap = false;

let outlierChart = null;
let histChart = null;
let lastAnalytics = null;

// ─── Top Navigation ─────────────────────────────────────────
document.querySelectorAll(".nav-pill").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-pill").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".view-panel").forEach((p) => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
    if (btn.dataset.tab === "planner" && metroMap) {
      setTimeout(() => metroMap.invalidateSize(), 100);
    }
    if (btn.dataset.tab === "analytics" && !lastAnalytics) {
      loadDemoAnalytics();
    }
    if (btn.dataset.tab === "kb") {
      loadKB();
    }
  });
});

document.getElementById("theme-toggle").addEventListener("click", () => {
  isDarkMap = !isDarkMap;
  const stage = document.querySelector(".map-stage");
  stage.classList.toggle("dark-tiles", isDarkMap);
  stage.classList.toggle("light-tiles", !isDarkMap);
  document.getElementById("theme-label").textContent = isDarkMap ? "Light Map" : "Dark Map";
});

document.querySelectorAll(".cat-tab").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".cat-tab").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    activeCategory = btn.dataset.cat;
    renderRouteList();
  });
});

// ─── Map Initialization (Watermark-Free OpenStreetMap) ──────
function initMap() {
  const stage = document.querySelector(".map-stage");
  stage.classList.add("light-tiles");

  metroMap = L.map("metro-map", { zoomControl: false }).setView([28.6139, 77.2090], 11);
  L.control.zoom({ position: "bottomright" }).addTo(metroMap);

  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "&copy; OpenStreetMap contributors",
    maxZoom: 18,
  }).addTo(metroMap);

  baseLayerGroup = L.layerGroup().addTo(metroMap);
  highlightLayerGroup = L.layerGroup().addTo(metroMap);
}

function drawBaseNetwork() {
  baseLayerGroup.clearLayers();
  const legend = document.getElementById("line-legend");
  legend.innerHTML = "";

  const allBtn = document.createElement("button");
  allBtn.className = "line-filter-btn" + (selectedLineFilter === null ? " active" : "");
  allBtn.textContent = "All Lines";
  allBtn.onclick = () => {
    selectedLineFilter = null;
    drawBaseNetwork();
  };
  legend.appendChild(allBtn);

  networkData.lines.forEach((line) => {
    const dim = selectedLineFilter !== null && selectedLineFilter !== line.route_id;
    const coords = line.stops.map((s) => [s.lat, s.lon]);
    L.polyline(coords, {
      color: line.color,
      weight: dim ? 2 : 4,
      opacity: dim ? 0.2 : 0.85,
    }).addTo(baseLayerGroup);

    const btn = document.createElement("button");
    btn.className = "line-filter-btn" + (selectedLineFilter === line.route_id ? " active" : "");
    btn.innerHTML = `<span class="dot-sm" style="background:${line.color}"></span><span>${line.short_name}</span>`;
    btn.onclick = () => {
      selectedLineFilter = selectedLineFilter === line.route_id ? null : line.route_id;
      drawBaseNetwork();
    };
    legend.appendChild(btn);
  });

  networkData.stops.forEach((s) => {
    const onFilteredLine =
      selectedLineFilter === null || s.routes.includes(selectedLineFilter);
    const isInterchange = s.routes.length > 1;
    const primaryColor = routeColorMap[s.routes[0]] || "#0f172a";

    const marker = L.circleMarker([s.lat, s.lon], {
      radius: isInterchange ? 6.5 : 4.2,
      color: isInterchange ? "#0f172a" : "#ffffff",
      weight: isInterchange ? 2.2 : 1.5,
      fillColor: isInterchange ? "#ffffff" : primaryColor,
      fillOpacity: onFilteredLine ? 1 : 0.25,
      opacity: onFilteredLine ? 1 : 0.25,
    }).addTo(baseLayerGroup);

    marker.bindTooltip(
      `<strong>${s.stop_name}</strong>${isInterchange ? " &middot; Interchange" : ""}`,
      { direction: "top", offset: [0, -6] }
    );

    const popupEl = document.createElement("div");
    popupEl.className = "station-popup";
    popupEl.innerHTML = `
      <h4>${s.stop_name}</h4>
      <div class="sp-id">ID #${s.stop_id} &middot; ${s.routes.length} line${s.routes.length > 1 ? "s" : ""}</div>
      <div class="sp-actions">
        <button class="sp-btn" data-act="origin">Origin</button>
        <button class="sp-btn" data-act="dest">Dest</button>
        <button class="sp-btn" data-act="avoid">Avoid</button>
      </div>
    `;
    popupEl.querySelectorAll(".sp-btn").forEach((b) => {
      b.onclick = () => {
        if (b.dataset.act === "origin") setStation("origin", s.stop_id);
        if (b.dataset.act === "dest") setStation("dest", s.stop_id);
        if (b.dataset.act === "avoid") setStation("avoid", s.stop_id);
        metroMap.closePopup();
        if (originId && destId && originId !== destId) planRoute();
      };
    });
    marker.bindPopup(popupEl);
  });
}

function highlightRouteOnMap(routeObj) {
  highlightLayerGroup.clearLayers();
  const hud = document.getElementById("route-hud");
  if (!routeObj) {
    hud.classList.add("hidden");
    return;
  }

  const totalStops = routeObj.legs.reduce((acc, l) => acc + l.stop_count, 0);
  const estMins = totalStops * 3 + routeObj.transfers * 5;
  document.getElementById("hud-fare").innerHTML = `&#8377;${routeObj.total_fare.toFixed(0)}`;
  document.getElementById("hud-time").textContent = `${estMins} min`;
  document.getElementById("hud-stops").textContent = String(totalStops);
  document.getElementById("hud-transfers").textContent = String(routeObj.transfers);
  hud.classList.remove("hidden");

  const bounds = [];
  routeObj.legs.forEach((leg) => {
    const coords = leg.stops.map((s) => [s.lat, s.lon]);
    coords.forEach((c) => bounds.push(c));
    L.polyline(coords, { color: "#0f172a", weight: 9, opacity: 0.25 }).addTo(highlightLayerGroup);
    L.polyline(coords, { color: leg.route.color, weight: 6, opacity: 1 }).addTo(highlightLayerGroup);

    leg.stops.forEach((s, idx) => {
      const isStart = idx === 0;
      const isEnd = idx === leg.stops.length - 1;
      L.circleMarker([s.lat, s.lon], {
        radius: isStart || isEnd ? 8 : 4.5,
        color: "#0f172a",
        weight: 2,
        fillColor: isStart ? "#16a34a" : isEnd ? "#dc2626" : "#ffffff",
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
        color: "#0f172a",
        weight: 3,
        fillColor: "#facc15",
        fillOpacity: 1,
      })
        .bindTooltip(`<strong>Transfer: ${ts.stop_name}</strong>`)
        .addTo(highlightLayerGroup);
    });
  }

  if (bounds.length) {
    metroMap.fitBounds(bounds, { padding: [55, 55] });
  }
}

// ─── Searchable Station Comboboxes ──────────────────────────
function stationById(id) {
  return networkData?.stops.find((s) => s.stop_id === id) || null;
}

function setStation(kind, id) {
  const s = id ? stationById(id) : null;
  if (kind === "origin") {
    originId = id;
    document.getElementById("origin-input").value = s ? s.stop_name : "";
  } else if (kind === "dest") {
    destId = id;
    document.getElementById("dest-input").value = s ? s.stop_name : "";
  } else if (kind === "avoid") {
    avoidId = id;
    document.getElementById("avoid-input").value = s ? s.stop_name : "";
    document.getElementById("clear-avoid-btn").classList.toggle("hidden", !id);
  }
}

function wireCombobox(inputId, dropdownId, kind) {
  const input = document.getElementById(inputId);
  const dd = document.getElementById(dropdownId);

  function populate(filterText) {
    if (!networkData) return;
    const q = filterText.trim().toLowerCase();
    const matches = networkData.stops
      .filter((s) => !q || s.stop_name.toLowerCase().includes(q) || String(s.stop_id).includes(q))
      .sort((a, b) => a.stop_name.localeCompare(b.stop_name))
      .slice(0, 18);

    dd.innerHTML = "";
    matches.forEach((s) => {
      const item = document.createElement("div");
      item.className = "combo-opt";
      const dots = s.routes
        .map((rid) => `<span class="dot-sm" style="background:${routeColorMap[rid] || "#64748b"}"></span>`)
        .join("");
      item.innerHTML = `<span class="combo-opt-name">${s.stop_name}</span><span class="combo-dots">${dots}</span>`;
      item.onmousedown = (e) => {
        e.preventDefault();
        setStation(kind, s.stop_id);
        dd.classList.remove("open");
      };
      dd.appendChild(item);
    });
    dd.classList.toggle("open", matches.length > 0);
  }

  input.addEventListener("focus", () => {
    input.select();
    populate("");
  });
  input.addEventListener("input", () => populate(input.value));
  input.addEventListener("blur", () => {
    setTimeout(() => dd.classList.remove("open"), 120);
    if (kind === "avoid" && !input.value.trim()) {
      setStation("avoid", null);
    }
  });
}

// ─── Route Planning ─────────────────────────────────────────
async function loadNetwork() {
  const res = await fetch("/api/network");
  networkData = await res.json();
  networkData.lines.forEach((l) => {
    routeColorMap[l.route_id] = l.color;
  });

  const st = networkData.stats;
  document.getElementById("network-meta").textContent =
    `${st.total_lines} lines · ${st.total_stops} stations · ${st.total_fare_rules} fares`;

  wireCombobox("origin-input", "origin-dropdown", "origin");
  wireCombobox("dest-input", "dest-dropdown", "dest");
  wireCombobox("avoid-input", "avoid-dropdown", "avoid");

  setStation("origin", originId);
  setStation("dest", destId);
  drawBaseNetwork();
  planRoute();
}

async function planRoute() {
  if (!originId || !destId || originId === destId) {
    document.getElementById("route-results").innerHTML =
      `<div class="empty-msg">Choose two different stations to calculate routes.</div>`;
    return;
  }

  const res = await fetch("/api/routes/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      origin_id: originId,
      dest_id: destId,
      avoid_stop_id: avoidId,
      limit: 5,
    }),
  });
  lastPlan = await res.json();

  document.getElementById("cnt-direct").textContent = lastPlan.direct.length;
  document.getElementById("cnt-t1").textContent = lastPlan.transfer_1.length;
  document.getElementById("cnt-t2").textContent = lastPlan.transfer_2.length;
  document.getElementById("cnt-avoid").textContent = lastPlan.avoid_stop_direct.length;

  if (avoidId && lastPlan.avoid_stop_direct.length) {
    activeCategory = "avoid_stop_direct";
  } else if (lastPlan.direct.length) {
    activeCategory = "direct";
  } else if (lastPlan.transfer_1.length) {
    activeCategory = "transfer_1";
  } else {
    activeCategory = "transfer_2";
  }

  document.querySelectorAll(".cat-tab").forEach((b) => {
    b.classList.toggle("active", b.dataset.cat === activeCategory);
  });
  renderRouteList();
}

function buildTimelineHtml(routeObj) {
  let html = `<div class="timeline">`;
  routeObj.legs.forEach((leg, i) => {
    html += `
      <div class="tl-leg">
        <div class="tl-bar-col">
          <span class="tl-node" style="border-color:${leg.route.color}"></span>
          <span class="tl-stroke" style="background:${leg.route.color}"></span>
          <span class="tl-node" style="border-color:${leg.route.color}"></span>
        </div>
        <div class="tl-body">
          <div class="tl-stop">${leg.from_stop.stop_name}</div>
          <div class="tl-sub">${leg.route.short_name} Line &middot; ${leg.stop_count} stops &middot; &#8377;${leg.fare.toFixed(0)}</div>
          <div class="tl-stop">${leg.to_stop.stop_name}</div>
        </div>
      </div>
    `;
    if (i < routeObj.legs.length - 1 && routeObj.transfer_stops && routeObj.transfer_stops[i]) {
      html += `<div class="tl-transfer">&#8644; Change at ${routeObj.transfer_stops[i].stop_name}</div>`;
    }
  });
  html += `</div>`;
  return html;
}

function renderRouteList() {
  const container = document.getElementById("route-results");
  if (!lastPlan) return;
  const items = lastPlan[activeCategory] || [];
  if (!items.length) {
    container.innerHTML = `<div class="empty-msg">No ${activeCategory.replace(/_/g, " ")} routes available for this query.</div>`;
    highlightRouteOnMap(null);
    return;
  }

  container.innerHTML = "";
  items.forEach((routeObj, idx) => {
    const totalStops = routeObj.legs.reduce((acc, l) => acc + l.stop_count, 0);
    const estMins = totalStops * 3 + routeObj.transfers * 5;
    const el = document.createElement("div");
    el.className = "route-card" + (idx === 0 ? " selected" : "");

    const legsHtml = routeObj.legs
      .map((leg) => {
        const isLight = leg.route.short_name === "Yellow";
        return `<span class="line-tag ${isLight ? "light-text" : ""}" style="background:${leg.route.color}">${leg.route.short_name}</span>`;
      })
      .join(`<span class="rc-arrow">&rarr;</span>`);

    el.innerHTML = `
      <div class="rc-header">
        <div class="rc-lines">${legsHtml}</div>
        <div class="rc-meta">
          <span class="rc-time">${estMins} min</span>
          <span class="rc-fare">&#8377;${routeObj.total_fare.toFixed(0)}</span>
        </div>
      </div>
      ${buildTimelineHtml(routeObj)}
      <div class="rc-tuple">(${routeObj.raw_tuple.join(", ")})</div>
    `;

    el.addEventListener("click", () => {
      document.querySelectorAll(".route-card").forEach((c) => c.classList.remove("selected"));
      el.classList.add("selected");
      highlightRouteOnMap(routeObj);
    });
    container.appendChild(el);
  });

  highlightRouteOnMap(items[0]);
}

document.getElementById("plan-btn").addEventListener("click", planRoute);
document.getElementById("swap-btn").addEventListener("click", () => {
  const oldO = originId;
  setStation("origin", destId);
  setStation("dest", oldO);
  planRoute();
});
document.getElementById("clear-avoid-btn").addEventListener("click", () => {
  setStation("avoid", null);
  planRoute();
});
document.getElementById("reset-map-btn").addEventListener("click", () => {
  highlightRouteOnMap(null);
  metroMap.setView([28.6139, 77.2090], 11);
});
document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    setStation("origin", parseInt(chip.dataset.o, 10));
    setStation("dest", parseInt(chip.dataset.d, 10));
    setStation("avoid", chip.dataset.a ? parseInt(chip.dataset.a, 10) : null);
    planRoute();
  });
});

// ─── Analytics Lab (Q1) ─────────────────────────────────────
async function loadDemoAnalytics() {
  const thresh = parseFloat(document.getElementById("corr-threshold").value) || 0.9;
  const res = await fetch(`/api/analytics/demo?corr_threshold=${thresh}`);
  renderAnalytics(await res.json());
}

document.getElementById("csv-file").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  document.getElementById("csv-file-label").textContent = file.name;
  const thresh = parseFloat(document.getElementById("corr-threshold").value) || 0.9;
  const fd = new FormData();
  fd.append("file", file);
  fd.append("corr_threshold", String(thresh));
  const res = await fetch("/api/analytics/upload", { method: "POST", body: fd });
  if (!res.ok) {
    const err = await res.json();
    alert(err.detail || "Upload failed");
    return;
  }
  renderAnalytics(await res.json());
});
document.getElementById("run-demo-btn").addEventListener("click", () => {
  document.getElementById("csv-file").value = "";
  document.getElementById("csv-file-label").textContent = "Upload CSV…";
  loadDemoAnalytics();
});
document.getElementById("corr-threshold").addEventListener("change", loadDemoAnalytics);

function renderSvgBoxplot(before, after) {
  const lo = Math.min(before.min, after.min);
  const hi = Math.max(before.max, after.max);
  const span = hi - lo || 1;
  const sx = (v) => 70 + ((v - lo) / span) * 410;

  const row = (label, st, y, color) => `
    <text x="4" y="${y + 4}" font-size="11" fill="#64748b" font-family="Inter">${label}</text>
    <line x1="${sx(st.min)}" y1="${y}" x2="${sx(st.max)}" y2="${y}" stroke="#94a3b8" stroke-width="1.5"/>
    <rect x="${sx(st.q1)}" y="${y - 9}" width="${Math.max(4, sx(st.q3) - sx(st.q1))}" height="18" rx="3" fill="${color}" fill-opacity="0.22" stroke="${color}" stroke-width="1.8"/>
    <line x1="${sx(st.median)}" y1="${y - 9}" x2="${sx(st.median)}" y2="${y + 9}" stroke="${color}" stroke-width="2.2"/>
    ${(st.outliers || []).map((o) => `<circle cx="${sx(o)}" cy="${y}" r="3" fill="#dc2626"/>`).join("")}
  `;

  return `
    <svg viewBox="0 0 500 78" width="100%" height="78">
      ${row("Before", before, 22, "#dc2626")}
      ${row("After", after, 54, "#15803d")}
    </svg>
  `;
}

function renderAnalytics(data) {
  lastAnalytics = data;
  document.getElementById("outlier-col-name").textContent = data.outlier_column;
  document.getElementById("thresh-label").textContent = data.corr_threshold.toFixed(2);

  const totalMissing = data.missing_report.reduce((s, r) => s + r.missing_count, 0);
  document.getElementById("analytics-kpis").innerHTML = `
    <div class="summary-tile"><span>Dataset Rows</span><strong>${data.row_count}</strong></div>
    <div class="summary-tile"><span>Values Imputed</span><strong>${totalMissing}</strong></div>
    <div class="summary-tile"><span>Outliers Capped</span><strong>${data.outliers.before.outlier_count} &rarr; ${data.outliers.after.outlier_count}</strong></div>
    <div class="summary-tile"><span>Features Pruned</span><strong>${data.dropped_features.length} / ${data.numeric_columns.length}</strong></div>
  `;

  document.querySelector("#missing-table tbody").innerHTML = data.missing_report
    .map(
      (r) =>
        `<tr><td>${r.column}</td><td>${r.missing_count}</td><td>${r.missing_pct}%</td><td>${r.imputed_median}</td></tr>`
    )
    .join("");

  document.getElementById("boxplot-svg-wrap").innerHTML = renderSvgBoxplot(
    data.outliers.before,
    data.outliers.after
  );

  if (outlierChart) outlierChart.destroy();
  outlierChart = new Chart(document.getElementById("outlier-chart"), {
    type: "bar",
    data: {
      labels: data.outliers.before_histogram.labels,
      datasets: [
        { label: "Before", data: data.outliers.before_histogram.counts, backgroundColor: "rgba(220, 38, 38, 0.45)", borderRadius: 3 },
        { label: "After", data: data.outliers.after_histogram.counts, backgroundColor: "rgba(21, 128, 61, 0.65)", borderRadius: 3 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { labels: { color: "#334155", boxWidth: 10 } } },
      scales: {
        x: { ticks: { color: "#64748b", font: { size: 10 } }, grid: { display: false } },
        y: { ticks: { color: "#64748b", font: { size: 10 } }, grid: { color: "#f1f5f9" } },
      },
    },
  });

  const fSel = document.getElementById("hist-feature-select");
  fSel.innerHTML = "";
  data.feature_stats.forEach((fs) => fSel.add(new Option(fs.column, fs.column)));
  fSel.onchange = () => renderFeatureHistogram(fSel.value);
  renderFeatureHistogram(data.feature_stats[0].column);

  const dropBox = document.getElementById("dropped-features");
  dropBox.innerHTML =
    (data.dropped_features.length
      ? `<span>Dropped:</span>` + data.dropped_features.map((f) => `<span class="badge-drop">${f}</span>`).join("")
      : `<span class="badge-keep">No collinear features dropped</span>`) +
    `<span>Retained:</span>` +
    data.retained_features.map((f) => `<span class="badge-keep">${f}</span>`).join("");

  const cols = data.numeric_columns;
  let hHtml = `<table class="heatmap-table"><thead><tr><th></th>${cols.map((c) => `<th>${c.slice(0, 8)}</th>`).join("")}</tr></thead><tbody>`;
  cols.forEach((c1) => {
    hHtml += `<tr><th>${c1.slice(0, 10)}</th>`;
    cols.forEach((c2) => {
      const r = data.correlation_matrix[c1][c2];
      const absR = Math.abs(r);
      const bg =
        c1 === c2
          ? "#e2e8f0"
          : absR > data.corr_threshold
          ? "#fecaca"
          : `rgba(15, 98, 254, ${(absR * 0.25).toFixed(2)})`;
      hHtml += `<td style="background:${bg}" title="${c1} vs ${c2}: r = ${r}">${r.toFixed(2)}</td>`;
    });
    hHtml += `</tr>`;
  });
  hHtml += `</tbody></table>`;
  document.getElementById("corr-heatmap").innerHTML = hHtml;

  document.querySelector("#clean-preview-table thead").innerHTML =
    `<tr>${data.retained_features.map((c) => `<th>${c}</th>`).join("")}</tr>`;
  document.querySelector("#clean-preview-table tbody").innerHTML = data.clean_preview
    .map((row) => `<tr>${data.retained_features.map((c) => `<td>${row[c]}</td>`).join("")}</tr>`)
    .join("");
}

function renderFeatureHistogram(colName) {
  const fs = lastAnalytics.feature_stats.find((x) => x.column === colName);
  if (!fs) return;
  document.getElementById("feature-stat-pills").innerHTML = `
    <div class="metric-chip">Mean <strong>${fs.mean}</strong></div>
    <div class="metric-chip">Median <strong>${fs.median}</strong></div>
    <div class="metric-chip">Variance <strong>${fs.variance}</strong></div>
    <div class="metric-chip">Std Dev <strong>${fs.std_dev}</strong></div>
  `;
  if (histChart) histChart.destroy();
  histChart = new Chart(document.getElementById("hist-chart"), {
    type: "bar",
    data: {
      labels: fs.histogram.labels,
      datasets: [{ label: fs.column, data: fs.histogram.counts, backgroundColor: "#0f172a", borderRadius: 3 }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: "#64748b", font: { size: 10 } }, grid: { display: false } },
        y: { ticks: { color: "#64748b", font: { size: 10 } }, grid: { color: "#f1f5f9" } },
      },
    },
  });
}

// ─── Knowledge Base View ────────────────────────────────────
async function loadKB() {
  const res = await fetch("/api/kb");
  const kb = await res.json();
  document.getElementById("kb-counts").innerHTML = `
    <div class="metric-chip">RouteHasStop <strong>${kb.facts.RouteHasStop}</strong></div>
    <div class="metric-chip">TripFare <strong>${kb.facts.TripFare}</strong></div>
  `;
  document.getElementById("kb-rules").innerHTML = kb.rules
    .map((r) => {
      const [head, body] = r.split("<=");
      return `<div class="code-rule-item"><span class="code-rule-head">${head.trim()}</span> &lt;=<br/>&nbsp;&nbsp;${body.trim()}</div>`;
    })
    .join("");
  document.querySelector("#kb-fares-table tbody").innerHTML = kb.sample_trip_fare
    .map((f) => `<tr><td>${f.route_id}</td><td>${f.origin_id}</td><td>${f.dest_id}</td><td>&#8377;${f.fare}</td></tr>`)
    .join("");
}

initMap();
loadNetwork();

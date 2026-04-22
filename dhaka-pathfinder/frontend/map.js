const API = "http://127.0.0.1:5001";

const MAP_CENTER = [23.742, 90.386];
const MAP_ZOOM   = 15;

let map, routeLayers = [], safetyLayers = [], safetyVisible = false;
let srcMarker = null, dstMarker = null;
let allEdges = null;

// ── Custom pin icons ───────────────────────────────────────────────────────
function makePin(color, letter) {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="42" viewBox="0 0 32 42">
    <path d="M16 0C7.2 0 0 7.2 0 16c0 11.2 16 26 16 26s16-14.8 16-26C32 7.2 24.8 0 16 0z"
          fill="${color}" stroke="#fff" stroke-width="2.5"/>
    <circle cx="16" cy="16" r="7" fill="#fff"/>
    <text x="16" y="20.5" text-anchor="middle" font-size="10" font-weight="800"
          fill="${color}" font-family="system-ui,sans-serif">${letter}</text>
  </svg>`;
  return L.divIcon({ html: svg, iconSize:[32,42], iconAnchor:[16,42], popupAnchor:[0,-44], className:"" });
}

const srcIcon = makePin("#2563eb", "A");
const dstIcon = makePin("#dc2626", "B");

// ── Map init ───────────────────────────────────────────────────────────────
function initMap() {
  map = L.map("map").setView(MAP_CENTER, MAP_ZOOM);
  L.tileLayer("https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png", {
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors © <a href="https://carto.com/attributions">CARTO</a>',
    subdomains: "abcd",
    maxZoom: 19,
  }).addTo(map);
}

// ── Markers ────────────────────────────────────────────────────────────────
function placeMarkers(coords, srcName, dstName) {
  if (srcMarker) map.removeLayer(srcMarker);
  if (dstMarker) map.removeLayer(dstMarker);
  srcMarker = L.marker(coords[0], { icon: srcIcon, zIndexOffset: 1000 })
    .bindPopup(`<b>Start</b><br>${srcName}`).addTo(map);
  dstMarker = L.marker(coords[coords.length - 1], { icon: dstIcon, zIndexOffset: 1000 })
    .bindPopup(`<b>End</b><br>${dstName}`).addTo(map);
}

// ── Rank-based color palette ───────────────────────────────────────────────
// Rank 1-2: greens, rank 3+: distinct colors so routes are clearly separated
const RANK_COLORS = [
  "#15803d",  // 1 – deep green   (best)
  "#22c55e",  // 2 – bright green
  "#eab308",  // 3 – amber
  "#f97316",  // 4 – orange
  "#ef4444",  // 5 – red
  "#8b5cf6",  // 6 – purple
  "#6b7280",  // 7 – grey
];

function rankColor(rank, _total) {
  return RANK_COLORS[Math.min(rank - 1, RANK_COLORS.length - 1)];
}

// ── Route drawing ──────────────────────────────────────────────────────────
function clearRoutes() {
  routeLayers.forEach(l => map.removeLayer(l));
  routeLayers = [];
}

function drawRoutes(results, srcName, dstName) {
  clearRoutes();

  const found = Object.values(results).filter(r => r.found);
  const totalRanks = found.length;

  // Draw worst → best so best renders on top
  const entries = Object.entries(results).sort((a, b) => b[1].rank - a[1].rank);

  entries.forEach(([, r]) => {
    if (!r.found || !r.path_coords?.length) return;
    const isBest = r.rank === 1;
    const color  = rankColor(r.rank, totalRanks);

    const line = L.polyline(r.path_coords, {
      color,
      weight:    isBest ? 9 : Math.max(4, 7 - r.rank),
      opacity:   isBest ? 1.0 : Math.max(0.45, 0.88 - r.rank * 0.08),
      dashArray: isBest ? null : (r.rank > 3 ? "6 5" : null),
      lineCap:   "round",
      lineJoin:  "round",
    });

    line.bindTooltip(
      `<b style="color:${color}">${r.algo_label}</b> — Rank <b>${r.rank_label}</b><br>
       Cost: ${r.total_cost} &nbsp;|&nbsp; ${r.dist_km} km<br>
       Time: ${r.time_min} min &nbsp;|&nbsp; Risk: ${r.risk_score}<br>
       Nodes expanded: <b>${r.nodes_expanded}</b> &nbsp;|&nbsp; ${r.compute_time_ms} ms`,
      { sticky: true, className: "route-tip" }
    );

    line.addTo(map);
    routeLayers.push(line);

    // Intermediate node dots (skip first and last — those are A/B markers)
    const midCoords = r.path_coords.slice(1, -1);
    const midNames  = r.path_names  ? r.path_names.slice(1, -1) : [];
    midCoords.forEach((coord, idx) => {
      const dot = L.circleMarker(coord, {
        radius:      isBest ? 5 : 3,
        color:       "#001f5b",
        fillColor:   "#001f5b",
        fillOpacity: isBest ? 0.85 : 0.45,
        weight:      isBest ? 2 : 1,
        opacity:     isBest ? 1.0 : 0.5,
      });
      const name = midNames[idx] || "";
      const tip  = name
        ? `<b>${name}</b><br>(${coord[0].toFixed(5)}, ${coord[1].toFixed(5)})`
        : `(${coord[0].toFixed(5)}, ${coord[1].toFixed(5)})`;
      dot.bindTooltip(tip, { sticky: true });
      dot.addTo(map);
      routeLayers.push(dot);
    });
  });

  // Fit bounds to best route and place A/B markers
  const best = Object.values(results).find(r => r.rank === 1);
  if (best?.path_coords?.length >= 2) {
    placeMarkers(best.path_coords, srcName, dstName);
    map.fitBounds(L.polyline(best.path_coords).getBounds(), { padding: [60, 60] });
  }

  updateStats(results);
}

// ── Stats bar ──────────────────────────────────────────────────────────────
function updateStats(results) {
  const bestKey = Object.keys(results).find(k => results[k].rank === 1);
  const best = results[bestKey];
  if (!best) return;

  document.getElementById("stat-algo").textContent    = best.algo_label;
  document.getElementById("stat-dist").textContent    = best.dist_km + " km";
  document.getElementById("stat-time").textContent    = best.time_min + " min";
  document.getElementById("stat-risk").textContent    = best.risk_score;
  document.getElementById("stat-nodes").textContent   = best.nodes_expanded;
  document.getElementById("stat-compute").textContent = best.compute_time_ms + " ms";
  document.getElementById("route-stats").classList.remove("hidden");
}

// ── Road safety layer ──────────────────────────────────────────────────────
async function loadEdges() {
  if (allEdges) return allEdges;
  const r = await fetch(`${API}/edges`);
  allEdges = await r.json();
  return allEdges;
}

function clearSafety() {
  safetyLayers.forEach(l => map.removeLayer(l));
  safetyLayers = [];
}

async function toggleSafetyLayer() {
  safetyVisible = document.getElementById("safety-toggle").checked;
  document.getElementById("safety-legend").classList.toggle("hidden", !safetyVisible);
  if (!safetyVisible) { clearSafety(); return; }

  toast("Loading road safety overlay…");
  const edges = await loadEdges();
  const night = document.getElementById("btn-night").classList.contains("active");
  _drawSafety(edges, night);
  toast("Safety overlay on");
}

function _drawSafety(edges, night) {
  clearSafety();
  edges.forEach(e => {
    const risk  = night ? e.night_risk : e.base_risk;
    const color = risk <= 2 ? "#22c55e" : risk <= 4 ? "#f97316" : "#ef4444";
    const l = L.polyline(e.coords, { color, weight: 3, opacity: 0.28 });
    l.bindTooltip(`${e.road_type} · ${e.lighting} · risk ${risk}`, { sticky: true });
    l.addTo(map);
    safetyLayers.push(l);
  });
}

function refreshSafety() {
  if (!safetyVisible || !allEdges) return;
  const night = document.getElementById("btn-night").classList.contains("active");
  _drawSafety(allEdges, night);
}

initMap();

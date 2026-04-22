async function loadNodes() {
  try {
    const resp = await fetch(`${API}/nodes`);
    const nodes = await resp.json();
    const src = document.getElementById("source-select");
    const dst = document.getElementById("dest-select");
    nodes.forEach((name, i) => {
      src.add(new Option(name, name, i === 0, i === 0));
      dst.add(new Option(name, name, i === 3, i === 3));
    });
    toast(`${nodes.length} locations loaded`);
  } catch {
    toast("Backend not reachable — run: python backend/app.py");
  }
}

const CONGESTION_LEVELS = [
  { label: "Late Night",     multiplier: "0.7×", color: "#6b7280", hours: h => h <= 6  || h >= 23 },
  { label: "Morning Rush",   multiplier: "2.5×", color: "#dc2626", hours: h => h >= 7  && h <= 10 },
  { label: "Midday",         multiplier: "1.4×", color: "#d97706", hours: h => h >= 11 && h <= 16 },
  { label: "Evening Rush",   multiplier: "3.0×", color: "#b91c1c", hours: h => h >= 17 && h <= 20 },
  { label: "Winding Down",   multiplier: "1.2×", color: "#92400e", hours: h => h >= 21 && h <= 22 },
];

function updateHour(val) {
  const h = parseInt(val);
  document.getElementById("hv").textContent = String(h).padStart(2, "0") + ":00";
  const level = CONGESTION_LEVELS.find(l => l.hours(h));
  const badge = document.getElementById("congestion-badge");
  badge.textContent = `${level.label} — ${level.multiplier}`;
  badge.style.background = level.color + "18";
  badge.style.borderColor = level.color + "55";
  badge.style.color = level.color;
}

function setContext(mode) {
  const night = mode === "night";
  document.getElementById("btn-day").classList.toggle("active", !night);
  document.getElementById("btn-night").classList.toggle("active", night);
  const g = document.getElementById("gamma");
  const gv = document.getElementById("gv");
  g.value = night ? 5 : 1;
  gv.textContent = g.value;
  refreshSafety();
}

function isNightMode() {
  return document.getElementById("btn-night").classList.contains("active");
}

async function runAlgorithms() {
  const source = document.getElementById("source-select").value;
  const dest   = document.getElementById("dest-select").value;
  if (!source || !dest) return;
  if (source === dest) { toast("Source and destination must differ"); return; }

  const btn = document.getElementById("run-btn");
  btn.disabled = true;
  document.getElementById("run-icon").textContent = "";
  document.getElementById("run-label").textContent = "Running…";
  toast("Running all 7 algorithms…");

  try {
    const resp = await fetch(`${API}/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source, destination: dest,
        night_mode: isNightMode(),
        alpha:   +document.getElementById("alpha").value,
        beta:    +document.getElementById("beta").value,
        gamma:   +document.getElementById("gamma").value,
        epsilon: +document.getElementById("epsilon").value,
        hour:    +document.getElementById("hour").value,
      }),
    });

    if (!resp.ok) {
      const err = await resp.json();
      toast("Error: " + (err.error || resp.statusText));
      return;
    }

    const results = await resp.json();
    drawRoutes(results, source, dest);
    renderTable(results);
    toast("Done. Hover any route on the map for details.");
  } catch (e) {
    toast("Request failed: " + e.message);
  } finally {
    btn.disabled = false;
    document.getElementById("run-icon").textContent = "▶";
    document.getElementById("run-label").textContent = "Run Simulation";
  }
}

function toast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.remove("show"), 3500);
}

loadNodes();
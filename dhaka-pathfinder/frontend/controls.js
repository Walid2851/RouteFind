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
        alpha: +document.getElementById("alpha").value,
        beta:  +document.getElementById("beta").value,
        gamma: +document.getElementById("gamma").value,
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
const BENCH_ORDER = ["bfs", "dfs", "greedy", "ucs", "ids", "astar"];

async function runBenchmark() {
  const runs = parseInt(document.getElementById("bench-runs").value) || 100;
  const btn  = document.getElementById("bench-btn");
  btn.disabled = true;
  btn.textContent = "Running…";
  toast(`Running benchmark — ${runs} route pairs…`);

  try {
    const resp = await fetch(`${API}/benchmark`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        runs,
        night_mode: isNightMode(),
        alpha:   +document.getElementById("alpha").value,
        beta:    +document.getElementById("beta").value,
        gamma:   +document.getElementById("gamma").value,
        epsilon: +document.getElementById("epsilon").value,
        hour:    +document.getElementById("hour").value,
      }),
    });

    if (!resp.ok) { toast("Benchmark failed"); return; }
    const data = await resp.json();
    renderBenchmark(data);
    document.getElementById("bench-results").classList.remove("hidden");
    toast(`Benchmark done — ${data.total_runs} runs completed`);
  } catch (e) {
    toast("Benchmark error: " + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Benchmark";
  }
}

function renderBenchmark(data) {
  const algos = data.algorithms;

  // Find best value per metric (for highlighting)
  const best = {
    win_pct:          Math.max(...BENCH_ORDER.map(k => algos[k].win_pct)),
    avg_cost:         Math.min(...BENCH_ORDER.map(k => algos[k].avg_cost)),
    avg_nodes:        Math.min(...BENCH_ORDER.map(k => algos[k].avg_nodes)),
    avg_time_ms:      Math.min(...BENCH_ORDER.map(k => algos[k].avg_time_ms)),
    optimality_ratio: Math.min(...BENCH_ORDER.map(k => algos[k].optimality_ratio)),
  };

  const METRICS = [
    ["Found rate (%)",     k => algos[k].found_pct,         null],
    ["Win rate (%)",       k => algos[k].win_pct,           "win_pct"],
    ["Avg cost",           k => algos[k].avg_cost,          "avg_cost"],
    ["Avg nodes expanded", k => algos[k].avg_nodes,         "avg_nodes"],
    ["Avg compute (ms)",   k => algos[k].avg_time_ms,       "avg_time_ms"],
    ["Optimality ratio",   k => algos[k].optimality_ratio,  "optimality_ratio"],
  ];

  let html = `
    <div class="bench-header">
      Benchmark Results &mdash; <span>${data.total_runs} runs</span>
      <span class="bench-note">Optimality ratio: 1.00 = always optimal &nbsp;|&nbsp; lower is better</span>
    </div>
    <table><thead><tr><th class="row-hdr">Metric</th>`;

  BENCH_ORDER.forEach(k => {
    const a = algos[k];
    const dot = `<span class="algo-dot" style="background:${a.color}"></span>`;
    html += `<th>${dot}${a.label}</th>`;
  });
  html += `</tr></thead><tbody>`;

  METRICS.forEach(([label, fn, metric]) => {
    html += `<tr><td class="row-hdr">${label}</td>`;
    BENCH_ORDER.forEach(k => {
      const val     = fn(k);
      const isBest  = metric && val === best[metric];
      html += `<td${isBest ? ' class="best-col"' : ""}>${val}</td>`;
    });
    html += `</tr>`;
  });

  html += `</tbody></table>`;
  document.getElementById("bench-table").innerHTML = html;
}

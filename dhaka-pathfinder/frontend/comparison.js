const ALGO_ORDER = ["bfs", "dfs", "greedy", "ucs", "ids", "astar", "wastar"];

const ALGO_INFO = {
  bfs:    { name: "BFS",         optimal: "✗ No",        note: "Fewest hops, ignores cost" },
  dfs:    { name: "DFS",         optimal: "✗ No",        note: "Deep-first, not optimal"   },
  greedy: { name: "Greedy BFS",  optimal: "✗ No",        note: "h(n) only, fast"           },
  ucs:    { name: "UCS",         optimal: "✓ Yes",       note: "g(n) only, no heuristic"   },
  ids:    { name: "IDS",         optimal: "✓ Yes*",      note: "DFS + depth iteration"     },
  astar:  { name: "A*",          optimal: "✓ Guaranteed",note: "g+h, admissible H3"        },
  wastar: { name: "Weighted A*", optimal: "~ Near only", note: "w·h(n), trades guarantee"  },
};

const ROWS = [
  ["Rank",            r => rankBadge(r.rank, r.rank_label)],
  ["Total cost",      r => r.found && r.total_cost != null ? r.total_cost : "—"],
  ["Distance (km)",   r => r.found ? r.dist_km    : "—"],
  ["Time (min)",      r => r.found ? r.time_min   : "—"],
  ["Risk score",      r => r.found ? r.risk_score : "—"],
  ["Nodes expanded",  r => r.nodes_expanded],
  ["Compute (ms)",    r => r.compute_time_ms],
  ["Path found",      r => r.found ? "✓" : "✗ timeout"],
  ["Optimal",         (_, k) => ALGO_INFO[k].optimal],
  ["Strategy",        (_, k) => ALGO_INFO[k].note],
];

function rankBadge(rank, label) {
  const cls = rank === 1 ? "r1" : rank === 2 ? "r2" : rank === 3 ? "r3" : "rn";
  return `<span class="rbadge ${cls}">${label}</span>`;
}

function renderTable(results) {
  const totalRanks = Object.values(results).filter(r => r.found).length;
  let html = `<table><thead><tr><th class="row-hdr">Metric</th>`;

  ALGO_ORDER.forEach(k => {
    const r    = results[k];
    const info = ALGO_INFO[k];
    const dotColor = r?.found ? rankColor(r.rank, totalRanks) : "#9ca3af";
    const dot  = `<span class="algo-dot" style="background:${dotColor}"></span>`;
    const tag  = k === "astar"
      ? `<br><span class="rec-tag">Recommended</span>`
      : (r?.rank === 1 ? `<br><span class="win-tag">Ranked #1</span>` : "");
    const cls  = k === "astar" ? ' class="astar-hdr"' : (r?.rank === 1 ? ' class="rank1-hdr"' : "");
    html += `<th${cls}>${dot}${info.name}${tag}</th>`;
  });
  html += `</tr></thead><tbody>`;

  ROWS.forEach(([label, fn]) => {
    html += `<tr><td class="row-hdr">${label}</td>`;
    ALGO_ORDER.forEach(k => {
      const r = results[k];
      const val = r ? fn(r, k) : "—";
      const best = r?.rank === 1;
      html += `<td${best ? ' class="best-col"' : ""}>${val}</td>`;
    });
    html += `</tr>`;
  });

  html += `</tbody></table>`;
  document.getElementById("comparison-table").innerHTML = html;
}
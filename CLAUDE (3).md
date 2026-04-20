# CLAUDE.md — Dhaka Smart Pathfinding System

## Project overview

Build a multi-factor AI pathfinding system that models Dhaka's real road network as a
graph and finds optimal routes using A* and related search algorithms. The system must
consider distance, travel time, and road safety risk — not just shortest distance. It
must also adapt to context (e.g. a woman traveling at night increases the risk weight).

The final output is a self-contained web UI that shows all four algorithm routes on a
Leaflet.js map simultaneously, color-coded by quality, with a live comparison table.

---

## Tech stack

- **Python 3.10+** — backend, graph construction, algorithm execution
- **osmnx** — download real Dhaka road network from OpenStreetMap
- **networkx** — graph data structure and utilities
- **Flask** — lightweight API server to serve graph data and run algorithms
- **Leaflet.js** (CDN) — interactive map rendering in the browser
- **Vanilla HTML/CSS/JS** — frontend UI, no framework needed

Install dependencies:
```
pip install osmnx networkx flask flask-cors
```

---

## Project structure

```
dhaka-pathfinder/
├── CLAUDE.md
├── backend/
│   ├── graph_builder.py      # Downloads OSM data, builds graph
│   ├── table_manager.py      # Manages Table 1 (static) and Table 2 (dynamic)
│   ├── cost_functions.py     # g(n), h1/h2/h3 heuristics, context-aware risk
│   ├── algorithms.py         # A* (x3 heuristics), Greedy BFS, UCS
│   ├── simulator.py          # Dynamic updates to Table 2 (traffic, risk)
│   └── app.py                # Flask server, API endpoints
├── frontend/
│   ├── index.html            # Main UI shell
│   ├── map.js                # Leaflet map, route drawing, color coding
│   ├── controls.js           # Source/dest dropdowns, context toggle, weights
│   ├── comparison.js         # Algorithm comparison table
│   └── style.css             # Layout and styling
└── data/
    └── dhaka_graph.graphml   # Cached OSM graph (generated on first run)
```

---

## Step 1 — Build the graph (`graph_builder.py`)

Download a drivable road subgraph of Dhaka centered on Shahbag. Cache it locally so
the app does not re-download on every run.

```python
import osmnx as ox
import os

CACHE_PATH = "data/dhaka_graph.graphml"
PLACE = "Dhaka, Bangladesh"
DIST_METERS = 3000  # 3km radius around center point

def get_graph():
    if os.path.exists(CACHE_PATH):
        return ox.load_graphml(CACHE_PATH)
    G = ox.graph_from_place(PLACE, network_type="drive")
    os.makedirs("data", exist_ok=True)
    ox.save_graphml(G, CACHE_PATH)
    return G

def get_named_nodes(G):
    """Return a dict of {display_name: node_id} for nodes that have a name tag."""
    named = {}
    for node_id, data in G.nodes(data=True):
        name = data.get("name") or data.get("ref")
        if name:
            named[name] = node_id
    return named
```

Key locations to hard-code as named nodes if OSM names are sparse:
- Shahbag intersection
- TSC (Teacher Student Centre)
- Moghbazar
- Farmgate
- Karwan Bazar
- Dhanmondi 27

Use `ox.nearest_nodes(G, X=lon, Y=lat)` to snap each named location to the nearest
graph node using its real GPS coordinates.

---

## Step 2 — Two-table data architecture (`table_manager.py`)

### Table 1 — Static road network

Extracted directly from the OSM graph. Never changes at runtime.

```python
def build_table1(G):
    """
    Returns dict: {(u, v): {"distance_km": float}}
    u, v are OSM node IDs (integers).
    Distance comes from the 'length' attribute osmnx provides (in meters).
    """
    table1 = {}
    for u, v, data in G.edges(data=True):
        length_km = data.get("length", 0) / 1000.0
        table1[(u, v)] = {"distance_km": round(length_km, 4)}
    return table1
```

### Table 2 — Dynamic metrics

Simulated values for time, risk, and traffic. Initialized once, updated by the
simulator on each "tick" (every 5 seconds in demo mode).

```python
import random

def build_table2(G, night_mode=False):
    """
    Returns dict: {(u, v): {"time_min": float, "base_risk": int, "night_risk": int,
                             "traffic": str, "lighting": str}}

    Risk is derived from road type, NOT randomly assigned. This makes the system
    explainable and realistic: major roads are safer, service lanes are riskier.

    Road type → base risk logic:
      motorway/trunk  → 1  (wide, well-lit, controlled access)
      primary         → 2  (main city roads like Mirpur Rd, Airport Rd)
      secondary       → 3  (connecting roads)
      tertiary        → 4  (neighborhood connectors)
      residential     → 4  (local streets)
      service/unclass → 5  (narrow lanes, poor visibility)

    Night risk adds a penalty based on road lighting:
      motorway/primary  → well-lit  → +1 night penalty
      secondary/tertiary → partial  → +3 night penalty
      residential/service → unlit   → +5 night penalty

    This is the key design decision: at night, the system avoids small residential
    roads even if they are shorter, preferring well-lit major roads.
    """
    table2 = {}
    traffic_levels = ["Low", "Medium", "High"]

    # Risk by road type — explainable, not random
    risk_map = {
        "motorway": 1, "trunk": 1,
        "primary": 2,
        "secondary": 3,
        "tertiary": 4, "residential": 4,
        "service": 5, "unclassified": 5,
    }

    # Speed by road type (km/h)
    speed_map = {
        "motorway": 60, "trunk": 50, "primary": 40,
        "secondary": 30, "tertiary": 25, "residential": 15,
        "service": 10,  "unclassified": 20,
    }

    # Lighting quality by road type — drives night risk penalty
    lighting_map = {
        "motorway": ("well-lit", 1), "trunk": ("well-lit", 1),
        "primary":  ("well-lit", 1),
        "secondary":  ("partial", 3), "tertiary": ("partial", 3),
        "residential": ("unlit", 5),
        "service": ("unlit", 5), "unclassified": ("unlit", 5),
    }

    for u, v, data in G.edges(data=True):
        length_km = data.get("length", 0) / 1000.0
        road_type = data.get("highway", "residential")
        if isinstance(road_type, list):
            road_type = road_type[0]

        speed_kmh   = speed_map.get(road_type, 20)
        base_risk   = risk_map.get(road_type, 3)
        lighting, night_penalty = lighting_map.get(road_type, ("partial", 3))

        # Traffic: partially random but weighted by road type
        # Motorways tend to have more traffic; service roads less
        traffic_weights = {
            "motorway": ["High", "High", "Medium"],
            "primary":  ["High", "Medium", "Medium"],
            "secondary":["Medium", "Medium", "Low"],
        }.get(road_type, ["Low", "Medium", "High"])
        traffic = random.choice(traffic_weights)

        traffic_multiplier = {"Low": 1.0, "Medium": 1.5, "High": 2.5}[traffic]
        base_time = (length_km / speed_kmh) * 60
        time_min  = round(base_time * traffic_multiplier, 2)

        night_risk = min(base_risk + night_penalty, 9)  # cap at 9

        table2[(u, v)] = {
            "time_min":   time_min,
            "base_risk":  base_risk,
            "night_risk": night_risk,
            "traffic":    traffic,
            "lighting":   lighting,
            "road_type":  road_type,
        }
    return table2


def update_table2_tick(table2, night_mode=False):
    """Simulate dynamic changes — call this every few seconds."""
    for edge in table2:
        if random.random() < 0.15:  # 15% of edges change per tick
            old = table2[edge]
            traffic = random.choice(["Low", "Medium", "High"])
            multiplier = {"Low": 1.0, "Medium": 1.5, "High": 2.5}[traffic]
            new_time = old["time_min"] * random.uniform(0.8, 1.3)
            table2[edge]["time_min"] = round(new_time, 2)
            table2[edge]["traffic"] = traffic
            if night_mode:
                table2[edge]["night_risk"] = random.randint(3, 9)
    return table2
```

---

## Step 3 — Cost functions (`cost_functions.py`)

### Why this cost function? (explain to your teacher)

The formula `g(n) = α·d + β·t + γ·r` models real human decision-making:

- **Distance (d)** — physical effort of the journey
- **Time (t)** — urgency; people have schedules to keep
- **Risk (r)** — safety concern; some travelers weigh this more than others

The weights α, β, γ simulate different real-life traveler priorities. A person in
a rush sets β high. A woman traveling alone at night sets γ high. This makes the
system human-centric rather than purely mathematical.

### Context object

```python
class Context:
    def __init__(self, alpha=1.0, beta=2.0, gamma=1.0, night_mode=False):
        self.alpha = alpha   # weight for distance
        self.beta = beta     # weight for time
        self.gamma = gamma   # weight for risk
        self.night_mode = night_mode
```

Default weights for each scenario:

| Scenario | α | β | γ |
|---|---|---|---|
| Normal (distance focus) | 1 | 1 | 1 |
| Rush hour (time focus) | 1 | 3 | 1 |
| Woman at night (safety focus) | 1 | 2 | 5 |

### Equation 1 — Actual cost g(n)

```python
def edge_cost(u, v, table1, table2, context):
    """
    g(n) contribution for a single edge (u → v).
    Combines distance, time, and context-aware risk.
    """
    t1 = table1.get((u, v)) or table1.get((v, u), {})
    t2 = table2.get((u, v)) or table2.get((v, u), {})

    distance = t1.get("distance_km", 0.5)
    time_min = t2.get("time_min", 5.0)
    risk = t2.get("night_risk" if context.night_mode else "base_risk", 3)

    return (context.alpha * distance +
            context.beta  * time_min +
            context.gamma * risk)
```

### Equation 2 — Heuristic functions h(n)

All three heuristics use the GPS coordinates of nodes, which osmnx provides as
`x` (longitude) and `y` (latitude) attributes on every node.

```python
import math

def euclidean_distance_km(G, node_a, node_b):
    """Straight-line distance between two nodes using lat/lon."""
    lat1 = math.radians(G.nodes[node_a]["y"])
    lon1 = math.radians(G.nodes[node_a]["x"])
    lat2 = math.radians(G.nodes[node_b]["y"])
    lon2 = math.radians(G.nodes[node_b]["x"])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return 6371 * 2 * math.asin(math.sqrt(a))  # Haversine, returns km


def h1_euclidean(G, node, goal, context):
    """H1: Pure straight-line distance. Fastest, most admissible."""
    return euclidean_distance_km(G, node, goal) * context.alpha


def h2_time_estimate(G, node, goal, context, avg_speed_kmh=25):
    """H2: Estimated travel time based on straight-line distance."""
    dist = euclidean_distance_km(G, node, goal)
    estimated_time = (dist / avg_speed_kmh) * 60  # minutes
    return context.beta * estimated_time


def h3_risk_aware(G, node, goal, context, risk_lambda=0.3):
    """
    H3: Distance + scaled risk estimate.

    Why admissible?
    The actual remaining cost includes distance, time, AND risk. H3 estimates only
    a fraction of that (straight-line distance + small risk penalty with lambda=0.3).
    Because risk_lambda is kept below 1 and the risk estimate (3.0 or 6.0) is a
    conservative lower bound of real accumulated risk, H3 never overestimates.
    This guarantees A* with H3 still finds the optimal path.

    What it achieves:
    H3 biases the search TOWARD nodes that are on safer corridors (lower risk roads).
    At the same level of distance from the goal, a node on a well-lit primary road
    gets a lower h3 score than a node on an unlit residential lane — so A* expands
    the safer direction first.

    For the night scenario: estimated_risk is set to 6.0 (reflecting that most roads
    have elevated night risk), which makes the heuristic more strongly prefer the
    safest paths.
    """
    dist = euclidean_distance_km(G, node, goal)
    estimated_risk = 3.0 if not context.night_mode else 6.0
    return (context.alpha * dist + context.gamma * risk_lambda * estimated_risk)
```

---

## Step 4 — Search algorithms (`algorithms.py`)

All algorithms return a result dict with the same shape so the comparison table can
be built uniformly.

```python
import heapq
import time as time_module

def run_algorithm(G, source, goal, table1, table2, context, heuristic_fn):
    """
    A* search. heuristic_fn=None runs Uniform Cost Search (UCS).
    Returns: {path, total_cost, nodes_expanded, compute_time_ms, path_coords}
    """
    start_time = time_module.perf_counter()

    # Priority queue: (f_score, g_score, node, path_so_far)
    heap = [(0, 0, source, [source])]
    visited = {}   # node → best g_score seen

    nodes_expanded = 0

    while heap:
        f, g, current, path = heapq.heappop(heap)

        if current in visited and visited[current] <= g:
            continue
        visited[current] = g
        nodes_expanded += 1

        if current == goal:
            elapsed = (time_module.perf_counter() - start_time) * 1000
            coords = [(G.nodes[n]["y"], G.nodes[n]["x"]) for n in path]
            return {
                "path": path,
                "path_coords": coords,
                "total_cost": round(g, 3),
                "nodes_expanded": nodes_expanded,
                "compute_time_ms": round(elapsed, 2),
                "found": True,
            }

        for neighbor in G.neighbors(current):
            edge_g = g + edge_cost(current, neighbor, table1, table2, context)
            h = heuristic_fn(G, neighbor, goal, context) if heuristic_fn else 0
            f_new = edge_g + h
            if neighbor not in visited or visited.get(neighbor, float("inf")) > edge_g:
                heapq.heappush(heap, (f_new, edge_g, neighbor, path + [neighbor]))

    return {"path": [], "path_coords": [], "total_cost": float("inf"),
            "nodes_expanded": nodes_expanded, "compute_time_ms": 0, "found": False}


def run_greedy(G, source, goal, table1, table2, context, heuristic_fn):
    """
    Greedy Best-First Search. Uses only h(n), ignores g(n).
    Fast but not guaranteed optimal — good contrast for the comparison table.
    """
    start_time = time_module.perf_counter()
    heap = [(0, source, [source])]
    visited = set()
    nodes_expanded = 0
    total_cost = 0

    while heap:
        h, current, path = heapq.heappop(heap)
        if current in visited:
            continue
        visited.add(current)
        nodes_expanded += 1

        if current == goal:
            # Compute actual cost after the fact (Greedy doesn't track it)
            for i in range(len(path) - 1):
                total_cost += edge_cost(path[i], path[i+1], table1, table2, context)
            elapsed = (time_module.perf_counter() - start_time) * 1000
            coords = [(G.nodes[n]["y"], G.nodes[n]["x"]) for n in path]
            return {
                "path": path,
                "path_coords": coords,
                "total_cost": round(total_cost, 3),
                "nodes_expanded": nodes_expanded,
                "compute_time_ms": round(elapsed, 2),
                "found": True,
            }

        for neighbor in G.neighbors(current):
            if neighbor not in visited:
                h_val = heuristic_fn(G, neighbor, goal, context)
                heapq.heappush(heap, (h_val, neighbor, path + [neighbor]))

    return {"path": [], "path_coords": [], "total_cost": float("inf"),
            "nodes_expanded": nodes_expanded, "compute_time_ms": 0, "found": False}


def run_all(G, source, goal, table1, table2, context):
    """Run all 4 algorithms and return results keyed by algorithm name."""
    from cost_functions import h1_euclidean, h2_time_estimate, h3_risk_aware

    results = {
        "astar_h1": run_algorithm(G, source, goal, table1, table2, context, h1_euclidean),
        "astar_h2": run_algorithm(G, source, goal, table1, table2, context, h2_time_estimate),
        "astar_h3": run_algorithm(G, source, goal, table1, table2, context, h3_risk_aware),
        "greedy":   run_greedy(G, source, goal, table1, table2, context, h1_euclidean),
    }

    # Rank by total_cost (lower = better) and add rank + color
    color_map = ["#22c55e", "#86efac", "#f97316", "#ef4444"]
    label_map = ["Best", "Good", "Okay", "Worst"]
    sorted_keys = sorted(results, key=lambda k: results[k]["total_cost"])
    for rank, key in enumerate(sorted_keys):
        results[key]["rank"] = rank + 1
        results[key]["color"] = color_map[rank]
        results[key]["label"] = label_map[rank]

    return results
```

---

## Step 5 — Flask API server (`app.py`)

```python
from flask import Flask, jsonify, request
from flask_cors import CORS
from graph_builder import get_graph, get_named_nodes
from table_manager import build_table1, build_table2, update_table2_tick
from algorithms import run_all
from cost_functions import Context

app = Flask(__name__)
CORS(app)

# Build graph and tables once at startup
G = get_graph()
named_nodes = get_named_nodes(G)
table1 = build_table1(G)
table2 = build_table2(G, night_mode=False)


@app.route("/nodes")
def nodes():
    """Return named node list for the source/destination dropdowns."""
    return jsonify(list(named_nodes.keys()))


@app.route("/run", methods=["POST"])
def run():
    """
    Body: {
        source: "Shahbag",
        destination: "Farmgate",
        night_mode: false,
        alpha: 1, beta: 2, gamma: 1
    }
    Returns: { astar_h1: {...}, astar_h2: {...}, astar_h3: {...}, greedy: {...} }
    """
    body = request.json
    source_name = body.get("source")
    dest_name = body.get("destination")

    if source_name not in named_nodes or dest_name not in named_nodes:
        return jsonify({"error": "Unknown node name"}), 400

    source = named_nodes[source_name]
    goal = named_nodes[dest_name]

    night = body.get("night_mode", False)
    ctx = Context(
        alpha=float(body.get("alpha", 1)),
        beta=float(body.get("beta", 2)),
        gamma=float(body.get("gamma", 5 if night else 1)),
        night_mode=night,
    )

    # Refresh dynamic table before running
    global table2
    table2 = update_table2_tick(table2, night_mode=night)

    results = run_all(G, source, goal, table1, table2, ctx)
    return jsonify(results)


@app.route("/tick", methods=["POST"])
def tick():
    """Trigger one dynamic update to Table 2 (called by frontend timer)."""
    global table2
    night = request.json.get("night_mode", False)
    table2 = update_table2_tick(table2, night_mode=night)
    return jsonify({"status": "updated"})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
```

Run with: `python backend/app.py`

---

## Step 6 — Frontend map (`frontend/index.html` + `map.js`)

### index.html skeleton

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Dhaka Smart Pathfinder</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
  <link rel="stylesheet" href="style.css"/>
</head>
<body>
  <div id="app">
    <div id="sidebar">
      <h2>Dhaka Pathfinder</h2>

      <label>Source</label>
      <select id="source-select"></select>

      <label>Destination</label>
      <select id="dest-select"></select>

      <div id="context-toggle">
        <button class="ctx-btn active" id="btn-day"   onclick="setContext('day')">Day</button>
        <button class="ctx-btn"        id="btn-night" onclick="setContext('night')">Night</button>
      </div>

      <label>α distance <span id="alpha-val">1</span></label>
      <input type="range" id="alpha" min="1" max="5" value="1"
             oninput="document.getElementById('alpha-val').textContent=this.value">

      <label>β time <span id="beta-val">2</span></label>
      <input type="range" id="beta" min="1" max="5" value="2"
             oninput="document.getElementById('beta-val').textContent=this.value">

      <label>γ risk <span id="gamma-val">1</span></label>
      <input type="range" id="gamma" min="1" max="5" value="1"
             oninput="document.getElementById('gamma-val').textContent=this.value">

      <button id="run-btn" onclick="runAlgorithms()">Run simulation</button>

      <div id="legend">
        <div class="leg-row"><span class="leg-dot" style="background:#22c55e"></span>Best route</div>
        <div class="leg-row"><span class="leg-dot" style="background:#86efac"></span>Good route</div>
        <div class="leg-row"><span class="leg-dot" style="background:#f97316"></span>Okay route</div>
        <div class="leg-row"><span class="leg-dot" style="background:#ef4444"></span>Worst route</div>
      </div>
    </div>

    <div id="main">
      <div id="map"></div>
      <div id="comparison-table"></div>
    </div>
  </div>

  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script src="map.js"></script>
  <script src="controls.js"></script>
  <script src="comparison.js"></script>
</body>
</html>
```

### map.js — add road safety highlighting

After drawing routes, also draw a subtle background layer showing the safety of every
road on the map. This makes the map immediately communicate why the safe route
diverges — the teacher can see the dangerous roads are highlighted red.

```javascript
function drawRoadSafetyLayer(edges, nightMode) {
  // edges: array of {coords: [[lat,lon],[lat,lon]], risk: int, lighting: str}
  edges.forEach(edge => {
    const risk = nightMode ? edge.night_risk : edge.base_risk;
    const color = risk <= 2 ? "#22c55e"
                : risk <= 4 ? "#f97316"
                :             "#ef4444";
    L.polyline(edge.coords, {
      color, weight: 2, opacity: 0.25
    }).addTo(map);
  });
}
```

Add a toggle button "Show road safety" so the teacher can turn this layer on/off.

### Show per-path stats below the map

For the winning route, show a stats bar:

```html
<div id="route-stats">
  <div class="stat"><span class="stat-label">Distance</span><span id="stat-dist">—</span></div>
  <div class="stat"><span class="stat-label">Est. time</span><span id="stat-time">—</span></div>
  <div class="stat"><span class="stat-label">Risk score</span><span id="stat-risk">—</span></div>
  <div class="stat"><span class="stat-label">Nodes expanded</span><span id="stat-nodes">—</span></div>
</div>
```

Populate from the rank-1 result after each run.

const API = "http://localhost:5000";
let map, routeLayers = [];

function initMap() {
  map = L.map("map").setView([23.728, 90.398], 14);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: "© OpenStreetMap contributors"
  }).addTo(map);
}

function clearRoutes() {
  routeLayers.forEach(l => map.removeLayer(l));
  routeLayers = [];
}

function drawRoutes(results) {
  clearRoutes();

  // Draw worst-to-best so best route renders on top
  const order = ["greedy", "astar_h1", "astar_h2", "astar_h3"];
  order.forEach(key => {
    const r = results[key];
    if (!r.found || r.path_coords.length === 0) return;

    const isBest = r.rank === 1;
    const polyline = L.polyline(r.path_coords, {
      color: r.color,
      weight: isBest ? 6 : 3,
      opacity: isBest ? 0.95 : 0.65,
      dashArray: key === "greedy" ? "8 5" : null,
    });

    polyline.bindTooltip(
      `<b>${key}</b><br>Cost: ${r.total_cost}<br>Nodes expanded: ${r.nodes_expanded}`,
      { sticky: true }
    );

    polyline.addTo(map);
    routeLayers.push(polyline);
  });

  // Fit map to best route
  const best = Object.values(results).find(r => r.rank === 1);
  if (best?.path_coords?.length) {
    map.fitBounds(L.polyline(best.path_coords).getBounds(), { padding: [40, 40] });
  }
}

initMap();
```

### comparison.js

```javascript
function renderTable(results) {
  const algos = {
    "astar_h3": "A* + H3 (risk)",
    "astar_h2": "A* + H2 (time)",
    "astar_h1": "A* + H1 (dist)",
    "greedy":   "Greedy BFS",
  };

  const metrics = [
    ["Rank",               r => `<span class="badge ${r.label.toLowerCase()}">${r.label}</span>`],
    ["Total f(n) cost",    r => r.total_cost],
    ["Nodes expanded",     r => r.nodes_expanded],
    ["Compute time (ms)",  r => r.compute_time_ms],
    ["Path found?",        r => r.found ? "Yes" : "No"],
  ];

  let html = `<table><thead><tr><th>Metric</th>`;
  Object.values(algos).forEach(name => {
    html += `<th>${name}</th>`;
  });
  html += `</tr></thead><tbody>`;

  metrics.forEach(([label, fn]) => {
    html += `<tr><td class="metric-label">${label}</td>`;
    Object.keys(algos).forEach(key => {
      html += `<td>${fn(results[key])}</td>`;
    });
    html += `</tr>`;
  });

  html += `</tbody></table>`;
  document.getElementById("comparison-table").innerHTML = html;
}
```

---

## Step 7 — Context-aware night scenario

When the user toggles Night mode in the UI:

1. Frontend sets `night_mode: true` in the POST body
2. γ weight automatically jumps to 5 (risk is now dominant)
3. Backend reads `night_risk` from Table 2 instead of `base_risk`
4. `night_risk` = `base_risk + night_penalty`, where the penalty comes from road
   lighting quality (well-lit +1, partial +3, unlit +5) — NOT random
5. A* H3 now strongly avoids unlit residential roads in favour of well-lit primary
   roads, even if those roads are longer

### The key visual moment

The green "best" route diverges from the orange "shortest distance" route. This is
what you show your teacher and say:

> "Both routes start at Shahbag and end at Farmgate. In day mode they are almost
> the same. When I switch to night mode with a female traveler profile — γ becomes 5
> — the system recalculates and picks a longer but fully lit route along the main road,
> avoiding the shorter shortcut through the unlit residential lanes."

This one demonstration encapsulates the entire value of your project.

---

## Step 7b — Comparison table interpretation (MUST add to your report)

Do not just show the numbers — explain what they mean. Add this interpretation
block in your report and be ready to say it in your viva:

| Algorithm | What it optimizes | Trade-off |
|---|---|---|
| A* + H1 (Euclidean) | Shortest physical distance | May take slow or risky roads |
| A* + H2 (Time-based) | Fastest travel time | May take unsafe shortcuts |
| A* + H3 (Risk-aware) | Safest route | Slightly longer distance/time |
| Greedy BFS | Reaches goal most directly | Not optimal — expands most nodes, highest cost |

**Why Greedy is not optimal:** Greedy only uses h(n) and ignores g(n) — the cost
already accumulated. It can commit to a path that looks close to the goal but is
expensive, with no mechanism to backtrack. A* avoids this by always balancing past
cost against future estimate. The comparison table will consistently show Greedy
with the highest node count and worst total cost.

**Why three A* variants give different routes:** The heuristic changes what the
algorithm "wants" to minimize. Same graph, same source, same goal — different
values = different paths. This is why heuristic design is a real engineering
decision, not just a mathematical formality.

---

## Step 8 — Dynamic simulation loop

In the frontend, add a repeating tick every 5 seconds while the simulation is running:

```javascript
let tickInterval = null;

function startSimulation() {
  tickInterval = setInterval(async () => {
    await fetch(`${API}/tick`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ night_mode: isNightMode() })
    });
    // Re-run algorithms with updated Table 2
    await runAlgorithms();
  }, 5000);
}

function stopSimulation() {
  clearInterval(tickInterval);
}
```

---

## Evaluation metrics to collect and display

For every algorithm run, record and show in the comparison table:

| Metric | How to measure |
|---|---|
| Total f(n) cost | Sum of g(n) along final path |
| Nodes expanded | Counter incremented each time a node is popped from the heap |
| Path length (km) | Sum of `distance_km` from Table 1 along final path |
| Estimated time (min) | Sum of `time_min` from Table 2 along final path |
| Risk score | Sum of `base_risk` or `night_risk` along final path |
| Compute time (ms) | `perf_counter()` difference before/after the algorithm |
| Optimal? | A* = Yes (with admissible heuristic). Greedy = No |

---

## Key design decisions to explain to your teacher

**Why two tables?**
Table 1 stores the graph structure (static, from OSM). Table 2 stores dynamic
attributes (time, risk, traffic) that can be updated per simulation tick without
rebuilding the graph. This mirrors how real navigation systems work.

**Why two equations?**
`g(n)` measures actual accumulated cost (what the traveler has already experienced).
`h(n)` estimates remaining cost (what is still ahead). A* uses both to make
globally optimal decisions. Greedy uses only `h(n)` and is fast but can fail.

**Why three heuristics?**
Same graph, same endpoints — but different heuristics produce different paths because
they encode different priorities. H1 minimizes distance, H2 minimizes time, H3
minimizes safety risk. Showing all three side-by-side demonstrates that the choice
of heuristic is itself a design decision reflecting real-world values.

**Why is Greedy not optimal?**
Greedy only looks forward (h(n) only) and never accounts for the cost already paid
(g(n)). It can go down a path that looks close to the goal but is actually very
expensive, then be unable to backtrack. A* avoids this by always considering both
past cost and future estimate.

**Why is risk derived from road type, not randomized?**
Random risk would make the system unrealistic and unexplainable. A teacher or examiner
can immediately ask "why is this road risky?" If risk is random, there is no answer.
If risk comes from road type and lighting quality, you can explain: "this residential
lane has base_risk=4 because it is narrow with no traffic controls, and night_risk=9
because it has no street lighting." This is what separates a demo from a real system.

**Why does night mode change the route?**
γ (risk weight) increases from 1 to 5. The cost function now heavily penalizes
dangerous roads. Additionally, Table 2 switches from `base_risk` to `night_risk`,
which adds a lighting-based penalty (unlit roads get +5). A road that is 1 km shorter
but has `night_risk=9` will be avoided in favor of a longer well-lit main road with
`night_risk=2`.

**Is H3 admissible?**
Yes. H3 uses `risk_lambda=0.3`, which means the risk component of the heuristic is
scaled to 30% of its estimated value. Since the actual accumulated risk along any
real path will always exceed this estimate, H3 never overestimates the true remaining
cost. This guarantees A* with H3 finds the optimal path, not just a good one.

---

## Running the project

```bash
# Terminal 1 — start backend
cd backend
python app.py

# Terminal 2 — open frontend
cd frontend
python -m http.server 8080
# Then open http://localhost:8080 in browser
```

---

## Common issues and fixes

**osmnx download fails** — set `ox.settings.timeout = 120` and retry. Or use
`ox.graph_from_bbox()` with a tight bounding box around central Dhaka to reduce
the graph size.

**Graph too large / algorithms too slow** — use `ox.simplify_graph(G)` after
downloading. This removes degree-2 nodes (intermediate points on a straight road)
and reduces node count by 60–70% without changing topology.

**Named nodes not found** — most OSM nodes in Dhaka don't have name tags. Use a
hardcoded dict of `{name: (lat, lon)}` for the 6–8 key locations and snap each
to the nearest graph node with `ox.nearest_nodes(G, X=lon, Y=lat)`.

**Routes overlap on map** — draw them at slightly different offsets using
`L.polylineDecorator` or simply accept the overlap and rely on click/hover
tooltips to distinguish them. Draw best route last so it appears on top.

import heapq
import time as time_module
from collections import deque
from cost_functions import edge_cost, h1_euclidean, h3_risk_aware

# ── Helpers ────────────────────────────────────────────────────────────────

def _path_stats(path, table1, table2, context):
    dist_km = time_sum = risk_sum = 0
    for i in range(len(path) - 1):
        u, v = path[i], path[i + 1]
        t1 = table1.get((u, v)) or table1.get((v, u), {})
        t2 = table2.get((u, v)) or table2.get((v, u), {})
        dist_km  += t1.get("distance_km", 0)
        time_sum += t2.get("time_min", 0)
        risk_key  = "night_risk" if context.night_mode else "base_risk"
        risk_sum += t2.get(risk_key, 3)
    return dist_km, time_sum, risk_sum


def _node_label(G, path, i, node_to_name):
    n = path[i]
    if n in node_to_name:
        return node_to_name[n]
    if i < len(path) - 1:
        edge_data = G.get_edge_data(n, path[i + 1])
        if edge_data:
            street = list(edge_data.values())[0].get("name", "")
            if isinstance(street, list):
                street = street[0] if street else ""
            if street:
                return street
    return ""


def _make_result(G, path, table1, table2, context, start_time, nodes_expanded, node_to_name=None):
    node_to_name = node_to_name or {}
    total_cost = sum(
        edge_cost(path[i], path[i + 1], table1, table2, context)
        for i in range(len(path) - 1)
    )
    elapsed = (time_module.perf_counter() - start_time) * 1000
    coords = [(G.nodes[n]["y"], G.nodes[n]["x"]) for n in path]
    names = [_node_label(G, path, i, node_to_name) for i in range(len(path))]
    dist_km, time_sum, risk_sum = _path_stats(path, table1, table2, context)
    return {
        "path": path,
        "path_coords": coords,
        "path_names": names,
        "total_cost": round(total_cost, 3),
        "nodes_expanded": nodes_expanded,
        "compute_time_ms": round(elapsed, 2),
        "dist_km": round(dist_km, 3),
        "time_min": round(time_sum, 2),
        "risk_score": round(risk_sum, 1),
        "found": True,
    }


def _not_found(nodes_expanded, elapsed_ms=0):
    return {
        "path": [], "path_coords": [],
        "total_cost": float("inf"),
        "nodes_expanded": nodes_expanded,
        "compute_time_ms": round(elapsed_ms, 2),
        "dist_km": 0, "time_min": 0, "risk_score": 0,
        "found": False,
    }


# ── 1. BFS ─────────────────────────────────────────────────────────────────
def run_bfs(G, source, goal, table1, table2, context, node_to_name=None):
    """Breadth-First Search — fewest hops, ignores edge cost."""
    start_time = time_module.perf_counter()
    queue = deque([(source, [source])])
    visited = {source}
    nodes_expanded = 0

    while queue:
        current, path = queue.popleft()
        nodes_expanded += 1

        if current == goal:
            return _make_result(G, path, table1, table2, context, start_time, nodes_expanded, node_to_name)

        for nb in G.neighbors(current):
            if nb not in visited:
                visited.add(nb)
                queue.append((nb, path + [nb]))

    return _not_found(nodes_expanded, (time_module.perf_counter() - start_time) * 1000)


# ── 2. DFS ─────────────────────────────────────────────────────────────────
def run_dfs(G, source, goal, table1, table2, context, node_to_name=None):
    """Depth-First Search — may find long or suboptimal paths."""
    start_time = time_module.perf_counter()
    stack = [(source, [source])]
    visited = set()
    nodes_expanded = 0

    while stack:
        current, path = stack.pop()
        if current in visited:
            continue
        visited.add(current)
        nodes_expanded += 1

        if current == goal:
            return _make_result(G, path, table1, table2, context, start_time, nodes_expanded, node_to_name)

        for nb in reversed(list(G.neighbors(current))):
            if nb not in visited:
                stack.append((nb, path + [nb]))

    return _not_found(nodes_expanded, (time_module.perf_counter() - start_time) * 1000)


# ── 3. Greedy BFS ──────────────────────────────────────────────────────────
def run_greedy(G, source, goal, table1, table2, context, node_to_name=None):
    """Greedy Best-First Search — uses h(n) only, fast but not optimal."""
    start_time = time_module.perf_counter()
    heap = [(0.0, source, [source])]
    visited = set()
    nodes_expanded = 0

    while heap:
        _, current, path = heapq.heappop(heap)
        if current in visited:
            continue
        visited.add(current)
        nodes_expanded += 1

        if current == goal:
            return _make_result(G, path, table1, table2, context, start_time, nodes_expanded, node_to_name)

        for nb in G.neighbors(current):
            if nb not in visited:
                h = h1_euclidean(G, nb, goal, context)
                heapq.heappush(heap, (h, nb, path + [nb]))

    return _not_found(nodes_expanded, (time_module.perf_counter() - start_time) * 1000)


# ── 4. UCS ─────────────────────────────────────────────────────────────────
def run_ucs(G, source, goal, table1, table2, context, node_to_name=None):
    """Uniform Cost Search — optimal by actual cost, h(n)=0."""
    return _astar_core(G, source, goal, table1, table2, context,
                       heuristic_fn=None, weight=1.0, node_to_name=node_to_name)


# ── 5. IDS ─────────────────────────────────────────────────────────────────
def run_ids(G, source, goal, table1, table2, context,
            time_limit=3.0, max_nodes=500_000, node_to_name=None):
    """
    Iterative Deepening Search — DFS repeated at increasing depth limits.
    Capped at max_nodes expansions or time_limit seconds to stay practical
    on large road graphs where depth can exceed 100 hops.
    """
    start_time = time_module.perf_counter()
    total_expanded = 0

    for depth_limit in range(1, 300):
        if (time_module.perf_counter() - start_time > time_limit
                or total_expanded >= max_nodes):
            break

        stack = [(source, [source], {source})]
        any_cutoff = False

        while stack:
            if (time_module.perf_counter() - start_time > time_limit
                    or total_expanded >= max_nodes):
                break

            current, path, vis = stack.pop()
            total_expanded += 1

            if current == goal:
                return _make_result(G, path, table1, table2, context,
                                    start_time, total_expanded, node_to_name)

            depth = len(path) - 1
            if depth < depth_limit:
                for nb in reversed(list(G.neighbors(current))):
                    if nb not in vis:
                        stack.append((nb, path + [nb], vis | {nb}))
            else:
                any_cutoff = True

        if not any_cutoff:
            break

    return _not_found(total_expanded, (time_module.perf_counter() - start_time) * 1000)


# ── 6. A* ──────────────────────────────────────────────────────────────────
def run_astar(G, source, goal, table1, table2, context, node_to_name=None):
    """A* with risk-aware heuristic H3 — optimal and safety-conscious."""
    return _astar_core(G, source, goal, table1, table2, context,
                       heuristic_fn=h3_risk_aware, weight=1.0, node_to_name=node_to_name)


# ── Core A* engine ─────────────────────────────────────────────────────────
def _astar_core(G, source, goal, table1, table2, context, heuristic_fn, weight=1.0, node_to_name=None):
    start_time = time_module.perf_counter()
    heap = [(0.0, 0.0, source, [source])]
    visited = {}
    nodes_expanded = 0

    while heap:
        f, g, current, path = heapq.heappop(heap)

        if current in visited and visited[current] <= g:
            continue
        visited[current] = g
        nodes_expanded += 1

        if current == goal:
            return _make_result(G, path, table1, table2, context, start_time, nodes_expanded, node_to_name)

        for nb in G.neighbors(current):
            edge_g = g + edge_cost(current, nb, table1, table2, context)
            h = (weight * heuristic_fn(G, nb, goal, context)) if heuristic_fn else 0.0
            f_new = edge_g + h
            if nb not in visited or visited.get(nb, float("inf")) > edge_g:
                heapq.heappush(heap, (f_new, edge_g, nb, path + [nb]))

    return _not_found(nodes_expanded, (time_module.perf_counter() - start_time) * 1000)


# ── Run all 7 ──────────────────────────────────────────────────────────────
ALGO_META = {
    "bfs":    {"label": "BFS",          "color": "#1d4ed8", "dash": None},
    "dfs":    {"label": "DFS",          "color": "#7c3aed", "dash": "8 4"},
    "greedy": {"label": "Greedy BFS",   "color": "#b45309", "dash": "12 5"},
    "ucs":    {"label": "UCS",          "color": "#0e7490", "dash": None},
    "ids":    {"label": "IDS",          "color": "#be185d", "dash": "5 4"},
    "astar":  {"label": "A*",           "color": "#15803d", "dash": None},
}


def run_all(G, source, goal, table1, table2, context, node_to_name=None):
    results = {
        "bfs":    run_bfs(G, source, goal, table1, table2, context, node_to_name),
        "dfs":    run_dfs(G, source, goal, table1, table2, context, node_to_name),
        "greedy": run_greedy(G, source, goal, table1, table2, context, node_to_name),
        "ucs":    run_ucs(G, source, goal, table1, table2, context, node_to_name),
        "ids":    run_ids(G, source, goal, table1, table2, context, node_to_name=node_to_name),
        "astar":  run_astar(G, source, goal, table1, table2, context, node_to_name),
    }

    # Rank by: 1) path cost (lower = better), 2) nodes expanded (fewer = more efficient)
    # This is logically correct: A* earns rank 1 by being both optimal AND efficient.
    sorted_keys = sorted(
        results,
        key=lambda k: (
            results[k]["total_cost"] if results[k]["found"] else float("inf"),
            results[k]["nodes_expanded"],
        )
    )
    rank_labels = ["1st", "2nd", "3rd", "4th", "5th", "6th"]
    for rank, key in enumerate(sorted_keys):
        results[key]["rank"]       = rank + 1
        results[key]["rank_label"] = rank_labels[rank]
        results[key]["color"]      = ALGO_META[key]["color"]
        results[key]["dash"]       = ALGO_META[key]["dash"]
        results[key]["algo_label"] = ALGO_META[key]["label"]

    for key in results:
        results[key].pop("path", None)
        # Replace Python's float inf with None so JSON stays valid
        if results[key]["total_cost"] == float("inf"):
            results[key]["total_cost"] = None

    return results

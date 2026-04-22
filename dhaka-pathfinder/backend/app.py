import sys
import os
import random as _random
sys.path.insert(0, os.path.dirname(__file__))

from datetime import datetime
from flask import Flask, jsonify, request
from flask_cors import CORS
from graph_builder import get_graph, get_named_nodes
from table_manager import build_table1, build_table2, update_table2_tick
from algorithms import run_all, ALGO_META
from cost_functions import Context

app = Flask(__name__)
CORS(app)

print("Loading graph (may download from OSM on first run)...")
G = get_graph()
named_nodes = get_named_nodes(G)
node_to_name = {v: k for k, v in named_nodes.items()}
table1 = build_table1(G)
table2 = build_table2(G, night_mode=False)
print(f"Graph loaded: {len(G.nodes)} nodes, {len(G.edges)} edges")
print(f"Named locations: {list(named_nodes.keys())}")

# Build edge list for road safety layer
def build_edge_list(G, table2):
    edges = []
    for u, v, data in G.edges(data=True):
        t2 = table2.get((u, v), {})
        u_data = G.nodes[u]
        v_data = G.nodes[v]
        edges.append({
            "coords": [[u_data["y"], u_data["x"]], [v_data["y"], v_data["x"]]],
            "base_risk":  t2.get("base_risk", 3),
            "night_risk": t2.get("night_risk", 5),
            "lighting":   t2.get("lighting", "partial"),
            "road_type":  t2.get("road_type", "residential"),
        })
    return edges


@app.route("/nodes")
def nodes():
    return jsonify(list(named_nodes.keys()))


@app.route("/edges")
def edges():
    return jsonify(build_edge_list(G, table2))


@app.route("/run", methods=["POST"])
def run():
    body = request.json
    source_name = body.get("source")
    dest_name = body.get("destination")

    if source_name not in named_nodes or dest_name not in named_nodes:
        return jsonify({"error": "Unknown node name"}), 400

    if source_name == dest_name:
        return jsonify({"error": "Source and destination must differ"}), 400

    source = named_nodes[source_name]
    goal = named_nodes[dest_name]

    night = body.get("night_mode", False)
    ctx = Context(
        alpha=float(body.get("alpha", 1)),
        beta=float(body.get("beta", 2)),
        gamma=float(body.get("gamma", 5 if night else 1)),
        epsilon=float(body.get("epsilon", 1)),
        night_mode=night,
        hour=int(body.get("hour", datetime.now().hour)),
    )

    global table2
    table2 = update_table2_tick(table2, night_mode=night)

    results = run_all(G, source, goal, table1, table2, ctx, node_to_name=node_to_name)
    return jsonify(results)


@app.route("/benchmark", methods=["POST"])
def benchmark():
    global table2
    body    = request.json or {}
    n_runs  = min(int(body.get("runs", 100)), 500)
    night   = body.get("night_mode", False)
    ctx = Context(
        alpha=float(body.get("alpha", 1)),
        beta=float(body.get("beta", 2)),
        gamma=float(body.get("gamma", 5 if night else 1)),
        epsilon=float(body.get("epsilon", 1)),
        night_mode=night,
        hour=int(body.get("hour", datetime.now().hour)),
    )

    all_pairs = [(s, d) for s in named_nodes for d in named_nodes if s != d]
    pairs = _random.sample(all_pairs, min(n_runs, len(all_pairs)))

    totals = {k: {"wins": 0, "found": 0, "cost": 0.0,
                  "nodes": 0, "time": 0.0, "opt_sum": 0.0}
              for k in ALGO_META}

    for src_name, dst_name in pairs:
        table2 = update_table2_tick(table2, night_mode=night)
        results = run_all(G, named_nodes[src_name], named_nodes[dst_name],
                          table1, table2, ctx, node_to_name=node_to_name)

        found_costs = [results[k]["total_cost"] for k in results
                       if results[k]["found"] and results[k]["total_cost"]]
        best = min(found_costs) if found_costs else None

        for k, r in results.items():
            if not r["found"]:
                continue
            t = totals[k]
            t["found"] += 1
            t["cost"]  += r["total_cost"] or 0
            t["nodes"] += r["nodes_expanded"]
            t["time"]  += r["compute_time_ms"]
            if r["rank"] == 1:
                t["wins"] += 1
            if best and best > 0:
                t["opt_sum"] += (r["total_cost"] or 0) / best

    actual = len(pairs)
    out = {"total_runs": actual, "algorithms": {}}
    for k, t in totals.items():
        f = t["found"] or 1
        out["algorithms"][k] = {
            "label":             ALGO_META[k]["label"],
            "color":             ALGO_META[k]["color"],
            "found_pct":         round(t["found"]   / actual * 100, 1),
            "win_pct":           round(t["wins"]    / actual * 100, 1),
            "avg_cost":          round(t["cost"]    / f, 2),
            "avg_nodes":         round(t["nodes"]   / f),
            "avg_time_ms":       round(t["time"]    / f, 2),
            "optimality_ratio":  round(t["opt_sum"] / f, 3),
        }
    return jsonify(out)


@app.route("/tick", methods=["POST"])
def tick():
    global table2
    night = request.json.get("night_mode", False)
    table2 = update_table2_tick(table2, night_mode=night)
    return jsonify({"status": "updated"})


if __name__ == "__main__":
    app.run(debug=True, port=5001, host="0.0.0.0")

import osmnx as ox
import os

CACHE_PATH = "../data/dhaka_graph.graphml"

# Tight bbox: Shahbag → Farmgate → Dhanmondi → Karwan Bazar corridor
# (west, south, east, north)
BBOX = (90.360, 23.720, 90.410, 23.765)

# Named locations within this corridor
NAMED_LOCATIONS = {
    # Shahbag cluster
    "Shahbag":              (23.7388, 90.3953),
    "Shaheed Minar":        (23.7274, 90.3931),
    "BUET Campus":          (23.7261, 90.3926),
    "Dhaka Medical":        (23.7228, 90.3966),
    "TSC (DU)":             (23.7333, 90.3925),
    "Curzon Hall":          (23.7283, 90.3961),
    # Karwan Bazar cluster
    "Karwan Bazar":         (23.7513, 90.3933),
    "Panthapath":           (23.7499, 90.3866),
    "Bashundhara City":     (23.7508, 90.3869),
    "Russell Square":       (23.7468, 90.3894),
    # Farmgate cluster
    "Farmgate":             (23.7577, 90.3875),
    "Bijoy Sarani":         (23.7544, 90.3834),
    # Dhanmondi cluster
    "Dhanmondi 27":         (23.7461, 90.3742),
    "Dhanmondi Lake":       (23.7489, 90.3757),
    "Kalabagan":            (23.7437, 90.3796),
    "Mirpur Road":          (23.7380, 90.3778),
}


def get_graph():
    ox.settings.timeout = 120
    if os.path.exists(CACHE_PATH):
        return ox.load_graphml(CACHE_PATH)
    G = ox.graph_from_bbox(BBOX, network_type="drive", simplify=True)
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    ox.save_graphml(G, CACHE_PATH)
    return G


def get_named_nodes(G):
    named = {}
    for name, (lat, lon) in NAMED_LOCATIONS.items():
        try:
            node_id = ox.nearest_nodes(G, X=lon, Y=lat)
            named[name] = node_id
        except Exception:
            pass
    return named

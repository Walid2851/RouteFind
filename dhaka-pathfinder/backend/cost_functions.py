import math
from datetime import datetime


ROAD_PENALTY = {
    "motorway":     0.0,
    "trunk":        0.5,
    "primary":      1.0,
    "secondary":    1.5,
    "tertiary":     2.5,
    "residential":  3.5,
    "service":      5.0,
    "unclassified": 4.0,
}


class Context:
    def __init__(self, alpha=1.0, beta=2.0, gamma=1.0, epsilon=1.0, night_mode=False, hour=None):
        self.alpha   = alpha
        self.beta    = beta
        self.gamma   = gamma
        self.epsilon = epsilon
        self.night_mode = night_mode
        self.hour = hour if hour is not None else datetime.now().hour


def congestion_multiplier(hour):
    """Returns a time-of-day traffic multiplier for Dhaka roads."""
    if  7 <= hour <= 10: return 2.5   # morning rush
    if 17 <= hour <= 20: return 3.0   # evening rush (worse in Dhaka)
    if 11 <= hour <= 16: return 1.4   # midday moderate
    if 21 <= hour <= 22: return 1.2   # winding down
    return 0.7                         # late night / early morning


def edge_cost(u, v, table1, table2, context):
    t1 = table1.get((u, v)) or table1.get((v, u), {})
    t2 = table2.get((u, v)) or table2.get((v, u), {})

    distance  = t1.get("distance_km", 0.5)
    time_min  = t2.get("time_min", 5.0)
    risk      = t2.get("night_risk" if context.night_mode else "base_risk", 3)
    road_type = t2.get("road_type", "residential")
    congestion  = congestion_multiplier(context.hour)
    road_penalty = ROAD_PENALTY.get(road_type, 3.5)

    return (context.alpha   * distance +
            context.beta    * time_min * congestion +
            context.gamma   * risk +
            context.epsilon * road_penalty)


def euclidean_distance_km(G, node_a, node_b):
    lat1 = math.radians(G.nodes[node_a]["y"])
    lon1 = math.radians(G.nodes[node_a]["x"])
    lat2 = math.radians(G.nodes[node_b]["y"])
    lon2 = math.radians(G.nodes[node_b]["x"])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    return 6371 * 2 * math.asin(math.sqrt(a))


def h1_euclidean(G, node, goal, context):
    return euclidean_distance_km(G, node, goal) * context.alpha


def h2_time_estimate(G, node, goal, context, avg_speed_kmh=25):
    dist = euclidean_distance_km(G, node, goal)
    estimated_time = (dist / avg_speed_kmh) * 60
    return context.beta * estimated_time


def h3_risk_aware(G, node, goal, context, risk_lambda=0.3):
    dist = euclidean_distance_km(G, node, goal)
    estimated_risk = 3.0 if not context.night_mode else 6.0
    return (context.alpha * dist + context.gamma * risk_lambda * estimated_risk)

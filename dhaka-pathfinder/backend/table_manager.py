import random


def build_table1(G):
    table1 = {}
    for u, v, data in G.edges(data=True):
        length_km = data.get("length", 0) / 1000.0
        table1[(u, v)] = {"distance_km": round(length_km, 4)}
    return table1


def build_table2(G, night_mode=False):
    table2 = {}

    risk_map = {
        "motorway": 1, "trunk": 1,
        "primary": 2,
        "secondary": 3,
        "tertiary": 4, "residential": 4,
        "service": 5, "unclassified": 5,
    }

    speed_map = {
        "motorway": 60, "trunk": 50, "primary": 40,
        "secondary": 30, "tertiary": 25, "residential": 15,
        "service": 10, "unclassified": 20,
    }

    lighting_map = {
        "motorway":     ("well-lit", 1), "trunk": ("well-lit", 1),
        "primary":      ("well-lit", 1),
        "secondary":    ("partial", 3), "tertiary": ("partial", 3),
        "residential":  ("unlit", 5),
        "service":      ("unlit", 5), "unclassified": ("unlit", 5),
    }

    for u, v, data in G.edges(data=True):
        length_km = data.get("length", 0) / 1000.0
        road_type = data.get("highway", "residential")
        if isinstance(road_type, list):
            road_type = road_type[0]

        speed_kmh = speed_map.get(road_type, 20)
        base_risk = risk_map.get(road_type, 3)
        lighting, night_penalty = lighting_map.get(road_type, ("partial", 3))

        traffic_weights = {
            "motorway": ["High", "High", "Medium"],
            "primary":  ["High", "Medium", "Medium"],
            "secondary": ["Medium", "Medium", "Low"],
        }.get(road_type, ["Low", "Medium", "High"])
        traffic = random.choice(traffic_weights)

        traffic_multiplier = {"Low": 1.0, "Medium": 1.5, "High": 2.5}[traffic]
        base_time = (length_km / speed_kmh) * 60 if speed_kmh > 0 else 5.0
        time_min = round(base_time * traffic_multiplier, 2)

        night_risk = min(base_risk + night_penalty, 9)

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
    for edge in table2:
        if random.random() < 0.15:
            old = table2[edge]
            traffic = random.choice(["Low", "Medium", "High"])
            multiplier = {"Low": 1.0, "Medium": 1.5, "High": 2.5}[traffic]
            new_time = old["time_min"] * random.uniform(0.8, 1.3)
            table2[edge]["time_min"] = round(new_time, 2)
            table2[edge]["traffic"] = traffic
            if night_mode:
                table2[edge]["night_risk"] = random.randint(3, 9)
    return table2

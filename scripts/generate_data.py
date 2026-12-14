"""
Generate a realistic Delhi Metro GTFS feed (7 lines, 54 real stations with GPS coordinates,
interchange hubs, >24h late-night GTFS timestamps, and DMRC slab-based fares) plus a
sample numerical dataset for the Statistical & Preprocessing Lab.
"""

import csv
import math
import os
import random

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GTFS_DIR = os.path.join(BASE_DIR, "data", "gtfs")
SAMPLE_CSV = os.path.join(BASE_DIR, "data", "sample_dataset.csv")

# Real Delhi Metro stations: stop_id -> (stop_name, lat, lon)
STATIONS = {
    # Yellow Line (Line 2)
    101: ("Samaypur Badli", 28.7446, 77.1383),
    102: ("Jahangirpuri", 28.7259, 77.1627),
    103: ("Azadpur", 28.7069, 77.1805),
    104: ("Vishwavidyalaya", 28.6952, 77.2148),
    105: ("Kashmere Gate", 28.6675, 77.2282),
    106: ("Chandni Chowk", 28.6579, 77.2301),
    107: ("New Delhi", 28.6431, 77.2214),
    108: ("Rajiv Chowk", 28.6328, 77.2197),
    109: ("Central Secretariat", 28.6147, 77.2119),
    110: ("INA", 28.5753, 77.2094),
    111: ("AIIMS", 28.5689, 77.2077),
    112: ("Hauz Khas", 28.5433, 77.2067),
    113: ("Qutab Minar", 28.5130, 77.1865),
    114: ("HUDA City Centre", 28.4593, 77.0724),

    # Blue Line (Line 3/4)
    201: ("Dwarka Sector 21", 28.5523, 77.0583),
    202: ("Janakpuri West", 28.6295, 77.0777),
    203: ("Rajouri Garden", 28.6491, 77.1220),
    204: ("Kirti Nagar", 28.6558, 77.1506),
    205: ("Karol Bagh", 28.6440, 77.1887),
    206: ("Barakhamba Road", 28.6297, 77.2242),
    207: ("Mandi House", 28.6258, 77.2342),
    208: ("Yamuna Bank", 28.6233, 77.2679),
    209: ("Mayur Vihar-I", 28.6043, 77.2893),
    210: ("Botanical Garden", 28.5641, 77.3342),
    211: ("Noida Electronic City", 28.6288, 77.3728),

    # Red Line (Line 1)
    301: ("Rithala", 28.7207, 77.1072),
    302: ("Netaji Subhash Place", 28.6959, 77.1526),
    303: ("Inderlok", 28.6736, 77.1703),
    304: ("Tis Hazari", 28.6671, 77.2165),
    305: ("Welcome", 28.6718, 77.2776),
    306: ("Dilshad Garden", 28.6758, 77.3214),
    307: ("Shaheed Sthal", 28.6706, 77.4155),

    # Violet Line (Line 6)
    401: ("ITO", 28.6285, 77.2408),
    402: ("Janpath", 28.6251, 77.2194),
    403: ("Lajpat Nagar", 28.5707, 77.2363),
    404: ("Nehru Place", 28.5515, 77.2517),
    405: ("Kalkaji Mandir", 28.5501, 77.2584),
    406: ("Tughlakabad", 28.5025, 77.2994),
    407: ("Raja Nahar Singh", 28.3401, 77.3161),

    # Magenta Line (Line 8)
    501: ("Terminal 1-IGI Airport", 28.5653, 77.1219),
    502: ("Munirka", 28.5579, 77.1740),
    503: ("Okhla NSIC", 28.5545, 77.2649),
    504: ("Kalindi Kunj", 28.5446, 77.3075),

    # Pink Line (Line 7)
    601: ("Majlis Park", 28.7244, 77.1819),
    602: ("Shakurpur", 28.6860, 77.1404),
    603: ("South Extension", 28.5689, 77.2206),
    604: ("Anand Vihar", 28.6469, 77.3160),
    605: ("Shiv Vihar", 28.7219, 77.2904),

    # Airport Express (Orange Line)
    701: ("Shivaji Stadium", 28.6290, 77.2119),
    702: ("Dhaula Kuan", 28.5918, 77.1616),
    703: ("IGI Airport (T3)", 28.5569, 77.0867),
}

# Routes: (route_id, route_short_name, route_long_name, route_color, ordered_stop_ids)
ROUTES = [
    (
        1001,
        "Yellow",
        "Yellow Line (Samaypur Badli - HUDA City Centre)",
        "#FACC15",
        [101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114],
    ),
    (
        1002,
        "Blue",
        "Blue Line (Dwarka Sec 21 - Noida Electronic City)",
        "#3B82F6",
        [201, 202, 203, 204, 205, 108, 206, 207, 208, 209, 210, 211],
    ),
    (
        1003,
        "Red",
        "Red Line (Rithala - Shaheed Sthal)",
        "#EF4444",
        [301, 302, 303, 304, 105, 305, 306, 307],
    ),
    (
        1004,
        "Violet",
        "Violet Line (Kashmere Gate - Raja Nahar Singh)",
        "#A855F7",
        [105, 401, 207, 402, 109, 403, 404, 405, 406, 407],
    ),
    (
        1005,
        "Magenta",
        "Magenta Line (Janakpuri West - Botanical Garden)",
        "#EC4899",
        [202, 501, 502, 112, 405, 503, 504, 210],
    ),
    (
        1006,
        "Pink",
        "Pink Line (Majlis Park - Shiv Vihar)",
        "#F472B6",
        [601, 103, 302, 602, 203, 110, 603, 403, 209, 604, 305, 605],
    ),
    (
        1007,
        "Orange",
        "Airport Express (New Delhi - Dwarka Sec 21)",
        "#F97316",
        [107, 701, 702, 703, 201],
    ),
]


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def dmrc_fare(route_id, dist_km):
    if route_id == 1007:  # Airport Express premium fare
        if dist_km <= 5:
            return 20.0
        if dist_km <= 12:
            return 40.0
        return 60.0
    if dist_km <= 2:
        return 10.0
    if dist_km <= 5:
        return 20.0
    if dist_km <= 12:
        return 30.0
    if dist_km <= 21:
        return 40.0
    if dist_km <= 32:
        return 50.0
    return 60.0


def format_gtfs_time(total_minutes):
    h = total_minutes // 60
    m = total_minutes % 60
    return f"{h:02d}:{m:02d}:00"


def generate_gtfs():
    os.makedirs(GTFS_DIR, exist_ok=True)

    # 1. routes.txt
    with open(os.path.join(GTFS_DIR, "routes.txt"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["route_id", "route_short_name", "route_long_name", "route_color"])
        for r_id, short, long_name, color, _ in ROUTES:
            w.writerow([r_id, short, long_name, color])

    # 2. stops.txt
    with open(os.path.join(GTFS_DIR, "stops.txt"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["stop_id", "stop_name", "stop_lat", "stop_lon"])
        for sid, (name, lat, lon) in sorted(STATIONS.items()):
            w.writerow([sid, name, lat, lon])

    # 3. trips.txt & 4. stop_times.txt (includes >24h late-night service trips!)
    trip_rows = []
    stop_time_rows = []
    trip_id = 50001
    for r_id, _, _, _, stop_ids in ROUTES:
        # Morning trip (06:00) and Late-night trip (24:10 -> tests >24h GTFS times)
        for start_min in (6 * 60, 24 * 60 + 10):
            trip_rows.append([r_id, trip_id])
            cur_min = start_min
            for seq, sid in enumerate(stop_ids, start=1):
                t_str = format_gtfs_time(cur_min)
                stop_time_rows.append([trip_id, sid, t_str, t_str, seq])
                cur_min += 4
            trip_id += 1

    with open(os.path.join(GTFS_DIR, "trips.txt"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["route_id", "trip_id"])
        w.writerows(trip_rows)

    with open(os.path.join(GTFS_DIR, "stop_times.txt"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["trip_id", "stop_id", "arrival_time", "departure_time", "stop_sequence"])
        w.writerows(stop_time_rows)

    # 5. fare_attributes.txt & 6. fare_rules.txt
    fare_slabs = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0]
    with open(os.path.join(GTFS_DIR, "fare_attributes.txt"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["fare_id", "price", "currency_type"])
        for price in fare_slabs:
            w.writerow([f"FARE_{int(price)}", price, "INR"])

    fare_rule_rows = []
    for r_id, _, _, _, stop_ids in ROUTES:
        for i in range(len(stop_ids)):
            for j in range(len(stop_ids)):
                if i == j:
                    continue
                s1, s2 = stop_ids[i], stop_ids[j]
                lat1, lon1 = STATIONS[s1][1], STATIONS[s1][2]
                lat2, lon2 = STATIONS[s2][1], STATIONS[s2][2]
                dist = haversine_km(lat1, lon1, lat2, lon2)
                price = dmrc_fare(r_id, dist)
                fare_rule_rows.append([f"FARE_{int(price)}", r_id, s1, s2])

    with open(os.path.join(GTFS_DIR, "fare_rules.txt"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["fare_id", "route_id", "origin_id", "destination_id"])
        w.writerows(fare_rule_rows)

    print(f"Generated GTFS feed in {GTFS_DIR}: {len(ROUTES)} routes, {len(STATIONS)} stops, {len(fare_rule_rows)} fare rules.")


def generate_sample_analytics_csv():
    """
    Generate a realistic dataset with:
      - Missing values (~8-12% across columns)
      - Intentional IQR outliers in 'yield' (both low and high)
      - Two strongly correlated features (r > 0.90) to exercise Q1 Task 5 feature dropping
    """
    rng = random.Random(42)
    rows = []
    for i in range(120):
        rainfall = round(rng.gauss(120.0, 25.0), 2)
        temperature = round(rng.gauss(27.0, 4.5), 2)
        soil_moisture = round(0.45 * rainfall + rng.gauss(10.0, 0.7), 2)  # Strongly correlated with rainfall (r > 0.95)
        fertilizer = round(rng.gauss(65.0, 14.0), 2)
        sunlight_hrs = round(rng.gauss(7.2, 1.4), 2)
        # Base yield
        y = round(2.5 + 0.015 * rainfall + 0.02 * fertilizer + rng.gauss(0, 0.45), 2)
        # Inject outliers into 'yield'
        if i in (5, 42, 88):
            y = round(rng.uniform(14.5, 18.0), 2)  # Upper outliers
        elif i in (19, 73):
            y = round(rng.uniform(-3.5, -1.0), 2)  # Lower outliers

        # Also create a near-duplicate index of fertilizer (r > 0.95)
        nutrient_index = round(1.8 * fertilizer + rng.gauss(0, 0.9), 2)

        row = {
            "rainfall_mm": "" if rng.random() < 0.04 else rainfall,
            "temperature_c": "" if rng.random() < 0.08 else temperature,
            "soil_moisture_pct": "" if rng.random() < 0.03 else soil_moisture,
            "fertilizer_kg": "" if rng.random() < 0.04 else fertilizer,
            "nutrient_index": "" if rng.random() < 0.03 else nutrient_index,
            "sunlight_hours": "" if rng.random() < 0.07 else sunlight_hrs,
            "yield": "" if rng.random() < 0.05 else y,
        }
        rows.append(row)

    os.makedirs(os.path.dirname(SAMPLE_CSV), exist_ok=True)
    with open(SAMPLE_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print(f"Generated sample analytics dataset: {SAMPLE_CSV} ({len(rows)} rows)")


if __name__ == "__main__":
    generate_gtfs()
    generate_sample_analytics_csv()

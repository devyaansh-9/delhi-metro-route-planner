"""
GTFS Data Loader for Delhi Metro Route Planner.

Parses standard GTFS files (routes.txt, stops.txt, trips.txt, stop_times.txt,
fare_attributes.txt, fare_rules.txt) with support for >24h GTFS service times
(e.g., 25:30:00) and builds:
  - route_to_stops: dict[int, list[int]] mapping route_id -> ordered stop_ids
  - fares: dict[tuple[int, int, int], float] mapping (route_id, origin_id, dest_id) -> price
  - stops / routes metadata for map rendering and UI search
"""

from dataclasses import dataclass
import csv
import os
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class StopInfo:
    stop_id: int
    stop_name: str
    lat: float
    lon: float


@dataclass(frozen=True)
class RouteInfo:
    route_id: int
    short_name: str
    long_name: str
    color: str


@dataclass
class GTFSNetwork:
    stops: Dict[int, StopInfo]
    routes: Dict[int, RouteInfo]
    route_to_stops: Dict[int, List[int]]
    fares: Dict[Tuple[int, int, int], float]
    late_night_trips: int


def parse_gtfs_time_seconds(time_str: str) -> int:
    """Parse HH:MM:SS GTFS timestamp into total seconds (supports hours >= 24)."""
    parts = time_str.strip().split(":")
    if len(parts) != 3:
        raise ValueError(f"Invalid GTFS time format: {time_str}")
    h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
    return h * 3600 + m * 60 + s


def load_gtfs(gtfs_dir: str) -> GTFSNetwork:
    """Load all GTFS files from `gtfs_dir` into a structured GTFSNetwork."""
    # 1. Load stops.txt
    stops: Dict[int, StopInfo] = {}
    with open(os.path.join(gtfs_dir, "stops.txt"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            sid = int(float(row["stop_id"]))
            stops[sid] = StopInfo(
                stop_id=sid,
                stop_name=row["stop_name"].strip(),
                lat=float(row.get("stop_lat", 28.6139)),
                lon=float(row.get("stop_lon", 77.2090)),
            )

    # 2. Load routes.txt
    routes: Dict[int, RouteInfo] = {}
    with open(os.path.join(gtfs_dir, "routes.txt"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rid = int(float(row["route_id"]))
            routes[rid] = RouteInfo(
                route_id=rid,
                short_name=row.get("route_short_name", f"Line {rid}").strip(),
                long_name=row.get("route_long_name", f"Route {rid}").strip(),
                color=row.get("route_color", "#38BDF8").strip(),
            )

    # 3. Load trips.txt (trip_id -> route_id)
    trip_to_route: Dict[int, int] = {}
    with open(os.path.join(gtfs_dir, "trips.txt"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            trip_to_route[int(float(row["trip_id"]))] = int(float(row["route_id"]))

    # 4. Load stop_times.txt and build ordered route_to_stops
    trip_stops: Dict[int, List[Tuple[int, int, int]]] = {}
    late_night_trip_ids = set()
    with open(os.path.join(gtfs_dir, "stop_times.txt"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tid = int(float(row["trip_id"]))
            sid = int(float(row["stop_id"]))
            arr_sec = parse_gtfs_time_seconds(row["arrival_time"])
            if arr_sec >= 24 * 3600:
                late_night_trip_ids.add(tid)
            seq = int(row["stop_sequence"]) if row.get("stop_sequence") else arr_sec
            trip_stops.setdefault(tid, []).append((seq, arr_sec, sid))

    route_to_stops: Dict[int, List[int]] = {}
    for tid, entries in trip_stops.items():
        rid = trip_to_route.get(tid)
        if rid is None:
            continue
        entries.sort(key=lambda x: (x[0], x[1]))
        ordered = [sid for _, _, sid in entries]
        # Keep the longest representative trip for each route
        if rid not in route_to_stops or len(ordered) > len(route_to_stops[rid]):
            route_to_stops[rid] = ordered

    # 5. Merge fare_attributes.txt and fare_rules.txt -> fares[(route_id, origin, dest)] = price
    fare_prices: Dict[str, float] = {}
    fare_attr_path = os.path.join(gtfs_dir, "fare_attributes.txt")
    if os.path.exists(fare_attr_path):
        with open(fare_attr_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                fare_prices[row["fare_id"].strip()] = float(row["price"])

    fares: Dict[Tuple[int, int, int], float] = {}
    with open(os.path.join(gtfs_dir, "fare_rules.txt"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rid = int(float(row["route_id"]))
            orig = int(float(row["origin_id"]))
            dest = int(float(row["destination_id"]))
            if "price" in row and row["price"]:
                price = float(row["price"])
            else:
                price = fare_prices[row["fare_id"].strip()]
            key = (rid, orig, dest)
            if key not in fares or price < fares[key]:
                fares[key] = price

    return GTFSNetwork(
        stops=stops,
        routes=routes,
        route_to_stops=route_to_stops,
        fares=fares,
        late_night_trips=len(late_night_trip_ids),
    )

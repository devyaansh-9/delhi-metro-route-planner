"""
Declarative Datalog-Style Knowledge Base & Transit Rule Engine.

Implements the relational facts and inference rules for the Delhi Metro Route Planner:
  Facts:
    - RouteHasStop(route_id, stop_id)
    - TripFare(route_id, origin_id, dest_id, fare)

  Rules:
    - DirectRoute(X, Y, R, P)
    - Transfer1Route(X, Y, R1, Z, R2, P)          [R1 != R2]
    - Transfer2Route(X, Y, R1, Z1, R2, Z2, R3, P) [R1, R2, R3 pairwise distinct]
    - AvoidStopRoute(X, Y, AvoidStop, R, P)       [Direct route R skipping AvoidStop]

All query results are sorted by fare ascending and capped at `limit` (default 5).
"""

from typing import Dict, List, Optional, Set, Tuple
from backend.gtfs_loader import GTFSNetwork


class DatalogRouteEngine:
    """In-memory relational knowledge base supporting Datalog-style transit queries."""

    def __init__(self, network: GTFSNetwork):
        self.network = network

        # Fact Relation 1: RouteHasStop(route_id, stop_id)
        self.route_has_stop: Set[Tuple[int, int]] = set()
        self.stop_to_routes: Dict[int, Set[int]] = {}
        self.route_stop_index: Dict[int, Dict[int, int]] = {}

        for rid, stops in network.route_to_stops.items():
            self.route_stop_index[rid] = {}
            for idx, sid in enumerate(stops):
                self.route_has_stop.add((rid, sid))
                self.stop_to_routes.setdefault(sid, set()).add(rid)
                self.route_stop_index[rid][sid] = idx

        # Fact Relation 2: TripFare(route_id, origin_id, dest_id, fare)
        self.trip_fare: Dict[Tuple[int, int, int], float] = dict(network.fares)

    # ─────────────────────────────────────────────────────────
    # Helper: Stop-by-stop path segment along a single route
    # ─────────────────────────────────────────────────────────
    def get_segment_stops(self, route_id: int, origin: int, dest: int) -> List[int]:
        stops = self.network.route_to_stops.get(route_id, [])
        idx_map = self.route_stop_index.get(route_id, {})
        if origin not in idx_map or dest not in idx_map:
            return []
        i, j = idx_map[origin], idx_map[dest]
        if i <= j:
            return stops[i : j + 1]
        return list(reversed(stops[j : i + 1]))

    # ─────────────────────────────────────────────────────────
    # Rule 1: DirectRoute(X, Y, R, P)
    # ─────────────────────────────────────────────────────────
    def query_direct(self, origin: int, dest: int, limit: int = 5) -> List[Tuple[int, float]]:
        """Return up to `limit` (route_id, fare) tuples sorted by fare ascending."""
        if origin == dest:
            return []
        common_routes = self.stop_to_routes.get(origin, set()) & self.stop_to_routes.get(dest, set())
        results: List[Tuple[int, float]] = []
        for rid in common_routes:
            fare = self.trip_fare.get((rid, origin, dest))
            if fare is not None:
                results.append((rid, fare))
        results.sort(key=lambda item: (item[1], item[0]))
        return results[:limit]

    # ─────────────────────────────────────────────────────────
    # Rule 2: Transfer1Route(X, Y, R1, Z, R2, P)
    # ─────────────────────────────────────────────────────────
    def query_transfer1(
        self, origin: int, dest: int, avoid_stop: Optional[int] = None, limit: int = 5
    ) -> List[Tuple[int, int, int, float]]:
        """
        Return up to `limit` (route1_id, transfer_stop, route2_id, total_fare) tuples
        sorted by total fare ascending with R1 != R2.
        """
        if origin == dest:
            return []
        r1_candidates = self.stop_to_routes.get(origin, set())
        r2_candidates = self.stop_to_routes.get(dest, set())

        best: Dict[Tuple[int, int, int], float] = {}
        for r1 in r1_candidates:
            stops_r1 = set(self.network.route_to_stops[r1])
            for r2 in r2_candidates:
                if r1 == r2:
                    continue
                interchanges = (stops_r1 & set(self.network.route_to_stops[r2])) - {origin, dest}
                for z in interchanges:
                    if avoid_stop is not None:
                        if avoid_stop in self.get_segment_stops(r1, origin, z):
                            continue
                        if avoid_stop in self.get_segment_stops(r2, z, dest):
                            continue
                    p1 = self.trip_fare.get((r1, origin, z))
                    p2 = self.trip_fare.get((r2, z, dest))
                    if p1 is not None and p2 is not None:
                        total = round(p1 + p2, 2)
                        key = (r1, z, r2)
                        if key not in best or total < best[key]:
                            best[key] = total

        results = [(r1, z, r2, fare) for (r1, z, r2), fare in best.items()]
        results.sort(key=lambda item: (item[3], item[0], item[2], item[1]))
        return results[:limit]

    # ─────────────────────────────────────────────────────────
    # Rule 3: Transfer2Route(X, Y, R1, Z1, R2, Z2, R3, P)
    # ─────────────────────────────────────────────────────────
    def query_transfer2(
        self, origin: int, dest: int, avoid_stop: Optional[int] = None, limit: int = 5
    ) -> List[Tuple[int, int, int, int, int, float]]:
        """
        Return up to `limit` (r1, z1, r2, z2, r3, total_fare) tuples sorted by fare asc
        with pairwise distinct routes (R1 != R2 != R3 != R1).
        """
        if origin == dest:
            return []
        r1_candidates = self.stop_to_routes.get(origin, set())
        r3_candidates = self.stop_to_routes.get(dest, set())
        all_routes = set(self.network.route_to_stops.keys())

        best: Dict[Tuple[int, int, int, int, int], float] = {}
        for r1 in r1_candidates:
            stops_r1 = set(self.network.route_to_stops[r1])
            for r2 in all_routes:
                if r2 == r1:
                    continue
                stops_r2 = set(self.network.route_to_stops[r2])
                z1_candidates = (stops_r1 & stops_r2) - {origin, dest}
                if not z1_candidates:
                    continue
                for r3 in r3_candidates:
                    if r3 == r1 or r3 == r2:
                        continue
                    stops_r3 = set(self.network.route_to_stops[r3])
                    z2_candidates = (stops_r2 & stops_r3) - {origin, dest}
                    if not z2_candidates:
                        continue
                    for z1 in z1_candidates:
                        p1 = self.trip_fare.get((r1, origin, z1))
                        if p1 is None:
                            continue
                        if avoid_stop is not None and avoid_stop in self.get_segment_stops(r1, origin, z1):
                            continue
                        for z2 in z2_candidates:
                            if z2 == z1:
                                continue
                            p2 = self.trip_fare.get((r2, z1, z2))
                            p3 = self.trip_fare.get((r3, z2, dest))
                            if p2 is None or p3 is None:
                                continue
                            if avoid_stop is not None:
                                if avoid_stop in self.get_segment_stops(r2, z1, z2):
                                    continue
                                if avoid_stop in self.get_segment_stops(r3, z2, dest):
                                    continue
                            total = round(p1 + p2 + p3, 2)
                            key = (r1, z1, r2, z2, r3)
                            if key not in best or total < best[key]:
                                best[key] = total

        results = [(r1, z1, r2, z2, r3, fare) for (r1, z1, r2, z2, r3), fare in best.items()]
        results.sort(key=lambda item: (item[5], item[0], item[2], item[4]))
        return results[:limit]

    # ─────────────────────────────────────────────────────────
    # Rule 4: AvoidStopRoute(X, Y, AvoidStop, R, P)
    # ─────────────────────────────────────────────────────────
    def query_avoid_stop(
        self, origin: int, dest: int, avoid_stop: int, limit: int = 5
    ) -> List[Tuple[int, float]]:
        """Return up to `limit` direct (route_id, fare) tuples whose segment skips `avoid_stop`."""
        if origin == dest or avoid_stop in (origin, dest):
            return []
        direct = self.query_direct(origin, dest, limit=100)
        filtered = [
            (rid, fare)
            for rid, fare in direct
            if avoid_stop not in self.get_segment_stops(rid, origin, dest)
        ]
        return filtered[:limit]

    # ─────────────────────────────────────────────────────────
    # Knowledge Base Summary (for API & UI Inspector)
    # ─────────────────────────────────────────────────────────
    def kb_summary(self) -> Dict:
        return {
            "facts": {
                "RouteHasStop": len(self.route_has_stop),
                "TripFare": len(self.trip_fare),
            },
            "rules": [
                "DirectRoute(X, Y, R, P) <= RouteHasStop(R, X) & RouteHasStop(R, Y) & TripFare(R, X, Y, P)",
                "Transfer1Route(X, Y, R1, Z, R2, P) <= DirectRoute(X, Z, R1, P1) & DirectRoute(Z, Y, R2, P2) & (R1 != R2) & (P == P1 + P2)",
                "Transfer2Route(X, Y, R1, Z1, R2, Z2, R3, P) <= DirectRoute(X, Z1, R1, P1) & DirectRoute(Z1, Z2, R2, P2) & DirectRoute(Z2, Y, R3, P3) & distinct(R1, R2, R3)",
                "AvoidStopRoute(X, Y, Avoid, R, P) <= DirectRoute(X, Y, R, P) & ~SegmentContains(R, X, Y, Avoid)",
            ],
            "sample_route_has_stop": sorted(list(self.route_has_stop))[:12],
            "sample_trip_fare": [
                {"route_id": k[0], "origin_id": k[1], "dest_id": k[2], "fare": v}
                for k, v in list(self.trip_fare.items())[:12]
            ],
        }

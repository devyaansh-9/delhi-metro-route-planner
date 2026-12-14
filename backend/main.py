"""
FastAPI Backend for Delhi Metro Route Planner & Statistical Analytics Platform.

Endpoints:
  - GET  /api/health          Health check & loaded GTFS summary
  - GET  /api/network         Full metro network (lines, stations, coordinates, interchanges)
  - GET  /api/stations        Search stations by name or ID
  - POST /api/routes/plan     Datalog-powered Direct, 1-Transfer, 2-Transfer & Avoid-Stop routing
  - GET  /api/kb              Datalog knowledge base facts & inference rules
  - GET  /api/analytics/demo  Run from-scratch Q1 preprocessing & statistics on built-in dataset
  - POST /api/analytics/upload Run from-scratch Q1 preprocessing & statistics on uploaded CSV
"""

import io
import os
from typing import Dict, List, Optional

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.analytics import run_preprocessing_pipeline
from backend.datalog_engine import DatalogRouteEngine
from backend.gtfs_loader import load_gtfs
from backend.models import RoutePlanRequest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GTFS_DIR = os.path.join(BASE_DIR, "data", "gtfs")
SAMPLE_CSV = os.path.join(BASE_DIR, "data", "sample_dataset.csv")
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

network = load_gtfs(GTFS_DIR)
engine = DatalogRouteEngine(network)

app = FastAPI(
    title="Delhi Metro Route Planner & Intelligent Analytics API",
    description="GTFS-backed Datalog transit router + from-scratch statistical preprocessing engine.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _stop_dict(sid: int) -> Dict:
    s = network.stops[sid]
    return {
        "stop_id": s.stop_id,
        "stop_name": s.stop_name,
        "lat": s.lat,
        "lon": s.lon,
        "routes": sorted(list(engine.stop_to_routes.get(sid, set()))),
    }


def _route_dict(rid: int) -> Dict:
    r = network.routes[rid]
    return {
        "route_id": r.route_id,
        "short_name": r.short_name,
        "long_name": r.long_name,
        "color": r.color,
    }


def _build_leg(rid: int, start_id: int, end_id: int) -> Dict:
    seg_ids = engine.get_segment_stops(rid, start_id, end_id)
    fare = engine.trip_fare.get((rid, start_id, end_id), 0.0)
    return {
        "route": _route_dict(rid),
        "from_stop": _stop_dict(start_id),
        "to_stop": _stop_dict(end_id),
        "fare": fare,
        "stop_count": max(0, len(seg_ids) - 1),
        "stops": [_stop_dict(sid) for sid in seg_ids],
    }


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "routes": len(network.routes),
        "stops": len(network.stops),
        "fare_rules": len(network.fares),
        "late_night_trips_gt_24h": network.late_night_trips,
    }


@app.get("/api/network")
def get_network():
    interchanges = [
        _stop_dict(sid)
        for sid, rset in engine.stop_to_routes.items()
        if len(rset) > 1
    ]
    lines = []
    for rid, stop_ids in network.route_to_stops.items():
        lines.append(
            {
                **_route_dict(rid),
                "stops": [_stop_dict(sid) for sid in stop_ids],
            }
        )
    return {
        "lines": lines,
        "stops": [_stop_dict(sid) for sid in sorted(network.stops.keys())],
        "interchanges": sorted(interchanges, key=lambda s: s["stop_name"]),
        "stats": {
            "total_lines": len(lines),
            "total_stops": len(network.stops),
            "total_interchanges": len(interchanges),
            "total_fare_rules": len(network.fares),
            "late_night_trips": network.late_night_trips,
        },
    }


@app.get("/api/stations")
def search_stations(q: str = Query("", description="Substring filter by station name or ID")):
    ql = q.strip().lower()
    matches = []
    for sid in sorted(network.stops.keys()):
        s = network.stops[sid]
        if not ql or ql in s.stop_name.lower() or ql in str(sid):
            matches.append(_stop_dict(sid))
    return {"stations": matches}


@app.post("/api/routes/plan")
def plan_route(req: RoutePlanRequest):
    if req.origin_id not in network.stops:
        raise HTTPException(status_code=404, detail=f"Origin stop_id {req.origin_id} not found.")
    if req.dest_id not in network.stops:
        raise HTTPException(status_code=404, detail=f"Destination stop_id {req.dest_id} not found.")
    if req.origin_id == req.dest_id:
        raise HTTPException(status_code=400, detail="Origin and destination must be different stations.")
    if req.avoid_stop_id is not None and req.avoid_stop_id not in network.stops:
        raise HTTPException(status_code=404, detail=f"Avoid stop_id {req.avoid_stop_id} not found.")

    direct_raw = engine.query_direct(req.origin_id, req.dest_id, limit=req.limit)
    t1_raw = engine.query_transfer1(req.origin_id, req.dest_id, avoid_stop=req.avoid_stop_id, limit=req.limit)
    t2_raw = engine.query_transfer2(req.origin_id, req.dest_id, avoid_stop=req.avoid_stop_id, limit=req.limit)
    avoid_raw = (
        engine.query_avoid_stop(req.origin_id, req.dest_id, req.avoid_stop_id, limit=req.limit)
        if req.avoid_stop_id is not None
        else []
    )

    direct_routes = [
        {
            "category": "direct",
            "total_fare": fare,
            "transfers": 0,
            "raw_tuple": [rid, fare],
            "legs": [_build_leg(rid, req.origin_id, req.dest_id)],
        }
        for rid, fare in direct_raw
    ]

    transfer1_routes = [
        {
            "category": "1-transfer",
            "total_fare": fare,
            "transfers": 1,
            "transfer_stops": [_stop_dict(z)],
            "raw_tuple": [r1, z, r2, fare],
            "legs": [
                _build_leg(r1, req.origin_id, z),
                _build_leg(r2, z, req.dest_id),
            ],
        }
        for r1, z, r2, fare in t1_raw
    ]

    transfer2_routes = [
        {
            "category": "2-transfer",
            "total_fare": fare,
            "transfers": 2,
            "transfer_stops": [_stop_dict(z1), _stop_dict(z2)],
            "raw_tuple": [r1, z1, r2, z2, r3, fare],
            "legs": [
                _build_leg(r1, req.origin_id, z1),
                _build_leg(r2, z1, z2),
                _build_leg(r3, z2, req.dest_id),
            ],
        }
        for r1, z1, r2, z2, r3, fare in t2_raw
    ]

    avoid_routes = [
        {
            "category": "avoid-stop",
            "total_fare": fare,
            "transfers": 0,
            "avoided_stop": _stop_dict(req.avoid_stop_id),
            "raw_tuple": [rid, fare],
            "legs": [_build_leg(rid, req.origin_id, req.dest_id)],
        }
        for rid, fare in avoid_raw
    ]

    return {
        "origin": _stop_dict(req.origin_id),
        "destination": _stop_dict(req.dest_id),
        "avoid_stop": _stop_dict(req.avoid_stop_id) if req.avoid_stop_id is not None else None,
        "direct": direct_routes,
        "transfer_1": transfer1_routes,
        "transfer_2": transfer2_routes,
        "avoid_stop_direct": avoid_routes,
    }


@app.get("/api/kb")
def get_knowledge_base():
    return engine.kb_summary()


@app.get("/api/analytics/demo")
def analytics_demo(
    outlier_col: Optional[str] = Query("yield"),
    corr_threshold: float = Query(0.90, ge=0.1, le=0.999),
):
    if not os.path.exists(SAMPLE_CSV):
        raise HTTPException(status_code=500, detail="Sample dataset not found.")
    df = pd.read_csv(SAMPLE_CSV)
    return run_preprocessing_pipeline(df, outlier_col=outlier_col, corr_threshold=corr_threshold)


@app.post("/api/analytics/upload")
async def analytics_upload(
    file: UploadFile = File(...),
    outlier_col: Optional[str] = Form(None),
    corr_threshold: float = Form(0.90),
):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are supported.")
    raw = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(raw))
        return run_preprocessing_pipeline(df, outlier_col=outlier_col, corr_threshold=corr_threshold)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to process CSV: {exc}")


# Serve frontend static assets & index.html
if os.path.isdir(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.get("/")
    def serve_index():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

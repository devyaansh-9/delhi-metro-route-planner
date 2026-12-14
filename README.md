# Delhi Metro Route Planner & Intelligent Analytics Platform

A full-stack **GTFS Transit Routing Engine** and **From-Scratch Statistical Preprocessing Platform** built with **FastAPI**, a **declarative Datalog-style rule engine**, and an interactive **Leaflet + Chart.js** web interface.

## Key Features

### 1. GTFS Transit Data Pipeline & Datalog Route Engine (`backend/gtfs_loader.py`, `backend/datalog_engine.py`)
- Parses standard **GTFS** transit feeds (`routes.txt`, `stops.txt`, `trips.txt`, `stop_times.txt`, `fare_attributes.txt`, `fare_rules.txt`), including **>24h late-night GTFS timestamps** (e.g., `24:10:00`, `25:30:00`).
- Ships with a realistic **Delhi Metro GTFS dataset** covering **7 lines** (Yellow, Blue, Red, Violet, Magenta, Pink, Airport Express), **51 stations** with real GPS coordinates, major interchange hubs, and DMRC slab fares.
- Declarative relational knowledge base (`RouteHasStop`, `TripFare`) supporting 4 inference queries (all sorted by fare ascending, capped at 5 results per category):
  - **`DirectRoute(X, Y, R, P)`** — direct single-line journeys
  - **`Transfer1Route(X, Y, R1, Z, R2, P)`** — 1-transfer journeys across distinct lines (`R1 != R2`)
  - **`Transfer2Route(X, Y, R1, Z1, R2, Z2, R3, P)`** — 2-transfer journeys across 3 distinct lines
  - **`AvoidStopRoute(X, Y, AvoidStop, R, P)`** — routes skipping a specified station

### 2. From-Scratch Data Preprocessing & Statistical Lab (`backend/analytics.py`)
- **Missing Value Analysis:** Reports missing counts/percentages per feature and performs median imputation.
- **IQR Outlier Capping:** Computes Q1, Q3, IQR, and 1.5x bounds on `yield` (or any target column), caps lower/upper outliers, and visualizes before/after distributions.
- **Zero-Library Statistical Primitives:** Implements `manual_variance`, `manual_covariance`, and `manual_correlation` completely from scratch in pure Python.
- **Collinear Feature Selection:** Computes the full correlation matrix and automatically drops redundant features exceeding `|r| > 0.90` (configurable), with support for **custom CSV uploads**.

### 3. Interactive Web Application (`frontend/`)
- **Live Delhi Metro Map (Leaflet):** Color-coded lines, interchange hub markers, preset journeys, and click-to-highlight route visualization with transfer markers.
- **Statistical & Preprocessing Lab (Chart.js):** Interactive before/after outlier charts, per-feature histograms, correlation matrix heatmap, and clean dataframe preview.
- **Knowledge Base Inspector & Swagger UI:** Inspect loaded relational facts, Datalog rules, and live OpenAPI docs at `/docs`.

---

## Tech Stack
- **Backend:** Python 3.10+, FastAPI, Uvicorn, Pydantic, Pandas
- **Frontend:** Vanilla JS, HTML5, CSS3, Leaflet.js, Chart.js
- **Testing:** `unittest` / `pytest`

---

## Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Start the Server
```bash
uvicorn backend.main:app --reload
```
Open **`http://localhost:8000`** in your browser (Swagger API docs at **`http://localhost:8000/docs`**).

### 3. Run the Test Suite
```bash
python -m unittest discover -s tests -v
```

### 4. (Optional) Regenerate the GTFS & Sample Datasets
```bash
python scripts/generate_data.py
```

---

## Project Structure
```text
.
├── backend/
│   ├── main.py              # FastAPI REST API + static frontend serving
│   ├── models.py            # Pydantic schemas
│   ├── gtfs_loader.py       # GTFS feed parser (>24h timestamp support)
│   ├── datalog_engine.py    # Relational KB & Direct/1-Transfer/2-Transfer/Avoid rules
│   └── analytics.py         # From-scratch preprocessing, IQR capping & manual statistics
├── data/
│   ├── gtfs/                # Delhi Metro GTFS feed (7 lines, 51 stations, 668 fare rules)
│   └── sample_dataset.csv   # Sample numerical dataset for the Analytics Lab
├── frontend/
│   ├── index.html           # Multi-tab SPA
│   ├── styles.css           # Dark-mode responsive UI
│   └── app.js               # Leaflet map, route highlighting & Chart.js visualizations
├── scripts/
│   └── generate_data.py     # Reproducible GTFS & sample dataset generator
├── tests/
│   └── test_suite.py        # Unit & API integration tests
└── requirements.txt
```

# STM Transit Stop Rating System

Rate Montreal's 9,000+ bus stops on a 1-5 star scale based on real-time schedule adherence. Collects GTFS-Realtime data from the STM API, computes on-time performance, average delay, and cancellation rate for each stop, then assigns a star rating with a confidence score.

Built with Python, SQLAlchemy, and a static HTML/CSS/JS dashboard.

## Try it locally (no API key needed)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/seed_demo_data.py --reset   # generates 30 days of synthetic data
python scripts/export_data.py              # exports DB to dashboard JSON
python -m http.server 8080                 # serve the dashboard
```

Open http://localhost:8080. The demo seeds 29 stops across 4 pilot routes with ~32K observations.

### With Docker

```bash
docker build -t transit-rating .
docker run -p 8080:8080 transit-rating
```

The image seeds demo data and exports at build time, so it starts immediately.

## How the rating works

Each stop earns 1-5 stars based on three criteria (all must be met):

| Stars | On-Time Performance | Avg Delay | Cancellation Rate |
|-------|--------------------:|----------:|------------------:|
| 5     | >= 90%              | <= 2 min  | <= 5%             |
| 4     | >= 80%              | <= 4 min  | <= 10%            |
| 3     | >= 70%              | <= 6 min  | <= 15%            |
| 2     | >= 60%              | <= 10 min | <= 25%            |
| 1     | Below 2-star thresholds |       |                   |

**On-time** = arrives within -1 to +5 minutes of the schedule. A minimum of 30 observations is required before a rating is calculated. Ratings include a confidence level (LOW / MEDIUM / HIGH) based on observation count.

## Data pipeline

```
STM GTFS-RT API  -->  Collector  -->  Cleaner  -->  Aggregator  -->  Rating Engine
                                                                          |
                                                                    Static HTML
                                                                    Dashboard
```

1. **Collection** - fetches trip updates from the STM GTFS-Realtime API every 60s (peak) / 5 min (off-peak)
2. **Cleaning** - validates fields, deduplicates, flags delay outliers, scores data quality 0-1
3. **Aggregation** - rolls observations into daily metrics per stop (OTP, delay stats, cancellation rate)
4. **Rating** - computes weighted star rating over configurable period with confidence scoring
5. **Export** - extracts all data to JSON for the static dashboard
6. **Dashboard** - four views: Overview (KPIs + charts), Map, Rankings, Stop Detail

## Project structure

```
index.html                static HTML/CSS/JS dashboard
src/
  collectors/             GTFS static & realtime parsers
  processors/             cleaner, matcher, aggregator
  analytics/              metrics calculator, rating engine
  database/               SQLAlchemy models, query helpers
  visualization/          Streamlit dashboard (legacy), Plotly charts
scripts/
  setup_db.py             create tables
  seed_demo_data.py       generate demo data (no API key)
  export_data.py          export DB to data/dashboard.json
  collect_data.py         live data collection (needs API key)
  demo_pipeline.py        end-to-end pipeline walkthrough
tests/                    pytest suite (unit + integration)
config/constants.py       rating thresholds, API params
```

## Live data collection

To collect real STM data, register at the [STM Developer Portal](https://portail.developpeurs.stm.info/apihub) and add your key:

```bash
echo "STM_API_KEY=your_key_here" > .env
python scripts/setup_db.py
python scripts/collect_data.py
python scripts/export_data.py   # re-export after collecting
```

## Running tests

```bash
pytest tests/ -v --cov=src
```

## Tech stack

Python 3.10+ | SQLAlchemy | SQLite (dev) / PostgreSQL (prod) | Static HTML/CSS/JS | Leaflet.js | GTFS-Realtime Protocol Buffers

## License

MIT

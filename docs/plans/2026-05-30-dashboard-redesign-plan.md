# Dashboard Redesign Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the Streamlit dashboard with a single static `index.html` that loads a pre-generated JSON file and renders a professional data dashboard.

**Architecture:** Python export script reads SQLite DB and writes `data/dashboard.json`. A standalone `index.html` with embedded CSS/JS loads that JSON and renders four tab views (Overview, Map, Rankings, Stop Detail). Leaflet.js from CDN for the map. SVG charts built with vanilla JS. No build tools.

**Tech Stack:** Python (export script), HTML/CSS/JS (dashboard), Leaflet.js (CDN), Google Fonts (Fira Sans + Fira Code), Lucide Icons (CDN)

**Design doc:** `docs/plans/2026-05-30-dashboard-redesign.md`

---

### Task 1: Create the data export script

**Files:**
- Create: `scripts/export_data.py`

**Step 1: Write export_data.py**

This script reads the SQLite DB and writes `data/dashboard.json` with this shape:

```json
{
  "generated_at": "2026-05-30T12:00:00",
  "summary": {
    "total_observations": 32455,
    "on_time_performance": 0.756,
    "avg_delay_seconds": 245.3,
    "cancellation_rate": 0.112,
    "active_stops": 29,
    "active_routes": 4
  },
  "rating_distribution": {"5": 7, "4": 7, "3": 7, "2": 5, "1": 3},
  "stops": [
    {
      "stop_id": "51201",
      "stop_name": "Sherbrooke / Atwater",
      "lat": 45.4882,
      "lon": -73.5844,
      "route_id": "24",
      "route_name": "Sherbrooke",
      "star_rating": 5,
      "otp": 0.93,
      "avg_delay_seconds": 80.0,
      "cancellation_rate": 0.02,
      "confidence": "HIGH",
      "observation_count": 1120,
      "daily_metrics": [
        {"date": "2026-05-01", "otp": 0.92, "avg_delay": 85.0, "observations": 38}
      ]
    }
  ]
}
```

The script should:
- Use the same DB connection logic as `seed_demo_data.py` (SQLAlchemy, env vars)
- Query `Stop`, `StopRating`, `DailyMetric`, `Observation`, `Route` models
- For each stop: join its latest rating + all daily metrics + its route info
- Compute system-wide summary stats from `Observation` table
- Write to `data/dashboard.json` with `json.dump(..., indent=2)`

Key queries:
- Summary stats: reuse the same logic as `queries.py:get_system_wide_statistics()` but compute from `DailyMetric` aggregates for speed
- Per-stop: join `Stop` + `StopRating` + `Route` (via `Observation.route_id`) + all `DailyMetric` rows ordered by date
- Rating distribution: `GROUP BY star_rating, COUNT(*)`

**Step 2: Run it and verify output**

```bash
cd /Users/timhunter/Developer/revival/repos/transit-rating
source .venv/bin/activate
python scripts/export_data.py
python -c "import json; d=json.load(open('data/dashboard.json')); print(f'stops: {len(d[\"stops\"])}, obs: {d[\"summary\"][\"total_observations\"]}')"
```

Expected: `stops: 29, obs: 32455` (approximately)

**Step 3: Commit**

```bash
git add scripts/export_data.py data/dashboard.json
git commit -m "feat: Add data export script for static dashboard"
```

---

### Task 2: Create the static HTML dashboard

**Files:**
- Create: `index.html`

This is the main deliverable. Single file with embedded `<style>` and `<script>`. It must:

**Structure:**
```
<header> — "STM Transit Rating" title + subtitle
<nav>    — Tab bar: Overview | Map | Rankings | Stop Detail
<main>   — Tab content panels (one visible at a time)
<footer> — "Data generated on {date}" + "Demo data" note
```

**CSS requirements (embedded in `<style>`):**
- CSS custom properties for all design tokens (colors, fonts, spacing)
- Google Fonts: Fira Sans (400,500,600,700) + Fira Code (400,500)
- Lucide icons via CDN (`unpkg.com/lucide-static`)
- Base: `box-sizing: border-box`, 16px body, `#F8FAFC` background
- `.kpi-grid`: CSS Grid, 4 columns desktop, 2 tablet, 1 phone
- `.kpi-card`: white bg, `border-left: 4px solid` (colored by context), subtle box-shadow, padding 1.5rem
- `.kpi-value`: Fira Code, 2rem, font-weight 600
- `.kpi-label`: Fira Sans, 0.875rem, `#64748B`
- `.tab-bar`: flex row, gap 0, border-bottom `#DBEAFE`
- `.tab`: padding 0.75rem 1.5rem, cursor pointer, border-bottom 3px transparent
- `.tab.active`: border-bottom-color `#1E40AF`, color `#1E40AF`, font-weight 600
- `.data-table`: width 100%, border-collapse, font-size 0.875rem
- `.data-table th`: clickable (cursor pointer), `#F8FAFC` bg, sticky top
- `.data-table tr:nth-child(even)`: `#F8FAFC` bg
- `.data-table tr:hover`: `#DBEAFE` bg
- `.rating-dot`: 12px circle, inline-block, colored by star rating
- `.chart-container`: position relative, SVG fills container
- Responsive: `@media (max-width: 768px)` and `@media (max-width: 480px)`
- `@media (prefers-reduced-motion: reduce)`: disable transitions
- Focus rings: `outline: 2px solid #1E40AF; outline-offset: 2px` on `:focus-visible`

**JS requirements (embedded in `<script>`):**

1. **Data loading:** `fetch('data/dashboard.json')` on DOMContentLoaded, then call `render(data)`

2. **Tab navigation:**
   - `switchTab(tabName)` — hides all panels, shows selected, updates active class
   - Keyboard: arrow keys move between tabs, Enter/Space activates
   - `role="tablist"`, `role="tab"`, `role="tabpanel"` ARIA attributes

3. **Overview tab:**
   - Render 4 KPI cards from `data.summary` (observations, OTP %, avg delay in minutes, cancellation %)
   - Render horizontal bar chart SVG from `data.rating_distribution`
   - Bar colors: `#16A34A` (5★), `#65A30D` (4★), `#D97706` (3★), `#EA580C` (2★), `#DC2626` (1★)
   - Count label at end of each bar
   - Show active stops and routes counts below

4. **Map tab:**
   - Initialize Leaflet map centered on `[45.5017, -73.5673]`, zoom 12
   - Tile layer: OpenStreetMap
   - For each stop: `L.circleMarker` at `[lat, lon]`, radius 10, color by star rating
   - Popup on click: stop name, rating (N★), OTP %, avg delay
   - "View details" link in popup calls `switchTab('detail')` and `selectStop(stopId)`

5. **Rankings tab:**
   - Render `<table>` from `data.stops`
   - Columns: Stop Name, Route, Rating (dot + number), OTP, Avg Delay, Confidence
   - Sortable: click header to sort asc/desc, toggle on re-click
   - `aria-sort` attribute on active column
   - Row click calls `switchTab('detail')` and `selectStop(stopId)`

6. **Stop Detail tab:**
   - Empty state: "Select a stop from the Map or Rankings tab"
   - When a stop is selected:
     - Header: stop name, route badge, coordinates
     - Rating card: large star count, OTP %, avg delay, cancellation %, confidence badge
     - OTP trend line chart (SVG): X axis = dates from `daily_metrics`, Y axis = OTP %
       - Gridlines at 90%, 80%, 70% (dashed, labeled "5★", "4★", "3★")
       - Dots at each data point, tooltip on hover showing date + exact OTP
       - Y axis 0-100%, X axis auto-spaced dates
     - Daily observations bar chart below (optional, simple)

**External dependencies (CDN):**
- Leaflet CSS + JS: `unpkg.com/leaflet@1.9.4/dist/`
- Google Fonts: `fonts.googleapis.com/css2?family=Fira+Code:wght@400;500&family=Fira+Sans:wght@400;500;600;700`
- Lucide: `unpkg.com/lucide@latest` (JS module for icons)

**Step 1: Create index.html with full embedded CSS and JS**

Write the complete file. This is a large file (~800-1000 lines) but it is self-contained.

**Step 2: Verify it works**

```bash
# Serve the directory and open in browser
cd /Users/timhunter/Developer/revival/repos/transit-rating
python -m http.server 8080
# Open http://localhost:8080 in browser
```

Check:
- [ ] All 4 tabs navigate correctly
- [ ] Overview shows KPI cards and rating bar chart
- [ ] Map shows 29 markers colored by rating
- [ ] Rankings table is sortable
- [ ] Clicking a stop on map or table shows detail view
- [ ] OTP trend chart renders in detail view
- [ ] Responsive at 480px and 768px widths

**Step 3: Commit**

```bash
git add index.html
git commit -m "feat: Add static HTML dashboard replacing Streamlit"
```

---

### Task 3: Update Dockerfile

**Files:**
- Modify: `Dockerfile`

**Step 1: Rewrite Dockerfile**

The new Dockerfile should:
- Use `python:3.11-slim` base
- Install requirements (still needed for seed + export scripts)
- Copy application
- Run seed script, then export script
- Serve `index.html` via Python's http.server on port 8080

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Seed demo data and export to JSON
RUN python scripts/seed_demo_data.py --reset && \
    python scripts/export_data.py

EXPOSE 8080

HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080')" || exit 1

CMD ["python", "-m", "http.server", "8080"]
```

**Step 2: Commit**

```bash
git add Dockerfile
git commit -m "fix: Update Dockerfile for static dashboard"
```

---

### Task 4: Update README

**Files:**
- Modify: `README.md`

**Step 1: Update quickstart and instructions**

Changes needed:
- Local quickstart: add `python scripts/export_data.py` step, change `streamlit run` to `python -m http.server 8080`, update URL to `:8080`
- Docker section: update exposed port to 8080
- Remove Streamlit from tech stack description, add "Static HTML/CSS/JS dashboard"
- Update project structure to show `index.html` and `scripts/export_data.py`
- Keep everything else (rating methodology, pipeline description, live data collection)

**Step 2: Commit**

```bash
git add README.md
git commit -m "docs: Update README for static dashboard"
```

---

### Task 5: Final verification

**Step 1: Run full pipeline locally**

```bash
cd /Users/timhunter/Developer/revival/repos/transit-rating
source .venv/bin/activate
python scripts/seed_demo_data.py --reset
python scripts/export_data.py
python -m http.server 8080
```

Open http://localhost:8080 and verify all tabs work.

**Step 2: Run tests**

```bash
pytest tests/ -v
```

Expected: all 12 tests still pass (we didn't touch `src/`).

**Step 3: Push**

```bash
git push
```

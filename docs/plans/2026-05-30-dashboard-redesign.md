# Dashboard Redesign: Static HTML

## Goal

Replace the Streamlit dashboard with a single static `index.html` that looks like a professional data product. No server, no build tools, no framework — just HTML/CSS/JS loading a pre-generated JSON file.

## Architecture

- `scripts/export_data.py` reads SQLite DB, writes `data/dashboard.json`
- `index.html` loads `dashboard.json` at startup, renders everything client-side
- Leaflet.js for the map (loaded from CDN)
- All charts are vanilla SVG (no charting library)
- Google Fonts loaded from CDN (Fira Sans + Fira Code)
- Lucide icons from CDN

## Pages (tabs)

1. **Overview** — 4 KPI cards (total observations, system OTP, avg delay, cancellation rate) + rating distribution bar chart + active stops/routes counts
2. **Map** — Leaflet map centered on Montreal, circle markers colored by star rating, click to navigate to Stop Detail
3. **Rankings** — Sortable table of all stops with columns: name, route, rating (colored dots), OTP, avg delay, confidence
4. **Stop Detail** — Selected via map click or table row click. Shows stop name/location, rating card, OTP trend line chart, daily metrics

## Design System

### Colors

| Token | Value | Usage |
|-------|-------|-------|
| primary | #1E40AF | Headers, active tab, primary actions |
| secondary | #3B82F6 | Charts, links |
| background | #F8FAFC | Page background |
| card-bg | #FFFFFF | Card surfaces |
| border | #DBEAFE | Card borders |
| text | #1E293B | Body text |
| text-muted | #64748B | Secondary text |
| grid | #E2E8F0 | Chart gridlines |
| star-5 | #16A34A | 5-star rating |
| star-4 | #65A30D | 4-star rating |
| star-3 | #D97706 | 3-star rating |
| star-2 | #EA580C | 2-star rating |
| star-1 | #DC2626 | 1-star rating |

### Typography

- Headings + body: Fira Sans (400, 500, 600, 700)
- Numbers + data: Fira Code (400, 500)
- Base size: 16px
- Tabular figures for data alignment

### Components

- **KPI cards:** White bg, subtle shadow, colored left border, large Fira Code number, small label. 4-across desktop, 2x2 mobile.
- **Bar chart:** Horizontal bars, colored by star rating, count labels. SVG.
- **Line chart:** OTP trend over time, gridlines, tooltips on hover. SVG.
- **Table:** Alternating row bg, sortable headers (click), hover highlight, colored dots for ratings.
- **Map:** Leaflet tiles, circle markers colored by rating, popup on click with stop details.
- **Tab bar:** Horizontal at top, underline indicator on active tab.

### Responsive

- Desktop: full grid layout
- Tablet (<=768px): 2-column KPI grid, table scrolls horizontally
- Phone (<=480px): single column, tab bar scrolls horizontally

### Accessibility

- Contrast >= 4.5:1 for all text
- Focus rings on interactive elements
- Keyboard navigation for tabs and table sorting
- Color is not the only indicator (star count shown as number alongside colored dots)
- prefers-reduced-motion respected (no chart animations)

## Files to create/modify

- `scripts/export_data.py` (new) — Python script to export DB to JSON
- `index.html` (new) — Complete static dashboard
- `Dockerfile` — Update entrypoint to serve static file instead of Streamlit
- `README.md` — Update quickstart instructions

## Files to keep (no changes)

- `src/` — All Python source stays as-is
- `scripts/seed_demo_data.py` — Still needed to populate the DB before export
- `data/stm_transit.db` — Source of truth for the export script

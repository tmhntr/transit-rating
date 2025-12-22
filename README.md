# STM Transit Stop Performance Rating System

A comprehensive transit stop rating system for Montreal's STM that evaluates stop reliability based on schedule adherence, delay patterns, and service quality.

## Features

- **Real-time Data Collection**: Continuously fetches GTFS-Realtime data from STM API
- **Performance Metrics**: Calculates on-time performance, delays, and cancellation rates
- **Star Ratings**: 1-5 star ratings for each stop based on reliability
- **Interactive Dashboard**: Streamlit-based web interface for exploring ratings
- **Data Quality Monitoring**: Validates and cleans observation data
- **Comprehensive Analytics**: System-wide statistics and stop-level insights

## Quick Start

### Prerequisites

- Python 3.10+
- STM API key ([register here](https://portail.developpeurs.stm.info/apihub))
- PostgreSQL 15+ (recommended) or SQLite (for development)

### Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/transit-rating.git
cd transit-rating
```

2. Create virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Configure environment:
```bash
cp config/.env.example .env
# Edit .env and add your STM_API_KEY
```

5. Initialize database:
```bash
python scripts/setup_db.py
```

6. (Optional) Load GTFS static data:
```bash
# Download GTFS file first
wget http://www.stm.info/sites/default/files/gtfs/gtfs_stm.zip -O data/raw/gtfs_stm.zip

# Load into database
python scripts/setup_db.py --load-gtfs data/raw/gtfs_stm.zip
```

## Usage

### Data Collection

Start continuous data collection:
```bash
python scripts/collect_data.py
```

Run in test mode (5 iterations):
```bash
python scripts/collect_data.py --test
```

### Calculate Metrics

Calculate metrics for a specific stop:
```bash
python -m src.analytics.metrics --stop-id 12345 --days 30
```

### Launch Dashboard

Start the interactive web dashboard:
```bash
streamlit run src/visualization/dashboard.py
```

Then open your browser to http://localhost:8501

## Project Structure

```
stm-transit-rating/
├── src/
│   ├── collectors/       # GTFS static & real-time data collection
│   ├── processors/       # Data cleaning, matching, aggregation
│   ├── analytics/        # Metrics and rating calculations
│   ├── database/         # Database models and queries
│   └── visualization/    # Plotting and dashboard
├── scripts/              # Utility scripts
├── tests/                # Test suite
├── data/                 # Data storage (gitignored)
├── docs/                 # Documentation
└── config/               # Configuration files
```

## Rating System

Stops are rated on a 1-5 star scale based on three criteria:

| Rating | OTP | Avg Delay | Cancel Rate |
|--------|-----|-----------|-------------|
| ⭐⭐⭐⭐⭐ | ≥90% | ≤120s | ≤5% |
| ⭐⭐⭐⭐ | ≥80% | ≤240s | ≤10% |
| ⭐⭐⭐ | ≥70% | ≤360s | ≤15% |
| ⭐⭐ | ≥60% | ≤600s | ≤25% |
| ⭐ | Below 2-star thresholds |

**On-Time Definition**: Arrival within -1 to +5 minutes of scheduled time

**Minimum Data**: 30 observations required for reliable rating

## Configuration

Key configuration options in `.env`:

```env
# API Configuration
STM_API_KEY=your_api_key_here
STM_API_BASE_URL=https://api.stm.info/pub/od/gtfs-rt/ic/v2/

# Database
DB_TYPE=sqlite  # or postgresql
SQLITE_PATH=data/stm_transit.db

# Data Collection
PEAK_HOUR_INTERVAL=60       # seconds (7-9 AM, 4:30-6:30 PM)
OFF_PEAK_INTERVAL=300       # seconds
MAX_RETRIES=3

# Logging
LOG_LEVEL=INFO
```

## Development

### Running Tests

Run full test suite:
```bash
pytest tests/ -v --cov=src
```

Run specific test file:
```bash
pytest tests/unit/test_metrics.py -v
```

### Code Quality

Format code:
```bash
black src/ tests/
```

Lint code:
```bash
flake8 src/ tests/
```

Type checking:
```bash
mypy src/
```

## Documentation

- [API Setup Guide](docs/api_setup.md) - How to obtain and configure STM API key
- [Methodology](docs/methodology.md) - Detailed explanation of rating algorithm
- [Deployment Guide](docs/deployment.md) - Production deployment instructions

## Data Sources

- **GTFS Static**: http://www.stm.info/sites/default/files/gtfs/gtfs_stm.zip
- **GTFS-Realtime**: https://api.stm.info/pub/od/gtfs-rt/ic/v2/
- **STM Developer Portal**: https://portail.developpeurs.stm.info/apihub

## Architecture

The system follows a pipeline architecture:

1. **Collection**: Fetch GTFS-Realtime data at appropriate intervals
2. **Processing**: Clean, validate, and match observations with schedules
3. **Aggregation**: Compute daily metrics per stop
4. **Rating**: Calculate star ratings based on performance thresholds
5. **Visualization**: Display results in interactive dashboard

## Performance

- **Data Collection**: ~10,000+ observations per day per route
- **Database**: Optimized indexes for fast queries
- **Dashboard**: Cached queries for responsive UI
- **Rate Limiting**: Respects STM API limits (10 req/sec, 10k/day)

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'feat: add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

Follow conventional commit format: `feat:`, `fix:`, `docs:`, `test:`, etc.

## License

MIT License - see LICENSE file for details

## Acknowledgments

- STM for providing open data APIs
- GTFS specification maintainers
- Montreal transit community

## Contact

For questions or support, please open an issue on GitHub.

---

**Note**: This is an independent project and is not affiliated with or endorsed by the STM (Société de transport de Montréal).

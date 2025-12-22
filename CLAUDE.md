# STM Transit Stop Performance Rating System

## Project Overview

Build a comprehensive transit stop rating system for Montreal's STM that evaluates stop reliability based on schedule adherence, delay patterns, and service quality.

## Tech Stack

- **Language**: Python 3.10+
- **Data Processing**: pandas 2.0+, numpy
- **APIs**: requests, gtfs-realtime-bindings
- **Database**: PostgreSQL 15+ with TimescaleDB (or SQLite for development)
- **Visualization**: matplotlib, plotly, folium
- **Web Framework**: Streamlit (for dashboard)
- **Testing**: pytest, pytest-cov
- **Environment**: python-dotenv for configuration

## Project Structure

```
stm-transit-rating/
├── data/                      # Data storage
│   ├── raw/                  # Raw GTFS downloads
│   ├── processed/            # Cleaned datasets
│   └── cache/                # API response cache
├── src/
│   ├── collectors/           # Data collection modules
│   │   ├── gtfs_static.py   # Static GTFS parser
│   │   └── gtfs_realtime.py # Real-time feed consumer
│   ├── processors/           # Data processing pipeline
│   │   ├── cleaner.py       # Data validation/cleaning
│   │   ├── matcher.py       # Match scheduled vs actual
│   │   └── aggregator.py    # Metric aggregation
│   ├── analytics/            # Performance metrics
│   │   ├── metrics.py       # OTP, delay calculations
│   │   └── rating.py        # Rating algorithm
│   ├── database/             # Database operations
│   │   ├── models.py        # Schema definitions
│   │   └── queries.py       # Common queries
│   └── visualization/        # Dashboards
│       ├── plots.py         # Chart generation
│       └── dashboard.py     # Streamlit app
├── tests/                    # Test suite
│   ├── unit/                # Unit tests
│   ├── integration/         # Integration tests
│   └── fixtures/            # Test data
├── scripts/                  # Utility scripts
│   ├── setup_db.py          # Database initialization
│   └── collect_data.py      # Scheduled data collection
├── docs/                     # Documentation
│   ├── api_setup.md         # STM API registration
│   ├── methodology.md       # Rating algorithm docs
│   └── deployment.md        # Deployment guide
├── config/
│   ├── .env.example         # Environment template
│   └── constants.py         # Project constants
├── CLAUDE.md                # This file
├── requirements.txt         # Python dependencies
├── pyproject.toml           # Project metadata
└── README.md                # User-facing documentation
```

## Key Commands

- `python scripts/setup_db.py` - Initialize database schema
- `python scripts/collect_data.py` - Run data collection (continuous)
- `pytest tests/ -v --cov=src` - Run test suite with coverage
- `streamlit run src/visualization/dashboard.py` - Launch dashboard
- `python -m src.analytics.metrics --stop-id 12345` - Calculate metrics for specific stop

## Development Workflow

1. **Data Collection**: Always run collectors with rate limiting and error handling
1. **Data Processing**: Validate data before inserting into database
1. **Testing**: Write tests before implementing new features (TDD approach)
1. **Commits**: Use conventional commits (feat:, fix:, docs:, test:)
1. **Documentation**: Update methodology.md when changing rating algorithm

## API Configuration

- **STM API Key**: Store in `.env` as `STM_API_KEY`
- **Rate Limits**: 10 req/sec, 10,000 req/day per account
- **Base URL**: `https://api.stm.info/pub/od/gtfs-rt/ic/v2/`
- **Static GTFS**: Download from `http://www.stm.info/sites/default/files/gtfs/gtfs_stm.zip`

## Data Collection Rules

- Fetch trip updates every 60 seconds during peak hours (7-9 AM, 4:30-6:30 PM)
- Fetch every 5 minutes during off-peak
- Cache vehicle positions for 30 seconds
- Retry failed requests with exponential backoff (max 3 attempts)
- Log all API errors to `logs/api_errors.log`

## Database Schema Essentials

- **stops**: STM stop metadata (9,090 stops)
- **schedules**: Planned arrival/departure times from GTFS
- **observations**: Real-time arrivals with delays
- **daily_metrics**: Pre-aggregated daily performance per stop
- **stop_ratings**: Star ratings with confidence scores
- Always use UTC timestamps, convert to America/Montreal for display

## Rating Algorithm Constants

```python
# On-Time Definition: -1 to +5 minutes from scheduled time
OTP_EARLY_THRESHOLD = -60  # seconds
OTP_LATE_THRESHOLD = 300   # seconds

# Star Rating Thresholds
FIVE_STAR = {'otp': 0.90, 'avg_delay': 120, 'cancel_rate': 0.05}
FOUR_STAR = {'otp': 0.80, 'avg_delay': 240, 'cancel_rate': 0.10}
THREE_STAR = {'otp': 0.70, 'avg_delay': 360, 'cancel_rate': 0.15}
TWO_STAR = {'otp': 0.60, 'avg_delay': 600, 'cancel_rate': 0.25}
# Below TWO_STAR = ONE_STAR

# Minimum observations for reliable rating
MIN_OBSERVATIONS = 30
```

## Testing Requirements

- Minimum 80% code coverage for all modules
- Mock external API calls in unit tests
- Use pytest fixtures for sample GTFS data
- Integration tests must use test database (not production)
- Test time zone conversions thoroughly (Montreal is UTC-5/UTC-4)

## Code Style

- Follow PEP 8 (enforced by black and flake8)
- Use type hints for all function signatures
- Docstrings: Google style for all public functions
- Variable names: snake_case, descriptive (e.g., `avg_delay_seconds` not `ad`)
- Constants: UPPER_CASE in config/constants.py

## Critical Implementation Notes

- **GTFS-Realtime Format**: Uses Protocol Buffers, not JSON
  - Must compile .proto file using `gtfs-realtime-bindings` library
  - Parse with `gtfs_realtime_pb2.FeedMessage()`
- **Trip Matching**: Join on `(trip_id, stop_id, scheduled_time)` to link real-time to schedule
- **Time Zones**: STM uses America/Montreal (EST/EDT)
  - All stored times in UTC
  - Convert to local for display only
- **Occupancy Data**: STM v2 API includes bus crowding levels (unique feature!)
  - Store occupancy in observations table
  - Consider in future rating enhancements

## Error Handling

- Network errors: Retry with exponential backoff
- Invalid data: Log to `logs/data_quality.log`, skip record
- Database errors: Rollback transaction, alert via logging
- Missing API key: Fail fast with clear error message

## Security

- Never commit `.env` file (in .gitignore)
- Use environment variables for all credentials
- Validate all user inputs in dashboard
- SQL queries: Use parameterized queries only (prevent injection)

## Performance Optimization

- Index database on `(stop_id, date)` for fast queries
- Cache frequently accessed stop metadata in memory
- Use pandas vectorized operations (avoid Python loops)
- Materialize daily_metrics view for dashboard queries

-----

## IMPLEMENTATION PHASES

### Phase 1: Foundation & Data Collection (Week 1-2)

**Objective**: Set up infrastructure and collect initial dataset

**Agent Role**: `Foundation Agent`
**Tasks**:

1. Set up project structure and dependencies
1. Implement GTFS static parser
1. Build GTFS-Realtime consumer with rate limiting
1. Design and create database schema
1. Collect 2-4 weeks of observations

**Deliverables**:

- Working data collector scripts
- Database with populated schedule and observation tables
- Test suite for collectors (80%+ coverage)

**Testing Agent Role**: `Foundation Test Agent`
**Verification**:

- Verify GTFS files parse correctly (all required tables present)
- Check real-time data collection runs for 1 hour without errors
- Validate database constraints and indexes
- Confirm timezone handling with sample queries

-----

### Phase 2: Data Processing Pipeline (Week 3)

**Objective**: Clean, validate, and prepare data for analysis

**Agent Role**: `Processing Agent`
**Tasks**:

1. Implement data cleaning functions
1. Build trip matching algorithm (scheduled vs. actual)
1. Handle missing data and outliers
1. Create data validation rules
1. Develop aggregation functions

**Deliverables**:

- Data processing pipeline modules
- Cleaned dataset ready for analysis
- Data quality reports

**Testing Agent Role**: `Processing Test Agent`
**Verification**:

- Test trip matching accuracy (>95% match rate)
- Validate outlier detection (test with synthetic data)
- Check aggregation correctness (manual verification on sample)
- Ensure no data loss during processing

-----

### Phase 3: Analytics & Rating Engine (Week 4)

**Objective**: Calculate metrics and generate stop ratings

**Agent Role**: `Analytics Agent`
**Tasks**:

1. Implement OTP calculation
1. Build delay metric functions
1. Calculate cancellation rates
1. Develop rating algorithm
1. Add confidence scoring

**Deliverables**:

- Metrics calculation module
- Rating algorithm with configurable thresholds
- Sample ratings for pilot routes

**Testing Agent Role**: `Analytics Test Agent`
**Verification**:

- Test OTP calculation with known schedules
- Validate rating thresholds with edge cases
- Check confidence scores make sense (low n = low confidence)
- Compare manual calculations vs. automated results

-----

### Phase 4: Visualization & Dashboard (Week 5)

**Objective**: Create interactive visualizations and web interface

**Agent Role**: `Visualization Agent`
**Tasks**:

1. Build core plotting functions
1. Create stop-level dashboard
1. Implement route comparison views
1. Add geographic map visualization
1. Design system-wide analytics page

**Deliverables**:

- Streamlit dashboard application
- Interactive charts and maps
- User guide for dashboard

**Testing Agent Role**: `Visualization Test Agent`
**Verification**:

- Test dashboard loads without errors
- Verify all plots render correctly
- Check map displays all stops with correct ratings
- Validate data updates in real-time

-----

### Phase 5: Optimization & Deployment (Week 6)

**Objective**: Optimize performance and prepare for production

**Agent Role**: `Deployment Agent`
**Tasks**:

1. Optimize database queries
1. Implement caching strategy
1. Add monitoring and logging
1. Write deployment documentation
1. Create user documentation

**Deliverables**:

- Production-ready application
- Deployment scripts
- Comprehensive documentation

**Testing Agent Role**: `Deployment Test Agent`
**Verification**:

- Load test dashboard with concurrent users
- Verify data collection runs continuously for 24+ hours
- Check all caching works correctly
- Validate deployment process end-to-end

-----

## Agent Handoff Protocol

### Between Implementation Phases

```markdown
# Handoff Template
## Completed Phase: [Phase Name]
- All deliverables: [list with checkmarks]
- Test results: [pass/fail with coverage]
- Known issues: [list any blockers]
- Files modified: [list paths]

## Next Phase Agent: [Agent Name]
- Context needed: [specific files to review]
- Dependencies: [what must work from previous phase]
- Expected inputs: [data/files required]
```

### Between Implementation and Testing

```markdown
# Testing Request
## Component: [module name]
- Functionality: [what it should do]
- Test data location: [path to fixtures]
- Expected behavior: [clear pass criteria]
- Edge cases: [list scenarios to test]
```

## Quality Gates

Each phase must pass before proceeding:

1. ✅ All tests pass with ≥80% coverage
1. ✅ Code passes linting (black, flake8)
1. ✅ Documentation updated
1. ✅ Testing agent approves implementation
1. ✅ No critical bugs in issue tracker

## Resources

- STM Developer Portal: https://portail.developpeurs.stm.info/apihub
- GTFS-Realtime Spec: https://gtfs.org/realtime/
- Project Documentation: See `docs/` folder
- API Examples: https://www.morningcashee.com/blog/2024/06/13/getting-realtime-transit-data/

## Notes

- Focus on bus stops (metro is too reliable for interesting analysis)
- Start with routes 24, 80, 139, 51 for pilot
- Winter data (Nov-Mar) will show weather impact
- Bus occupancy data is STM-specific bonus feature

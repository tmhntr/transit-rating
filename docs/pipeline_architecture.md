# Data Pipeline Architecture

## Overview

The STM Transit Rating System processes real-time transit data through a 6-stage pipeline, transforming raw API responses into actionable star ratings.

## Pipeline Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                    STM TRANSIT RATING PIPELINE                      │
└─────────────────────────────────────────────────────────────────────┘

┌──────────────┐
│   STAGE 1    │  DATA COLLECTION
│              │  ────────────────────────────────────────────
│ GTFS Static  │  Input:  STM API (GTFS-Realtime Protocol Buffers)
│   + Real-    │  Module: src/collectors/gtfs_realtime.py
│     time     │  Rate:   Peak: 60s | Off-peak: 300s
│              │  Output: Raw observations (trip_id, delays, etc.)
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   STAGE 2    │  DATA CLEANING & VALIDATION
│              │  ────────────────────────────────────────────
│ Data Cleaner │  Input:  Raw observations
│              │  Module: src/processors/cleaner.py
│              │  Steps:  1. Check required fields
│              │          2. Remove duplicates
│              │          3. Validate delays (-600s to +3600s)
│              │          4. Flag outliers
│              │          5. Calculate quality scores
│              │  Output: Cleaned observations + statistics
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   STAGE 3    │  DATABASE STORAGE
│              │  ────────────────────────────────────────────
│ SQLAlchemy   │  Input:  Cleaned observations
│   Models     │  Module: src/database/models.py
│              │  Table:  observations (indexed by stop_id, date)
│              │  Fields: trip_id, stop_id, delays, cancellations
│              │  Output: Persistent storage with indexes
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   STAGE 4    │  DATA AGGREGATION
│              │  ────────────────────────────────────────────
│  Aggregator  │  Input:  Observations from database
│              │  Module: src/processors/aggregator.py
│              │  Groups: By (stop_id, date)
│              │  Calcs:  • Count on-time, early, late, cancelled
│              │          • Mean, median, std of delays
│              │          • OTP percentage
│              │          • Cancellation rate
│              │  Output: Daily metrics (one row per stop per day)
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   STAGE 5    │  METRICS CALCULATION
│              │  ────────────────────────────────────────────
│   Metrics    │  Input:  Daily metrics over period (7-30 days)
│  Calculator  │  Module: src/analytics/metrics.py
│              │  Calcs:  • Weighted average OTP
│              │          • Weighted average delay
│              │          • Overall cancellation rate
│              │          • Reliability score (0-100)
│              │  Output: Period-level performance metrics
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   STAGE 6    │  RATING GENERATION
│              │  ────────────────────────────────────────────
│    Rating    │  Input:  Period metrics
│  Algorithm   │  Module: src/analytics/rating.py
│              │  Logic:  3-criteria thresholds (OTP, delay, cancel)
│              │  Checks: All 3 must pass for star level
│              │  Conf:   Based on observation count
│              │          • ≥100: HIGH (1.0)
│              │          • 50-99: MEDIUM (0.5-1.0)
│              │          • 30-49: LOW (0.0-0.5)
│              │  Output: Star rating (1-5) + confidence
└──────┬───────┘
       │
       ▼
┌──────────────┐
│   STAGE 7    │  VISUALIZATION
│              │  ────────────────────────────────────────────
│  Streamlit   │  Input:  Ratings + metrics from database
│  Dashboard   │  Module: src/visualization/dashboard.py
│              │  Views:  • System overview
│              │          • Stop lookup
│              │          • Top/worst rankings
│              │          • Performance trends
│              │  Charts: Plotly, Matplotlib, Folium maps
└──────────────┘
```

## Detailed Component Breakdown

### Stage 1: Data Collection

**File:** `src/collectors/gtfs_realtime.py`

**Purpose:** Fetch real-time transit data from STM API

**Process:**
1. **Rate Limiting** - Enforces 10 req/sec limit
2. **API Request** - Fetches Protocol Buffer data
3. **Parsing** - Decodes GTFS-Realtime format
4. **Extraction** - Pulls trip updates, vehicle positions, alerts

**Input:**
- STM API endpoint: `https://api.stm.info/pub/od/gtfs-rt/ic/v2/tripUpdates`
- API key from environment

**Output Example:**
```python
{
    'trip_id': 'TRIP_51_042',
    'route_id': 'ROUTE_51',
    'stop_id': '51001',
    'vehicle_id': 'BUS_1042',
    'scheduled_arrival': datetime(2025, 12, 22, 8, 15, 0),
    'actual_arrival': datetime(2025, 12, 22, 8, 17, 30),
    'delay_seconds': 150,  # 2.5 minutes late
    'is_cancelled': False,
    'occupancy_status': 'FEW_SEATS_AVAILABLE'
}
```

**Key Features:**
- Exponential backoff retry (max 3 attempts)
- Caching for 30 seconds
- Stale data detection (>5 min old)
- STM-specific occupancy data extraction

---

### Stage 2: Data Cleaning & Validation

**File:** `src/processors/cleaner.py`

**Purpose:** Ensure data quality and filter invalid observations

**Process:**
1. **Required Field Check**
   - trip_id, stop_id, scheduled_arrival must be present
   - Invalid → Rejected

2. **Duplicate Detection**
   - Key: (trip_id, stop_id, scheduled_arrival, observed_at)
   - Duplicates → Removed

3. **Delay Validation**
   - Must be numeric
   - Range: -1200s to +7200s (broader than outlier range)
   - Invalid → Set to None

4. **Outlier Flagging**
   - Outlier if: delay < -600s OR delay > +3600s
   - Flagged but NOT removed (for analysis)

5. **Quality Scoring**
   ```python
   score = 1.0
   if no actual_arrival: score -= 0.3
   if no delay_seconds: score -= 0.2
   if is_outlier: score -= 0.3
   if no vehicle_id: score -= 0.1
   if stale observation: score -= 0.2
   final_score = max(0.0, score)
   ```

**Statistics Generated:**
```python
{
    'total_input': 100,
    'total_output': 97,
    'duplicates': 2,
    'invalid_delay': 1,
    'outliers': 3,
    'rejection_rate': 0.03
}
```

---

### Stage 3: Database Storage

**File:** `src/database/models.py`

**Purpose:** Persist cleaned data with optimized schema

**Tables:**

**observations**
- `id` (PK, auto-increment)
- `trip_id`, `route_id`, `stop_id` (indexed)
- `scheduled_arrival`, `actual_arrival` (indexed)
- `delay_seconds`, `is_cancelled`
- `occupancy_status`, `data_quality_score`

**Indexes:**
```sql
CREATE INDEX idx_obs_stop_date ON observations(stop_id, scheduled_arrival);
CREATE INDEX idx_obs_trip_stop ON observations(trip_id, stop_id, scheduled_arrival);
```

**Query Performance:**
- Stop lookup: O(log n) with index
- Date range: O(log n + k) where k = results
- Typical query time: <50ms for 10k observations

---

### Stage 4: Data Aggregation

**File:** `src/processors/aggregator.py`

**Purpose:** Transform observations into daily performance metrics

**Aggregation Logic:**

For each (stop_id, date):

1. **Count Categories**
   ```python
   on_time = count(delay >= -60 AND delay <= 300)
   early = count(delay < -60)
   late = count(delay > 300)
   cancelled = count(is_cancelled = TRUE)
   ```

2. **Calculate Statistics**
   ```python
   avg_delay = mean(delays)           # excludes cancelled
   median_delay = median(delays)
   std_delay = std_dev(delays)
   p95_delay = percentile(delays, 95)
   ```

3. **Compute Rates**
   ```python
   otp = on_time / total_valid       # excludes cancelled
   cancel_rate = cancelled / total_scheduled
   data_completeness = valid_obs / total_obs
   ```

**Output:** `daily_metrics` table
```
stop_id | date       | total_obs | on_time | otp   | avg_delay | cancel_rate
51001   | 2025-12-22 | 100       | 87      | 0.935 | 148       | 0.070
```

---

### Stage 5: Metrics Calculation

**File:** `src/analytics/metrics.py`

**Purpose:** Calculate period-level performance metrics

**Period Aggregation (e.g., 30 days):**

1. **Weighted Averages**
   ```python
   # Weight by observation count per day
   total_weight = sum(daily.total_obs for daily in period)

   weighted_otp = sum(
       daily.otp * daily.total_obs
       for daily in period
   ) / total_weight

   weighted_delay = sum(
       daily.avg_delay * daily.total_obs
       for daily in period
   ) / total_weight
   ```

2. **Reliability Score** (0-100)
   ```python
   otp_score = otp * 50          # 50 points max
   delay_score = max(0, 30 - (avg_delay / 20))  # 30 points max
   cancel_score = (1 - cancel_rate) * 20        # 20 points max

   reliability = otp_score + delay_score + cancel_score
   ```

**Example Output:**
```python
{
    'otp': 0.935,                  # 93.5%
    'avg_delay': 148,              # seconds
    'cancel_rate': 0.070,          # 7%
    'reliability': 88.4,           # out of 100
    'total_observations': 3000
}
```

---

### Stage 6: Rating Generation

**File:** `src/analytics/rating.py`

**Purpose:** Convert metrics into actionable star ratings

**Star Determination Algorithm:**

```python
def determine_stars(otp, avg_delay, cancel_rate):
    # Must meet ALL three criteria for each level

    if (otp >= 0.90 and avg_delay <= 120 and cancel_rate <= 0.05):
        return 5  # Excellent

    if (otp >= 0.80 and avg_delay <= 240 and cancel_rate <= 0.10):
        return 4  # Good

    if (otp >= 0.70 and avg_delay <= 360 and cancel_rate <= 0.15):
        return 3  # Acceptable

    if (otp >= 0.60 and avg_delay <= 600 and cancel_rate <= 0.25):
        return 2  # Poor

    return 1  # Very Poor
```

**Confidence Calculation:**

```python
def calculate_confidence(observation_count):
    if observation_count >= 100:
        return (1.0, 'HIGH')
    elif observation_count >= 50:
        # Linear interpolation
        score = 0.5 + 0.5 * (observation_count - 50) / 50
        return (score, 'MEDIUM')
    else:  # 30-49
        score = 0.5 * (observation_count - 30) / 20
        return (score, 'LOW')
```

**Example Rating:**
```python
{
    'stop_id': '51001',
    'star_rating': 4,              # ⭐⭐⭐⭐
    'otp': 0.935,
    'avg_delay': 148,
    'cancel_rate': 0.070,
    'observation_count': 3000,
    'confidence_score': 1.0,
    'confidence_level': 'HIGH',
    'period_start': date(2025, 12, 22),
    'period_end': date(2026, 1, 20)
}
```

**Why 4 stars not 5?**
- ✅ OTP: 93.5% ≥ 90% (passes)
- ❌ Delay: 148s > 120s (fails 5-star threshold)
- ❌ Cancel: 7.0% > 5% (fails 5-star threshold)
- ✅ Meets all 4-star criteria

---

### Stage 7: Visualization

**File:** `src/visualization/dashboard.py`

**Purpose:** Interactive web interface for exploring ratings

**Dashboard Pages:**

1. **Overview**
   - System-wide OTP, delays, cancellations
   - Rating distribution chart
   - Active stops/routes count

2. **Stop Lookup**
   - Search by stop ID
   - Performance trend charts
   - Weekly heatmap
   - Current rating with explanation

3. **Rankings**
   - Top 10 rated stops
   - Bottom 10 rated stops
   - Sortable tables

4. **System Analytics**
   - Ratings by confidence level
   - Average metrics by star rating
   - Historical trends

**Chart Types:**
- Line charts: OTP trends over time (Plotly)
- Heatmaps: Performance by day of week (Plotly)
- Bar charts: Rating distribution (Plotly)
- Maps: Geographic rating visualization (Folium)

---

## Data Quality & Error Handling

### Quality Checks at Each Stage

**Stage 1 (Collection):**
- Network timeout handling
- Malformed protobuf detection
- Stale feed detection (>5 min)

**Stage 2 (Cleaning):**
- Missing field rejection
- Duplicate removal
- Outlier flagging (kept for analysis)

**Stage 3 (Storage):**
- Database constraint validation
- Transaction rollback on error
- Duplicate key handling

**Stage 4 (Aggregation):**
- Minimum observation threshold (5)
- Division by zero protection
- NULL handling in calculations

**Stage 5 (Metrics):**
- Weighted averaging protection
- Boundary checks (0.0-1.0 for rates)

**Stage 6 (Rating):**
- Minimum 30 observations required
- All criteria must pass
- Confidence scoring

### Logging & Monitoring

**Data Quality Logs Table:**
```sql
CREATE TABLE data_quality_logs (
    id SERIAL PRIMARY KEY,
    timestamp TIMESTAMP,
    issue_type VARCHAR(50),      -- MISSING_DATA, OUTLIER, etc.
    severity VARCHAR(20),          -- LOW, MEDIUM, HIGH, CRITICAL
    stop_id VARCHAR(50),
    description TEXT,
    resolved BOOLEAN DEFAULT FALSE
);
```

**Logged Issues:**
- Missing required fields
- Outlier delays
- Invalid data formats
- API failures
- Database errors

---

## Performance Characteristics

### Throughput

- **Collection:** 10 observations/second (API limit)
- **Cleaning:** 1000 observations/second
- **Aggregation:** 100 stops/second
- **Rating:** 50 stops/second (with DB queries)

### Latency

- **End-to-end:** 60 seconds from observation to database
- **Aggregation:** <5 seconds per day per stop
- **Dashboard load:** <2 seconds for stop lookup

### Storage

- **1 day (1 stop):** ~100 observations = 10 KB
- **30 days (1 stop):** ~3000 observations = 300 KB
- **1 year (9000 stops):** ~300M observations = 30 GB

### Optimization Strategies

1. **Database Indexes** - O(log n) lookups
2. **Batch Inserts** - 1000 rows at a time
3. **Materialized Views** - Pre-computed daily metrics
4. **Query Caching** - 5-minute TTL for dashboard
5. **Connection Pooling** - Reuse DB connections

---

## Key Design Decisions

### Why 3-Criteria Rating?

**Rationale:** Single metric (e.g., OTP) doesn't capture full experience
- **OTP:** Arrival predictability
- **Delay:** Magnitude of lateness
- **Cancellations:** Service reliability

**Example:** A stop could have 90% OTP but 10-minute average delays on late buses → Not truly 5-star

### Why -60s to +300s On-Time Window?

**Research-based:**
- Riders typically arrive 1-2 minutes early
- Slight earliness (-1 min) acceptable
- Up to 5 minutes late still acceptable for trip planning
- Beyond 5 minutes significantly impacts commute

### Why Confidence Scoring?

**Prevents:** Rating volatility from small sample sizes
- 30 observations minimum (statistical significance)
- 100+ observations for high confidence
- Transparency about data quality

### Why Daily Aggregation?

**Benefits:**
- Reduces storage (3000 obs → 1 daily metric)
- Enables time-series analysis (trends, seasonality)
- Faster dashboard queries
- Preserves granularity for detailed analysis

---

## Future Enhancements

1. **Real-time Dashboard** - WebSocket updates
2. **Weather Correlation** - Impact analysis
3. **Peak/Off-Peak Split** - Separate ratings
4. **Route-Level Metrics** - End-to-end trip ratings
5. **Predictive Analytics** - Forecast delays using ML
6. **Mobile App** - Stop ratings in navigation
7. **Alerts** - Notify when rating drops

---

## Summary

The pipeline transforms **raw API data** → **actionable ratings** through:

1. ✅ Reliable collection with retry logic
2. ✅ Rigorous data quality validation
3. ✅ Efficient database storage
4. ✅ Statistical aggregation
5. ✅ Evidence-based rating algorithm
6. ✅ Interactive visualization

**Result:** Users can make informed decisions about which bus stops are most reliable based on 3000+ observations per stop, updated daily.

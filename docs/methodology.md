# Rating Methodology

This document explains the methodology used to calculate transit stop performance ratings.

## Overview

The STM Transit Rating System evaluates bus stop reliability using a 5-star rating scale based on three key performance indicators:

1. **On-Time Performance (OTP)** - Percentage of arrivals within acceptable time window
2. **Average Delay** - Mean delay in seconds
3. **Cancellation Rate** - Percentage of scheduled trips that were cancelled

## On-Time Performance (OTP)

### Definition

An arrival is considered "on-time" if it occurs within the acceptable time window relative to the scheduled time:

- **Early Threshold**: -60 seconds (-1 minute)
- **Late Threshold**: +300 seconds (+5 minutes)

An arrival is on-time if: `-60s ≤ delay ≤ +300s`

### Rationale

This window balances rider expectations with operational realities:
- Slight earliness (-1 min) is acceptable as riders typically arrive early
- Up to 5 minutes late is tolerable for most commuters
- Beyond 5 minutes significantly impacts trip planning

### Calculation

```
OTP = (Number of on-time arrivals) / (Total valid arrivals) × 100%
```

Where "valid arrivals" excludes cancelled trips.

### Example

| Scenario | Scheduled | Actual | Delay | On-Time? |
|----------|-----------|---------|-------|----------|
| A | 08:00:00 | 08:00:30 | +30s | ✓ Yes |
| B | 08:10:00 | 08:14:00 | +240s | ✓ Yes |
| C | 08:20:00 | 08:26:00 | +360s | ✗ No (late) |
| D | 08:30:00 | 08:28:00 | -120s | ✗ No (early) |

**Result**: OTP = 2/4 = 50%

## Average Delay

### Calculation

Mean of all delay values (in seconds) for non-cancelled trips:

```
Avg Delay = Σ(actual_arrival - scheduled_arrival) / N
```

Where:
- Positive values = late
- Negative values = early
- N = number of valid observations

### Interpretation

- **< 120s (2 min)**: Excellent reliability
- **120-360s (2-6 min)**: Acceptable delays
- **> 600s (10 min)**: Poor reliability

### Example

Delays: [30, 240, -60, 180, 360]
```
Avg Delay = (30 + 240 - 60 + 180 + 360) / 5 = 150 seconds
```

## Cancellation Rate

### Definition

Percentage of scheduled trips that were cancelled (no actual arrival recorded).

### Calculation

```
Cancellation Rate = (Cancelled trips) / (Total scheduled trips) × 100%
```

### Severity Levels

- **< 5%**: Normal (occasional cancellations)
- **5-15%**: Concerning (service reliability issues)
- **> 15%**: Severe (major service problems)

## Star Rating Thresholds

A stop must meet **ALL THREE** criteria to achieve a rating level:

### 5 Stars ⭐⭐⭐⭐⭐ (Excellent)
- OTP ≥ 90%
- Avg Delay ≤ 120 seconds (2 minutes)
- Cancellation Rate ≤ 5%

### 4 Stars ⭐⭐⭐⭐ (Good)
- OTP ≥ 80%
- Avg Delay ≤ 240 seconds (4 minutes)
- Cancellation Rate ≤ 10%

### 3 Stars ⭐⭐⭐ (Acceptable)
- OTP ≥ 70%
- Avg Delay ≤ 360 seconds (6 minutes)
- Cancellation Rate ≤ 15%

### 2 Stars ⭐⭐ (Poor)
- OTP ≥ 60%
- Avg Delay ≤ 600 seconds (10 minutes)
- Cancellation Rate ≤ 25%

### 1 Star ⭐ (Very Poor)
- Below 2-star thresholds

### Example Rating Determination

**Stop A:**
- OTP: 88%
- Avg Delay: 150s
- Cancellation: 3%

**Result**: 4 Stars (meets all 4-star criteria, but not 5-star OTP threshold)

**Stop B:**
- OTP: 92%
- Avg Delay: 280s
- Cancellation: 4%

**Result**: 4 Stars (meets 5-star OTP and cancellation, but not delay threshold)

## Confidence Scoring

Ratings include a confidence score indicating data reliability:

### Confidence Levels

| Observations | Score | Level | Interpretation |
|--------------|-------|-------|----------------|
| ≥ 100 | 1.0 | HIGH | Highly reliable rating |
| 50-99 | 0.5-1.0 | MEDIUM | Moderately reliable |
| 30-49 | 0.0-0.5 | LOW | Limited data |
| < 30 | - | - | No rating (insufficient data) |

### Calculation

```python
if observations >= 100:
    confidence = 1.0, "HIGH"
elif observations >= 50:
    confidence = 0.5 + 0.5 * (observations - 50) / 50, "MEDIUM"
else:  # 30-49
    confidence = 0.5 * (observations - 30) / 20, "LOW"
```

## Data Quality Considerations

### Minimum Requirements

- **Minimum 30 observations** required for any rating
- Recommended: 100+ observations for reliable ratings
- Ideal: 200+ observations (2-3 weeks of data at peak hours)

### Outlier Detection

Delays are flagged as outliers if they exceed reasonable bounds:
- **Too early**: < -600 seconds (-10 minutes)
- **Too late**: > +3600 seconds (+60 minutes)

Outliers are:
- Flagged in data quality logs
- Included in calculations but monitored
- May indicate data quality issues or extreme incidents

### Data Completeness

Observations with missing critical fields are excluded:
- Missing trip_id, stop_id, or scheduled_arrival: excluded
- Missing actual_arrival: counted as potential cancellation
- Invalid delay values: set to null, not counted in averages

## Aggregation Methods

### Daily Metrics

Calculated for each stop, each day:
1. Count observations by category (on-time, early, late, cancelled)
2. Calculate average, median, std deviation of delays
3. Compute OTP and cancellation rate
4. Store in daily_metrics table

### Period Ratings

Ratings cover a time period (typically 7-30 days):
1. Retrieve all daily metrics for the period
2. Calculate weighted averages (by observation count)
3. Apply star rating thresholds
4. Compute confidence score
5. Store in stop_ratings table

## Edge Cases

### New Stops

- Must accumulate minimum observations before rating
- Initially shown as "Not Rated"
- Confidence increases over time

### Low-Frequency Routes

- May take longer to accumulate sufficient data
- Consider longer rating periods (e.g., 60 days)
- Display confidence level prominently

### Service Disruptions

- Major incidents can temporarily skew ratings
- Consider filtering extraordinary events
- Use rolling windows to smooth anomalies

### Overnight/Weekend Service

- Different service patterns may warrant separate ratings
- Currently aggregated together
- Future enhancement: separate peak/off-peak ratings

## Validation

### Quality Checks

1. **Sanity Checks**:
   - Delays within reasonable range (-10 to +60 min)
   - OTP between 0% and 100%
   - Cancellation rate between 0% and 100%

2. **Consistency Checks**:
   - Sum of early/on-time/late = total valid observations
   - Observation counts match across metrics

3. **Temporal Checks**:
   - No future observations
   - Reasonable observation density

## Algorithm Updates

### Version History

- **v1.0** (Current): Initial implementation with 3-metric system

### Future Enhancements

Planned improvements:
- Weather-adjusted ratings
- Peak vs off-peak separate ratings
- Route-level reliability scores
- Crowding impact on ratings (using occupancy data)
- Seasonal adjustments

### Change Process

Algorithm updates will:
1. Be documented with rationale
2. Include transition period for comparison
3. Recalculate historical ratings if methodology changes significantly

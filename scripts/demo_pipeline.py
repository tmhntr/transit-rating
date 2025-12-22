"""
STM Transit Rating System - Data Pipeline Demonstration

This script demonstrates the complete data pipeline from raw data collection
to final star ratings and visualization.
"""

import os
import sys
from pathlib import Path
from datetime import datetime, date, timedelta

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.database.models import Base, Stop, Route, Trip, Observation, DailyMetric
from src.processors.cleaner import DataCleaner
from src.processors.aggregator import DataAggregator
from src.analytics.metrics import MetricsCalculator
from src.analytics.rating import StopRatingCalculator


def print_section(title):
    """Print a formatted section header."""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def step1_setup_database():
    """Step 1: Set up database and create test data."""
    print_section("STEP 1: Database Setup & Sample Data Creation")

    # Create in-memory database
    engine = create_engine('sqlite:///:memory:', echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    print("✓ Database created with all tables")
    print("  Tables: stops, routes, trips, schedules, observations, daily_metrics, stop_ratings")

    # Create sample stops
    stops = [
        Stop(stop_id='51001', stop_name='Edouard-Montpetit / Côte-Sainte-Catherine',
             stop_lat=45.5017, stop_lon=-73.6173, location_type=0),
        Stop(stop_id='51002', stop_name='Edouard-Montpetit / Vincent-d\'Indy',
             stop_lat=45.5034, stop_lon=-73.6145, location_type=0),
        Stop(stop_id='80015', stop_name='Du Parc / Avenue des Pins',
             stop_lat=45.5087, stop_lon=-73.5751, location_type=0)
    ]

    for stop in stops:
        session.add(stop)

    session.commit()
    print(f"\n✓ Created {len(stops)} sample bus stops")
    for stop in stops:
        print(f"  - {stop.stop_id}: {stop.stop_name}")

    return session


def step2_collect_data(session):
    """Step 2: Simulate collecting real-time GTFS data."""
    print_section("STEP 2: Data Collection (GTFS-Realtime Simulation)")

    print("In production, this step would:")
    print("  1. Fetch data from STM API: https://api.stm.info/pub/od/gtfs-rt/ic/v2/tripUpdates")
    print("  2. Parse Protocol Buffer format using gtfs-realtime-bindings")
    print("  3. Extract trip updates for all active buses")
    print("  4. Respect rate limits (10 req/sec, 10k/day)")

    print("\nSimulating 100 observations for stop 51001 over one day...")

    base_time = datetime.utcnow().replace(hour=7, minute=0, second=0, microsecond=0)
    observations_raw = []

    # Simulate realistic transit data
    for i in range(100):
        # Every 8 minutes during morning rush (7-9 AM)
        time_offset = i * 8
        scheduled = base_time + timedelta(minutes=time_offset)

        # Simulate different scenarios
        if i % 15 == 0:  # ~6.7% cancellations
            # Cancelled trip
            obs = {
                'trip_id': f'TRIP_51_{i:03d}',
                'route_id': 'ROUTE_51',
                'stop_id': '51001',
                'vehicle_id': f'BUS_{1000 + i}',
                'scheduled_arrival': scheduled,
                'actual_arrival': None,
                'observed_at': scheduled,
                'delay_seconds': None,
                'is_cancelled': True,
                'occupancy_status': None
            }
        elif i % 10 == 0:  # ~10% significantly late
            delay = 420  # 7 minutes late
            obs = {
                'trip_id': f'TRIP_51_{i:03d}',
                'route_id': 'ROUTE_51',
                'stop_id': '51001',
                'vehicle_id': f'BUS_{1000 + i}',
                'scheduled_arrival': scheduled,
                'actual_arrival': scheduled + timedelta(seconds=delay),
                'observed_at': scheduled,
                'delay_seconds': delay,
                'is_cancelled': False,
                'occupancy_status': 'MANY_SEATS_AVAILABLE'
            }
        elif i % 5 == 0:  # ~20% slightly late
            delay = 240  # 4 minutes late
            obs = {
                'trip_id': f'TRIP_51_{i:03d}',
                'route_id': 'ROUTE_51',
                'stop_id': '51001',
                'vehicle_id': f'BUS_{1000 + i}',
                'scheduled_arrival': scheduled,
                'actual_arrival': scheduled + timedelta(seconds=delay),
                'observed_at': scheduled,
                'delay_seconds': delay,
                'is_cancelled': False,
                'occupancy_status': 'STANDING_ROOM_ONLY'
            }
        else:  # ~63% on-time
            delay = 120  # 2 minutes late (within threshold)
            obs = {
                'trip_id': f'TRIP_51_{i:03d}',
                'route_id': 'ROUTE_51',
                'stop_id': '51001',
                'vehicle_id': f'BUS_{1000 + i}',
                'scheduled_arrival': scheduled,
                'actual_arrival': scheduled + timedelta(seconds=delay),
                'observed_at': scheduled,
                'delay_seconds': delay,
                'is_cancelled': False,
                'occupancy_status': 'FEW_SEATS_AVAILABLE'
            }

        observations_raw.append(obs)

    print(f"✓ Collected {len(observations_raw)} raw observations")
    print(f"  Time span: {observations_raw[0]['scheduled_arrival'].strftime('%H:%M')} to "
          f"{observations_raw[-1]['scheduled_arrival'].strftime('%H:%M')}")

    return observations_raw


def step3_clean_data(observations_raw):
    """Step 3: Clean and validate observations."""
    print_section("STEP 3: Data Cleaning & Validation")

    print("Data cleaning process:")
    print("  1. Check for required fields (trip_id, stop_id, scheduled_arrival)")
    print("  2. Remove duplicate observations")
    print("  3. Validate delay values (-600s to +3600s)")
    print("  4. Flag outliers (delays outside -600s to +3600s)")
    print("  5. Calculate data quality score (0.0 to 1.0)")

    cleaner = DataCleaner(log_issues=False)
    cleaned_obs, stats = cleaner.clean_observations(observations_raw)

    print(f"\nCleaning results:")
    print(f"  Input observations:      {stats['total_input']}")
    print(f"  Output observations:     {stats['total_output']}")
    print(f"  Duplicates removed:      {stats['duplicate']}")
    print(f"  Invalid delays:          {stats['invalid_delay']}")
    print(f"  Outliers detected:       {stats['outlier_delay']}")
    print(f"  Passed validation:       {stats['passed_validation']}")
    print(f"  Rejection rate:          {stats['rejection_rate']:.1%}")

    # Show data quality distribution
    quality_scores = [obs['data_quality_score'] for obs in cleaned_obs]
    avg_quality = sum(quality_scores) / len(quality_scores)
    print(f"\n  Average data quality:    {avg_quality:.2f}/1.00")

    return cleaned_obs


def step4_save_observations(session, cleaned_obs):
    """Step 4: Save cleaned observations to database."""
    print_section("STEP 4: Database Storage")

    print("Saving observations to database...")

    # Filter to only fields that exist in Observation model
    valid_fields = {'trip_id', 'route_id', 'stop_id', 'vehicle_id',
                    'scheduled_arrival', 'actual_arrival', 'observed_at',
                    'delay_seconds', 'is_cancelled', 'occupancy_status',
                    'occupancy_percentage', 'data_quality_score'}

    for obs_data in cleaned_obs:
        # Filter out extra fields added by cleaner
        filtered_data = {k: v for k, v in obs_data.items() if k in valid_fields}
        obs = Observation(**filtered_data)
        session.add(obs)

    session.commit()

    # Verify storage
    count = session.query(Observation).count()
    on_time_count = session.query(Observation).filter(
        Observation.delay_seconds >= -60,
        Observation.delay_seconds <= 300,
        Observation.is_cancelled == False
    ).count()
    cancelled_count = session.query(Observation).filter(
        Observation.is_cancelled == True
    ).count()

    print(f"✓ Saved {count} observations to database")
    print(f"\nBreakdown:")
    print(f"  On-time arrivals:        {on_time_count}")
    print(f"  Late arrivals:           {count - on_time_count - cancelled_count}")
    print(f"  Cancelled trips:         {cancelled_count}")


def step5_aggregate_data(session):
    """Step 5: Aggregate observations into daily metrics."""
    print_section("STEP 5: Data Aggregation")

    print("Aggregation process:")
    print("  1. Group observations by stop and date")
    print("  2. Calculate on-time count, early count, late count")
    print("  3. Compute average, median, std deviation of delays")
    print("  4. Calculate on-time performance percentage")
    print("  5. Calculate cancellation rate")

    aggregator = DataAggregator(session)

    # Get the date from first observation
    first_obs = session.query(Observation).first()
    target_date = first_obs.scheduled_arrival.date()

    print(f"\nAggregating data for stop 51001 on {target_date}...")

    daily_metric = aggregator.aggregate_stop_day('51001', target_date)

    print(f"\n✓ Daily metrics calculated:")
    print(f"  Total observations:      {daily_metric.total_observations}")
    print(f"  On-time count:           {daily_metric.on_time_count}")
    print(f"  Early count:             {daily_metric.early_count}")
    print(f"  Late count:              {daily_metric.late_count}")
    print(f"  Cancelled count:         {daily_metric.cancelled_count}")
    print(f"\n  On-time performance:     {daily_metric.on_time_performance:.1%}")
    print(f"  Average delay:           {daily_metric.avg_delay_seconds:.0f} seconds")
    print(f"  Median delay:            {daily_metric.median_delay_seconds:.0f} seconds")
    print(f"  Std deviation:           {daily_metric.std_delay_seconds:.0f} seconds")
    print(f"  Cancellation rate:       {daily_metric.cancellation_rate:.1%}")
    print(f"  Data completeness:       {daily_metric.data_completeness:.1%}")

    return daily_metric


def step6_calculate_rating(session, target_date):
    """Step 6: Calculate star rating for the stop."""
    print_section("STEP 6: Rating Calculation")

    print("Rating algorithm:")
    print("  Rating based on THREE criteria (all must be met):")
    print("    5★: OTP ≥90%, Delay ≤120s, Cancel ≤5%")
    print("    4★: OTP ≥80%, Delay ≤240s, Cancel ≤10%")
    print("    3★: OTP ≥70%, Delay ≤360s, Cancel ≤15%")
    print("    2★: OTP ≥60%, Delay ≤600s, Cancel ≤25%")
    print("    1★: Below 2-star thresholds")

    # Create 30 days of metrics for reliable rating
    print("\nCreating 30-day period for rating (simulating data collection)...")

    # Copy daily metrics to simulate 30 days
    first_metric = session.query(DailyMetric).filter(
        DailyMetric.stop_id == '51001',
        DailyMetric.date == target_date
    ).first()

    for day_offset in range(1, 30):
        new_metric = DailyMetric(
            stop_id='51001',
            date=target_date + timedelta(days=day_offset),
            total_observations=first_metric.total_observations,
            on_time_count=first_metric.on_time_count,
            early_count=first_metric.early_count,
            late_count=first_metric.late_count,
            cancelled_count=first_metric.cancelled_count,
            on_time_performance=first_metric.on_time_performance,
            avg_delay_seconds=first_metric.avg_delay_seconds,
            median_delay_seconds=first_metric.median_delay_seconds,
            std_delay_seconds=first_metric.std_delay_seconds,
            cancellation_rate=first_metric.cancellation_rate,
            data_completeness=first_metric.data_completeness
        )
        session.add(new_metric)

    session.commit()

    calculator = StopRatingCalculator(session)

    period_start = target_date
    period_end = target_date + timedelta(days=29)

    print(f"Rating period: {period_start} to {period_end}")

    rating = calculator.calculate_rating('51001', period_start, period_end)

    print(f"\n✓ Rating calculated:")
    print(f"\n  {'⭐' * rating['star_rating']} ({rating['star_rating']} stars)")
    print(f"\n  Performance Metrics:")
    print(f"    On-time performance:   {rating['on_time_performance']:.1%}")
    print(f"    Average delay:         {rating['avg_delay_seconds']:.0f} seconds")
    print(f"    Cancellation rate:     {rating['cancellation_rate']:.1%}")
    print(f"\n  Rating Metadata:")
    print(f"    Observation count:     {rating['observation_count']}")
    print(f"    Confidence score:      {rating['confidence_score']:.2f}")
    print(f"    Confidence level:      {rating['confidence_level']}")

    # Show explanation
    explanation = calculator.get_rating_explanation(rating)
    print(f"\n  Explanation:")
    for line in explanation.split('\n'):
        if line.strip():
            print(f"    {line}")

    return rating


def step7_summary(rating):
    """Step 7: Pipeline summary."""
    print_section("STEP 7: Pipeline Summary")

    print("Data flow complete! Here's what happened:\n")
    print("  1. 📥 Collected 100 raw observations from simulated GTFS feed")
    print("  2. 🧹 Cleaned and validated data (removed duplicates, flagged outliers)")
    print("  3. 💾 Saved observations to database with quality scores")
    print("  4. 📊 Aggregated into daily metrics (OTP, delays, cancellations)")
    print("  5. ⭐ Calculated star rating using 3-criteria algorithm")
    print("  6. 📈 Ready for visualization in Streamlit dashboard")

    print(f"\nFinal Result: Stop 51001 = {rating['star_rating']} stars ⭐")

    print("\n" + "=" * 70)
    print("  Pipeline execution complete! ✓")
    print("=" * 70)


def main():
    """Run the complete data pipeline demonstration."""
    print("\n" + "=" * 70)
    print("  STM Transit Rating System - Data Pipeline Demonstration")
    print("=" * 70)

    # Execute pipeline steps
    session = step1_setup_database()
    observations_raw = step2_collect_data(session)
    cleaned_obs = step3_clean_data(observations_raw)
    step4_save_observations(session, cleaned_obs)
    daily_metric = step5_aggregate_data(session)

    # Get target date from daily metric
    target_date = daily_metric.date

    rating = step6_calculate_rating(session, target_date)
    step7_summary(rating)

    # Cleanup
    session.close()


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
Seed the database with realistic demo data for the STM Transit Rating dashboard.

Generates synthetic but plausible Montreal bus stop observations, daily metrics,
and star ratings so the Streamlit dashboard has data to display without requiring
a live STM API connection.

Usage:
    python scripts/seed_demo_data.py           # Seed with defaults (30 days)
    python scripts/seed_demo_data.py --days 60  # Custom date range
    python scripts/seed_demo_data.py --reset    # Drop and recreate tables first
"""

import os
import sys
import random
import argparse
import logging
from pathlib import Path
from datetime import datetime, date, timedelta

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.database.models import (
    Base, Stop, Route, Trip, Schedule, Observation,
    DailyMetric, StopRating
)
from config.constants import (
    OTP_EARLY_THRESHOLD, OTP_LATE_THRESHOLD,
    FIVE_STAR, FOUR_STAR, THREE_STAR, TWO_STAR,
    MIN_OBSERVATIONS, CONFIDENCE_HIGH_THRESHOLD, CONFIDENCE_MEDIUM_THRESHOLD,
    LOG_FORMAT, DATE_FORMAT
)

load_dotenv()

logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt=DATE_FORMAT)
logger = logging.getLogger(__name__)

# Seed for reproducibility
random.seed(42)

# ---------------------------------------------------------------------------
# Realistic Montreal bus stop data for pilot routes 24, 51, 80, 139
# ---------------------------------------------------------------------------

DEMO_ROUTES = [
    {"route_id": "24", "route_short_name": "24", "route_long_name": "Sherbrooke",
     "route_type": 3, "route_color": "009EE0"},
    {"route_id": "51", "route_short_name": "51", "route_long_name": "Edouard-Montpetit",
     "route_type": 3, "route_color": "009EE0"},
    {"route_id": "80", "route_short_name": "80", "route_long_name": "Du Parc / Avenue des Pins",
     "route_type": 3, "route_color": "009EE0"},
    {"route_id": "139", "route_short_name": "139", "route_long_name": "Pie-IX",
     "route_type": 3, "route_color": "009EE0"},
]

# Real STM stop names and approximate coordinates along these routes
DEMO_STOPS = [
    # Route 24 - Sherbrooke
    {"stop_id": "51201", "stop_name": "Sherbrooke / Atwater", "stop_lat": 45.4882, "stop_lon": -73.5844, "routes": ["24"]},
    {"stop_id": "51202", "stop_name": "Sherbrooke / Guy", "stop_lat": 45.4908, "stop_lon": -73.5786, "routes": ["24"]},
    {"stop_id": "51203", "stop_name": "Sherbrooke / Peel", "stop_lat": 45.4936, "stop_lon": -73.5730, "routes": ["24"]},
    {"stop_id": "51204", "stop_name": "Sherbrooke / University", "stop_lat": 45.4955, "stop_lon": -73.5696, "routes": ["24"]},
    {"stop_id": "51205", "stop_name": "Sherbrooke / Saint-Laurent", "stop_lat": 45.5100, "stop_lon": -73.5660, "routes": ["24"]},
    {"stop_id": "51206", "stop_name": "Sherbrooke / Saint-Denis", "stop_lat": 45.5176, "stop_lon": -73.5622, "routes": ["24"]},
    {"stop_id": "51207", "stop_name": "Sherbrooke / Papineau", "stop_lat": 45.5240, "stop_lon": -73.5547, "routes": ["24"]},
    {"stop_id": "51208", "stop_name": "Sherbrooke / Frontenac", "stop_lat": 45.5300, "stop_lon": -73.5469, "routes": ["24"]},
    # Route 51 - Edouard-Montpetit
    {"stop_id": "51001", "stop_name": "Edouard-Montpetit / Cote-Sainte-Catherine", "stop_lat": 45.5017, "stop_lon": -73.6173, "routes": ["51"]},
    {"stop_id": "51002", "stop_name": "Edouard-Montpetit / Vincent-d'Indy", "stop_lat": 45.5034, "stop_lon": -73.6145, "routes": ["51"]},
    {"stop_id": "51003", "stop_name": "Edouard-Montpetit / Decelles", "stop_lat": 45.5050, "stop_lon": -73.6118, "routes": ["51"]},
    {"stop_id": "51004", "stop_name": "Edouard-Montpetit / Gatineau", "stop_lat": 45.5063, "stop_lon": -73.6091, "routes": ["51"]},
    {"stop_id": "51005", "stop_name": "Cote-des-Neiges / Jean-Brillant", "stop_lat": 45.4980, "stop_lon": -73.6210, "routes": ["51"]},
    {"stop_id": "51006", "stop_name": "Cote-des-Neiges / Docteur-Penfield", "stop_lat": 45.4937, "stop_lon": -73.5974, "routes": ["51"]},
    # Route 80 - Du Parc
    {"stop_id": "80001", "stop_name": "Du Parc / Avenue des Pins", "stop_lat": 45.5087, "stop_lon": -73.5751, "routes": ["80"]},
    {"stop_id": "80002", "stop_name": "Du Parc / Milton", "stop_lat": 45.5058, "stop_lon": -73.5744, "routes": ["80"]},
    {"stop_id": "80003", "stop_name": "Du Parc / Sherbrooke", "stop_lat": 45.5037, "stop_lon": -73.5738, "routes": ["80"]},
    {"stop_id": "80004", "stop_name": "Du Parc / Bernard", "stop_lat": 45.5220, "stop_lon": -73.5770, "routes": ["80"]},
    {"stop_id": "80005", "stop_name": "Du Parc / Saint-Viateur", "stop_lat": 45.5193, "stop_lon": -73.5762, "routes": ["80"]},
    {"stop_id": "80006", "stop_name": "Du Parc / Laurier", "stop_lat": 45.5262, "stop_lon": -73.5805, "routes": ["80"]},
    {"stop_id": "80007", "stop_name": "Du Parc / Van Horne", "stop_lat": 45.5294, "stop_lon": -73.5823, "routes": ["80"]},
    # Route 139 - Pie-IX
    {"stop_id": "13901", "stop_name": "Pie-IX / Ontario", "stop_lat": 45.5340, "stop_lon": -73.5515, "routes": ["139"]},
    {"stop_id": "13902", "stop_name": "Pie-IX / Sherbrooke", "stop_lat": 45.5395, "stop_lon": -73.5509, "routes": ["139"]},
    {"stop_id": "13903", "stop_name": "Pie-IX / Rosemont", "stop_lat": 45.5473, "stop_lon": -73.5498, "routes": ["139"]},
    {"stop_id": "13904", "stop_name": "Pie-IX / Beaubien", "stop_lat": 45.5536, "stop_lon": -73.5490, "routes": ["139"]},
    {"stop_id": "13905", "stop_name": "Pie-IX / Jean-Talon", "stop_lat": 45.5617, "stop_lon": -73.5480, "routes": ["139"]},
    {"stop_id": "13906", "stop_name": "Pie-IX / Jarry", "stop_lat": 45.5680, "stop_lon": -73.5472, "routes": ["139"]},
    {"stop_id": "13907", "stop_name": "Pie-IX / Henri-Bourassa", "stop_lat": 45.5830, "stop_lon": -73.5450, "routes": ["139"]},
    {"stop_id": "13908", "stop_name": "Pie-IX / Maurice-Duplessis", "stop_lat": 45.6004, "stop_lon": -73.5390, "routes": ["139"]},
]

# Performance profiles — each stop gets one, creating varied ratings
PERFORMANCE_PROFILES = {
    "excellent":   {"otp_mean": 0.93, "delay_mean": 80,  "cancel_rate": 0.02, "otp_std": 0.03, "delay_std": 40},
    "good":        {"otp_mean": 0.84, "delay_mean": 180, "cancel_rate": 0.06, "otp_std": 0.05, "delay_std": 70},
    "average":     {"otp_mean": 0.73, "delay_mean": 300, "cancel_rate": 0.12, "otp_std": 0.06, "delay_std": 90},
    "below_avg":   {"otp_mean": 0.63, "delay_mean": 480, "cancel_rate": 0.18, "otp_std": 0.05, "delay_std": 100},
    "poor":        {"otp_mean": 0.52, "delay_mean": 650, "cancel_rate": 0.28, "otp_std": 0.06, "delay_std": 120},
}

# Assign profiles to stops — spread of ratings for an interesting dashboard
STOP_PROFILES = {
    "51201": "excellent", "51202": "good", "51203": "excellent", "51204": "average",
    "51205": "good", "51206": "below_avg", "51207": "average", "51208": "poor",
    "51001": "good", "51002": "excellent", "51003": "average", "51004": "good",
    "51005": "below_avg", "51006": "excellent",
    "80001": "excellent", "80002": "good", "80003": "average", "80004": "excellent",
    "80005": "good", "80006": "average", "80007": "below_avg",
    "13901": "poor", "13902": "below_avg", "13903": "average", "13904": "good",
    "13905": "excellent", "13906": "average", "13907": "below_avg", "13908": "poor",
}


def get_database_url():
    db_type = os.getenv('DB_TYPE', 'sqlite')
    if db_type == 'sqlite':
        sqlite_path = os.getenv('SQLITE_PATH', 'data/stm_transit.db')
        os.makedirs(os.path.dirname(sqlite_path), exist_ok=True)
        return f'sqlite:///{sqlite_path}'
    else:
        db_host = os.getenv('DB_HOST', 'localhost')
        db_port = os.getenv('DB_PORT', '5432')
        db_name = os.getenv('DB_NAME', 'stm_transit_rating')
        db_user = os.getenv('DB_USER', 'stm_user')
        db_password = os.getenv('DB_PASSWORD', '')
        return f'postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}'


def determine_stars(otp, avg_delay, cancel_rate):
    if otp >= FIVE_STAR['otp'] and avg_delay <= FIVE_STAR['avg_delay'] and cancel_rate <= FIVE_STAR['cancel_rate']:
        return 5
    if otp >= FOUR_STAR['otp'] and avg_delay <= FOUR_STAR['avg_delay'] and cancel_rate <= FOUR_STAR['cancel_rate']:
        return 4
    if otp >= THREE_STAR['otp'] and avg_delay <= THREE_STAR['avg_delay'] and cancel_rate <= THREE_STAR['cancel_rate']:
        return 3
    if otp >= TWO_STAR['otp'] and avg_delay <= TWO_STAR['avg_delay'] and cancel_rate <= TWO_STAR['cancel_rate']:
        return 2
    return 1


def calculate_confidence(observation_count):
    if observation_count >= CONFIDENCE_HIGH_THRESHOLD:
        return 1.0, 'HIGH'
    elif observation_count >= CONFIDENCE_MEDIUM_THRESHOLD:
        score = 0.5 + 0.5 * (observation_count - CONFIDENCE_MEDIUM_THRESHOLD) / (CONFIDENCE_HIGH_THRESHOLD - CONFIDENCE_MEDIUM_THRESHOLD)
        return score, 'MEDIUM'
    else:
        score = 0.5 * (observation_count - MIN_OBSERVATIONS) / (CONFIDENCE_MEDIUM_THRESHOLD - MIN_OBSERVATIONS)
        return max(0.0, score), 'LOW'


def seed_routes(session):
    logger.info("Seeding routes...")
    for r in DEMO_ROUTES:
        route = Route(
            route_id=r["route_id"],
            route_short_name=r["route_short_name"],
            route_long_name=r["route_long_name"],
            route_type=r["route_type"],
            route_color=r.get("route_color"),
        )
        session.add(route)
    session.commit()
    logger.info(f"  Created {len(DEMO_ROUTES)} routes")


def seed_stops(session):
    logger.info("Seeding stops...")
    for s in DEMO_STOPS:
        stop = Stop(
            stop_id=s["stop_id"],
            stop_name=s["stop_name"],
            stop_lat=s["stop_lat"],
            stop_lon=s["stop_lon"],
            location_type=0,
        )
        session.add(stop)
    session.commit()
    logger.info(f"  Created {len(DEMO_STOPS)} stops")


def generate_observations_for_stop(stop, profile, target_date, trips_per_day=40):
    """Generate realistic observations for a single stop on a single day."""
    observations = []
    p = PERFORMANCE_PROFILES[profile]

    base_time = datetime.combine(target_date, datetime.min.time()).replace(hour=6)
    route_id = stop["routes"][0]

    for i in range(trips_per_day):
        trip_id = f"T{route_id}_{stop['stop_id']}_{target_date.isoformat()}_{i:03d}"
        # Spread trips across 6 AM - 11 PM
        minutes_offset = int((17 * 60) * i / trips_per_day)
        scheduled = base_time + timedelta(minutes=minutes_offset)

        # Determine if cancelled
        if random.random() < p["cancel_rate"]:
            obs = Observation(
                trip_id=trip_id,
                route_id=route_id,
                stop_id=stop["stop_id"],
                vehicle_id=f"BUS_{random.randint(1000, 9999)}",
                scheduled_arrival=scheduled,
                actual_arrival=None,
                observed_at=scheduled,
                delay_seconds=None,
                is_cancelled=True,
                occupancy_status=None,
                data_quality_score=0.5,
            )
        else:
            # Generate delay
            delay = int(random.gauss(p["delay_mean"], p["delay_std"]))
            delay = max(-120, delay)  # Clamp: no more than 2 min early

            # Determine if on-time
            is_on_time = OTP_EARLY_THRESHOLD <= delay <= OTP_LATE_THRESHOLD

            # Weight toward on-time to match the profile's OTP mean
            if random.random() < p["otp_mean"] and not is_on_time:
                delay = int(random.gauss(60, 60))
                delay = max(-50, min(280, delay))

            occupancy_options = [
                "EMPTY", "MANY_SEATS_AVAILABLE", "FEW_SEATS_AVAILABLE",
                "STANDING_ROOM_ONLY", "FULL"
            ]
            occupancy_weights = [0.05, 0.25, 0.35, 0.25, 0.10]

            obs = Observation(
                trip_id=trip_id,
                route_id=route_id,
                stop_id=stop["stop_id"],
                vehicle_id=f"BUS_{random.randint(1000, 9999)}",
                scheduled_arrival=scheduled,
                actual_arrival=scheduled + timedelta(seconds=delay),
                observed_at=scheduled,
                delay_seconds=delay,
                is_cancelled=False,
                occupancy_status=random.choices(occupancy_options, weights=occupancy_weights, k=1)[0],
                data_quality_score=round(random.uniform(0.7, 1.0), 2),
            )

        observations.append(obs)

    return observations


def compute_daily_metric(stop_id, target_date, observations):
    """Compute a DailyMetric from a list of Observation objects."""
    valid = [o for o in observations if not o.is_cancelled and o.delay_seconds is not None]
    cancelled = sum(1 for o in observations if o.is_cancelled)
    total = len(observations)

    if not valid:
        return None

    delays = [o.delay_seconds for o in valid]
    on_time = sum(1 for d in delays if OTP_EARLY_THRESHOLD <= d <= OTP_LATE_THRESHOLD)
    early = sum(1 for d in delays if d < OTP_EARLY_THRESHOLD)
    late = sum(1 for d in delays if d > OTP_LATE_THRESHOLD)

    import numpy as np
    return DailyMetric(
        stop_id=stop_id,
        date=target_date,
        total_observations=total,
        on_time_count=on_time,
        early_count=early,
        late_count=late,
        cancelled_count=cancelled,
        on_time_performance=on_time / len(valid) if valid else 0,
        avg_delay_seconds=float(np.mean(delays)),
        median_delay_seconds=float(np.median(delays)),
        std_delay_seconds=float(np.std(delays)),
        min_delay_seconds=int(np.min(delays)),
        max_delay_seconds=int(np.max(delays)),
        p95_delay_seconds=float(np.percentile(delays, 95)),
        cancellation_rate=cancelled / total if total else 0,
        data_completeness=len(valid) / total if total else 0,
        updated_at=datetime.utcnow(),
    )


def seed_data(session, num_days=30):
    """Generate observations, daily metrics, and ratings."""
    end_date = date.today()
    start_date = end_date - timedelta(days=num_days - 1)

    total_obs = 0
    total_metrics = 0

    logger.info(f"Generating {num_days} days of data for {len(DEMO_STOPS)} stops...")

    for stop_data in DEMO_STOPS:
        stop_id = stop_data["stop_id"]
        profile = STOP_PROFILES[stop_id]

        current = start_date
        while current <= end_date:
            # Vary trips per day: more on weekdays, fewer on weekends
            is_weekend = current.weekday() >= 5
            trips_per_day = random.randint(20, 30) if is_weekend else random.randint(35, 50)

            obs_list = generate_observations_for_stop(stop_data, profile, current, trips_per_day)
            session.add_all(obs_list)
            total_obs += len(obs_list)

            metric = compute_daily_metric(stop_id, current, obs_list)
            if metric:
                session.add(metric)
                total_metrics += 1

            current += timedelta(days=1)

        # Commit per stop to avoid huge transaction
        session.commit()

    logger.info(f"  Created {total_obs} observations")
    logger.info(f"  Created {total_metrics} daily metrics")

    # Generate ratings
    logger.info("Calculating stop ratings...")
    rating_count = 0
    for stop_data in DEMO_STOPS:
        stop_id = stop_data["stop_id"]

        metrics = session.query(DailyMetric).filter(
            DailyMetric.stop_id == stop_id,
            DailyMetric.date >= start_date,
            DailyMetric.date <= end_date,
        ).all()

        if not metrics:
            continue

        total_obs_count = sum(m.total_observations for m in metrics)
        if total_obs_count < MIN_OBSERVATIONS:
            continue

        # Weighted averages
        otp_vals = [(m.on_time_performance, m.total_observations) for m in metrics if m.on_time_performance is not None]
        delay_vals = [(m.avg_delay_seconds, m.total_observations) for m in metrics if m.avg_delay_seconds is not None]

        if not otp_vals or not delay_vals:
            continue

        total_w = sum(w for _, w in otp_vals)
        avg_otp = sum(v * w for v, w in otp_vals) / total_w

        total_w = sum(w for _, w in delay_vals)
        avg_delay = sum(v * w for v, w in delay_vals) / total_w

        cancel_rates = [m.cancellation_rate for m in metrics if m.cancellation_rate is not None]
        avg_cancel = sum(cancel_rates) / len(cancel_rates) if cancel_rates else 0

        stars = determine_stars(avg_otp, avg_delay, avg_cancel)
        conf_score, conf_level = calculate_confidence(total_obs_count)

        route_count = len(stop_data.get("routes", []))

        rating = StopRating(
            stop_id=stop_id,
            period_start=start_date,
            period_end=end_date,
            star_rating=stars,
            confidence_score=conf_score,
            confidence_level=conf_level,
            observation_count=total_obs_count,
            on_time_performance=avg_otp,
            avg_delay_seconds=avg_delay,
            cancellation_rate=avg_cancel,
            route_count=route_count,
            calculated_at=datetime.utcnow(),
        )
        session.add(rating)
        rating_count += 1

    session.commit()
    logger.info(f"  Created {rating_count} stop ratings")

    # Print summary
    star_dist = {}
    for stop_data in DEMO_STOPS:
        r = session.query(StopRating).filter(StopRating.stop_id == stop_data["stop_id"]).first()
        if r:
            star_dist[r.star_rating] = star_dist.get(r.star_rating, 0) + 1

    logger.info("Rating distribution:")
    for stars in sorted(star_dist.keys(), reverse=True):
        logger.info(f"  {'*' * stars} : {star_dist[stars]} stops")


def main():
    parser = argparse.ArgumentParser(description='Seed demo data for STM Transit Rating dashboard')
    parser.add_argument('--days', type=int, default=30, help='Number of days of data to generate (default: 30)')
    parser.add_argument('--reset', action='store_true', help='Drop and recreate all tables before seeding')
    args = parser.parse_args()

    db_url = get_database_url()
    logger.info(f"Using database: {db_url.split('@')[-1] if '@' in db_url else db_url}")

    engine = create_engine(db_url, echo=False)
    Session = sessionmaker(bind=engine)

    if args.reset:
        logger.warning("Dropping all tables...")
        Base.metadata.drop_all(engine)

    Base.metadata.create_all(engine)
    session = Session()

    try:
        # Check if data already exists
        existing = session.query(Stop).count()
        if existing > 0 and not args.reset:
            logger.warning(f"Database already has {existing} stops. Use --reset to recreate.")
            return 1

        seed_routes(session)
        seed_stops(session)
        seed_data(session, num_days=args.days)

        logger.info("Demo data seeded successfully! Run: streamlit run src/visualization/dashboard.py")
        return 0

    except Exception as e:
        logger.error(f"Error seeding data: {e}", exc_info=True)
        session.rollback()
        return 1
    finally:
        session.close()


if __name__ == '__main__':
    sys.exit(main())

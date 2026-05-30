#!/usr/bin/env python3
"""
Export database contents to a static JSON file for the dashboard.

Reads the SQLite DB and writes data/dashboard.json with summary stats,
rating distribution, and per-stop details including daily metrics.

Usage:
    python scripts/export_data.py
"""

import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
from sqlalchemy import create_engine, func, and_
from sqlalchemy.orm import sessionmaker

from src.database.models import Stop, StopRating, DailyMetric, Observation, Route
from config.constants import (
    OTP_EARLY_THRESHOLD, OTP_LATE_THRESHOLD,
    LOG_FORMAT, DATE_FORMAT
)

load_dotenv()

logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt=DATE_FORMAT)
logger = logging.getLogger(__name__)

OUTPUT_PATH = Path(__file__).parent.parent / "data" / "dashboard.json"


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


def compute_summary(session):
    """Compute system-wide summary statistics."""
    logger.info("Computing summary statistics...")

    total_observations = session.query(func.count(Observation.id)).scalar() or 0

    # Non-cancelled observations with valid delay
    non_cancelled_with_delay = session.query(func.count(Observation.id)).filter(
        and_(
            Observation.is_cancelled == False,
            Observation.delay_seconds.isnot(None),
        )
    ).scalar() or 0

    # On-time observations
    on_time_count = session.query(func.count(Observation.id)).filter(
        and_(
            Observation.is_cancelled == False,
            Observation.delay_seconds.isnot(None),
            Observation.delay_seconds >= OTP_EARLY_THRESHOLD,
            Observation.delay_seconds <= OTP_LATE_THRESHOLD,
        )
    ).scalar() or 0

    otp = on_time_count / non_cancelled_with_delay if non_cancelled_with_delay else 0.0

    # Average delay (non-cancelled only)
    avg_delay = session.query(func.avg(Observation.delay_seconds)).filter(
        and_(
            Observation.is_cancelled == False,
            Observation.delay_seconds.isnot(None),
        )
    ).scalar() or 0.0

    # Cancellation rate
    cancelled_count = session.query(func.count(Observation.id)).filter(
        Observation.is_cancelled == True,
    ).scalar() or 0
    cancellation_rate = cancelled_count / total_observations if total_observations else 0.0

    # Active stops and routes
    active_stops = session.query(
        func.count(func.distinct(Observation.stop_id))
    ).scalar() or 0
    active_routes = session.query(
        func.count(func.distinct(Observation.route_id))
    ).scalar() or 0

    summary = {
        "total_observations": total_observations,
        "on_time_performance": round(otp, 3),
        "avg_delay_seconds": round(float(avg_delay), 1),
        "cancellation_rate": round(cancellation_rate, 3),
        "active_stops": active_stops,
        "active_routes": active_routes,
    }
    logger.info(f"  Total observations: {total_observations}")
    logger.info(f"  OTP: {summary['on_time_performance']}")
    logger.info(f"  Avg delay: {summary['avg_delay_seconds']}s")
    logger.info(f"  Cancellation rate: {summary['cancellation_rate']}")
    logger.info(f"  Active stops: {active_stops}, routes: {active_routes}")
    return summary


def compute_rating_distribution(session):
    """Count stops per star rating from StopRating table."""
    logger.info("Computing rating distribution...")
    rows = (
        session.query(StopRating.star_rating, func.count(StopRating.id))
        .group_by(StopRating.star_rating)
        .all()
    )
    dist = {str(star): count for star, count in rows}
    logger.info(f"  Distribution: {dist}")
    return dist


def build_stops(session):
    """Build per-stop data with rating, route, and daily metrics."""
    logger.info("Building per-stop data...")
    stops = session.query(Stop).all()
    result = []

    for stop in stops:
        # Latest StopRating
        rating = (
            session.query(StopRating)
            .filter(StopRating.stop_id == stop.stop_id)
            .order_by(StopRating.calculated_at.desc())
            .first()
        )
        if not rating:
            logger.warning(f"  No rating for stop {stop.stop_id}, skipping")
            continue

        # Determine the route for this stop from observations
        route_id_row = (
            session.query(Observation.route_id)
            .filter(Observation.stop_id == stop.stop_id)
            .limit(1)
            .first()
        )
        route_id = route_id_row[0] if route_id_row else None
        route = (
            session.query(Route).filter(Route.route_id == route_id).first()
            if route_id else None
        )

        # Daily metrics
        daily_metrics_rows = (
            session.query(DailyMetric)
            .filter(DailyMetric.stop_id == stop.stop_id)
            .order_by(DailyMetric.date)
            .all()
        )
        daily_metrics = [
            {
                "date": dm.date.isoformat(),
                "otp": round(dm.on_time_performance, 2) if dm.on_time_performance is not None else None,
                "avg_delay": round(dm.avg_delay_seconds, 1) if dm.avg_delay_seconds is not None else None,
                "observations": dm.total_observations,
            }
            for dm in daily_metrics_rows
        ]

        stop_entry = {
            "stop_id": stop.stop_id,
            "stop_name": stop.stop_name,
            "lat": stop.stop_lat,
            "lon": stop.stop_lon,
            "route_id": route_id or "",
            "route_name": route.route_long_name if route else "",
            "star_rating": rating.star_rating,
            "otp": round(rating.on_time_performance, 2),
            "avg_delay_seconds": round(rating.avg_delay_seconds, 1),
            "cancellation_rate": round(rating.cancellation_rate, 2),
            "confidence": rating.confidence_level,
            "observation_count": rating.observation_count,
            "daily_metrics": daily_metrics,
        }
        result.append(stop_entry)

    logger.info(f"  Built data for {len(result)} stops")
    return result


def export_data():
    """Main export function: read DB and write dashboard.json."""
    db_url = get_database_url()
    logger.info(f"Using database: {db_url.split('@')[-1] if '@' in db_url else db_url}")

    engine = create_engine(db_url, echo=False)
    Session = sessionmaker(bind=engine)
    session = Session()

    try:
        summary = compute_summary(session)
        rating_distribution = compute_rating_distribution(session)
        stops = build_stops(session)

        payload = {
            "generated_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"),
            "summary": summary,
            "rating_distribution": rating_distribution,
            "stops": stops,
        }

        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(OUTPUT_PATH, "w") as f:
            json.dump(payload, f, indent=2)

        logger.info(f"Wrote {OUTPUT_PATH} ({OUTPUT_PATH.stat().st_size} bytes)")
        return 0

    except Exception as e:
        logger.error(f"Error exporting data: {e}", exc_info=True)
        return 1
    finally:
        session.close()


if __name__ == '__main__':
    sys.exit(export_data())

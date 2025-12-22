"""
Common database queries for the STM Transit Rating System.

This module provides reusable query functions for accessing and manipulating
data in the database.
"""

from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Any, Tuple

from sqlalchemy import func, and_, or_, case, desc
from sqlalchemy.orm import Session

from src.database.models import (
    Stop, Route, Trip, Schedule, Observation,
    DailyMetric, StopRating, DataQualityLog
)
from config.constants import (
    OTP_EARLY_THRESHOLD, OTP_LATE_THRESHOLD,
    MIN_OBSERVATIONS
)


def get_stop_by_id(session: Session, stop_id: str) -> Optional[Stop]:
    """Get stop by ID."""
    return session.query(Stop).filter(Stop.stop_id == stop_id).first()


def get_stops_by_location(
    session: Session,
    lat: float,
    lon: float,
    radius_km: float = 1.0
) -> List[Stop]:
    """
    Get stops within a radius of a location.

    Args:
        session: Database session
        lat: Latitude
        lon: Longitude
        radius_km: Search radius in kilometers

    Returns:
        List of stops within radius
    """
    # Approximate conversion: 1 degree ≈ 111 km
    lat_range = radius_km / 111.0
    lon_range = radius_km / (111.0 * abs(float(lat) / 90.0) if lat != 0 else 111.0)

    return session.query(Stop).filter(
        and_(
            Stop.stop_lat.between(lat - lat_range, lat + lat_range),
            Stop.stop_lon.between(lon - lon_range, lon + lon_range)
        )
    ).all()


def get_route_by_id(session: Session, route_id: str) -> Optional[Route]:
    """Get route by ID."""
    return session.query(Route).filter(Route.route_id == route_id).first()


def get_routes_for_stop(session: Session, stop_id: str) -> List[Route]:
    """Get all routes serving a stop."""
    return session.query(Route).join(
        Trip, Trip.route_id == Route.route_id
    ).join(
        Schedule, Schedule.trip_id == Trip.trip_id
    ).filter(
        Schedule.stop_id == stop_id
    ).distinct().all()


def get_observations_for_stop(
    session: Session,
    stop_id: str,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None
) -> List[Observation]:
    """
    Get observations for a stop within a date range.

    Args:
        session: Database session
        stop_id: Stop ID
        start_date: Start date (inclusive)
        end_date: End date (inclusive)

    Returns:
        List of observations
    """
    query = session.query(Observation).filter(Observation.stop_id == stop_id)

    if start_date:
        query = query.filter(Observation.scheduled_arrival >= start_date)
    if end_date:
        query = query.filter(Observation.scheduled_arrival <= end_date)

    return query.order_by(Observation.scheduled_arrival).all()


def get_observations_for_route(
    session: Session,
    route_id: str,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None
) -> List[Observation]:
    """Get observations for a route within a date range."""
    query = session.query(Observation).filter(Observation.route_id == route_id)

    if start_date:
        query = query.filter(Observation.scheduled_arrival >= start_date)
    if end_date:
        query = query.filter(Observation.scheduled_arrival <= end_date)

    return query.order_by(Observation.scheduled_arrival).all()


def insert_observations(session: Session, observations: List[Dict[str, Any]]) -> int:
    """
    Bulk insert observations.

    Args:
        session: Database session
        observations: List of observation dictionaries

    Returns:
        Number of observations inserted
    """
    if not observations:
        return 0

    session.bulk_insert_mappings(Observation, observations)
    session.commit()
    return len(observations)


def get_daily_metrics(
    session: Session,
    stop_id: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None
) -> List[DailyMetric]:
    """Get daily metrics with optional filters."""
    query = session.query(DailyMetric)

    if stop_id:
        query = query.filter(DailyMetric.stop_id == stop_id)
    if start_date:
        query = query.filter(DailyMetric.date >= start_date)
    if end_date:
        query = query.filter(DailyMetric.date <= end_date)

    return query.order_by(DailyMetric.date).all()


def upsert_daily_metric(session: Session, metric_data: Dict[str, Any]) -> DailyMetric:
    """
    Insert or update a daily metric record.

    Args:
        session: Database session
        metric_data: Dictionary with metric data

    Returns:
        The created or updated DailyMetric
    """
    existing = session.query(DailyMetric).filter(
        and_(
            DailyMetric.stop_id == metric_data['stop_id'],
            DailyMetric.date == metric_data['date']
        )
    ).first()

    if existing:
        for key, value in metric_data.items():
            setattr(existing, key, value)
        existing.updated_at = datetime.utcnow()
        metric = existing
    else:
        metric = DailyMetric(**metric_data)
        session.add(metric)

    session.commit()
    return metric


def get_stop_ratings(
    session: Session,
    stop_id: Optional[str] = None,
    min_star_rating: Optional[int] = None,
    period_start: Optional[date] = None
) -> List[StopRating]:
    """Get stop ratings with optional filters."""
    query = session.query(StopRating)

    if stop_id:
        query = query.filter(StopRating.stop_id == stop_id)
    if min_star_rating:
        query = query.filter(StopRating.star_rating >= min_star_rating)
    if period_start:
        query = query.filter(StopRating.period_start >= period_start)

    return query.order_by(desc(StopRating.calculated_at)).all()


def get_latest_rating_for_stop(session: Session, stop_id: str) -> Optional[StopRating]:
    """Get the most recent rating for a stop."""
    return session.query(StopRating).filter(
        StopRating.stop_id == stop_id
    ).order_by(desc(StopRating.calculated_at)).first()


def insert_stop_rating(session: Session, rating_data: Dict[str, Any]) -> StopRating:
    """Insert a new stop rating."""
    rating = StopRating(**rating_data)
    session.add(rating)
    session.commit()
    return rating


def calculate_stop_statistics(
    session: Session,
    stop_id: str,
    start_date: datetime,
    end_date: datetime
) -> Dict[str, Any]:
    """
    Calculate performance statistics for a stop over a date range.

    Args:
        session: Database session
        stop_id: Stop ID
        start_date: Start date (inclusive)
        end_date: End date (inclusive)

    Returns:
        Dictionary with performance statistics
    """
    observations = session.query(Observation).filter(
        and_(
            Observation.stop_id == stop_id,
            Observation.scheduled_arrival >= start_date,
            Observation.scheduled_arrival <= end_date,
            Observation.is_cancelled == False
        )
    ).all()

    if not observations:
        return {
            'total_observations': 0,
            'on_time_performance': None,
            'avg_delay_seconds': None,
            'cancellation_rate': None
        }

    # Count observations by category
    on_time_count = sum(
        1 for obs in observations
        if obs.delay_seconds is not None
        and OTP_EARLY_THRESHOLD <= obs.delay_seconds <= OTP_LATE_THRESHOLD
    )

    # Calculate average delay (excluding cancelled)
    delays = [obs.delay_seconds for obs in observations if obs.delay_seconds is not None]
    avg_delay = sum(delays) / len(delays) if delays else None

    # Count cancellations
    total_scheduled = session.query(func.count(Observation.id)).filter(
        and_(
            Observation.stop_id == stop_id,
            Observation.scheduled_arrival >= start_date,
            Observation.scheduled_arrival <= end_date
        )
    ).scalar()

    cancelled_count = session.query(func.count(Observation.id)).filter(
        and_(
            Observation.stop_id == stop_id,
            Observation.scheduled_arrival >= start_date,
            Observation.scheduled_arrival <= end_date,
            Observation.is_cancelled == True
        )
    ).scalar()

    return {
        'total_observations': len(observations),
        'total_scheduled': total_scheduled,
        'on_time_count': on_time_count,
        'on_time_performance': on_time_count / len(observations) if observations else None,
        'avg_delay_seconds': avg_delay,
        'cancelled_count': cancelled_count,
        'cancellation_rate': cancelled_count / total_scheduled if total_scheduled > 0 else 0
    }


def get_stops_needing_ratings(
    session: Session,
    period_start: date,
    period_end: date
) -> List[Stop]:
    """
    Get stops that have enough observations for a reliable rating but don't have
    a rating for the given period yet.

    Args:
        session: Database session
        period_start: Start of rating period
        period_end: End of rating period

    Returns:
        List of stops needing ratings
    """
    # Subquery to count observations per stop
    obs_counts = session.query(
        Observation.stop_id,
        func.count(Observation.id).label('obs_count')
    ).filter(
        and_(
            Observation.scheduled_arrival >= datetime.combine(period_start, datetime.min.time()),
            Observation.scheduled_arrival <= datetime.combine(period_end, datetime.max.time())
        )
    ).group_by(Observation.stop_id).subquery()

    # Get stops with enough observations but no rating for this period
    stops = session.query(Stop).join(
        obs_counts, Stop.stop_id == obs_counts.c.stop_id
    ).outerjoin(
        StopRating,
        and_(
            StopRating.stop_id == Stop.stop_id,
            StopRating.period_start == period_start,
            StopRating.period_end == period_end
        )
    ).filter(
        and_(
            obs_counts.c.obs_count >= MIN_OBSERVATIONS,
            StopRating.id.is_(None)
        )
    ).all()

    return stops


def log_data_quality_issue(
    session: Session,
    issue_type: str,
    severity: str,
    description: str,
    stop_id: Optional[str] = None,
    trip_id: Optional[str] = None,
    route_id: Optional[str] = None,
    raw_value: Optional[str] = None,
    expected_value: Optional[str] = None
) -> DataQualityLog:
    """Log a data quality issue."""
    log_entry = DataQualityLog(
        issue_type=issue_type,
        severity=severity,
        description=description,
        stop_id=stop_id,
        trip_id=trip_id,
        route_id=route_id,
        raw_value=raw_value,
        expected_value=expected_value
    )
    session.add(log_entry)
    session.commit()
    return log_entry


def get_system_wide_statistics(
    session: Session,
    start_date: datetime,
    end_date: datetime
) -> Dict[str, Any]:
    """
    Calculate system-wide performance statistics.

    Args:
        session: Database session
        start_date: Start date
        end_date: End date

    Returns:
        Dictionary with system-wide statistics
    """
    # Total observations
    total_obs = session.query(func.count(Observation.id)).filter(
        and_(
            Observation.scheduled_arrival >= start_date,
            Observation.scheduled_arrival <= end_date
        )
    ).scalar()

    # On-time observations
    on_time_obs = session.query(func.count(Observation.id)).filter(
        and_(
            Observation.scheduled_arrival >= start_date,
            Observation.scheduled_arrival <= end_date,
            Observation.delay_seconds.isnot(None),
            Observation.delay_seconds >= OTP_EARLY_THRESHOLD,
            Observation.delay_seconds <= OTP_LATE_THRESHOLD
        )
    ).scalar()

    # Average delay
    avg_delay = session.query(func.avg(Observation.delay_seconds)).filter(
        and_(
            Observation.scheduled_arrival >= start_date,
            Observation.scheduled_arrival <= end_date,
            Observation.delay_seconds.isnot(None),
            Observation.is_cancelled == False
        )
    ).scalar()

    # Cancellations
    cancellations = session.query(func.count(Observation.id)).filter(
        and_(
            Observation.scheduled_arrival >= start_date,
            Observation.scheduled_arrival <= end_date,
            Observation.is_cancelled == True
        )
    ).scalar()

    # Active stops
    active_stops = session.query(func.count(func.distinct(Observation.stop_id))).filter(
        and_(
            Observation.scheduled_arrival >= start_date,
            Observation.scheduled_arrival <= end_date
        )
    ).scalar()

    # Active routes
    active_routes = session.query(func.count(func.distinct(Observation.route_id))).filter(
        and_(
            Observation.scheduled_arrival >= start_date,
            Observation.scheduled_arrival <= end_date
        )
    ).scalar()

    return {
        'total_observations': total_obs or 0,
        'on_time_observations': on_time_obs or 0,
        'on_time_performance': (on_time_obs / total_obs) if total_obs else None,
        'avg_delay_seconds': float(avg_delay) if avg_delay else None,
        'total_cancellations': cancellations or 0,
        'cancellation_rate': (cancellations / total_obs) if total_obs else None,
        'active_stops': active_stops or 0,
        'active_routes': active_routes or 0
    }


def get_top_rated_stops(
    session: Session,
    limit: int = 10,
    period_start: Optional[date] = None
) -> List[Tuple[Stop, StopRating]]:
    """Get top-rated stops."""
    query = session.query(Stop, StopRating).join(
        StopRating, Stop.stop_id == StopRating.stop_id
    )

    if period_start:
        query = query.filter(StopRating.period_start >= period_start)

    return query.order_by(
        desc(StopRating.star_rating),
        desc(StopRating.on_time_performance)
    ).limit(limit).all()


def get_worst_rated_stops(
    session: Session,
    limit: int = 10,
    period_start: Optional[date] = None
) -> List[Tuple[Stop, StopRating]]:
    """Get worst-rated stops."""
    query = session.query(Stop, StopRating).join(
        StopRating, Stop.stop_id == StopRating.stop_id
    )

    if period_start:
        query = query.filter(StopRating.period_start >= period_start)

    return query.order_by(
        StopRating.star_rating,
        StopRating.on_time_performance
    ).limit(limit).all()

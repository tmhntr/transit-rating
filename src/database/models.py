"""
Database models for the STM Transit Rating System.

This module defines the SQLAlchemy ORM models for all database tables,
including stops, schedules, observations, metrics, and ratings.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Boolean, Date,
    ForeignKey, Index, CheckConstraint, UniqueConstraint
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


class Stop(Base):
    """STM bus stop metadata from GTFS static data."""

    __tablename__ = 'stops'

    stop_id = Column(String(50), primary_key=True)
    stop_code = Column(String(50), nullable=True)
    stop_name = Column(String(255), nullable=False)
    stop_desc = Column(String(500), nullable=True)
    stop_lat = Column(Float, nullable=False)
    stop_lon = Column(Float, nullable=False)
    zone_id = Column(String(50), nullable=True)
    stop_url = Column(String(500), nullable=True)
    location_type = Column(Integer, default=0)
    parent_station = Column(String(50), nullable=True)
    wheelchair_boarding = Column(Integer, default=0)

    # Relationships
    schedules = relationship("Schedule", back_populates="stop", cascade="all, delete-orphan")
    observations = relationship("Observation", back_populates="stop", cascade="all, delete-orphan")
    daily_metrics = relationship("DailyMetric", back_populates="stop", cascade="all, delete-orphan")
    ratings = relationship("StopRating", back_populates="stop", cascade="all, delete-orphan")

    # Indexes
    __table_args__ = (
        Index('idx_stop_location', 'stop_lat', 'stop_lon'),
    )


class Route(Base):
    """STM route information from GTFS static data."""

    __tablename__ = 'routes'

    route_id = Column(String(50), primary_key=True)
    agency_id = Column(String(50), nullable=True)
    route_short_name = Column(String(50), nullable=False)
    route_long_name = Column(String(255), nullable=False)
    route_desc = Column(String(500), nullable=True)
    route_type = Column(Integer, nullable=False)  # 3 = bus
    route_url = Column(String(500), nullable=True)
    route_color = Column(String(6), nullable=True)
    route_text_color = Column(String(6), nullable=True)

    # Relationships
    trips = relationship("Trip", back_populates="route", cascade="all, delete-orphan")


class Trip(Base):
    """Individual trip instances from GTFS static data."""

    __tablename__ = 'trips'

    trip_id = Column(String(100), primary_key=True)
    route_id = Column(String(50), ForeignKey('routes.route_id'), nullable=False)
    service_id = Column(String(50), nullable=False)
    trip_headsign = Column(String(255), nullable=True)
    trip_short_name = Column(String(50), nullable=True)
    direction_id = Column(Integer, nullable=True)
    block_id = Column(String(50), nullable=True)
    shape_id = Column(String(50), nullable=True)
    wheelchair_accessible = Column(Integer, default=0)
    bikes_allowed = Column(Integer, default=0)

    # Relationships
    route = relationship("Route", back_populates="trips")
    schedules = relationship("Schedule", back_populates="trip", cascade="all, delete-orphan")

    # Indexes
    __table_args__ = (
        Index('idx_trip_route', 'route_id'),
        Index('idx_trip_service', 'service_id'),
    )


class Schedule(Base):
    """Scheduled arrival/departure times from GTFS stop_times."""

    __tablename__ = 'schedules'

    id = Column(Integer, primary_key=True, autoincrement=True)
    trip_id = Column(String(100), ForeignKey('trips.trip_id'), nullable=False)
    stop_id = Column(String(50), ForeignKey('stops.stop_id'), nullable=False)
    arrival_time = Column(DateTime, nullable=False)  # UTC
    departure_time = Column(DateTime, nullable=False)  # UTC
    stop_sequence = Column(Integer, nullable=False)
    stop_headsign = Column(String(255), nullable=True)
    pickup_type = Column(Integer, default=0)
    drop_off_type = Column(Integer, default=0)

    # Relationships
    trip = relationship("Trip", back_populates="schedules")
    stop = relationship("Stop", back_populates="schedules")

    # Indexes for fast lookups
    __table_args__ = (
        Index('idx_schedule_trip_stop', 'trip_id', 'stop_id', 'arrival_time'),
        Index('idx_schedule_stop_time', 'stop_id', 'arrival_time'),
        Index('idx_schedule_time', 'arrival_time'),
        UniqueConstraint('trip_id', 'stop_sequence', name='uq_trip_sequence'),
    )


class Observation(Base):
    """Real-time arrival observations from GTFS-Realtime feed."""

    __tablename__ = 'observations'

    id = Column(Integer, primary_key=True, autoincrement=True)
    trip_id = Column(String(100), nullable=False)
    route_id = Column(String(50), nullable=False)
    stop_id = Column(String(50), ForeignKey('stops.stop_id'), nullable=False)
    vehicle_id = Column(String(50), nullable=True)

    # Timing information (all in UTC)
    scheduled_arrival = Column(DateTime, nullable=False)
    actual_arrival = Column(DateTime, nullable=True)
    observed_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Delay in seconds (positive = late, negative = early)
    delay_seconds = Column(Integer, nullable=True)

    # Service status
    is_cancelled = Column(Boolean, default=False)

    # Occupancy data (STM-specific feature)
    occupancy_status = Column(String(20), nullable=True)  # EMPTY, MANY_SEATS_AVAILABLE, etc.
    occupancy_percentage = Column(Integer, nullable=True)

    # Data quality
    data_quality_score = Column(Float, nullable=True)  # 0.0 to 1.0

    # Relationships
    stop = relationship("Stop", back_populates="observations")

    # Indexes for efficient queries
    __table_args__ = (
        Index('idx_obs_stop_date', 'stop_id', 'scheduled_arrival'),
        Index('idx_obs_trip_stop', 'trip_id', 'stop_id', 'scheduled_arrival'),
        Index('idx_obs_route', 'route_id'),
        Index('idx_obs_time', 'observed_at'),
    )


class DailyMetric(Base):
    """Pre-aggregated daily performance metrics per stop."""

    __tablename__ = 'daily_metrics'

    id = Column(Integer, primary_key=True, autoincrement=True)
    stop_id = Column(String(50), ForeignKey('stops.stop_id'), nullable=False)
    date = Column(Date, nullable=False)

    # Observation counts
    total_observations = Column(Integer, nullable=False, default=0)
    on_time_count = Column(Integer, nullable=False, default=0)
    early_count = Column(Integer, nullable=False, default=0)
    late_count = Column(Integer, nullable=False, default=0)
    cancelled_count = Column(Integer, nullable=False, default=0)

    # Performance metrics
    on_time_performance = Column(Float, nullable=True)  # Percentage (0.0 to 1.0)
    avg_delay_seconds = Column(Float, nullable=True)
    median_delay_seconds = Column(Float, nullable=True)
    std_delay_seconds = Column(Float, nullable=True)
    cancellation_rate = Column(Float, nullable=True)  # Percentage (0.0 to 1.0)

    # Delay distribution
    max_delay_seconds = Column(Integer, nullable=True)
    min_delay_seconds = Column(Integer, nullable=True)
    p95_delay_seconds = Column(Float, nullable=True)  # 95th percentile

    # Time of day breakdown
    peak_hour_otp = Column(Float, nullable=True)
    off_peak_otp = Column(Float, nullable=True)

    # Data quality
    data_completeness = Column(Float, nullable=True)  # Percentage (0.0 to 1.0)

    # Metadata
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    stop = relationship("Stop", back_populates="daily_metrics")

    # Indexes and constraints
    __table_args__ = (
        Index('idx_daily_stop_date', 'stop_id', 'date'),
        Index('idx_daily_date', 'date'),
        UniqueConstraint('stop_id', 'date', name='uq_stop_date'),
        CheckConstraint('total_observations >= 0', name='chk_total_obs_positive'),
        CheckConstraint('on_time_performance >= 0.0 AND on_time_performance <= 1.0',
                       name='chk_otp_range'),
    )


class StopRating(Base):
    """Star ratings and confidence scores for stops."""

    __tablename__ = 'stop_ratings'

    id = Column(Integer, primary_key=True, autoincrement=True)
    stop_id = Column(String(50), ForeignKey('stops.stop_id'), nullable=False)

    # Rating period
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)

    # Star rating (1-5)
    star_rating = Column(Integer, nullable=False)

    # Confidence level
    confidence_score = Column(Float, nullable=False)  # 0.0 to 1.0
    confidence_level = Column(String(20), nullable=False)  # LOW, MEDIUM, HIGH

    # Metrics used for rating
    observation_count = Column(Integer, nullable=False)
    on_time_performance = Column(Float, nullable=False)
    avg_delay_seconds = Column(Float, nullable=False)
    cancellation_rate = Column(Float, nullable=False)

    # Additional context
    route_count = Column(Integer, nullable=True)  # Number of routes serving this stop
    peak_vs_offpeak_variance = Column(Float, nullable=True)

    # Metadata
    calculated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Relationships
    stop = relationship("Stop", back_populates="ratings")

    # Indexes and constraints
    __table_args__ = (
        Index('idx_rating_stop', 'stop_id'),
        Index('idx_rating_period', 'period_start', 'period_end'),
        Index('idx_rating_star', 'star_rating'),
        CheckConstraint('star_rating >= 1 AND star_rating <= 5', name='chk_star_range'),
        CheckConstraint('confidence_score >= 0.0 AND confidence_score <= 1.0',
                       name='chk_confidence_range'),
    )


class DataQualityLog(Base):
    """Log of data quality issues for monitoring."""

    __tablename__ = 'data_quality_logs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow)
    issue_type = Column(String(50), nullable=False)  # MISSING_DATA, OUTLIER, etc.
    severity = Column(String(20), nullable=False)  # LOW, MEDIUM, HIGH, CRITICAL

    # Context
    stop_id = Column(String(50), nullable=True)
    trip_id = Column(String(100), nullable=True)
    route_id = Column(String(50), nullable=True)

    # Issue details
    description = Column(String(500), nullable=False)
    raw_value = Column(String(255), nullable=True)
    expected_value = Column(String(255), nullable=True)

    # Resolution
    resolved = Column(Boolean, default=False)
    resolution_notes = Column(String(500), nullable=True)

    # Indexes
    __table_args__ = (
        Index('idx_quality_timestamp', 'timestamp'),
        Index('idx_quality_type', 'issue_type'),
        Index('idx_quality_severity', 'severity'),
    )

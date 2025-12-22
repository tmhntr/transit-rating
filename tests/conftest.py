"""
Pytest configuration and shared fixtures.
"""

import pytest
from datetime import datetime, date, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.database.models import Base, Stop, Route, Trip, Schedule, Observation


@pytest.fixture
def test_db():
    """Create in-memory test database."""
    engine = create_engine('sqlite:///:memory:', echo=False)
    Base.metadata.create_all(engine)

    Session = sessionmaker(bind=engine)
    session = Session()

    yield session

    session.close()


@pytest.fixture
def sample_stop(test_db):
    """Create sample stop."""
    stop = Stop(
        stop_id='TEST001',
        stop_name='Test Stop',
        stop_lat=45.5017,
        stop_lon=-73.5673,
        location_type=0
    )
    test_db.add(stop)
    test_db.commit()
    return stop


@pytest.fixture
def sample_route(test_db):
    """Create sample route."""
    route = Route(
        route_id='ROUTE001',
        route_short_name='1',
        route_long_name='Test Route',
        route_type=3
    )
    test_db.add(route)
    test_db.commit()
    return route


@pytest.fixture
def sample_trip(test_db, sample_route):
    """Create sample trip."""
    trip = Trip(
        trip_id='TRIP001',
        route_id=sample_route.route_id,
        service_id='SERVICE001',
        trip_headsign='Test Destination'
    )
    test_db.add(trip)
    test_db.commit()
    return trip


@pytest.fixture
def sample_observations(test_db, sample_stop, sample_trip):
    """Create sample observations with various delays."""
    base_time = datetime.utcnow()

    observations = [
        # On-time observation
        Observation(
            trip_id=sample_trip.trip_id,
            route_id=sample_trip.route_id,
            stop_id=sample_stop.stop_id,
            scheduled_arrival=base_time,
            actual_arrival=base_time + timedelta(seconds=30),
            observed_at=base_time,
            delay_seconds=30,
            is_cancelled=False
        ),
        # Late observation
        Observation(
            trip_id=sample_trip.trip_id,
            route_id=sample_trip.route_id,
            stop_id=sample_stop.stop_id,
            scheduled_arrival=base_time + timedelta(hours=1),
            actual_arrival=base_time + timedelta(hours=1, seconds=400),
            observed_at=base_time + timedelta(hours=1),
            delay_seconds=400,
            is_cancelled=False
        ),
        # Cancelled observation
        Observation(
            trip_id=sample_trip.trip_id,
            route_id=sample_trip.route_id,
            stop_id=sample_stop.stop_id,
            scheduled_arrival=base_time + timedelta(hours=2),
            actual_arrival=None,
            observed_at=base_time + timedelta(hours=2),
            delay_seconds=None,
            is_cancelled=True
        ),
    ]

    for obs in observations:
        test_db.add(obs)

    test_db.commit()
    return observations


@pytest.fixture
def sample_delays():
    """Sample delay data for testing."""
    return [
        -120, -60, -30,  # Early
        0, 30, 60, 120, 200, 280,  # On-time
        350, 400, 500, 600,  # Late
        800, 1200  # Very late
    ]

"""
Trip matching module for STM Transit Rating System.

This module matches real-time observations with scheduled trips to calculate
delays and on-time performance metrics.
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy.orm import Session

from src.database.models import Schedule, Observation
from config.constants import OTP_EARLY_THRESHOLD, OTP_LATE_THRESHOLD

logger = logging.getLogger(__name__)


class TripMatcher:
    """Matches real-time observations with scheduled trips."""

    def __init__(self, session: Session, time_tolerance_seconds: int = 1800):
        """
        Initialize trip matcher.

        Args:
            session: Database session
            time_tolerance_seconds: Maximum time difference for matching (default 30 min)
        """
        self.session = session
        self.time_tolerance = time_tolerance_seconds

    def match_observation(
        self,
        obs: Dict[str, Any]
    ) -> Optional[Schedule]:
        """
        Find matching schedule entry for an observation.

        Args:
            obs: Observation dictionary

        Returns:
            Matching Schedule object or None
        """
        trip_id = obs.get('trip_id')
        stop_id = obs.get('stop_id')
        scheduled_arrival = obs.get('scheduled_arrival')

        if not all([trip_id, stop_id, scheduled_arrival]):
            return None

        # Query for exact match
        schedule = self.session.query(Schedule).filter(
            Schedule.trip_id == trip_id,
            Schedule.stop_id == stop_id,
            Schedule.arrival_time.between(
                scheduled_arrival - timedelta(seconds=self.time_tolerance),
                scheduled_arrival + timedelta(seconds=self.time_tolerance)
            )
        ).first()

        return schedule

    def calculate_delay(
        self,
        scheduled_time: datetime,
        actual_time: Optional[datetime]
    ) -> Optional[int]:
        """
        Calculate delay in seconds.

        Args:
            scheduled_time: Scheduled arrival time
            actual_time: Actual arrival time

        Returns:
            Delay in seconds (positive = late, negative = early), or None
        """
        if actual_time is None:
            return None

        delay = (actual_time - scheduled_time).total_seconds()
        return int(delay)

    def is_on_time(self, delay_seconds: Optional[int]) -> Optional[bool]:
        """
        Determine if arrival is on-time.

        Args:
            delay_seconds: Delay in seconds

        Returns:
            True if on-time, False if not, None if unknown
        """
        if delay_seconds is None:
            return None

        return OTP_EARLY_THRESHOLD <= delay_seconds <= OTP_LATE_THRESHOLD

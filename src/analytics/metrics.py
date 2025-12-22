"""
Performance metrics calculation module for STM Transit Rating System.

This module provides functions to calculate on-time performance, delays,
and other transit performance metrics.
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import date, datetime, timedelta

import pandas as pd
import numpy as np
from sqlalchemy.orm import Session

from src.database.models import Observation, DailyMetric
from src.database.queries import get_observations_for_stop, get_daily_metrics
from config.constants import (
    OTP_EARLY_THRESHOLD, OTP_LATE_THRESHOLD,
    MIN_OBSERVATIONS, DELAY_CATEGORIES
)

logger = logging.getLogger(__name__)


class MetricsCalculator:
    """Calculator for transit performance metrics."""

    def __init__(self, session: Session):
        """
        Initialize metrics calculator.

        Args:
            session: Database session
        """
        self.session = session

    def calculate_otp(
        self,
        observations: List[Observation]
    ) -> float:
        """
        Calculate on-time performance percentage.

        Args:
            observations: List of observations

        Returns:
            OTP as decimal (0.0 to 1.0)
        """
        valid_obs = [
            obs for obs in observations
            if not obs.is_cancelled and obs.delay_seconds is not None
        ]

        if not valid_obs:
            return 0.0

        on_time_count = sum(
            1 for obs in valid_obs
            if OTP_EARLY_THRESHOLD <= obs.delay_seconds <= OTP_LATE_THRESHOLD
        )

        return on_time_count / len(valid_obs)

    def calculate_average_delay(
        self,
        observations: List[Observation]
    ) -> Optional[float]:
        """
        Calculate average delay in seconds.

        Args:
            observations: List of observations

        Returns:
            Average delay or None if no valid observations
        """
        delays = [
            obs.delay_seconds for obs in observations
            if not obs.is_cancelled and obs.delay_seconds is not None
        ]

        if not delays:
            return None

        return np.mean(delays)

    def calculate_cancellation_rate(
        self,
        observations: List[Observation]
    ) -> float:
        """
        Calculate cancellation rate.

        Args:
            observations: List of observations

        Returns:
            Cancellation rate as decimal (0.0 to 1.0)
        """
        if not observations:
            return 0.0

        cancelled_count = sum(1 for obs in observations if obs.is_cancelled)
        return cancelled_count / len(observations)

    def get_delay_distribution(
        self,
        observations: List[Observation]
    ) -> Dict[str, int]:
        """
        Get distribution of delays by category.

        Args:
            observations: List of observations

        Returns:
            Dictionary with counts by delay category
        """
        distribution = {category: 0 for category in DELAY_CATEGORIES.keys()}

        for obs in observations:
            if obs.is_cancelled or obs.delay_seconds is None:
                continue

            delay = obs.delay_seconds
            for category, (min_val, max_val) in DELAY_CATEGORIES.items():
                if min_val <= delay < max_val:
                    distribution[category] += 1
                    break

        return distribution

    def calculate_reliability_score(
        self,
        otp: float,
        avg_delay: float,
        cancellation_rate: float
    ) -> float:
        """
        Calculate reliability score (0.0 to 100.0).

        Args:
            otp: On-time performance (0.0 to 1.0)
            avg_delay: Average delay in seconds
            cancellation_rate: Cancellation rate (0.0 to 1.0)

        Returns:
            Reliability score
        """
        # Weight: OTP 50%, delay 30%, cancellations 20%
        otp_score = otp * 50

        # Delay score (inverse - less delay = higher score)
        # Map 0-600 seconds to 30-0 points
        delay_score = max(0, 30 - (avg_delay / 20))

        # Cancellation score (inverse)
        cancellation_score = (1 - cancellation_rate) * 20

        return otp_score + delay_score + cancellation_score

    def get_stop_performance_summary(
        self,
        stop_id: str,
        start_date: date,
        end_date: date
    ) -> Dict[str, Any]:
        """
        Get comprehensive performance summary for a stop.

        Args:
            stop_id: Stop ID
            start_date: Start date
            end_date: End date

        Returns:
            Performance summary dictionary
        """
        # Get daily metrics
        daily_metrics = get_daily_metrics(
            self.session,
            stop_id=stop_id,
            start_date=start_date,
            end_date=end_date
        )

        if not daily_metrics:
            return {
                'stop_id': stop_id,
                'period_start': start_date,
                'period_end': end_date,
                'total_observations': 0,
                'error': 'No data available'
            }

        # Aggregate across days
        total_obs = sum(m.total_observations for m in daily_metrics)
        total_on_time = sum(m.on_time_count for m in daily_metrics)
        total_cancelled = sum(m.cancelled_count for m in daily_metrics)

        # Average metrics
        otp_values = [m.on_time_performance for m in daily_metrics if m.on_time_performance is not None]
        avg_delays = [m.avg_delay_seconds for m in daily_metrics if m.avg_delay_seconds is not None]

        avg_otp = np.mean(otp_values) if otp_values else None
        overall_avg_delay = np.mean(avg_delays) if avg_delays else None
        cancellation_rate = total_cancelled / total_obs if total_obs > 0 else 0

        # Calculate reliability score
        reliability = None
        if avg_otp is not None and overall_avg_delay is not None:
            reliability = self.calculate_reliability_score(
                avg_otp,
                overall_avg_delay,
                cancellation_rate
            )

        return {
            'stop_id': stop_id,
            'period_start': start_date,
            'period_end': end_date,
            'days_with_data': len(daily_metrics),
            'total_observations': total_obs,
            'on_time_performance': avg_otp,
            'avg_delay_seconds': overall_avg_delay,
            'cancellation_rate': cancellation_rate,
            'reliability_score': reliability,
            'sufficient_data': total_obs >= MIN_OBSERVATIONS
        }


def main():
    """Command-line interface for metrics calculation."""
    parser = argparse.ArgumentParser(
        description='Calculate metrics for STM transit stops'
    )
    parser.add_argument(
        '--stop-id',
        required=True,
        help='Stop ID to analyze'
    )
    parser.add_argument(
        '--days',
        type=int,
        default=30,
        help='Number of days to analyze (default: 30)'
    )

    args = parser.parse_args()

    # Setup database connection
    from src.database.models import Base
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from dotenv import load_dotenv
    import os

    load_dotenv()

    db_type = os.getenv('DB_TYPE', 'sqlite')
    if db_type == 'sqlite':
        sqlite_path = os.getenv('SQLITE_PATH', 'data/stm_transit.db')
        db_url = f'sqlite:///{sqlite_path}'
    else:
        print("PostgreSQL not configured for CLI tool")
        return 1

    engine = create_engine(db_url, echo=False)
    Session = sessionmaker(bind=engine)
    session = Session()

    # Calculate metrics
    calculator = MetricsCalculator(session)

    end_date = date.today()
    start_date = end_date - timedelta(days=args.days)

    print(f"\nCalculating metrics for stop {args.stop_id}")
    print(f"Period: {start_date} to {end_date}\n")

    summary = calculator.get_stop_performance_summary(
        args.stop_id,
        start_date,
        end_date
    )

    # Display results
    print("=" * 60)
    print(f"Stop: {summary['stop_id']}")
    print(f"Days with data: {summary.get('days_with_data', 0)}")
    print(f"Total observations: {summary['total_observations']}")

    if summary.get('on_time_performance') is not None:
        print(f"On-time performance: {summary['on_time_performance']:.1%}")
    if summary.get('avg_delay_seconds') is not None:
        print(f"Average delay: {summary['avg_delay_seconds']:.0f} seconds")
    if summary.get('cancellation_rate') is not None:
        print(f"Cancellation rate: {summary['cancellation_rate']:.1%}")
    if summary.get('reliability_score') is not None:
        print(f"Reliability score: {summary['reliability_score']:.1f}/100")

    print(f"Sufficient data: {'Yes' if summary.get('sufficient_data') else 'No'}")
    print("=" * 60)

    session.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())

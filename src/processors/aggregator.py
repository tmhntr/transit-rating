"""
Data aggregation module for STM Transit Rating System.

This module aggregates observations into daily metrics for performance analysis.
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import date, datetime, timedelta

import pandas as pd
import numpy as np
from sqlalchemy.orm import Session

from src.database.models import Observation, DailyMetric
from src.database.queries import upsert_daily_metric, get_observations_for_stop
from config.constants import OTP_EARLY_THRESHOLD, OTP_LATE_THRESHOLD

logger = logging.getLogger(__name__)


class DataAggregator:
    """Aggregates observation data into daily metrics."""

    def __init__(self, session: Session):
        """
        Initialize data aggregator.

        Args:
            session: Database session
        """
        self.session = session

    def aggregate_stop_day(
        self,
        stop_id: str,
        target_date: date
    ) -> Optional[DailyMetric]:
        """
        Aggregate observations for a stop on a specific day.

        Args:
            stop_id: Stop ID
            target_date: Date to aggregate

        Returns:
            DailyMetric object or None if no observations
        """
        # Get observations for the day
        start_dt = datetime.combine(target_date, datetime.min.time())
        end_dt = datetime.combine(target_date, datetime.max.time())

        observations = get_observations_for_stop(
            self.session,
            stop_id,
            start_dt,
            end_dt
        )

        if not observations:
            logger.debug(f"No observations for stop {stop_id} on {target_date}")
            return None

        # Calculate metrics
        metrics = self._calculate_metrics(observations)

        # Create daily metric entry
        metric_data = {
            'stop_id': stop_id,
            'date': target_date,
            **metrics,
            'updated_at': datetime.utcnow()
        }

        return upsert_daily_metric(self.session, metric_data)

    def _calculate_metrics(
        self,
        observations: List[Observation]
    ) -> Dict[str, Any]:
        """
        Calculate performance metrics from observations.

        Args:
            observations: List of Observation objects

        Returns:
            Dictionary of calculated metrics
        """
        # Filter valid observations (not cancelled, has delay data)
        valid_obs = [
            obs for obs in observations
            if not obs.is_cancelled and obs.delay_seconds is not None
        ]

        total_count = len(observations)
        valid_count = len(valid_obs)
        cancelled_count = sum(1 for obs in observations if obs.is_cancelled)

        if valid_count == 0:
            return self._empty_metrics(total_count, cancelled_count)

        delays = [obs.delay_seconds for obs in valid_obs]

        # On-time performance
        on_time_count = sum(
            1 for delay in delays
            if OTP_EARLY_THRESHOLD <= delay <= OTP_LATE_THRESHOLD
        )
        early_count = sum(1 for delay in delays if delay < OTP_EARLY_THRESHOLD)
        late_count = sum(1 for delay in delays if delay > OTP_LATE_THRESHOLD)

        # Delay statistics
        avg_delay = np.mean(delays)
        median_delay = np.median(delays)
        std_delay = np.std(delays)
        min_delay = np.min(delays)
        max_delay = np.max(delays)
        p95_delay = np.percentile(delays, 95)

        # Cancellation rate
        cancellation_rate = cancelled_count / total_count if total_count > 0 else 0

        # Data completeness
        data_completeness = valid_count / total_count if total_count > 0 else 0

        return {
            'total_observations': total_count,
            'on_time_count': on_time_count,
            'early_count': early_count,
            'late_count': late_count,
            'cancelled_count': cancelled_count,
            'on_time_performance': on_time_count / valid_count if valid_count > 0 else 0,
            'avg_delay_seconds': float(avg_delay),
            'median_delay_seconds': float(median_delay),
            'std_delay_seconds': float(std_delay),
            'min_delay_seconds': int(min_delay),
            'max_delay_seconds': int(max_delay),
            'p95_delay_seconds': float(p95_delay),
            'cancellation_rate': cancellation_rate,
            'data_completeness': data_completeness
        }

    def _empty_metrics(
        self,
        total_count: int,
        cancelled_count: int
    ) -> Dict[str, Any]:
        """Return empty metrics structure."""
        return {
            'total_observations': total_count,
            'on_time_count': 0,
            'early_count': 0,
            'late_count': 0,
            'cancelled_count': cancelled_count,
            'on_time_performance': None,
            'avg_delay_seconds': None,
            'median_delay_seconds': None,
            'std_delay_seconds': None,
            'min_delay_seconds': None,
            'max_delay_seconds': None,
            'p95_delay_seconds': None,
            'cancellation_rate': cancelled_count / total_count if total_count > 0 else 0,
            'data_completeness': 0.0
        }

    def aggregate_date_range(
        self,
        stop_id: str,
        start_date: date,
        end_date: date
    ) -> List[DailyMetric]:
        """
        Aggregate observations for a stop over a date range.

        Args:
            stop_id: Stop ID
            start_date: Start date (inclusive)
            end_date: End date (inclusive)

        Returns:
            List of DailyMetric objects
        """
        logger.info(f"Aggregating stop {stop_id} from {start_date} to {end_date}")

        metrics = []
        current_date = start_date

        while current_date <= end_date:
            metric = self.aggregate_stop_day(stop_id, current_date)
            if metric:
                metrics.append(metric)
            current_date += timedelta(days=1)

        logger.info(f"Created {len(metrics)} daily metrics for stop {stop_id}")
        return metrics

    def aggregate_all_stops(
        self,
        target_date: date,
        min_observations: int = 5
    ) -> int:
        """
        Aggregate all stops for a specific date.

        Args:
            target_date: Date to aggregate
            min_observations: Minimum observations required

        Returns:
            Number of stops aggregated
        """
        logger.info(f"Aggregating all stops for {target_date}")

        # Get list of stops with observations on target date
        start_dt = datetime.combine(target_date, datetime.min.time())
        end_dt = datetime.combine(target_date, datetime.max.time())

        stop_ids = self.session.query(Observation.stop_id).filter(
            Observation.scheduled_arrival >= start_dt,
            Observation.scheduled_arrival <= end_dt
        ).distinct().all()

        stop_ids = [sid[0] for sid in stop_ids]
        logger.info(f"Found {len(stop_ids)} stops with observations")

        count = 0
        for stop_id in stop_ids:
            metric = self.aggregate_stop_day(stop_id, target_date)
            if metric and metric.total_observations >= min_observations:
                count += 1

            if count % 100 == 0:
                logger.info(f"Aggregated {count} stops...")

        logger.info(f"Aggregation complete: {count} stops")
        return count

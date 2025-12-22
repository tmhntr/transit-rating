"""
Data cleaning and validation module for STM Transit Rating System.

This module provides functions to validate, clean, and quality-check
observation data before analysis.
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta

import pandas as pd
import numpy as np
from sqlalchemy.orm import Session

from src.database.queries import log_data_quality_issue
from config.constants import (
    MAX_REASONABLE_DELAY_SECONDS,
    MIN_REASONABLE_DELAY_SECONDS,
    OTP_EARLY_THRESHOLD,
    OTP_LATE_THRESHOLD
)

logger = logging.getLogger(__name__)


class DataCleaner:
    """
    Data cleaning and validation for transit observations.

    Performs validation, outlier detection, and data quality scoring.
    """

    def __init__(self, session: Optional[Session] = None, log_issues: bool = True):
        """
        Initialize data cleaner.

        Args:
            session: Database session for logging issues
            log_issues: Whether to log data quality issues to database
        """
        self.session = session
        self.log_issues = log_issues
        self.issues_logged = []

    def clean_observations(
        self,
        observations: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
        """
        Clean a list of observations.

        Args:
            observations: List of observation dictionaries

        Returns:
            Tuple of (cleaned observations, statistics dictionary)
        """
        logger.info(f"Cleaning {len(observations)} observations...")

        stats = {
            'total_input': len(observations),
            'missing_required_fields': 0,
            'invalid_delay': 0,
            'outlier_delay': 0,
            'duplicate': 0,
            'passed_validation': 0
        }

        cleaned = []
        seen_keys = set()

        for obs in observations:
            # Check required fields
            if not self._has_required_fields(obs):
                stats['missing_required_fields'] += 1
                self._log_issue(
                    'MISSING_DATA',
                    'MEDIUM',
                    f"Missing required fields in observation",
                    obs.get('stop_id'),
                    obs.get('trip_id'),
                    obs.get('route_id')
                )
                continue

            # Check for duplicates
            key = self._get_observation_key(obs)
            if key in seen_keys:
                stats['duplicate'] += 1
                continue
            seen_keys.add(key)

            # Validate delay
            if not self._is_valid_delay(obs):
                stats['invalid_delay'] += 1
                self._log_issue(
                    'INVALID_DATA',
                    'MEDIUM',
                    f"Invalid delay value: {obs.get('delay_seconds')}",
                    obs.get('stop_id'),
                    obs.get('trip_id'),
                    obs.get('route_id'),
                    raw_value=str(obs.get('delay_seconds'))
                )
                # Set delay to None for invalid values
                obs['delay_seconds'] = None

            # Check for outliers
            if self._is_delay_outlier(obs):
                stats['outlier_delay'] += 1
                self._log_issue(
                    'OUTLIER',
                    'LOW',
                    f"Delay outlier detected: {obs.get('delay_seconds')}s",
                    obs.get('stop_id'),
                    obs.get('trip_id'),
                    obs.get('route_id'),
                    raw_value=str(obs.get('delay_seconds')),
                    expected_value=f"{MIN_REASONABLE_DELAY_SECONDS} to {MAX_REASONABLE_DELAY_SECONDS}"
                )
                # Keep the observation but flag it
                obs['is_outlier'] = True
            else:
                obs['is_outlier'] = False

            # Calculate data quality score
            obs['data_quality_score'] = self._calculate_quality_score(obs)

            cleaned.append(obs)
            stats['passed_validation'] += 1

        stats['total_output'] = len(cleaned)
        stats['rejection_rate'] = (
            (stats['total_input'] - stats['total_output']) / stats['total_input']
            if stats['total_input'] > 0 else 0
        )

        logger.info(f"Cleaning complete: {stats['total_output']}/{stats['total_input']} observations passed")
        if stats['rejection_rate'] > 0.1:
            logger.warning(f"High rejection rate: {stats['rejection_rate']:.1%}")

        return cleaned, stats

    def _has_required_fields(self, obs: Dict[str, Any]) -> bool:
        """
        Check if observation has all required fields.

        Args:
            obs: Observation dictionary

        Returns:
            True if all required fields present
        """
        required = ['trip_id', 'stop_id', 'scheduled_arrival', 'observed_at']
        return all(obs.get(field) is not None for field in required)

    def _is_valid_delay(self, obs: Dict[str, Any]) -> bool:
        """
        Validate delay value.

        Args:
            obs: Observation dictionary

        Returns:
            True if delay is valid
        """
        delay = obs.get('delay_seconds')

        # None is acceptable (no actual arrival yet)
        if delay is None:
            return True

        # Must be numeric
        if not isinstance(delay, (int, float)):
            return False

        # Must be reasonable
        if not (MIN_REASONABLE_DELAY_SECONDS * 2 <= delay <= MAX_REASONABLE_DELAY_SECONDS * 2):
            return False

        return True

    def _is_delay_outlier(self, obs: Dict[str, Any]) -> bool:
        """
        Check if delay is an outlier.

        Args:
            obs: Observation dictionary

        Returns:
            True if delay is an outlier
        """
        delay = obs.get('delay_seconds')

        if delay is None:
            return False

        return not (MIN_REASONABLE_DELAY_SECONDS <= delay <= MAX_REASONABLE_DELAY_SECONDS)

    def _get_observation_key(self, obs: Dict[str, Any]) -> Tuple:
        """
        Generate unique key for observation.

        Args:
            obs: Observation dictionary

        Returns:
            Tuple key for deduplication
        """
        return (
            obs.get('trip_id'),
            obs.get('stop_id'),
            obs.get('scheduled_arrival'),
            obs.get('observed_at')
        )

    def _calculate_quality_score(self, obs: Dict[str, Any]) -> float:
        """
        Calculate data quality score (0.0 to 1.0).

        Args:
            obs: Observation dictionary

        Returns:
            Quality score
        """
        score = 1.0

        # Penalize missing actual arrival
        if obs.get('actual_arrival') is None:
            score -= 0.3

        # Penalize missing delay
        if obs.get('delay_seconds') is None:
            score -= 0.2

        # Penalize outliers
        if obs.get('is_outlier', False):
            score -= 0.3

        # Penalize missing vehicle ID
        if obs.get('vehicle_id') is None:
            score -= 0.1

        # Penalize stale observations
        if obs.get('observed_at') and obs.get('scheduled_arrival'):
            time_diff = abs((obs['observed_at'] - obs['scheduled_arrival']).total_seconds())
            if time_diff > 3600:  # More than 1 hour difference
                score -= 0.2

        return max(0.0, score)

    def _log_issue(
        self,
        issue_type: str,
        severity: str,
        description: str,
        stop_id: Optional[str] = None,
        trip_id: Optional[str] = None,
        route_id: Optional[str] = None,
        raw_value: Optional[str] = None,
        expected_value: Optional[str] = None
    ) -> None:
        """Log a data quality issue."""
        if not self.log_issues:
            return

        if self.session:
            try:
                log_data_quality_issue(
                    self.session,
                    issue_type=issue_type,
                    severity=severity,
                    description=description,
                    stop_id=stop_id,
                    trip_id=trip_id,
                    route_id=route_id,
                    raw_value=raw_value,
                    expected_value=expected_value
                )
                self.issues_logged.append(issue_type)
            except Exception as e:
                logger.error(f"Error logging data quality issue: {e}")

    def clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Clean observations in a pandas DataFrame.

        Args:
            df: DataFrame with observation data

        Returns:
            Cleaned DataFrame
        """
        logger.info(f"Cleaning DataFrame with {len(df)} rows...")

        # Remove duplicates
        original_len = len(df)
        df = df.drop_duplicates(subset=['trip_id', 'stop_id', 'scheduled_arrival'])
        if len(df) < original_len:
            logger.info(f"Removed {original_len - len(df)} duplicate rows")

        # Remove rows with missing required fields
        df = df.dropna(subset=['trip_id', 'stop_id', 'scheduled_arrival'])

        # Filter invalid delays
        if 'delay_seconds' in df.columns:
            invalid_mask = (
                (df['delay_seconds'] < MIN_REASONABLE_DELAY_SECONDS * 2) |
                (df['delay_seconds'] > MAX_REASONABLE_DELAY_SECONDS * 2)
            )
            if invalid_mask.any():
                logger.warning(f"Setting {invalid_mask.sum()} invalid delays to None")
                df.loc[invalid_mask, 'delay_seconds'] = None

            # Flag outliers
            df['is_outlier'] = (
                (df['delay_seconds'] < MIN_REASONABLE_DELAY_SECONDS) |
                (df['delay_seconds'] > MAX_REASONABLE_DELAY_SECONDS)
            )

        logger.info(f"Cleaning complete: {len(df)} rows remaining")
        return df

    def validate_stop_observations(
        self,
        stop_id: str,
        observations: pd.DataFrame
    ) -> Dict[str, Any]:
        """
        Validate observations for a specific stop.

        Args:
            stop_id: Stop ID
            observations: DataFrame of observations for the stop

        Returns:
            Validation report dictionary
        """
        report = {
            'stop_id': stop_id,
            'total_observations': len(observations),
            'valid_observations': 0,
            'missing_delay': 0,
            'outliers': 0,
            'cancellations': 0,
            'avg_quality_score': 0.0,
            'issues': []
        }

        if len(observations) == 0:
            report['issues'].append("No observations found")
            return report

        # Count valid observations
        if 'delay_seconds' in observations.columns:
            report['valid_observations'] = observations['delay_seconds'].notna().sum()
            report['missing_delay'] = observations['delay_seconds'].isna().sum()

        # Count outliers
        if 'is_outlier' in observations.columns:
            report['outliers'] = observations['is_outlier'].sum()

        # Count cancellations
        if 'is_cancelled' in observations.columns:
            report['cancellations'] = observations['is_cancelled'].sum()

        # Average quality score
        if 'data_quality_score' in observations.columns:
            report['avg_quality_score'] = observations['data_quality_score'].mean()

        # Check for data quality issues
        if report['missing_delay'] / report['total_observations'] > 0.5:
            report['issues'].append("More than 50% observations missing delay data")

        if report['outliers'] / report['total_observations'] > 0.2:
            report['issues'].append("More than 20% observations are outliers")

        if report['avg_quality_score'] < 0.5:
            report['issues'].append("Low average data quality score")

        return report


def detect_schedule_changes(
    old_observations: pd.DataFrame,
    new_observations: pd.DataFrame,
    threshold_minutes: float = 10.0
) -> List[Dict[str, Any]]:
    """
    Detect potential schedule changes by comparing observation patterns.

    Args:
        old_observations: Historical observations
        new_observations: Recent observations
        threshold_minutes: Threshold for significant schedule change

    Returns:
        List of detected schedule changes
    """
    changes = []

    # Group by stop and calculate average delays
    old_avg = old_observations.groupby('stop_id')['delay_seconds'].mean()
    new_avg = new_observations.groupby('stop_id')['delay_seconds'].mean()

    # Find stops with significant changes
    for stop_id in old_avg.index:
        if stop_id not in new_avg.index:
            continue

        old_delay = old_avg[stop_id]
        new_delay = new_avg[stop_id]
        diff_seconds = abs(new_delay - old_delay)

        if diff_seconds > threshold_minutes * 60:
            changes.append({
                'stop_id': stop_id,
                'old_avg_delay': old_delay,
                'new_avg_delay': new_delay,
                'change_seconds': new_delay - old_delay,
                'change_minutes': (new_delay - old_delay) / 60
            })

    logger.info(f"Detected {len(changes)} potential schedule changes")
    return changes

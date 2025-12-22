"""
Stop rating algorithm for STM Transit Rating System.

This module implements the star rating system (1-5 stars) based on
on-time performance, delays, and cancellation rates.
"""

import logging
from typing import Dict, Any, Optional, Tuple
from datetime import date, datetime

from sqlalchemy.orm import Session

from src.database.queries import insert_stop_rating, get_daily_metrics
from config.constants import (
    FIVE_STAR, FOUR_STAR, THREE_STAR, TWO_STAR,
    MIN_OBSERVATIONS,
    CONFIDENCE_HIGH_THRESHOLD, CONFIDENCE_MEDIUM_THRESHOLD
)

logger = logging.getLogger(__name__)


class StopRatingCalculator:
    """Calculator for stop star ratings."""

    def __init__(self, session: Session):
        """
        Initialize rating calculator.

        Args:
            session: Database session
        """
        self.session = session

    def calculate_rating(
        self,
        stop_id: str,
        period_start: date,
        period_end: date
    ) -> Optional[Dict[str, Any]]:
        """
        Calculate star rating for a stop over a period.

        Args:
            stop_id: Stop ID
            period_start: Start of rating period
            period_end: End of rating period

        Returns:
            Rating data dictionary or None if insufficient data
        """
        # Get daily metrics for period
        daily_metrics = get_daily_metrics(
            self.session,
            stop_id=stop_id,
            start_date=period_start,
            end_date=period_end
        )

        if not daily_metrics:
            logger.debug(f"No metrics found for stop {stop_id}")
            return None

        # Calculate aggregate metrics
        total_obs = sum(m.total_observations for m in daily_metrics)

        if total_obs < MIN_OBSERVATIONS:
            logger.debug(f"Insufficient observations for stop {stop_id}: {total_obs}")
            return None

        # Calculate weighted averages
        otp_values = [
            (m.on_time_performance, m.total_observations)
            for m in daily_metrics
            if m.on_time_performance is not None
        ]

        delay_values = [
            (m.avg_delay_seconds, m.total_observations)
            for m in daily_metrics
            if m.avg_delay_seconds is not None
        ]

        if not otp_values or not delay_values:
            logger.debug(f"Missing metric values for stop {stop_id}")
            return None

        # Weighted average OTP
        total_weight = sum(weight for _, weight in otp_values)
        avg_otp = sum(val * weight for val, weight in otp_values) / total_weight

        # Weighted average delay
        total_weight = sum(weight for _, weight in delay_values)
        avg_delay = sum(val * weight for val, weight in delay_values) / total_weight

        # Average cancellation rate
        cancel_rates = [m.cancellation_rate for m in daily_metrics if m.cancellation_rate is not None]
        avg_cancel_rate = sum(cancel_rates) / len(cancel_rates) if cancel_rates else 0

        # Determine star rating
        star_rating = self._determine_stars(avg_otp, avg_delay, avg_cancel_rate)

        # Calculate confidence
        confidence_score, confidence_level = self._calculate_confidence(total_obs)

        return {
            'stop_id': stop_id,
            'period_start': period_start,
            'period_end': period_end,
            'star_rating': star_rating,
            'confidence_score': confidence_score,
            'confidence_level': confidence_level,
            'observation_count': total_obs,
            'on_time_performance': avg_otp,
            'avg_delay_seconds': avg_delay,
            'cancellation_rate': avg_cancel_rate,
            'calculated_at': datetime.utcnow()
        }

    def _determine_stars(
        self,
        otp: float,
        avg_delay: float,
        cancel_rate: float
    ) -> int:
        """
        Determine star rating based on metrics.

        All three criteria must be met for each star level.

        Args:
            otp: On-time performance (0.0 to 1.0)
            avg_delay: Average delay in seconds
            cancel_rate: Cancellation rate (0.0 to 1.0)

        Returns:
            Star rating (1-5)
        """
        # Check 5 stars
        if (otp >= FIVE_STAR['otp'] and
            avg_delay <= FIVE_STAR['avg_delay'] and
            cancel_rate <= FIVE_STAR['cancel_rate']):
            return 5

        # Check 4 stars
        if (otp >= FOUR_STAR['otp'] and
            avg_delay <= FOUR_STAR['avg_delay'] and
            cancel_rate <= FOUR_STAR['cancel_rate']):
            return 4

        # Check 3 stars
        if (otp >= THREE_STAR['otp'] and
            avg_delay <= THREE_STAR['avg_delay'] and
            cancel_rate <= THREE_STAR['cancel_rate']):
            return 3

        # Check 2 stars
        if (otp >= TWO_STAR['otp'] and
            avg_delay <= TWO_STAR['avg_delay'] and
            cancel_rate <= TWO_STAR['cancel_rate']):
            return 2

        # Otherwise 1 star
        return 1

    def _calculate_confidence(
        self,
        observation_count: int
    ) -> Tuple[float, str]:
        """
        Calculate confidence score and level.

        Args:
            observation_count: Number of observations

        Returns:
            Tuple of (confidence score 0-1, confidence level string)
        """
        if observation_count >= CONFIDENCE_HIGH_THRESHOLD:
            return (1.0, 'HIGH')
        elif observation_count >= CONFIDENCE_MEDIUM_THRESHOLD:
            # Linear interpolation between MEDIUM and HIGH thresholds
            score = 0.5 + 0.5 * (
                (observation_count - CONFIDENCE_MEDIUM_THRESHOLD) /
                (CONFIDENCE_HIGH_THRESHOLD - CONFIDENCE_MEDIUM_THRESHOLD)
            )
            return (score, 'MEDIUM')
        else:
            # Linear interpolation between MIN and MEDIUM thresholds
            score = 0.5 * (
                (observation_count - MIN_OBSERVATIONS) /
                (CONFIDENCE_MEDIUM_THRESHOLD - MIN_OBSERVATIONS)
            )
            return (max(0.0, score), 'LOW')

    def save_rating(self, rating_data: Dict[str, Any]) -> bool:
        """
        Save rating to database.

        Args:
            rating_data: Rating dictionary

        Returns:
            True if successful
        """
        try:
            insert_stop_rating(self.session, rating_data)
            logger.info(
                f"Saved {rating_data['star_rating']}-star rating for stop "
                f"{rating_data['stop_id']} ({rating_data['confidence_level']} confidence)"
            )
            return True
        except Exception as e:
            logger.error(f"Error saving rating: {e}")
            return False

    def rate_stop_and_save(
        self,
        stop_id: str,
        period_start: date,
        period_end: date
    ) -> Optional[Dict[str, Any]]:
        """
        Calculate and save rating for a stop.

        Args:
            stop_id: Stop ID
            period_start: Start of rating period
            period_end: End of rating period

        Returns:
            Rating data or None if failed
        """
        rating = self.calculate_rating(stop_id, period_start, period_end)

        if rating is None:
            return None

        if self.save_rating(rating):
            return rating
        else:
            return None

    def get_rating_explanation(self, rating_data: Dict[str, Any]) -> str:
        """
        Generate human-readable explanation of rating.

        Args:
            rating_data: Rating dictionary

        Returns:
            Explanation string
        """
        stars = rating_data['star_rating']
        otp = rating_data['on_time_performance']
        delay = rating_data['avg_delay_seconds']
        cancel = rating_data['cancellation_rate']
        confidence = rating_data['confidence_level']

        explanation = f"Stop {rating_data['stop_id']} received {stars} stars.\n\n"
        explanation += f"Performance Metrics:\n"
        explanation += f"- On-Time Performance: {otp:.1%}\n"
        explanation += f"- Average Delay: {delay:.0f} seconds\n"
        explanation += f"- Cancellation Rate: {cancel:.1%}\n\n"
        explanation += f"Based on {rating_data['observation_count']} observations.\n"
        explanation += f"Confidence: {confidence}\n"

        # Provide improvement suggestions
        if stars < 5:
            explanation += "\nTo improve rating:\n"
            if otp < FIVE_STAR['otp']:
                explanation += f"- Increase on-time performance to {FIVE_STAR['otp']:.0%}+\n"
            if delay > FIVE_STAR['avg_delay']:
                explanation += f"- Reduce average delay to {FIVE_STAR['avg_delay']} seconds or less\n"
            if cancel > FIVE_STAR['cancel_rate']:
                explanation += f"- Reduce cancellation rate to {FIVE_STAR['cancel_rate']:.0%} or less\n"

        return explanation

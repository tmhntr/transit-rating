"""
Unit tests for metrics calculator.
"""

import pytest
from src.analytics.metrics import MetricsCalculator
from config.constants import OTP_EARLY_THRESHOLD, OTP_LATE_THRESHOLD


def test_calculate_otp(test_db, sample_observations):
    """Test OTP calculation."""
    calculator = MetricsCalculator(test_db)

    otp = calculator.calculate_otp(sample_observations)

    # 1 on-time out of 2 valid observations (cancelled excluded)
    assert otp == 0.5


def test_calculate_average_delay(test_db, sample_observations):
    """Test average delay calculation."""
    calculator = MetricsCalculator(test_db)

    avg_delay = calculator.calculate_average_delay(sample_observations)

    # Average of 30 and 400 seconds
    assert avg_delay == 215.0


def test_calculate_cancellation_rate(test_db, sample_observations):
    """Test cancellation rate calculation."""
    calculator = MetricsCalculator(test_db)

    cancel_rate = calculator.calculate_cancellation_rate(sample_observations)

    # 1 cancelled out of 3 total
    assert cancel_rate == pytest.approx(1/3)


def test_calculate_reliability_score(test_db):
    """Test reliability score calculation."""
    calculator = MetricsCalculator(test_db)

    score = calculator.calculate_reliability_score(
        otp=0.90,
        avg_delay=120,
        cancellation_rate=0.05
    )

    assert 0 <= score <= 100
    assert score > 80  # Should be high with these metrics


def test_get_delay_distribution(test_db, sample_observations):
    """Test delay distribution calculation."""
    calculator = MetricsCalculator(test_db)

    distribution = calculator.get_delay_distribution(sample_observations)

    assert 'on_time' in distribution
    assert 'slightly_late' in distribution
    assert distribution['on_time'] == 1
    assert distribution['slightly_late'] == 1

"""
Unit tests for rating algorithm.
"""

import pytest
from src.analytics.rating import StopRatingCalculator
from config.constants import FIVE_STAR, FOUR_STAR, THREE_STAR, TWO_STAR


def test_determine_stars_five_star(test_db):
    """Test 5-star rating determination."""
    calculator = StopRatingCalculator(test_db)

    stars = calculator._determine_stars(
        otp=0.95,
        avg_delay=100,
        cancel_rate=0.02
    )

    assert stars == 5


def test_determine_stars_four_star(test_db):
    """Test 4-star rating determination."""
    calculator = StopRatingCalculator(test_db)

    stars = calculator._determine_stars(
        otp=0.85,
        avg_delay=200,
        cancel_rate=0.08
    )

    assert stars == 4


def test_determine_stars_one_star(test_db):
    """Test 1-star rating determination."""
    calculator = StopRatingCalculator(test_db)

    stars = calculator._determine_stars(
        otp=0.40,
        avg_delay=800,
        cancel_rate=0.35
    )

    assert stars == 1


def test_calculate_confidence_high(test_db):
    """Test high confidence calculation."""
    calculator = StopRatingCalculator(test_db)

    score, level = calculator._calculate_confidence(150)

    assert score == 1.0
    assert level == 'HIGH'


def test_calculate_confidence_medium(test_db):
    """Test medium confidence calculation."""
    calculator = StopRatingCalculator(test_db)

    score, level = calculator._calculate_confidence(75)

    assert 0.5 <= score < 1.0
    assert level == 'MEDIUM'


def test_calculate_confidence_low(test_db):
    """Test low confidence calculation."""
    calculator = StopRatingCalculator(test_db)

    score, level = calculator._calculate_confidence(40)

    assert 0.0 <= score < 0.5
    assert level == 'LOW'


def test_get_rating_explanation(test_db):
    """Test rating explanation generation."""
    calculator = StopRatingCalculator(test_db)

    rating_data = {
        'stop_id': 'TEST001',
        'star_rating': 4,
        'on_time_performance': 0.85,
        'avg_delay_seconds': 200,
        'cancellation_rate': 0.08,
        'observation_count': 100,
        'confidence_level': 'HIGH'
    }

    explanation = calculator.get_rating_explanation(rating_data)

    assert 'TEST001' in explanation
    assert '4 stars' in explanation
    assert 'HIGH' in explanation

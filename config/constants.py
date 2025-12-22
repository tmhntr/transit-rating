"""
Project constants and configuration values.

This module defines all constants used throughout the STM Transit Rating System,
including rating thresholds, time definitions, and system parameters.
"""

# On-Time Performance (OTP) Thresholds
# -1 to +5 minutes from scheduled time is considered "on-time"
OTP_EARLY_THRESHOLD = -60  # seconds (1 minute early)
OTP_LATE_THRESHOLD = 300   # seconds (5 minutes late)

# Star Rating Thresholds
# Each star level requires meeting ALL three criteria
FIVE_STAR = {
    'otp': 0.90,           # 90% on-time performance
    'avg_delay': 120,      # Average delay <= 2 minutes
    'cancel_rate': 0.05    # Cancellation rate <= 5%
}

FOUR_STAR = {
    'otp': 0.80,           # 80% on-time performance
    'avg_delay': 240,      # Average delay <= 4 minutes
    'cancel_rate': 0.10    # Cancellation rate <= 10%
}

THREE_STAR = {
    'otp': 0.70,           # 70% on-time performance
    'avg_delay': 360,      # Average delay <= 6 minutes
    'cancel_rate': 0.15    # Cancellation rate <= 15%
}

TWO_STAR = {
    'otp': 0.60,           # 60% on-time performance
    'avg_delay': 600,      # Average delay <= 10 minutes
    'cancel_rate': 0.25    # Cancellation rate <= 25%
}

# Below TWO_STAR thresholds = ONE_STAR

# Minimum observations for reliable rating
MIN_OBSERVATIONS = 30

# Confidence Score Parameters
CONFIDENCE_HIGH_THRESHOLD = 100    # >= 100 observations = high confidence
CONFIDENCE_MEDIUM_THRESHOLD = 50   # >= 50 observations = medium confidence
# < 50 observations = low confidence

# Data Collection Intervals
PEAK_HOURS_START = [(7, 0), (16, 30)]  # 7:00 AM and 4:30 PM
PEAK_HOURS_END = [(9, 0), (18, 30)]     # 9:00 AM and 6:30 PM
PEAK_HOUR_INTERVAL_SECONDS = 60         # Fetch every 60 seconds during peak
OFF_PEAK_INTERVAL_SECONDS = 300         # Fetch every 5 minutes off-peak

# Cache Settings
VEHICLE_POSITION_CACHE_SECONDS = 30
STOP_METADATA_CACHE_SECONDS = 3600      # 1 hour

# API Rate Limiting
MAX_REQUESTS_PER_SECOND = 10
MAX_REQUESTS_PER_DAY = 10000
REQUEST_TIMEOUT_SECONDS = 30

# Retry Logic
MAX_RETRY_ATTEMPTS = 3
RETRY_BACKOFF_BASE = 2  # Exponential backoff: 2s, 4s, 8s

# Database
DEFAULT_BATCH_SIZE = 1000

# Time Zones
STM_TIMEZONE = 'America/Montreal'
UTC_TIMEZONE = 'UTC'

# GTFS Static File Tables (required)
REQUIRED_GTFS_TABLES = [
    'agency',
    'stops',
    'routes',
    'trips',
    'stop_times',
    'calendar',
    'calendar_dates'
]

# Pilot Routes for Initial Testing
PILOT_ROUTES = ['24', '80', '139', '51']

# STM System Statistics
TOTAL_BUS_STOPS = 9090

# Delay Classification
DELAY_CATEGORIES = {
    'early': (-float('inf'), OTP_EARLY_THRESHOLD),
    'on_time': (OTP_EARLY_THRESHOLD, OTP_LATE_THRESHOLD),
    'slightly_late': (OTP_LATE_THRESHOLD, 600),      # 5-10 minutes
    'very_late': (600, 1200),                         # 10-20 minutes
    'severely_late': (1200, float('inf'))             # 20+ minutes
}

# Data Quality Thresholds
MAX_REASONABLE_DELAY_SECONDS = 3600  # 1 hour (beyond this is likely data error)
MIN_REASONABLE_DELAY_SECONDS = -600  # 10 minutes early (earlier is suspicious)

# Visualization Settings
DEFAULT_MAP_CENTER = [45.5017, -73.5673]  # Montreal coordinates
DEFAULT_MAP_ZOOM = 12

# Color Schemes for Ratings
RATING_COLORS = {
    5: '#00AA00',  # Green
    4: '#88CC00',  # Light green
    3: '#FFAA00',  # Orange
    2: '#FF6600',  # Dark orange
    1: '#DD0000'   # Red
}

# Logging
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# File Paths (relative to project root)
RAW_DATA_DIR = 'data/raw'
PROCESSED_DATA_DIR = 'data/processed'
CACHE_DIR = 'data/cache'
LOGS_DIR = 'logs'

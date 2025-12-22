#!/usr/bin/env python3
"""
Continuous data collection script for STM Transit Rating System.

This script runs continuously, fetching GTFS-Realtime data at appropriate
intervals (peak vs off-peak hours), processing it, and storing it in the database.
"""

import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import argparse
import logging
import time
from datetime import datetime, time as dt_time
from typing import Optional

import pytz
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.collectors.gtfs_realtime import GTFSRealtimeConsumer
from src.database.queries import insert_observations
from config.constants import (
    PEAK_HOUR_INTERVAL_SECONDS, OFF_PEAK_INTERVAL_SECONDS,
    PEAK_HOURS_START, PEAK_HOURS_END, STM_TIMEZONE,
    LOG_FORMAT, DATE_FORMAT
)

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    datefmt=DATE_FORMAT,
    handlers=[
        logging.FileHandler('logs/data_collection.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def get_database_url() -> str:
    """Get database URL from environment variables."""
    db_type = os.getenv('DB_TYPE', 'sqlite')

    if db_type == 'sqlite':
        sqlite_path = os.getenv('SQLITE_PATH', 'data/stm_transit.db')
        return f'sqlite:///{sqlite_path}'
    elif db_type == 'postgresql':
        db_host = os.getenv('DB_HOST', 'localhost')
        db_port = os.getenv('DB_PORT', '5432')
        db_name = os.getenv('DB_NAME', 'stm_transit_rating')
        db_user = os.getenv('DB_USER', 'stm_user')
        db_password = os.getenv('DB_PASSWORD', '')
        return f'postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}'
    else:
        raise ValueError(f"Unsupported database type: {db_type}")


def is_peak_hour(current_time: datetime) -> bool:
    """
    Determine if current time is within peak hours.

    Args:
        current_time: Current datetime in local timezone

    Returns:
        True if within peak hours
    """
    current_time_only = current_time.time()

    for (start_hour, start_min), (end_hour, end_min) in zip(PEAK_HOURS_START, PEAK_HOURS_END):
        start_time = dt_time(start_hour, start_min)
        end_time = dt_time(end_hour, end_min)

        if start_time <= current_time_only <= end_time:
            return True

    return False


def get_collection_interval(current_time: datetime) -> int:
    """
    Get appropriate collection interval based on time of day.

    Args:
        current_time: Current datetime in local timezone

    Returns:
        Collection interval in seconds
    """
    if is_peak_hour(current_time):
        return PEAK_HOUR_INTERVAL_SECONDS
    else:
        return OFF_PEAK_INTERVAL_SECONDS


class DataCollector:
    """Continuous data collection manager."""

    def __init__(
        self,
        consumer: GTFSRealtimeConsumer,
        session_factory,
        max_iterations: Optional[int] = None
    ):
        """
        Initialize data collector.

        Args:
            consumer: GTFS-Realtime consumer
            session_factory: SQLAlchemy session factory
            max_iterations: Maximum iterations (None for continuous)
        """
        self.consumer = consumer
        self.session_factory = session_factory
        self.max_iterations = max_iterations
        self.local_tz = pytz.timezone(STM_TIMEZONE)
        self.iterations = 0
        self.total_observations = 0
        self.start_time = datetime.now()

    def collect_once(self) -> int:
        """
        Perform one collection cycle.

        Returns:
            Number of observations collected
        """
        logger.info("Starting collection cycle...")
        session = self.session_factory()

        try:
            # Fetch trip updates
            feed = self.consumer.fetch_trip_updates()

            if feed is None:
                logger.warning("Failed to fetch trip updates")
                return 0

            # Check if feed is stale
            if self.consumer.is_feed_stale(feed, max_age_seconds=300):
                logger.warning("Feed data is stale, skipping...")
                return 0

            # Parse observations
            observations = self.consumer.parse_trip_updates(feed)

            if not observations:
                logger.info("No observations to save")
                return 0

            # Filter out observations without required data
            valid_observations = [
                obs for obs in observations
                if obs.get('stop_id') and obs.get('scheduled_arrival')
            ]

            if len(valid_observations) < len(observations):
                logger.warning(
                    f"Filtered out {len(observations) - len(valid_observations)} "
                    f"invalid observations"
                )

            # Insert into database
            if valid_observations:
                count = insert_observations(session, valid_observations)
                logger.info(f"Saved {count} observations to database")
                return count

            return 0

        except Exception as e:
            logger.error(f"Error during collection cycle: {e}", exc_info=True)
            session.rollback()
            return 0

        finally:
            session.close()

    def run(self) -> None:
        """Run continuous data collection."""
        logger.info("Starting continuous data collection...")
        logger.info(f"Peak hour interval: {PEAK_HOUR_INTERVAL_SECONDS}s")
        logger.info(f"Off-peak interval: {OFF_PEAK_INTERVAL_SECONDS}s")

        if self.max_iterations:
            logger.info(f"Running for {self.max_iterations} iterations")

        try:
            while True:
                # Check iteration limit
                if self.max_iterations and self.iterations >= self.max_iterations:
                    logger.info("Reached maximum iterations, stopping...")
                    break

                # Get current time and interval
                current_time = datetime.now(tz=self.local_tz)
                interval = get_collection_interval(current_time)
                is_peak = is_peak_hour(current_time)

                logger.info(
                    f"Iteration {self.iterations + 1} "
                    f"[{'PEAK' if is_peak else 'OFF-PEAK'}] "
                    f"at {current_time.strftime('%Y-%m-%d %H:%M:%S')}"
                )

                # Collect data
                count = self.collect_once()
                self.total_observations += count
                self.iterations += 1

                # Log statistics
                if self.iterations % 10 == 0:
                    elapsed = (datetime.now() - self.start_time).total_seconds()
                    rate = self.total_observations / elapsed if elapsed > 0 else 0
                    logger.info(
                        f"Statistics: {self.iterations} iterations, "
                        f"{self.total_observations} total observations, "
                        f"{rate:.2f} obs/sec"
                    )

                # Wait for next collection
                logger.info(f"Waiting {interval}s until next collection...")
                time.sleep(interval)

        except KeyboardInterrupt:
            logger.info("Received interrupt signal, shutting down...")
        except Exception as e:
            logger.error(f"Fatal error in collection loop: {e}", exc_info=True)
        finally:
            self._cleanup()

    def _cleanup(self) -> None:
        """Cleanup and log final statistics."""
        elapsed = (datetime.now() - self.start_time).total_seconds()
        logger.info("=" * 60)
        logger.info("Data Collection Summary:")
        logger.info(f"  Total runtime: {elapsed:.0f} seconds")
        logger.info(f"  Total iterations: {self.iterations}")
        logger.info(f"  Total observations: {self.total_observations}")
        if elapsed > 0:
            logger.info(f"  Average rate: {self.total_observations / elapsed:.2f} obs/sec")
        logger.info("=" * 60)


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description='Collect GTFS-Realtime data from STM API'
    )
    parser.add_argument(
        '--iterations',
        type=int,
        metavar='N',
        help='Number of collection cycles (default: continuous)'
    )
    parser.add_argument(
        '--test',
        action='store_true',
        help='Run in test mode (5 iterations, short intervals)'
    )

    args = parser.parse_args()

    # Test mode: short run for testing
    if args.test:
        logger.info("Running in TEST mode")
        max_iterations = 5
    else:
        max_iterations = args.iterations

    # Setup database
    try:
        db_url = get_database_url()
        logger.info("Connecting to database...")
        engine = create_engine(db_url, echo=False)
        Session = sessionmaker(bind=engine)
    except Exception as e:
        logger.error(f"Error connecting to database: {e}")
        return 1

    # Setup GTFS-Realtime consumer
    try:
        consumer = GTFSRealtimeConsumer()
    except ValueError as e:
        logger.error(f"Error initializing consumer: {e}")
        return 1

    # Create data collector
    collector = DataCollector(
        consumer=consumer,
        session_factory=Session,
        max_iterations=max_iterations
    )

    # Run collection
    try:
        collector.run()
        return 0
    except Exception as e:
        logger.error(f"Error running collector: {e}", exc_info=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())

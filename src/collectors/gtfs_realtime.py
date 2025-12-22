"""
GTFS-Realtime Feed Consumer for STM Transit Rating System.

This module handles fetching and parsing GTFS-Realtime data from the STM API,
including trip updates, vehicle positions, and service alerts.
"""

import os
import logging
import time
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path

import requests
import pytz
from google.transit import gtfs_realtime_pb2
from dotenv import load_dotenv

from config.constants import (
    STM_TIMEZONE, MAX_RETRY_ATTEMPTS, RETRY_BACKOFF_BASE,
    REQUEST_TIMEOUT_SECONDS, CACHE_DIR
)

load_dotenv()

logger = logging.getLogger(__name__)


class GTFSRealtimeConsumer:
    """
    Consumer for GTFS-Realtime feeds from STM API.

    Handles authentication, rate limiting, retries, and parsing of
    Protocol Buffer formatted data.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        cache_enabled: bool = True
    ):
        """
        Initialize the GTFS-Realtime consumer.

        Args:
            api_key: STM API key (defaults to environment variable)
            base_url: Base URL for API (defaults to environment variable)
            cache_enabled: Whether to cache responses
        """
        self.api_key = api_key or os.getenv('STM_API_KEY')
        self.base_url = base_url or os.getenv(
            'STM_API_BASE_URL',
            'https://api.stm.info/pub/od/gtfs-rt/ic/v2/'
        )
        self.cache_enabled = cache_enabled
        self.cache_dir = Path(CACHE_DIR)
        self.local_tz = pytz.timezone(STM_TIMEZONE)
        self.utc_tz = pytz.utc

        # Rate limiting
        self.last_request_time = 0
        self.min_request_interval = 0.1  # 10 requests per second max

        # Validate API key
        if not self.api_key:
            raise ValueError(
                "STM API key not found. Set STM_API_KEY environment variable."
            )

        # Create cache directory
        if self.cache_enabled:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

        logger.info("GTFS-Realtime consumer initialized")

    def _rate_limit(self) -> None:
        """Enforce rate limiting between API requests."""
        elapsed = time.time() - self.last_request_time
        if elapsed < self.min_request_interval:
            time.sleep(self.min_request_interval - elapsed)
        self.last_request_time = time.time()

    def _make_request(
        self,
        endpoint: str,
        retry_count: int = 0
    ) -> Optional[bytes]:
        """
        Make HTTP request to STM API with retry logic.

        Args:
            endpoint: API endpoint path
            retry_count: Current retry attempt

        Returns:
            Response content as bytes, or None if failed
        """
        if retry_count >= MAX_RETRY_ATTEMPTS:
            logger.error(f"Max retries reached for {endpoint}")
            return None

        # Rate limiting
        self._rate_limit()

        url = f"{self.base_url}{endpoint}"
        headers = {
            'apikey': self.api_key,
            'Accept': 'application/x-protobuf'
        }

        try:
            logger.debug(f"Fetching {url}...")
            response = requests.get(
                url,
                headers=headers,
                timeout=REQUEST_TIMEOUT_SECONDS
            )
            response.raise_for_status()
            logger.debug(f"Successfully fetched {endpoint}")
            return response.content

        except requests.exceptions.Timeout:
            logger.warning(f"Request timeout for {endpoint}, retrying...")
            time.sleep(RETRY_BACKOFF_BASE ** retry_count)
            return self._make_request(endpoint, retry_count + 1)

        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed for {endpoint}: {e}")
            if retry_count < MAX_RETRY_ATTEMPTS - 1:
                time.sleep(RETRY_BACKOFF_BASE ** retry_count)
                return self._make_request(endpoint, retry_count + 1)
            return None

    def fetch_trip_updates(self) -> Optional[gtfs_realtime_pb2.FeedMessage]:
        """
        Fetch trip updates from STM API.

        Returns:
            Parsed FeedMessage or None if failed
        """
        logger.info("Fetching trip updates...")
        content = self._make_request('tripUpdates')

        if content is None:
            return None

        try:
            feed = gtfs_realtime_pb2.FeedMessage()
            feed.ParseFromString(content)
            logger.info(f"Parsed {len(feed.entity)} trip update entities")

            # Cache if enabled
            if self.cache_enabled:
                cache_file = self.cache_dir / f"trip_updates_{int(time.time())}.pb"
                with open(cache_file, 'wb') as f:
                    f.write(content)

            return feed

        except Exception as e:
            logger.error(f"Error parsing trip updates: {e}")
            return None

    def fetch_vehicle_positions(self) -> Optional[gtfs_realtime_pb2.FeedMessage]:
        """
        Fetch vehicle positions from STM API.

        Returns:
            Parsed FeedMessage or None if failed
        """
        logger.info("Fetching vehicle positions...")
        content = self._make_request('vehiclePositions')

        if content is None:
            return None

        try:
            feed = gtfs_realtime_pb2.FeedMessage()
            feed.ParseFromString(content)
            logger.info(f"Parsed {len(feed.entity)} vehicle position entities")

            # Cache if enabled
            if self.cache_enabled:
                cache_file = self.cache_dir / f"vehicle_positions_{int(time.time())}.pb"
                with open(cache_file, 'wb') as f:
                    f.write(content)

            return feed

        except Exception as e:
            logger.error(f"Error parsing vehicle positions: {e}")
            return None

    def fetch_service_alerts(self) -> Optional[gtfs_realtime_pb2.FeedMessage]:
        """
        Fetch service alerts from STM API.

        Returns:
            Parsed FeedMessage or None if failed
        """
        logger.info("Fetching service alerts...")
        content = self._make_request('alerts')

        if content is None:
            return None

        try:
            feed = gtfs_realtime_pb2.FeedMessage()
            feed.ParseFromString(content)
            logger.info(f"Parsed {len(feed.entity)} alert entities")
            return feed

        except Exception as e:
            logger.error(f"Error parsing service alerts: {e}")
            return None

    def parse_trip_updates(
        self,
        feed: gtfs_realtime_pb2.FeedMessage
    ) -> List[Dict[str, Any]]:
        """
        Parse trip updates into structured dictionaries.

        Args:
            feed: FeedMessage containing trip updates

        Returns:
            List of parsed observations
        """
        observations = []
        observed_at = datetime.fromtimestamp(feed.header.timestamp, tz=self.utc_tz)

        for entity in feed.entity:
            if not entity.HasField('trip_update'):
                continue

            trip_update = entity.trip_update
            trip_id = trip_update.trip.trip_id
            route_id = trip_update.trip.route_id if trip_update.trip.HasField('route_id') else None
            vehicle_id = trip_update.vehicle.id if trip_update.HasField('vehicle') else None

            for stop_time_update in trip_update.stop_time_update:
                stop_id = stop_time_update.stop_id

                # Get scheduled and actual arrival times
                if stop_time_update.HasField('arrival'):
                    arrival_update = stop_time_update.arrival

                    # Delay in seconds (positive = late, negative = early)
                    delay_seconds = arrival_update.delay if arrival_update.HasField('delay') else None

                    # Actual arrival time
                    if arrival_update.HasField('time'):
                        actual_arrival = datetime.fromtimestamp(
                            arrival_update.time,
                            tz=self.utc_tz
                        )
                    else:
                        actual_arrival = None

                    # Calculate scheduled arrival from delay
                    if delay_seconds is not None and actual_arrival is not None:
                        scheduled_arrival = datetime.fromtimestamp(
                            arrival_update.time - delay_seconds,
                            tz=self.utc_tz
                        )
                    else:
                        scheduled_arrival = None

                    # Check if cancelled
                    schedule_relationship = stop_time_update.schedule_relationship \
                        if stop_time_update.HasField('schedule_relationship') else 0
                    is_cancelled = (schedule_relationship == 2)  # SKIPPED

                    # Extract occupancy data (STM-specific feature)
                    occupancy_status = None
                    occupancy_percentage = None

                    if trip_update.HasField('vehicle') and trip_update.vehicle.HasField('occupancy_status'):
                        occupancy_status = gtfs_realtime_pb2.VehiclePosition.OccupancyStatus.Name(
                            trip_update.vehicle.occupancy_status
                        )

                    observations.append({
                        'trip_id': trip_id,
                        'route_id': route_id,
                        'stop_id': stop_id,
                        'vehicle_id': vehicle_id,
                        'scheduled_arrival': scheduled_arrival,
                        'actual_arrival': actual_arrival,
                        'observed_at': observed_at,
                        'delay_seconds': delay_seconds,
                        'is_cancelled': is_cancelled,
                        'occupancy_status': occupancy_status,
                        'occupancy_percentage': occupancy_percentage
                    })

        logger.info(f"Parsed {len(observations)} observations from trip updates")
        return observations

    def parse_vehicle_positions(
        self,
        feed: gtfs_realtime_pb2.FeedMessage
    ) -> List[Dict[str, Any]]:
        """
        Parse vehicle positions into structured dictionaries.

        Args:
            feed: FeedMessage containing vehicle positions

        Returns:
            List of parsed vehicle positions
        """
        positions = []
        observed_at = datetime.fromtimestamp(feed.header.timestamp, tz=self.utc_tz)

        for entity in feed.entity:
            if not entity.HasField('vehicle'):
                continue

            vehicle = entity.vehicle
            vehicle_id = vehicle.vehicle.id if vehicle.HasField('vehicle') else None
            trip_id = vehicle.trip.trip_id if vehicle.HasField('trip') else None
            route_id = vehicle.trip.route_id if vehicle.HasField('trip') and vehicle.trip.HasField('route_id') else None

            # Position data
            lat = vehicle.position.latitude if vehicle.HasField('position') else None
            lon = vehicle.position.longitude if vehicle.HasField('position') else None
            bearing = vehicle.position.bearing if vehicle.HasField('position') and vehicle.position.HasField('bearing') else None
            speed = vehicle.position.speed if vehicle.HasField('position') and vehicle.position.HasField('speed') else None

            # Current stop
            stop_id = vehicle.stop_id if vehicle.HasField('stop_id') else None

            # Timestamp
            timestamp = datetime.fromtimestamp(
                vehicle.timestamp,
                tz=self.utc_tz
            ) if vehicle.HasField('timestamp') else observed_at

            # Occupancy status (STM-specific)
            occupancy_status = None
            if vehicle.HasField('occupancy_status'):
                occupancy_status = gtfs_realtime_pb2.VehiclePosition.OccupancyStatus.Name(
                    vehicle.occupancy_status
                )

            positions.append({
                'vehicle_id': vehicle_id,
                'trip_id': trip_id,
                'route_id': route_id,
                'stop_id': stop_id,
                'latitude': lat,
                'longitude': lon,
                'bearing': bearing,
                'speed': speed,
                'timestamp': timestamp,
                'observed_at': observed_at,
                'occupancy_status': occupancy_status
            })

        logger.info(f"Parsed {len(positions)} vehicle positions")
        return positions

    def get_feed_timestamp(
        self,
        feed: gtfs_realtime_pb2.FeedMessage
    ) -> datetime:
        """
        Get timestamp from feed header.

        Args:
            feed: FeedMessage

        Returns:
            Feed timestamp as UTC datetime
        """
        return datetime.fromtimestamp(feed.header.timestamp, tz=self.utc_tz)

    def is_feed_stale(
        self,
        feed: gtfs_realtime_pb2.FeedMessage,
        max_age_seconds: int = 300
    ) -> bool:
        """
        Check if feed data is stale.

        Args:
            feed: FeedMessage to check
            max_age_seconds: Maximum acceptable age in seconds

        Returns:
            True if feed is stale
        """
        feed_time = self.get_feed_timestamp(feed)
        age = (datetime.now(tz=self.utc_tz) - feed_time).total_seconds()
        return age > max_age_seconds

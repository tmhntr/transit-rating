"""
GTFS Static Data Parser for STM Transit Rating System.

This module handles downloading, parsing, and loading GTFS static data
(stops, routes, trips, schedules) into the database.
"""

import os
import zipfile
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime, time
from io import BytesIO

import pandas as pd
import requests
import pytz
from sqlalchemy.orm import Session

from src.database.models import Stop, Route, Trip, Schedule
from config.constants import (
    REQUIRED_GTFS_TABLES, STM_TIMEZONE, RAW_DATA_DIR
)

logger = logging.getLogger(__name__)


class GTFSStaticParser:
    """
    Parser for GTFS static data files.

    Handles reading GTFS ZIP files, validating required tables,
    and loading data into the database.
    """

    def __init__(self, gtfs_path: str):
        """
        Initialize the GTFS parser.

        Args:
            gtfs_path: Path to GTFS ZIP file or URL
        """
        self.gtfs_path = gtfs_path
        self.data: Dict[str, pd.DataFrame] = {}
        self.local_tz = pytz.timezone(STM_TIMEZONE)
        self.utc_tz = pytz.utc

    def download_gtfs(self, url: str, output_path: Optional[str] = None) -> str:
        """
        Download GTFS ZIP file from URL.

        Args:
            url: URL to GTFS ZIP file
            output_path: Local path to save file (optional)

        Returns:
            Path to downloaded file
        """
        if output_path is None:
            os.makedirs(RAW_DATA_DIR, exist_ok=True)
            output_path = os.path.join(
                RAW_DATA_DIR,
                f"gtfs_stm_{datetime.now().strftime('%Y%m%d')}.zip"
            )

        logger.info(f"Downloading GTFS data from {url}...")
        response = requests.get(url, timeout=60)
        response.raise_for_status()

        with open(output_path, 'wb') as f:
            f.write(response.content)

        logger.info(f"GTFS data downloaded to {output_path}")
        return output_path

    def parse(self) -> None:
        """
        Parse GTFS ZIP file and load data into memory.

        Raises:
            FileNotFoundError: If GTFS file not found
            ValueError: If required tables are missing
        """
        logger.info(f"Parsing GTFS data from {self.gtfs_path}...")

        if not os.path.exists(self.gtfs_path):
            raise FileNotFoundError(f"GTFS file not found: {self.gtfs_path}")

        with zipfile.ZipFile(self.gtfs_path, 'r') as zip_ref:
            # List available files
            available_files = [f for f in zip_ref.namelist() if f.endswith('.txt')]
            logger.info(f"Found {len(available_files)} files in GTFS archive")

            # Load each required table
            for table_name in REQUIRED_GTFS_TABLES:
                filename = f"{table_name}.txt"
                if filename in available_files:
                    with zip_ref.open(filename) as file:
                        self.data[table_name] = pd.read_csv(file, dtype=str)
                        logger.info(f"Loaded {table_name}: {len(self.data[table_name])} rows")
                else:
                    logger.warning(f"Required file not found: {filename}")

        # Validate required tables
        self._validate_data()
        logger.info("GTFS data parsed successfully")

    def _validate_data(self) -> None:
        """
        Validate that all required GTFS tables are present.

        Raises:
            ValueError: If required tables are missing
        """
        missing_tables = [
            table for table in REQUIRED_GTFS_TABLES
            if table not in self.data
        ]

        if missing_tables:
            raise ValueError(f"Missing required GTFS tables: {missing_tables}")

    def _parse_time(self, time_str: str) -> time:
        """
        Parse GTFS time string (HH:MM:SS format, may exceed 24 hours).

        Args:
            time_str: Time string from GTFS

        Returns:
            Python time object
        """
        parts = time_str.split(':')
        hours = int(parts[0])
        minutes = int(parts[1])
        seconds = int(parts[2])

        # Handle times past midnight (e.g., 25:00:00)
        if hours >= 24:
            hours = hours % 24

        return time(hours, minutes, seconds)

    def _convert_to_datetime(self, date_str: str, time_str: str) -> datetime:
        """
        Convert GTFS date and time to UTC datetime.

        Args:
            date_str: Date string (YYYYMMDD)
            time_str: Time string (HH:MM:SS)

        Returns:
            UTC datetime object
        """
        # Parse date
        date_obj = datetime.strptime(date_str, '%Y%m%d').date()

        # Parse time
        time_obj = self._parse_time(time_str)

        # Combine and localize to Montreal timezone
        dt_local = self.local_tz.localize(datetime.combine(date_obj, time_obj))

        # Convert to UTC
        dt_utc = dt_local.astimezone(self.utc_tz)

        return dt_utc

    def load_stops_to_db(self, session: Session) -> int:
        """
        Load stops data into database.

        Args:
            session: Database session

        Returns:
            Number of stops loaded
        """
        if 'stops' not in self.data:
            logger.warning("No stops data to load")
            return 0

        stops_df = self.data['stops']
        count = 0

        for _, row in stops_df.iterrows():
            # Only load bus stops (location_type = 0 or null)
            location_type = int(row.get('location_type', 0)) if pd.notna(row.get('location_type')) else 0
            if location_type != 0:
                continue

            stop = Stop(
                stop_id=row['stop_id'],
                stop_code=row.get('stop_code'),
                stop_name=row['stop_name'],
                stop_desc=row.get('stop_desc'),
                stop_lat=float(row['stop_lat']),
                stop_lon=float(row['stop_lon']),
                zone_id=row.get('zone_id'),
                stop_url=row.get('stop_url'),
                location_type=location_type,
                parent_station=row.get('parent_station'),
                wheelchair_boarding=int(row.get('wheelchair_boarding', 0)) if pd.notna(row.get('wheelchair_boarding')) else 0
            )
            session.merge(stop)
            count += 1

            if count % 1000 == 0:
                session.commit()
                logger.info(f"Loaded {count} stops...")

        session.commit()
        return count

    def load_routes_to_db(self, session: Session) -> int:
        """
        Load routes data into database.

        Args:
            session: Database session

        Returns:
            Number of routes loaded
        """
        if 'routes' not in self.data:
            logger.warning("No routes data to load")
            return 0

        routes_df = self.data['routes']
        count = 0

        for _, row in routes_df.iterrows():
            # Only load bus routes (route_type = 3)
            route_type = int(row.get('route_type', 3))
            if route_type != 3:
                continue

            route = Route(
                route_id=row['route_id'],
                agency_id=row.get('agency_id'),
                route_short_name=row.get('route_short_name', ''),
                route_long_name=row.get('route_long_name', ''),
                route_desc=row.get('route_desc'),
                route_type=route_type,
                route_url=row.get('route_url'),
                route_color=row.get('route_color'),
                route_text_color=row.get('route_text_color')
            )
            session.merge(route)
            count += 1

        session.commit()
        return count

    def load_trips_to_db(self, session: Session) -> int:
        """
        Load trips data into database.

        Args:
            session: Database session

        Returns:
            Number of trips loaded
        """
        if 'trips' not in self.data:
            logger.warning("No trips data to load")
            return 0

        trips_df = self.data['trips']
        count = 0

        for _, row in trips_df.iterrows():
            trip = Trip(
                trip_id=row['trip_id'],
                route_id=row['route_id'],
                service_id=row['service_id'],
                trip_headsign=row.get('trip_headsign'),
                trip_short_name=row.get('trip_short_name'),
                direction_id=int(row['direction_id']) if pd.notna(row.get('direction_id')) else None,
                block_id=row.get('block_id'),
                shape_id=row.get('shape_id'),
                wheelchair_accessible=int(row.get('wheelchair_accessible', 0)) if pd.notna(row.get('wheelchair_accessible')) else 0,
                bikes_allowed=int(row.get('bikes_allowed', 0)) if pd.notna(row.get('bikes_allowed')) else 0
            )
            session.merge(trip)
            count += 1

            if count % 5000 == 0:
                session.commit()
                logger.info(f"Loaded {count} trips...")

        session.commit()
        return count

    def load_schedules_to_db(
        self,
        session: Session,
        reference_date: Optional[str] = None
    ) -> int:
        """
        Load stop_times (schedules) data into database.

        Args:
            session: Database session
            reference_date: Reference date for time conversion (YYYYMMDD format)
                           If None, uses today's date

        Returns:
            Number of schedule entries loaded
        """
        if 'stop_times' not in self.data:
            logger.warning("No stop_times data to load")
            return 0

        if reference_date is None:
            reference_date = datetime.now().strftime('%Y%m%d')

        stop_times_df = self.data['stop_times']
        count = 0

        for _, row in stop_times_df.iterrows():
            try:
                arrival_dt = self._convert_to_datetime(reference_date, row['arrival_time'])
                departure_dt = self._convert_to_datetime(reference_date, row['departure_time'])

                schedule = Schedule(
                    trip_id=row['trip_id'],
                    stop_id=row['stop_id'],
                    arrival_time=arrival_dt,
                    departure_time=departure_dt,
                    stop_sequence=int(row['stop_sequence']),
                    stop_headsign=row.get('stop_headsign'),
                    pickup_type=int(row.get('pickup_type', 0)) if pd.notna(row.get('pickup_type')) else 0,
                    drop_off_type=int(row.get('drop_off_type', 0)) if pd.notna(row.get('drop_off_type')) else 0
                )
                session.merge(schedule)
                count += 1

                if count % 10000 == 0:
                    session.commit()
                    logger.info(f"Loaded {count} schedules...")

            except Exception as e:
                logger.warning(f"Error loading schedule for trip {row['trip_id']}: {e}")
                continue

        session.commit()
        return count

    def get_statistics(self) -> Dict[str, int]:
        """
        Get statistics about the loaded GTFS data.

        Returns:
            Dictionary with counts of each data type
        """
        stats = {}
        for table_name, df in self.data.items():
            stats[table_name] = len(df)
        return stats

    def filter_by_routes(self, route_ids: List[str]) -> None:
        """
        Filter data to only include specified routes.

        Args:
            route_ids: List of route IDs to keep
        """
        if 'routes' in self.data:
            self.data['routes'] = self.data['routes'][
                self.data['routes']['route_id'].isin(route_ids)
            ]

        if 'trips' in self.data:
            self.data['trips'] = self.data['trips'][
                self.data['trips']['route_id'].isin(route_ids)
            ]

        if 'stop_times' in self.data and 'trips' in self.data:
            trip_ids = self.data['trips']['trip_id'].unique()
            self.data['stop_times'] = self.data['stop_times'][
                self.data['stop_times']['trip_id'].isin(trip_ids)
            ]

        logger.info(f"Filtered data to {len(route_ids)} routes")

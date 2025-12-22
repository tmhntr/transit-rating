#!/usr/bin/env python3
"""
Database initialization script for STM Transit Rating System.

This script creates all database tables and optionally populates them
with initial data from GTFS static files.
"""

import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import argparse
import logging
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.database.models import Base
from src.collectors.gtfs_static import GTFSStaticParser
from config.constants import LOG_FORMAT, DATE_FORMAT

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt=DATE_FORMAT)
logger = logging.getLogger(__name__)


def get_database_url() -> str:
    """
    Get database URL from environment variables.

    Returns:
        Database connection string
    """
    db_type = os.getenv('DB_TYPE', 'sqlite')

    if db_type == 'sqlite':
        sqlite_path = os.getenv('SQLITE_PATH', 'data/stm_transit.db')
        # Ensure the directory exists
        os.makedirs(os.path.dirname(sqlite_path), exist_ok=True)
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


def create_tables(engine):
    """
    Create all database tables.

    Args:
        engine: SQLAlchemy engine
    """
    logger.info("Creating database tables...")
    Base.metadata.create_all(engine)
    logger.info("Database tables created successfully.")


def drop_tables(engine):
    """
    Drop all database tables (use with caution!).

    Args:
        engine: SQLAlchemy engine
    """
    logger.warning("Dropping all database tables...")
    Base.metadata.drop_all(engine)
    logger.info("Database tables dropped.")


def load_gtfs_static_data(session, gtfs_zip_path: str):
    """
    Load GTFS static data into the database.

    Args:
        session: Database session
        gtfs_zip_path: Path to GTFS ZIP file
    """
    logger.info(f"Loading GTFS static data from {gtfs_zip_path}...")

    parser = GTFSStaticParser(gtfs_zip_path)
    parser.parse()

    # Load stops
    logger.info("Loading stops...")
    stops_loaded = parser.load_stops_to_db(session)
    logger.info(f"Loaded {stops_loaded} stops.")

    # Load routes
    logger.info("Loading routes...")
    routes_loaded = parser.load_routes_to_db(session)
    logger.info(f"Loaded {routes_loaded} routes.")

    # Load trips
    logger.info("Loading trips...")
    trips_loaded = parser.load_trips_to_db(session)
    logger.info(f"Loaded {trips_loaded} trips.")

    # Load schedules (stop_times)
    logger.info("Loading schedules...")
    schedules_loaded = parser.load_schedules_to_db(session)
    logger.info(f"Loaded {schedules_loaded} scheduled stop times.")

    session.commit()
    logger.info("GTFS static data loaded successfully.")


def verify_database(session):
    """
    Verify database structure and content.

    Args:
        session: Database session
    """
    from src.database.models import Stop, Route, Trip, Schedule

    logger.info("Verifying database...")

    stops_count = session.query(Stop).count()
    routes_count = session.query(Route).count()
    trips_count = session.query(Trip).count()
    schedules_count = session.query(Schedule).count()

    logger.info(f"Database verification:")
    logger.info(f"  - Stops: {stops_count}")
    logger.info(f"  - Routes: {routes_count}")
    logger.info(f"  - Trips: {trips_count}")
    logger.info(f"  - Schedules: {schedules_count}")

    if stops_count == 0:
        logger.warning("No stops found. Consider loading GTFS static data.")


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description='Initialize STM Transit Rating System database'
    )
    parser.add_argument(
        '--drop',
        action='store_true',
        help='Drop existing tables before creating (WARNING: destroys all data)'
    )
    parser.add_argument(
        '--load-gtfs',
        type=str,
        metavar='PATH',
        help='Load GTFS static data from ZIP file'
    )
    parser.add_argument(
        '--verify',
        action='store_true',
        help='Verify database structure and content'
    )

    args = parser.parse_args()

    # Get database URL
    try:
        db_url = get_database_url()
        logger.info(f"Using database: {db_url.split('@')[-1] if '@' in db_url else db_url}")
    except Exception as e:
        logger.error(f"Error getting database URL: {e}")
        return 1

    # Create engine
    try:
        engine = create_engine(db_url, echo=False)
        Session = sessionmaker(bind=engine)
        session = Session()
    except Exception as e:
        logger.error(f"Error connecting to database: {e}")
        return 1

    try:
        # Drop tables if requested
        if args.drop:
            response = input("Are you sure you want to drop all tables? (yes/no): ")
            if response.lower() == 'yes':
                drop_tables(engine)
            else:
                logger.info("Skipping table drop.")

        # Create tables
        create_tables(engine)

        # Load GTFS data if requested
        if args.load_gtfs:
            if not os.path.exists(args.load_gtfs):
                logger.error(f"GTFS file not found: {args.load_gtfs}")
                return 1
            load_gtfs_static_data(session, args.load_gtfs)

        # Verify database if requested
        if args.verify:
            verify_database(session)

        logger.info("Database setup completed successfully.")
        return 0

    except Exception as e:
        logger.error(f"Error during database setup: {e}", exc_info=True)
        session.rollback()
        return 1
    finally:
        session.close()


if __name__ == '__main__':
    sys.exit(main())

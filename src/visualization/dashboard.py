"""
Streamlit Dashboard for STM Transit Rating System.

Interactive web dashboard for exploring transit stop ratings and performance.
"""

import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from datetime import date, timedelta

import streamlit as st
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import streamlit.components.v1 as components

from src.database.models import Stop, StopRating
from src.database.queries import (
    get_stop_by_id, get_latest_rating_for_stop,
    get_top_rated_stops, get_worst_rated_stops,
    get_daily_metrics, get_system_wide_statistics
)
from src.visualization.plots import (
    plot_rating_distribution_plotly,
    plot_daily_metrics_plotly,
    create_performance_heatmap,
    create_rating_map
)

# Load environment variables
load_dotenv()

# Page configuration
st.set_page_config(
    page_title="STM Transit Rating System",
    page_icon="🚌",
    layout="wide",
    initial_sidebar_state="expanded"
)


@st.cache_resource
def init_database():
    """Initialize database connection."""
    db_type = os.getenv('DB_TYPE', 'sqlite')

    if db_type == 'sqlite':
        sqlite_path = os.getenv('SQLITE_PATH', 'data/stm_transit.db')
        db_url = f'sqlite:///{sqlite_path}'
    else:
        db_host = os.getenv('DB_HOST', 'localhost')
        db_port = os.getenv('DB_PORT', '5432')
        db_name = os.getenv('DB_NAME', 'stm_transit_rating')
        db_user = os.getenv('DB_USER', 'stm_user')
        db_password = os.getenv('DB_PASSWORD', '')
        db_url = f'postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}'

    engine = create_engine(db_url, echo=False)
    Session = sessionmaker(bind=engine)
    return Session


def render_star_rating(rating: int) -> str:
    """Render star rating as emoji string."""
    return '⭐' * rating


def main():
    """Main dashboard function."""
    st.title("🚌 STM Transit Stop Rating System")
    st.markdown("*Real-time performance ratings for Montreal's STM bus stops*")

    # Initialize database
    try:
        Session = init_database()
        session = Session()
    except Exception as e:
        st.error(f"Database connection error: {e}")
        st.stop()

    # Sidebar navigation
    st.sidebar.title("Navigation")
    page = st.sidebar.radio(
        "Select Page",
        ["Overview", "Map", "Stop Lookup", "Top/Bottom Stops", "System Analytics"]
    )

    # Date range selector (common for most pages)
    st.sidebar.markdown("---")
    st.sidebar.subheader("Date Range")
    default_end = date.today()
    default_start = default_end - timedelta(days=30)

    start_date = st.sidebar.date_input("Start Date", default_start)
    end_date = st.sidebar.date_input("End Date", default_end)

    if start_date > end_date:
        st.sidebar.error("Start date must be before end date")
        return

    # Page routing
    if page == "Overview":
        render_overview_page(session, start_date, end_date)
    elif page == "Map":
        render_map_page(session, start_date)
    elif page == "Stop Lookup":
        render_stop_lookup_page(session, start_date, end_date)
    elif page == "Top/Bottom Stops":
        render_rankings_page(session, start_date)
    elif page == "System Analytics":
        render_system_analytics_page(session, start_date, end_date)

    session.close()


def render_overview_page(session, start_date: date, end_date: date):
    """Render overview page with system-wide statistics."""
    st.header("System Overview")

    # Get system-wide statistics
    from datetime import datetime
    start_dt = datetime.combine(start_date, datetime.min.time())
    end_dt = datetime.combine(end_date, datetime.max.time())

    stats = get_system_wide_statistics(session, start_dt, end_dt)

    # Display key metrics in columns
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Total Observations",
            f"{stats['total_observations']:,}"
        )

    with col2:
        otp = stats['on_time_performance']
        st.metric(
            "System OTP",
            f"{otp:.1%}" if otp else "N/A"
        )

    with col3:
        avg_delay = stats['avg_delay_seconds']
        st.metric(
            "Avg Delay",
            f"{avg_delay:.0f}s" if avg_delay else "N/A"
        )

    with col4:
        cancel_rate = stats['cancellation_rate']
        st.metric(
            "Cancellation Rate",
            f"{cancel_rate:.1%}" if cancel_rate else "N/A"
        )

    st.markdown("---")

    # Additional statistics
    col1, col2 = st.columns(2)

    with col1:
        st.metric("Active Stops", stats['active_stops'])

    with col2:
        st.metric("Active Routes", stats['active_routes'])

    # Rating distribution
    st.subheader("Rating Distribution")
    ratings = session.query(StopRating).filter(
        StopRating.period_start >= start_date
    ).all()

    if ratings:
        fig = plot_rating_distribution_plotly(ratings)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No ratings available for selected period")


def render_map_page(session, start_date: date):
    """Render interactive map of stop ratings."""
    st.header("Stop Ratings Map")

    # Get all stops with ratings
    stops_with_ratings = session.query(Stop, StopRating).join(
        StopRating, Stop.stop_id == StopRating.stop_id
    ).filter(
        StopRating.period_start >= start_date
    ).all()

    if not stops_with_ratings:
        st.info("No rated stops available for the selected period")
        return

    st.write(f"Showing **{len(stops_with_ratings)}** rated stops. "
             "Click a marker to see details.")

    # Filter by star rating
    selected_stars = st.multiselect(
        "Filter by rating",
        options=[5, 4, 3, 2, 1],
        default=[5, 4, 3, 2, 1],
        format_func=lambda x: f"{'⭐' * x} ({x} star{'s' if x != 1 else ''})"
    )

    filtered = [(s, r) for s, r in stops_with_ratings if r.star_rating in selected_stars]

    if not filtered:
        st.warning("No stops match the selected filters")
        return

    m = create_rating_map(filtered)
    map_html = m._repr_html_()
    components.html(map_html, height=600)

    # Legend
    from config.constants import RATING_COLORS
    st.markdown("**Legend:** " + " ".join(
        f"<span style='color:{color}'>●</span> {star}★"
        for star, color in sorted(RATING_COLORS.items(), reverse=True)
    ), unsafe_allow_html=True)


def render_stop_lookup_page(session, start_date: date, end_date: date):
    """Render stop lookup page."""
    st.header("Stop Performance Lookup")

    # Stop ID input
    stop_id = st.text_input("Enter Stop ID", value="")

    if not stop_id:
        st.info("Enter a stop ID to view its performance")
        return

    # Get stop information
    stop = get_stop_by_id(session, stop_id)

    if not stop:
        st.error(f"Stop {stop_id} not found")
        return

    # Display stop info
    st.subheader(f"{stop.stop_name}")
    st.write(f"**Stop ID:** {stop.stop_id}")
    st.write(f"**Location:** {stop.stop_lat:.5f}, {stop.stop_lon:.5f}")

    # Get latest rating
    rating = get_latest_rating_for_stop(session, stop_id)

    if rating:
        st.markdown("### Current Rating")
        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Rating", render_star_rating(rating.star_rating))

        with col2:
            st.metric("OTP", f"{rating.on_time_performance:.1%}")

        with col3:
            st.metric("Confidence", rating.confidence_level)

        st.write(f"**Based on:** {rating.observation_count} observations")
        st.write(f"**Period:** {rating.period_start} to {rating.period_end}")
    else:
        st.warning("No rating available for this stop")

    # Daily metrics chart
    st.markdown("---")
    st.subheader("Performance Trend")

    daily_metrics = get_daily_metrics(
        session,
        stop_id=stop_id,
        start_date=start_date,
        end_date=end_date
    )

    if daily_metrics:
        fig = plot_daily_metrics_plotly(daily_metrics)
        st.plotly_chart(fig, use_container_width=True)

        # Performance heatmap
        st.subheader("Weekly Performance Pattern")
        heatmap = create_performance_heatmap(daily_metrics)
        st.plotly_chart(heatmap, use_container_width=True)
    else:
        st.info("No daily metrics available for selected period")


def render_rankings_page(session, start_date: date):
    """Render top and bottom rated stops."""
    st.header("Stop Rankings")

    tab1, tab2 = st.tabs(["Top Rated", "Worst Rated"])

    with tab1:
        st.subheader("Top 10 Rated Stops")
        top_stops = get_top_rated_stops(session, limit=10, period_start=start_date)

        if top_stops:
            data = []
            for stop, rating in top_stops:
                data.append({
                    'Stop ID': stop.stop_id,
                    'Stop Name': stop.stop_name,
                    'Rating': render_star_rating(rating.star_rating),
                    'OTP': f"{rating.on_time_performance:.1%}",
                    'Avg Delay': f"{rating.avg_delay_seconds:.0f}s",
                    'Confidence': rating.confidence_level
                })

            df = pd.DataFrame(data)
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("No ratings available")

    with tab2:
        st.subheader("Bottom 10 Rated Stops")
        worst_stops = get_worst_rated_stops(session, limit=10, period_start=start_date)

        if worst_stops:
            data = []
            for stop, rating in worst_stops:
                data.append({
                    'Stop ID': stop.stop_id,
                    'Stop Name': stop.stop_name,
                    'Rating': render_star_rating(rating.star_rating),
                    'OTP': f"{rating.on_time_performance:.1%}",
                    'Avg Delay': f"{rating.avg_delay_seconds:.0f}s",
                    'Confidence': rating.confidence_level
                })

            df = pd.DataFrame(data)
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("No ratings available")


def render_system_analytics_page(session, start_date: date, end_date: date):
    """Render system-wide analytics page."""
    st.header("System Analytics")

    # Get all ratings
    ratings = session.query(StopRating).filter(
        StopRating.period_start >= start_date
    ).all()

    if not ratings:
        st.info("No ratings available for analysis")
        return

    # Rating distribution
    st.subheader("Rating Distribution")
    fig = plot_rating_distribution_plotly(ratings)
    st.plotly_chart(fig, use_container_width=True)

    # Statistics by confidence level
    st.subheader("Ratings by Confidence Level")

    confidence_data = {}
    for level in ['HIGH', 'MEDIUM', 'LOW']:
        level_ratings = [r for r in ratings if r.confidence_level == level]
        confidence_data[level] = len(level_ratings)

    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("High Confidence", confidence_data.get('HIGH', 0))
    with col2:
        st.metric("Medium Confidence", confidence_data.get('MEDIUM', 0))
    with col3:
        st.metric("Low Confidence", confidence_data.get('LOW', 0))

    # Average metrics by star rating
    st.subheader("Average Metrics by Star Rating")

    metrics_by_rating = {}
    for star in range(1, 6):
        star_ratings = [r for r in ratings if r.star_rating == star]
        if star_ratings:
            metrics_by_rating[star] = {
                'count': len(star_ratings),
                'avg_otp': sum(r.on_time_performance for r in star_ratings) / len(star_ratings),
                'avg_delay': sum(r.avg_delay_seconds for r in star_ratings) / len(star_ratings)
            }

    data = []
    for star, metrics in sorted(metrics_by_rating.items()):
        data.append({
            'Rating': render_star_rating(star),
            'Count': metrics['count'],
            'Avg OTP': f"{metrics['avg_otp']:.1%}",
            'Avg Delay': f"{metrics['avg_delay']:.0f}s"
        })

    if data:
        df = pd.DataFrame(data)
        st.dataframe(df, use_container_width=True, hide_index=True)


if __name__ == '__main__':
    main()

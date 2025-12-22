"""
Plotting functions for STM Transit Rating System.

This module provides visualization functions for transit performance data
using matplotlib and plotly.
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import date

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import plotly.graph_objects as go
import plotly.express as px
import folium
from folium.plugins import MarkerCluster

from src.database.models import Stop, DailyMetric, StopRating
from config.constants import RATING_COLORS, DEFAULT_MAP_CENTER, DEFAULT_MAP_ZOOM

logger = logging.getLogger(__name__)


def plot_otp_trend(
    daily_metrics: List[DailyMetric],
    title: str = "On-Time Performance Trend"
) -> plt.Figure:
    """
    Plot on-time performance trend over time.

    Args:
        daily_metrics: List of DailyMetric objects
        title: Plot title

    Returns:
        Matplotlib figure
    """
    if not daily_metrics:
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.text(0.5, 0.5, 'No data available', ha='center', va='center')
        return fig

    df = pd.DataFrame([
        {
            'date': m.date,
            'otp': m.on_time_performance * 100 if m.on_time_performance else None
        }
        for m in daily_metrics
    ])

    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(df['date'], df['otp'], marker='o', linewidth=2, markersize=6)
    ax.axhline(y=90, color='g', linestyle='--', label='5-star threshold (90%)')
    ax.axhline(y=80, color='y', linestyle='--', label='4-star threshold (80%)')

    ax.set_xlabel('Date')
    ax.set_ylabel('On-Time Performance (%)')
    ax.set_title(title)
    ax.legend()
    ax.grid(True, alpha=0.3)

    # Format x-axis dates
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
    plt.xticks(rotation=45)

    plt.tight_layout()
    return fig


def plot_delay_distribution(
    delays: List[float],
    title: str = "Delay Distribution"
) -> plt.Figure:
    """
    Plot histogram of delay distribution.

    Args:
        delays: List of delay values in seconds
        title: Plot title

    Returns:
        Matplotlib figure
    """
    fig, ax = plt.subplots(figsize=(10, 6))

    if not delays:
        ax.text(0.5, 0.5, 'No data available', ha='center', va='center')
        return fig

    # Convert to minutes
    delays_min = [d / 60 for d in delays]

    ax.hist(delays_min, bins=50, edgecolor='black', alpha=0.7)
    ax.axvline(x=-1, color='r', linestyle='--', label='Early threshold (-1 min)')
    ax.axvline(x=5, color='r', linestyle='--', label='Late threshold (+5 min)')

    ax.set_xlabel('Delay (minutes)')
    ax.set_ylabel('Frequency')
    ax.set_title(title)
    ax.legend()
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    return fig


def create_rating_map(
    stops_with_ratings: List[tuple[Stop, StopRating]],
    center: Optional[List[float]] = None
) -> folium.Map:
    """
    Create interactive map with stop ratings.

    Args:
        stops_with_ratings: List of (Stop, StopRating) tuples
        center: Map center coordinates [lat, lon]

    Returns:
        Folium map object
    """
    if center is None:
        center = DEFAULT_MAP_CENTER

    m = folium.Map(location=center, zoom_start=DEFAULT_MAP_ZOOM)

    # Create marker cluster
    marker_cluster = MarkerCluster().add_to(m)

    for stop, rating in stops_with_ratings:
        color = RATING_COLORS.get(rating.star_rating, '#888888')

        # Create popup text
        popup_text = f"""
        <b>{stop.stop_name}</b><br>
        Rating: {'⭐' * rating.star_rating}<br>
        OTP: {rating.on_time_performance:.1%}<br>
        Avg Delay: {rating.avg_delay_seconds:.0f}s<br>
        Confidence: {rating.confidence_level}
        """

        folium.Marker(
            location=[stop.stop_lat, stop.stop_lon],
            popup=folium.Popup(popup_text, max_width=200),
            icon=folium.Icon(color='white', icon_color=color, icon='bus', prefix='fa')
        ).add_to(marker_cluster)

    return m


def plot_rating_distribution_plotly(
    ratings: List[StopRating],
    title: str = "Stop Rating Distribution"
) -> go.Figure:
    """
    Create interactive rating distribution chart with Plotly.

    Args:
        ratings: List of StopRating objects
        title: Plot title

    Returns:
        Plotly figure
    """
    if not ratings:
        fig = go.Figure()
        fig.add_annotation(text="No data available", xref="paper", yref="paper",
                          x=0.5, y=0.5, showarrow=False)
        return fig

    rating_counts = pd.Series([r.star_rating for r in ratings]).value_counts().sort_index()

    colors = [RATING_COLORS.get(star, '#888888') for star in rating_counts.index]

    fig = go.Figure(data=[
        go.Bar(
            x=[f"{star} Stars" for star in rating_counts.index],
            y=rating_counts.values,
            marker_color=colors,
            text=rating_counts.values,
            textposition='auto'
        )
    ])

    fig.update_layout(
        title=title,
        xaxis_title="Rating",
        yaxis_title="Number of Stops",
        template="plotly_white"
    )

    return fig


def plot_performance_comparison_plotly(
    stops_data: Dict[str, Dict[str, Any]],
    title: str = "Stop Performance Comparison"
) -> go.Figure:
    """
    Create radar chart comparing multiple stops.

    Args:
        stops_data: Dictionary mapping stop_id to performance metrics
        title: Plot title

    Returns:
        Plotly figure
    """
    fig = go.Figure()

    for stop_id, metrics in stops_data.items():
        fig.add_trace(go.Scatterpolar(
            r=[
                metrics.get('otp', 0) * 100,
                100 - (metrics.get('avg_delay', 600) / 6),  # Normalize to 0-100
                100 - (metrics.get('cancel_rate', 1) * 100)
            ],
            theta=['On-Time', 'Low Delay', 'Reliability'],
            fill='toself',
            name=stop_id
        ))

    fig.update_layout(
        polar=dict(
            radialaxis=dict(
                visible=True,
                range=[0, 100]
            )
        ),
        showlegend=True,
        title=title
    )

    return fig


def plot_daily_metrics_plotly(
    daily_metrics: List[DailyMetric],
    title: str = "Daily Performance Metrics"
) -> go.Figure:
    """
    Create multi-line chart of daily metrics.

    Args:
        daily_metrics: List of DailyMetric objects
        title: Plot title

    Returns:
        Plotly figure
    """
    if not daily_metrics:
        fig = go.Figure()
        fig.add_annotation(text="No data available", xref="paper", yref="paper",
                          x=0.5, y=0.5, showarrow=False)
        return fig

    df = pd.DataFrame([
        {
            'date': m.date,
            'otp': m.on_time_performance * 100 if m.on_time_performance else None,
            'avg_delay': m.avg_delay_seconds / 60 if m.avg_delay_seconds else None,  # Convert to minutes
            'cancel_rate': m.cancellation_rate * 100 if m.cancellation_rate else None
        }
        for m in daily_metrics
    ])

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=df['date'],
        y=df['otp'],
        mode='lines+markers',
        name='OTP (%)',
        yaxis='y'
    ))

    fig.add_trace(go.Scatter(
        x=df['date'],
        y=df['avg_delay'],
        mode='lines+markers',
        name='Avg Delay (min)',
        yaxis='y2'
    ))

    fig.update_layout(
        title=title,
        xaxis=dict(title='Date'),
        yaxis=dict(
            title='On-Time Performance (%)',
            side='left'
        ),
        yaxis2=dict(
            title='Average Delay (minutes)',
            side='right',
            overlaying='y'
        ),
        hovermode='x unified',
        template="plotly_white"
    )

    return fig


def create_performance_heatmap(
    daily_metrics: List[DailyMetric],
    title: str = "Performance Heatmap"
) -> go.Figure:
    """
    Create heatmap of performance over time.

    Args:
        daily_metrics: List of DailyMetric objects
        title: Plot title

    Returns:
        Plotly figure
    """
    if not daily_metrics:
        fig = go.Figure()
        fig.add_annotation(text="No data available", xref="paper", yref="paper",
                          x=0.5, y=0.5, showarrow=False)
        return fig

    df = pd.DataFrame([
        {
            'date': m.date,
            'otp': m.on_time_performance * 100 if m.on_time_performance else None
        }
        for m in daily_metrics
    ])

    # Add weekday and week number
    df['date'] = pd.to_datetime(df['date'])
    df['weekday'] = df['date'].dt.day_name()
    df['week'] = df['date'].dt.isocalendar().week

    pivot = df.pivot(index='weekday', columns='week', values='otp')

    fig = go.Figure(data=go.Heatmap(
        z=pivot.values,
        x=pivot.columns,
        y=pivot.index,
        colorscale='RdYlGn',
        colorbar=dict(title="OTP (%)"),
        hoverongaps=False
    ))

    fig.update_layout(
        title=title,
        xaxis_title="Week Number",
        yaxis_title="Day of Week",
        template="plotly_white"
    )

    return fig

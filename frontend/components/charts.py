"""Reusable chart components for the dashboard."""
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd


def create_market_heatmap(data: dict) -> go.Figure:
    """Create a heatmap of market indices performance.

    Args:
        data: Dict of {index_name: {price, change_pct}}
    """
    names = []
    changes = []
    for name, d in data.items():
        if isinstance(d, dict):
            names.append(name)
            changes.append(d.get("change_pct", 0) or 0)

    colors = ["#00c853" if c > 0 else "#ff1744" if c < 0 else "#757575" for c in changes]

    fig = go.Figure(go.Bar(
        x=names,
        y=changes,
        marker_color=colors,
        text=[f"{c:+.2f}%" for c in changes],
        textposition="outside",
    ))

    fig.update_layout(
        title="Market Performance",
        yaxis_title="Change %",
        template="plotly_dark",
        height=350,
        margin=dict(l=40, r=40, t=50, b=80),
        xaxis_tickangle=-45,
    )

    return fig


def create_sector_treemap(sector_data: dict) -> go.Figure:
    """Create a treemap of sector allocation.

    Args:
        sector_data: Dict of {sector_name: weight_pct}
    """
    labels = list(sector_data.keys())
    values = list(sector_data.values())

    fig = px.treemap(
        names=labels,
        parents=["" for _ in labels],
        values=values,
        color=values,
        color_continuous_scale="RdYlGn",
        title="Sector Allocation",
    )

    fig.update_layout(
        height=400,
        margin=dict(l=10, r=10, t=50, b=10),
    )

    return fig


def create_pnl_waterfall(holdings: list) -> go.Figure:
    """Create a waterfall chart showing P&L contribution of each holding.

    Args:
        holdings: List of {symbol, pnl, pnl_pct}
    """
    symbols = [h.get("symbol", "?") for h in holdings]
    pnls = [h.get("pnl", 0) for h in holdings]

    colors = ["#00c853" if p > 0 else "#ff1744" for p in pnls]

    fig = go.Figure(go.Bar(
        x=symbols,
        y=pnls,
        marker_color=colors,
        text=[f"₹{p:,.0f}" for p in pnls],
        textposition="outside",
    ))

    fig.update_layout(
        title="P&L by Holding",
        yaxis_title="P&L (₹)",
        template="plotly_dark",
        height=350,
        margin=dict(l=50, r=50, t=50, b=50),
    )

    return fig


def create_mini_sparkline(values: list, color: str = "#2196f3") -> go.Figure:
    """Create a minimal sparkline chart.

    Args:
        values: List of numeric values
        color: Line color
    """
    fig = go.Figure(go.Scatter(
        y=values,
        mode="lines",
        line=dict(color=color, width=2),
        fill="tozeroy",
        fillcolor=f"rgba({','.join(str(int(color.lstrip('#')[i:i+2], 16)) for i in (0, 2, 4))}, 0.1)",
    ))

    fig.update_layout(
        height=80,
        margin=dict(l=0, r=0, t=0, b=0),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )

    return fig


def create_gauge_chart(value: float, title: str, max_val: float = 100,
                       ranges: list = None) -> go.Figure:
    """Create a gauge/meter chart for scores.

    Args:
        value: Current value
        title: Chart title
        max_val: Maximum value
        ranges: List of (threshold, color, label) tuples
    """
    if ranges is None:
        ranges = [
            (30, "#ff1744", "Poor"),
            (60, "#ffc107", "Fair"),
            (80, "#00c853", "Good"),
            (100, "#2196f3", "Excellent"),
        ]

    steps = []
    prev = 0
    for threshold, color, label in ranges:
        steps.append(dict(range=[prev, threshold], color=color, name=label))
        prev = threshold

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        title=dict(text=title),
        gauge=dict(
            axis=dict(range=[0, max_val]),
            steps=steps,
            bar=dict(color="#ffffff"),
            threshold=dict(
                line=dict(color="#ffffff", width=4),
                thickness=0.75,
                value=value,
            ),
        ),
    ))

    fig.update_layout(
        height=250,
        margin=dict(l=20, r=20, t=60, b=20),
        paper_bgcolor="rgba(0,0,0,0)",
    )

    return fig


def create_comparison_chart(stocks: list) -> go.Figure:
    """Create a comparison bar chart for multiple stocks.

    Args:
        stocks: List of {symbol, price, change_pct, pe_ratio}
    """
    symbols = [s.get("symbol", "?") for s in stocks]
    changes = [s.get("change_pct", 0) or 0 for s in stocks]

    colors = ["#00c853" if c > 0 else "#ff1744" if c < 0 else "#757575" for c in changes]

    fig = go.Figure(go.Bar(
        x=symbols,
        y=changes,
        marker_color=colors,
        text=[f"{c:+.2f}%" for c in changes],
        textposition="outside",
    ))

    fig.update_layout(
        title="Stock Comparison - Daily Change %",
        yaxis_title="Change %",
        template="plotly_dark",
        height=350,
        margin=dict(l=50, r=50, t=50, b=50),
    )

    return fig

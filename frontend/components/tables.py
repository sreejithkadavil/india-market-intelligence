"""Reusable table components for the dashboard."""
import streamlit as st
import pandas as pd


def render_stock_table(stocks: list, columns: dict = None, title: str = "",
                       show_index: bool = False, sortable: bool = True):
    """Render a formatted stock data table.

    Args:
        stocks: List of stock dicts
        columns: Dict mapping data keys to display names
        title: Optional table title
        show_index: Whether to show row index
        sortable: Whether columns are sortable (via Streamlit dataframe)
    """
    if not stocks:
        st.info("No data available.")
        return

    if title:
        st.markdown(f"#### {title}")

    df = pd.DataFrame(stocks)

    if columns is None:
        columns = {
            "symbol": "Symbol",
            "name": "Name",
            "price": "Price (₹)",
            "change_pct": "Change %",
            "sector": "Sector",
        }

    available = {k: v for k, v in columns.items() if k in df.columns}
    if not available:
        st.warning("No matching columns found in data.")
        return

    df_display = df[list(available.keys())].rename(columns=available)

    # Format specific column types
    _format_price_columns(df_display, ["Price (₹)", "Avg Price", "Current Price",
                                        "52W High (₹)", "52W Low (₹)", "P&L"])
    _format_pct_columns(df_display, ["Change %", "P&L %", "% From High", "Weight %"])
    _format_ratio_columns(df_display, ["P/E", "P/B"])
    _format_score_columns(df_display, ["Score"])

    st.dataframe(df_display, use_container_width=True, hide_index=not show_index)
    st.caption(f"Showing {len(df_display)} items")


def render_holdings_table(holdings: list, title: str = "Portfolio Holdings"):
    """Render a portfolio holdings table with P&L coloring."""
    columns = {
        "symbol": "Symbol",
        "name": "Name",
        "quantity": "Qty",
        "avg_price": "Avg Price",
        "current_price": "Current Price",
        "pnl": "P&L",
        "pnl_pct": "P&L %",
        "weight": "Weight %",
        "sector": "Sector",
    }
    render_stock_table(holdings, columns=columns, title=title)


def render_news_table(news: list, title: str = "News"):
    """Render a news items table."""
    if not news:
        st.info("No news available.")
        return

    if title:
        st.markdown(f"#### {title}")

    for i, n in enumerate(news):
        with st.container():
            col_main, col_meta = st.columns([4, 1])
            with col_main:
                headline = n.get("headline", "No headline")
                link = n.get("link", "")
                if link:
                    st.markdown(f"**{i+1}. [{headline}]({link})**")
                else:
                    st.markdown(f"**{i+1}. {headline}**")

                summary = n.get("summary", "")
                if summary and summary != headline:
                    st.caption(summary[:150] + "..." if len(summary) > 150 else summary)

            with col_meta:
                st.caption(n.get("source", ""))
                st.caption(n.get("published", ""))

            if i < len(news) - 1:
                st.divider()


def render_signal_table(signals: list, title: str = "Technical Signals"):
    """Render technical signals with color-coded strength."""
    if not signals:
        st.info("No signals detected.")
        return

    if title:
        st.markdown(f"#### {title}")

    for signal in signals:
        name = signal.get("name", "Unknown")
        direction = signal.get("direction", "neutral")
        strength = signal.get("strength", 0)

        if direction == "bullish":
            emoji = "🟢"
            color = "green"
        elif direction == "bearish":
            emoji = "🔴"
            color = "red"
        else:
            emoji = "🟡"
            color = "orange"

        # Strength bar
        filled = "█" * int(strength)
        empty = "░" * (10 - int(strength))

        st.markdown(f"{emoji} **{name}** | Strength: {filled}{empty} ({strength}/10)")


def render_metrics_row(metrics: dict, columns: int = 4):
    """Render a row of metric cards.

    Args:
        metrics: Dict of {label: {value, delta, help}}
        columns: Number of columns
    """
    cols = st.columns(columns)
    for i, (label, data) in enumerate(metrics.items()):
        with cols[i % columns]:
            if isinstance(data, dict):
                st.metric(
                    label=label,
                    value=data.get("value", "N/A"),
                    delta=data.get("delta"),
                    help=data.get("help"),
                )
            else:
                st.metric(label=label, value=str(data))


# Internal formatting helpers

def _format_price_columns(df: pd.DataFrame, col_names: list):
    """Format columns as INR prices."""
    for col in col_names:
        if col in df.columns:
            df[col] = df[col].apply(
                lambda x: f"₹{x:,.2f}" if isinstance(x, (int, float)) else "N/A"
            )


def _format_pct_columns(df: pd.DataFrame, col_names: list):
    """Format columns as percentages."""
    for col in col_names:
        if col in df.columns:
            df[col] = df[col].apply(
                lambda x: f"{x:+.2f}%" if isinstance(x, (int, float)) else "N/A"
            )


def _format_ratio_columns(df: pd.DataFrame, col_names: list):
    """Format columns as ratios."""
    for col in col_names:
        if col in df.columns:
            df[col] = df[col].apply(
                lambda x: f"{x:.1f}" if isinstance(x, (int, float)) else "N/A"
            )


def _format_score_columns(df: pd.DataFrame, col_names: list):
    """Format columns as scores out of 10."""
    for col in col_names:
        if col in df.columns:
            df[col] = df[col].apply(
                lambda x: f"{x:.1f}/10" if isinstance(x, (int, float)) else "N/A"
            )

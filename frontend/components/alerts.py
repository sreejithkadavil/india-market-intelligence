"""Alert and notification components for the dashboard."""
import streamlit as st
from datetime import datetime


def show_market_status():
    """Display current market status (open/closed)."""
    now = datetime.now()
    weekday = now.weekday()
    hour = now.hour
    minute = now.minute
    current_time = hour * 60 + minute

    # IST market hours: 9:15 AM to 3:30 PM, Mon-Fri
    market_open = 9 * 60 + 15   # 9:15 AM
    market_close = 15 * 60 + 30  # 3:30 PM

    if weekday >= 5:  # Weekend
        st.warning("📅 Market Closed (Weekend)")
        return False
    elif current_time < market_open:
        minutes_to_open = market_open - current_time
        hours = minutes_to_open // 60
        mins = minutes_to_open % 60
        st.info(f"⏰ Pre-market | Opens in {hours}h {mins}m")
        return False
    elif current_time > market_close:
        st.info("🔒 Market Closed | After hours")
        return False
    else:
        st.success("🟢 Market Open | Trading hours")
        return True


def show_ai_disclaimer():
    """Display AI analysis disclaimer."""
    st.caption(
        "⚠️ **Disclaimer:** AI-generated analysis is for informational purposes only. "
        "Not investment advice. Always do your own research and consult a SEBI-registered "
        "advisor before making investment decisions."
    )


def show_data_freshness(timestamp: str = None):
    """Display data freshness indicator.

    Args:
        timestamp: ISO format timestamp of data
    """
    if timestamp:
        try:
            dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            age = datetime.now(dt.tzinfo) - dt if dt.tzinfo else datetime.now() - dt
            minutes = int(age.total_seconds() / 60)

            if minutes < 5:
                st.success(f"🟢 Data fresh ({minutes}m ago)")
            elif minutes < 30:
                st.info(f"🟡 Data is {minutes}m old")
            else:
                st.warning(f"🟠 Data is {minutes}m old - Consider refreshing")
        except (ValueError, TypeError):
            st.caption(f"Data timestamp: {timestamp}")
    else:
        st.caption("Data freshness unknown")


def show_connection_status(api_base: str = "http://localhost:8000"):
    """Check and display API connection status."""
    import requests
    try:
        resp = requests.get(f"{api_base}/api/health", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            version = data.get("version", "unknown")
            st.success(f"🟢 API Connected (v{version})")
            return True
        else:
            st.error(f"🔴 API Error (Status: {resp.status_code})")
            return False
    except requests.exceptions.ConnectionError:
        st.error("🔴 API Disconnected - Start backend server")
        return False
    except Exception as e:
        st.error(f"🔴 Connection Error: {e}")
        return False


def show_stock_alert(symbol: str, alert_type: str, message: str, details: str = ""):
    """Display a stock-specific alert.

    Args:
        symbol: Stock symbol
        alert_type: "bullish", "bearish", "neutral", "info"
        message: Alert message
        details: Additional details
    """
    icons = {
        "bullish": "🟢",
        "bearish": "🔴",
        "neutral": "🟡",
        "info": "ℹ️",
        "warning": "⚠️",
    }

    icon = icons.get(alert_type, "ℹ️")

    with st.container():
        st.markdown(f"{icon} **{symbol}** - {message}")
        if details:
            st.caption(details)


def show_signal_badge(signal_name: str, direction: str, strength: int):
    """Display a signal badge with color and strength.

    Args:
        signal_name: Name of the signal
        direction: "bullish", "bearish", "neutral"
        strength: Signal strength 1-10
    """
    if direction == "bullish":
        if strength >= 8:
            color = "#00c853"
            label = "STRONG BUY"
        elif strength >= 5:
            color = "#69f0ae"
            label = "BUY"
        else:
            color = "#b9f6ca"
            label = "MILD BUY"
    elif direction == "bearish":
        if strength >= 8:
            color = "#ff1744"
            label = "STRONG SELL"
        elif strength >= 5:
            color = "#ff5252"
            label = "SELL"
        else:
            color = "#ff8a80"
            label = "MILD SELL"
    else:
        color = "#ffc107"
        label = "NEUTRAL"

    st.markdown(
        f'<span style="background-color: {color}; color: white; padding: 2px 8px; '
        f'border-radius: 12px; font-size: 0.8rem; font-weight: bold;">'
        f'{label}</span> {signal_name} (Strength: {strength}/10)',
        unsafe_allow_html=True,
    )


def show_portfolio_health_badge(score: float, max_score: float = 10):
    """Display portfolio health as a colored badge.

    Args:
        score: Portfolio health score
        max_score: Maximum possible score
    """
    pct = (score / max_score) * 100

    if pct >= 80:
        color = "#00c853"
        label = "Excellent"
    elif pct >= 60:
        color = "#69f0ae"
        label = "Good"
    elif pct >= 40:
        color = "#ffc107"
        label = "Fair"
    elif pct >= 20:
        color = "#ff9800"
        label = "Needs Improvement"
    else:
        color = "#ff1744"
        label = "Poor"

    st.markdown(
        f'<div style="background: linear-gradient(135deg, {color}, {color}80); '
        f'padding: 15px; border-radius: 10px; text-align: center; color: white;">'
        f'<div style="font-size: 2rem; font-weight: bold;">{score:.1f}/{max_score}</div>'
        f'<div style="font-size: 0.9rem;">{label}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def show_error_with_help(error_msg: str, help_text: str = ""):
    """Display error with helpful troubleshooting info."""
    st.error(error_msg)
    if help_text:
        with st.expander("💡 Troubleshooting"):
            st.markdown(help_text)
    else:
        with st.expander("💡 Troubleshooting"):
            st.markdown("""
            **Common issues:**
            1. **API not running:** Start the backend with `uvicorn backend.api.main:app --reload --port 8000`
            2. **No data:** Market might be closed or the stock symbol might be invalid
            3. **Timeout:** Some operations take time. Try again with fewer stocks
            4. **AI not working:** Check that `ANTHROPIC_API_KEY` is set in `.env`
            """)

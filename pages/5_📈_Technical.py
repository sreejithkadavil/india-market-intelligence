"""Technical Analysis - Chart analysis with indicators."""
import streamlit as st
import requests
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import os

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000")

st.set_page_config(page_title="Technical Analysis - India Market Intelligence", page_icon="📈", layout="wide")


def api_get(endpoint, params=None, timeout=45):
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        st.error("Cannot connect to backend API. Start FastAPI server first.")
        return None
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


def fetch_stock_with_technicals(symbol, exchange="NSE"):
    """Fetch stock data and compute technical indicators via backend."""
    import yfinance as yf

    ticker_symbol = f"{symbol}.NS" if exchange == "NSE" else f"{symbol}.BO"
    try:
        ticker = yf.Ticker(ticker_symbol)
        hist = ticker.history(period="1y")
        if hist.empty:
            return None, None

        # Compute indicators locally using ta library
        import ta

        df = hist.copy()
        df.columns = [c.lower() for c in df.columns]

        # Trend
        df["ema_20"] = ta.trend.ema_indicator(df["close"], window=20)
        df["ema_50"] = ta.trend.ema_indicator(df["close"], window=50)
        df["ema_200"] = ta.trend.ema_indicator(df["close"], window=200)
        macd = ta.trend.MACD(df["close"])
        df["macd"] = macd.macd()
        df["macd_signal"] = macd.macd_signal()
        df["macd_hist"] = macd.macd_diff()
        df["adx"] = ta.trend.ADXIndicator(df["high"], df["low"], df["close"]).adx()

        # Momentum
        df["rsi"] = ta.momentum.rsi(df["close"], window=14)
        stoch = ta.momentum.StochasticOscillator(df["high"], df["low"], df["close"])
        df["stoch_k"] = stoch.stoch()
        df["stoch_d"] = stoch.stoch_signal()

        # Volatility
        bb = ta.volatility.BollingerBands(df["close"])
        df["bb_upper"] = bb.bollinger_hband()
        df["bb_middle"] = bb.bollinger_mavg()
        df["bb_lower"] = bb.bollinger_lband()
        df["atr"] = ta.volatility.AverageTrueRange(df["high"], df["low"], df["close"]).average_true_range()

        # Volume
        df["obv"] = ta.volume.on_balance_volume(df["close"], df["volume"])
        df["vol_sma_20"] = df["volume"].rolling(window=20).mean()

        # Info
        info = ticker.info
        stock_info = {
            "name": info.get("shortName", symbol),
            "sector": info.get("sector", "N/A"),
            "pe_ratio": info.get("trailingPE"),
            "market_cap": info.get("marketCap"),
            "week_52_high": info.get("fiftyTwoWeekHigh"),
            "week_52_low": info.get("fiftyTwoWeekLow"),
        }

        return df, stock_info

    except Exception as e:
        st.error(f"Error fetching data for {symbol}: {e}")
        return None, None


def create_candlestick_chart(df, symbol, indicators=None):
    """Create interactive candlestick chart with indicators."""
    if indicators is None:
        indicators = ["ema_20", "ema_50", "bb"]

    # Create subplots
    rows = 3
    row_heights = [0.6, 0.2, 0.2]
    specs = [[{"secondary_y": True}], [{"secondary_y": False}], [{"secondary_y": False}]]
    subplot_titles = [f"{symbol} Price", "Volume", "RSI"]

    fig = make_subplots(
        rows=rows, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=row_heights,
        specs=specs,
        subplot_titles=subplot_titles,
    )

    # Candlestick
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name="Price",
            increasing_line_color="#00c853",
            decreasing_line_color="#ff1744",
        ),
        row=1, col=1,
    )

    # EMAs
    if "ema_20" in indicators and "ema_20" in df.columns:
        fig.add_trace(
            go.Scatter(x=df.index, y=df["ema_20"], name="EMA 20",
                       line=dict(color="#2196f3", width=1)),
            row=1, col=1,
        )
    if "ema_50" in indicators and "ema_50" in df.columns:
        fig.add_trace(
            go.Scatter(x=df.index, y=df["ema_50"], name="EMA 50",
                       line=dict(color="#ff9800", width=1)),
            row=1, col=1,
        )
    if "ema_200" in indicators and "ema_200" in df.columns:
        fig.add_trace(
            go.Scatter(x=df.index, y=df["ema_200"], name="EMA 200",
                       line=dict(color="#e91e63", width=1.5, dash="dash")),
            row=1, col=1,
        )

    # Bollinger Bands
    if "bb" in indicators and "bb_upper" in df.columns:
        fig.add_trace(
            go.Scatter(x=df.index, y=df["bb_upper"], name="BB Upper",
                       line=dict(color="rgba(128,128,128,0.3)", width=1)),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(x=df.index, y=df["bb_lower"], name="BB Lower",
                       line=dict(color="rgba(128,128,128,0.3)", width=1),
                       fill="tonexty", fillcolor="rgba(128,128,128,0.1)"),
            row=1, col=1,
        )

    # Volume
    colors = ["#00c853" if c >= o else "#ff1744"
              for c, o in zip(df["close"], df["open"])]
    fig.add_trace(
        go.Bar(x=df.index, y=df["volume"], name="Volume",
               marker_color=colors, opacity=0.7),
        row=2, col=1,
    )

    if "vol_sma_20" in df.columns:
        fig.add_trace(
            go.Scatter(x=df.index, y=df["vol_sma_20"], name="Vol SMA 20",
                       line=dict(color="#ff9800", width=1)),
            row=2, col=1,
        )

    # RSI
    if "rsi" in df.columns:
        fig.add_trace(
            go.Scatter(x=df.index, y=df["rsi"], name="RSI",
                       line=dict(color="#7c4dff", width=1.5)),
            row=3, col=1,
        )
        fig.add_hline(y=70, line_dash="dash", line_color="red", opacity=0.5, row=3, col=1)
        fig.add_hline(y=30, line_dash="dash", line_color="green", opacity=0.5, row=3, col=1)
        fig.add_hrect(y0=30, y1=70, fillcolor="rgba(128,128,128,0.05)",
                      line_width=0, row=3, col=1)

    fig.update_layout(
        height=800,
        template="plotly_dark",
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis_rangeslider_visible=False,
        margin=dict(l=50, r=50, t=50, b=50),
    )

    fig.update_yaxes(title_text="Price (₹)", row=1, col=1)
    fig.update_yaxes(title_text="Volume", row=2, col=1)
    fig.update_yaxes(title_text="RSI", row=3, col=1)

    return fig


def create_macd_chart(df, symbol):
    """Create MACD indicator chart."""
    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=df.index, y=df["macd"], name="MACD",
        line=dict(color="#2196f3", width=1.5),
    ))
    fig.add_trace(go.Scatter(
        x=df.index, y=df["macd_signal"], name="Signal",
        line=dict(color="#ff9800", width=1.5),
    ))

    colors = ["#00c853" if v >= 0 else "#ff1744" for v in df["macd_hist"]]
    fig.add_trace(go.Bar(
        x=df.index, y=df["macd_hist"], name="Histogram",
        marker_color=colors, opacity=0.6,
    ))

    fig.update_layout(
        title=f"{symbol} MACD (12, 26, 9)",
        height=300,
        template="plotly_dark",
        margin=dict(l=50, r=50, t=50, b=30),
    )

    return fig


def create_stochastic_chart(df, symbol):
    """Create Stochastic Oscillator chart."""
    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=df.index, y=df["stoch_k"], name="%K",
        line=dict(color="#2196f3", width=1.5),
    ))
    fig.add_trace(go.Scatter(
        x=df.index, y=df["stoch_d"], name="%D",
        line=dict(color="#ff9800", width=1.5),
    ))

    fig.add_hline(y=80, line_dash="dash", line_color="red", opacity=0.5)
    fig.add_hline(y=20, line_dash="dash", line_color="green", opacity=0.5)

    fig.update_layout(
        title=f"{symbol} Stochastic (14, 3, 3)",
        height=250,
        template="plotly_dark",
        margin=dict(l=50, r=50, t=50, b=30),
        yaxis=dict(range=[0, 100]),
    )

    return fig


# Page content
st.title("📈 Technical Analysis")
st.markdown("Interactive charts with professional-grade technical indicators")
st.markdown("---")

# Stock input
col_input1, col_input2, col_input3 = st.columns([2, 1, 1])
with col_input1:
    symbol = st.text_input(
        "Stock Symbol",
        value="RELIANCE",
        placeholder="e.g., RELIANCE, TCS, INFY",
        key="tech_symbol",
    )
with col_input2:
    exchange = st.selectbox("Exchange", ["NSE", "BSE"], key="tech_exchange")
with col_input3:
    st.markdown("##")
    analyze = st.button("📊 Analyze", type="primary", use_container_width=True)

# Quick picks
quick_stocks = ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "TATAMOTORS", "ITC", "BAJFINANCE", "WIPRO"]
st.markdown("**Quick pick:**")
quick_cols = st.columns(len(quick_stocks))
for i, s in enumerate(quick_stocks):
    with quick_cols[i]:
        if st.button(s, key=f"tech_quick_{s}", use_container_width=True):
            symbol = s
            analyze = True

# Indicator selection
st.markdown("#### Overlay Indicators")
ind_col1, ind_col2, ind_col3 = st.columns(3)
with ind_col1:
    show_ema20 = st.checkbox("EMA 20", value=True)
    show_ema50 = st.checkbox("EMA 50", value=True)
with ind_col2:
    show_ema200 = st.checkbox("EMA 200", value=False)
    show_bb = st.checkbox("Bollinger Bands", value=True)
with ind_col3:
    show_macd = st.checkbox("MACD Chart", value=True)
    show_stoch = st.checkbox("Stochastic", value=False)

indicators = []
if show_ema20:
    indicators.append("ema_20")
if show_ema50:
    indicators.append("ema_50")
if show_ema200:
    indicators.append("ema_200")
if show_bb:
    indicators.append("bb")

# Fetch and display
if analyze and symbol:
    symbol = symbol.upper().strip()

    with st.spinner(f"Loading technical data for {symbol}..."):
        df, stock_info = fetch_stock_with_technicals(symbol, exchange)

    if df is not None and stock_info is not None:
        # Stock info header
        st.markdown(f"### {symbol} - {stock_info.get('name', symbol)}")

        info_cols = st.columns(6)
        with info_cols[0]:
            last_price = df["close"].iloc[-1]
            st.metric("Price", f"₹{last_price:,.2f}")
        with info_cols[1]:
            change = ((df["close"].iloc[-1] - df["close"].iloc[-2]) / df["close"].iloc[-2]) * 100
            st.metric("Change", f"{change:+.2f}%")
        with info_cols[2]:
            st.metric("Sector", stock_info.get("sector", "N/A"))
        with info_cols[3]:
            pe = stock_info.get("pe_ratio")
            st.metric("P/E", f"{pe:.1f}" if pe else "N/A")
        with info_cols[4]:
            high52 = stock_info.get("week_52_high")
            st.metric("52W High", f"₹{high52:,.2f}" if high52 else "N/A")
        with info_cols[5]:
            low52 = stock_info.get("week_52_low")
            st.metric("52W Low", f"₹{low52:,.2f}" if low52 else "N/A")

        # Main chart
        st.markdown("---")
        fig = create_candlestick_chart(df, symbol, indicators)
        st.plotly_chart(fig, use_container_width=True)

        # Additional charts
        chart_cols = st.columns(2)

        if show_macd and "macd" in df.columns:
            with chart_cols[0]:
                fig_macd = create_macd_chart(df, symbol)
                st.plotly_chart(fig_macd, use_container_width=True)

        if show_stoch and "stoch_k" in df.columns:
            with chart_cols[1]:
                fig_stoch = create_stochastic_chart(df, symbol)
                st.plotly_chart(fig_stoch, use_container_width=True)

        # Technical Summary
        st.markdown("### 📊 Technical Summary")
        latest = df.iloc[-1]

        sum_col1, sum_col2, sum_col3, sum_col4 = st.columns(4)

        with sum_col1:
            st.markdown("**Trend Indicators**")
            rsi = latest.get("rsi")
            if rsi:
                rsi_status = "Overbought" if rsi > 70 else "Oversold" if rsi < 30 else "Neutral"
                st.metric("RSI (14)", f"{rsi:.1f}", help=rsi_status)
            adx = latest.get("adx")
            if adx:
                trend = "Strong" if adx > 25 else "Weak"
                st.metric("ADX (14)", f"{adx:.1f}", help=f"Trend: {trend}")

        with sum_col2:
            st.markdown("**Moving Averages**")
            ema20 = latest.get("ema_20")
            ema50 = latest.get("ema_50")
            ema200 = latest.get("ema_200")
            price = latest["close"]

            if ema20:
                pos = "Above" if price > ema20 else "Below"
                st.metric("vs EMA 20", pos, delta=f"{((price-ema20)/ema20)*100:.1f}%")
            if ema50:
                pos = "Above" if price > ema50 else "Below"
                st.metric("vs EMA 50", pos, delta=f"{((price-ema50)/ema50)*100:.1f}%")

        with sum_col3:
            st.markdown("**Volatility**")
            atr = latest.get("atr")
            if atr:
                st.metric("ATR (14)", f"₹{atr:.2f}")
            bb_upper = latest.get("bb_upper")
            bb_lower = latest.get("bb_lower")
            if bb_upper and bb_lower:
                bb_width = ((bb_upper - bb_lower) / latest.get("bb_middle", price)) * 100
                st.metric("BB Width", f"{bb_width:.2f}%")

        with sum_col4:
            st.markdown("**Volume**")
            vol = latest.get("volume", 0)
            vol_avg = latest.get("vol_sma_20", 0)
            st.metric("Volume", f"{vol:,.0f}")
            if vol_avg and vol_avg > 0:
                vol_ratio = vol / vol_avg
                st.metric("vs 20D Avg", f"{vol_ratio:.1f}x")

        # Signal summary
        st.markdown("### 🚦 Signal Summary")
        signals = []

        # Check signals
        if rsi and rsi < 30:
            signals.append(("RSI Oversold", "Bullish", "🟢"))
        elif rsi and rsi > 70:
            signals.append(("RSI Overbought", "Bearish", "🔴"))

        macd_val = latest.get("macd")
        macd_sig = latest.get("macd_signal")
        if macd_val and macd_sig:
            if macd_val > macd_sig:
                signals.append(("MACD Bullish", "Bullish", "🟢"))
            else:
                signals.append(("MACD Bearish", "Bearish", "🔴"))

        if ema20 and ema50:
            if ema20 > ema50:
                signals.append(("EMA 20 > 50", "Bullish", "🟢"))
            else:
                signals.append(("EMA 20 < 50", "Bearish", "🔴"))

        if ema200 and price:
            if price > ema200:
                signals.append(("Above 200 EMA", "Bullish", "🟢"))
            else:
                signals.append(("Below 200 EMA", "Bearish", "🔴"))

        adx_val = latest.get("adx")
        if adx_val and adx_val > 25:
            signals.append(("Strong Trend (ADX>25)", "Active", "🟡"))

        if vol_avg and vol_avg > 0 and vol / vol_avg > 2:
            signals.append(("Volume Surge (>2x)", "Alert", "🟡"))

        if signals:
            for name, direction, emoji in signals:
                st.markdown(f"{emoji} **{name}** - {direction}")
        else:
            st.info("No significant signals detected at current levels.")

    else:
        st.error(f"Could not fetch data for {symbol}. Check the symbol and try again.")

import os
from typing import Optional
import requests
import pandas as pd
import streamlit as st


def _ticker_history(ticker: str, period: str = "5d"):
    import yfinance as yf
    return yf.Ticker(ticker)


def _last_two_closes(symbol: str):
    """(last, previous) daily closes, or (None, None) on any failure — never raises."""
    try:
        import yfinance as yf
        h = yf.Ticker(symbol).history(period="5d", auto_adjust=False, timeout=8)
        if h is None or h.empty:
            return None, None
        c = h["Close"].dropna()
        return (float(c.iloc[-1]), float(c.iloc[-2]) if len(c) >= 2 else None) if len(c) else (None, None)
    except Exception:
        return None, None


@st.cache_data(ttl=60, show_spinner=False)
def market_snapshot(ticker: str = "SM"):
    """Quote + SPX/VIX/10Y.  The four Yahoo calls run in parallel (was sequential) and a failed
    symbol yields None instead of crashing the page.  Cached 60 s (was 5 s)."""
    from concurrent.futures import ThreadPoolExecutor
    ticker = ticker or "SM"
    symbols = [ticker, "^GSPC", "^VIX", "^TNX"]
    with ThreadPoolExecutor(max_workers=4) as ex:
        got = list(ex.map(_last_two_closes, symbols))
    (spot_, previous), (spx, _), (vix, _), (tnx, _) = got
    source = "Yahoo Finance"
    if spot_ is None:   # Yahoo failed or rate-limited: ask the other configured platforms (freshest wins)
        try:
            from api import providers
            q, _ = providers.best_quote(ticker, "Auto")
            if q:
                spot_, previous, source = q["price"], q["prev"], q["source"]
        except Exception:
            pass
    if vix is None or tnx is None or spx is None:   # macro fallback via FRED when a key is configured
        try:
            from api import providers
            if providers.get_key("FRED_API_KEY"):
                spx = spx if spx is not None else float(providers.fred_series("S&P 500").iloc[-1])
                vix = vix if vix is not None else float(providers.fred_series("VIX").iloc[-1])
                tnx = tnx if tnx is not None else float(providers.fred_series("US 10Y yield").iloc[-1])
        except Exception:
            pass
    change_pct = ((spot_ / previous) - 1.0) * 100 if spot_ is not None and previous else None
    return {
        "source": source,
        "ticker": ticker,
        "spot": spot_,
        "previous": previous,
        "change_pct": change_pct,
        "spx": spx,
        "vix": vix,
        "tnx": tnx,
        "timestamp": pd.Timestamp.now(tz="UTC").isoformat(),
    }


@st.cache_data(ttl=60, show_spinner=False)
def spot(ticker: str = "SM"):
    try:
        value = market_snapshot(ticker).get("spot")
        return float(value) if value is not None else 232.90
    except Exception:
        return 232.90


def safe_spot(ticker: str = "SM"):
    try:
        return spot(ticker)
    except Exception:
        return 232.90


@st.cache_data(ttl=300)
def expiries(tk="SM"):
    import yfinance as yf
    return list(yf.Ticker(tk).options)


@st.cache_data(ttl=300)
def chain(expiry, tk="SM"):
    import yfinance as yf
    c = yf.Ticker(tk).option_chain(expiry)
    d = pd.concat([c.calls.assign(Type="C"), c.puts.assign(Type="P")])
    d["Price"] = (d["bid"] + d["ask"])/2
    return d[(d["bid"] > 0) & (d["ask"] > 0)][["strike", "Price", "Type", "impliedVolatility"]].rename(columns={"strike": "Strike"})


@st.cache_data(ttl=3600)
def risk_free(default=0.015):
    key = os.environ.get("FRED_API_KEY")
    if not key:
        try:
            key = st.secrets["FRED_API_KEY"]
        except Exception:
            key = None
    try:
        if key:
            j = requests.get("https://api.stlouisfed.org/fred/series/observations", timeout=8,
                            params={"series_id": "DGS3MO", "api_key": key, "file_type": "json",
                                    "sort_order": "desc", "limit": 5}).json()
            for observation in j["observations"]:
                if observation["value"] != ".":
                    return float(observation["value"])/100
    except Exception:
        pass
    return default


@st.cache_data(ttl=300)
def market_context():
    import yfinance as yf
    out = {}
    for name, symbol in {"SPX": "^GSPC", "VIX": "^VIX", "TNX": "^TNX"}.items():
        try:
            history = yf.Ticker(symbol).history(period="5d")
            out[name] = float(history["Close"].iloc[-1]) if not history.empty else None
        except Exception:
            out[name] = None
    return out


@st.cache_data(ttl=600)
def news(tk="SM", n=5):
    import yfinance as yf
    out = []
    for item in (yf.Ticker(tk).news or [])[:n]:
        content = item.get("content", item)
        out.append({"title": str(content.get("title") or "")[:200],
                    "publisher": str((content.get("provider") or {}).get("displayName") or "")[:60]})
    return out


@st.cache_data(ttl=3600)
def dividend_yield(tk="SM"):
    import yfinance as yf
    try:
        value = yf.Ticker(tk).info.get("dividendYield") or 0.0
        return float(value/100 if value > 0.5 else value)
    except Exception:
        return 0.0

"""Multi-provider market data: Yahoo Finance, Polygon, FMP, Alpha Vantage (equities),
OilPriceAPI, EIA, FRED (energy / macro).

* API keys are read from Streamlit secrets or environment variables (never hard-coded, never logged).
* Errors are scrubbed: only the provider name and an HTTP status / exception type are ever surfaced,
  because the raw ``requests`` message contains the request URL and therefore the API key.
* No Streamlit import: pure functions (cache them in the page), so they can be unit-tested.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

TIMEOUT = 10
STALE_DAYS = 4          # a quote older than this is "stale" (covers a long weekend)
EQUITY_PROVIDERS = ["Yahoo Finance", "Polygon", "FMP", "Alpha Vantage"]
KEY_NAMES = {
    "Polygon": "POLYGON_API_KEY", "FMP": "FMP_API_KEY", "Alpha Vantage": "ALPHAVANTAGE_API_KEY",
    "OilPriceAPI": "OILPRICEAPI_API_KEY", "EIA": "EIA_API_KEY", "FRED": "FRED_API_KEY",
}


class ProviderError(RuntimeError):
    """Safe-to-display provider failure (never contains URLs or keys)."""


# ------------------------------------------------------------------ keys & http
def get_key(name: str) -> str | None:
    val = None
    try:
        import streamlit as st
        val = st.secrets.get(name)
    except Exception:
        val = None
    val = val or os.environ.get(name)
    if not val:
        return None
    return str(val).strip().strip("\"'") or None


def key_status() -> dict:
    """{provider: bool}. Yahoo needs no key."""
    s = {"Yahoo Finance": True}
    s.update({p: bool(get_key(k)) for p, k in KEY_NAMES.items()})
    return s


def _get(provider: str, url: str, params=None, headers=None):
    try:
        r = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise ProviderError(f"{provider}: network error ({type(exc).__name__})") from None
    if r.status_code in (401, 403):
        raise ProviderError(f"{provider}: key rejected or plan does not include this data (HTTP {r.status_code})")
    if r.status_code == 429:
        raise ProviderError(f"{provider}: rate limit reached (HTTP 429), try again later")
    if r.status_code >= 400:
        raise ProviderError(f"{provider}: HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError:
        raise ProviderError(f"{provider}: unreadable response") from None


def _need_key(provider: str) -> str:
    k = get_key(KEY_NAMES[provider])
    if not k:
        raise ProviderError(f"{provider}: no API key configured ({KEY_NAMES[provider]})")
    return k


def _ts(x) -> pd.Timestamp | None:
    try:
        t = pd.Timestamp(x)
        return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    except Exception:
        return None


def _quote(price, prev, asof, source) -> dict:
    price = float(price)
    prev = float(prev) if prev not in (None, 0) else None
    return dict(price=price, prev=prev, change_pct=(price / prev - 1) * 100 if prev else None,
                asof=_ts(asof), source=source)


# ------------------------------------------------------------------ equity quotes
def _yahoo_quote(sym):
    import yfinance as yf
    try:
        h = yf.Ticker(sym).history(period="5d", auto_adjust=False, timeout=8)
    except Exception as exc:
        raise ProviderError(f"Yahoo Finance: {type(exc).__name__}") from None
    c = h["Close"].dropna() if h is not None and not h.empty else pd.Series(dtype=float)
    if c.empty:
        raise ProviderError("Yahoo Finance: no data for this symbol")
    asof, price = c.index[-1], c.iloc[-1]
    try:   # fresher intraday print when available
        i = yf.Ticker(sym).history(period="1d", interval="5m", auto_adjust=False, timeout=8)["Close"].dropna()
        if len(i):
            asof, price = i.index[-1], i.iloc[-1]
    except Exception:
        pass
    return _quote(price, c.iloc[-2] if len(c) >= 2 else None, asof, "Yahoo Finance")


def _polygon_quote(sym):
    if sym.startswith("^") or "." in sym:
        raise ProviderError("Polygon: US-listed tickers only")
    key = _need_key("Polygon")
    end = pd.Timestamp.utcnow().date(); start = end - pd.Timedelta(days=12)
    j = _get("Polygon", f"https://api.polygon.io/v2/aggs/ticker/{sym}/range/1/day/{start}/{end}",
             params=dict(adjusted="true", sort="asc", limit=50, apiKey=key))
    res = j.get("results") or []
    if not res:
        raise ProviderError("Polygon: no data for this symbol")
    last = res[-1]
    return _quote(last["c"], res[-2]["c"] if len(res) > 1 else None, pd.Timestamp(last["t"], unit="ms"), "Polygon")


def _fmp_quote(sym):
    key = _need_key("FMP")
    rows = None
    for url, params in (("https://financialmodelingprep.com/stable/quote", dict(symbol=sym, apikey=key)),
                        (f"https://financialmodelingprep.com/api/v3/quote/{sym}", dict(apikey=key))):
        try:
            j = _get("FMP", url, params=params)
            rows = j if isinstance(j, list) and j else None
            if rows:
                break
        except ProviderError:
            continue
    if not rows:
        raise ProviderError("FMP: no data for this symbol (or plan does not cover it)")
    r = rows[0]
    prev = r.get("previousClose")
    if prev is None and r.get("change") is not None:
        prev = float(r["price"]) - float(r["change"])
    ts = r.get("timestamp")
    return _quote(r["price"], prev, pd.Timestamp(ts, unit="s") if ts else pd.Timestamp.utcnow(), "FMP")


def _av_symbol(sym):
    return sym[:-3] + ".BSE" if sym.endswith(".NS") else sym      # Alpha Vantage lists Indian stocks as .BSE


def _av_check(j):
    if "Note" in j or "Information" in j:
        raise ProviderError("Alpha Vantage: rate limit or plan limit reached")
    if "Error Message" in j:
        raise ProviderError("Alpha Vantage: unknown symbol")


def _av_quote(sym):
    if sym.startswith("^"):
        raise ProviderError("Alpha Vantage: index symbols not supported")
    key = _need_key("Alpha Vantage")
    j = _get("Alpha Vantage", "https://www.alphavantage.co/query",
             params=dict(function="GLOBAL_QUOTE", symbol=_av_symbol(sym), apikey=key))
    _av_check(j)
    g = j.get("Global Quote") or {}
    if not g.get("05. price"):
        raise ProviderError("Alpha Vantage: no data for this symbol")
    return _quote(g["05. price"], g.get("08. previous close"), g.get("07. latest trading day"), "Alpha Vantage")


_QUOTE_FN = {"Yahoo Finance": _yahoo_quote, "Polygon": _polygon_quote, "FMP": _fmp_quote, "Alpha Vantage": _av_quote}


def quote_from(provider: str, sym: str) -> dict:
    return _QUOTE_FN[provider](sym)


def is_stale(q: dict) -> bool:
    return q.get("asof") is None or (pd.Timestamp.now(tz="UTC") - q["asof"]) > pd.Timedelta(days=STALE_DAYS)


def best_quote(sym: str, provider: str = "Auto") -> tuple[dict | None, list[dict]]:
    """(chosen quote, per-provider log).

    provider = a single platform, or "Auto": Yahoo first; if Yahoo fails or is stale, every other
    platform with a key is queried in parallel and the most recently updated quote wins.
    """
    log = []

    def run(p):
        try:
            q = quote_from(p, sym)
            return dict(provider=p, ok=True, quote=q, error=None)
        except ProviderError as e:
            return dict(provider=p, ok=False, quote=None, error=str(e))
        except Exception as e:
            return dict(provider=p, ok=False, quote=None, error=f"{p}: {type(e).__name__}")

    if provider != "Auto":
        r = run(provider); return (r["quote"], [r])
    first = run("Yahoo Finance"); log.append(first)
    if first["ok"] and not is_stale(first["quote"]):
        return first["quote"], log
    others = [p for p in EQUITY_PROVIDERS[1:] if get_key(KEY_NAMES[p])]
    with ThreadPoolExecutor(max_workers=max(1, len(others))) as ex:
        log += list(ex.map(run, others))
    good = [r["quote"] for r in log if r["ok"]]
    if not good:
        return None, log
    best = max(good, key=lambda q: q["asof"] if q["asof"] is not None else pd.Timestamp.min.tz_localize("UTC"))
    return best, log


def compare_quotes(sym: str) -> list[dict]:
    """Query every configured platform in parallel (for the side-by-side comparison table)."""
    provs = [p for p in EQUITY_PROVIDERS if p == "Yahoo Finance" or get_key(KEY_NAMES[p])]

    def run(p):
        try:
            return dict(provider=p, quote=quote_from(p, sym), error=None)
        except ProviderError as e:
            return dict(provider=p, quote=None, error=str(e))
        except Exception as e:
            return dict(provider=p, quote=None, error=f"{p}: {type(e).__name__}")
    with ThreadPoolExecutor(max_workers=len(provs)) as ex:
        return list(ex.map(run, provs))


# ------------------------------------------------------------------ equity history
def _yahoo_history(sym, start, end):
    import yfinance as yf
    try:
        h = yf.Ticker(sym).history(start=start, end=end, auto_adjust=True, timeout=15)
    except Exception as exc:
        raise ProviderError(f"Yahoo Finance: {type(exc).__name__}") from None
    if h is None or h.empty:
        return pd.Series(dtype=float)
    s = h["Close"].dropna().astype(float)
    s.index = pd.to_datetime(s.index).tz_localize(None)
    return s


def _polygon_history(sym, start, end):
    if sym.startswith("^") or "." in sym:
        raise ProviderError("Polygon: US-listed tickers only")
    key = _need_key("Polygon")
    j = _get("Polygon", f"https://api.polygon.io/v2/aggs/ticker/{sym}/range/1/day/{pd.Timestamp(start).date()}/{pd.Timestamp(end).date()}",
             params=dict(adjusted="true", sort="asc", limit=50000, apiKey=key))
    res = j.get("results") or []
    return pd.Series([r["c"] for r in res], index=pd.to_datetime([r["t"] for r in res], unit="ms").normalize(), dtype=float)


def _fmp_history(sym, start, end):
    key = _need_key("FMP")
    j = _get("FMP", "https://financialmodelingprep.com/stable/historical-price-eod/full",
             params=dict(symbol=sym, **{"from": str(pd.Timestamp(start).date()), "to": str(pd.Timestamp(end).date())}, apikey=key))
    rows = j if isinstance(j, list) else (j.get("historical") or [])
    if not rows:
        return pd.Series(dtype=float)
    df = pd.DataFrame(rows)
    col = "close" if "close" in df else "price"
    s = pd.Series(df[col].astype(float).values, index=pd.to_datetime(df["date"]))
    return s.sort_index()


def _av_history(sym, start, end):
    if sym.startswith("^"):
        raise ProviderError("Alpha Vantage: index symbols not supported")
    key = _need_key("Alpha Vantage")
    j = _get("Alpha Vantage", "https://www.alphavantage.co/query",
             params=dict(function="TIME_SERIES_DAILY", symbol=_av_symbol(sym), outputsize="compact", apikey=key))
    _av_check(j)
    ts = j.get("Time Series (Daily)")
    if not ts:
        return pd.Series(dtype=float)
    s = pd.Series({pd.Timestamp(d): float(v["4. close"]) for d, v in ts.items()}).sort_index()
    return s[(s.index >= pd.Timestamp(start)) & (s.index <= pd.Timestamp(end))]      # compact = last ~100 sessions


_HIST_FN = {"Yahoo Finance": _yahoo_history, "Polygon": _polygon_history, "FMP": _fmp_history, "Alpha Vantage": _av_history}


def history(sym: str, start, end, provider: str = "Auto") -> tuple[pd.Series, str, list[str]]:
    """(daily closes, source used, notes).  Auto: Yahoo, then the other keyed platforms if Yahoo is empty/stale."""
    notes: list[str] = []
    order = EQUITY_PROVIDERS if provider == "Auto" else [provider]
    best, best_src = pd.Series(dtype=float), ""
    for p in order:
        if p != "Yahoo Finance" and not get_key(KEY_NAMES[p]):
            if provider != "Auto":
                notes.append(f"{p}: no API key configured ({KEY_NAMES[p]})")
            continue
        try:
            s = _HIST_FN[p](sym, start, end)
        except ProviderError as e:
            notes.append(str(e)); continue
        except Exception as e:
            notes.append(f"{p}: {type(e).__name__}"); continue
        if s.empty:
            notes.append(f"{p}: no rows returned"); continue
        if best.empty or s.index[-1] > best.index[-1]:
            best, best_src = s, p
        fresh = (pd.Timestamp.now() - s.index[-1]) <= pd.Timedelta(days=STALE_DAYS + 3)
        if provider == "Auto" and fresh:
            break
    return best, best_src, notes


# ------------------------------------------------------------------ energy & macro
OIL_CODES = {"WTI crude": "WTI_USD", "Brent crude": "BRENT_CRUDE_USD", "Henry Hub gas": "NATURAL_GAS_USD"}
EIA_SERIES = {"WTI crude": ("petroleum/pri/spt", "RWTC", "USD/bbl"), "Brent crude": ("petroleum/pri/spt", "RBRTE", "USD/bbl"),
              "Henry Hub gas": ("natural-gas/pri/fut", "RNGWHHD", "USD/MMBtu")}
FRED_SERIES = {"US 10Y yield": ("DGS10", "%"), "US 3M T-bill": ("DGS3MO", "%"), "US 2Y yield": ("DGS2", "%"),
               "VIX": ("VIXCLS", "index"), "S&P 500": ("SP500", "index"), "WTI crude (FRED)": ("DCOILWTICO", "USD/bbl"),
               "Brent crude (FRED)": ("DCOILBRENTEU", "USD/bbl"), "Henry Hub gas (FRED)": ("DHHNGSP", "USD/MMBtu"),
               "USD/INR": ("DEXINUS", "INR")}


def oilprice_latest(name: str) -> dict:
    key = _need_key("OilPriceAPI")
    j = _get("OilPriceAPI", "https://api.oilpriceapi.com/v1/prices/latest", params=dict(by_code=OIL_CODES[name]),
             headers={"Authorization": f"Token {key}", "Content-Type": "application/json"})
    d = j.get("data") or {}
    if d.get("price") is None:
        raise ProviderError("OilPriceAPI: no price returned")
    return dict(name=name, value=float(d["price"]), unit=d.get("currency", "USD") + "/unit", asof=_ts(d.get("created_at")), source="OilPriceAPI")


def eia_series(name: str, length: int = 5) -> pd.Series:
    route, series, _ = EIA_SERIES[name]
    key = _need_key("EIA")
    j = _get("EIA", f"https://api.eia.gov/v2/{route}/data/",
             params={"api_key": key, "frequency": "daily", "data[0]": "value", "facets[series][]": series,
                     "sort[0][column]": "period", "sort[0][direction]": "desc", "length": length})
    rows = (j.get("response") or {}).get("data") or []
    s = pd.Series({pd.Timestamp(r["period"]): float(r["value"]) for r in rows if r.get("value") not in (None, "")})
    if s.empty:
        raise ProviderError("EIA: no data returned")
    return s.sort_index()


def fred_series(name: str, limit: int = 5) -> pd.Series:
    sid, _ = FRED_SERIES[name]
    key = _need_key("FRED")
    j = _get("FRED", "https://api.stlouisfed.org/fred/series/observations",
             params=dict(series_id=sid, api_key=key, file_type="json", sort_order="desc", limit=limit))
    s = pd.Series({pd.Timestamp(o["date"]): float(o["value"]) for o in j.get("observations", []) if o.get("value") not in (".", None, "")})
    if s.empty:
        raise ProviderError("FRED: no data returned")
    return s.sort_index()


def energy_macro_table() -> list[dict]:
    """One row per (series, platform) with latest value and as-of date; failures become a row with an error."""
    jobs = []
    for n in OIL_CODES:
        jobs.append((n, "OilPriceAPI", lambda n=n: oilprice_latest(n)))
    for n, (_, _, unit) in EIA_SERIES.items():
        jobs.append((n, "EIA", lambda n=n, unit=unit: _series_row(n, "EIA", unit, eia_series(n))))
    for n, (_, unit) in FRED_SERIES.items():
        jobs.append((n, "FRED", lambda n=n, unit=unit: _series_row(n, "FRED", unit, fred_series(n))))

    def run(job):
        name, src, fn = job
        try:
            return dict(fn(), error=None)
        except ProviderError as e:
            return dict(name=name, value=None, unit="", asof=None, source=src, error=str(e))
        except Exception as e:
            return dict(name=name, value=None, unit="", asof=None, source=src, error=f"{src}: {type(e).__name__}")
    with ThreadPoolExecutor(max_workers=8) as ex:
        return list(ex.map(run, jobs))


def _series_row(name, src, unit, s):
    return dict(name=name, value=float(s.iloc[-1]), unit=unit, asof=_ts(s.index[-1]), source=src)

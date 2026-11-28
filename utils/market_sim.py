"""Market history, Heston moment estimation, path simulation and result statistics.

No Streamlit import: everything here is a pure function so it can be unit-tested; the page
adds caching and widgets.  The Heston parameters are *moment-based estimates* from the
selected price history (a transparent, fast alternative to a full option-chain calibration).
"""
import numpy as np
import pandas as pd

TD = 252  # trading days per year
BOUNDS = [(1e-3, 1.0), (1e-2, 8.0), (1e-3, 1.0), (1e-2, 2.0), (-0.99, 0.99)]


# ------------------------------------------------------------------ data
def fetch_history(ticker: str, start, end) -> pd.Series:
    import yfinance as yf
    h = yf.Ticker(ticker).history(start=start, end=end, auto_adjust=True)
    if h is None or h.empty:
        return pd.Series(dtype=float)
    s = h["Close"].dropna().astype(float)
    s.index = pd.to_datetime(s.index).tz_localize(None)
    return s


def fetch_intraday(ticker: str) -> pd.Series:
    import yfinance as yf
    for period, interval in (("1d", "5m"), ("5d", "15m")):
        h = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False)
        if h is not None and not h.empty:
            s = h["Close"].dropna().astype(float)
            s.index = pd.to_datetime(s.index)
            return s
    return pd.Series(dtype=float)


# ------------------------------------------------------------------ estimation
def estimate_heston(prices: pd.Series) -> dict:
    """Moment-based Heston estimates (v0, kappa, theta, sigma, rho) from daily closes.

    v0: EWMA(0.94) variance today.  theta: window variance.  kappa/sigma/rho: from the
    5-day-sampled 21-day realised-variance series (AR(1) slope, residual vol, return/variance
    correlation).  With < 126 returns, kappa/sigma/rho fall back to documented defaults.
    """
    r = np.log(prices / prices.shift(1)).dropna()
    n = len(r)
    if n < 10:
        raise ValueError("Need at least 10 daily returns.")
    ann = r.var(ddof=1) * TD
    ew = r.pow(2).ewm(alpha=0.06, adjust=False).mean().iloc[-1] * TD
    notes, kappa, sigma, rho = [], 2.0, 0.5, -0.5
    if n >= 126:
        rv = (r.pow(2).rolling(21).mean() * TD).dropna()
        idx = np.arange(len(rv) - 1, -1, -5)[::-1]            # every 5th observation, ending today
        s = rv.iloc[idx]
        x, y = s.values[:-1], s.values[1:]
        dt = 5 / TD
        if len(x) >= 12 and x.std() > 0:
            b = np.cov(x, y)[0, 1] / np.var(x, ddof=1)
            a = y.mean() - b * x.mean()
            if 0 < b < 1:
                kappa = float(-np.log(b) / dt)
            res = y - (a + b * x)
            sigma = float(res.std(ddof=1) / np.sqrt(max(x.mean(), 1e-6) * dt))
            r5 = r.rolling(5).sum().reindex(rv.index).iloc[idx].values[1:]
            dv = y - x
            if np.std(r5) > 0 and np.std(dv) > 0:
                rho = float(np.corrcoef(r5, dv)[0, 1])
        else:
            notes.append("Too few variance observations: kappa, sigma, rho set to defaults.")
    else:
        notes.append("Fewer than 126 daily returns: kappa=2, sigma=0.5, rho=-0.5 are defaults, not estimates. "
                     "Choose a range of 1 year or more for estimated values.")
    raw = [ew, kappa, ann, sigma, rho]
    p = [float(np.clip(v, lo, hi)) for v, (lo, hi) in zip(raw, BOUNDS)]
    return dict(params=p, n_returns=int(n), realised_vol=float(np.sqrt(ann)), current_vol=float(np.sqrt(ew)),
                mu=float(r.mean() * TD), notes=notes, feller=float(2 * p[1] * p[2] - p[3] ** 2))


# ------------------------------------------------------------------ simulation
def simulate_paths(S0, p, days, n_paths, drift, seed=7):
    """Full-truncation Euler Heston paths, daily steps, antithetic.  drift = annual drift of the price."""
    v0, kappa, theta, sigma, rho = p
    rng = np.random.default_rng(seed)
    dt = 1 / TD
    n = n_paths // 2
    Z = rng.standard_normal((days, n)); Z1 = rng.standard_normal((days, n))
    Z = np.concatenate([Z, -Z], axis=1); Z1 = np.concatenate([Z1, -Z1], axis=1)
    V = np.full(2 * n, v0); lnS = np.full(2 * n, np.log(S0))
    out = np.empty((days + 1, 2 * n)); out[0] = S0
    for t in range(days):
        vp = np.maximum(V, 0)
        z2 = rho * Z[t] + np.sqrt(1 - rho ** 2) * Z1[t]
        lnS = lnS + (drift - 0.5 * vp) * dt + np.sqrt(vp * dt) * z2
        V = V + kappa * (theta - vp) * dt + sigma * np.sqrt(vp * dt) * Z[t]
        out[t + 1] = np.exp(lnS)
    return out


def path_stats(paths: np.ndarray, S0: float) -> dict:
    ST = paths[-1]
    ret = ST / S0 - 1
    q = np.percentile(ST, [5, 25, 50, 75, 95])
    var95 = -np.percentile(ret, 5)
    tail = ret[ret <= np.percentile(ret, 5)]
    maxdd = (1 - paths / np.maximum.accumulate(paths, axis=0)).max(axis=0)
    return dict(
        mean_price=float(ST.mean()), p5=float(q[0]), p25=float(q[1]), median=float(q[2]), p75=float(q[3]), p95=float(q[4]),
        exp_return=float(ret.mean()), prob_loss=float((ret < 0).mean()), prob_up10=float((ret > .10).mean()),
        prob_down10=float((ret < -.10).mean()), var95=float(var95), es95=float(-tail.mean()) if len(tail) else float("nan"),
        median_maxdd=float(np.median(maxdd)), p95_maxdd=float(np.percentile(maxdd, 95)),
    )

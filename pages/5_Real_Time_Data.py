import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.ui import *
from utils.theme import badge, callout, empty_state, page_header

setup("Market Data", "📡")

st.markdown(
    page_header(
        "Market data",
        "Live snapshot, listed option chain and headlines for SM Energy. Data are delayed, cached and "
        "degrade gracefully: if the provider is unavailable the page says so instead of inventing numbers.",
        kicker="Overview",
        meta=[badge("Yahoo · Polygon · FMP · Alpha Vantage", "info"), badge("OilPriceAPI · EIA · FRED", "info"), badge("Indicative only", "warn")],
    ),
    unsafe_allow_html=True,
)

from api import providers as prov

SOURCES = ["Auto (Yahoo first, then freshest)", "Yahoo Finance", "Polygon", "FMP", "Alpha Vantage"]
KEYS = prov.key_status()

c = st.columns([1, 1, 1.6, 1])
ticker = c[0].text_input("Ticker", value="SM", max_chars=12, key="rt_ticker").strip().upper() or "SM"
refresh = c[1].number_input("Refresh (s)", min_value=30, max_value=3600, value=60, step=30, key="rt_refresh")
source_pick = c[2].selectbox("Data source", SOURCES, key="rt_source",
                             format_func=lambda s: s if s.startswith(("Auto", "Yahoo")) or KEYS.get(s) else f"{s} (no key configured)",
                             help="Auto asks Yahoo first; if Yahoo is empty or stale it queries every other configured platform and uses the most recently updated quote.")
auto = c[3].toggle("Auto-refresh", value=False, key="rt_live", help="Off by default to avoid hammering free data providers.")
provider = "Auto" if source_pick.startswith("Auto") else source_pick


@st.cache_data(ttl=60, show_spinner=False)
def cached_quote(sym, provider_):
    q, log = prov.best_quote(sym, provider_)
    return q, [dict(provider=r["provider"], ok=r["ok"], error=r["error"]) for r in log]


@st.cache_data(ttl=120, show_spinner=False)
def cached_compare(sym):
    return prov.compare_quotes(sym)


@st.cache_data(ttl=300, show_spinner=False)
def cached_energy():
    return prov.energy_macro_table()


@st.cache_data(ttl=900, show_spinner=False)
def cached_series(name, source_):
    n = 260
    return prov.fred_series(name, n) if source_ == "FRED" else prov.eia_series(name, n)


@st.fragment(run_every=refresh if auto else None)
def dashboard(sym: str):
    with guard("Market snapshot"):
        snap = ld.market_snapshot(sym)
        q, log = cached_quote(sym, provider)
        if q is None:
            st.markdown(empty_state("No quote returned",
                                    f"No platform returned a price for {sym}.",
                                    "Check the ticker (NSE needs .NS), pick another source, or use the assignment dataset."),
                        unsafe_allow_html=True)
            for r in log:
                if r["error"]:
                    st.caption(f"• {r['error']}")
            return
        snap = dict(snap or {}, spot=q["price"], change_pct=q["change_pct"], source=q["source"],
                    timestamp=(q["asof"] or pd.Timestamp.now(tz="UTC")).isoformat())
        st.markdown(
            kpi_row([
                (f"{sym} last", money(snap["spot"], 2), describe_change(snap["change_pct"]) if snap["change_pct"] is not None else "session change", "accent"),
                ("S&P 500", num(snap.get("spx"), 2) if snap.get("spx") else DASH, "Benchmark", ""),
                ("VIX", num(snap.get("vix"), 2) if snap.get("vix") else DASH, "30-day implied vol", ""),
                ("US 10Y", num(snap.get("tnx"), 2) if snap.get("tnx") else DASH, "Yield index", ""),
            ]),
            unsafe_allow_html=True,
        )
        stale = prov.is_stale(q)
        footnote(f"Quote as of {str(snap['timestamp'])[:19].replace('T', ' ')} UTC · source {q['source']}"
                 f"{' · selected automatically (freshest available)' if provider == 'Auto' and q['source'] != 'Yahoo Finance' else ''}. "
                 "Delayed where applicable; not a tradable quote.")
        if stale:
            st.markdown(callout("This quote is older than 4 days. Markets may be closed, or the platform may lag; try another source.", "warn"),
                        unsafe_allow_html=True)
        ss["home_live"] = snap

    with st.expander("Compare every configured platform for this ticker"):
        if st.button("Fetch from all platforms", key="rt_cmp"):
            ss["rt_cmp_rows"] = cached_compare(sym)
        rows = ss.get("rt_cmp_rows")
        if rows:
            st.dataframe(pd.DataFrame([{
                "Platform": r["provider"],
                "Price": r["quote"]["price"] if r["quote"] else None,
                "Change %": r["quote"]["change_pct"] if r["quote"] else None,
                "As of (UTC)": str(r["quote"]["asof"])[:19] if r["quote"] and r["quote"]["asof"] is not None else "",
                "Status": "OK" if r["quote"] else r["error"],
            } for r in rows]), hide_index=True, width="stretch")
        footnote("Free plans differ: Polygon is US end-of-day, Alpha Vantage is rate-limited, FMP coverage depends on the plan. "
                 "Differences between platforms are normal timing and data-vendor differences.")

    st.markdown("## Option chain")
    footnote("Option chains and headlines come from Yahoo Finance only; the other platforms supply quotes and price history.")
    with guard("Option chain"):
        exps = ld.expiries(sym)
        if not exps:
            st.markdown(empty_state("No listed expiries", f"The provider returned no option expiries for {sym}.",
                                    "Illiquid or non-optionable tickers behave this way."), unsafe_allow_html=True)
        else:
            expiry = st.selectbox("Expiry", exps, key="rt_exp")
            chain = ld.chain(expiry, sym)
            if chain is None or chain.empty:
                st.markdown(empty_state("Empty chain", "No two-sided quotes at that expiry.",
                                        "Try another expiry or a more liquid ticker."), unsafe_allow_html=True)
            else:
                cc = st.columns(2)
                cc[0].metric("Contracts", f"{len(chain):,}")
                cc[1].metric("Strikes", f"{chain['Strike'].nunique()}")
                st.dataframe(chain.sort_values(["Type", "Strike"]).round(4), hide_index=True, width="stretch",
                             column_config={"impliedVolatility": st.column_config.NumberColumn("IV", format="%.1f%%")})
                st.download_button("⬇ CSV", chain.to_csv(index=False).encode(), f"{sym}_{expiry}_chain.csv",
                                   "text/csv", key="rt_dl")

    st.markdown("## Headlines")
    with guard("Headlines"):
        items = ld.news(sym)
        if not items:
            st.markdown(empty_state("No headlines", "The news feed returned nothing for this ticker."), unsafe_allow_html=True)
        else:
            for n in items:
                st.markdown(f"- **{esc(n['title'])}** — <span class='gsq-cap'>{esc(n['publisher'])}</span>",
                            unsafe_allow_html=True)
            footnote("Headlines are untrusted third-party text and are never executed or interpreted as instructions.")


dashboard(ticker)

st.markdown("## Energy and macro (OilPriceAPI · EIA · FRED)")
with guard("Energy and macro data"):
    cfgd = [n for n in ("OilPriceAPI", "EIA", "FRED") if KEYS.get(n)]
    if not cfgd:
        st.markdown(callout("Add <code>OILPRICEAPI_API_KEY</code>, <code>EIA_API_KEY</code> or <code>FRED_API_KEY</code> to the app secrets to see oil, gas and rates here.", "info"), unsafe_allow_html=True)
    else:
        if st.button("🔄 Refresh energy & macro", key="rt_en_refresh"):
            cached_energy.clear(); cached_series.clear()
        rows = [r for r in cached_energy() if KEYS.get(r["source"])]
        df = pd.DataFrame([{"Series": r["name"], "Platform": r["source"],
                            "Latest": r["value"], "Unit": r["unit"],
                            "As of (UTC)": str(r["asof"])[:19] if r["asof"] is not None else "",
                            "Status": "OK" if r["error"] is None else r["error"]} for r in rows])
        st.dataframe(df, hide_index=True, width="stretch",
                     column_config={"Latest": st.column_config.NumberColumn(format="%.3f")})
        footnote("Same commodity on several platforms: pick the row with the latest 'As of'. EIA and FRED are daily "
                 "end-of-day series with a publication lag; OilPriceAPI is a near-real-time spot feed.")
        charts = [(n, "FRED") for n in prov.FRED_SERIES] if KEYS.get("FRED") else []
        charts += [(n, "EIA") for n in prov.EIA_SERIES] if KEYS.get("EIA") else []
        if charts:
            pick = st.selectbox("Chart a series", charts, format_func=lambda t: f"{t[0]} · {t[1]}", key="rt_series")
            try:
                s_ = cached_series(*pick)
                fig = go.Figure(go.Scatter(x=s_.index, y=s_.values, mode="lines", line=dict(color=ACCENT, width=2)))
                fig.update_layout(title=f"{pick[0]} ({pick[1]}, last {len(s_)} observations)", height=320)
                chart(fig)
            except Exception as exc:
                st.caption(str(exc) if isinstance(exc, prov.ProviderError) else f"Series unavailable ({type(exc).__name__})")

st.divider()
st.markdown(
    callout("Yahoo Finance rate-limits anonymous callers. If the page shows a fallback state, wait a minute and "
            "retry, or rely on the supplied assignment data — no graded result depends on this page.", "info"),
    unsafe_allow_html=True,
)
ai_panel("Market Data", {"live": ss.get("home_live")}, [
    "Interpret this market snapshot for an equity derivatives desk",
    "How should an investor read VIX at this level?",
    "What risks affect the SM option model today?",
])

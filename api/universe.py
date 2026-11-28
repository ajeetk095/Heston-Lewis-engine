"""Asset universes: S&P 500 (US-listed) and Nifty 500 (India-listed, NSE).

Lists are downloaded at runtime (so they stay current) and fall back to a small bundled
set of large caps if the download fails.  Pure functions, no Streamlit import, so they are
easy to test; the page wraps them in ``st.cache_data``.
"""
from io import StringIO

import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0 (compatible; HestonLewisEngine/1.0)"}
SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
NIFTY500_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"

COUNTRIES = {
    "United States": dict(code="US", index="S&P 500", currency="$", benchmark="^GSPC", bench_name="S&P 500",
                          vol="^VIX", vol_name="VIX", default_rate=0.04, default="AAPL"),
    "India": dict(code="IN", index="Nifty 500 (NSE)", currency="₹", benchmark="^NSEI", bench_name="Nifty 50",
                  vol="^INDIAVIX", vol_name="India VIX", default_rate=0.065, default="RELIANCE.NS"),
}

_US_FALLBACK = (
    "AAPL Apple|MSFT Microsoft|NVDA NVIDIA|AMZN Amazon|GOOGL Alphabet|META Meta Platforms|TSLA Tesla|"
    "BRK-B Berkshire Hathaway|JPM JPMorgan Chase|V Visa|UNH UnitedHealth|XOM Exxon Mobil|JNJ Johnson & Johnson|"
    "WMT Walmart|MA Mastercard|PG Procter & Gamble|HD Home Depot|LLY Eli Lilly|AVGO Broadcom|COST Costco|"
    "ABBV AbbVie|MRK Merck|CVX Chevron|KO Coca-Cola|PEP PepsiCo|ORCL Oracle|BAC Bank of America|ADBE Adobe|"
    "CRM Salesforce|NFLX Netflix|AMD AMD|CSCO Cisco|TMO Thermo Fisher|MCD McDonald's|ACN Accenture|DIS Disney|"
    "INTC Intel|QCOM Qualcomm|T AT&T|VZ Verizon|COP ConocoPhillips|EOG EOG Resources|OXY Occidental|"
    "SM SM Energy"
)
_IN_FALLBACK = (
    "RELIANCE Reliance Industries|TCS Tata Consultancy Services|HDFCBANK HDFC Bank|ICICIBANK ICICI Bank|"
    "INFY Infosys|BHARTIARTL Bharti Airtel|SBIN State Bank of India|LT Larsen & Toubro|ITC ITC|"
    "HINDUNILVR Hindustan Unilever|KOTAKBANK Kotak Mahindra Bank|AXISBANK Axis Bank|BAJFINANCE Bajaj Finance|"
    "MARUTI Maruti Suzuki|SUNPHARMA Sun Pharma|ASIANPAINT Asian Paints|TITAN Titan Company|NTPC NTPC|"
    "ONGC ONGC|POWERGRID Power Grid|ULTRACEMCO UltraTech Cement|WIPRO Wipro|HCLTECH HCL Technologies|"
    "TATAMOTORS Tata Motors|TATASTEEL Tata Steel|ADANIENT Adani Enterprises|ADANIPORTS Adani Ports|"
    "COALINDIA Coal India|JSWSTEEL JSW Steel|NESTLEIND Nestle India|TECHM Tech Mahindra|BAJAJFINSV Bajaj Finserv|"
    "DRREDDY Dr Reddy's|CIPLA Cipla|EICHERMOT Eicher Motors|HEROMOTOCO Hero MotoCorp|GRASIM Grasim|BPCL BPCL"
)


def _fallback(country: str) -> pd.DataFrame:
    raw, suffix = (_US_FALLBACK, "") if country == "United States" else (_IN_FALLBACK, ".NS")
    rows = []
    for item in raw.split("|"):
        sym, name = item.split(" ", 1)
        rows.append(dict(Ticker=sym + suffix, Name=name, Sector="—"))
    return pd.DataFrame(rows)


def parse_sp500(html: str) -> pd.DataFrame:
    tbl = pd.read_html(StringIO(html), match="Symbol")[0]
    out = pd.DataFrame({
        "Ticker": tbl["Symbol"].astype(str).str.strip().str.replace(".", "-", regex=False),   # BRK.B -> BRK-B (Yahoo)
        "Name": tbl["Security"].astype(str).str.strip(),
        "Sector": tbl["GICS Sector"].astype(str).str.strip() if "GICS Sector" in tbl else "—",
    })
    return out.drop_duplicates("Ticker").reset_index(drop=True)


def parse_nifty500(text: str) -> pd.DataFrame:
    df = pd.read_csv(StringIO(text))
    df.columns = [c.strip() for c in df.columns]
    out = pd.DataFrame({
        "Ticker": df["Symbol"].astype(str).str.strip() + ".NS",
        "Name": df["Company Name"].astype(str).str.strip(),
        "Sector": df["Industry"].astype(str).str.strip() if "Industry" in df else "—",
    })
    return out.drop_duplicates("Ticker").reset_index(drop=True)


def load_universe(country: str) -> tuple[pd.DataFrame, str]:
    """Return (universe frame with Ticker/Name/Sector, status message)."""
    try:
        if country == "United States":
            r = requests.get(SP500_URL, headers=UA, timeout=15); r.raise_for_status()
            df = parse_sp500(r.text)
        else:
            r = requests.get(NIFTY500_URL, headers=UA, timeout=15); r.raise_for_status()
            df = parse_nifty500(r.text)
        if len(df) < 100:
            raise ValueError("list too short")
        return df, f"{len(df)} constituents of {COUNTRIES[country]['index']} (live list)."
    except Exception as exc:
        df = _fallback(country)
        return df, (f"Could not download the {COUNTRIES[country]['index']} list ({type(exc).__name__}); "
                    f"showing {len(df)} bundled large caps. Use the custom-ticker box for any other symbol.")

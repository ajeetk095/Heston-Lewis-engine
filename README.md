# Heston–Lewis Engine

**Stochastic-volatility option pricing, calibration and live market simulation — as an interactive Streamlit app.**

Built for MScFE 622 Group Work Project 1 (WorldQuant University). The app calibrates **Heston (1993)** and **Bates (1996)**
to SM Energy option quotes with **Lewis (2001)** and **Carr–Madan (1999)** Fourier pricing, prices an **Asian call** and a
**European put** by Monte Carlo (Andersen's QE scheme, with jumps), and calibrates **CIR (1985)** to the Euribor curve
for one-year rate scenarios.

## Features

| Area | What it does |
|---|---|
| **Pricing Workbench** | Edit model parameters or calibrate to your own quotes, then price vanilla and Asian structures |
| **Live Market Simulator** | Choose US (S&P 500) or India (Nifty 500) stocks, set the history window, simulate Heston price paths from live data, see fan charts, VaR / expected shortfall and option prices, and get AI explanations |
| **Market Data** | Delayed live quotes from Yahoo Finance |
| **Model Diagnostics** | Residuals, sensitivities, characteristic function, implied-volatility surface |
| **Assignment Tasks / Report** | Every assignment step with charts and validation; report PDF, notebook HTML, audit log |
| **AI Assistant** | OpenRouter-backed assistant that explains results (needs an API key) |

## Quick start

```bash
git clone https://github.com/ajeetk095/Heston-Lewis-engine.git
cd Heston-Lewis-engine
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py                                   # http://localhost:8501
```

### Optional: AI assistant
Add your OpenRouter key to `.streamlit/secrets.toml` (or the Streamlit Cloud *Secrets* box):
```toml
OPENROUTER_API_KEY = "sk-or-v1-..."
```

## Project layout

```
app.py                navigation entrypoint
pages/                one file per Streamlit page
utils/                Heston/Bates/CIR models, Lewis & Carr–Madan pricing, Monte Carlo, calibration, market simulation
api/                  data access (Yahoo Finance, stock universes, OpenRouter client)
reports/ notebooks/   report PDFs and the original notebook
tests/                pytest suite
```

## Notes and limitations

- Live quotes come from Yahoo Finance and are **delayed**.
- In the Live Market Simulator, Heston parameters are **moment-based estimates** from price history, not an option-chain
  calibration; ρ and σ are noisy. Results are model output, not forecasts.
- "Top 500" means the **S&P 500** and **Nifty 500 (NSE)** constituent lists.

## Disclaimer

For education and research only. Not investment advice.

## License

MIT

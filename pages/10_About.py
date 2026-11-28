import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.ui import *
from utils.theme import badge, callout, page_header

setup("About & Docs", "ℹ️")

st.markdown(
    page_header(
        "About the project",
        "Who built it, what it is for, how it is deployed and what its limits are — including the security posture "
        "and the honest disclaimer.",
        kicker="Reference",
        meta=[badge("Research use only", "warn"), badge("MIT licensed", "neutral")],
    ),
    unsafe_allow_html=True,
)

tab_about, tab_docs, tab_security, tab_contact, tab_legal = st.tabs(
    ["Documentation", "Security", "Disclaimer"]
)

# ---------------------------------------------------------------- docs
with tab_docs:
    st.markdown("### Bundled documents")
    docs = [("README.md", "Quick start, structure and rebuild commands"),
            ("USER_GUIDE.md", "Task-by-task usage guide with screenshots"),
            ("deployment.md", "Streamlit Cloud, Docker, Render, Hugging Face Spaces"),
            ("documentation/CORRECTIONS.md", "Audit log: what was wrong and how it was verified"),
            ("SECURITY.md", "Threat model, hardening and what the operator must still do"),
            ("CHANGELOG.md", "This refactor, file by file")]
    for file, desc in docs:
        p = ROOT / file
        col = st.columns([2.2, 3, 1])
        col[0].markdown(f"**{file}**")
        col[1].markdown(f"<div class='gsq-cap'>{esc(desc)}</div>", unsafe_allow_html=True)
        if p.exists():
            col[2].download_button("⬇", p.read_bytes(), p.name, key=f"doc_{file.replace('/', '_')}",
                                   width="stretch")
        else:
            col[2].markdown(caption("missing"), unsafe_allow_html=True)

    st.markdown("### Read inline")
    pick = st.selectbox("Document", [f for f, _ in docs if (ROOT / f).exists()], key="doc_pick")
    if pick:
        st.markdown((ROOT / pick).read_text())

# ---------------------------------------------------------------- security
with tab_security:
    sec = ROOT / "SECURITY.md"
    if sec.exists():
        st.markdown(sec.read_text())
    else:
        st.markdown(callout("SECURITY.md not found.", "warn"), unsafe_allow_html=True)

# ---------------------------------------------------------------- legal
with tab_legal:
    st.markdown(callout(DISCLAIMER, "danger"), unsafe_allow_html=True)
    st.markdown(
        "### Scope of the model\n"
        "- Prices are **risk-neutral** values of a calibrated model, not forecasts of where the stock will go.\n"
        "- The calibration uses a supplied quote sheet that is **not** arbitrage-free; part of every pricing error is "
        "therefore irreducible and is reported as an MSE floor.\n"
        "- Parameters are weakly identified. The app reports prices, confidence intervals and parameter ranges instead "
        "of presenting a single parameter vector as truth.\n"
        "- Live market data come from a free provider, are delayed and may be unavailable. Nothing on the market page "
        "feeds the calibrated results.\n\n"
        "### Licensing\n"
        "Released under the MIT licence (see `LICENSE`). Third-party references: Heston (1993), Lewis (2001), "
        "Carr & Madan (1999), Bates (1996), Andersen (2008), Cox, Ingersoll & Ross (1985)."
    )

ai_panel("About", {"bio": "Ajeet Kumar — quant finance, M.Sc. Financial Engineering (WorldQuant University)"},
         ["Why is this a strong portfolio piece?", "How would you explain this to a recruiter?"])

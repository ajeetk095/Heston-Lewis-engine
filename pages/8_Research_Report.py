import io
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.ui import *
from utils.theme import badge, callout, empty_state, kpi_row, page_header

setup("Report & Downloads", "📄")

st.markdown(
    page_header(
        "Report, notebook and downloads",
        "The deliverables the brief asks for — an answers-only PDF, an executable notebook with its HTML export, "
        "and the supporting audit material — plus a machine-readable export of every number in the app.",
        kicker="Assignment",
        meta=[badge("PDF · no code", "info"), badge("Notebook + HTML", "info"), badge("Audit log", "neutral")],
    ),
    unsafe_allow_html=True,
)

_PLACEHOLDER = ("<div style='padding:8px 12px;margin:8px 0;border:1px dashed #888;border-radius:8px;"
                "font:13px sans-serif;color:#888'>[figure not bundled in this copy]</div>")


def _safe_notebook_html(raw: str) -> str:
    """Make a converted-notebook export safe to embed.

    The export references its figures by relative path (e.g. vertopal_xxx/abc.png) that are not in the repo.
    Inside an embedded frame those relative URLs resolve against the Streamlit app's own address, so the
    browser requests non-existent app routes ("Page not found").  Relative images become a placeholder,
    relative links are neutralised, and the protocol-relative html5shiv script is dropped.
    """
    def img(m):
        tag = m.group(0)
        return tag if re.search(r"""\bsrc\s*=\s*["'](?:data:|https?:)""", tag, re.I) else _PLACEHOLDER
    raw = re.sub(r"<img\b[^>]*>", img, raw, flags=re.I | re.S)
    raw = re.sub(r"<script\b[^>]*\bsrc\s*=\s*[\"']//[^>]*>\s*</script>", "", raw, flags=re.I | re.S)
    raw = re.sub(r"""(<a\b[^>]*?\bhref\s*=\s*["'])(?!https?:|#|mailto:)[^"']*""", r"\1#", raw, flags=re.I | re.S)
    return raw


def _find(patterns, *folders):
    """First existing file matching any pattern (case-insensitive) in the given folders.

    Accepts the exact names, but also variants such as 'python build_notebook.html',
    so a renamed or re-uploaded file still shows up.
    """
    for folder in folders:
        if not folder.exists():
            continue
        files = sorted(f for f in folder.iterdir() if f.is_file())
        for pat in patterns:
            for f in files:
                if f.match(pat) or f.name.lower() == pat.lower():
                    return f
    return None


_both = (REPORT_DIR, NOTEBOOK_DIR)
pdf = _find(["GWP1_report.pdf", "*gwp1*report*.pdf"], *_both)
brief = _find(["assignment_brief.pdf", "*brief*.pdf"], *_both)
lewis = _find(["Lewis (2001).pdf", "*lewis*.pdf"], *_both)
original = _find(["project_report_original*.pdf", "*original*.pdf"], *_both)
nb = _find(["GWP1_notebook.ipynb", "*.ipynb"], *_both)
html = _find(["GWP1_notebook.html", "*notebook*.html", "*.html"], *_both)

R_ = get_results()
M = R_["meta"]

# ---------------------------------------------------------------- deliverables
st.markdown("## Deliverables")
cols = st.columns(3, gap="medium")
with cols[0]:
    with st.container(border=True):
        st.markdown("#### 📄 Report")
        st.markdown("<div class='gsq-cap'>Answers only, no code, with technical and non-technical sections "
                    "and MLA references.</div>", unsafe_allow_html=True)
        if pdf:
            st.download_button("⬇ PDF", pdf.read_bytes(), pdf.name, "application/pdf", key="dl_pdf", width="stretch")
            st.markdown(caption(f"{pdf.stat().st_size / 1e6:.1f} MB"), unsafe_allow_html=True)
        else:
            st.markdown(callout("Report file not found in <code>reports/</code>.", "warn"), unsafe_allow_html=True)
with cols[1]:
    with st.container(border=True):
        st.markdown("#### 📓 Notebook")
        st.markdown("<div class='gsq-cap'>Self-contained, executed notebook with the HTML export in one zip.</div>",
                    unsafe_allow_html=True)
        if nb and html:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(nb, nb.name)
                z.write(html, html.name)
            st.download_button("⬇ Notebook zip", buf.getvalue(), "GWP1_notebook_and_html.zip", "application/zip",
                               key="dl_nb", width="stretch")
            st.markdown(caption(f"{nb.stat().st_size / 1e6:.1f} MB notebook + {html.stat().st_size / 1e6:.1f} MB HTML"),
                        unsafe_allow_html=True)
        elif html:
            st.download_button("⬇ Notebook (HTML)", html.read_bytes(), html.name, "text/html",
                               key="dl_nb_html", width="stretch")
            st.markdown(caption(f"{html.stat().st_size / 1e6:.1f} MB HTML export"), unsafe_allow_html=True)
        else:
            st.markdown(callout("Notebook artefacts missing — put the exported <code>.html</code> in "
                                "<code>reports/</code> or <code>notebooks/</code>.", "warn"),
                        unsafe_allow_html=True)
with cols[2]:
    with st.container(border=True):
        st.markdown("#### 📊 Results export")
        st.markdown("<div class='gsq-cap'>Every parameter, fit statistic and scenario percentile as CSV and Excel.</div>",
                    unsafe_allow_html=True)
        sheets = {
            "Summary": pd.DataFrame([
                {"Key": "spot", "Value": M["spot"]}, {"Key": "rate", "Value": M["r"]},
                {"Key": "fee", "Value": M["fee"]}, {"Key": "n_mc", "Value": M["n_mc"]},
                {"Key": "generated", "Value": M["generated"]},
                {"Key": "Asian 20d fair", "Value": R_["step1c"]["qe"]["price"]},
                {"Key": "Asian 20d client", "Value": R_["step1c"]["qe"]["client"]},
                {"Key": "Put 70d fair", "Value": R_["step2c"]["models"][R_["step2c"]["headline"]]["mc"]["price"]},
                {"Key": "E[12M Euribor 1y]", "Value": R_["step3b"]["expected"]},
            ]),
            "Step1a": pd.DataFrame([R_["step1a"]["params"]]),
            "Step1b": pd.DataFrame([R_["step1b"]["params"]]),
            "Step2a": pd.DataFrame([R_["step2a"]["params"]]),
            "Step2b": pd.DataFrame([R_["step2b"]["params"]]),
            "Put70d": pd.DataFrame([{"model": k, "mc": v["mc"]["price"], "fourier": v["fourier"], "z": v["z"]}
                                    for k, v in R_["step2c"]["models"].items()]),
            "Euribor": pd.DataFrame(R_["step3b"]["sigma_sensitivity"]),
        }
        export_row(sheets["Summary"], "gwp1_results", "rep_export", excel=sheets)

# ---------------------------------------------------------------- readers
st.markdown("## Read the material")
READERS = ["Report (PDF)", "Notebook (HTML)", "Assignment brief", "Lewis (2001)", "Corrections & audit", "Original project report"]
reader = st.radio("Document", READERS, horizontal=True, key="rep_reader", label_visibility="collapsed")
# Only the selected document is rendered (st.tabs renders every panel at once: ~5 MB of embedded PDFs plus the notebook frame).

if reader == READERS[0]:
    if pdf:
        st.markdown(
            callout("The PDF opens inline where the browser supports it; otherwise use the download button above.",
                    "info"),
            unsafe_allow_html=True,
        )
        pdf_view(pdf, 760, key="pdf_report")
    else:
        st.markdown(empty_state("Report not found", "Place GWP1_report.pdf in the reports/ folder."), unsafe_allow_html=True)

elif reader == READERS[1]:
    if html:
        import streamlit.components.v1 as components
        st.caption(f"Showing {html.name}")
        components.html(_safe_notebook_html(html.read_text(encoding="utf-8", errors="replace")), height=800, scrolling=True)
        st.download_button("⬇ Download HTML", html.read_bytes(), html.name, "text/html", key="dl_html_tab")
    else:
        st.markdown(empty_state("HTML export not found", "Run the notebook export step in the README."), unsafe_allow_html=True)

elif reader == READERS[2]:
    if brief:
        pdf_view(brief, 700, key="pdf_brief")
    else:
        st.markdown(empty_state("Brief not found", "The assignment brief is not bundled with this copy."), unsafe_allow_html=True)

elif reader == READERS[3]:
    if lewis:
        pdf_view(lewis, 700, key="pdf_lewis")
    else:
        st.markdown(empty_state("Reference not found", "Lewis (2001) is not bundled with this copy."), unsafe_allow_html=True)

elif reader == READERS[4]:
    corrections = DOC_DIR / "CORRECTIONS.md"
    if corrections.exists():
        st.markdown(corrections.read_text())
    else:
        st.markdown(empty_state("Audit log missing", "documentation/CORRECTIONS.md was not found."), unsafe_allow_html=True)

else:
    if original:
        pdf_view(original, 760, key="pdf_original")
    else:
        st.markdown(empty_state("Original report not found", "Place project_report_original_*.pdf in the reports/ folder."), unsafe_allow_html=True)

ai_panel("Report", {"note": "Lewis (2001): C = S - sqrt(SK)e^{-rT}/pi * ∫ Re[e^{iuk} φ(u-i/2)]/(u²+1/4) du"},
         ["Summarise Lewis (2001) in five bullets", "What are the main limitations of this project?"])

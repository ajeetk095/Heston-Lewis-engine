"""Developer profile shown on the Contact page.  Edit the values below - nothing else needs to change.

Photo: put a square image at  assets/developer.jpg  (or .jpeg / .png / .webp).  If no file is found the
GitHub profile picture is used, and if that is unavailable an initials badge is shown.
Empty values are simply not displayed (e.g. leave LINKEDIN = "" to hide the LinkedIn button).
"""
import base64
from pathlib import Path

NAME = "Ajeet Kumar"
ROLE = "Quantitative finance · Financial engineering · Bangalore, India"
BIO = (
    "Ajeet Kumar holds an M.Sc. in Financial Engineering from WorldQuant University, an M.Tech in "
    "Computer Science from NSUT, New Delhi, and a B.Tech in IT from AKTU. "
    "He works in Python, C++ and SQL, applying quantitative methods (Markowitz mean-variance, "
    "Black-Litterman, Monte Carlo) and machine learning to portfolio optimization and factor analysis. "
    "He has interned at Amul GCMMF and Algo8.ai, building AI-driven computer vision systems. "
    "Winner of the Algo8 ML Hackathon at IIT Kanpur and recipient of the President of India's academic "
    "excellence felicitation, he is seeking full-time roles in quantitative research or financial engineering."
)
GITHUB = "https://github.com/ajeetk095"
LINKEDIN = "https://www.linkedin.com/in/ajeek095/"   # check the handle: your GitHub is "ajeetk095" (with a t)
PUBLIC_EMAIL = "ajeetk095@gmail.com"                  # shown publicly as an Email button; set "" to hide
REPO = "https://github.com/ajeetk095/Heston-Lewis-engine"

_ASSETS = Path(__file__).resolve().parent.parent / "assets"
_MIME = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}


def photo_src() -> str | None:
    """Image source for <img>: local file as data URI, else the GitHub avatar, else None."""
    for ext, mime in _MIME.items():
        f = _ASSETS / f"developer{ext}"
        if f.exists() and f.stat().st_size < 3_000_000:
            return f"data:image/{mime};base64," + base64.b64encode(f.read_bytes()).decode()
    handle = GITHUB.rstrip("/").rsplit("/", 1)[-1] if GITHUB else ""
    return f"https://github.com/{handle}.png?size=240" if handle else None


def initials() -> str:
    parts = [p for p in NAME.replace("-", " ").split() if p]
    return ("".join(p[0] for p in parts[:2]) or "D").upper()


def _secret(name):
    try:
        import streamlit as st
        v = st.secrets.get(name)
    except Exception:
        v = None
    return (str(v).strip() if v else "") or None


def linkedin_url() -> str:
    """LinkedIn profile URL, or "" when unset/invalid.

    Order: Streamlit secret DEVELOPER_LINKEDIN, then the LINKEDIN constant above.  A value that is not a
    linkedin.com address (e.g. a GitHub link pasted by mistake) is ignored instead of being shown.
    """
    url = (_secret("DEVELOPER_LINKEDIN") or LINKEDIN or "").strip()
    if not url:
        return ""
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url.lstrip("/")
    host = url.split("/")[2].lower() if url.count("/") >= 2 else ""
    return url if host == "linkedin.com" or host.endswith(".linkedin.com") else ""

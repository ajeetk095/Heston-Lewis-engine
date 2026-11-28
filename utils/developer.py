"""Developer profile shown on the Contact page.  Edit the values below - nothing else needs to change.

Photo: put a square image at  assets/developer.jpg  (or .jpeg / .png / .webp).  If no file is found the
GitHub profile picture is used, and if that is unavailable an initials badge is shown.
Empty values are simply not displayed (e.g. leave LINKEDIN = "" to hide the LinkedIn button).
"""
import base64
from pathlib import Path

NAME = "ajeetk095"                                    # <- your full name
ROLE = "Developer · Heston–Lewis Engine"              # <- your title / programme
BIO = ("Here is a shorter, more concise version of your bio:

**Ajeet Kumar** is a quantitative finance professional based in Bangalore, India. He holds an M.Sc. in Financial Engineering from WorldQuant University, an M.Tech in Computer Science from NSUT, New Delhi, and a B.Tech in IT from AKTU.

Skilled in Python, C++, and SQL, Ajeet specializes in applying quantitative methods (Markowitz MVO, Black-Litterman, Monte Carlo) and machine learning to portfolio optimization and factor analysis. He has practical experience from internships at Amul GCMMF and Algo8.ai, where he built AI-driven computer vision systems.

A winner of the Algo8 ML Hackathon at IIT Kanpur and a recipient of the President of India’s academic excellence felicitation, Ajeet is now seeking full-time roles in quantitative research or financial engineering..")
GITHUB = "https://github.com/ajeetk095"
LINKEDIN = "https://www.linkedin.com/in/ajeek095/"                                         # <- e.g. "https://www.linkedin.com/in/your-handle/"
PUBLIC_EMAIL = "ajeetk095@gmail.com"                                     # <- optional address to show publicly (else form only)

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

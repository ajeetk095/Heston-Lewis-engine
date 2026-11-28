import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.ui import *
from utils.theme import badge, callout, page_header
from utils import contact, developer as dev

setup("Contact", "✉️")

st.markdown(
    page_header(
        "Contact",
        "Questions, feedback or collaboration ideas? Send a message and it will be delivered to the project owner.",
        kicker="Reference",
        meta=[badge("Reply by email", "info")],
    ),
    unsafe_allow_html=True,
)

FIELDS = ("ct_name", "ct_email", "ct_subject", "ct_message")
MIN_GAP_S, MAX_PER_SESSION = 20, 5


def submit():
    """Button callback: validate, send, and clear the fields only if the message really went out."""
    now = time.time()
    if ss.get("ct_sent", 0) >= MAX_PER_SESSION:
        ss["ct_status"] = ("danger", "Message limit reached for this session. Please try again later.")
        return
    if now - ss.get("ct_last", 0) < MIN_GAP_S:
        ss["ct_status"] = ("warn", "Please wait a few seconds before sending another message.")
        return
    d, err = contact.validate(ss.get("ct_name"), ss.get("ct_email"), ss.get("ct_subject"), ss.get("ct_message"))
    if err:
        ss["ct_status"] = ("warn", err)
        return
    ok, msg = contact.send(d)
    if ok:
        ss["ct_last"] = now
        ss["ct_sent"] = ss.get("ct_sent", 0) + 1
        for k in FIELDS:           # auto-clear for the next message
            ss[k] = ""
        ss["ct_status"] = ("ok", msg)
    else:
        ss["ct_status"] = ("danger", msg + " Your text is still here, so nothing is lost.")


def developer_card():
    src = dev.photo_src()
    img = (f"<img src='{esc(src)}' alt='Developer photo' style='width:132px;height:132px;border-radius:50%;object-fit:cover;"
           "border:3px solid var(--accent, #2563eb);display:block;margin:0 auto 12px'"
           f" onerror=\"this.style.display='none'\">") if src else (
           f"<div style='width:132px;height:132px;border-radius:50%;margin:0 auto 12px;display:flex;align-items:center;"
           f"justify-content:center;font-size:2.4rem;font-weight:700;background:#2563eb;color:#fff'>{esc(dev.initials())}</div>")
    st.markdown(
        f"<div style='text-align:center'>{img}<div style='font-size:1.25rem;font-weight:700'>{esc(dev.NAME)}</div>"
        f"<div class='gsq-cap' style='margin:2px 0 10px'>{esc(dev.ROLE)}</div>"
        f"<div style='font-size:.92rem;line-height:1.5;text-align:left'>{esc(dev.BIO)}</div></div>",
        unsafe_allow_html=True)
    st.write("")
    if dev.LINKEDIN:
        st.link_button("🔗  LinkedIn", dev.LINKEDIN, width="stretch")
    if dev.GITHUB:
        st.link_button("💻  GitHub profile", dev.GITHUB, width="stretch")
    if dev.REPO:
        st.link_button("📦  Project repository", dev.REPO, width="stretch")
    if dev.PUBLIC_EMAIL:
        st.link_button("✉️  Email", f"mailto:{dev.PUBLIC_EMAIL}", width="stretch")


left, right = st.columns([1, 2], gap="large")
with left:
    with st.container(border=True):
        st.markdown("#### About the developer")
        developer_card()
with right:
    with st.container(border=True):
        c1, c2 = st.columns(2)
        c1.text_input("Name", key="ct_name", max_chars=contact.LIMITS["name"], placeholder="Your full name")
        c2.text_input("Email", key="ct_email", max_chars=contact.LIMITS["email"], placeholder="you@example.com")
        st.text_input("Subject", key="ct_subject", max_chars=contact.LIMITS["subject"], placeholder="What is this about?")
        st.text_area("Message", key="ct_message", max_chars=contact.LIMITS["message"], height=180,
                     placeholder="Write your message here…")
        st.button("Send message", type="primary", on_click=submit, key="ct_send")


status = ss.pop("ct_status", None)
if status:
    kind, text = status
    st.markdown(callout(esc(text), {"ok": "ok", "warn": "warn", "danger": "danger"}.get(kind, "info")), unsafe_allow_html=True)

if not contact.is_configured():
    st.markdown(callout("This form is not connected to an inbox yet. Site owner: add <code>GMAIL_ADDRESS</code> and "
                        "<code>GMAIL_APP_PASSWORD</code> (a Google App Password) to the app secrets, then reboot the app.",
                        "info", "Setup"), unsafe_allow_html=True)
footnote("Your message is emailed to the project owner and is not stored by this app.")

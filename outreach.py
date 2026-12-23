"""Gmail outreach: draft/send approved leads and sync sends, replies, bounces, opt-outs."""
from __future__ import annotations

import argparse
import base64
import fcntl
import hashlib
import os
import random
import re
import sys
import time
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path

from dotenv import load_dotenv

from db import get_conn, init_db
from email_template import build_email_parts

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
SCOPES = [
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.readonly",
]
OPT_OUT_RE = re.compile(r"\b(unsubscribe|remove me|opt[ -]?out|stop emailing|do not (email|contact))\b", re.I)


def init_tables() -> None:
    init_db()
    with get_conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS outreach (
            lead_id INTEGER PRIMARY KEY,
            email TEXT NOT NULL,
            state TEXT NOT NULL,  -- creating|drafted|sending|sent|replied|bounced|opted_out|discarded
            draft_id TEXT, thread_id TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            sent_at TEXT)""")
        if "content" not in [r[1] for r in c.execute("PRAGMA table_info(outreach)")]:
            c.execute("ALTER TABLE outreach ADD COLUMN content TEXT")


def gmail():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    token, secret = ROOT / "token.json", ROOT / "credentials.json"
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        if not sys.stdin.isatty():
            sys.exit("Gmail login needed: run `python outreach.py auth` in a terminal.")
        flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
        creds = flow.run_local_server(port=8799, open_browser=False)
    token.write_text(creds.to_json())
    token.chmod(0o600)
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def suppressed(conn, email: str) -> bool:
    domain = email.rsplit("@", 1)[-1]
    return conn.execute(
        "SELECT 1 FROM suppression WHERE lower(value) IN (?, ?)", (email, domain)
    ).fetchone() is not None


def build_raw(lead) -> str:
    text, html = build_email_parts(
        business_name=lead["business_name"], recipient_email=lead["contact_email"],
        subject=lead["subject"], body_text=lead["body"], lead_id=lead["id"],
    )
    opt_out = os.getenv("OPT_OUT_MAILTO", "mohammad@omnaslabs.com")
    msg = EmailMessage()
    msg["To"] = lead["contact_email"]
    msg["From"] = f'{os.getenv("FROM_NAME", "Mohammad Hossain")} <{os.environ["FROM_EMAIL"]}>'
    msg["Subject"] = lead["subject"]
    msg["List-Unsubscribe"] = f"<mailto:{opt_out}?subject=unsubscribe>"
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


def queue(service, limit: int | None, send: bool) -> None:
    # missing = [k for k in ("FROM_EMAIL", "POSTAL_ADDRESS") if not os.getenv(k, "").strip()]
    # if missing:
    #     sys.exit(f"Set {', '.join(missing)} in .env first.")
    cap = int(os.getenv("DAILY_CAP", "10"))
    with get_conn() as c:
        used = c.execute(
            "SELECT COUNT(*) FROM outreach WHERE date(coalesce(sent_at, created_at), 'localtime') "
            "= date('now', 'localtime') AND state != 'discarded'"
        ).fetchone()[0]
        room = max(0, cap - used)
        if limit is not None:
            room = min(room, limit)
        leads = c.execute(
            """SELECT * FROM leads WHERE status = 'approved' AND is_demo = 0 AND mx_valid = 1
               AND coalesce(contact_email, '') != '' AND coalesce(subject, '') != ''
               AND coalesce(body, '') != ''
               AND id NOT IN (SELECT lead_id FROM outreach)
               ORDER BY fit_score DESC"""
        ).fetchall()
    done, seen = 0, set()
    for lead in leads:
        if done >= room:
            break
        email = lead["contact_email"].strip().lower()
        with get_conn() as c:
            dup = c.execute("SELECT 1 FROM outreach WHERE email = ?", (email,)).fetchone()
            if email in seen or dup or suppressed(c, email):
                print(f"skip #{lead['id']} {email} (duplicate or suppressed)")
                continue
            # Claim before calling Gmail so a crash can never cause a second send.
            c.execute("INSERT INTO outreach (lead_id, email, state) VALUES (?, ?, ?)",
                      (lead["id"], email, "sending" if send else "creating"))
        seen.add(email)
        with get_conn() as c:
            c.execute("UPDATE outreach SET content=? WHERE lead_id=?", (fingerprint(lead), lead["id"]))
        body = {"raw": build_raw(lead)}
        users = service.users()
        if send:
            if done:
                time.sleep(random.uniform(60, 180))
            res = users.messages().send(userId="me", body=body).execute()
            with get_conn() as c:
                c.execute("UPDATE outreach SET state='sent', thread_id=?, sent_at=CURRENT_TIMESTAMP "
                          "WHERE lead_id=?", (res["threadId"], lead["id"]))
                set_status(c, lead["id"], "sent")
        else:
            res = users.drafts().create(userId="me", body={"message": body}).execute()
            with get_conn() as c:
                c.execute("UPDATE outreach SET state='drafted', draft_id=?, thread_id=? WHERE lead_id=?",
                          (res["id"], res["message"]["threadId"], lead["id"]))
        done += 1
        print(f"{'sent' if send else 'drafted'} #{lead['id']} {lead['business_name']} <{email}>")
    print(f"{done} processed (daily cap {cap}, {used} already used)")


def fingerprint(lead) -> str:
    text = "\x00".join(str(lead[k]) for k in ("contact_email", "subject", "body"))
    return hashlib.sha256(text.encode()).hexdigest()


def refresh_drafts(service) -> None:
    """Rewrite a Gmail draft when its lead was edited in the tracker."""
    with get_conn() as c:
        rows = c.execute(
            "SELECT l.*, o.draft_id, o.content FROM outreach o JOIN leads l ON l.id = o.lead_id "
            "WHERE o.state = 'drafted'").fetchall()
    for r in rows:
        if not (r["contact_email"] and r["subject"] and r["body"]):
            continue
        new = fingerprint(r)
        if r["content"] == new:
            continue
        with get_conn() as c:
            if suppressed(c, r["contact_email"].lower()):
                continue
        thread = None
        if r["content"]:  # drafts made before this upgrade are only recorded
            res = service.users().drafts().update(
                userId="me", id=r["draft_id"], body={"message": {"raw": build_raw(r)}}).execute()
            thread = res["message"]["threadId"]
            print(f"updated draft #{r['id']}")
        with get_conn() as c:
            c.execute("UPDATE outreach SET content=?, email=?, thread_id=coalesce(?, thread_id) WHERE lead_id=?",
                      (new, r["contact_email"].lower(), thread, r["id"]))


def send_drafts(service) -> None:
    """Send the Gmail drafts of leads that are still approved."""
    cap = int(os.getenv("DAILY_CAP", "10"))
    with get_conn() as c:
        rows = c.execute(
            "SELECT o.lead_id, o.draft_id, o.email FROM outreach o JOIN leads l ON l.id = o.lead_id "
            "WHERE o.state = 'drafted' AND l.status = 'approved' ORDER BY l.fit_score DESC").fetchall()
    for row in rows:
        with get_conn() as c:
            sent_today = c.execute(
                "SELECT COUNT(*) FROM outreach WHERE date(sent_at, 'localtime') = date('now', 'localtime')"
            ).fetchone()[0]
            if sent_today >= cap:
                print(f"Daily cap of {cap} reached.")
                return
            if suppressed(c, row["email"]):
                print(f"skip {row['email']} (suppressed)")
                continue
            c.execute("UPDATE outreach SET state='sending' WHERE lead_id=?", (row["lead_id"],))
        res = service.users().drafts().send(userId="me", body={"id": row["draft_id"]}).execute()
        with get_conn() as c:
            c.execute("UPDATE outreach SET state='sent', thread_id=?, sent_at=CURRENT_TIMESTAMP WHERE lead_id=?",
                      (res["threadId"], row["lead_id"]))
            set_status(c, row["lead_id"], "sent")
        print(f"sent {row['email']}", flush=True)
        time.sleep(random.uniform(30, 90))


def confirm_send() -> bool:
    with get_conn() as c:
        rows = c.execute(
            "SELECT l.business_name, l.contact_email FROM leads l LEFT JOIN outreach o ON o.lead_id = l.id "
            "WHERE l.status='approved' AND l.is_demo=0 AND (o.state IS NULL OR o.state='drafted')").fetchall()
    if not rows:
        print("Nothing waiting to be sent.")
        return False
    for r in rows:
        print(f"  {r['business_name']} <{r['contact_email']}>")
    return input(f"Send these (up to the daily cap)? [y/N] ").strip().lower() == "y"


def set_status(conn, lead_id: int, status: str) -> None:
    conn.execute(
        "UPDATE leads SET status=?, updated_at=CURRENT_TIMESTAMP, "
        "sent_at=CASE WHEN ?='sent' THEN CURRENT_TIMESTAMP ELSE sent_at END WHERE id=?",
        (status, status, lead_id),
    )


def suppress(conn, email: str, reason: str) -> None:
    conn.execute("INSERT OR REPLACE INTO suppression (value, reason) VALUES (?, ?)", (email, reason))
    for r in conn.execute("SELECT id FROM leads WHERE lower(contact_email)=?", (email,)).fetchall():
        set_status(conn, r["id"], "bounced" if reason == "bounce" else "opted_out")
    conn.execute("UPDATE outreach SET state=? WHERE email=?",
                 ("bounced" if reason == "bounce" else "opted_out", email))


def classify(messages: list[dict], me: str) -> str | None:
    """Return the strongest signal in a thread: bounced, opted_out, replied, sent or None."""
    result = None
    for m in messages:
        headers = {h["name"].lower(): h["value"] for h in m.get("payload", {}).get("headers", [])}
        sender = parseaddr(headers.get("from", ""))[1].lower()
        labels = m.get("labelIds", [])
        if "DRAFT" in labels:
            continue
        if "SENT" in labels or sender == me:
            result = result or "sent"
        elif sender.startswith(("mailer-daemon@", "postmaster@")):
            # "Delay" notices are temporary and must not suppress the address.
            if "delay" not in headers.get("subject", "").lower():
                return "bounced"
        elif OPT_OUT_RE.search(f"{headers.get('subject', '')} {m.get('snippet', '')}"):
            return "opted_out"
        elif headers.get("auto-submitted", "no").lower() == "no":
            result = "replied"
    return result


def sync(service) -> None:
    from googleapiclient.errors import HttpError

    users = service.users()
    me = users.getProfile(userId="me").execute()["emailAddress"].lower()
    with get_conn() as c:
        rows = c.execute(
            "SELECT * FROM outreach WHERE state IN ('drafted','sent','replied') AND thread_id IS NOT NULL"
        ).fetchall()
    for row in rows:
        try:
            thread = users.threads().get(userId="me", id=row["thread_id"], format="metadata").execute()
        except HttpError as e:
            if e.resp.status != 404:
                raise
            if row["state"] == "drafted":  # draft was deleted in Gmail
                with get_conn() as c:
                    c.execute("UPDATE outreach SET state='discarded' WHERE lead_id=?", (row["lead_id"],))
                    set_status(c, row["lead_id"], "skipped")
            continue
        state = classify(thread.get("messages", []), me)
        if not state or state == row["state"]:
            continue
        with get_conn() as c:
            if state in ("bounced", "opted_out"):
                suppress(c, row["email"], "bounce" if state == "bounced" else "reply opt-out")
            else:
                if state == "sent" and row["state"] == "replied":
                    continue
                c.execute("UPDATE outreach SET state=?, sent_at=coalesce(sent_at, CURRENT_TIMESTAMP) "
                          "WHERE lead_id=?", (state, row["lead_id"]))
                set_status(c, row["lead_id"], state)
        print(f"#{row['lead_id']} {row['email']}: {row['state']} -> {state}")

    # The unsubscribe link opens a new thread, so it needs its own search.
    found = users.messages().list(userId="me", q="subject:unsubscribe newer_than:30d -from:me").execute()
    for item in found.get("messages", []):
        m = users.messages().get(userId="me", id=item["id"], format="metadata").execute()
        headers = {h["name"].lower(): h["value"] for h in m["payload"]["headers"]}
        sender = parseaddr(headers.get("from", ""))[1].lower()
        with get_conn() as c:
            if c.execute("SELECT 1 FROM outreach WHERE email=?", (sender,)).fetchone() and not suppressed(c, sender):
                suppress(c, sender, "unsubscribe email")
                print(f"opted out: {sender}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["auth", "draft", "send", "sync", "status"])
    p.add_argument("--max", type=int, help="limit this run (never exceeds DAILY_CAP)")
    args = p.parse_args()
    init_tables()
    if args.command == "status":
        with get_conn() as c:
            for r in c.execute("SELECT status, COUNT(*) n FROM leads WHERE is_demo=0 GROUP BY status"):
                print(f"{r['status']:10} {r['n']}")
        return
    lock = open(ROOT / ".gmail.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    service = gmail()
    if args.command == "auth":
        print("Signed in as", service.users().getProfile(userId="me").execute()["emailAddress"])
        return
    sync(service)  # always pick up opt-outs before queuing anything
    if args.command == "draft":
        refresh_drafts(service)
        queue(service, args.max, send=False)
    elif args.command == "send":
        refresh_drafts(service)
        if confirm_send():
            send_drafts(service)
            queue(service, args.max, send=True)


if __name__ == "__main__":
    main()

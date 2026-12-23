import argparse
import csv
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
import dns.resolver
from dotenv import load_dotenv
import httpx

from db import get_conn, init_db

load_dotenv(Path(__file__).resolve().parent / ".env")

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
PLACES_FIELD_MASK = ",".join(
    [
        "places.id",
        "places.displayName",
        "places.formattedAddress",
        "places.nationalPhoneNumber",
        "places.websiteUri",
        "places.primaryType",
        "places.businessStatus",
        "places.rating",
        "places.userRatingCount",
        "places.priceLevel",
        "nextPageToken",
    ]
)

PROTECTED_STATUSES = {"approved", "sent", "replied", "opted_out", "bounced", "skipped"}

SOCIAL_DOMAINS = {
    "instagram.com": "instagram",
    "facebook.com": "facebook",
    "fb.com": "facebook",
    "tiktok.com": "tiktok",
    "linkedin.com": "linkedin",
    "youtube.com": "youtube",
    "x.com": "x",
    "twitter.com": "x",
    "yelp.com": "yelp",
}

PLATFORM_DOMAINS = (
    "yelp.com",
    "linktr.ee",
    "square.site",
    "toasttab.com",
    "doordash.com",
    "ubereats.com",
    "grubhub.com",
    "seamless.com",
    "vagaro.com",
    "booksy.com",
    "fresha.com",
    "zocdoc.com",
    "mindbodyonline.com",
    "business.site",
    "google.com",
    "angi.com",
    "thumbtack.com",
    "nextdoor.com",
    "opentable.com",
    "resy.com",
    "chownow.com",
    "slicelife.com",
    "order.online",
)

TECH_SIGNATURES: list[tuple[str, tuple[str, ...]]] = [
    ("WordPress", ("wp-content", "wp-includes")),
    ("Elementor", ("elementor",)),
    ("Wix", ("wixstatic.com", "parastorage.com")),
    ("Squarespace", ("static1.squarespace.com", "squarespace-cdn")),
    ("Shopify", ("cdn.shopify.com", "shopify-section")),
    ("Webflow", ("website-files.com", "w-webflow-badge")),
    ("GoDaddy", ("wsimg.com", "godaddysites.com", "secureserver.net")),
    ("Weebly", ("weebly.com", "editmysite.com")),
    ("Next.js", ("/_next/static", "__next_data__")),
    ("React", ("data-reactroot", "react-dom")),
    ("Bootstrap", ("bootstrap.min.css", "bootstrap.min.js")),
    ("jQuery", ("jquery.min.js", "jquery-")),
    ("Google Analytics", ("googletagmanager.com", "google-analytics.com", "gtag(")),
    ("Meta Pixel", ("connect.facebook.net", "fbq(")),
    ("Cloudflare", ("cloudflareinsights.com", "cf-beacon")),
    ("Toast", ("toasttab.com",)),
    ("Square", ("squareup.com", "square.site")),
    ("Stripe", ("js.stripe.com",)),
    ("Calendly", ("calendly.com",)),
    ("Acuity", ("acuityscheduling.com",)),
    ("OpenTable", ("opentable.com",)),
    ("Zocdoc", ("zocdoc.com",)),
    ("ServiceTitan", ("servicetitan.com", "scheduleengine.com")),
    ("Housecall Pro", ("housecallpro.com",)),
    ("Jobber", ("getjobber.com",)),
    ("HubSpot", ("hs-scripts.com", "hubspot.com", "hsforms.net")),
    ("Podium", ("podium.com", "connect.podium")),
    ("Intercom", ("intercom.io", "widget.intercom")),
    ("Tawk.to", ("embed.tawk.to",)),
    ("Zendesk", ("zdassets.com", "zendesk.com")),
    ("Typeform", ("typeform.com",)),
    ("Gravity Forms", ("gform_", "gravityforms")),
]

TEMPLATE_TECH = {"Wix", "GoDaddy", "Weebly", "Squarespace", "WordPress", "Elementor"}
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
BAD_EMAIL_DOMAINS = {
    "example.com",
    "domain.com",
    "email.com",
    "sentry.io",
    "sentry-next.wixpress.com",
    "wixpress.com",
    "squarespace.com",
    "godaddy.com",
    "wordpress.org",
    "schema.org",
    "w3.org",
    "googleapis.com",
    "cloudflare.com",
    "gstatic.com",
}
BAD_EMAIL_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js", ".woff", ".pdf")
SOCIAL_SKIP_PARTS = ("/sharer", "/share", "/intent/", "/plugins/", "/tr?", "facebook.com/tr")


def normalize_url(raw: Optional[str]) -> Optional[str]:
    if not raw or not raw.strip():
        return None
    u = raw.strip()
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    parsed = urlparse(u)
    if not parsed.netloc:
        return None
    return u


def _host_matches(host: str, target: str) -> bool:
    return host == target or host.endswith("." + target)


def classify_website(url: Optional[str]) -> tuple[str, str]:
    if not url:
        return "none", ""
    host = urlparse(url).netloc.lower().split(":")[0].removeprefix("www.")
    if not host:
        return "none", ""
    for p in PLATFORM_DOMAINS:
        if _host_matches(host, p):
            return "platform_page", ""
    for s in SOCIAL_DOMAINS:
        if s != "yelp.com" and _host_matches(host, s):
            return "social_only", ""
    return "own_domain", host


@lru_cache(maxsize=512)
def check_mx(domain: str) -> bool:
    if not domain:
        return False
    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=4.0)
        return len(answers) > 0
    except Exception:
        return False


def _clean_emails(candidates: list[str], site_domain: str) -> list[str]:
    seen: set[str] = set()
    valid: list[str] = []
    for raw in candidates:
        e = raw.strip().lower().rstrip(".,;:)")
        if e in seen or "@" not in e or len(e) > 120:
            continue
        if any(e.endswith(ext) for ext in BAD_EMAIL_EXTS):
            continue
        local, dom = e.rsplit("@", 1)
        if not local or dom in BAD_EMAIL_DOMAINS or "." not in dom:
            continue
        seen.add(e)
        valid.append(e)

    def rank(email: str) -> tuple[int, int, str]:
        local, dom = email.rsplit("@", 1)
        same_dom = 0 if (site_domain and _host_matches(dom, site_domain)) else 1
        if any(local.startswith(p) for p in ("noreply", "no-reply", "donotreply", "privacy", "legal")):
            pref = 3
        elif local in ("info", "hello", "contact", "office", "booking", "bookings", "admin", "support"):
            pref = 1
        else:
            pref = 0
        return (same_dom, pref, email)

    valid.sort(key=rank)
    return valid


def crawl_site(url: str, domain: str, client: httpx.Client) -> dict[str, Any]:
    tech: set[str] = set()
    socials: dict[str, str] = {}
    ios_url: Optional[str] = None
    android_url: Optional[str] = None
    emails_found: list[tuple[str, str]] = []
    text_chunks: list[str] = []
    visited: set[str] = set()
    queue: list[str] = [url]

    while queue and len(visited) < 3:
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)

        try:
            resp = client.get(current)
        except Exception:
            continue
        if resp.status_code >= 400 or "text/html" not in resp.headers.get("content-type", ""):
            continue

        html = resp.text[:400_000]
        html_lower = html.lower()
        for name, needles in TECH_SIGNATURES:
            if any(n in html_lower for n in needles):
                tech.add(name)

        soup = BeautifulSoup(html, "html.parser")
        source_label = "homepage" if len(visited) == 1 else (urlparse(current).path.strip("/") or "subpage")

        extra_pages: list[str] = []
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href:
                continue
            if href.lower().startswith("mailto:"):
                addr = href[7:].split("?")[0]
                for m in EMAIL_RE.findall(addr):
                    emails_found.append((m, f"mailto:{source_label}"))
                continue

            full = urljoin(current, href)
            parsed = urlparse(full)
            if parsed.scheme not in ("http", "https"):
                continue
            host = parsed.netloc.lower().removeprefix("www.")
            full_lower = full.lower()

            if not ios_url and host in ("apps.apple.com", "itunes.apple.com") and "/app/" in full_lower:
                ios_url = full.split("?")[0]
            elif not android_url and host == "play.google.com" and "/store/apps/details" in full_lower:
                android_url = full
            else:
                for sdom, sname in SOCIAL_DOMAINS.items():
                    if _host_matches(host, sdom) and sname not in socials:
                        if not any(bad in full_lower for bad in SOCIAL_SKIP_PARTS) and parsed.path.strip("/"):
                            socials[sname] = full.split("?")[0]
                        break

            if _host_matches(host, domain) and len(visited) == 1:
                path_l = parsed.path.lower()
                if any(k in path_l for k in ("contact", "about")) and full not in visited and full not in extra_pages:
                    extra_pages.append(full.split("#")[0])

        for m in EMAIL_RE.findall(html):
            emails_found.append((m, source_label))

        if len(visited) == 1:
            if extra_pages:
                queue.extend(extra_pages[:2])
            else:
                base = f"{urlparse(current).scheme}://{urlparse(current).netloc}"
                queue.extend([f"{base}/contact", f"{base}/about"])

        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        snippet = " ".join(soup.get_text(" ", strip=True).split())[:1500]
        if snippet:
            text_chunks.append(snippet)

    ranked_emails = _clean_emails([e for e, _ in emails_found], domain)
    best_email = ranked_emails[0] if ranked_emails else None
    best_source = None
    if best_email:
        best_source = next((src for e, src in emails_found if e.strip().lower() == best_email), "website")

    return {
        "tech_signals": sorted(tech),
        "socials_json": socials,
        "has_ios_app": bool(ios_url),
        "ios_app_url": ios_url,
        "has_android_app": bool(android_url),
        "android_app_url": android_url,
        "contact_email": best_email,
        "email_source": best_source,
        "page_text": "\n".join(text_chunks)[:2800],
    }


def site_observations(rec: dict[str, Any], page_text: str) -> list[str]:
    """Facts safe to mention. A missing feature is only reported as 'not seen' on pages actually read."""
    wt = rec["website_type"]
    if wt == "none":
        return ["No website is listed on the Google business profile."]
    if wt == "social_only":
        return ["The Google profile links to a social media page instead of a website."]
    if wt == "platform_page":
        return ["The Google profile links to a third-party platform page instead of the business's own site."]
    if not page_text:
        return []
    tech = set(rec.get("tech_signals") or [])
    text = page_text.lower()
    seen: list[str] = []
    missing: list[str] = []
    booking = tech & {"ServiceTitan", "Housecall Pro", "Jobber", "Calendly", "Acuity", "OpenTable", "Zocdoc"}
    if booking or re.search(r"book (online|now|an appointment)|schedule (online|service|now)", text):
        seen.append("Online booking or scheduling is offered.")
    else:
        missing.append("online booking")
    if tech & {"Podium", "Intercom", "Tawk.to", "Zendesk"}:
        seen.append("A chat tool is on the site.")
    else:
        missing.append("a chat or instant reply option")
    if re.search(r"(free|request an?|get an?) (estimate|quote)", text):
        seen.append("The site invites people to request an estimate or quote.")
    if re.search(r"24/7|24 hours|emergency service", text):
        seen.append("The site advertises emergency or around-the-clock service.")
    if rec.get("has_ios_app") or rec.get("has_android_app"):
        seen.append("The business links to a mobile app.")
    return seen + [f"Did not see {m} on the pages checked." for m in missing]


def compute_scale_tier(review_count: int, locations: int) -> str:
    if locations >= 3 or review_count >= 500:
        return "large_or_multi"
    if review_count >= 120 or locations == 2:
        return "established"
    if review_count >= 25:
        return "small"
    return "micro"


def compute_gap_bucket(website_type: str, tech: list[str], has_app: bool) -> str:
    if website_type in ("none", "social_only", "platform_page"):
        return website_type
    if has_app:
        return "has_app"
    if any(t in TEMPLATE_TECH for t in tech):
        return "template_site"
    return "own_domain"


def heuristic_audit(rec: dict[str, Any]) -> tuple[int, list[str], str]:
    score = 5
    gaps: list[str] = []
    wt = rec["website_type"]
    reviews = rec.get("review_count") or 0
    tech = set(rec.get("tech_signals") or [])
    has_app = bool(rec.get("has_ios_app") or rec.get("has_android_app"))

    if wt == "none":
        score += 2
        gaps.append("No website listed on Google profile.")
    elif wt == "social_only":
        score += 2
        gaps.append("Relies solely on a social profile instead of an owned website.")
    elif wt == "platform_page":
        score += 2
        gaps.append("Sends traffic to a third-party platform page rather than its own domain.")
    elif tech & {"Wix", "GoDaddy", "Weebly"}:
        score += 1
        gaps.append(f"Built on a basic template builder ({', '.join(sorted(tech & {'Wix', 'GoDaddy', 'Weebly'}))}).")
    elif "WordPress" in tech:
        gaps.append("Runs on WordPress (potential speed/maintenance or modernization angle).")

    if wt == "own_domain" and not (tech & {"Google Analytics", "Meta Pixel"}):
        gaps.append("No analytics or conversion tracking detected.")

    if reviews >= 100:
        score += 2
    elif reviews >= 25:
        score += 1
    elif reviews < 5 and wt == "own_domain":
        score -= 1

    if has_app:
        score -= 2
    elif "Next.js" in tech:
        score -= 1

    if rec.get("business_status") and rec["business_status"] != "OPERATIONAL":
        score = 1
        gaps.append(f"Business status is {rec['business_status']}.")

    score = max(1, min(10, score))
    ptype = (rec.get("primary_type") or "local business").replace("_", " ")
    rating = rec.get("rating")
    rating_txt = f"rated {rating:.1f} across {reviews} reviews" if rating is not None else f"{reviews} reviews"
    summary = f"{rec['business_name']} is a {ptype} ({rating_txt}) with site status '{wt.replace('_', ' ')}'."
    return score, gaps[:4], summary


def check_ollama(base_url: str, model: str, client: httpx.Client) -> bool:
    try:
        r = client.get(f"{base_url.rstrip('/')}/api/tags", timeout=2.5)
        if r.status_code != 200:
            return False
        models = [m.get("name", "") for m in r.json().get("models", [])]
        if any(m == model or m.startswith(model + ":") for m in models):
            return True
        print(f"[ollama] Model '{model}' not found. Pulled models: {models or 'none'}. Falling back to heuristic scoring.")
        return False
    except Exception:
        print(f"[ollama] Not reachable at {base_url}. Falling back to heuristic scoring.")
        return False


BANNED_DRAFT_PHRASES = (
    "streamline your operations",
    "customer engagement",
    "digital presence",
    "take your business to the next level",
    "top-notch",
    "email system",
    "set up a quick 10-minute call",
    "i hope this email finds you",
    "front-end",
    "frontend",
    "back-end",
    "backend",
    "tech stack",
    "next.js",
    "react",
    "webflow",
    "shopify",
    "wordpress",
    "squarespace",
    "wix",
    "godaddy",
    "google analytics",
    "meta pixel",
    "api",
    "webhook",
    "strong online presence",
    "great start",
    "already looks solid",
    "solid setup",
    "doing great",
    "might be a bit outdated",
    "what do you think?",
    "we can help you",
    "overdue",
    "outdated",
    "losing leads",
)


def _clean_body(body: str) -> str:
    cleaned = body.strip()
    cleaned = re.sub(r"^(hi|hello|hey|dear)[^\n]*\n+", "", cleaned, flags=re.IGNORECASE).strip()
    return cleaned


def _draft_issues(subject: str, body: str) -> list[str]:
    issues: list[str] = []
    combined = f"{subject}\n{body}".lower()
    for phrase in BANNED_DRAFT_PHRASES:
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", combined):
            issues.append(f"banned phrase: {phrase}")
    if re.search(r"\b(their|they lack|they offer|the company)\b", body.lower()):
        issues.append("third-person phrasing")
    if re.search(r"^(hi|hello|hey)\b", body.strip().lower()):
        issues.append("includes greeting")
    words = len(body.split())
    if words < 55 or words > 165:
        issues.append(f"word count out of range ({words})")
    return issues


def ollama_audit_and_draft(
    rec: dict[str, Any],
    page_text: str,
    base_url: str,
    model: str,
    client: httpx.Client,
) -> Optional[dict[str, Any]]:
    facts = {
        "business_name": rec["business_name"],
        "category": rec.get("primary_type"),
        "rating": rec.get("rating"),
        "review_count": rec.get("review_count"),
        "observations": site_observations(rec, page_text),
        "site_excerpt": page_text[:2500],
    }

    draft_prompt = (
        "You are Mohammad from Omnas Labs (omnaslabs.com). Analyze this business, then write a short cold email.\n"
        "Services:\n"
        "A. Business automation: missed-call and form follow-up, reminders, estimates, review requests.\n"
        "B. CRM: one place to track every lead and customer.\n"
        "C. Website overhaul, including online booking and intake.\n"
        "D. Custom apps for customers or staff.\n"
        "E. AI: answering common questions, taking intake, sorting and drafting quotes.\n"
        "Step 1: from the observations and site excerpt, work out what they do and what they already have.\n"
        "Step 2: pick the ONE or TWO services that fit this kind of business best. Never list them all, "
        "and never pitch something they already have.\n"
        "Step 3: write the email.\n"
        "Rules:\n"
        "- Open with one concrete detail from the facts.\n"
        "- State only what the facts show. For missing features say 'I didn't see...'. "
        "Never claim they lose leads, miss calls or have an outdated site; ask or say what usually helps.\n"
        "- Plain language, speak to them as 'you', no jargon, no flattery, no greeting or sign-off.\n"
        "- 3 short paragraphs separated by \\n\\n, 70-120 words, ending with one easy question.\n"
        "- pain_points: the opportunities you found, each tied to an observation.\n"
        "- fit_score: 1-10, how much these services would plausibly help.\n"
        'Return only JSON: {"summary": str, "pain_points": [str], "fit_score": int, "subject": str, "body": str}\n'
        f"Facts:\n{json.dumps(facts, ensure_ascii=False)}"
    )

    def _call(prompt_text: str, temp: float) -> Optional[dict[str, Any]]:
        resp = client.post(
            f"{base_url.rstrip('/')}/api/generate",
            json={
                "model": model,
                "prompt": prompt_text,
                # No "format": Ollama can ignore it for qwen3.5 when thinking is off.
                "think": False,
                "stream": False,
                "options": {"temperature": temp, "num_ctx": 8192},
            },
            timeout=300.0,
        )
        resp.raise_for_status()
        raw = resp.json().get("response", "")
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        parsed = json.loads(match.group(0), strict=False) if match else None
        if not isinstance(parsed, dict):
            return None
        score = max(1, min(10, int(round(float(parsed.get("fit_score", 5))))))
        gaps = [str(g).strip() for g in parsed.get("pain_points", []) if str(g).strip()][:4]
        return {
            "summary": str(parsed.get("summary", "")).strip(),
            "pain_points": gaps,
            "fit_score": score,
            "subject": str(parsed.get("subject", "")).strip()[:140],
            "body": _clean_body(str(parsed.get("body", ""))),
        }

    try:
        out = _call(draft_prompt, 0.65)
        if not out:
            return None
        issues = _draft_issues(out["subject"], out["body"])
        if issues:
            critic_prompt = (
                "Rewrite this cold email draft to fix every issue below while keeping the exact facts.\n"
                f"Issues to fix: {', '.join(issues)}\n"
                "Rules: pitch only the one or two services already chosen, claim nothing the facts do not show, "
                "no compliments, no jargon, no greeting, no sign-off, 70-120 words in 3 short paragraphs "
                "separated by \\n\\n.\n"
                f"Current subject: {out['subject']}\n"
                f"Current body:\n{out['body']}\n"
                f"Facts:\n{json.dumps(facts, ensure_ascii=False)}\n"
                'Return JSON: {"subject": str, "body": str}'
            )
            critic = _call(critic_prompt, 0.35)
            if critic and critic["body"]:
                out["subject"] = critic["subject"] or out["subject"]
                out["body"] = critic["body"]
        return out
    except Exception as exc:
        print(f"  [ollama] skipped {rec['business_name']}: {exc}")
        return None


def fetch_places(query: str, limit: int, api_key: str, client: httpx.Client) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    page_token: Optional[str] = None
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": PLACES_FIELD_MASK,
    }
    while len(results) < limit:
        body: dict[str, Any] = {"textQuery": query, "pageSize": min(20, limit - len(results))}
        if page_token:
            body["pageToken"] = page_token
        resp = client.post(PLACES_URL, headers=headers, json=body, timeout=20.0)
        if resp.status_code != 200:
            raise RuntimeError(f"Places API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        for p in data.get("places", []):
            results.append(
                {
                    "place_id": p.get("id"),
                    "business_name": (p.get("displayName") or {}).get("text", "").strip(),
                    "address": p.get("formattedAddress"),
                    "phone": p.get("nationalPhoneNumber"),
                    "website": p.get("websiteUri"),
                    "primary_type": p.get("primaryType"),
                    "business_status": p.get("businessStatus"),
                    "rating": p.get("rating"),
                    "review_count": int(p.get("userRatingCount") or 0),
                    "price_level": p.get("priceLevel"),
                }
            )
        page_token = data.get("nextPageToken")
        if not page_token or not data.get("places"):
            break
        time.sleep(0.5)
    return [r for r in results if r["business_name"]]


def load_csv(path: str, limit: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            name = (row.get("business_name") or row.get("name") or "").strip()
            if not name:
                continue
            rating_raw = (row.get("rating") or "").strip()
            rev_raw = (row.get("review_count") or row.get("reviews") or "").strip()
            rows.append(
                {
                    "place_id": (row.get("place_id") or "").strip() or None,
                    "business_name": name,
                    "address": (row.get("address") or "").strip() or None,
                    "phone": (row.get("phone") or "").strip() or None,
                    "website": (row.get("website") or "").strip() or None,
                    "primary_type": (row.get("primary_type") or row.get("category") or "").strip() or None,
                    "business_status": (row.get("business_status") or "OPERATIONAL").strip(),
                    "rating": float(rating_raw) if rating_raw else None,
                    "review_count": int(float(rev_raw)) if rev_raw else 0,
                    "price_level": (row.get("price_level") or "").strip() or None,
                    "contact_email": (row.get("contact_email") or row.get("email") or "").strip().lower() or None,
                    "notes": (row.get("notes") or "").strip(),
                }
            )
            if len(rows) >= limit:
                break
    return rows


def load_existing_to_enrich(limit: int, redraft: bool = False) -> list[dict[str, Any]]:
    where = (
        "is_demo = 0 AND contact_email IS NOT NULL AND contact_email != '' "
        "AND status NOT IN ('approved','sent','replied','opted_out','bounced','skipped')"
        if redraft
        else "is_demo = 0 AND (summary IS NULL OR summary = '')"
    )
    with get_conn() as conn:
        db_rows = conn.execute(
            f"SELECT * FROM leads WHERE {where} ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in db_rows]


def is_suppressed(conn: Any, email: Optional[str], domain: str) -> bool:
    vals = [v.strip().lower() for v in (email, domain) if v and v.strip()]
    if not vals:
        return False
    placeholders = ",".join("?" for _ in vals)
    row = conn.execute(
        f"SELECT 1 FROM suppression WHERE lower(value) IN ({placeholders}) LIMIT 1",
        vals,
    ).fetchone()
    return row is not None


def find_existing(conn: Any, rec: dict[str, Any]) -> Any:
    if rec.get("place_id"):
        row = conn.execute("SELECT * FROM leads WHERE place_id = ?", (rec["place_id"],)).fetchone()
        if row:
            return row
    if rec.get("domain") and rec["website_type"] == "own_domain":
        row = conn.execute("SELECT * FROM leads WHERE lower(domain) = ?", (rec["domain"],)).fetchone()
        if row:
            return row
    return conn.execute(
        "SELECT * FROM leads WHERE lower(business_name) = ? AND lower(coalesce(address, '')) = ?",
        (rec["business_name"].lower(), (rec.get("address") or "").lower()),
    ).fetchone()


def upsert_lead(conn: Any, rec: dict[str, Any], force_redraft: bool = False) -> str:
    suppressed = is_suppressed(conn, rec.get("contact_email"), rec.get("domain", ""))
    existing = find_existing(conn, rec)

    if suppressed:
        new_status = "opted_out"
    elif rec.get("contact_email") and rec.get("mx_valid") and rec.get("subject") and rec.get("body"):
        new_status = "drafted"
    elif rec.get("contact_email") and rec.get("mx_valid"):
        new_status = "verified"
    elif not rec.get("contact_email"):
        new_status = "no_email"
    else:
        new_status = "new"

    if existing:
        ex = dict(existing)
        status = "opted_out" if suppressed else (ex["status"] if ex["status"] in PROTECTED_STATUSES else new_status)
        email = ex.get("contact_email") or rec.get("contact_email")
        email_source = ex.get("email_source") or rec.get("email_source")
        mx_valid = 1 if (email and check_mx(email.rsplit("@", 1)[-1])) else 0
        if force_redraft and ex["status"] not in PROTECTED_STATUSES and rec.get("subject") and rec.get("body"):
            subject = rec["subject"]
            body = rec["body"]
        else:
            subject = ex.get("subject") or rec.get("subject") or ""
            body = ex.get("body") or rec.get("body") or ""

        conn.execute(
            """
            UPDATE leads SET
                place_id = COALESCE(place_id, ?),
                domain = ?,
                address = COALESCE(?, address),
                phone = COALESCE(?, phone),
                website = COALESCE(?, website),
                website_type = ?,
                primary_type = COALESCE(?, primary_type),
                business_status = COALESCE(?, business_status),
                rating = COALESCE(?, rating),
                review_count = ?,
                price_level = COALESCE(?, price_level),
                location_count_seen = MAX(location_count_seen, ?),
                has_ios_app = ?,
                ios_app_url = ?,
                has_android_app = ?,
                android_app_url = ?,
                tech_signals = ?,
                socials_json = ?,
                scale_tier = ?,
                digital_gap_bucket = ?,
                contact_email = ?,
                email_source = ?,
                mx_valid = ?,
                summary = ?,
                pain_points = ?,
                fit_score = ?,
                subject = ?,
                body = ?,
                status = ?,
                updated_at = CURRENT_TIMESTAMP,
                last_refreshed_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                rec.get("place_id"),
                rec["domain"],
                rec.get("address"),
                rec.get("phone"),
                rec.get("website"),
                rec["website_type"],
                rec.get("primary_type"),
                rec.get("business_status"),
                rec.get("rating"),
                rec.get("review_count", 0),
                rec.get("price_level"),
                rec.get("location_count_seen", 1),
                int(rec["has_ios_app"]),
                rec.get("ios_app_url"),
                int(rec["has_android_app"]),
                rec.get("android_app_url"),
                json.dumps(rec["tech_signals"]),
                json.dumps(rec["socials_json"]),
                rec["scale_tier"],
                rec["digital_gap_bucket"],
                email,
                email_source,
                mx_valid,
                rec["summary"],
                json.dumps(rec["pain_points"]),
                rec["fit_score"],
                subject,
                body,
                status,
                ex["id"],
            ),
        )
        return "updated"

    conn.execute(
        """
        INSERT INTO leads (
            place_id, domain, business_name, address, phone, website, website_type,
            primary_type, business_status, rating, review_count, price_level,
            location_count_seen, has_ios_app, ios_app_url, has_android_app, android_app_url,
            tech_signals, socials_json, scale_tier, digital_gap_bucket,
            contact_email, email_source, mx_valid, summary, pain_points, fit_score,
            subject, body, notes, status, is_demo, last_refreshed_at
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, 0, CURRENT_TIMESTAMP
        )
        """,
        (
            rec.get("place_id"),
            rec["domain"],
            rec["business_name"],
            rec.get("address"),
            rec.get("phone"),
            rec.get("website"),
            rec["website_type"],
            rec.get("primary_type"),
            rec.get("business_status"),
            rec.get("rating"),
            rec.get("review_count", 0),
            rec.get("price_level"),
            rec.get("location_count_seen", 1),
            int(rec["has_ios_app"]),
            rec.get("ios_app_url"),
            int(rec["has_android_app"]),
            rec.get("android_app_url"),
            json.dumps(rec["tech_signals"]),
            json.dumps(rec["socials_json"]),
            rec["scale_tier"],
            rec["digital_gap_bucket"],
            rec.get("contact_email"),
            rec.get("email_source"),
            int(rec["mx_valid"]),
            rec["summary"],
            json.dumps(rec["pain_points"]),
            rec["fit_score"],
            rec.get("subject", ""),
            rec.get("body", ""),
            rec.get("notes", ""),
            new_status,
        ),
    )
    return "inserted"


def main() -> None:
    parser = argparse.ArgumentParser(description="Discover and enrich leads into leadgen.db")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--query", help='Google Places text query, e.g. "HVAC in Astoria, NY"')
    src.add_argument("--csv", dest="csv_path", help="Path to CSV with business_name column")
    src.add_argument("--enrich-existing", action="store_true", help="Enrich real leads missing a summary")
    parser.add_argument("--limit", type=int, default=20, help="Max leads to process (default: 20)")
    parser.add_argument("--no-llm", action="store_true", help="Skip Ollama and use heuristic scoring only")
    parser.add_argument("--no-crawl", action="store_true", help="Skip crawling business websites")
    parser.add_argument("--require-email", action="store_true", help="Skip saving leads without an email")
    parser.add_argument("--redraft", action="store_true", help="Overwrite existing unsent drafts")
    parser.add_argument("--model", default=os.getenv("OLLAMA_MODEL", "qwen3.5:9b"))
    args = parser.parse_args()

    init_db()
    ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434")

    with httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=10.0) as client:
        if args.query:
            api_key = os.getenv("GOOGLE_PLACES_API_KEY", "").strip()
            if not api_key:
                sys.exit("Missing GOOGLE_PLACES_API_KEY in .env")
            print(f"Searching Google Places for: {args.query!r} (limit={args.limit})")
            raw_leads = fetch_places(args.query, args.limit, api_key, client)
        elif args.csv_path:
            print(f"Loading CSV: {args.csv_path}")
            raw_leads = load_csv(args.csv_path, args.limit)
        else:
            raw_leads = load_existing_to_enrich(args.limit, redraft=args.redraft)
            print(f"Found {len(raw_leads)} existing lead(s) to enrich")

        if not raw_leads:
            print("Nothing to process.")
            return

        use_llm = (not args.no_llm) and check_ollama(ollama_url, args.model, client)
        if use_llm:
            print(f"[ollama] Using {args.model} at {ollama_url}")

        # Count duplicate names in this batch to spot multi-location businesses
        name_counts: dict[str, int] = {}
        for r in raw_leads:
            k = r["business_name"].lower().strip()
            name_counts[k] = name_counts.get(k, 0) + 1

        counts = {"inserted": 0, "updated": 0, "skipped": 0}
        for idx, raw in enumerate(raw_leads, start=1):
            url = normalize_url(raw.get("website"))
            website_type, domain = classify_website(url)
            print(f"[{idx}/{len(raw_leads)}] {raw['business_name']} ({website_type})")

            crawl: dict[str, Any] = {
                "tech_signals": [],
                "socials_json": {},
                "has_ios_app": False,
                "ios_app_url": None,
                "has_android_app": False,
                "android_app_url": None,
                "contact_email": None,
                "email_source": None,
                "page_text": "",
            }
            if website_type == "social_only" and url:
                host = urlparse(url).netloc.lower().removeprefix("www.")
                for sdom, sname in SOCIAL_DOMAINS.items():
                    if _host_matches(host, sdom):
                        crawl["socials_json"][sname] = url
                        break
            elif website_type == "own_domain" and url and not args.no_crawl:
                crawl = crawl_site(url, domain, client)
                time.sleep(0.3)

            email = (raw.get("contact_email") or crawl["contact_email"] or "").strip().lower() or None
            if not email and args.require_email:
                counts["skipped"] += 1
                print("    -> skipped (no email)")
                continue
            email_source = "csv" if (raw.get("contact_email") and args.csv_path) else crawl["email_source"]
            mx_valid = check_mx(email.rsplit("@", 1)[-1]) if (email and "@" in email) else False

            loc_count = name_counts.get(raw["business_name"].lower().strip(), 1)
            has_app = bool(crawl["has_ios_app"] or crawl["has_android_app"])
            rec: dict[str, Any] = {
                **raw,
                "website": url,
                "website_type": website_type,
                "domain": domain,
                "location_count_seen": loc_count,
                "tech_signals": crawl["tech_signals"],
                "socials_json": crawl["socials_json"],
                "has_ios_app": crawl["has_ios_app"],
                "ios_app_url": crawl["ios_app_url"],
                "has_android_app": crawl["has_android_app"],
                "android_app_url": crawl["android_app_url"],
                "contact_email": email,
                "email_source": email_source,
                "mx_valid": mx_valid,
                "scale_tier": compute_scale_tier(int(raw.get("review_count") or 0), loc_count),
                "digital_gap_bucket": compute_gap_bucket(website_type, crawl["tech_signals"], has_app),
                "subject": "",
                "body": "",
            }

            h_score, h_gaps, h_summary = heuristic_audit(rec)
            rec["fit_score"] = h_score
            rec["pain_points"] = h_gaps
            rec["summary"] = h_summary

            if use_llm and email:
                llm_out = ollama_audit_and_draft(rec, crawl["page_text"], ollama_url, args.model, client)
                if llm_out:
                    if llm_out["summary"]:
                        rec["summary"] = llm_out["summary"]
                    if llm_out["pain_points"]:
                        rec["pain_points"] = llm_out["pain_points"]
                    rec["fit_score"] = llm_out["fit_score"]
                    rec["subject"] = llm_out["subject"]
                    rec["body"] = llm_out["body"]

            with get_conn() as conn:
                action = upsert_lead(conn, rec, force_redraft=args.redraft)
            counts[action] += 1
            print(
                f"    -> {action} | email={email or 'none'} (mx={mx_valid}) | "
                f"fit={rec['fit_score']} | tech={rec['tech_signals'] or '-'}"
            )

    print(f"\nDone. Inserted: {counts['inserted']}, Updated: {counts['updated']}, Skipped: {counts['skipped']}")


if __name__ == "__main__":
    main()

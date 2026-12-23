"""Let Qwen pick business types to target, then run discovery on searches not tried before."""
import argparse
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

import httpx
from dotenv import load_dotenv

from db import get_conn, init_db

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

# Edit these to change where you prospect.
AREAS = [
    "Astoria, Queens", "Long Island City, Queens", "Jackson Heights, Queens",
    "Flushing, Queens", "Forest Hills, Queens", "Jamaica, Queens",
    "Williamsburg, Brooklyn", "Bay Ridge, Brooklyn",
]
# Used if Ollama is unavailable or returns nothing new.
FALLBACK = [
    "HVAC contractor", "plumber", "roofing contractor", "dental office", "physical therapy clinic",
    "med spa", "auto repair shop", "property management company", "tutoring center",
    "cleaning service", "moving company", "veterinary clinic", "catering company",
]


def ask_qwen(tried: list[str], n: int) -> list[str]:
    prompt = (
        "Omnas Labs sells business automation, CRM, websites, custom apps and AI tools to small local "
        f"businesses in New York City. List {n} kinds of business likely to benefit and able to pay: "
        "ones with many calls, bookings, quotes or repeat customers, usually owner-run, not big chains. "
        "Use short Google Maps search terms. Do not include any of these: "
        f"{', '.join(tried) or 'none'}.\n"
        'Return only JSON: {"types": [str]}'
    )
    try:
        r = httpx.post(
            f"{os.getenv('OLLAMA_URL', 'http://localhost:11434').rstrip('/')}/api/generate",
            json={"model": os.getenv("OLLAMA_MODEL", "qwen3.5:9b"), "prompt": prompt,
                  "think": False, "stream": False, "options": {"temperature": 0.9}},
            timeout=300.0,
        )
        r.raise_for_status()
        match = re.search(r"\{.*\}", r.json().get("response", ""), re.DOTALL)
        types = json.loads(match.group(0))["types"] if match else []
        return [t.strip() for t in types if isinstance(t, str) and 2 < len(t.strip()) < 50]
    except Exception as exc:
        print(f"Qwen unavailable ({exc}); using the built-in list.")
        return []


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--searches", type=int, default=3, help="new searches per run (default 3)")
    p.add_argument("--limit", type=int, default=10, help="businesses per search (default 10)")
    p.add_argument("--dry-run", action="store_true", help="only show the searches")
    args = p.parse_args()

    init_db()
    with get_conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS searches (query TEXT PRIMARY KEY, category TEXT, "
                  "created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        rows = c.execute("SELECT query, category FROM searches").fetchall()
    done = {r["query"].lower() for r in rows}
    tried = sorted({r["category"].lower() for r in rows})

    fresh = [t for t in dict.fromkeys(ask_qwen(tried, args.searches * 2)) if t.lower() not in tried]
    random.shuffle(FALLBACK)
    picks = []
    for category in fresh + FALLBACK:
        if len(picks) >= args.searches:
            break
        areas = [a for a in AREAS if f"{category} in {a}".lower() not in done]
        if areas and category.lower() not in [c.lower() for c, _ in picks]:
            picks.append((category, f"{category} in {random.choice(areas)}"))

    for category, query in picks:
        print(f"== {query}", flush=True)
        if args.dry_run:
            continue
        result = subprocess.run(
            [sys.executable, str(ROOT / "discover_and_enrich.py"), "--query", query,
             "--limit", str(args.limit)], cwd=ROOT,
        )
        if result.returncode == 0:
            with get_conn() as c:
                c.execute("INSERT OR IGNORE INTO searches (query, category) VALUES (?, ?)", (query, category))


if __name__ == "__main__":
    main()

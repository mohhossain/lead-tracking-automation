import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "leadgen.db"

VALID_STATUSES = (
    "new",
    "verified",
    "no_email",
    "drafted",
    "approved",
    "sent",
    "replied",
    "opted_out",
    "bounced",
    "skipped",
)

def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn

def init_db() -> None:
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                place_id TEXT UNIQUE,
                domain TEXT,
                business_name TEXT NOT NULL,
                address TEXT,
                phone TEXT,
                website TEXT,
                website_type TEXT NOT NULL DEFAULT 'none',
                -- none | social_only | platform_page | own_domain
                primary_type TEXT,
                business_status TEXT DEFAULT 'OPERATIONAL',
                rating REAL,
                review_count INTEGER DEFAULT 0,
                price_level TEXT,
                location_count_seen INTEGER DEFAULT 1,
                has_ios_app INTEGER DEFAULT 0,
                ios_app_url TEXT,
                has_android_app INTEGER DEFAULT 0,
                android_app_url TEXT,
                tech_signals TEXT DEFAULT '[]',
                socials_json TEXT DEFAULT '{}',
                scale_tier TEXT DEFAULT 'micro',
                -- micro | small | established | large_or_multi
                digital_gap_bucket TEXT DEFAULT 'no_site',
                -- no_site | social_or_platform_only | site_no_app_or_booking | established_digital
                contact_email TEXT,
                email_source TEXT,
                mx_valid INTEGER DEFAULT 0,
                summary TEXT DEFAULT '',
                pain_points TEXT DEFAULT '[]',
                fit_score INTEGER DEFAULT 0,
                subject TEXT DEFAULT '',
                body TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'new',
                message_id TEXT,
                last_error TEXT,
                is_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                last_refreshed_at TEXT DEFAULT CURRENT_TIMESTAMP,
                sent_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
            CREATE INDEX IF NOT EXISTS idx_leads_fit_score ON leads(fit_score DESC);
            CREATE INDEX IF NOT EXISTS idx_leads_scale_tier ON leads(scale_tier);

            CREATE TABLE IF NOT EXISTS suppression (
                value TEXT PRIMARY KEY,
                reason TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)

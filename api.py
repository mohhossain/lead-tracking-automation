from contextlib import asynccontextmanager
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any, List, Literal, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from db import VALID_STATUSES, get_conn, init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Omnas Labs Lead Tracker API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
        "http://localhost:4000",
        "http://127.0.0.1:4000",
        "http://localhost:4001",
        "http://127.0.0.1:4001",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SORT_COLUMNS = {
    "fit_score": "fit_score",
    "review_count": "review_count",
    "rating": "rating",
    "business_name": "business_name COLLATE NOCASE",
    "created_at": "created_at",
    "updated_at": "updated_at",
    "sent_at": "sent_at",
}

VALID_WEBSITE_TYPES = ("none", "social_only", "platform_page", "own_domain")
VALID_SCALE_TIERS = ("micro", "small", "established", "large_or_multi")


def _parse_json(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return fallback


def serialize_lead(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["has_ios_app"] = bool(d.get("has_ios_app"))
    d["has_android_app"] = bool(d.get("has_android_app"))
    d["mx_valid"] = bool(d.get("mx_valid"))
    d["is_demo"] = bool(d.get("is_demo"))
    d["tech_signals"] = _parse_json(d.get("tech_signals"), [])
    d["socials_json"] = _parse_json(d.get("socials_json"), {})
    d["pain_points"] = _parse_json(d.get("pain_points"), [])
    return d


def make_drafts() -> None:
    root = Path(__file__).resolve().parent
    (root / "logs").mkdir(exist_ok=True)
    with open(root / "logs" / "outreach.log", "a") as log:
        subprocess.run([sys.executable, str(root / "outreach.py"), "draft"], cwd=root,
                       stdin=subprocess.DEVNULL, stdout=log, stderr=log)


class LeadCreate(BaseModel):
    business_name: str = Field(..., min_length=1)
    domain: Optional[str] = ""
    address: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    website_type: str = "none"
    primary_type: Optional[str] = None
    scale_tier: str = "micro"
    contact_email: Optional[str] = None
    fit_score: int = Field(default=0, ge=0, le=10)
    notes: str = ""
    status: str = "new"


class LeadUpdate(BaseModel):
    business_name: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    contact_email: Optional[str] = None
    mx_valid: Optional[bool] = None
    fit_score: Optional[int] = Field(default=None, ge=0, le=10)
    scale_tier: Optional[str] = None
    subject: Optional[str] = None
    body: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None


class BulkStatusUpdate(BaseModel):
    ids: List[int] = Field(..., min_length=1)
    status: str


class SuppressionCreate(BaseModel):
    value: str = Field(..., min_length=3)
    reason: str = "manual"
    update_matching_leads: bool = True


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/stats")
def get_stats(include_demo: bool = True) -> dict[str, Any]:
    where = "" if include_demo else "WHERE is_demo = 0"
    with get_conn() as conn:
        status_rows = conn.execute(
            f"SELECT status, COUNT(*) AS n FROM leads {where} GROUP BY status"
        ).fetchall()
        by_status = {s: 0 for s in VALID_STATUSES}
        for r in status_rows:
            by_status[r["status"]] = r["n"]

        agg = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN contact_email IS NOT NULL AND contact_email != '' AND mx_valid = 1 THEN 1 ELSE 0 END) AS emailable,
                SUM(CASE WHEN contact_email IS NULL OR contact_email = '' THEN 1 ELSE 0 END) AS missing_email,
                SUM(CASE WHEN has_ios_app = 1 OR has_android_app = 1 THEN 1 ELSE 0 END) AS has_app,
                SUM(CASE WHEN website_type = 'none' THEN 1 ELSE 0 END) AS no_site,
                ROUND(AVG(NULLIF(fit_score, 0)), 1) AS avg_fit_score
            FROM leads {where}
            """
        ).fetchone()

        demo_count = conn.execute("SELECT COUNT(*) FROM leads WHERE is_demo = 1").fetchone()[0]

    return {
        "total": agg["total"] or 0,
        "emailable": agg["emailable"] or 0,
        "missing_email": agg["missing_email"] or 0,
        "has_app": agg["has_app"] or 0,
        "no_site": agg["no_site"] or 0,
        "avg_fit_score": agg["avg_fit_score"] or 0.0,
        "demo_count": demo_count,
        "by_status": by_status,
    }


@app.get("/leads")
def list_leads(
    q: Optional[str] = None,
    status: Optional[str] = None,
    website_type: Optional[str] = None,
    scale_tier: Optional[str] = None,
    digital_gap_bucket: Optional[str] = None,
    has_email: Optional[bool] = None,
    has_app: Optional[bool] = None,
    min_fit: Optional[int] = Query(default=None, ge=0, le=10),
    max_fit: Optional[int] = Query(default=None, ge=0, le=10),
    min_reviews: Optional[int] = Query(default=None, ge=0),
    max_reviews: Optional[int] = Query(default=None, ge=0),
    include_demo: bool = True,
    sort_by: str = "fit_score",
    sort_dir: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=500, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []

    if not include_demo:
        clauses.append("is_demo = 0")

    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            "(business_name LIKE ? OR domain LIKE ? OR contact_email LIKE ? OR address LIKE ? OR primary_type LIKE ?)"
        )
        params.extend([like, like, like, like, like])

    if status:
        statuses = [s.strip() for s in status.split(",") if s.strip()]
        invalid = [s for s in statuses if s not in VALID_STATUSES]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Invalid status: {invalid}")
        placeholders = ",".join("?" for _ in statuses)
        clauses.append(f"status IN ({placeholders})")
        params.extend(statuses)

    if website_type:
        clauses.append("website_type = ?")
        params.append(website_type)

    if scale_tier:
        clauses.append("scale_tier = ?")
        params.append(scale_tier)

    if digital_gap_bucket:
        clauses.append("digital_gap_bucket = ?")
        params.append(digital_gap_bucket)

    if has_email is True:
        clauses.append("contact_email IS NOT NULL AND contact_email != ''")
    elif has_email is False:
        clauses.append("(contact_email IS NULL OR contact_email = '')")

    if has_app is True:
        clauses.append("(has_ios_app = 1 OR has_android_app = 1)")
    elif has_app is False:
        clauses.append("(has_ios_app = 0 AND has_android_app = 0)")

    if min_fit is not None:
        clauses.append("fit_score >= ?")
        params.append(min_fit)
    if max_fit is not None:
        clauses.append("fit_score <= ?")
        params.append(max_fit)

    if min_reviews is not None:
        clauses.append("review_count >= ?")
        params.append(min_reviews)
    if max_reviews is not None:
        clauses.append("review_count <= ?")
        params.append(max_reviews)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_col = SORT_COLUMNS.get(sort_by)
    if not order_col:
        raise HTTPException(status_code=400, detail=f"Invalid sort_by: {sort_by}")
    direction = "ASC" if sort_dir == "asc" else "DESC"

    with get_conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM leads {where_sql}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT * FROM leads
            {where_sql}
            ORDER BY CASE WHEN contact_email IS NOT NULL AND contact_email != '' AND mx_valid = 1 THEN 0 WHEN contact_email IS NOT NULL AND contact_email != '' THEN 1 ELSE 2 END, {order_col} {direction}, id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    return {
        "total": total,
        "count": len(rows),
        "leads": [serialize_lead(r) for r in rows],
    }


@app.get("/leads/{lead_id}")
def get_lead(lead_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Lead not found")
    return serialize_lead(row)


@app.post("/leads", status_code=201)
def create_lead(payload: LeadCreate) -> dict[str, Any]:
    if payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status: {payload.status}")
    if payload.website_type not in VALID_WEBSITE_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid website_type: {payload.website_type}")
    if payload.scale_tier not in VALID_SCALE_TIERS:
        raise HTTPException(status_code=400, detail=f"Invalid scale_tier: {payload.scale_tier}")

    email = payload.contact_email.strip().lower() if payload.contact_email else None
    domain = (payload.domain or "").strip().lower().removeprefix("www.")

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO leads (
                domain, business_name, address, phone, website, website_type,
                primary_type, scale_tier, contact_email, fit_score, notes, status, is_demo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                domain,
                payload.business_name.strip(),
                payload.address,
                payload.phone,
                payload.website,
                payload.website_type,
                payload.primary_type,
                payload.scale_tier,
                email,
                payload.fit_score,
                payload.notes,
                payload.status,
            ),
        )
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (cur.lastrowid,)).fetchone()
    return serialize_lead(row)


@app.patch("/leads/{lead_id}")
def update_lead(lead_id: int, payload: LeadUpdate, tasks: BackgroundTasks) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    if "status" in updates and updates["status"] not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status: {updates['status']}")
    if "scale_tier" in updates and updates["scale_tier"] not in VALID_SCALE_TIERS:
        raise HTTPException(status_code=400, detail=f"Invalid scale_tier: {updates['scale_tier']}")

    if "contact_email" in updates:
        val = updates["contact_email"]
        updates["contact_email"] = val.strip().lower() if val and val.strip() else None
    if "mx_valid" in updates:
        updates["mx_valid"] = 1 if updates["mx_valid"] else 0

    set_parts = [f"{col} = ?" for col in updates.keys()]
    set_parts.append("updated_at = CURRENT_TIMESTAMP")
    values = list(updates.values()) + [lead_id]

    with get_conn() as conn:
        cur = conn.execute(f"UPDATE leads SET {', '.join(set_parts)} WHERE id = ?", values)
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Lead not found")
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    tasks.add_task(make_drafts)
    return serialize_lead(row)


@app.post("/leads/bulk-status")
def bulk_update_status(payload: BulkStatusUpdate, tasks: BackgroundTasks) -> dict[str, Any]:
    if payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status: {payload.status}")

    placeholders = ",".join("?" for _ in payload.ids)
    with get_conn() as conn:
        cur = conn.execute(
            f"UPDATE leads SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id IN ({placeholders})",
            [payload.status, *payload.ids],
        )
    tasks.add_task(make_drafts)
    return {"updated": cur.rowcount, "status": payload.status}


@app.delete("/leads/demo")
def delete_demo_leads() -> dict[str, int]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM leads WHERE is_demo = 1")
    return {"deleted": cur.rowcount}


@app.delete("/leads/{lead_id}")
def delete_lead(lead_id: int) -> dict[str, int]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Lead not found")
    return {"deleted": lead_id}


@app.get("/suppression")
def list_suppression() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM suppression ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


@app.post("/suppression", status_code=201)
def add_suppression(payload: SuppressionCreate) -> dict[str, Any]:
    val = payload.value.strip().lower()
    updated_leads = 0
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO suppression (value, reason) VALUES (?, ?)",
            (val, payload.reason.strip() or "manual"),
        )
        if payload.update_matching_leads:
            cur = conn.execute(
                """
                UPDATE leads
                SET status = 'opted_out', updated_at = CURRENT_TIMESTAMP
                WHERE lower(contact_email) = ? OR lower(domain) = ?
                """,
                (val, val),
            )
            updated_leads = cur.rowcount
    return {"value": val, "reason": payload.reason, "updated_leads": updated_leads}


@app.delete("/suppression/{value:path}")
def remove_suppression(value: str) -> dict[str, str]:
    val = value.strip().lower()
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM suppression WHERE value = ?", (val,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Suppression entry not found")
    return {"deleted": val}

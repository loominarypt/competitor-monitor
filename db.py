"""SQLite storage for competitor monitor."""
import csv
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = Path(__file__).parent / "schema.sql"


@contextmanager
def conn(db_path: str):
    c = sqlite3.connect(db_path)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db(db_path: str):
    with conn(db_path) as c:
        c.executescript(SCHEMA.read_text())


def list_competitors(csv_path: str):
    with open(csv_path) as f:
        for row in csv.DictReader(f):
            yield row["domain"], row["url"]


def save_snapshot(db_path: str, domain: str, fetched_at: str, result: dict):
    with conn(db_path) as c:
        c.execute(
            """
            INSERT OR REPLACE INTO snapshots
              (domain, fetched_at, status, html_hash, pricing_text, screenshot_path, error)
            VALUES (?, ?, 'ok', ?, ?, ?, NULL)
            """,
            (
                domain,
                fetched_at,
                result["html_hash"],
                result.get("pricing_text"),
                result.get("screenshot_path"),
            ),
        )


def mark_failure(db_path: str, domain: str, error: str):
    now = datetime.now(timezone.utc).isoformat()
    with conn(db_path) as c:
        row = c.execute(
            "SELECT attempt_count FROM failed_runs WHERE domain = ? ORDER BY id DESC LIMIT 1",
            (domain,),
        ).fetchone()
        attempts = (row["attempt_count"] if row else 0) + 1
        needs_attention = 1 if attempts >= 3 else 0
        c.execute(
            """
            INSERT INTO failed_runs (domain, attempted_at, attempt_count, last_error, needs_attention)
            VALUES (?, ?, ?, ?, ?)
            """,
            (domain, now, attempts, error, needs_attention),
        )


def get_latest_two_snapshots(db_path: str, domain: str):
    with conn(db_path) as c:
        rows = c.execute(
            """
            SELECT * FROM snapshots
            WHERE domain = ? AND status = 'ok'
            ORDER BY fetched_at DESC
            LIMIT 2
            """,
            (domain,),
        ).fetchall()
        return [dict(r) for r in rows]


def save_diff(db_path: str, domain: str, date_from: str, date_to: str, verdict: dict):
    with conn(db_path) as c:
        c.execute(
            """
            INSERT INTO diffs (domain, date_from, date_to, meaningful, category, summary, notified)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            (
                domain,
                date_from,
                date_to,
                1 if verdict.get("meaningful") else 0,
                verdict.get("category"),
                verdict.get("summary"),
            ),
        )


def list_unnotified_diffs(db_path: str, meaningful_only: bool = True):
    q = "SELECT * FROM diffs WHERE notified = 0"
    if meaningful_only:
        q += " AND meaningful = 1"
    q += " ORDER BY id ASC"
    with conn(db_path) as c:
        return [dict(r) for r in c.execute(q).fetchall()]


def mark_notified(db_path: str, diff_id: int):
    with conn(db_path) as c:
        c.execute("UPDATE diffs SET notified = 1 WHERE id = ?", (diff_id,))


def get_attention_list(db_path: str):
    with conn(db_path) as c:
        rows = c.execute(
            """
            SELECT domain,
                   MAX(attempted_at) AS last_attempt,
                   MAX(attempt_count) AS attempts,
                   last_error
            FROM failed_runs
            WHERE needs_attention = 1
            GROUP BY domain
            """
        ).fetchall()
        return [dict(r) for r in rows]

CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    status TEXT NOT NULL,
    html_hash TEXT,
    pricing_text TEXT,
    screenshot_path TEXT,
    error TEXT,
    UNIQUE(domain, fetched_at)
);

CREATE INDEX IF NOT EXISTS idx_snapshots_domain ON snapshots(domain, fetched_at DESC);

CREATE TABLE IF NOT EXISTS diffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    date_from TEXT NOT NULL,
    date_to TEXT NOT NULL,
    meaningful INTEGER NOT NULL,
    category TEXT,
    summary TEXT,
    notified INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS failed_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    attempted_at TEXT NOT NULL,
    attempt_count INTEGER NOT NULL,
    last_error TEXT,
    needs_attention INTEGER DEFAULT 0
);

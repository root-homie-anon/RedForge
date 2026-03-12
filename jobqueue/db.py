"""
RedForge SQLite queue — schema, state transitions, and all read/write operations.

States: scored → queued | flagged → in_production → ready → published | rejected
"""

import sqlite3
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager

# Valid states and allowed transitions
STATES = {"scored", "queued", "flagged", "in_production", "ready", "published", "rejected"}
TRANSITIONS = {
    "scored": {"queued", "flagged"},
    "flagged": {"queued", "rejected"},
    "queued": {"in_production"},
    "in_production": {"ready"},
    "ready": {"published"},
}

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "redforge.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reddit_id TEXT UNIQUE NOT NULL,
    subreddit TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    author TEXT,
    permalink TEXT,
    media_url TEXT,
    media_type TEXT,
    created_utc REAL,

    -- scoring
    score INTEGER,
    upvote_ratio REAL,
    num_comments INTEGER,
    cross_posts INTEGER DEFAULT 0,
    viral_score REAL,
    score_breakdown TEXT,  -- JSON dict of individual factor scores

    -- classification
    category TEXT,
    category_confidence REAL,

    -- production
    narration_script TEXT,
    narration_context TEXT,
    tts_audio_path TEXT,
    video_path TEXT,
    thumbnail_path TEXT,

    -- youtube metadata
    youtube_title TEXT,
    youtube_description TEXT,
    youtube_tags TEXT,       -- JSON list
    youtube_video_id TEXT,

    -- review (flagged posts)
    flag_reason TEXT,
    review_direction TEXT,   -- human-provided direction from portal

    -- state
    state TEXT NOT NULL DEFAULT 'scored',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS state_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES posts(id),
    from_state TEXT,
    to_state TEXT NOT NULL,
    timestamp TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    note TEXT
);

CREATE INDEX IF NOT EXISTS idx_posts_state ON posts(state);
CREATE INDEX IF NOT EXISTS idx_posts_reddit_id ON posts(reddit_id);
CREATE INDEX IF NOT EXISTS idx_posts_category ON posts(category);
CREATE INDEX IF NOT EXISTS idx_state_log_post_id ON state_log(post_id);
"""


def _db_path() -> Path:
    try:
        from config.settings import settings
        return Path(settings.DB_PATH)
    except Exception:
        return DEFAULT_DB_PATH


@contextmanager
def get_conn(db_path: Path | None = None):
    """Yield a SQLite connection with WAL mode and foreign keys enabled."""
    path = db_path or _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None):
    """Create tables and indexes."""
    with get_conn(db_path) as conn:
        conn.executescript(SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Write operations
# ---------------------------------------------------------------------------

def insert_post(data: dict, db_path: Path | None = None) -> int:
    """Insert a new post. Returns the row id. Ignores duplicates by reddit_id."""
    fields = [
        "reddit_id", "subreddit", "title", "url", "author", "permalink",
        "media_url", "media_type", "created_utc", "score", "upvote_ratio",
        "num_comments", "cross_posts", "viral_score", "score_breakdown",
        "category", "category_confidence", "state", "flag_reason",
    ]
    present = {k: v for k, v in data.items() if k in fields and v is not None}

    # Serialize JSON fields
    for json_field in ("score_breakdown", "youtube_tags"):
        if json_field in present and not isinstance(present[json_field], str):
            present[json_field] = json.dumps(present[json_field])

    cols = ", ".join(present.keys())
    placeholders = ", ".join(["?"] * len(present))
    values = list(present.values())

    with get_conn(db_path) as conn:
        cur = conn.execute(
            f"INSERT OR IGNORE INTO posts ({cols}) VALUES ({placeholders})",
            values,
        )
        if cur.lastrowid and cur.rowcount > 0:
            conn.execute(
                "INSERT INTO state_log (post_id, to_state, note) VALUES (?, ?, ?)",
                (cur.lastrowid, present.get("state", "scored"), "initial insert"),
            )
        return cur.lastrowid


def transition(post_id: int, to_state: str, note: str | None = None, db_path: Path | None = None):
    """Move a post to a new state. Validates the transition is allowed."""
    if to_state not in STATES:
        raise ValueError(f"Invalid state: {to_state}")

    with get_conn(db_path) as conn:
        row = conn.execute("SELECT state FROM posts WHERE id = ?", (post_id,)).fetchone()
        if row is None:
            raise ValueError(f"Post {post_id} not found")

        from_state = row["state"]
        allowed = TRANSITIONS.get(from_state, set())
        if to_state not in allowed:
            raise ValueError(f"Cannot transition from '{from_state}' to '{to_state}'. Allowed: {allowed}")

        now = _now()
        conn.execute(
            "UPDATE posts SET state = ?, updated_at = ? WHERE id = ?",
            (to_state, now, post_id),
        )
        conn.execute(
            "INSERT INTO state_log (post_id, from_state, to_state, timestamp, note) VALUES (?, ?, ?, ?, ?)",
            (post_id, from_state, to_state, now, note),
        )


def update_post(post_id: int, data: dict, db_path: Path | None = None):
    """Update arbitrary fields on a post (does NOT change state — use transition())."""
    if not data:
        return
    data = dict(data)
    data.pop("id", None)
    data.pop("state", None)  # state changes go through transition()

    for json_field in ("score_breakdown", "youtube_tags"):
        if json_field in data and not isinstance(data[json_field], str):
            data[json_field] = json.dumps(data[json_field])

    data["updated_at"] = _now()
    set_clause = ", ".join(f"{k} = ?" for k in data.keys())
    values = list(data.values()) + [post_id]

    with get_conn(db_path) as conn:
        conn.execute(f"UPDATE posts SET {set_clause} WHERE id = ?", values)


# ---------------------------------------------------------------------------
# Read operations
# ---------------------------------------------------------------------------

def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    for json_field in ("score_breakdown", "youtube_tags"):
        if d.get(json_field) and isinstance(d[json_field], str):
            try:
                d[json_field] = json.loads(d[json_field])
            except json.JSONDecodeError:
                pass
    return d


def get_post(post_id: int, db_path: Path | None = None) -> dict | None:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        return _row_to_dict(row)


def get_post_by_reddit_id(reddit_id: str, db_path: Path | None = None) -> dict | None:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM posts WHERE reddit_id = ?", (reddit_id,)).fetchone()
        return _row_to_dict(row)


def get_posts_by_state(state: str, limit: int = 50, db_path: Path | None = None) -> list[dict]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM posts WHERE state = ? ORDER BY viral_score DESC, created_at ASC LIMIT ?",
            (state, limit),
        ).fetchall()
        return [_row_to_dict(r) for r in rows]


def get_queue(limit: int = 50, db_path: Path | None = None) -> list[dict]:
    """Get posts ready for production (state = 'queued'), highest viral score first."""
    return get_posts_by_state("queued", limit, db_path)


def get_flagged(limit: int = 50, db_path: Path | None = None) -> list[dict]:
    """Get posts awaiting human review."""
    return get_posts_by_state("flagged", limit, db_path)


def get_ready(limit: int = 50, db_path: Path | None = None) -> list[dict]:
    """Get posts ready for publishing."""
    return get_posts_by_state("ready", limit, db_path)


def get_state_log(post_id: int, db_path: Path | None = None) -> list[dict]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM state_log WHERE post_id = ? ORDER BY timestamp ASC",
            (post_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_stats(db_path: Path | None = None) -> dict:
    """Return count of posts per state."""
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT state, COUNT(*) as count FROM posts GROUP BY state").fetchall()
        return {r["state"]: r["count"] for r in rows}


def post_exists(reddit_id: str, db_path: Path | None = None) -> bool:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT 1 FROM posts WHERE reddit_id = ?", (reddit_id,)).fetchone()
        return row is not None


# ---------------------------------------------------------------------------
# CLI init
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if "--init" in sys.argv:
        path = None
        for i, arg in enumerate(sys.argv):
            if arg == "--db" and i + 1 < len(sys.argv):
                path = Path(sys.argv[i + 1])
        init_db(path)
        print(f"Database initialized at {path or _db_path()}")
    else:
        print("Usage: python queue/db.py --init [--db /path/to/db]")

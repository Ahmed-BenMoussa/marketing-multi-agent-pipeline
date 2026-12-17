"""
A lightweight, queryable index of posts -- for the "Publications" sidebar
feature (list every past post, filter/sort by status).

The LangGraph checkpointer (see api/services/pipeline_trigger_service.py)
remains the single SOURCE OF TRUTH for any one post's detailed state --
this module does NOT duplicate that. What the checkpointer can't do
cheaply is answer "list every post for this client, optionally filtered
by status" (it's keyed by thread_id, one post at a time). This table is
just a mirror, kept in sync by pipeline_trigger_service at the few points
where a post's status actually changes, purely so the desktop app has
something fast and filterable to query.

If this index and the checkpoint ever disagree, the checkpoint wins --
GET /posts/{post_id}/status (unchanged) always reads the checkpoint
directly, never this table.
"""

import sqlite3
from datetime import datetime, timezone

from utils.logger import get_logger

logger = get_logger("PostsStore")

DB_PATH = "posts_store.db"

# The handful of coarse states the "Publications" UI filters/displays by.
# Mapped from the finer-grained pipeline status in pipeline_trigger_service.
DISPLAY_STATUSES = ["en_cours", "en_attente", "rejete_en_revision", "publie", "erreur"]


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = _get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            post_id TEXT PRIMARY KEY,
            client_id TEXT NOT NULL,
            prompt TEXT,
            display_status TEXT NOT NULL,
            generated_text TEXT,
            final_visual_url TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    # Added after the initial release -- ALTER TABLE ... ADD COLUMN is
    # the sqlite-safe way to extend an existing posts_store.db without
    # requiring anyone to delete it. Ignored if the column already exists.
    try:
        conn.execute("ALTER TABLE posts ADD COLUMN trigger_reason TEXT")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()


def create_post_index(post_id: str, client_id: str, prompt: str, trigger_reason: str | None = None) -> None:
    """Called once, right when a post is first created (post_now), so it
    shows up in the list immediately even before the pipeline's first
    checkpoint is written.

    trigger_reason is always None here now: for a scheduler-started run
    it isn't known yet at this point (Agent2 hasn't searched
    calendar/trends), so pipeline_trigger_service fills it in later via
    set_trigger_reason() once Agent2's content_plan is available. Kept as
    a parameter for callers that already know a fixed reason up front.
    Surfaced in the desktop app's Publications list/detail view so it's
    always clear WHY an auto-generated post exists."""
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO posts "
        "(post_id, client_id, prompt, display_status, trigger_reason, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (post_id, client_id, prompt, "en_cours", trigger_reason, now, now),
    )
    conn.commit()
    conn.close()


def set_trigger_reason(post_id: str, trigger_reason: str) -> None:
    """Called by pipeline_trigger_service once Agent2 has actually run and
    decided WHY an auto-triggered post exists (a calendar event or a
    trend) -- unlike client_id/prompt, this is no longer known at
    create_post_index() time, since the scheduler now starts the pipeline
    before Agent2 has searched anything (see
    api/services/auto_trigger_service.py)."""
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    conn.execute(
        "UPDATE posts SET trigger_reason = ?, updated_at = ? WHERE post_id = ?",
        (trigger_reason, now, post_id),
    )
    conn.commit()
    conn.close()


def sync_post_index(
    post_id: str,
    display_status: str,
    generated_text: str | None,
    final_visual_url: str | None,
) -> None:
    """Called every time pipeline_trigger_service.get_post_status() computes
    a fresh status from the checkpoint -- piggybacks on work already being
    done rather than needing its own polling loop. No-ops if the post_id
    isn't indexed yet (shouldn't happen since create_post_index runs first,
    but defensive against out-of-order calls)."""
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    conn.execute(
        "UPDATE posts SET display_status = ?, generated_text = ?, "
        "final_visual_url = ?, updated_at = ? WHERE post_id = ?",
        (display_status, generated_text, final_visual_url, now, post_id),
    )
    conn.commit()
    conn.close()


def mark_error(post_id: str) -> None:
    """Called when a pipeline run/resume raises. Only flips display_status
    -- deliberately does NOT touch generated_text/final_visual_url, so a
    crash on e.g. a later agent doesn't erase an earlier agent's already-
    captured draft content from the index."""
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    conn.execute(
        "UPDATE posts SET display_status = 'erreur', updated_at = ? WHERE post_id = ?",
        (now, post_id),
    )
    conn.commit()
    conn.close()


def list_posts(client_id: str, status: str | None = None) -> list[dict]:
    """Returns posts for this client, most recent first. `status`
    (one of DISPLAY_STATUSES) filters to just that bucket if given."""
    conn = _get_conn()
    if status:
        rows = conn.execute(
            "SELECT * FROM posts WHERE client_id = ? AND display_status = ? "
            "ORDER BY created_at DESC",
            (client_id, status),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM posts WHERE client_id = ? ORDER BY created_at DESC",
            (client_id,),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_post(post_id: str) -> None:
    """Removes a post from the index (used by the 'Publications' list).
    Does not touch the LangGraph checkpoint itself -- see
    api/services/pipeline_trigger_service.delete_post, which calls this
    AND best-effort deletes the underlying checkpoint thread."""
    conn = _get_conn()
    conn.execute("DELETE FROM posts WHERE post_id = ?", (post_id,))
    conn.commit()
    conn.close()

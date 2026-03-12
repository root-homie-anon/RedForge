"""
RedForge review portal — Flask web app for reviewing flagged posts.

Surfaces flagged posts for human review. Reviewer can:
- See post details, score breakdown, and category
- Provide direction for the Producer agent
- Approve (move to queued) or reject
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flask import Flask, render_template, request, redirect, url_for, flash
from config.settings import settings
from utils.logger import get_logger
from jobqueue.db import (
    init_db, get_flagged, get_post, update_post, transition,
    get_posts_by_state, get_stats, get_state_log,
)

log = get_logger("portal")

app = Flask(__name__)
app.secret_key = settings.PORTAL_SECRET_KEY


@app.route("/")
def index():
    """Dashboard — queue stats and flagged posts."""
    init_db()
    stats = get_stats()
    flagged = get_flagged(limit=50)
    return render_template("index.html", stats=stats, flagged=flagged)


@app.route("/post/<int:post_id>")
def post_detail(post_id: int):
    """Detail view for a single post."""
    post = get_post(post_id)
    if not post:
        flash("Post not found", "error")
        return redirect(url_for("index"))
    state_log = get_state_log(post_id)
    return render_template("detail.html", post=post, state_log=state_log)


@app.route("/post/<int:post_id>/approve", methods=["POST"])
def approve_post(post_id: int):
    """Approve a flagged post with optional direction."""
    post = get_post(post_id)
    if not post or post["state"] != "flagged":
        flash("Post not available for approval", "error")
        return redirect(url_for("index"))

    direction = request.form.get("direction", "").strip()
    if direction:
        update_post(post_id, {"review_direction": direction})

    transition(post_id, "queued", f"approved via portal: {direction[:100] or 'no direction'}")
    log.info(f"Post {post_id} approved: {direction[:100]}")
    flash(f"Post approved and queued for production", "success")
    return redirect(url_for("index"))


@app.route("/post/<int:post_id>/reject", methods=["POST"])
def reject_post(post_id: int):
    """Reject a flagged post."""
    post = get_post(post_id)
    if not post or post["state"] != "flagged":
        flash("Post not available for rejection", "error")
        return redirect(url_for("index"))

    reason = request.form.get("reason", "").strip()
    transition(post_id, "rejected", f"rejected via portal: {reason[:100] or 'no reason'}")
    log.info(f"Post {post_id} rejected: {reason[:100]}")
    flash("Post rejected", "success")
    return redirect(url_for("index"))


@app.route("/queue")
def queue_view():
    """View all queued posts."""
    posts = get_posts_by_state("queued", limit=100)
    return render_template("queue.html", posts=posts, title="Queued")


@app.route("/published")
def published_view():
    """View all published posts."""
    posts = get_posts_by_state("published", limit=100)
    return render_template("queue.html", posts=posts, title="Published")


if __name__ == "__main__":
    init_db()
    log.info(f"Portal starting on {settings.PORTAL_HOST}:{settings.PORTAL_PORT}")
    app.run(
        host=settings.PORTAL_HOST,
        port=settings.PORTAL_PORT,
        debug=True,
    )

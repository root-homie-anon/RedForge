"""
RedForge Scout Agent — discovers posts, scores, classifies, and routes to queue.

Flow:
1. Fetch hot posts from r/interestingasfuck
2. Skip already-seen posts
3. Score each post for viral potential
4. Classify into content category via Claude API
5. Route: score >= FLAG_THRESHOLD → flagged, score >= AUTO_QUEUE_THRESHOLD → queued, else skip
6. Insert into SQLite queue with state logged
"""

import sys
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import settings
from utils.logger import get_logger
from utils.reddit import fetch_hot_posts
from utils.telegram import notify
from jobqueue.db import (
    init_db, insert_post, post_exists, transition, get_stats,
)
from pipeline.scorer import score_post
from pipeline.classifier import classify_post

log = get_logger("scout")


def run():
    """Execute one scout pass."""
    log.info("Scout run starting")
    init_db()

    # 1. Fetch posts
    try:
        raw_posts = fetch_hot_posts()
    except Exception as e:
        log.error(f"Reddit fetch failed: {e}")
        notify("BLOCKER", f"Reddit fetch failed: {e}", "Retry next scheduled run")
        return

    if not raw_posts:
        log.info("No new posts found")
        return

    stats = {"fetched": len(raw_posts), "new": 0, "queued": 0, "flagged": 0, "skipped": 0}

    for post in raw_posts:
        reddit_id = post["reddit_id"]

        # 2. Skip already-seen
        if post_exists(reddit_id):
            continue
        stats["new"] += 1

        # 3. Score
        viral_score, breakdown = score_post(post)

        # 4. Classify (only if score meets minimum threshold)
        if viral_score < settings.SCORE_AUTO_QUEUE_THRESHOLD:
            log.info(f"Skipping {reddit_id} — score {viral_score} below threshold")
            stats["skipped"] += 1
            # Still insert as scored for record-keeping
            post.update({
                "viral_score": viral_score,
                "score_breakdown": breakdown,
                "state": "scored",
            })
            insert_post(post)
            continue

        category, confidence = classify_post(post)

        # 5. Determine routing
        if viral_score >= settings.SCORE_FLAG_THRESHOLD:
            state = "flagged"
            flag_reason = f"High viral score ({viral_score})"
            stats["flagged"] += 1
        else:
            state = "queued"
            flag_reason = None
            stats["queued"] += 1

        # 6. Insert and transition
        post.update({
            "viral_score": viral_score,
            "score_breakdown": breakdown,
            "category": category,
            "category_confidence": confidence,
            "state": "scored",  # always insert as scored first
            "flag_reason": flag_reason,
        })

        post_id = insert_post(post)
        if post_id:
            transition(post_id, state, f"scout routing: viral_score={viral_score}")

        log.info(
            f"{'FLAGGED' if state == 'flagged' else 'QUEUED'} {reddit_id} "
            f"score={viral_score} cat={category}({confidence:.2f})"
        )

    # Summary
    log.info(f"Scout complete: {stats}")

    if stats["flagged"] > 0:
        notify(
            "MODULE",
            f"Scout found {stats['flagged']} high-potential posts flagged for review\n"
            f"Total: {stats['fetched']} fetched, {stats['new']} new, "
            f"{stats['queued']} queued, {stats['skipped']} below threshold",
            "Review flagged posts in portal",
        )

    db_stats = get_stats()
    log.info(f"Queue state: {db_stats}")


if __name__ == "__main__":
    run()

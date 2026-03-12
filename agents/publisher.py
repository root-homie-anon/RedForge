"""
RedForge Publisher Agent — uploads videos to YouTube Shorts, generates metadata, logs state.

Flow:
1. Pull next 'ready' post from queue
2. Generate YouTube metadata (description, tags, hashtags) via Claude API
3. Upload video via YouTube Data API v3
4. Log published state + YouTube video ID
5. Send Telegram notification
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import settings
from utils.logger import get_logger
from utils.telegram import notify
from jobqueue.db import (
    init_db, get_ready, transition, update_post,
)
from pipeline.metadata import generate_metadata
from pipeline.youtube import upload_to_youtube

log = get_logger("publisher")


def run():
    """Publish the next ready post."""
    log.info("Publisher run starting")
    init_db()

    ready = get_ready(limit=1)
    if not ready:
        log.info("No posts ready for publishing")
        return

    post = ready[0]
    post_id = post["id"]
    reddit_id = post["reddit_id"]
    video_path = post.get("video_path")

    if not video_path or not Path(video_path).exists():
        log.error(f"Video file missing for post {post_id}: {video_path}")
        notify("BLOCKER", f"Video file missing for {reddit_id}", "Check producer output")
        return

    log.info(f"Publishing post {post_id} ({reddit_id}): {post.get('youtube_title', '?')[:60]}")

    try:
        # 1. Generate YouTube metadata
        metadata = generate_metadata(post)
        update_post(post_id, {
            "youtube_description": metadata["description"],
            "youtube_tags": metadata["tags"],
        })

        # 2. Upload to YouTube
        title = post.get("youtube_title") or metadata.get("title", post["title"][:60])
        youtube_id = upload_to_youtube(
            video_path=video_path,
            title=title,
            description=metadata["description"],
            tags=metadata["tags"],
            category_id="22",  # People & Blogs (common for Shorts)
        )
        update_post(post_id, {"youtube_video_id": youtube_id})

        # 3. Mark published
        transition(post_id, "published", f"youtube_id={youtube_id}")
        log.info(f"Published post {post_id}: https://youtube.com/shorts/{youtube_id}")

        notify(
            "MODULE",
            f"Published: {title}\n"
            f"https://youtube.com/shorts/{youtube_id}\n"
            f"Category: {post.get('category')}",
            "Monitoring engagement",
        )

    except Exception as e:
        log.error(f"Publishing failed for post {post_id}: {e}", exc_info=True)
        notify("BLOCKER", f"Publishing failed for {reddit_id}: {e}", "Check logs, retry")


if __name__ == "__main__":
    run()

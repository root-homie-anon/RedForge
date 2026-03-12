"""
RedForge Reddit wrapper — authenticated PRAW client and post fetching helpers.
"""

import praw
from datetime import datetime, timezone, timedelta
from config.settings import settings
from utils.logger import get_logger

log = get_logger("reddit")

_client = None


def get_client() -> praw.Reddit:
    """Return a singleton authenticated Reddit client."""
    global _client
    if _client is None:
        _client = praw.Reddit(
            client_id=settings.REDDIT_CLIENT_ID,
            client_secret=settings.REDDIT_CLIENT_SECRET,
            user_agent=settings.REDDIT_USER_AGENT,
        )
        _client.read_only = True
        log.info(f"Reddit client initialized (read-only) for r/{settings.SUBREDDIT}")
    return _client


def fetch_hot_posts(limit: int | None = None) -> list[dict]:
    """Fetch hot posts from the configured subreddit within the lookback window.

    Returns a list of dicts with raw post data ready for scoring.
    """
    limit = limit or settings.MAX_POSTS_PER_RUN
    cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.POST_LOOKBACK_HOURS)
    client = get_client()
    subreddit = client.subreddit(settings.SUBREDDIT)

    posts = []
    for submission in subreddit.hot(limit=limit + 10):  # fetch extra to account for stickied/old
        created = datetime.fromtimestamp(submission.created_utc, tz=timezone.utc)
        if created < cutoff:
            continue
        if submission.stickied:
            continue

        posts.append({
            "reddit_id": submission.id,
            "subreddit": settings.SUBREDDIT,
            "title": submission.title,
            "url": submission.url,
            "author": str(submission.author) if submission.author else "[deleted]",
            "permalink": f"https://reddit.com{submission.permalink}",
            "score": submission.score,
            "upvote_ratio": submission.upvote_ratio,
            "num_comments": submission.num_comments,
            "cross_posts": submission.num_crossposts,
            "created_utc": submission.created_utc,
            "media_url": _extract_media_url(submission),
            "media_type": _detect_media_type(submission),
        })

    log.info(f"Fetched {len(posts)} posts from r/{settings.SUBREDDIT} (cutoff {cutoff.isoformat()})")
    return posts[:limit]


def _extract_media_url(submission) -> str | None:
    """Best-effort extraction of the primary media URL."""
    # Direct image/video link
    if hasattr(submission, "url") and submission.url:
        url = submission.url
        if any(url.endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".gif", ".mp4", ".webm")):
            return url

    # Reddit-hosted video
    if hasattr(submission, "media") and submission.media:
        reddit_video = submission.media.get("reddit_video", {})
        if reddit_video.get("fallback_url"):
            return reddit_video["fallback_url"]

    # Reddit gallery — take first image
    if hasattr(submission, "is_gallery") and submission.is_gallery:
        if hasattr(submission, "media_metadata") and submission.media_metadata:
            for item in submission.media_metadata.values():
                if item.get("s", {}).get("u"):
                    return item["s"]["u"]

    # Preview image
    if hasattr(submission, "preview") and submission.preview:
        images = submission.preview.get("images", [])
        if images:
            return images[0].get("source", {}).get("url")

    return None


def _detect_media_type(submission) -> str:
    """Classify media type: image, video, gallery, text, or link."""
    if hasattr(submission, "is_video") and submission.is_video:
        return "video"
    if hasattr(submission, "is_gallery") and submission.is_gallery:
        return "gallery"
    if submission.is_self:
        return "text"
    url = submission.url or ""
    if any(url.endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".gif", ".webp")):
        return "image"
    if any(url.endswith(ext) for ext in (".mp4", ".webm")):
        return "video"
    return "link"

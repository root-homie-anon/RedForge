"""
RedForge scorer — multi-factor scoring for viral potential.

Factors:
- Engagement velocity (upvotes + comments relative to post age)
- Upvote ratio
- Production potential (media quality proxy)
- Media quality (image/video vs text-only)
- Cross-post count
- Comment sentiment is handled separately via classifier (Claude API)

Returns a 0-100 viral_score plus a breakdown dict.
"""

import math
from datetime import datetime, timezone
from utils.logger import get_logger

log = get_logger("scorer")

# Weight allocation (must sum to 1.0)
WEIGHTS = {
    "engagement_velocity": 0.30,
    "upvote_ratio": 0.15,
    "production_potential": 0.20,
    "media_quality": 0.20,
    "cross_posts": 0.15,
}


def score_post(post: dict) -> tuple[float, dict]:
    """Score a raw post dict. Returns (viral_score, breakdown)."""
    breakdown = {}

    breakdown["engagement_velocity"] = _engagement_velocity(post)
    breakdown["upvote_ratio"] = _upvote_ratio(post)
    breakdown["production_potential"] = _production_potential(post)
    breakdown["media_quality"] = _media_quality(post)
    breakdown["cross_posts"] = _cross_post_score(post)

    viral_score = sum(breakdown[k] * WEIGHTS[k] for k in WEIGHTS)
    viral_score = round(min(max(viral_score, 0), 100), 2)

    log.info(f"Scored {post.get('reddit_id', '?')}: {viral_score} — {breakdown}")
    return viral_score, breakdown


def _engagement_velocity(post: dict) -> float:
    """Score 0-100 based on upvotes + comments relative to post age in hours."""
    upvotes = post.get("score", 0)
    comments = post.get("num_comments", 0)
    created_utc = post.get("created_utc", 0)

    if not created_utc:
        return 0.0

    age_hours = max(
        (datetime.now(timezone.utc) - datetime.fromtimestamp(created_utc, tz=timezone.utc)).total_seconds() / 3600,
        0.5,  # floor to avoid division explosion on very new posts
    )

    # Engagement per hour — logarithmic scaling
    engagement_per_hour = (upvotes + comments * 2) / age_hours
    # 500 eng/hr = ~100, 50 eng/hr = ~60, 10 eng/hr = ~30
    score = min(100, 15 * math.log1p(engagement_per_hour))
    return round(score, 2)


def _upvote_ratio(post: dict) -> float:
    """Score 0-100. Ratio below 0.80 penalized, above 0.95 rewarded."""
    ratio = post.get("upvote_ratio", 0.5)
    if ratio >= 0.97:
        return 100.0
    if ratio >= 0.95:
        return 90.0
    if ratio >= 0.90:
        return 75.0
    if ratio >= 0.85:
        return 60.0
    if ratio >= 0.80:
        return 40.0
    return max(0, ratio * 40)


def _production_potential(post: dict) -> float:
    """Score 0-100 based on whether the content can fill 45 compelling seconds.

    Heuristic: title length, media presence, and engagement signal quality.
    """
    score = 50.0  # baseline

    title = post.get("title", "")
    media_type = post.get("media_type", "text")

    # Longer, more descriptive titles tend to be better source material
    title_len = len(title)
    if title_len > 80:
        score += 15
    elif title_len > 40:
        score += 10
    elif title_len < 20:
        score -= 15

    # Visual media is much better for shorts
    if media_type in ("video", "image", "gallery"):
        score += 25
    elif media_type == "link":
        score += 5
    # text-only gets no boost

    # High comment count suggests people have things to say — richer context
    comments = post.get("num_comments", 0)
    if comments > 500:
        score += 15
    elif comments > 100:
        score += 10
    elif comments > 30:
        score += 5

    return round(min(max(score, 0), 100), 2)


def _media_quality(post: dict) -> float:
    """Score 0-100 based on media type."""
    media_type = post.get("media_type", "text")
    scores = {
        "video": 100,
        "image": 85,
        "gallery": 75,
        "link": 30,
        "text": 10,
    }
    return float(scores.get(media_type, 10))


def _cross_post_score(post: dict) -> float:
    """Score 0-100. Cross-posts indicate broader appeal."""
    xposts = post.get("cross_posts", 0)
    if xposts >= 10:
        return 100.0
    if xposts >= 5:
        return 80.0
    if xposts >= 2:
        return 60.0
    if xposts >= 1:
        return 40.0
    return 10.0

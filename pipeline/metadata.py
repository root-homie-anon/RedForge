"""
RedForge metadata generator — YouTube description, tags, and hashtags via Claude API.

Generates per-post metadata using the category template as a baseline.
"""

import json
import anthropic
from config.settings import settings
from utils.logger import get_logger

log = get_logger("metadata")

_BASE_HASHTAGS = {
    "wildly_true": "#facts #didyouknow #mindblown #wildlytrue #interestingfacts",
    "deep_time": "#history #historyshorts #historyfacts #deeptime #didyouknow",
    "natures_playbook": "#nature #animals #wildlife #naturefacts #animalbehavior",
    "how_it_works": "#science #howthingswork #sciencefacts #explained #learnontiktok",
    "right_now": "#news #currentevents #trending #breakingnews #todayilearned",
    "unhinged_reality": "#funny #wtf #unhinged #realtalk #crazyfacts",
}

_SYSTEM_PROMPT = """You are a YouTube Shorts metadata specialist. Given a post's title, category, and narration script, generate optimized metadata.

Rules:
- Description: 2-3 sentences summarizing the video. Use the primary keyword twice naturally. Add source credit if applicable. End with hashtags (3-5 category-relevant + 1-2 post-specific). Always append #shorts #youtube.
- Tags (for YouTube Studio hidden tags field): 450-500 characters total. Primary keyword as 5-6 long-tail variations. Mix broad + niche. No duplicates. No irrelevant tags.
- Title: Only if the existing title is missing or poor. 60 chars max, curiosity-gap framing.

Respond with ONLY a JSON object:
{
  "description": "<full description with hashtags at end>",
  "tags": ["tag1", "tag2", ...],
  "title": "<only if improvement needed, otherwise null>"
}
No other text."""


def generate_metadata(post: dict) -> dict:
    """Generate YouTube metadata for a post. Returns dict with description, tags, title."""
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    category = post.get("category", "wildly_true")

    user_content = _build_prompt(post, category)

    try:
        response = client.messages.create(
            model=settings.CLAUDE_MODEL,
            max_tokens=600,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )
        text = response.content[0].text.strip()
        result = _parse_response(text, category)
        log.info(f"Metadata generated for {post.get('reddit_id', '?')}: {len(result['tags'])} tags")
        return result
    except Exception as e:
        log.error(f"Metadata generation failed for {post.get('reddit_id', '?')}: {e}")
        return _fallback_metadata(post, category)


def _build_prompt(post: dict, category: str) -> str:
    parts = [
        f"Title: {post.get('youtube_title') or post.get('title', '')}",
        f"Category: {category}",
        f"Base hashtags: {_BASE_HASHTAGS.get(category, '')}",
    ]
    if post.get("narration_script"):
        parts.append(f"Narration script: {post['narration_script'][:500]}")
    if post.get("subreddit"):
        parts.append(f"Source: r/{post['subreddit']}")
    if post.get("permalink"):
        parts.append(f"Reddit link: {post['permalink']}")
    return "\n".join(parts)


def _parse_response(text: str, category: str) -> dict:
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        data = json.loads(text)

        description = data.get("description", "")
        if "#shorts" not in description.lower():
            description = description.rstrip() + "\n\n#shorts #youtube"

        tags = data.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",")]

        # Enforce tag length limit (~500 chars)
        total = 0
        trimmed_tags = []
        for tag in tags:
            total += len(tag) + 1
            if total > 500:
                break
            trimmed_tags.append(tag)

        return {
            "description": description,
            "tags": trimmed_tags,
            "title": data.get("title"),
        }
    except (json.JSONDecodeError, ValueError) as e:
        log.warning(f"Failed to parse metadata response: {e}")
        return _fallback_metadata({}, category)


def _fallback_metadata(post: dict, category: str) -> dict:
    hashtags = _BASE_HASHTAGS.get(category, "#shorts #youtube")
    title = post.get("youtube_title") or post.get("title", "")
    return {
        "description": f"{title}\n\n{hashtags} #shorts #youtube",
        "tags": [t.strip("#") for t in hashtags.split() if t.startswith("#")],
        "title": None,
    }

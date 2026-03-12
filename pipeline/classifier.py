"""
RedForge classifier — categorize Reddit posts into content categories via Claude API.

Categories:
- wildly_true: Disbelief → proof → mind blown
- deep_time: Cinematic, historical weight
- natures_playbook: Wonder, behavioral context
- how_it_works: Demystifying, educational
- right_now: Current, contextual, timely
- unhinged_reality: Absurdist, comedic escalation
"""

import anthropic
from config.settings import settings
from utils.logger import get_logger

log = get_logger("classifier")

VALID_CATEGORIES = {
    "wildly_true",
    "deep_time",
    "natures_playbook",
    "how_it_works",
    "right_now",
    "unhinged_reality",
}

_SYSTEM_PROMPT = """You are a content classifier for short-form video production.

Given a Reddit post title and metadata, classify it into exactly ONE category:

- wildly_true: Surprising facts that seem unbelievable but are true. "Wait, really?" reaction.
- deep_time: Historical events, ancient discoveries, geological/cosmic timescales. Cinematic weight.
- natures_playbook: Animal behavior, natural phenomena, biology. Sense of wonder.
- how_it_works: Engineering, science, mechanisms explained. Demystifying.
- right_now: Current events, recent discoveries, timely developments. Urgency.
- unhinged_reality: Absurd real things, weird facts, reality stranger than fiction. Comedic.

Respond with ONLY a JSON object: {"category": "<key>", "confidence": <0.0-1.0>}
No other text."""


def classify_post(post: dict) -> tuple[str, float]:
    """Classify a post into a content category. Returns (category_key, confidence)."""
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    user_content = _build_prompt(post)

    try:
        response = client.messages.create(
            model=settings.CLAUDE_MODEL,
            max_tokens=100,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )
        text = response.content[0].text.strip()
        result = _parse_response(text)
        log.info(f"Classified {post.get('reddit_id', '?')}: {result[0]} ({result[1]:.2f})")
        return result
    except Exception as e:
        log.error(f"Classification failed for {post.get('reddit_id', '?')}: {e}")
        return "wildly_true", 0.3  # safe fallback


def _build_prompt(post: dict) -> str:
    parts = [f"Title: {post.get('title', '')}"]
    if post.get("subreddit"):
        parts.append(f"Subreddit: r/{post['subreddit']}")
    if post.get("media_type"):
        parts.append(f"Media type: {post['media_type']}")
    if post.get("score"):
        parts.append(f"Upvotes: {post['score']}")
    if post.get("num_comments"):
        parts.append(f"Comments: {post['num_comments']}")
    return "\n".join(parts)


def _parse_response(text: str) -> tuple[str, float]:
    """Parse the JSON response, with fallback handling."""
    import json

    # Strip markdown code fences if present
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        data = json.loads(text)
        category = data.get("category", "").strip().lower()
        confidence = float(data.get("confidence", 0.5))

        if category not in VALID_CATEGORIES:
            log.warning(f"Unknown category '{category}', falling back to wildly_true")
            return "wildly_true", 0.3

        return category, min(max(confidence, 0.0), 1.0)
    except (json.JSONDecodeError, ValueError, AttributeError) as e:
        log.warning(f"Failed to parse classifier response: {text!r} — {e}")
        return "wildly_true", 0.3

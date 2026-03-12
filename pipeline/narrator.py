"""
RedForge narrator — generates narration scripts + context expansion via Claude API.

Produces a ~45-second narration script tailored to the post's content category,
plus a YouTube-ready title generated as part of the script output.
"""

import json
import anthropic
from config.settings import settings
from utils.logger import get_logger

log = get_logger("narrator")

_SYSTEM_PROMPT = """You are a narration writer for viral short-form video (YouTube Shorts, 45-60 seconds).

You write punchy, engaging scripts that hook viewers in the first 3 seconds, deliver surprising context or expansion on the source material, and end with a memorable closer.

Rules:
- Script must be speakable in 45-60 seconds (~120-160 words)
- Open with a hook that creates instant curiosity — never start with "Did you know"
- Add 1-2 pieces of context NOT in the original post that make it more compelling
- Match the tone/style specified for the category
- End with a line that makes people want to share or comment
- Write for spoken delivery — short sentences, natural rhythm, no jargon

Respond with ONLY a JSON object:
{
  "title": "<YouTube title, 60 chars max, curiosity-gap framing>",
  "hook": "<opening line, must create instant curiosity>",
  "script": "<full narration script including hook>",
  "context_added": "<brief note on what context you expanded with>",
  "word_count": <integer>
}
No other text."""

_CATEGORY_TONES = {
    "wildly_true": "Tone: Disbelief building to proof to mind-blown. Start skeptical, deliver the evidence, land the 'holy shit' moment.",
    "deep_time": "Tone: Cinematic and weighty. Evoke scale — geological, cosmic, historical. Make the viewer feel small in the best way.",
    "natures_playbook": "Tone: Wonder and fascination. Behavioral context that makes you see the natural world differently.",
    "how_it_works": "Tone: Demystifying and educational. The satisfaction of understanding how something actually functions.",
    "right_now": "Tone: Current and contextual. Urgency without clickbait. Connect to why this matters right now.",
    "unhinged_reality": "Tone: Absurdist comedic escalation. Start normal, escalate to 'wait, that's REAL?' Peak weird.",
}


def generate_narration(post: dict, template: dict | None = None) -> dict:
    """Generate a narration script for a post.

    Args:
        post: Post dict from the queue (must have title, category, etc.)
        template: Optional category template dict for additional style guidance

    Returns:
        Dict with keys: title, hook, script, context_added, word_count
    """
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    category = post.get("category", "wildly_true")
    user_content = _build_prompt(post, category, template)

    try:
        response = client.messages.create(
            model=settings.CLAUDE_MODEL,
            max_tokens=800,
            system=_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )
        text = response.content[0].text.strip()
        result = _parse_response(text)
        log.info(
            f"Narration for {post.get('reddit_id', '?')}: "
            f"{result['word_count']} words, title='{result['title'][:50]}...'"
        )
        return result
    except Exception as e:
        log.error(f"Narration generation failed for {post.get('reddit_id', '?')}: {e}")
        raise


def _build_prompt(post: dict, category: str, template: dict | None) -> str:
    parts = [
        f"Reddit post title: {post.get('title', '')}",
        f"Subreddit: r/{post.get('subreddit', 'interestingasfuck')}",
        f"Category: {category}",
        f"Style direction: {_CATEGORY_TONES.get(category, _CATEGORY_TONES['wildly_true'])}",
    ]

    if post.get("url"):
        parts.append(f"Source URL: {post['url']}")
    if post.get("media_type"):
        parts.append(f"Media type: {post['media_type']}")
    if post.get("viral_score"):
        parts.append(f"Viral score: {post['viral_score']}")

    # Human review direction overrides template
    if post.get("review_direction"):
        parts.append(f"\nHuman direction: {post['review_direction']}")

    if template:
        if template.get("narration_style"):
            parts.append(f"\nTemplate narration style: {template['narration_style']}")
        if template.get("expansion_approach"):
            parts.append(f"Template expansion approach: {template['expansion_approach']}")

    return "\n".join(parts)


def _parse_response(text: str) -> dict:
    """Parse the JSON narration response."""
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

    try:
        data = json.loads(text)
        required = {"title", "hook", "script", "context_added", "word_count"}
        missing = required - set(data.keys())
        if missing:
            raise ValueError(f"Missing fields: {missing}")

        # Enforce title length
        if len(data["title"]) > 60:
            data["title"] = data["title"][:57] + "..."

        data["word_count"] = int(data.get("word_count", len(data["script"].split())))
        return data
    except (json.JSONDecodeError, ValueError) as e:
        log.warning(f"Failed to parse narration response: {e}")
        raise

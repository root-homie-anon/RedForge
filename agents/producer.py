"""
RedForge Producer Agent — reads queue, generates script, TTS, assembles video.

Flow:
1. Pull next queued post (highest viral score first)
2. Load category template
3. Generate narration script via Claude API
4. Generate TTS audio via ElevenLabs
5. Download/prepare background media
6. Assemble final video via FFmpeg
7. Transition post to 'ready' state
"""

import sys
import json
import requests
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.settings import settings
from utils.logger import get_logger
from utils.telegram import notify
from jobqueue.db import (
    init_db, get_queue, transition, update_post, get_post,
)
from pipeline.narrator import generate_narration
from pipeline.tts import generate_audio
from pipeline.video import assemble_video
from pipeline.captions import caption_video

log = get_logger("producer")

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
_OUTPUT_DIR = Path(settings.OUTPUT_DIR)


def run():
    """Process the next queued post."""
    log.info("Producer run starting")
    init_db()

    queue = get_queue(limit=1)
    if not queue:
        log.info("Queue empty — nothing to produce")
        return

    post = queue[0]
    post_id = post["id"]
    reddit_id = post["reddit_id"]

    log.info(f"Producing post {post_id} ({reddit_id}): {post['title'][:60]}")
    transition(post_id, "in_production", "producer pickup")

    try:
        # 1. Load category template
        template = _load_template(post.get("category", "wildly_true"))

        # 2. Generate narration
        narration = generate_narration(post, template)
        update_post(post_id, {
            "narration_script": narration["script"],
            "narration_context": narration["context_added"],
            "youtube_title": narration["title"],
        })

        # 3. Generate TTS
        post_dir = _OUTPUT_DIR / reddit_id
        post_dir.mkdir(parents=True, exist_ok=True)
        audio_path = generate_audio(narration["script"], post_dir / "narration.mp3")
        update_post(post_id, {"tts_audio_path": str(audio_path)})

        # 4. Prepare background
        bg_path = _prepare_background(post, post_dir)

        # 5. Assemble base video (no captions)
        base_video_path = post_dir / "base.mp4"
        assemble_video(
            audio_path=audio_path,
            background_path=bg_path,
            output_path=base_video_path,
        )

        # 6. Add captions via ZapCap
        video_path = post_dir / "final.mp4"
        caption_video(
            video_path=base_video_path,
            output_path=video_path,
        )
        update_post(post_id, {"video_path": str(video_path)})

        # 7. Mark ready
        transition(post_id, "ready", "production complete")
        log.info(f"Post {post_id} ready: {video_path}")

        notify(
            "MODULE",
            f"Produced: {narration['title']}\n"
            f"Category: {post.get('category')} | Words: {narration['word_count']}",
            "Publisher will upload",
        )

    except Exception as e:
        log.error(f"Production failed for post {post_id}: {e}", exc_info=True)
        notify("BLOCKER", f"Production failed for {reddit_id}: {e}", "Check logs, retry")


def _load_template(category: str) -> dict | None:
    """Load a category template JSON if it exists."""
    path = _TEMPLATES_DIR / f"{category}.json"
    if not path.exists():
        log.warning(f"No template found for category '{category}'")
        return None
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError) as e:
        log.warning(f"Failed to load template {path}: {e}")
        return None


def _prepare_background(post: dict, post_dir: Path) -> Path:
    """Download or generate a background for the video.

    Priority: post media_url > placeholder gradient image.
    """
    media_url = post.get("media_url")

    if media_url:
        bg_path = _download_media(media_url, post_dir)
        if bg_path:
            return bg_path

    # Fallback: generate a solid gradient placeholder
    return _generate_placeholder(post_dir)


def _download_media(url: str, post_dir: Path) -> Path | None:
    """Download media from URL. Returns path or None on failure."""
    try:
        resp = requests.get(url, timeout=30, stream=True)
        resp.raise_for_status()

        content_type = resp.headers.get("content-type", "")
        if "video" in content_type:
            ext = ".mp4"
        elif "gif" in content_type:
            ext = ".gif"
        else:
            ext = ".jpg"

        path = post_dir / f"background{ext}"
        with open(path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

        log.info(f"Downloaded background: {path} ({path.stat().st_size} bytes)")
        return path
    except Exception as e:
        log.warning(f"Media download failed ({url}): {e}")
        return None


def _generate_placeholder(post_dir: Path) -> Path:
    """Generate a dark gradient placeholder image using FFmpeg."""
    import subprocess

    path = post_dir / "background.png"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i",
            "color=c=0x1a1a2e:s=1080x1920:d=1,format=rgb24",
            "-frames:v", "1",
            str(path),
        ],
        capture_output=True, timeout=30,
    )

    if path.exists():
        log.info(f"Generated placeholder background: {path}")
        return path

    # Ultra-fallback: create a minimal black PNG
    _write_minimal_png(path)
    return path


def _write_minimal_png(path: Path):
    """Write a tiny 1x1 black PNG as last-resort fallback."""
    import struct, zlib

    def chunk(chunk_type, data):
        c = chunk_type + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    raw = zlib.compress(b"\x00\x00\x00\x00")
    idat = chunk(b"IDAT", raw)
    iend = chunk(b"IEND", b"")

    path.write_bytes(sig + ihdr + idat + iend)
    log.warning(f"Wrote minimal fallback PNG: {path}")


if __name__ == "__main__":
    run()

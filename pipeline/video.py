"""
RedForge video assembly — FFmpeg wrapper for combining audio + background into Shorts.

Produces an uncaptioned base video. Captions are added via ZapCap API (pipeline/captions.py).
Output: 1080x1920 (9:16) MP4, H.264, AAC audio.
"""

import subprocess
import shutil
from pathlib import Path
from utils.logger import get_logger
from pipeline.tts import get_audio_duration

log = get_logger("video")

# YouTube Shorts specs
WIDTH = 1080
HEIGHT = 1920
FPS = 30


def assemble_video(
    audio_path: str | Path,
    background_path: str | Path,
    output_path: str | Path,
) -> Path:
    """Assemble an uncaptioned YouTube Short from audio + background media.

    Captions are handled separately by ZapCap (see pipeline/captions.py).

    Args:
        audio_path: Path to narration audio (MP3)
        background_path: Path to background image or video
        output_path: Where to save the final MP4

    Returns:
        Path to the output video
    """
    audio_path = Path(audio_path)
    background_path = Path(background_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found in PATH")

    duration = get_audio_duration(audio_path)
    if duration <= 0:
        raise ValueError(f"Could not determine audio duration for {audio_path}")

    bg_type = _detect_media_type(background_path)

    if bg_type == "video":
        _assemble_with_video_bg(audio_path, background_path, output_path, duration)
    else:
        _assemble_with_image_bg(audio_path, background_path, output_path, duration)

    log.info(f"Video assembled: {output_path} ({duration:.1f}s)")
    return output_path


def _assemble_with_image_bg(audio: Path, image: Path, output: Path, duration: float):
    """Create video from static image + audio."""
    vf = ",".join([
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase",
        f"crop={WIDTH}:{HEIGHT}",
        f"fps={FPS}",
    ])

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(image),
        "-i", str(audio),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "23",
        "-c:a", "aac", "-b:a", "192k",
        "-t", str(duration),
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-shortest",
        str(output),
    ]
    _run_ffmpeg(cmd)


def _assemble_with_video_bg(audio: Path, video_bg: Path, output: Path, duration: float):
    """Create video from background video + narration audio overlay."""
    vf = ",".join([
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase",
        f"crop={WIDTH}:{HEIGHT}",
        f"fps={FPS}",
    ])

    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-i", str(video_bg),
        "-i", str(audio),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "23",
        "-c:a", "aac", "-b:a", "192k",
        "-t", str(duration),
        "-map", "0:v:0", "-map", "1:a:0",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-shortest",
        str(output),
    ]
    _run_ffmpeg(cmd)


def _detect_media_type(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".mp4", ".webm", ".mov", ".avi", ".mkv"):
        return "video"
    return "image"


def _run_ffmpeg(cmd: list[str]):
    """Run an ffmpeg command, raising on failure."""
    log.info(f"Running: {' '.join(cmd[:6])}...")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        log.error(f"FFmpeg failed:\n{result.stderr[-500:]}")
        raise RuntimeError(f"FFmpeg exited with code {result.returncode}")

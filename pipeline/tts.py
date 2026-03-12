"""
RedForge TTS — ElevenLabs text-to-speech wrapper.

Converts narration scripts to audio files for video assembly.
"""

import requests
from pathlib import Path
from config.settings import settings
from utils.logger import get_logger

log = get_logger("tts")

_API_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"


def generate_audio(text: str, output_path: str | Path) -> Path:
    """Convert text to speech and save as MP3.

    Args:
        text: Narration script text
        output_path: Where to save the audio file

    Returns:
        Path to the saved audio file
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    voice_id = settings.ELEVENLABS_VOICE_ID
    api_key = settings.ELEVENLABS_API_KEY

    if not voice_id or not api_key:
        raise RuntimeError("ElevenLabs credentials not configured")

    url = _API_URL.format(voice_id=voice_id)

    response = requests.post(
        url,
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
        },
        json={
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.6,
                "similarity_boost": 0.8,
                "style": 0.4,
                "use_speaker_boost": True,
            },
        },
        timeout=60,
    )
    response.raise_for_status()

    output_path.write_bytes(response.content)
    log.info(f"TTS audio saved: {output_path} ({output_path.stat().st_size} bytes)")
    return output_path


def get_audio_duration(audio_path: str | Path) -> float:
    """Get duration of an audio file in seconds using ffprobe."""
    import subprocess

    result = subprocess.run(
        [
            "ffprobe", "-v", "quiet", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path),
        ],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        log.warning(f"ffprobe failed for {audio_path}: {result.stderr}")
        return 0.0
    return float(result.stdout.strip())

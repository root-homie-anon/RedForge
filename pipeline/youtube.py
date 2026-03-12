"""
RedForge YouTube uploader — YouTube Data API v3 wrapper for Shorts uploads.

Handles OAuth2 authentication and resumable video uploads.
"""

import json
import httplib2
from pathlib import Path
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from config.settings import settings
from utils.logger import get_logger

log = get_logger("youtube")

_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
_TOKEN_PATH = Path(__file__).resolve().parent.parent / ".youtube_token.json"
_CLIENT_SECRET_PATH = Path(__file__).resolve().parent.parent / "client_secret.json"


def _get_authenticated_service():
    """Get an authenticated YouTube API service.

    Uses stored token if available, otherwise runs OAuth2 flow.
    """
    creds = None

    if _TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(_TOKEN_PATH), _SCOPES)
        except Exception:
            log.warning("Stored token invalid, re-authenticating")

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            from google.auth.transport.requests import Request
            creds.refresh(Request())
        else:
            if not _CLIENT_SECRET_PATH.exists():
                raise FileNotFoundError(
                    f"YouTube client_secret.json not found at {_CLIENT_SECRET_PATH}. "
                    "Download it from Google Cloud Console."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(_CLIENT_SECRET_PATH), _SCOPES)
            creds = flow.run_local_server(port=0)

        # Save token for future runs
        _TOKEN_PATH.write_text(creds.to_json())
        log.info("YouTube credentials saved")

    return build("youtube", "v3", credentials=creds)


def upload_to_youtube(
    video_path: str | Path,
    title: str,
    description: str,
    tags: list[str],
    category_id: str = "22",
    privacy: str = "public",
) -> str:
    """Upload a video to YouTube as a Short.

    Args:
        video_path: Path to the MP4 file
        title: Video title (60 chars max for Shorts)
        description: Video description with hashtags
        tags: List of tags for YouTube Studio
        category_id: YouTube category ID (default: "22" People & Blogs)
        privacy: Privacy status (public, unlisted, private)

    Returns:
        YouTube video ID
    """
    video_path = Path(video_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    youtube = _get_authenticated_service()

    # Ensure #Shorts in title or description for YouTube to classify as Short
    if "#shorts" not in title.lower() and "#shorts" not in description.lower():
        description = description.rstrip() + "\n\n#Shorts"

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags[:500],
            "categoryId": category_id,
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        resumable=True,
        chunksize=256 * 1024,  # 256KB chunks
    )

    request = youtube.videos().insert(
        part=",".join(body.keys()),
        body=body,
        media_body=media,
    )

    log.info(f"Uploading to YouTube: {title[:50]}...")
    response = _resumable_upload(request)
    video_id = response["id"]
    log.info(f"Upload complete: https://youtube.com/shorts/{video_id}")
    return video_id


def _resumable_upload(request, max_retries: int = 3) -> dict:
    """Execute a resumable upload with retry logic."""
    response = None
    retries = 0

    while response is None:
        try:
            status, response = request.next_chunk()
            if status:
                log.info(f"Upload progress: {int(status.progress() * 100)}%")
        except httplib2.HttpLib2Error as e:
            retries += 1
            if retries > max_retries:
                raise RuntimeError(f"YouTube upload failed after {max_retries} retries: {e}")
            log.warning(f"Upload retry {retries}/{max_retries}: {e}")
        except Exception as e:
            raise RuntimeError(f"YouTube upload error: {e}")

    return response

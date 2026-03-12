"""
RedForge captions — ZapCap API integration for animated subtitle overlays.

Workflow:
1. Fetch available templates (cached)
2. Upload uncaptioned video
3. Create captioning task with selected template
4. Poll until complete
5. Download captioned video
"""

import time
import requests
from pathlib import Path
from config.settings import settings
from utils.logger import get_logger

log = get_logger("captions")

_BASE_URL = "https://api.zapcap.ai"
_POLL_INTERVAL = 3  # seconds
_POLL_TIMEOUT = 300  # 5 minutes max wait

_template_cache: list[dict] | None = None


def _headers() -> dict:
    api_key = settings.ZAPCAP_API_KEY
    if not api_key:
        raise RuntimeError("ZAPCAP_API_KEY not configured")
    return {"x-api-key": api_key}


def get_templates(force_refresh: bool = False) -> list[dict]:
    """Fetch available ZapCap caption templates. Cached after first call."""
    global _template_cache
    if _template_cache is not None and not force_refresh:
        return _template_cache

    resp = requests.get(f"{_BASE_URL}/templates", headers=_headers(), timeout=15)
    resp.raise_for_status()
    _template_cache = resp.json()
    log.info(f"Loaded {len(_template_cache)} ZapCap templates")
    return _template_cache


def get_template_id(template_name: str | None = None) -> str:
    """Get a template ID by name, or use the configured default.

    Falls back to the first available template if no match found.
    """
    templates = get_templates()
    if not templates:
        raise RuntimeError("No ZapCap templates available")

    # Try configured template (by ID or name)
    target = template_name or settings.ZAPCAP_TEMPLATE_ID or settings.ZAPCAP_TEMPLATE_NAME
    if target:
        for t in templates:
            if t.get("id") == target:
                log.info(f"Using ZapCap template: {t.get('name', '?')} ({t['id']})")
                return t["id"]
            if target.lower() in t.get("name", "").lower():
                log.info(f"Using ZapCap template: {t.get('name', '?')} ({t['id']})")
                return t["id"]
        log.warning(f"Template '{target}' not found, using first available")

    template = templates[0]
    log.info(f"Using ZapCap template: {template.get('name', '?')} ({template['id']})")
    return template["id"]


def upload_video(video_path: str | Path) -> str:
    """Upload a video to ZapCap. Returns the video ID."""
    video_path = Path(video_path)
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    with open(video_path, "rb") as f:
        resp = requests.post(
            f"{_BASE_URL}/videos",
            headers=_headers(),
            files={"file": (video_path.name, f, "video/mp4")},
            timeout=120,
        )
    resp.raise_for_status()
    video_id = resp.json()["id"]
    log.info(f"Uploaded to ZapCap: {video_path.name} → video_id={video_id}")
    return video_id


def create_task(video_id: str, template_id: str, language: str = "en") -> str:
    """Create a captioning task. Returns the task ID."""
    resp = requests.post(
        f"{_BASE_URL}/videos/{video_id}/task",
        headers={**_headers(), "Content-Type": "application/json"},
        json={
            "templateId": template_id,
            "autoApprove": True,
            "language": language,
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    task_id = data.get("taskId") or data.get("id")
    log.info(f"Caption task created: video={video_id} task={task_id} template={template_id}")
    return task_id


def poll_task(video_id: str, task_id: str) -> dict:
    """Poll a task until it completes or fails. Returns the final task object."""
    url = f"{_BASE_URL}/videos/{video_id}/task/{task_id}"
    start = time.time()

    while True:
        elapsed = time.time() - start
        if elapsed > _POLL_TIMEOUT:
            raise TimeoutError(f"ZapCap task {task_id} timed out after {_POLL_TIMEOUT}s")

        resp = requests.get(url, headers=_headers(), timeout=15)
        resp.raise_for_status()
        task = resp.json()
        status = task.get("status", "unknown")

        if status == "completed":
            log.info(f"Caption task completed: {task_id} ({elapsed:.0f}s)")
            return task
        elif status == "failed":
            error = task.get("error", "unknown error")
            raise RuntimeError(f"ZapCap task failed: {error}")

        log.info(f"Caption task {task_id}: {status} ({elapsed:.0f}s elapsed)")
        time.sleep(_POLL_INTERVAL)


def download_result(task: dict, output_path: str | Path) -> Path:
    """Download the captioned video from a completed task."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    download_url = task.get("downloadUrl")
    if not download_url:
        raise ValueError("No downloadUrl in completed task response")

    resp = requests.get(download_url, timeout=120, stream=True)
    resp.raise_for_status()

    with open(output_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)

    log.info(f"Downloaded captioned video: {output_path} ({output_path.stat().st_size} bytes)")
    return output_path


def caption_video(
    video_path: str | Path,
    output_path: str | Path,
    template_name: str | None = None,
    language: str = "en",
) -> Path:
    """End-to-end: upload video → caption → download result.

    Args:
        video_path: Path to the uncaptioned video
        output_path: Where to save the captioned video
        template_name: ZapCap template name (uses default if None)
        language: Language code for captions (default: "en")

    Returns:
        Path to the captioned video
    """
    template_id = get_template_id(template_name)
    video_id = upload_video(video_path)
    task_id = create_task(video_id, template_id, language)
    task = poll_task(video_id, task_id)
    return download_result(task, output_path)

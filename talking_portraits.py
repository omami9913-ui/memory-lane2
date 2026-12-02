"""Optional hosted SadTalker integration using Hugging Face's public Gradio API."""

from __future__ import annotations

import hashlib
import contextlib
import io
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Optional

from utils.helpers import (
    AUDIO_DIR,
    VIDEOS_DIR,
    ensure_directories,
    resolve_local_path,
    sanitize_slug,
    to_relative_data_path,
)


HUGGINGFACE_SPACE = "https://kevinwang676-sadtalker.hf.space"


def _trim_ai_audio(audio_path: str, max_seconds: float = 15.0) -> Optional[Path]:
    resolved = resolve_local_path(audio_path)
    ffmpeg = shutil.which("ffmpeg")
    if resolved is None or not resolved.is_file() or not ffmpeg:
        return None
    ensure_directories()
    out = AUDIO_DIR / f"portrait_input_{uuid.uuid4().hex[:8]}.wav"
    proc = subprocess.run(
        [
            ffmpeg, "-y", "-v", "error",
            "-i", str(resolved),
            "-t", f"{max_seconds:.2f}",
            "-ac", "1", "-ar", "16000",
            str(out),
        ],
        capture_output=True,
        timeout=30,
        check=False,
    )
    return out if proc.returncode == 0 and out.is_file() and out.stat().st_size else None


def _extract_result_path(result) -> Optional[Path]:
    if isinstance(result, str):
        candidate = Path(result)
        if candidate.is_file():
            return candidate.resolve()
    if isinstance(result, list):
        for item in result:
            found = _extract_result_path(item)
            if found:
                return found
    if isinstance(result, dict):
        for key in ("name", "path", "value"):
            if key in result:
                found = _extract_result_path(result[key])
                if found:
                    return found
    return None


def generate_talking_portrait(
    portrait_photo_path: str,
    narration_audio_path: str,
    profile_name: str = "family",
    scene_title: str = "scene",
    timeout_seconds: int = 600,
) -> tuple[bool, str, str]:
    """Generate and cache a publicly hosted SadTalker clip for one scene."""
    ensure_directories()
    photo = resolve_local_path(portrait_photo_path)
    audio = resolve_local_path(narration_audio_path)
    if photo is None or not photo.is_file():
        return False, "Selected portrait photograph could not be found.", ""
    if audio is None or not audio.is_file():
        return False, "Scene narration audio could not be found.", ""

    digest = hashlib.sha256(
        (
            str(photo.resolve()) + "|" +
            str(audio.resolve()) + "|" +
            str(photo.stat().st_mtime_ns) + "|" +
            str(audio.stat().st_mtime_ns)
        ).encode("utf-8")
    ).hexdigest()[:12]
    slug = sanitize_slug(f"{profile_name}_{scene_title}", max_len=28)
    cache_path = VIDEOS_DIR / f"talking_portrait_{slug}_{digest}.mp4"
    if cache_path.is_file() and cache_path.stat().st_size > 0:
        return True, to_relative_data_path(cache_path), "Using cached AI talking portrait."

    try:
        from gradio_client import Client
    except ImportError:
        return False, "The optional gradio_client package is not installed.", ""

    trimmed_audio = _trim_ai_audio(narration_audio_path)
    if trimmed_audio is None:
        return False, "Could not prepare the narration audio for the hosted portrait service.", ""

    try:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
        client = Client(HUGGINGFACE_SPACE)
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
            result = client.predict(
                str(photo),
                str(trimmed_audio),
                "crop",
                True,
                True,
                2,
                "256",
                0,
                fn_index=0,
                api_name=None,
            )
    except Exception as exc:
        trimmed_audio.unlink(missing_ok=True)
        return False, f"Hugging Face talking portrait generation failed: {exc}", ""

    result_path = _extract_result_path(result)
    trimmed_audio.unlink(missing_ok=True)
    if result_path is None or not result_path.is_file():
        return False, "The hosted service did not return a valid video.", ""

    try:
        shutil.copyfile(result_path, cache_path)
    except OSError as exc:
        return False, f"Could not save the generated talking portrait: {exc}", ""

    if cache_path.stat().st_size == 0:
        return False, "The generated talking portrait was empty.", ""
    return True, to_relative_data_path(cache_path), "AI-generated talking portrait created."

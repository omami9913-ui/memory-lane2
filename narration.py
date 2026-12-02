"""Offline text-to-speech narration (pyttsx3) and recorded narration management.

Design note (Kiro): pyttsx3 conflicts with Streamlit's event loop when imported
directly. All TTS synthesis runs in an isolated subprocess via _SYNTHESIZE_SCRIPT
to avoid COM/event-loop crashes on Windows and Linux.
"""

from __future__ import annotations

import json
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Optional

from utils.helpers import (
    AUDIO_DIR,
    ensure_directories,
    get_media_duration,
    sanitize_slug,
    to_relative_data_path,
    validate_and_save_audio,
)

_LIST_VOICES_SCRIPT = r"""
import json
import sys

try:
    import pyttsx3
    engine = pyttsx3.init()
    raw_voices = engine.getProperty("voices") or []
    result = []
    for v in raw_voices:
        langs = []
        for item in (getattr(v, "languages", None) or []):
            if isinstance(item, bytes):
                langs.append(item.decode("utf-8", errors="ignore"))
            else:
                langs.append(str(item))
        result.append({
            "id": str(getattr(v, "id", "")),
            "name": str(getattr(v, "name", "") or getattr(v, "id", "Default Voice")),
            "languages": langs,
        })
    print(json.dumps({"ok": True, "voices": result}))
except Exception as exc:
    print(json.dumps({"ok": False, "error": str(exc)}))
"""

_SYNTHESIZE_SCRIPT = r"""
import json
import os
import sys

payload = json.loads(sys.stdin.read())
text = payload["text"]
output_path = payload["output_path"]
voice_id = payload.get("voice_id")
rate = int(payload.get("rate", 155))

try:
    import pyttsx3
    engine = pyttsx3.init()
    if voice_id:
        try:
            engine.setProperty("voice", voice_id)
        except Exception:
            pass
    engine.setProperty("rate", rate)
    engine.setProperty("volume", 1.0)
    engine.save_to_file(text, output_path)
    engine.runAndWait()
    try:
        engine.stop()
    except Exception:
        pass
    exists = os.path.isfile(output_path) and os.path.getsize(output_path) > 0
    if not exists:
        print(json.dumps({"ok": False, "error": "TTS engine finished without producing an audio file."}))
    else:
        print(json.dumps({"ok": True}))
except Exception as exc:
    print(json.dumps({"ok": False, "error": str(exc)}))
"""


def _voice_sort_priority(voice: dict) -> tuple[int, str]:
    """Sort English storytelling voices first while retaining other system languages."""
    import re as _re

    vid = (voice.get("id") or "").lower()
    name = (voice.get("name") or "").lower()
    langs = [str(x).lower() for x in (voice.get("languages") or [])]

    is_en_us = (
        vid == "gmw/en-us"
        or "en-us" in langs
        or "en_us" in langs
        or "english (america)" in name
        or bool(_re.search(r"\b(samantha|alex|zira|david|aria)\b", name))
    )
    if is_en_us and "nyc" not in vid:
        return (0, name)

    is_en_gb = (
        vid in {"gmw/en", "gmw/en-gb-x-rp"}
        or "en-gb" in langs
        or "received pronunciation" in name
        or "great britain" in name
        or "daniel" in name
    )
    if is_en_gb:
        return (1, name)

    is_any_english = any(l.startswith("en") for l in langs) or (
        "english" in name and "latin as english" not in name
    )
    if is_any_english:
        return (2, name)

    return (3, name)


def get_available_tts_voices() -> tuple[bool, list[dict], str]:
    """
    Query offline system TTS voices via pyttsx3 in an isolated subprocess.

    Returns:
      (available: bool, voices: list[dict], message: str)
    """
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _LIST_VOICES_SCRIPT],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        stdout = (proc.stdout or "").strip()
        lines = [ln for ln in stdout.splitlines() if ln.strip().startswith("{")]
        if not lines:
            err = (proc.stderr or stdout or "Unknown TTS initialization error.").strip()
            return (
                False,
                [],
                f"Offline text-to-speech is unavailable on this system ({err}). "
                "On Linux, install 'espeak-ng'. You can still upload a recorded narration audio file.",
            )

        data = json.loads(lines[-1])
        if not data.get("ok"):
            return (
                False,
                [],
                f"Offline text-to-speech engine could not initialize ({data.get('error', 'unknown error')}). "
                "You can upload your own recorded narration instead.",
            )

        voices = data.get("voices") or []
        if not voices:
            return (
                False,
                [],
                "No offline speech voices were found on this operating system. "
                "Please upload a recorded narration file instead.",
            )

        sorted_voices = sorted(voices, key=_voice_sort_priority)
        formatted = []
        for v in sorted_voices:
            label = v["name"]
            if v["languages"]:
                lang_tag = v["languages"][0]
                if lang_tag.lower() not in label.lower():
                    label = f"{label} [{lang_tag}]"
            formatted.append(
                {
                    "id": v["id"],
                    "name": v["name"],
                    "label": label,
                }
            )
        return True, formatted, "Offline text-to-speech ready."
    except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError) as exc:
        return (
            False,
            [],
            f"Could not query offline text-to-speech voices ({exc}). "
            "You may still upload a recorded narration audio file.",
        )


def generate_tts_narration(
    text: str,
    voice_id: Optional[str] = None,
    rate: int = 152,
    profile_name: str = "biography",
) -> tuple[bool, str, float]:
    """
    Convert narration text into a local WAV file inside data/audio/ using pyttsx3.

    Returns:
      (success, relative_audio_path_or_error_message, duration_seconds)
    """
    ensure_directories()
    cleaned_text = (text or "").strip()
    if not cleaned_text:
        return False, "Narration text cannot be empty.", 0.0

    slug = sanitize_slug(profile_name, max_len=20)
    unique_id = uuid.uuid4().hex[:8]
    out_path: Path = AUDIO_DIR / f"tts_{slug}_{unique_id}.wav"

    payload = json.dumps(
        {
            "text": cleaned_text,
            "output_path": str(out_path),
            "voice_id": voice_id,
            "rate": max(110, min(210, int(rate))),
        }
    )

    try:
        proc = subprocess.run(
            [sys.executable, "-c", _SYNTHESIZE_SCRIPT],
            input=payload,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        stdout = (proc.stdout or "").strip()
        json_lines = [ln for ln in stdout.splitlines() if ln.strip().startswith("{")]
        if json_lines:
            result = json.loads(json_lines[-1])
            if not result.get("ok"):
                return (
                    False,
                    f"Offline narration failed: {result.get('error')}. "
                    "You can upload a manually recorded audio file instead.",
                    0.0,
                )
        elif proc.returncode != 0:
            err = (proc.stderr or stdout or "Unknown TTS error").strip()
            return (
                False,
                f"Offline narration failed ({err}). Please try uploading a recorded narration file.",
                0.0,
            )

        if not out_path.is_file() or out_path.stat().st_size == 0:
            return (
                False,
                "Offline text-to-speech did not produce a valid audio file on this system. "
                "Please upload a recorded narration file instead.",
                0.0,
            )

        rel_path = to_relative_data_path(out_path)
        duration = get_media_duration(rel_path)
        return True, rel_path, duration
    except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError) as exc:
        return (
            False,
            f"Narration synthesis encountered an error ({exc}). "
            "You can still use a recorded narration audio file.",
            0.0,
        )


def save_uploaded_narration(file_bytes: bytes, original_filename: str) -> tuple[bool, str, float]:
    """Validate and save a manually recorded narration file into data/audio/."""
    ok, path_or_err = validate_and_save_audio(file_bytes, original_filename, prefix="recorded")
    if not ok:
        return False, path_or_err, 0.0
    duration = get_media_duration(path_or_err)
    return True, path_or_err, duration


def save_uploaded_music(file_bytes: bytes, original_filename: str) -> tuple[bool, str, float]:
    """Validate and save a background music file into data/audio/."""
    ok, path_or_err = validate_and_save_audio(file_bytes, original_filename, prefix="music")
    if not ok:
        return False, path_or_err, 0.0
    duration = get_media_duration(path_or_err)
    return True, path_or_err, duration

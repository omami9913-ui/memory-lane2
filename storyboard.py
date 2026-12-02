"""Storyboard helpers for chronological, scene-based memory films."""

from __future__ import annotations

import re
from typing import Iterable

from timeline import build_chronological_timeline, detect_milestone_label


def split_biography_into_scenes(profile: dict, photos: list[dict], biography: str) -> list[dict]:
    """Split an existing biography into editable chronological scenes."""
    paragraphs = [
        re.sub(r"\s+", " ", p).strip()
        for p in (biography or "").split("\n\n")
        if re.sub(r"\s+", " ", p).strip()
    ]
    if not paragraphs:
        paragraphs = [f"The life story of {profile.get('full_name') or 'a cherished family member'}."]

    timeline = build_chronological_timeline(profile, photos)
    dated = [p for p in timeline if p.get("has_date")]
    undated = [p for p in timeline if not p.get("has_date")]
    ordered = dated + undated

    scenes: list[dict] = []
    for index, narration in enumerate(paragraphs):
        if index == 0:
            title = "Opening & Family Origins"
            period = (
                profile.get("birth_date_display")
                or profile.get("birth_date_display")
                or "Life & family roots"
            )
            scene_photos = ordered[:1] if ordered else []
        elif index >= len(paragraphs) - 1:
            title = "Legacy & Closing Reflection"
            period = profile.get("death_date_display") or "Legacy"
            scene_photos = ordered[-2:] if len(ordered) >= 2 else ordered[-1:]
        else:
            start = max(0, (index - 1) * 2)
            scene_photos = ordered[start:start + 2]
            milestone = ""
            if scene_photos:
                milestone = detect_milestone_label(
                    " ".join(str(p.get("title") or "") for p in scene_photos),
                    " ".join(str(p.get("description") or "") for p in scene_photos),
                    " ".join(str(p.get("memory_story") or "") for p in scene_photos),
                ) or ""
            title = milestone or f"Chapter {index}"
            period = (
                scene_photos[0].get("event_date_display")
                if scene_photos
                else f"Chapter {index}"
            )

        scenes.append(
            {
                "id": f"scene_{index + 1}",
                "title": title,
                "period": period or "",
                "narration": narration,
                "photo_ids": [int(p["id"]) for p in scene_photos],
                "durations": {},
                "movements": {},
                "ai_enabled": False,
                "portrait_photo_id": None,
                "talking_portrait_path": None,
                "audio_path": None,
                "audio_duration": 0.0,
            }
        )
    return scenes


def rebalance_scene_photo_durations(
    scene: dict,
    narration_duration: float,
) -> dict:
    """Assign or preserve per-photo durations that collectively fill narration."""
    photo_ids: Iterable[int] = scene.get("photo_ids") or []
    ids = [int(pid) for pid in photo_ids]
    if not ids:
        return scene

    durations = dict(scene.get("durations") or {})
    set_ids = [pid for pid in ids if pid in durations]
    if set_ids:
        total_set = sum(max(1.0, float(durations[pid])) for pid in set_ids)
        remaining = max(1.0, float(narration_duration))
        for pid in ids:
            if pid not in durations:
                durations[pid] = round(max(2.0, remaining / len(ids)), 2)
        scale = remaining / max(remaining, sum(max(1.0, float(durations[pid])) for pid in ids))
        for pid in ids:
            durations[pid] = round(max(1.0, float(durations[pid]) * scale), 2)
    else:
        each = max(2.0, float(narration_duration) / len(ids))
        durations = {pid: round(each, 2) for pid in ids}

    scene["durations"] = durations
    return scene

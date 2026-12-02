"""Chronological timeline organization and milestone detection for Memory Lane."""

from __future__ import annotations

import re
from typing import Optional

MILESTONE_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("Birth & Childhood", ("born", "birth", "baby", "infant", "childhood", "toddler", "christening", "baptism")),
    ("Education", ("school", "graduation", "graduated", "college", "university", "diploma", "class of")),
    ("Wedding & Marriage", ("wedding", "married", "marriage", "bride", "groom", "honeymoon", "engagement", "engaged")),
    ("Service & Career", ("military", "army", "navy", "service", "uniform", "first job", "career", "workshop", "office", "retirement", "retired")),
    ("Family & Parenthood", ("newborn", "first child", "children", "grandchildren", "grandbaby", "reunion", "mother", "father", "grandmother", "grandfather")),
    ("Home & Travels", ("new home", "first house", "moved", "homestead", "voyage", "trip", "vacation", "holiday", "summer at")),
    ("Celebration & Milestone", ("anniversary", "birthday", "jubilee", "celebration", "christmas", "thanksgiving")),
]


def detect_milestone_label(title: str, description: str, memory_story: str = "") -> Optional[str]:
    """
    Identify a milestone category strictly from user-provided text without
    inferring or inventing external facts.
    """
    combined = f"{title or ''} {description or ''} {memory_story or ''}".lower()
    for label, keywords in MILESTONE_KEYWORDS:
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", combined):
                return label
    return None


def compute_age_label(
    birth_year: Optional[int],
    birth_approx: bool,
    event_year: Optional[int],
    event_approx: bool,
) -> Optional[str]:
    """Compute an honest age indicator only when both birth year and photo year exist."""
    if birth_year is None or event_year is None:
        return None
    diff = event_year - birth_year
    if diff < 0 or diff > 125:
        return None
    if diff == 0:
        return "Infancy" if not (birth_approx or event_approx) else "Around infancy"
    if birth_approx or event_approx:
        return f"Around age {diff}"
    return f"Age {diff}"


def decade_heading(event_year: Optional[int]) -> str:
    """Return a clean era heading for grouping timeline moments."""
    if event_year is None:
        return "Undated Keepsakes"
    decade = (event_year // 10) * 10
    return f"The {decade}s"


def build_chronological_timeline(profile: dict, photos: list[dict]) -> list[dict]:
    """
    Return photographs sorted in chronological order and enriched with
    display-ready metadata (era heading, optional age note, milestone badge,
    and date certainty flag).
    """
    birth_year = profile.get("birth_year")
    birth_approx = bool(profile.get("birth_approx", 0))

    sorted_photos = sorted(
        photos,
        key=lambda p: (p.get("sort_key") or "9999-99-99", p.get("id") or 0),
    )

    timeline_items: list[dict] = []
    for idx, photo in enumerate(sorted_photos, start=1):
        event_year = photo.get("event_year")
        is_approx = bool(photo.get("is_approximate", 1))
        has_date = bool((photo.get("event_date_raw") or "").strip()) and (
            photo.get("sort_key") != "9999-99-99"
        )

        date_badge = (
            photo.get("event_date_display")
            if has_date and photo.get("event_date_display")
            else "Date unknown"
        )

        age_label = compute_age_label(
            birth_year=birth_year,
            birth_approx=birth_approx,
            event_year=event_year,
            event_approx=is_approx,
        )
        milestone = detect_milestone_label(
            photo.get("title", ""),
            photo.get("description", ""),
            photo.get("memory_story", ""),
        )

        item = dict(photo)
        item.update(
            {
                "sequence_number": idx,
                "has_date": has_date,
                "date_badge": date_badge,
                "certainty_note": (
                    "Exact date"
                    if (has_date and not is_approx)
                    else ("Approximate date" if has_date else "Date unrecorded")
                ),
                "age_label": age_label,
                "era_heading": decade_heading(event_year if has_date else None),
                "milestone_label": milestone,
            }
        )
        timeline_items.append(item)

    return timeline_items

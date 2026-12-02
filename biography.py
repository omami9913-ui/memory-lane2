"""Offline, template-driven chronological family biography generator."""

from __future__ import annotations

import re
from timeline import build_chronological_timeline


def _ensure_period(text: str) -> str:
    """Ensure a non-empty clause ends with terminal punctuation."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    if cleaned[-1] not in ".!?\"'”":
        return cleaned + "."
    return cleaned


def _lowercase_first_if_safe(text: str) -> str:
    """Lowercase the first character only when not likely a proper noun or acronym."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    first_word = cleaned.split()[0].strip(",.;:")
    if first_word.lower() in {
        "a", "an", "the", "at", "in", "on", "DURING".lower(), "taken",
        "captured", "celebrating", "visiting", "standing", "sitting",
        "gathered", "working", "holding", "smiling", "family", "summer",
        "winter", "spring", "autumn", "fall", "early", "late",
    }:
        return cleaned[0].lower() + cleaned[1:]
    return cleaned


def _first_name(full_name: str) -> str:
    parts = (full_name or "").strip().split()
    return parts[0] if parts else "this cherished relative"


def _build_opening_paragraph(profile: dict) -> tuple[str, list[str]]:
    """Construct the introductory biographical paragraph and track missing profile info."""
    full_name = (profile.get("full_name") or "Beloved Family Member").strip()
    first_name = _first_name(full_name)

    birth_display = (profile.get("birth_date_display") or "").strip()
    birth_approx = bool(profile.get("birth_approx", 0))
    death_display = (profile.get("death_date_display") or "").strip()
    death_approx = bool(profile.get("death_approx", 0))
    short_desc = (profile.get("short_description") or "").strip()
    relationships = (profile.get("relationships") or "").strip()

    missing_notes: list[str] = []
    sentences: list[str] = []

    if birth_display:
        if birth_approx:
            sentences.append(
                f"The story of {full_name} began around {birth_display}, "
                f"though the exact day of birth remains uncertain in the family's records."
            )
        else:
            sentences.append(f"The story of {full_name} began on {birth_display}.")
    else:
        sentences.append(
            f"Though an exact birth date has not yet been recorded in the family archive, "
            f"the life of {full_name} endures vividly through the memories and photographs kept by loved ones."
        )
        missing_notes.append("an exact birth date")

    if death_display:
        if death_approx:
            sentences.append(
                f"Remembered with lasting tenderness following their passing around {death_display} "
                f"(exact date uncertain), {first_name} left behind a legacy woven into every generation that followed."
            )
        else:
            sentences.append(
                f"Remembered with lasting tenderness following their passing on {death_display}, "
                f"{first_name} left behind a legacy woven into the heart of the family."
            )

    if short_desc:
        sentences.append(_ensure_period(short_desc))
    else:
        missing_notes.append("a personal character summary")

    if relationships:
        rel_clean = relationships.rstrip(".")
        sentences.append(
            f"Within the family circle, {first_name}'s life was anchored by treasured bonds: {rel_clean}."
        )

    return " ".join(sentences), missing_notes


def _describe_single_entry(entry: dict, first_name: str, position_idx: int) -> str:
    """Turn a single chronological timeline entry into warm, strictly factual prose."""
    title = (entry.get("title") or "Untitled Family Photograph").strip()
    has_date = bool(entry.get("has_date"))
    date_badge = (entry.get("date_badge") or "").strip()
    is_approx = bool(entry.get("is_approximate", 1))
    age_label = entry.get("age_label")
    milestone = entry.get("milestone_label")
    description = (entry.get("description") or "").strip()
    people = (entry.get("people") or "").strip()
    memory_story = (entry.get("memory_story") or "").strip()

    # Build a natural temporal lead-in that honestly reflects certainty
    age_phrase = f" ({age_label.lower()})" if age_label else ""
    if has_date:
        if is_approx:
            if date_badge.lower().startswith("c.") or "s" in date_badge[-2:]:
                time_lead_options = [
                    f"Around {date_badge}{age_phrase}",
                    f"In a photograph dated approximately to {date_badge}{age_phrase}",
                    f"Near {date_badge}{age_phrase}",
                ]
            else:
                time_lead_options = [
                    f"In {date_badge}{age_phrase}",
                    f"Around {date_badge}{age_phrase}",
                    f"As the calendar turned to {date_badge}{age_phrase}",
                ]
        else:
            time_lead_options = [
                f"On {date_badge}{age_phrase}",
                f"When {date_badge} arrived{age_phrase}",
                f"Dated {date_badge}{age_phrase}",
            ]
        time_lead = time_lead_options[position_idx % len(time_lead_options)]
    else:
        time_lead = "In an undated photograph from the collection"

    sentences: list[str] = []

    if milestone:
        opening = (
            f"{time_lead}, an important chapter of {milestone.lower()} was preserved in "
            f'"{title}"'
        )
    else:
        opening = f'{time_lead}, a cherished moment was captured in "{title}"'

    if people:
        opening += f", featuring {people.rstrip('.')}"

    if description:
        lowered = _lowercase_first_if_safe(description.rstrip("."))
        # Decide whether description reads as a complete sentence or participial phrase
        if re.match(r"^(he|she|they|we|it|this|that|there)\b", description.strip(), flags=re.IGNORECASE):
            sentences.append(opening + ".")
            sentences.append(_ensure_period(description))
        else:
            sentences.append(f"{opening} — {lowered}.")
    else:
        sentences.append(
            f"{opening}, though the specific circumstances of the occasion were left unrecorded."
        )

    if memory_story:
        clean_story = _ensure_period(memory_story)
        story_intros = [
            f"As family memory holds it: {clean_story}",
            f"Loved ones still recall the story behind the frame: {clean_story}",
            f"In the family's telling, {clean_story[0].lower() + clean_story[1:] if len(clean_story) > 1 and not clean_story.startswith('I ') else clean_story}",
        ]
        sentences.append(story_intros[position_idx % len(story_intros)])

    return " ".join(sentences)


def generate_biography(profile: dict, photos: list[dict]) -> str:
    """
    Generate a warm, chronological, strictly factual family biography from
    local profile details and photograph memories.
    """
    if not profile:
        return ""

    full_name = (profile.get("full_name") or "Beloved Family Member").strip()
    first_name = _first_name(full_name)

    paragraphs: list[str] = []
    opening_para, missing_profile_items = _build_opening_paragraph(profile)
    paragraphs.append(opening_para)

    timeline_items = build_chronological_timeline(profile, photos)

    if not timeline_items:
        paragraphs.append(
            f"No dated photographs or personal event descriptions have been added to {first_name}'s "
            f"timeline yet. As family photographs, approximate years, and personal recollections are "
            f"gathered, the fuller chronology of {first_name}'s life can be woven into these pages."
        )
        paragraphs.append(
            f"Even where written dates or details remain incomplete, the memory of {full_name} "
            f"continues to hold a treasured place in the family's story."
        )
        return "\n\n".join(paragraphs)

    dated_entries = [item for item in timeline_items if item.get("has_date")]
    undated_entries = [item for item in timeline_items if not item.get("has_date")]

    approx_count = sum(1 for item in dated_entries if item.get("is_approximate"))
    missing_desc_count = sum(
        1
        for item in timeline_items
        if not (item.get("description") or "").strip()
        and not (item.get("memory_story") or "").strip()
    )

    # Group dated entries into readable narrative paragraphs (up to 2 memories per paragraph)
    chunk_size = 2
    for chunk_start in range(0, len(dated_entries), chunk_size):
        chunk = dated_entries[chunk_start : chunk_start + chunk_size]
        chunk_prose = [
            _describe_single_entry(entry, first_name, chunk_start + offset)
            for offset, entry in enumerate(chunk)
        ]
        paragraphs.append(" ".join(chunk_prose))

    # Handle undated entries honestly in their own clearly marked section
    if undated_entries:
        if len(undated_entries) == 1:
            only_entry = undated_entries[0]
            undated_body = _describe_single_entry(only_entry, first_name, len(dated_entries))
            paragraphs.append(
                f"One photograph in the archive carries no recorded date, so its exact place along "
                f"the timeline remains uncertain. {undated_body}"
            )
        else:
            undated_prose = [
                _describe_single_entry(entry, first_name, len(dated_entries) + idx)
                for idx, entry in enumerate(undated_entries)
            ]
            paragraphs.append(
                f"Several keepsake photographs in {first_name}'s collection do not yet have "
                f"known dates, leaving their exact chronological order uncertain, yet their meaning "
                f"endures. " + " ".join(undated_prose)
            )

    # Closing reflection + transparent acknowledgment of uncertain/missing records
    transparency_clauses: list[str] = []
    if missing_profile_items:
        transparency_clauses.append(" and ".join(missing_profile_items))
    if approx_count > 0:
        word = "date" if approx_count == 1 else "dates"
        transparency_clauses.append(f"exact calendar days for {approx_count} approximate {word}")
    if undated_entries:
        word = "photograph" if len(undated_entries) == 1 else "photographs"
        transparency_clauses.append(f"the year of {len(undated_entries)} undated {word}")
    if missing_desc_count > 0:
        word = "photograph" if missing_desc_count == 1 else "photographs"
        transparency_clauses.append(f"fuller background stories for {missing_desc_count} {word}")

    closing_sentences: list[str] = []
    if transparency_clauses:
        joined_gaps = ", ".join(transparency_clauses[:-1])
        if len(transparency_clauses) > 1:
            joined_gaps = f"{joined_gaps}, and {transparency_clauses[-1]}"
        else:
            joined_gaps = transparency_clauses[0]
        closing_sentences.append(
            f"Some threads of the record remain open — including {joined_gaps} — reminding us "
            f"that every family history is pieced together from treasured fragments."
        )

    closing_sentences.append(
        f"Through each preserved photograph and spoken recollection, the warmth, presence, and "
        f"story of {full_name} continue to live on for generations to come."
    )
    paragraphs.append(" ".join(closing_sentences))

    return "\n\n".join(paragraphs)

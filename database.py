"""Local SQLite persistence layer for Memory Lane.

Design note (Kiro): save_biography uses INSERT ... ON CONFLICT upsert to avoid
a DELETE+INSERT gap where the biography would momentarily not exist. All file
deletions check shared references before removing anything from disk.
"""

from __future__ import annotations

import datetime
import sqlite3
from contextlib import contextmanager
from typing import Iterator, Optional

from utils.helpers import (
    AUDIO_DIR,
    DB_PATH,
    PHOTOS_DIR,
    VIDEOS_DIR,
    ensure_directories,
    safe_delete_file,
)


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Open a local SQLite connection with foreign keys enabled and row dictionaries."""
    ensure_directories()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create all database tables if they do not exist."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                birth_date_raw TEXT DEFAULT '',
                birth_date_display TEXT DEFAULT '',
                birth_year INTEGER,
                birth_approx INTEGER DEFAULT 0,
                death_date_raw TEXT DEFAULT '',
                death_date_display TEXT DEFAULT '',
                death_year INTEGER,
                death_approx INTEGER DEFAULT 0,
                short_description TEXT DEFAULT '',
                relationships TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id INTEGER NOT NULL,
                file_path TEXT NOT NULL,
                title TEXT NOT NULL,
                event_date_raw TEXT DEFAULT '',
                event_date_display TEXT DEFAULT '',
                sort_key TEXT DEFAULT '9999-99-99',
                event_year INTEGER,
                is_approximate INTEGER DEFAULT 1,
                description TEXT DEFAULT '',
                people TEXT DEFAULT '',
                memory_story TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS timeline_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id INTEGER NOT NULL,
                photo_id INTEGER,
                event_title TEXT NOT NULL,
                event_date_display TEXT DEFAULT '',
                sort_key TEXT DEFAULT '9999-99-99',
                event_year INTEGER,
                is_approximate INTEGER DEFAULT 1,
                summary TEXT DEFAULT '',
                memory_note TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE,
                FOREIGN KEY (photo_id) REFERENCES photos(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS biographies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id INTEGER NOT NULL UNIQUE,
                content TEXT NOT NULL DEFAULT '',
                is_edited INTEGER DEFAULT 0,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS audio_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id INTEGER NOT NULL,
                audio_type TEXT NOT NULL,
                label TEXT NOT NULL,
                file_path TEXT NOT NULL,
                duration_sec REAL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS videos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id INTEGER NOT NULL,
                photo_id INTEGER,
                video_type TEXT NOT NULL,
                effect_type TEXT DEFAULT '',
                title TEXT NOT NULL,
                file_path TEXT NOT NULL,
                duration_sec REAL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE,
                FOREIGN KEY (photo_id) REFERENCES photos(id) ON DELETE SET NULL
            );
            """
        )


# ---------------------------------------------------------------------------
# Family Member Profiles
# ---------------------------------------------------------------------------

def create_profile(
    full_name: str,
    birth_info: dict,
    death_info: dict,
    short_description: str = "",
    relationships: str = "",
) -> int:
    """Insert a new family member profile and return its ID."""
    now = _utc_now()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO profiles (
                full_name,
                birth_date_raw, birth_date_display, birth_year, birth_approx,
                death_date_raw, death_date_display, death_year, death_approx,
                short_description, relationships,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                full_name.strip(),
                birth_info.get("raw", ""),
                birth_info.get("display", "") if birth_info.get("raw") else "",
                birth_info.get("year"),
                1 if birth_info.get("is_approximate") else 0,
                death_info.get("raw", ""),
                death_info.get("display", "") if death_info.get("raw") else "",
                death_info.get("year"),
                1 if death_info.get("is_approximate") else 0,
                short_description.strip(),
                relationships.strip(),
                now,
                now,
            ),
        )
        return int(cursor.lastrowid)


def update_profile(
    profile_id: int,
    full_name: str,
    birth_info: dict,
    death_info: dict,
    short_description: str = "",
    relationships: str = "",
) -> None:
    """Update an existing family member profile."""
    now = _utc_now()
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE profiles
            SET full_name = ?,
                birth_date_raw = ?,
                birth_date_display = ?,
                birth_year = ?,
                birth_approx = ?,
                death_date_raw = ?,
                death_date_display = ?,
                death_year = ?,
                death_approx = ?,
                short_description = ?,
                relationships = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                full_name.strip(),
                birth_info.get("raw", ""),
                birth_info.get("display", "") if birth_info.get("raw") else "",
                birth_info.get("year"),
                1 if birth_info.get("is_approximate") else 0,
                death_info.get("raw", ""),
                death_info.get("display", "") if death_info.get("raw") else "",
                death_info.get("year"),
                1 if death_info.get("is_approximate") else 0,
                short_description.strip(),
                relationships.strip(),
                now,
                profile_id,
            ),
        )


def list_profiles() -> list[dict]:
    """Return all family member profiles ordered by most recently updated."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM profiles ORDER BY updated_at DESC, id DESC"
        ).fetchall()
        return [dict(row) for row in rows]


def get_profile(profile_id: int) -> Optional[dict]:
    """Return a single profile by ID, or None if not found."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM profiles WHERE id = ?", (profile_id,)
        ).fetchone()
        return dict(row) if row else None


def delete_profile(profile_id: int) -> None:
    """Delete a profile and safely remove only unshared local media files."""
    with get_connection() as conn:
        photo_paths = [
            r["file_path"]
            for r in conn.execute(
                "SELECT file_path FROM photos WHERE profile_id = ?", (profile_id,)
            ).fetchall()
        ]
        audio_paths = [
            r["file_path"]
            for r in conn.execute(
                "SELECT file_path FROM audio_files WHERE profile_id = ?", (profile_id,)
            ).fetchall()
        ]
        video_paths = [
            r["file_path"]
            for r in conn.execute(
                "SELECT file_path FROM videos WHERE profile_id = ?", (profile_id,)
            ).fetchall()
        ]

        conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))

        for p_path in set(photo_paths):
            still_used = conn.execute(
                "SELECT COUNT(*) AS c FROM photos WHERE file_path = ?", (p_path,)
            ).fetchone()["c"]
            if still_used == 0:
                safe_delete_file(p_path, PHOTOS_DIR)

        for a_path in set(audio_paths):
            still_used = conn.execute(
                "SELECT COUNT(*) AS c FROM audio_files WHERE file_path = ?", (a_path,)
            ).fetchone()["c"]
            if still_used == 0:
                safe_delete_file(a_path, AUDIO_DIR)

        for v_path in set(video_paths):
            still_used = conn.execute(
                "SELECT COUNT(*) AS c FROM videos WHERE file_path = ?", (v_path,)
            ).fetchone()["c"]
            if still_used == 0:
                safe_delete_file(v_path, VIDEOS_DIR)


# ---------------------------------------------------------------------------
# Photographs & Chronological Timeline Entries
# ---------------------------------------------------------------------------

def add_photo(
    profile_id: int,
    file_path: str,
    title: str,
    date_info: dict,
    description: str = "",
    people: str = "",
    memory_story: str = "",
) -> int:
    """Add a photograph and sync its timeline event record."""
    now = _utc_now()
    clean_title = title.strip() or "Untitled Family Photograph"
    date_display = date_info.get("display", "Date unknown")
    sort_key = date_info.get("sort_key", "9999-99-99")
    event_year = date_info.get("year")
    is_approx = 1 if date_info.get("is_approximate", True) else 0

    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO photos (
                profile_id, file_path, title,
                event_date_raw, event_date_display, sort_key, event_year, is_approximate,
                description, people, memory_story, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                profile_id,
                file_path,
                clean_title,
                date_info.get("raw", ""),
                date_display,
                sort_key,
                event_year,
                is_approx,
                description.strip(),
                people.strip(),
                memory_story.strip(),
                now,
            ),
        )
        photo_id = int(cursor.lastrowid)

        conn.execute(
            """
            INSERT INTO timeline_events (
                profile_id, photo_id, event_title,
                event_date_display, sort_key, event_year, is_approximate,
                summary, memory_note, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                profile_id,
                photo_id,
                clean_title,
                date_display,
                sort_key,
                event_year,
                is_approx,
                description.strip(),
                memory_story.strip(),
                now,
            ),
        )
        conn.execute(
            "UPDATE profiles SET updated_at = ? WHERE id = ?", (now, profile_id)
        )
        return photo_id


def update_photo(
    photo_id: int,
    title: str,
    date_info: dict,
    description: str = "",
    people: str = "",
    memory_story: str = "",
) -> None:
    """Update metadata for an existing photograph and sync its timeline event."""
    clean_title = title.strip() or "Untitled Family Photograph"
    date_display = date_info.get("display", "Date unknown")
    sort_key = date_info.get("sort_key", "9999-99-99")
    event_year = date_info.get("year")
    is_approx = 1 if date_info.get("is_approximate", True) else 0

    with get_connection() as conn:
        row = conn.execute(
            "SELECT profile_id FROM photos WHERE id = ?", (photo_id,)
        ).fetchone()
        if not row:
            return
        profile_id = row["profile_id"]

        conn.execute(
            """
            UPDATE photos
            SET title = ?,
                event_date_raw = ?,
                event_date_display = ?,
                sort_key = ?,
                event_year = ?,
                is_approximate = ?,
                description = ?,
                people = ?,
                memory_story = ?
            WHERE id = ?
            """,
            (
                clean_title,
                date_info.get("raw", ""),
                date_display,
                sort_key,
                event_year,
                is_approx,
                description.strip(),
                people.strip(),
                memory_story.strip(),
                photo_id,
            ),
        )
        conn.execute(
            """
            UPDATE timeline_events
            SET event_title = ?,
                event_date_display = ?,
                sort_key = ?,
                event_year = ?,
                is_approximate = ?,
                summary = ?,
                memory_note = ?
            WHERE photo_id = ?
            """,
            (
                clean_title,
                date_display,
                sort_key,
                event_year,
                is_approx,
                description.strip(),
                memory_story.strip(),
                photo_id,
            ),
        )
        conn.execute(
            "UPDATE profiles SET updated_at = ? WHERE id = ?", (_utc_now(), profile_id)
        )


def get_photos_for_profile(profile_id: int, chronological: bool = True) -> list[dict]:
    """Fetch all photographs for a profile, optionally sorted chronologically."""
    order_clause = "sort_key ASC, id ASC" if chronological else "id DESC"
    with get_connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM photos WHERE profile_id = ? ORDER BY {order_clause}",
            (profile_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_photo(photo_id: int) -> Optional[dict]:
    """Fetch a single photograph record by ID."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM photos WHERE id = ?", (photo_id,)
        ).fetchone()
        return dict(row) if row else None


def delete_photo(photo_id: int) -> None:
    """
    Delete a single photograph entry and its single-photo animations without
    affecting any other photographs, profiles, or exported memory films.
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT profile_id, file_path FROM photos WHERE id = ?", (photo_id,)
        ).fetchone()
        if not row:
            return

        photo_path = row["file_path"]
        anim_rows = conn.execute(
            "SELECT id, file_path FROM videos WHERE photo_id = ? AND video_type = 'photo_animation'",
            (photo_id,),
        ).fetchall()

        for anim in anim_rows:
            conn.execute("DELETE FROM videos WHERE id = ?", (anim["id"],))

        conn.execute("DELETE FROM photos WHERE id = ?", (photo_id,))

        # Only delete image file if no other photo row references it
        remaining_photo_refs = conn.execute(
            "SELECT COUNT(*) AS c FROM photos WHERE file_path = ?", (photo_path,)
        ).fetchone()["c"]
        if remaining_photo_refs == 0:
            safe_delete_file(photo_path, PHOTOS_DIR)

        for anim in anim_rows:
            remaining_vid_refs = conn.execute(
                "SELECT COUNT(*) AS c FROM videos WHERE file_path = ?",
                (anim["file_path"],),
            ).fetchone()["c"]
            if remaining_vid_refs == 0:
                safe_delete_file(anim["file_path"], VIDEOS_DIR)


# ---------------------------------------------------------------------------
# Biographies
# ---------------------------------------------------------------------------

def get_biography(profile_id: int) -> Optional[dict]:
    """Return the stored biography record for a profile, if any."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM biographies WHERE profile_id = ?", (profile_id,)
        ).fetchone()
        return dict(row) if row else None


def save_biography(profile_id: int, content: str, is_edited: bool = False) -> None:
    """Insert or update a profile's biography text."""
    now = _utc_now()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO biographies (profile_id, content, is_edited, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(profile_id) DO UPDATE SET
                content = excluded.content,
                is_edited = excluded.is_edited,
                updated_at = excluded.updated_at
            """,
            (profile_id, content.strip(), 1 if is_edited else 0, now),
        )


# ---------------------------------------------------------------------------
# Audio Files (TTS Narration, Recorded Narration, Background Music)
# ---------------------------------------------------------------------------

def save_audio_record(
    profile_id: int,
    audio_type: str,
    label: str,
    file_path: str,
    duration_sec: float = 0.0,
) -> int:
    """Store a generated or uploaded audio file path in SQLite."""
    now = _utc_now()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO audio_files (profile_id, audio_type, label, file_path, duration_sec, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (profile_id, audio_type, label.strip(), file_path, float(duration_sec), now),
        )
        return int(cursor.lastrowid)


def get_audio_files(profile_id: int, audio_type: Optional[str] = None) -> list[dict]:
    """Return saved audio records for a profile, optionally filtered by audio_type."""
    with get_connection() as conn:
        if audio_type:
            rows = conn.execute(
                """
                SELECT * FROM audio_files
                WHERE profile_id = ? AND audio_type = ?
                ORDER BY id DESC
                """,
                (profile_id, audio_type),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audio_files WHERE profile_id = ? ORDER BY id DESC",
                (profile_id,),
            ).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Generated Videos (Feature Two Photo Animations & Feature Three Memory Films)
# ---------------------------------------------------------------------------

def save_video_record(
    profile_id: int,
    video_type: str,
    title: str,
    file_path: str,
    duration_sec: float = 0.0,
    photo_id: Optional[int] = None,
    effect_type: str = "",
) -> int:
    """Record a generated photo animation or memory film in SQLite."""
    now = _utc_now()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO videos (
                profile_id, photo_id, video_type, effect_type,
                title, file_path, duration_sec, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                profile_id,
                photo_id,
                video_type,
                effect_type,
                title.strip(),
                file_path,
                float(duration_sec),
                now,
            ),
        )
        return int(cursor.lastrowid)


def get_videos_for_profile(profile_id: int, video_type: Optional[str] = None) -> list[dict]:
    """Return generated videos for a profile, newest first."""
    with get_connection() as conn:
        if video_type:
            rows = conn.execute(
                """
                SELECT * FROM videos
                WHERE profile_id = ? AND video_type = ?
                ORDER BY id DESC
                """,
                (profile_id, video_type),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM videos WHERE profile_id = ? ORDER BY id DESC",
                (profile_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def get_latest_photo_animation(photo_id: int, effect_type: Optional[str] = None) -> Optional[dict]:
    """Return the most recent Feature Two animation clip for a given photograph."""
    with get_connection() as conn:
        if effect_type:
            row = conn.execute(
                """
                SELECT * FROM videos
                WHERE photo_id = ? AND video_type = 'photo_animation' AND effect_type = ?
                ORDER BY id DESC LIMIT 1
                """,
                (photo_id, effect_type),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM videos
                WHERE photo_id = ? AND video_type = 'photo_animation'
                ORDER BY id DESC LIMIT 1
                """,
                (photo_id,),
            ).fetchone()
        return dict(row) if row else None

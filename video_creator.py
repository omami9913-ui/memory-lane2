"""Memory film assembler combining photographs, Feature Two animations, captions, narration, and music."""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
import textwrap
import uuid
from pathlib import Path
from typing import Callable, Iterator, Optional

from PIL import Image, ImageDraw

from animation import (
    OUTPUT_HEIGHT,
    OUTPUT_WIDTH,
    iter_animated_frames,
    normalize_effect_key,
    prepare_nostalgic_canvas,
)
from utils.helpers import (
    VIDEOS_DIR,
    check_ffmpeg_available,
    ensure_directories,
    file_exists_nonempty,
    get_media_duration,
    load_font,
    resolve_local_path,
    sanitize_slug,
    to_relative_data_path,
)

FILM_FPS = 24
OPENING_DURATION_SEC = 3.8
CLOSING_DURATION_SEC = 4.2
TRANSITION_DURATION_SEC = 0.75
DEFAULT_CLOSING_MESSAGE = (
    "Forever in our hearts — every story remembered is a light carried forward."
)


def _draw_centered_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    y: int,
    font,
    fill: tuple[int, int, int],
    width: int = OUTPUT_WIDTH,
) -> int:
    """Draw horizontally centered single-line text and return its height."""
    bbox = draw.textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    x = (width - text_w) // 2
    draw.text((x, y), text, font=font, fill=fill)
    return text_h


def _create_parchment_dark_background(
    width: int = OUTPUT_WIDTH,
    height: int = OUTPUT_HEIGHT,
) -> Image.Image:
    """Render an atmospheric warm charcoal-and-sepia archival title card canvas."""
    base = Image.new("RGB", (width, height), (24, 21, 18))
    draw = ImageDraw.Draw(base)

    # Subtle radial warm glow in the center via concentric ovals
    cx, cy = width // 2, height // 2
    for step in range(18, 0, -1):
        frac = step / 18.0
        rx = int(width * 0.56 * frac)
        ry = int(height * 0.60 * frac)
        shade_r = int(24 + (18 * (1.0 - frac)))
        shade_g = int(21 + (14 * (1.0 - frac)))
        shade_b = int(18 + (10 * (1.0 - frac)))
        draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(shade_r, shade_g, shade_b))

    # Double vintage hairline frame in muted antique gold
    outer_pad = 38
    inner_pad = 46
    draw.rectangle(
        [outer_pad, outer_pad, width - outer_pad, height - outer_pad],
        outline=(158, 132, 92),
        width=2,
    )
    draw.rectangle(
        [inner_pad, inner_pad, width - inner_pad, height - inner_pad],
        outline=(98, 82, 58),
        width=1,
    )
    return base


def render_opening_title_card(profile: dict) -> Image.Image:
    """Render the opening 'Memory Lane' + family member name screen."""
    card = _create_parchment_dark_background()
    draw = ImageDraw.Draw(card)

    kicker_font = load_font(22, serif=False, bold=False)
    brand_font = load_font(34, serif=True, bold=True)
    name_font = load_font(54, serif=True, bold=True)
    dates_font = load_font(26, serif=True, bold=False)

    full_name = (profile.get("full_name") or "A Cherished Life").strip()
    birth_disp = (profile.get("birth_date_display") or "").strip()
    death_disp = (profile.get("death_date_display") or "").strip()

    if birth_disp and death_disp:
        lifespan = f"{birth_disp}  —  {death_disp}"
    elif birth_disp:
        lifespan = f"Born {birth_disp}"
    elif death_disp:
        lifespan = f"Remembered {death_disp}"
    else:
        lifespan = "A Family Memory Archive"

    y = 205
    _draw_centered_text(draw, "M E M O R Y   L A N E", y, brand_font, (214, 184, 132))
    y += 52
    # Decorative divider rule
    draw.line([(OUTPUT_WIDTH // 2 - 90, y), (OUTPUT_WIDTH // 2 + 90, y)], fill=(158, 132, 92), width=2)
    y += 38

    _draw_centered_text(draw, "In Loving Tribute to", y, kicker_font, (186, 174, 156))
    y += 42

    wrapped_name = textwrap.wrap(full_name, width=32) or [full_name]
    for line in wrapped_name[:2]:
        h = _draw_centered_text(draw, line, y, name_font, (246, 239, 226))
        y += h + 16

    y += 12
    _draw_centered_text(draw, lifespan, y, dates_font, (206, 182, 142))
    return card


def render_closing_card(profile: dict, closing_message: str = DEFAULT_CLOSING_MESSAGE) -> Image.Image:
    """Render the closing emotional tribute screen."""
    card = _create_parchment_dark_background()
    draw = ImageDraw.Draw(card)

    msg_font = load_font(34, serif=True, bold=False)
    name_font = load_font(26, serif=True, bold=True)
    footer_font = load_font(19, serif=False, bold=False)

    message = (closing_message or DEFAULT_CLOSING_MESSAGE).strip()
    full_name = (profile.get("full_name") or "").strip()

    lines = textwrap.wrap(f"“{message}”", width=44) or [f"“{message}”"]
    line_height = 48
    total_text_h = len(lines[:4]) * line_height
    y = max(210, (OUTPUT_HEIGHT - total_text_h) // 2 - 45)

    for line in lines[:4]:
        _draw_centered_text(draw, line, y, msg_font, (244, 236, 222))
        y += line_height

    y += 28
    draw.line([(OUTPUT_WIDTH // 2 - 70, y), (OUTPUT_WIDTH // 2 + 70, y)], fill=(158, 132, 92), width=2)
    y += 28

    if full_name:
        _draw_centered_text(draw, full_name, y, name_font, (214, 184, 132))
        y += 44

    _draw_centered_text(
        draw,
        "Preserved Locally with Memory Lane",
        min(OUTPUT_HEIGHT - 88, y + 12),
        footer_font,
        (150, 140, 125),
    )
    return card


def render_caption_overlay(date_text: str, title_text: str) -> Optional[Image.Image]:
    """Pre-render a translucent lower-third caption overlay (RGBA) for a photograph."""
    clean_date = (date_text or "").strip()
    if clean_date.lower() == "date unknown":
        clean_date = ""
    clean_title = (title_text or "").strip()

    if not clean_date and not clean_title:
        return None

    overlay = Image.new("RGBA", (OUTPUT_WIDTH, OUTPUT_HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    date_font = load_font(19, serif=False, bold=True)
    title_font = load_font(26, serif=True, bold=False)

    if len(clean_title) > 68:
        clean_title = clean_title[:65].rstrip() + "..."

    bar_h = 88 if (clean_date and clean_title) else 64
    bar_y0 = OUTPUT_HEIGHT - bar_h - 28
    bar_y1 = OUTPUT_HEIGHT - 28
    margin_x = 140

    draw.rounded_rectangle(
        [margin_x, bar_y0, OUTPUT_WIDTH - margin_x, bar_y1],
        radius=12,
        fill=(20, 17, 15, 188),
        outline=(184, 154, 106, 150),
        width=1,
    )

    curr_y = bar_y0 + 13
    if clean_date:
        bbox = draw.textbbox((0, 0), clean_date.upper(), font=date_font)
        tw = bbox[2] - bbox[0]
        draw.text(
            ((OUTPUT_WIDTH - tw) // 2, curr_y),
            clean_date.upper(),
            font=date_font,
            fill=(218, 186, 130, 245),
        )
        curr_y += (bbox[3] - bbox[1]) + 8

    if clean_title:
        bbox = draw.textbbox((0, 0), clean_title, font=title_font)
        tw = bbox[2] - bbox[0]
        draw.text(
            ((OUTPUT_WIDTH - tw) // 2, curr_y),
            clean_title,
            font=title_font,
            fill=(246, 240, 230, 250),
        )

    return overlay


def _apply_overlay(frame: Image.Image, overlay: Optional[Image.Image]) -> Image.Image:
    if overlay is None:
        return frame
    return Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")


def _iter_static_card_frames(
    card: Image.Image,
    total_frames: int,
    fade_in_frames: int = 0,
    fade_out_frames: int = 0,
) -> Iterator[Image.Image]:
    """Yield frames for an opening or closing card with optional fade from/to black."""
    black = Image.new("RGB", (OUTPUT_WIDTH, OUTPUT_HEIGHT), (12, 10, 9))
    for i in range(max(1, total_frames)):
        if fade_in_frames > 0 and i < fade_in_frames:
            alpha = (i + 1) / float(fade_in_frames + 1)
            yield Image.blend(black, card, alpha)
        elif fade_out_frames > 0 and i >= total_frames - fade_out_frames:
            rem = total_frames - 1 - i
            alpha = max(0.0, rem / float(fade_out_frames))
            yield Image.blend(black, card, alpha)
        else:
            yield card


def _iter_frames_from_saved_clip(
    clip_path_str: str,
    target_frames: int,
    fps: int = FILM_FPS,
) -> Optional[list[Image.Image]]:
    """
    Decode frames from a Feature Two animated MP4 clip via FFmpeg (trimming its
    standalone 0.45s edge fades so cross-dissolves stay bright and clean).
    Returns None if the clip cannot be read or target duration exceeds smooth stretch range.
    """
    resolved = resolve_local_path(clip_path_str)
    if resolved is None or not resolved.is_file():
        return None

    clip_dur = get_media_duration(clip_path_str)
    target_dur = target_frames / float(fps)
    # Use direct MP4 decode when segment duration is within comfortable range of the clip
    if clip_dur < 2.0 or target_dur > clip_dur * 1.45:
        return None

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None

    trim_start = 0.48 if clip_dur > 2.5 else 0.0
    trim_end = max(trim_start + 1.0, clip_dur - 0.48) if clip_dur > 2.5 else clip_dur
    usable_dur = max(0.5, trim_end - trim_start)
    pts_factor = target_dur / usable_dur

    vf = (
        f"trim=start={trim_start:.2f}:end={trim_end:.2f},"
        f"setpts={pts_factor:.4f}*(PTS-STARTPTS),"
        f"fps={fps},"
        f"scale={OUTPUT_WIDTH}:{OUTPUT_HEIGHT}"
    )
    cmd = [
        ffmpeg_bin,
        "-v", "error",
        "-i", str(resolved),
        "-vf", vf,
        "-frames:v", str(target_frames),
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-",
    ]
    frame_bytes_len = OUTPUT_WIDTH * OUTPUT_HEIGHT * 3
    frames: list[Image.Image] = []
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
        raw = proc.stdout or b""
        count = len(raw) // frame_bytes_len
        if count < max(4, target_frames // 2):
            return None
        for idx in range(min(count, target_frames)):
            chunk = raw[idx * frame_bytes_len : (idx + 1) * frame_bytes_len]
            frames.append(Image.frombytes("RGB", (OUTPUT_WIDTH, OUTPUT_HEIGHT), chunk))
        while len(frames) < target_frames and frames:
            frames.append(frames[-1])
        return frames
    except (OSError, subprocess.TimeoutExpired):
        return None


def _iter_photo_scene_frames(
    item: dict,
    scene_index: int,
    scene_frames: int,
    include_captions: bool,
) -> Iterator[Image.Image]:
    """
    Yield frames for one selected photograph scene, utilizing its Feature Two
    animation clip if available or smooth sub-pixel motion otherwise.
    """
    overlay = None
    if include_captions:
        overlay = render_caption_overlay(
            item.get("event_date_display") or "",
            item.get("title") or "",
        )

    saved_clip_path = item.get("animation_clip_path")
    if item.get("talking_portrait_path") and file_exists_nonempty(item["talking_portrait_path"]):
        saved_clip_path = item["talking_portrait_path"]
    effect_preference = item.get("effect_type") or ""

    if saved_clip_path and file_exists_nonempty(saved_clip_path):
        decoded = _iter_frames_from_saved_clip(saved_clip_path, scene_frames, FILM_FPS)
        if decoded:
            for frm in decoded:
                yield _apply_overlay(frm, overlay)
            return

    # Fallback or long-segment smooth sub-pixel rendering from original photo
    default_cycle = (
        "zoom_in",
        "pan_left",
        "zoom_out",
        "pan_right",
        "pan_up",
        "pan_down",
    )
    chosen_effect = (
        normalize_effect_key(effect_preference)
        if effect_preference
        else default_cycle[scene_index % len(default_cycle)]
    )

    canvas = prepare_nostalgic_canvas(item["file_path"])
    for frm in iter_animated_frames(canvas, chosen_effect, scene_frames, OUTPUT_WIDTH, OUTPUT_HEIGHT):
        yield _apply_overlay(frm, overlay)


def _stream_scenes_with_cross_dissolve(
    scenes: list[Iterator[Image.Image]],
    transition_frames: int,
) -> Iterator[Image.Image]:
    """
    Stream multiple scene frame iterators into a single continuous frame sequence
    with smooth cross-dissolves, keeping only `transition_frames` in memory.
    """
    if not scenes:
        return

    t_len = max(1, transition_frames)
    tail_buffer: list[Image.Image] = []

    # Prime buffer from the first scene
    for frame in scenes[0]:
        tail_buffer.append(frame)
        if len(tail_buffer) > t_len:
            yield tail_buffer.pop(0)

    for next_scene in scenes[1:]:
        blended_count = 0
        for next_frame in next_scene:
            if blended_count < len(tail_buffer):
                alpha = (blended_count + 1) / float(len(tail_buffer) + 1)
                yield Image.blend(tail_buffer[blended_count], next_frame, alpha)
                blended_count += 1
            else:
                # Done blending previous tail; start buffering new tail for subsequent transition
                if blended_count == len(tail_buffer):
                    tail_buffer = []
                    blended_count = t_len + 1  # sentinel: transition complete
                tail_buffer.append(next_frame)
                if len(tail_buffer) > t_len:
                    yield tail_buffer.pop(0)

        # If next_scene was somehow shorter than tail_buffer, flush remaining unblended tail
        if blended_count <= len(tail_buffer):
            tail_buffer = tail_buffer[blended_count:]

    for leftover in tail_buffer:
        yield leftover


def _mix_audio_into_video(
    ffmpeg_bin: str,
    visual_mp4: Path,
    final_mp4: Path,
    total_duration: float,
    narration_path_str: Optional[str],
    music_path_str: Optional[str],
    narration_delay_sec: float,
    narration_duration_sec: float,
) -> tuple[bool, str]:
    """
    Mux optional voice narration and optional background music onto visual_mp4.
    Automatically lowers background music volume while narration is playing.
    """
    has_narration = file_exists_nonempty(narration_path_str)
    has_music = file_exists_nonempty(music_path_str)

    if not has_narration and not has_music:
        shutil.copyfile(visual_mp4, final_mp4)
        return True, ""

    narration_abs = str(resolve_local_path(narration_path_str)) if has_narration else None
    music_abs = str(resolve_local_path(music_path_str)) if has_music else None

    delay_ms = max(0, int(round(narration_delay_sec * 1000)))
    fade_out_start = max(0.5, total_duration - 2.4)

    if has_narration and has_music:
        duck_start = max(0.0, narration_delay_sec - 0.35)
        duck_end = min(total_duration, narration_delay_sec + narration_duration_sec + 0.55)
        vol_expr = (
            f"0.34-0.23*clip((t-{duck_start:.2f})/0.75,0,1)*clip(({duck_end:.2f}-t)/0.75,0,1)"
        )
        filter_complex = (
            f"[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume=1.08,adelay={delay_ms}|{delay_ms},apad=whole_dur={total_duration:.2f}[narr];"
            f"[2:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume='{vol_expr}':eval=frame,"
            f"afade=t=in:st=0:d=1.80,afade=t=out:st={fade_out_start:.2f}:d=2.20,"
            f"atrim=0:{total_duration:.2f}[mus];"
            f"[narr][mus]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        cmd = [
            ffmpeg_bin, "-y",
            "-i", str(visual_mp4),
            "-i", narration_abs,
            "-stream_loop", "-1", "-i", music_abs,
            "-filter_complex", filter_complex,
            "-map", "0:v:0",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-t", f"{total_duration:.2f}",
            "-movflags", "+faststart",
            str(final_mp4),
        ]
    elif has_narration:
        filter_complex = (
            f"[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume=1.05,adelay={delay_ms}|{delay_ms},apad=whole_dur={total_duration:.2f},"
            f"atrim=0:{total_duration:.2f}[aout]"
        )
        cmd = [
            ffmpeg_bin, "-y",
            "-i", str(visual_mp4),
            "-i", narration_abs,
            "-filter_complex", filter_complex,
            "-map", "0:v:0",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-t", f"{total_duration:.2f}",
            "-movflags", "+faststart",
            str(final_mp4),
        ]
    else:  # Background music only
        filter_complex = (
            f"[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"volume=0.38,afade=t=in:st=0:d=1.80,afade=t=out:st={fade_out_start:.2f}:d=2.20,"
            f"atrim=0:{total_duration:.2f}[aout]"
        )
        cmd = [
            ffmpeg_bin, "-y",
            "-i", str(visual_mp4),
            "-stream_loop", "-1", "-i", music_abs,
            "-filter_complex", filter_complex,
            "-map", "0:v:0",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-t", f"{total_duration:.2f}",
            "-movflags", "+faststart",
            str(final_mp4),
        ]

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    if proc.returncode == 0 and final_mp4.is_file() and final_mp4.stat().st_size > 0:
        return True, ""

    # Graceful fallback: if one audio file was corrupt/unreadable, try narration-only or silent video
    if has_narration and has_music:
        ok_narr_only, _ = _mix_audio_into_video(
            ffmpeg_bin=ffmpeg_bin,
            visual_mp4=visual_mp4,
            final_mp4=final_mp4,
            total_duration=total_duration,
            narration_path_str=narration_path_str,
            music_path_str=None,
            narration_delay_sec=narration_delay_sec,
            narration_duration_sec=narration_duration_sec,
        )
        if ok_narr_only:
            return True, "Background music file could not be decoded; exported film with voice narration only."

    shutil.copyfile(visual_mp4, final_mp4)
    return True, "Audio track could not be mixed; exported silent visual memory film."


def _concat_narration_tracks(track_paths: list[str], output_path: Path) -> tuple[bool, float]:
    """Concatenate local scene narration tracks into one continuous audio track."""
    valid_tracks = [str(resolve_local_path(path)) for path in track_paths if file_exists_nonempty(path)]
    valid_tracks = [path for path in valid_tracks if path and Path(path).is_file()]
    if not valid_tracks:
        return False, 0.0

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False, 0.0

    filter_inputs: list[str] = []
    for index in range(len(valid_tracks)):
        filter_inputs.append(f"[{index}:a]")
    concat_filter = "".join(filter_inputs) + (
        f"concat=n={len(valid_tracks)}:v=0:a=1[aout]"
    )

    cmd = [ffmpeg_bin, "-y"]
    for track in valid_tracks:
        cmd.extend(["-i", track])
    cmd.extend([
        "-filter_complex", concat_filter,
        "-map", "[aout]",
        "-c:a", "aac",
        "-b:a", "192k",
        str(output_path),
    ])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    if proc.returncode != 0 or not output_path.is_file() or output_path.stat().st_size == 0:
        return False, 0.0
    return True, get_media_duration(to_relative_data_path(output_path))


def create_storyboard_memory_film(
    profile: dict,
    storyboard_scenes: list[dict],
    music_path_str: Optional[str] = None,
    include_captions: bool = True,
    closing_message: str = DEFAULT_CLOSING_MESSAGE,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> tuple[bool, str, float, str]:
    """Render ordered storyboard scenes with synchronized scene narration."""
    ensure_directories()
    ffmpeg_ok, ffmpeg_msg = check_ffmpeg_available()
    if not ffmpeg_ok:
        return False, ffmpeg_msg, 0.0, ""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False, "FFmpeg executable was not found on PATH.", 0.0, ""

    scenes: list[Iterator[Image.Image]] = [
        _iter_static_card_frames(
            render_opening_title_card(profile),
            int(OPENING_DURATION_SEC * FILM_FPS),
            fade_in_frames=int(0.85 * FILM_FPS),
        )
    ]
    scene_narration_paths: list[str] = []
    scene_total_duration = 0.0

    for scene_index, scene in enumerate(storyboard_scenes):
        items = [
            item for item in (scene.get("items") or [])
            if file_exists_nonempty(item.get("file_path"))
        ]
        if not items:
            continue

        if scene.get("narration_audio_path") and file_exists_nonempty(scene["narration_audio_path"]):
            scene_narration_paths.append(scene["narration_audio_path"])
            scene_duration = float(scene.get("narration_duration") or get_media_duration(scene["narration_audio_path"]))
        else:
            scene_duration = sum(
                max(1.0, float(item.get("duration_sec", 5.0)))
                for item in items
            )

        durations = scene.get("durations") or {}
        total_manual = sum(
            max(1.0, float(durations.get(item["id"], item.get("duration_sec", 5.0))))
            for item in items
        )
        if scene_duration <= 0:
            scene_duration = max(2.0, total_manual)

        if abs(total_manual - scene_duration) > 0.01:
            scale = scene_duration / max(1.0, total_manual)
        else:
            scale = 1.0

        scene_iterators: list[Iterator[Image.Image]] = []
        for photo_index, item in enumerate(items):
            manual = float(durations.get(item["id"], item.get("duration_sec", 5.0)))
            item_frames = max(24, int(round(max(1.0, manual * scale) * FILM_FPS)))
            scene_iterators.append(
                _iter_photo_scene_frames(
                    item,
                    scene_index * 10 + photo_index,
                    item_frames,
                    include_captions,
                )
            )

        # Nested cross-dissolve is used once here to turn this scene's photographs
        # into a continuous iterator, then the whole storyboard dissolves scene-to-scene.
        combined = _stream_scenes_with_cross_dissolve(
            scene_iterators,
            max(6, int(0.45 * FILM_FPS)),
        )
        scenes.append(combined)
        scene_total_duration += scene_duration

    scenes.append(
        _iter_static_card_frames(
            render_closing_card(profile, closing_message),
            int(CLOSING_DURATION_SEC * FILM_FPS),
            fade_out_frames=int(1.05 * FILM_FPS),
        )
    )

    trans_frames = max(6, int(TRANSITION_DURATION_SEC * FILM_FPS))
    slug = sanitize_slug(profile.get("full_name") or "family_member", max_len=22)
    final_path = VIDEOS_DIR / f"storyboard_film_{slug}_{uuid.uuid4().hex[:8]}.mp4"

    with tempfile.TemporaryDirectory(prefix="memory_lane_storyboard_") as tmp_dir:
        visual_path = Path(tmp_dir) / "visual_track.mp4"
        encode_cmd = [
            ffmpeg_bin, "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{OUTPUT_WIDTH}x{OUTPUT_HEIGHT}",
            "-r", str(FILM_FPS),
            "-i", "-",
            "-an", "-c:v", "libx264",
            "-preset", "superfast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            str(visual_path),
        ]
        proc = subprocess.Popen(
            encode_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None
        written_frames = 0
        try:
            for frame in _stream_scenes_with_cross_dissolve(scenes, trans_frames):
                proc.stdin.write(frame.tobytes())
                written_frames += 1
                if progress_callback and written_frames % 12 == 0:
                    progress_callback(
                        0.08 + 0.76 * min(1.0, written_frames / max(1, written_frames + 300)),
                        "Rendering storyboard scenes...",
                    )
            proc.stdin.close()
            stderr = proc.stderr.read() if proc.stderr else b""
            retcode = proc.wait(timeout=240)
        except (BrokenPipeError, OSError, subprocess.TimeoutExpired, ValueError) as exc:
            if proc.poll() is None:
                proc.kill()
            return False, f"Failed while rendering storyboard frames: {exc}", 0.0, ""

        if retcode != 0 or not visual_path.is_file() or visual_path.stat().st_size == 0:
            err_tail = stderr.decode("utf-8", errors="replace").strip()[-350:]
            return False, f"Storyboard FFmpeg rendering failed: {err_tail}", 0.0, ""

        actual_duration = max(1.0, written_frames / float(FILM_FPS))

        concatenated = Path(tmp_dir) / "scene_narration.m4a"
        concat_ok, narration_duration = _concat_narration_tracks(scene_narration_paths, concatenated)
        narration_path = str(to_relative_data_path(concatenated)) if concat_ok else None
        narration_delay = OPENING_DURATION_SEC - (trans_frames / float(FILM_FPS) * 0.5)

        if progress_callback:
            progress_callback(0.88, "Mixing scene narration and background music...")
        mux_ok, warning = _mix_audio_into_video(
            ffmpeg_bin,
            visual_path,
            final_path,
            actual_duration,
            narration_path,
            music_path_str,
            narration_delay,
            narration_duration,
        )
        if not mux_ok or not final_path.is_file() or final_path.stat().st_size == 0:
            return False, "Failed to finalize storyboard MP4 audio/video output.", 0.0, ""

    if progress_callback:
        progress_callback(1.0, "Storyboard memory film complete!")
    return True, to_relative_data_path(final_path), round(actual_duration, 2), warning


def create_memory_film(
    profile: dict,
    selected_items: list[dict],
    narration_path_str: Optional[str] = None,
    music_path_str: Optional[str] = None,
    include_captions: bool = True,
    closing_message: str = DEFAULT_CLOSING_MESSAGE,
    min_photo_duration_sec: float = 5.8,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> tuple[bool, str, float, str]:
    """
    Create a complete 1280x720 MP4 Memory Film in data/videos/.

    Parameters:
      profile: Family member dictionary from database.
      selected_items: Ordered list of photo dicts (optionally enriched with
                      'animation_clip_path' and 'effect_type').
      narration_path_str: Optional local audio path for TTS or recorded narration.
      music_path_str: Optional local audio path for background music.
      include_captions: Whether to draw date & title captions on photo scenes.
      closing_message: Short emotional message for the closing screen.

    Returns:
      (success, relative_video_path_or_error_msg, duration_seconds, warning_note)
    """
    ensure_directories()

    if not selected_items:
        return False, "Please select at least one photograph before generating a memory film.", 0.0, ""

    valid_items = [it for it in selected_items if file_exists_nonempty(it.get("file_path"))]
    if not valid_items:
        return False, "None of the selected photographs could be found on disk.", 0.0, ""

    ffmpeg_ok, ffmpeg_msg = check_ffmpeg_available()
    if not ffmpeg_ok:
        return False, ffmpeg_msg, 0.0, ""

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False, "FFmpeg executable was not found on PATH.", 0.0, ""

    # Determine narration duration so narration is NEVER cut off
    narration_dur = 0.0
    if narration_path_str and file_exists_nonempty(narration_path_str):
        narration_dur = get_media_duration(narration_path_str)

    num_photos = len(valid_items)
    num_transitions = num_photos + 1  # Opening->P1, P1->P2..., PN->Closing
    narration_delay = OPENING_DURATION_SEC - (TRANSITION_DURATION_SEC * 0.5)

    # Calculate per-photo duration so total duration comfortably exceeds narration + intro + outro
    # Total duration formula with overlaps:
    #   total = opening + N * photo_sec + closing - (N + 1) * transition
    required_total_for_audio = (
        (narration_delay + narration_dur + (CLOSING_DURATION_SEC - 0.6))
        if narration_dur > 0
        else 0.0
    )
    needed_photo_sec = (
        (
            required_total_for_audio
            - OPENING_DURATION_SEC
            - CLOSING_DURATION_SEC
            + num_transitions * TRANSITION_DURATION_SEC
        )
        / float(num_photos)
    )
    photo_sec = max(float(min_photo_duration_sec), needed_photo_sec)

    opening_frames = max(24, int(round(OPENING_DURATION_SEC * FILM_FPS)))
    closing_frames = max(24, int(round(CLOSING_DURATION_SEC * FILM_FPS)))
    photo_frames = max(36, int(round(photo_sec * FILM_FPS)))
    trans_frames = max(6, int(round(TRANSITION_DURATION_SEC * FILM_FPS)))

    expected_total_frames = (
        opening_frames
        + num_photos * photo_frames
        + closing_frames
        - num_transitions * trans_frames
    )
    expected_total_sec = expected_total_frames / float(FILM_FPS)

    if progress_callback:
        progress_callback(0.05, "Rendering opening and closing tribute screens...")

    opening_card = render_opening_title_card(profile)
    closing_card = render_closing_card(profile, closing_message)

    scenes: list[Iterator[Image.Image]] = [
        _iter_static_card_frames(
            opening_card,
            total_frames=opening_frames,
            fade_in_frames=int(0.85 * FILM_FPS),
        )
    ]
    for idx, item in enumerate(valid_items):
        scenes.append(_iter_photo_scene_frames(item, idx, photo_frames, include_captions))

    scenes.append(
        _iter_static_card_frames(
            closing_card,
            total_frames=closing_frames,
            fade_out_frames=int(1.05 * FILM_FPS),
        )
    )

    slug = sanitize_slug(profile.get("full_name") or "family_member", max_len=22)
    unique_id = uuid.uuid4().hex[:8]
    final_path = VIDEOS_DIR / f"memory_film_{slug}_{unique_id}.mp4"

    with tempfile.TemporaryDirectory(prefix="memory_lane_film_") as tmp_dir:
        visual_only_path = Path(tmp_dir) / "visual_track.mp4"
        encode_cmd = [
            ffmpeg_bin,
            "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{OUTPUT_WIDTH}x{OUTPUT_HEIGHT}",
            "-r", str(FILM_FPS),
            "-i", "-",
            "-an",
            "-c:v", "libx264",
            "-preset", "superfast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            str(visual_only_path),
        ]

        proc: Optional[subprocess.Popen] = None
        written_frames = 0
        try:
            proc = subprocess.Popen(
                encode_cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            assert proc.stdin is not None

            for frame in _stream_scenes_with_cross_dissolve(scenes, trans_frames):
                proc.stdin.write(frame.tobytes())
                written_frames += 1
                if progress_callback and (written_frames % 12 == 0):
                    pct = 0.08 + 0.76 * min(1.0, written_frames / float(max(1, expected_total_frames)))
                    progress_callback(pct, "Animating photographs and transitions...")

            proc.stdin.close()
            stderr_bytes = proc.stderr.read() if proc.stderr else b""
            retcode = proc.wait(timeout=180)

            if retcode != 0 or not visual_only_path.is_file() or visual_only_path.stat().st_size == 0:
                err_tail = stderr_bytes.decode("utf-8", errors="replace").strip()[-350:]
                return False, f"Video rendering failed in FFmpeg: {err_tail}", 0.0, ""

        except (BrokenPipeError, OSError, subprocess.TimeoutExpired, ValueError) as exc:
            if proc and proc.poll() is None:
                proc.kill()
            return False, f"Failed while rendering film frames: {exc}", 0.0, ""

        actual_duration = max(1.0, written_frames / float(FILM_FPS))

        if progress_callback:
            progress_callback(0.88, "Synchronizing narration and background music...")

        mux_ok, mux_warning = _mix_audio_into_video(
            ffmpeg_bin=ffmpeg_bin,
            visual_mp4=visual_only_path,
            final_mp4=final_path,
            total_duration=actual_duration,
            narration_path_str=narration_path_str,
            music_path_str=music_path_str,
            narration_delay_sec=narration_delay,
            narration_duration_sec=narration_dur,
        )
        if not mux_ok or not final_path.is_file() or final_path.stat().st_size == 0:
            return False, "Failed to finalize MP4 audio/video output.", 0.0, ""

    if progress_callback:
        progress_callback(1.0, "Memory film complete!")

    return True, to_relative_data_path(final_path), round(actual_duration, 2), mux_warning

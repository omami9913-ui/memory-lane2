"""Cinematic Ken Burns photograph animation using Pillow and FFmpeg.

Design notes (Kiro):
- Photos are composited on a 1920×1080 blurred darkroom canvas so portrait
  and square photographs never get stretched or cropped (see prepare_nostalgic_canvas).
- Frames use floating-point EXTENT transforms for sub-pixel smooth motion.
- Cosine ease-in-out (t = 0.5 - 0.5*cos(π*p)) gives cinematic acceleration.
"""

from __future__ import annotations

import math
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Callable, Iterator, Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

from utils.helpers import (
    VIDEOS_DIR,
    check_ffmpeg_available,
    ensure_directories,
    resolve_local_path,
    sanitize_slug,
    to_relative_data_path,
)

ANIMATION_OPTIONS: dict[str, str] = {
    "Slow Zoom In": "zoom_in",
    "Slow Zoom Out": "zoom_out",
    "Cinematic Pan": "pan_left",
    "Pan Left": "pan_left",
    "Pan Right": "pan_right",
    "Pan Up": "pan_up",
    "Pan Down": "pan_down",
}

EFFECT_LABELS: dict[str, str] = {v: k for k, v in ANIMATION_OPTIONS.items()}

OUTPUT_WIDTH = 1280
OUTPUT_HEIGHT = 720
CANVAS_WIDTH = 1920
CANVAS_HEIGHT = 1080


def normalize_effect_key(effect_name_or_key: str) -> str:
    """Resolve display names or keys into canonical cinematic effect keys."""
    if effect_name_or_key in ANIMATION_OPTIONS:
        return ANIMATION_OPTIONS[effect_name_or_key]
    lowered = (effect_name_or_key or "").strip().lower()
    if lowered in {"zoom_in", "zoom_out", "pan", "pan_left", "pan_right", "pan_up", "pan_down"}:
        if lowered == "pan":
            return "pan_left"
        return lowered
    if "out" in lowered:
        return "zoom_out"
    if "left" in lowered:
        return "pan_left"
    if "right" in lowered:
        return "pan_right"
    if "up" in lowered:
        return "pan_up"
    if "down" in lowered:
        return "pan_down"
    if "pan" in lowered:
        return "pan_left"
    return "zoom_in"


def prepare_nostalgic_canvas(
    photo_path_str: str,
    canvas_width: int = CANVAS_WIDTH,
    canvas_height: int = CANVAS_HEIGHT,
) -> Image.Image:
    """
    Compose a landscape or portrait photograph onto a high-resolution 16:9 canvas
    without stretching or cropping subjects, preserving the original file untouched.
    """
    resolved = resolve_local_path(photo_path_str)
    if resolved is None or not resolved.is_file():
        raise FileNotFoundError(f"Photograph file not found: {photo_path_str}")

    with Image.open(resolved) as raw_img:
        src = ImageOps.exif_transpose(raw_img).convert("RGB")

    img_w, img_h = src.size
    if img_w <= 0 or img_h <= 0:
        raise ValueError("Invalid photograph dimensions.")

    img_ratio = img_w / float(img_h)
    target_ratio = canvas_width / float(canvas_height)

    # If the photograph is already close to 16:9 landscape, fill cleanly without sidebars
    if 1.62 <= img_ratio <= 1.92:
        composed = ImageOps.fit(
            src,
            (canvas_width, canvas_height),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.45),
        )
    else:
        # Build a warm, softly blurred ambient darkroom backdrop from the photograph itself
        backdrop = ImageOps.fit(
            src,
            (canvas_width, canvas_height),
            method=Image.Resampling.BILINEAR,
            centering=(0.5, 0.5),
        )
        backdrop = backdrop.filter(ImageFilter.GaussianBlur(radius=28))
        backdrop = ImageEnhance.Brightness(backdrop).enhance(0.32)
        backdrop = ImageEnhance.Color(backdrop).enhance(0.75)

        # Fit the intact photograph inside safe archival margins
        max_fg_w = int(canvas_width * 0.90)
        max_fg_h = int(canvas_height * 0.90)
        foreground = ImageOps.contain(
            src,
            (max_fg_w, max_fg_h),
            method=Image.Resampling.LANCZOS,
        )
        fg_w, fg_h = foreground.size
        pos_x = (canvas_width - fg_w) // 2
        pos_y = (canvas_height - fg_h) // 2

        # Soft drop shadow + subtle warm archival border
        shadow_layer = Image.new("RGBA", (canvas_width, canvas_height), (0, 0, 0, 0))
        shadow_draw = ImageDraw.Draw(shadow_layer)
        shadow_draw.rectangle(
            [pos_x + 8, pos_y + 10, pos_x + fg_w + 8, pos_y + fg_h + 10],
            fill=(0, 0, 0, 135),
        )
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=14))

        composed_rgba = backdrop.convert("RGBA")
        composed_rgba = Image.alpha_composite(composed_rgba, shadow_layer)
        composed = composed_rgba.convert("RGB")
        composed.paste(foreground, (pos_x, pos_y))

        draw = ImageDraw.Draw(composed)
        draw.rectangle(
            [pos_x - 2, pos_y - 2, pos_x + fg_w + 1, pos_y + fg_h + 1],
            outline=(226, 208, 180),
            width=2,
        )

    # Apply a subtle nostalgic warm tone curve without distorting natural colors
    r, g, b = composed.split()
    r = r.point(lambda v: min(255, int(v * 1.02 + 2)))
    b = b.point(lambda v: max(0, int(v * 0.96)))
    return Image.merge("RGB", (r, g, b))


def _clamp_box(
    cx: float,
    cy: float,
    win_w: float,
    win_h: float,
    canvas_w: int,
    canvas_h: int,
) -> tuple[float, float, float, float]:
    """Ensure sub-pixel crop window stays strictly within canvas bounds."""
    half_w = win_w / 2.0
    half_h = win_h / 2.0
    cx = max(half_w, min(canvas_w - half_w, cx))
    cy = max(half_h, min(canvas_h - half_h, cy))
    return (cx - half_w, cy - half_h, cx + half_w, cy + half_h)


def iter_animated_frames(
    canvas: Image.Image,
    effect_key: str,
    total_frames: int,
    out_width: int = OUTPUT_WIDTH,
    out_height: int = OUTPUT_HEIGHT,
) -> Iterator[Image.Image]:
    """
    Yield sub-pixel interpolated PIL frames for zoom and directional pan effects.
    Uses floating-point EXTENT transforms so motion is completely free of pixel jitter.
    """
    cw, ch = canvas.size
    canonical = normalize_effect_key(effect_key)
    safe_total = max(1, total_frames)

    for idx in range(safe_total):
        progress = idx / float(max(1, safe_total - 1))
        # Smooth cosine ease-in-out for gentle cinematic motion
        t = 0.5 - 0.5 * math.cos(math.pi * progress)

        if canonical == "zoom_in":
            scale = 1.0 - 0.16 * t  # 1.00 -> 0.84 (~1.19x zoom)
            cx = cw * 0.50
            cy = ch * (0.50 - 0.035 * t)
        elif canonical == "zoom_out":
            scale = 0.84 + 0.16 * t  # 0.84 -> 1.00
            cx = cw * 0.50
            cy = ch * (0.465 + 0.035 * t)
        elif canonical == "pan_left":
            scale = 0.86
            cx = cw * (0.43 + 0.14 * t)  # Smooth left-to-right glide
            cy = ch * (0.485 + 0.02 * t)
        elif canonical == "pan_right":
            scale = 0.86
            cx = cw * (0.57 - 0.14 * t)  # Smooth right-to-left glide
            cy = ch * (0.485 + 0.02 * t)
        elif canonical == "pan_up":
            scale = 0.86
            cx = cw * 0.50
            cy = ch * (0.57 - 0.14 * t)
        else:  # pan_down
            scale = 0.86
            cx = cw * 0.50
            cy = ch * (0.43 + 0.14 * t)

        win_w = cw * scale
        win_h = ch * scale
        box = _clamp_box(cx, cy, win_w, win_h, cw, ch)
        frame = canvas.transform(
            (out_width, out_height),
            Image.Transform.EXTENT,
            box,
            resample=Image.Resampling.BILINEAR,
        )
        yield frame


def create_photo_animation(
    photo_path_str: str,
    effect_choice: str = "Slow Zoom In",
    duration_sec: float = 6.0,
    fps: int = 30,
    title_hint: str = "memory",
    progress_callback: Optional[Callable[[float], None]] = None,
) -> tuple[bool, str, float]:
    """
    Generate an MP4 animation clip (1280x720 H.264) from a local photograph.

    Returns:
      (success, relative_video_path_or_error_message, duration_seconds)
    """
    ensure_directories()

    ffmpeg_ok, ffmpeg_msg = check_ffmpeg_available()
    if not ffmpeg_ok:
        return False, ffmpeg_msg, 0.0

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return False, "FFmpeg executable could not be located on PATH.", 0.0

    duration_sec = max(5.0, min(8.0, float(duration_sec)))
    fps = max(24, min(30, int(fps)))
    effect_key = normalize_effect_key(effect_choice)

    try:
        canvas = prepare_nostalgic_canvas(photo_path_str)
    except (FileNotFoundError, UnidentifiedImageError, OSError, ValueError) as exc:
        return False, f"Unable to open photograph for animation: {exc}", 0.0

    slug = sanitize_slug(title_hint, max_len=20)
    unique_id = uuid.uuid4().hex[:8]
    out_filename = f"anim_{slug}_{effect_key}_{unique_id}.mp4"
    out_path: Path = VIDEOS_DIR / out_filename

    total_frames = max(1, int(round(duration_sec * fps)))
    fade_dur = 0.45
    fade_out_start = max(0.0, duration_sec - fade_dur)

    cmd = [
        ffmpeg_bin,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{OUTPUT_WIDTH}x{OUTPUT_HEIGHT}",
        "-r", str(fps),
        "-i", "-",
        "-an",
        "-vf", f"fade=t=in:st=0:d={fade_dur:.2f},fade=t=out:st={fade_out_start:.2f}:d={fade_dur:.2f}",
        "-c:v", "libx264",
        "-preset", "superfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(out_path),
    ]

    proc: Optional[subprocess.Popen] = None
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert proc.stdin is not None

        for frame_idx, frame in enumerate(
            iter_animated_frames(canvas, effect_key, total_frames, OUTPUT_WIDTH, OUTPUT_HEIGHT),
            start=1,
        ):
            proc.stdin.write(frame.tobytes())
            if progress_callback and (frame_idx % 10 == 0 or frame_idx == total_frames):
                progress_callback(min(0.95, frame_idx / float(total_frames)))

        proc.stdin.close()
        stderr_bytes = proc.stderr.read() if proc.stderr else b""
        retcode = proc.wait(timeout=60)

        if retcode != 0 or not out_path.is_file() or out_path.stat().st_size == 0:
            err_tail = stderr_bytes.decode("utf-8", errors="replace").strip()[-300:]
            return False, f"FFmpeg failed to render animation: {err_tail}", 0.0

        if progress_callback:
            progress_callback(1.0)

        return True, to_relative_data_path(out_path), duration_sec
    except (BrokenPipeError, OSError, subprocess.TimeoutExpired) as exc:
        if proc and proc.poll() is None:
            proc.kill()
        return False, f"Animation rendering failed unexpectedly: {exc}", 0.0

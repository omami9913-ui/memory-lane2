"""Memory Lane — Local, offline-first family story & cinematic memory film application."""

from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

from animation import (
    ANIMATION_OPTIONS,
    EFFECT_LABELS,
    create_photo_animation,
)
from biography import generate_biography
import database as db
from narration import (
    generate_tts_narration,
    get_available_tts_voices,
    save_uploaded_music,
    save_uploaded_narration,
)
from timeline import build_chronological_timeline
from utils.helpers import (
    check_ffmpeg_available,
    ensure_directories,
    file_exists_nonempty,
    parse_historical_date,
    resolve_local_path,
    validate_and_save_photo,
)
from storyboard import split_biography_into_scenes
from talking_portraits import generate_talking_portrait
from video_creator import (
    DEFAULT_CLOSING_MESSAGE,
    create_memory_film,
    create_storyboard_memory_film,
)

APP_TITLE = "MEMORY LANE"
APP_TAGLINE = "Your family's story, brought to life."
NAV_PAGES = [
    "Home",
    "Reconstruct a Life",
    "Bring Memories to Life",
    "Create a Memory Film",
]


def inject_nostalgic_styles() -> None:
    """Apply a warm dark-charcoal, cream, and muted champagne-gold visual identity."""
    st.markdown(
        """
        <style>
        :root {
            --ml-bg: #181512;
            --ml-surface: #221E1A;
            --ml-surface-elevated: #2B2520;
            --ml-border: rgba(210, 178, 126, 0.24);
            --ml-gold: #D4AF72;
            --ml-gold-soft: #E5C996;
            --ml-cream: #F4EDE2;
            --ml-muted: #B9AD9C;
        }

        .stApp {
            background-color: var(--ml-bg);
            color: var(--ml-cream);
        }

        section[data-testid="stSidebar"] {
            background-color: #14110F;
            border-right: 1px solid var(--ml-border);
        }

        h1, h2, h3, .ml-serif {
            font-family: "Georgia", "Iowan Old Style", "Palatino Linotype", "Liberation Serif", serif !important;
            color: var(--ml-cream);
            letter-spacing: 0.02em;
        }

        .ml-hero {
            background: linear-gradient(160deg, #25201B 0%, #1B1714 100%);
            border: 1px solid var(--ml-border);
            border-radius: 16px;
            padding: 2.2rem 2.4rem;
            margin-bottom: 1.6rem;
            box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
        }

        .ml-brand-title {
            font-family: "Georgia", "Liberation Serif", serif;
            font-size: 2.35rem;
            font-weight: 700;
            letter-spacing: 0.14em;
            color: var(--ml-gold-soft);
            margin: 0 0 0.35rem 0;
        }

        .ml-tagline {
            font-family: "Georgia", "Liberation Serif", serif;
            font-style: italic;
            font-size: 1.18rem;
            color: var(--ml-cream);
            margin: 0 0 1rem 0;
        }

        .ml-lead {
            color: var(--ml-muted);
            font-size: 1.02rem;
            line-height: 1.65;
            max-width: 760px;
            margin: 0;
        }

        .ml-card {
            background-color: var(--ml-surface);
            border: 1px solid var(--ml-border);
            border-radius: 14px;
            padding: 1.35rem 1.45rem;
            margin-bottom: 1rem;
            box-shadow: 0 6px 18px rgba(0, 0, 0, 0.24);
        }

        .ml-card-step {
            font-size: 0.78rem;
            text-transform: uppercase;
            letter-spacing: 0.14em;
            color: var(--ml-gold);
            font-weight: 600;
            margin-bottom: 0.35rem;
        }

        .ml-card-title {
            font-family: "Georgia", "Liberation Serif", serif;
            font-size: 1.28rem;
            color: var(--ml-cream);
            margin: 0 0 0.5rem 0;
        }

        .ml-card-body {
            color: var(--ml-muted);
            font-size: 0.95rem;
            line-height: 1.55;
            margin: 0;
        }

        .ml-era-banner {
            border-left: 3px solid var(--ml-gold);
            padding: 0.25rem 0.85rem;
            margin: 1.4rem 0 0.85rem 0;
            font-family: "Georgia", "Liberation Serif", serif;
            font-size: 1.2rem;
            color: var(--ml-gold-soft);
            background: rgba(212, 175, 114, 0.07);
            border-radius: 0 8px 8px 0;
        }

        .ml-timeline-meta {
            display: inline-block;
            background: rgba(212, 175, 114, 0.14);
            border: 1px solid rgba(212, 175, 114, 0.35);
            color: var(--ml-gold-soft);
            padding: 0.18rem 0.65rem;
            border-radius: 6px;
            font-size: 0.82rem;
            letter-spacing: 0.04em;
            margin-right: 0.45rem;
            margin-bottom: 0.45rem;
        }

        .ml-memory-quote {
            border-left: 2px solid var(--ml-gold);
            padding: 0.55rem 0.95rem;
            margin-top: 0.65rem;
            background: rgba(255, 248, 235, 0.035);
            border-radius: 0 8px 8px 0;
            font-family: "Georgia", "Liberation Serif", serif;
            font-style: italic;
            color: #EAE0D0;
            line-height: 1.55;
        }

        .ml-privacy-note {
            font-size: 0.8rem;
            color: var(--ml-muted);
            border-top: 1px solid var(--ml-border);
            padding-top: 0.75rem;
            margin-top: 1rem;
            line-height: 1.45;
        }

        [data-testid="stImage"] img {
            border-radius: 12px;
            border: 1px solid rgba(212, 175, 114, 0.28);
        }

        .stButton > button[kind="primary"] {
            background-color: #C59B57;
            color: #16120E;
            border: 1px solid #D8B577;
            font-weight: 600;
        }
        .stButton > button[kind="primary"]:hover {
            background-color: #D6AF6C;
            color: #120E0B;
            border-color: #E5C996;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def navigate_to(page_name: str) -> None:
    """Switch main navigation page cleanly."""
    if page_name in NAV_PAGES:
        st.session_state["current_page"] = page_name


def get_active_profile(profiles: list[dict]) -> dict | None:
    """Resolve the currently selected family member profile."""
    if not profiles:
        st.session_state["active_profile_id"] = None
        return None

    valid_ids = {p["id"] for p in profiles}
    current_id = st.session_state.get("active_profile_id")
    if current_id not in valid_ids:
        current_id = profiles[0]["id"]
        st.session_state["active_profile_id"] = current_id

    for prof in profiles:
        if prof["id"] == current_id:
            return prof
    return profiles[0]


def render_sidebar(profiles: list[dict]) -> dict | None:
    """Render sidebar branding, navigation, active profile switcher, and local privacy indicator."""
    with st.sidebar:
        st.markdown(
            f"""
            <div style="padding: 0.25rem 0 0.9rem 0; border-bottom: 1px solid rgba(210,178,126,0.22); margin-bottom: 1rem;">
                <div style="font-family: Georgia, serif; font-size: 1.35rem; font-weight: 700; letter-spacing: 0.14em; color: #E5C996;">
                    {html.escape(APP_TITLE)}
                </div>
                <div style="font-family: Georgia, serif; font-style: italic; font-size: 0.88rem; color: #C9BDAE; margin-top: 0.2rem;">
                    {html.escape(APP_TAGLINE)}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        current_page = st.session_state.get("current_page", "Home")
        if current_page not in NAV_PAGES:
            current_page = "Home"

        selected_page = st.radio(
            "Navigation",
            options=NAV_PAGES,
            index=NAV_PAGES.index(current_page),
            label_visibility="collapsed",
        )
        if selected_page != current_page:
            st.session_state["current_page"] = selected_page
            st.rerun()

        st.markdown("---")
        st.markdown("**Active Family Archive**")

        active_profile = get_active_profile(profiles)
        if profiles:
            id_to_label = {}
            for p in profiles:
                years = ""
                if p.get("birth_year") and p.get("death_year"):
                    years = f" ({p['birth_year']}–{p['death_year']})"
                elif p.get("birth_year"):
                    years = f" (b. {p['birth_year']})"
                id_to_label[p["id"]] = f"{p['full_name']}{years}"

            chosen_id = st.selectbox(
                "Select relative",
                options=list(id_to_label.keys()),
                index=list(id_to_label.keys()).index(active_profile["id"]),
                format_func=lambda pid: id_to_label[pid],
                label_visibility="collapsed",
            )
            if chosen_id != active_profile["id"]:
                st.session_state["active_profile_id"] = chosen_id
                st.rerun()

            photos_count = len(db.get_photos_for_profile(active_profile["id"]))
            films_count = len(db.get_videos_for_profile(active_profile["id"], video_type="memory_film"))
            st.caption(f"{photos_count} photograph(s) · {films_count} memory film(s)")
        else:
            st.caption("No family member profile created yet.")

        st.markdown(
            """
            <div class="ml-privacy-note">
                <strong>Offline &amp; Private</strong><br/>
                All photographs, stories, voice recordings, and films stay strictly on this computer inside <code>data/</code>.
            </div>
            """,
            unsafe_allow_html=True,
        )

    return get_active_profile(profiles)


# ---------------------------------------------------------------------------
# PAGE 1: HOME
# ---------------------------------------------------------------------------

def render_home_page(profiles: list[dict], active_profile: dict | None) -> None:
    """Render the welcome hero, three core feature cards, and archive overview."""
    st.markdown(
        f"""
        <div class="ml-hero">
            <div class="ml-brand-title">{html.escape(APP_TITLE)}</div>
            <div class="ml-tagline">{html.escape(APP_TAGLINE)}</div>
            <p class="ml-lead">
                Memory Lane helps families honor and preserve the stories of beloved parents,
                grandparents, and ancestors. Gather treasured photographs, place personal memories
                in chronological order, weave an editable family biography, and craft a narrated
                memory film — privately and completely offline on your own computer.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2, col3 = st.columns(3, gap="medium")

    with col1:
        st.markdown(
            """
            <div class="ml-card">
                <div class="ml-card-step">Step One</div>
                <div class="ml-card-title">Reconstruct a Life</div>
                <p class="ml-card-body">
                    Create a relative's profile, preserve family photographs with dates and stories,
                    view an automatic chronological timeline, and generate a warm, editable biography.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Open Reconstruct a Life", key="home_btn_reconstruct", type="primary", width="stretch"):
            navigate_to("Reconstruct a Life")
            st.rerun()

    with col2:
        st.markdown(
            """
            <div class="ml-card">
                <div class="ml-card-step">Step Two</div>
                <div class="ml-card-title">Bring Memories to Life</div>
                <p class="ml-card-body">
                    Transform still photographs into gentle, cinema-style moving portraits using
                    slow zoom-in, slow zoom-out, and panoramic camera motion while keeping originals untouched.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Open Bring Memories to Life", key="home_btn_animate", width="stretch"):
            navigate_to("Bring Memories to Life")
            st.rerun()

    with col3:
        st.markdown(
            """
            <div class="ml-card">
                <div class="ml-card-step">Step Three</div>
                <div class="ml-card-title">Create a Memory Film</div>
                <p class="ml-card-body">
                    Arrange photographs and animated memories, add offline voice narration or a personal
                    voice recording alongside background music, and export an MP4 tribute film.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("Open Create a Memory Film", key="home_btn_film", width="stretch"):
            navigate_to("Create a Memory Film")
            st.rerun()

    st.markdown("### Family Archives on This Computer")
    if not profiles:
        st.info(
            "You have not created a family member profile yet. Click **Open Reconstruct a Life** above to begin preserving your first family story."
        )
    else:
        for prof in profiles:
            p_photos = db.get_photos_for_profile(prof["id"])
            p_anims = db.get_videos_for_profile(prof["id"], video_type="photo_animation")
            p_films = db.get_videos_for_profile(prof["id"], video_type="memory_film")
            dates_line = " — ".join(
                x for x in [prof.get("birth_date_display"), prof.get("death_date_display")] if x
            ) or "Dates unrecorded"

            with st.container(border=True):
                c_info, c_act = st.columns([4, 1])
                with c_info:
                    st.markdown(f"#### {prof['full_name']}")
                    st.caption(
                        f"{dates_line} · {len(p_photos)} photograph(s) · "
                        f"{len(p_anims)} animated clip(s) · {len(p_films)} film(s)"
                    )
                    if prof.get("short_description"):
                        st.write(prof["short_description"])
                with c_act:
                    if st.button("Open Archive", key=f"open_prof_{prof['id']}", width="stretch"):
                        st.session_state["active_profile_id"] = prof["id"]
                        navigate_to("Reconstruct a Life")
                        st.rerun()

    # Local system readiness check
    with st.expander("Local Offline System Readiness"):
        ff_ok, ff_msg = check_ffmpeg_available()
        tts_ok, tts_voices, tts_msg = get_available_tts_voices()
        r1, r2 = st.columns(2)
        with r1:
            if ff_ok:
                st.success(f"FFmpeg video engine ready ({ff_msg})")
            else:
                st.warning(ff_msg)
        with r2:
            if tts_ok:
                st.success(f"Offline narration ready ({len(tts_voices)} system voices available)")
            else:
                st.warning(tts_msg)


# ---------------------------------------------------------------------------
# PAGE 2: RECONSTRUCT A LIFE
# ---------------------------------------------------------------------------

def _validate_profile_inputs(
    full_name: str,
    birth_raw: str,
    death_raw: str,
) -> tuple[bool, dict, dict, str]:
    """Validate name, birth date, and death date inputs cleanly."""
    if not (full_name or "").strip():
        return False, {}, {}, "Please enter the family member's full name."

    birth_info = parse_historical_date(birth_raw, allow_empty=True)
    if not birth_info["valid"]:
        return False, {}, {}, f"Birth date error: {birth_info['error']}"

    death_info = parse_historical_date(death_raw, allow_empty=True)
    if not death_info["valid"]:
        return False, {}, {}, f"Death date error: {death_info['error']}"

    b_year = birth_info.get("year")
    d_year = death_info.get("year")
    if b_year is not None and d_year is not None and d_year < b_year:
        return (
            False,
            {},
            {},
            f"Death year ({d_year}) cannot be earlier than birth year ({b_year}).",
        )
    if (
        not birth_info.get("is_approximate")
        and not death_info.get("is_approximate")
        and birth_info.get("raw")
        and death_info.get("raw")
        and death_info["sort_key"] < birth_info["sort_key"]
    ):
        return False, {}, {}, "Death date cannot be earlier than birth date."

    return True, birth_info, death_info, ""


def render_reconstruct_page(profiles: list[dict], active_profile: dict | None) -> None:
    """Render Feature One: profile management, multi-photo uploads, timeline, and biography."""
    st.markdown("## Reconstruct a Life")
    st.caption(
        "Gather personal milestones, family photographs, and handwritten or spoken memories into a chronological biography."
    )

    tab_profile, tab_upload, tab_timeline, tab_bio = st.tabs(
        [
            "1. Family Profile",
            "2. Add Photographs & Memories",
            "3. Visual Timeline",
            "4. Family Biography",
        ]
    )

    # --- TAB 1: PROFILE CREATE / EDIT ---
    with tab_profile:
        mode_options = ["Create New Family Member"]
        if active_profile is not None:
            mode_options.insert(0, f"Edit Active Profile: {active_profile['full_name']}")

        profile_mode = st.radio(
            "Profile Action",
            options=mode_options,
            horizontal=True,
            label_visibility="collapsed",
        )

        if profile_mode == "Create New Family Member":
            with st.form("create_profile_form", clear_on_submit=True):
                st.markdown("#### Create a Family Member Profile")
                full_name = st.text_input(
                    "Full Name *",
                    placeholder="e.g., Eleanor Grace Vance",
                )
                c_b, c_d = st.columns(2)
                with c_b:
                    birth_raw = st.text_input(
                        "Birth Date or Approximate Year",
                        placeholder="e.g., 1938-05-14, May 1938, or c. 1938",
                    )
                with c_d:
                    death_raw = st.text_input(
                        "Death Date (Optional)",
                        placeholder="e.g., 2022-11-03, 2022, or leave blank",
                    )
                relationships = st.text_input(
                    "Family Relationships (Optional)",
                    placeholder="e.g., Beloved mother of Claire and Thomas, grandmother of four",
                )
                short_desc = st.text_area(
                    "Short Biography or Personal Description",
                    placeholder="Describe their warmth, passions, occupation, favorite sayings, or how the family remembers them...",
                    height=110,
                )
                submitted = st.form_submit_button("Create Family Profile", type="primary")
                if submitted:
                    ok, b_info, d_info, err_msg = _validate_profile_inputs(
                        full_name, birth_raw, death_raw
                    )
                    if not ok:
                        st.error(err_msg)
                    else:
                        new_id = db.create_profile(
                            full_name=full_name,
                            birth_info=b_info,
                            death_info=d_info,
                            short_description=short_desc,
                            relationships=relationships,
                        )
                        st.session_state["active_profile_id"] = new_id
                        st.success(f"Created profile for **{full_name.strip()}**.")
                        st.rerun()
        elif active_profile is not None:
            with st.form("edit_profile_form"):
                st.markdown(f"#### Profile Details — {active_profile['full_name']}")
                full_name = st.text_input(
                    "Full Name *",
                    value=active_profile.get("full_name", ""),
                )
                c_b, c_d = st.columns(2)
                with c_b:
                    birth_raw = st.text_input(
                        "Birth Date or Approximate Year",
                        value=active_profile.get("birth_date_raw", ""),
                        placeholder="e.g., 1938-05-14 or c. 1938",
                    )
                with c_d:
                    death_raw = st.text_input(
                        "Death Date (Optional)",
                        value=active_profile.get("death_date_raw", ""),
                        placeholder="Leave blank if living or unrecorded",
                    )
                relationships = st.text_input(
                    "Family Relationships (Optional)",
                    value=active_profile.get("relationships", ""),
                )
                short_desc = st.text_area(
                    "Short Biography or Personal Description",
                    value=active_profile.get("short_description", ""),
                    height=115,
                )
                saved = st.form_submit_button("Save Profile Changes", type="primary")
                if saved:
                    ok, b_info, d_info, err_msg = _validate_profile_inputs(
                        full_name, birth_raw, death_raw
                    )
                    if not ok:
                        st.error(err_msg)
                    else:
                        db.update_profile(
                            profile_id=active_profile["id"],
                            full_name=full_name,
                            birth_info=b_info,
                            death_info=d_info,
                            short_description=short_desc,
                            relationships=relationships,
                        )
                        st.success("Profile updated.")
                        st.rerun()

            with st.expander("Delete This Family Member Profile"):
                st.warning(
                    f"Deleting **{active_profile['full_name']}** permanently removes their profile, "
                    "timeline entries, biography, and media exclusively belonging to this archive. "
                    "Other family profiles remain untouched."
                )
                confirm_check = st.checkbox(
                    f"I confirm deleting {active_profile['full_name']}'s archive",
                    key=f"confirm_del_prof_{active_profile['id']}",
                )
                if st.button(
                    "Delete Profile Permanently",
                    disabled=not confirm_check,
                    key=f"btn_del_prof_{active_profile['id']}",
                ):
                    db.delete_profile(active_profile["id"])
                    st.session_state["active_profile_id"] = None
                    st.success("Profile deleted.")
                    st.rerun()

    if active_profile is None:
        with tab_upload:
            st.info("Please create a family member profile in **1. Family Profile** first.")
        with tab_timeline:
            st.info("Please create a family member profile in **1. Family Profile** first.")
        with tab_bio:
            st.info("Please create a family member profile in **1. Family Profile** first.")
        return

    profile_id = active_profile["id"]

    # --- TAB 2: MULTI-PHOTO UPLOAD & METADATA ---
    with tab_upload:
        st.markdown(f"#### Add Photographs for {active_profile['full_name']}")
        st.write(
            "Select one or multiple photographs from your computer, then provide the historical "
            "details and personal stories your family remembers."
        )

        uploader_nonce = st.session_state.get("photo_uploader_nonce", 0)
        uploaded_files = st.file_uploader(
            "Choose family photographs (JPG, PNG, WEBP, BMP, TIFF)",
            accept_multiple_files=True,
            key=f"multi_photo_uploader_{profile_id}_{uploader_nonce}",
        )

        if uploaded_files:
            with st.form(f"save_uploaded_photos_form_{profile_id}_{uploader_nonce}"):
                st.markdown(f"**Enter memories for {len(uploaded_files)} selected photograph(s):**")
                for idx, up_file in enumerate(uploaded_files):
                    st.markdown("---")
                    p_col, meta_col = st.columns([1, 2], gap="medium")
                    file_bytes = up_file.getvalue()
                    default_title = Path(up_file.name).stem.replace("_", " ").replace("-", " ").strip().title()

                    with p_col:
                        try:
                            st.image(file_bytes, caption=up_file.name, width="stretch")
                        except Exception:
                            st.warning(f"Cannot preview '{up_file.name}' — format may be unsupported.")

                    with meta_col:
                        st.text_input(
                            "Photograph Title *",
                            value=default_title or f"Family Photograph {idx + 1}",
                            key=f"up_title_{uploader_nonce}_{idx}",
                        )
                        c_dt, c_ppl = st.columns(2)
                        with c_dt:
                            st.text_input(
                                "Date or Approximate Year",
                                placeholder="e.g., 1962-06-14, Summer 1962, c. 1955",
                                key=f"up_date_{uploader_nonce}_{idx}",
                            )
                        with c_ppl:
                            st.text_input(
                                "People in Photograph (Optional)",
                                placeholder="e.g., Eleanor, Arthur, and Aunt Rose",
                                key=f"up_people_{uploader_nonce}_{idx}",
                            )
                        st.text_area(
                            "Description of the Event",
                            placeholder="What occasion or place is shown in this photograph?",
                            height=72,
                            key=f"up_desc_{uploader_nonce}_{idx}",
                        )
                        st.text_area(
                            "Associated Memory or Personal Story",
                            placeholder="Share a favorite memory, anecdote, or detail passed down by the family...",
                            height=80,
                            key=f"up_story_{uploader_nonce}_{idx}",
                        )

                save_batch = st.form_submit_button(
                    "Save Photographs & Memories to Timeline",
                    type="primary",
                )
                if save_batch:
                    validation_errors: list[str] = []
                    parsed_dates: list[dict] = []

                    for idx, up_file in enumerate(uploaded_files):
                        raw_dt = st.session_state.get(f"up_date_{uploader_nonce}_{idx}", "")
                        dt_info = parse_historical_date(raw_dt, allow_empty=True)
                        if not dt_info["valid"]:
                            validation_errors.append(f"**{up_file.name}**: {dt_info['error']}")
                        parsed_dates.append(dt_info)

                    if validation_errors:
                        for err in validation_errors:
                            st.error(err)
                    else:
                        saved_count = 0
                        file_errors: list[str] = []
                        for idx, up_file in enumerate(uploaded_files):
                            ok_img, path_or_err = validate_and_save_photo(
                                up_file.getvalue(),
                                up_file.name,
                                profile_id=profile_id,
                            )
                            if not ok_img:
                                file_errors.append(f"**{up_file.name}**: {path_or_err}")
                                continue

                            db.add_photo(
                                profile_id=profile_id,
                                file_path=path_or_err,
                                title=st.session_state.get(f"up_title_{uploader_nonce}_{idx}", ""),
                                date_info=parsed_dates[idx],
                                description=st.session_state.get(f"up_desc_{uploader_nonce}_{idx}", ""),
                                people=st.session_state.get(f"up_people_{uploader_nonce}_{idx}", ""),
                                memory_story=st.session_state.get(f"up_story_{uploader_nonce}_{idx}", ""),
                            )
                            saved_count += 1

                        for ferr in file_errors:
                            st.error(ferr)

                        if saved_count > 0:
                            st.session_state["photo_uploader_nonce"] = uploader_nonce + 1
                            st.session_state["flash_timeline_msg"] = (
                                f"Saved {saved_count} photograph(s) to {active_profile['full_name']}'s timeline."
                            )
                            st.rerun()

        flash_msg = st.session_state.pop("flash_timeline_msg", None)
        if flash_msg:
            st.success(flash_msg)

    # --- TAB 3: VISUAL CHRONOLOGICAL TIMELINE ---
    photos = db.get_photos_for_profile(profile_id, chronological=True)
    timeline_entries = build_chronological_timeline(active_profile, photos)

    with tab_timeline:
        st.markdown(f"#### Chronological Life Timeline — {active_profile['full_name']}")
        if not timeline_entries:
            st.info(
                "No photographs have been added yet. Visit **2. Add Photographs & Memories** to begin building the timeline."
            )
        else:
            st.caption(
                f"Showing {len(timeline_entries)} memory entry/entries automatically organized in chronological order."
            )
            current_era = None
            for entry in timeline_entries:
                if entry["era_heading"] != current_era:
                    current_era = entry["era_heading"]
                    st.markdown(
                        f'<div class="ml-era-banner">{html.escape(current_era)}</div>',
                        unsafe_allow_html=True,
                    )

                photo_id = entry["id"]
                with st.container(border=True):
                    img_col, body_col = st.columns([1.15, 2.2], gap="medium")
                    with img_col:
                        resolved_img = resolve_local_path(entry.get("file_path"))
                        if resolved_img and resolved_img.is_file():
                            st.image(str(resolved_img), width="stretch")
                        else:
                            st.warning("Local photograph file is missing from disk.")

                    with body_col:
                        badges_html = (
                            f'<span class="ml-timeline-meta">{html.escape(entry["date_badge"])}</span>'
                        )
                        if entry.get("age_label"):
                            badges_html += (
                                f'<span class="ml-timeline-meta">{html.escape(entry["age_label"])}</span>'
                            )
                        if entry.get("milestone_label"):
                            badges_html += (
                                f'<span class="ml-timeline-meta">{html.escape(entry["milestone_label"])}</span>'
                            )
                        st.markdown(badges_html, unsafe_allow_html=True)
                        st.markdown(f"#### {entry['title']}")

                        if entry.get("people"):
                            st.markdown(f"**People pictured:** {entry['people']}")
                        if entry.get("description"):
                            st.write(entry["description"])
                        else:
                            st.caption("Event description not yet recorded.")

                        if entry.get("memory_story"):
                            st.markdown(
                                f'<div class="ml-memory-quote">“{html.escape(entry["memory_story"])}”</div>',
                                unsafe_allow_html=True,
                            )

                        act_c1, act_c2, _ = st.columns([1, 1, 2])
                        with act_c1:
                            if st.button("Edit Entry", key=f"btn_edit_photo_{photo_id}", width="stretch"):
                                current_edit = st.session_state.get("editing_photo_id")
                                st.session_state["editing_photo_id"] = (
                                    None if current_edit == photo_id else photo_id
                                )
                                st.rerun()
                        with act_c2:
                            if st.button("Delete Entry", key=f"btn_ask_del_photo_{photo_id}", width="stretch"):
                                st.session_state["confirm_delete_photo_id"] = photo_id
                                st.rerun()

                    # Inline Delete Confirmation
                    if st.session_state.get("confirm_delete_photo_id") == photo_id:
                        st.warning(
                            f"Remove **“{entry['title']}”** from the timeline? Only this entry and its single-photo clips will be deleted."
                        )
                        dc1, dc2, _ = st.columns([1, 1, 3])
                        with dc1:
                            if st.button(
                                "Yes, Delete",
                                key=f"confirm_yes_del_{photo_id}",
                                type="primary",
                                width="stretch",
                            ):
                                db.delete_photo(photo_id)
                                st.session_state["confirm_delete_photo_id"] = None
                                st.rerun()
                        with dc2:
                            if st.button("Cancel", key=f"confirm_no_del_{photo_id}", width="stretch"):
                                st.session_state["confirm_delete_photo_id"] = None
                                st.rerun()

                    # Inline Edit Form
                    if st.session_state.get("editing_photo_id") == photo_id:
                        with st.form(f"edit_photo_form_{photo_id}"):
                            st.markdown("**Edit Photograph Memory**")
                            ed_title = st.text_input("Photograph Title *", value=entry.get("title", ""))
                            ec1, ec2 = st.columns(2)
                            with ec1:
                                ed_date = st.text_input(
                                    "Date or Approximate Year",
                                    value=entry.get("event_date_raw", ""),
                                )
                            with ec2:
                                ed_people = st.text_input(
                                    "People in Photograph (Optional)",
                                    value=entry.get("people", ""),
                                )
                            ed_desc = st.text_area(
                                "Description of the Event",
                                value=entry.get("description", ""),
                                height=80,
                            )
                            ed_story = st.text_area(
                                "Associated Memory or Personal Story",
                                value=entry.get("memory_story", ""),
                                height=85,
                            )
                            es1, es2 = st.columns([1, 1])
                            with es1:
                                save_edit = st.form_submit_button("Save Changes", type="primary")
                            with es2:
                                cancel_edit = st.form_submit_button("Cancel")

                            if cancel_edit:
                                st.session_state["editing_photo_id"] = None
                                st.rerun()
                            elif save_edit:
                                parsed_ed = parse_historical_date(ed_date, allow_empty=True)
                                if not parsed_ed["valid"]:
                                    st.error(parsed_ed["error"])
                                else:
                                    db.update_photo(
                                        photo_id=photo_id,
                                        title=ed_title,
                                        date_info=parsed_ed,
                                        description=ed_desc,
                                        people=ed_people,
                                        memory_story=ed_story,
                                    )
                                    st.session_state["editing_photo_id"] = None
                                    st.success("Timeline entry updated.")
                                    st.rerun()

    # --- TAB 4: FAMILY BIOGRAPHY ---
    with tab_bio:
        st.markdown(f"#### Chronological Family Biography — {active_profile['full_name']}")
        st.write(
            "Generate a chronological biography strictly from the dates, milestones, and stories "
            "you have entered. You can freely edit and refine the text below."
        )

        stored_bio = db.get_biography(profile_id)
        editor_state_key = f"bio_editor_text_{profile_id}"

        if editor_state_key not in st.session_state:
            if stored_bio and stored_bio.get("content"):
                st.session_state[editor_state_key] = stored_bio["content"]
            else:
                auto_bio = generate_biography(active_profile, photos)
                db.save_biography(profile_id, auto_bio, is_edited=False)
                st.session_state[editor_state_key] = auto_bio

        b_col1, b_col2 = st.columns([1.4, 2.6])
        with b_col1:
            if st.button(
                "Regenerate from Timeline",
                key=f"regen_bio_{profile_id}",
                width="stretch",
            ):
                refreshed = generate_biography(active_profile, photos)
                db.save_biography(profile_id, refreshed, is_edited=False)
                st.session_state[editor_state_key] = refreshed
                st.success("Biography regenerated from current profile and timeline entries.")
                st.rerun()

        edited_bio_text = st.text_area(
            "Editable Biography",
            key=editor_state_key,
            height=340,
        )

        act_b1, act_b2, _ = st.columns([1.2, 1.2, 2])
        with act_b1:
            if st.button(
                "Save Biography",
                key=f"save_bio_btn_{profile_id}",
                type="primary",
                width="stretch",
            ):
                db.save_biography(profile_id, edited_bio_text, is_edited=True)
                st.success("Biography saved locally.")
        with act_b2:
            st.download_button(
                "Download Biography (.txt)",
                data=(edited_bio_text or "").encode("utf-8"),
                file_name=f"{active_profile['full_name'].replace(' ', '_').lower()}_biography.txt",
                mime="text/plain",
                width="stretch",
            )


# ---------------------------------------------------------------------------
# PAGE 3: BRING MEMORIES TO LIFE
# ---------------------------------------------------------------------------

def render_animation_page(active_profile: dict | None) -> None:
    """Render Feature Two: subtle Ken Burns photo animations via Pillow & FFmpeg."""
    st.markdown("## Bring Memories to Life")
    st.caption(
        "Create subtle, nostalgic moving portraits from your uploaded photographs while keeping every original image untouched."
    )

    ff_ok, ff_msg = check_ffmpeg_available()
    if not ff_ok:
        st.error(ff_msg)
        st.info(
            "Install FFmpeg on your system (for example `winget install Gyan.FFmpeg` on Windows, "
            "`brew install ffmpeg` on macOS, or `sudo apt install ffmpeg` on Ubuntu/Debian) and reload this page."
        )
        return

    if active_profile is None:
        st.info("Create a family member profile and upload photographs first in **Reconstruct a Life**.")
        if st.button("Go to Reconstruct a Life", type="primary"):
            navigate_to("Reconstruct a Life")
            st.rerun()
        return

    photos = db.get_photos_for_profile(active_profile["id"], chronological=True)
    valid_photos = [p for p in photos if file_exists_nonempty(p.get("file_path"))]

    if not valid_photos:
        st.info(
            f"No photographs have been uploaded for **{active_profile['full_name']}** yet. "
            "Upload one or more photographs in **Reconstruct a Life** to animate them."
        )
        if st.button("Upload Photographs", type="primary"):
            navigate_to("Reconstruct a Life")
            st.rerun()
        return

    photo_map = {
        p["id"]: f"{p['title']} ({p.get('event_date_display') or 'Date unknown'})"
        for p in valid_photos
    }

    left_col, right_col = st.columns([1.15, 1.45], gap="large")

    with left_col:
        st.markdown("#### 1. Choose Photograph & Motion")
        selected_photo_id = st.selectbox(
            "Select Photograph",
            options=list(photo_map.keys()),
            format_func=lambda pid: photo_map[pid],
        )
        selected_photo = next(p for p in valid_photos if p["id"] == selected_photo_id)
        resolved_photo = resolve_local_path(selected_photo["file_path"])
        if resolved_photo and resolved_photo.is_file():
            st.image(str(resolved_photo), caption=selected_photo["title"], width="stretch")

        chosen_effect_label = st.radio(
            "Animation Style",
            options=list(ANIMATION_OPTIONS.keys()),
            help="Subtle camera motion rendered at 1280x720 while preserving aspect ratio.",
        )

        clip_duration = st.slider(
            "Clip Duration (seconds)",
            min_value=5.0,
            max_value=7.0,
            value=6.0,
            step=0.5,
        )

        animate_clicked = st.button(
            "Generate Animated Memory (.mp4)",
            type="primary",
            width="stretch",
        )

    with right_col:
        st.markdown("#### 2. Animation Preview")
        if animate_clicked:
            progress_bar = st.progress(0.0, text="Preparing high-resolution archival canvas...")
            ok, out_path_or_err, dur = create_photo_animation(
                photo_path_str=selected_photo["file_path"],
                effect_choice=chosen_effect_label,
                duration_sec=clip_duration,
                fps=30,
                title_hint=selected_photo["title"],
                progress_callback=lambda p: progress_bar.progress(
                    p, text="Rendering smooth cinematic frames with FFmpeg..."
                ),
            )
            progress_bar.empty()
            if not ok:
                st.error(out_path_or_err)
            else:
                effect_key = ANIMATION_OPTIONS[chosen_effect_label]
                db.save_video_record(
                    profile_id=active_profile["id"],
                    photo_id=selected_photo["id"],
                    video_type="photo_animation",
                    effect_type=effect_key,
                    title=f"{selected_photo['title']} — {chosen_effect_label}",
                    file_path=out_path_or_err,
                    duration_sec=dur,
                )
                st.session_state[f"latest_anim_preview_{active_profile['id']}"] = out_path_or_err
                st.success(f"Created **{chosen_effect_label}** clip ({dur:.1f}s, 1280×720 MP4).")

        preview_rel = st.session_state.get(f"latest_anim_preview_{active_profile['id']}")
        if not preview_rel or not file_exists_nonempty(preview_rel):
            existing = db.get_latest_photo_animation(selected_photo["id"])
            if existing and file_exists_nonempty(existing.get("file_path")):
                preview_rel = existing["file_path"]

        if preview_rel and file_exists_nonempty(preview_rel):
            abs_vid = resolve_local_path(preview_rel)
            assert abs_vid is not None
            st.video(str(abs_vid))
            st.download_button(
                "Download Animated Clip (.mp4)",
                data=abs_vid.read_bytes(),
                file_name=abs_vid.name,
                mime="video/mp4",
                width="stretch",
            )
        else:
            st.info(
                "Select an animation option on the left and click **Generate Animated Memory** "
                "to preview the moving photograph here."
            )

    # Gallery of saved animations for this family member
    saved_anims = [
        v
        for v in db.get_videos_for_profile(active_profile["id"], video_type="photo_animation")
        if file_exists_nonempty(v.get("file_path"))
    ]
    if saved_anims:
        st.markdown("---")
        st.markdown("#### Saved Animated Clips in This Archive")
        cols = st.columns(min(3, len(saved_anims)))
        for idx, anim in enumerate(saved_anims[:6]):
            with cols[idx % len(cols)]:
                with st.container(border=True):
                    vid_p = resolve_local_path(anim["file_path"])
                    if vid_p and vid_p.is_file():
                        st.video(str(vid_p))
                        eff_disp = EFFECT_LABELS.get(anim.get("effect_type", ""), anim.get("effect_type", ""))
                        st.caption(f"**{anim['title']}** ({eff_disp or 'Animated'})")


# ---------------------------------------------------------------------------
# PAGE 4: CREATE A MEMORY FILM
# ---------------------------------------------------------------------------

def render_memory_film_page(active_profile: dict | None) -> None:
    """Render Feature Three: combine ordered photos, animations, narration, and music into a film."""
    st.markdown("## Create a Memory Film")
    st.caption(
        "Combine chronological photographs, animated memories, biography narration, and background music into a downloadable tribute film."
    )

    ff_ok, ff_msg = check_ffmpeg_available()
    if not ff_ok:
        st.error(ff_msg)
        return

    if active_profile is None:
        st.info("Please create a family member profile and upload photographs in **Reconstruct a Life** first.")
        if st.button("Go to Reconstruct a Life", type="primary"):
            navigate_to("Reconstruct a Life")
            st.rerun()
        return

    profile_id = active_profile["id"]
    photos = [
        p
        for p in db.get_photos_for_profile(profile_id, chronological=True)
        if file_exists_nonempty(p.get("file_path"))
    ]

    if not photos:
        st.warning(
            f"No photographs are available for **{active_profile['full_name']}** yet. "
            "Upload photographs in **Reconstruct a Life** before creating a memory film."
        )
        if st.button("Upload Photographs Now", type="primary"):
            navigate_to("Reconstruct a Life")
            st.rerun()
        return

    photo_by_id = {p["id"]: p for p in photos}
    all_photo_ids = [p["id"] for p in photos]

    with st.container(border=True):
        st.markdown("### Film Builder")
        builder_mode = st.radio(
            "Choose workflow",
            ["Storyboard (multiple scenes)", "Classic slideshow"],
            horizontal=True,
        )

    if builder_mode == "Storyboard (multiple scenes)":
        storyboard_key = f"storyboard_scenes_{profile_id}"
        stored_bio = db.get_biography(profile_id)
        default_bio = (
            stored_bio["content"]
            if stored_bio and stored_bio.get("content")
            else generate_biography(active_profile, photos)
        )
        if storyboard_key not in st.session_state:
            st.session_state[storyboard_key] = split_biography_into_scenes(
                active_profile, photos, default_bio
            )
        scenes = st.session_state[storyboard_key]

        st.markdown("#### 1. Chronological Storyboard")
        if st.button("Reset storyboard from latest biography", key=f"reset_storyboard_{profile_id}"):
            latest = db.get_biography(profile_id)
            bio_text = latest["content"] if latest and latest.get("content") else default_bio
            st.session_state[storyboard_key] = split_biography_into_scenes(
                active_profile, photos, bio_text
            )
            st.rerun()

        tts_ok, tts_voices, tts_status = get_available_tts_voices()
        voice_map = {v["id"]: v["label"] for v in tts_voices}
        if tts_ok:
            vc1, vc2 = st.columns([2, 1])
            with vc1:
                voice_id = st.selectbox(
                    "Offline narration voice",
                    options=list(voice_map),
                    format_func=lambda vid: voice_map[vid],
                    key=f"storyboard_voice_{profile_id}",
                )
            with vc2:
                pace = st.selectbox(
                    "Speaking pace",
                    ["Slow & Reflective", "Warm Storytelling", "Standard"],
                    index=1,
                    key=f"storyboard_pace_{profile_id}",
                )
            rate = {"Slow & Reflective": 138, "Warm Storytelling": 152, "Standard": 168}[pace]
        else:
            st.warning(tts_status)
            voice_id = None
            rate = 152

        include_captions = st.checkbox(
            "Show date and photograph captions",
            value=True,
            key=f"storyboard_captions_{profile_id}",
        )
        closing_message = st.text_input(
            "Closing Screen Tribute Message",
            value=DEFAULT_CLOSING_MESSAGE,
            key=f"storyboard_closing_{profile_id}",
        )

        scene_to_remove: int | None = None
        movement_cycle = [
            "Slow Zoom In",
            "Pan Left",
            "Slow Zoom Out",
            "Pan Right",
            "Pan Up",
            "Pan Down",
        ]

        for scene_index, scene in enumerate(scenes):
            with st.expander(
                f"{scene_index + 1}. {scene['title']} — {scene['period'] or 'Period unrecorded'}",
                expanded=(scene_index == 0),
            ):
                title = st.text_input(
                    "Scene title",
                    value=scene["title"],
                    key=f"scene_title_{profile_id}_{scene_index}",
                )
                period = st.text_input(
                    "Historical period / date",
                    value=scene["period"],
                    key=f"scene_period_{profile_id}_{scene_index}",
                )
                narration = st.text_area(
                    "Scene narration",
                    value=scene["narration"],
                    height=150,
                    key=f"scene_narration_{profile_id}_{scene_index}",
                )
                selected_photo_ids = st.multiselect(
                    "Photographs in this scene",
                    options=all_photo_ids,
                    default=[
                        pid for pid in scene["photo_ids"]
                        if pid in photo_by_id
                    ],
                    format_func=lambda pid: (
                        f"{photo_by_id[pid]['title']} "
                        f"({photo_by_id[pid].get('event_date_display') or 'Date unknown'})"
                    ),
                    key=f"scene_photos_{profile_id}_{scene_index}",
                )
                scene["title"] = title
                scene["period"] = period
                scene["narration"] = narration
                scene["photo_ids"] = selected_photo_ids

                for photo_index, pid in enumerate(selected_photo_ids):
                    p_item = photo_by_id[pid]
                    col_photo, col_motion, col_duration = st.columns([1.2, 1.2, 0.8])
                    with col_photo:
                        resolved = resolve_local_path(p_item["file_path"])
                        if resolved and resolved.is_file():
                            st.image(str(resolved), caption=p_item["title"], width="stretch")
                    with col_motion:
                        default_motion = movement_cycle[
                            (scene_index + photo_index) % len(movement_cycle)
                        ]
                        movement = st.selectbox(
                            "Movement",
                            movement_cycle,
                            index=movement_cycle.index(
                                scene["movements"].get(pid, default_motion)
                            ),
                            key=f"scene_motion_{profile_id}_{scene_index}_{pid}",
                        )
                        scene["movements"][pid] = movement
                    with col_duration:
                        duration = st.number_input(
                            "Seconds",
                            min_value=1.0,
                            max_value=60.0,
                            value=float(scene["durations"].get(pid, 5.0)),
                            step=0.5,
                            key=f"scene_duration_{profile_id}_{scene_index}_{pid}",
                        )
                        scene["durations"][pid] = duration

                scene_audio_key = f"scene_audio_{profile_id}_{scene_index}"
                if tts_ok and st.button(
                    "Generate / refresh scene narration",
                    key=f"gen_scene_audio_{profile_id}_{scene_index}",
                ):
                    ok, path_or_error, duration = generate_tts_narration(
                        narration,
                        voice_id=voice_id,
                        rate=rate,
                        profile_name=f"{active_profile['full_name']}_scene_{scene_index + 1}",
                    )
                    if ok:
                        db.save_audio_record(
                            profile_id,
                            "tts_narration",
                            f"{title} — Scene {scene_index + 1}",
                            path_or_error,
                            duration,
                        )
                        st.session_state[scene_audio_key] = path_or_error
                        scene["narration_audio_path"] = path_or_error
                        scene["narration_duration"] = duration
                        st.success(f"Scene narration generated ({duration:.1f}s).")
                    else:
                        st.error(path_or_error)

                audio_path = st.session_state.get(
                    scene_audio_key,
                    scene.get("narration_audio_path"),
                )
                if audio_path and file_exists_nonempty(audio_path):
                    scene["narration_audio_path"] = audio_path
                    st.audio(str(resolve_local_path(audio_path)))

                st.markdown("**Optional AI Talking Portrait**")
                st.caption(
                    "If enabled, a clearly visible portrait and the scene narration are uploaded "
                    "only with your consent to Hugging Face's public hosted SadTalker service."
                )
                consent_key = f"ai_consent_{profile_id}_{scene_index}"
                ai_consent = st.checkbox(
                    "I consent to external processing of this portrait and narration",
                    value=False,
                    key=consent_key,
                )
                ai_enabled = st.checkbox(
                    "Enable AI Talking Portrait",
                    value=bool(scene.get("ai_enabled")),
                    key=f"ai_enabled_{profile_id}_{scene_index}",
                )
                scene["ai_enabled"] = ai_enabled
                if ai_enabled:
                    portrait_id = st.selectbox(
                        "Portrait photograph",
                        options=selected_photo_ids or all_photo_ids,
                        index=(
                            selected_photo_ids.index(scene["portrait_photo_id"])
                            if scene.get("portrait_photo_id") in selected_photo_ids
                            else 0
                        ),
                        format_func=lambda pid: photo_by_id[pid]["title"],
                        key=f"portrait_photo_{profile_id}_{scene_index}",
                    )
                    scene["portrait_photo_id"] = portrait_id
                    if st.button(
                        "Generate Talking Portrait",
                        key=f"generate_portrait_{profile_id}_{scene_index}",
                        disabled=not ai_consent,
                    ):
                        audio_path = st.session_state.get(scene_audio_key)
                        if not ai_consent:
                            st.warning("External processing consent is required.")
                        elif not audio_path or not file_exists_nonempty(audio_path):
                            st.warning("Generate or upload scene narration before creating a talking portrait.")
                        else:
                            ok, result, message = generate_talking_portrait(
                                portrait_photo_path=photo_by_id[portrait_id]["file_path"],
                                narration_audio_path=audio_path,
                                profile_name=active_profile["full_name"],
                                scene_title=title,
                            )
                            if ok:
                                scene["talking_portrait_path"] = result
                                st.session_state[
                                    f"portrait_result_{profile_id}_{scene_index}"
                                ] = result
                                st.success(message)
                            else:
                                st.warning(f"{message} The scene will use ordinary cinematic animation.")

                    portrait_result = st.session_state.get(
                        f"portrait_result_{profile_id}_{scene_index}",
                        scene.get("talking_portrait_path"),
                    )
                    if portrait_result and file_exists_nonempty(portrait_result):
                        scene["talking_portrait_path"] = portrait_result
                        st.caption("AI-generated reconstruction")
                        st.video(str(resolve_local_path(portrait_result)))

                ca, cb, cc = st.columns(3)
                with ca:
                    if st.button(
                        "Move scene up",
                        key=f"scene_up_{profile_id}_{scene_index}",
                        disabled=scene_index == 0,
                    ):
                        scenes[scene_index - 1], scenes[scene_index] = (
                            scenes[scene_index],
                            scenes[scene_index - 1],
                        )
                        st.session_state[storyboard_key] = scenes
                        st.rerun()
                with cb:
                    if st.button(
                        "Move scene down",
                        key=f"scene_down_{profile_id}_{scene_index}",
                        disabled=scene_index == len(scenes) - 1,
                    ):
                        scenes[scene_index + 1], scenes[scene_index] = (
                            scenes[scene_index],
                            scenes[scene_index + 1],
                        )
                        st.session_state[storyboard_key] = scenes
                        st.rerun()
                with cc:
                    if st.button(
                        "Remove scene",
                        key=f"scene_remove_{profile_id}_{scene_index}",
                    ):
                        scene_to_remove = scene_index

        if scene_to_remove is not None:
            scenes.pop(scene_to_remove)
            st.session_state[storyboard_key] = scenes
            st.rerun()

        if st.button("Add scene", key=f"add_scene_{profile_id}") and photos:
            scenes.append(
                {
                    "id": f"scene_{len(scenes) + 1}",
                    "title": f"Additional Chapter {len(scenes) + 1}",
                    "period": "Unrecorded period",
                    "narration": "Add the story for this chapter.",
                    "photo_ids": [all_photo_ids[0]],
                    "durations": {all_photo_ids[0]: 5.0},
                    "movements": {},
                    "ai_enabled": False,
                    "portrait_photo_id": None,
                    "talking_portrait_path": None,
                    "audio_path": None,
                    "narration_audio_path": None,
                    "narration_duration": 0.0,
                }
            )
            st.session_state[storyboard_key] = scenes
            st.rerun()

        st.markdown("#### 2. Background Music")
        active_music_path: str | None = None
        music_upload = st.file_uploader(
            "Upload background music",
            type=["mp3", "wav", "m4a", "ogg", "flac", "aac"],
            key=f"storyboard_music_{profile_id}",
        )
        if music_upload:
            sig = (music_upload.name, len(music_upload.getvalue()))
            if st.session_state.get(f"storyboard_mus_sig_{profile_id}") != sig:
                ok, music_result, duration = save_uploaded_music(
                    music_upload.getvalue(), music_upload.name
                )
                if ok:
                    db.save_audio_record(
                        profile_id,
                        "background_music",
                        music_upload.name,
                        music_result,
                        duration,
                    )
                    st.session_state[f"storyboard_music_path_{profile_id}"] = music_result
                    st.session_state[f"storyboard_mus_sig_{profile_id}"] = sig
                else:
                    st.error(music_result)
        active_music_path = st.session_state.get(f"storyboard_music_path_{profile_id}")

        if st.button(
            "Create Storyboard Memory Film (.mp4)",
            type="primary",
            key=f"create_storyboard_{profile_id}",
        ):
            prepared_scenes: list[dict] = []
            missing_audio = False
            for scene_index, scene in enumerate(scenes):
                items = []
                for pid in scene["photo_ids"]:
                    if pid not in photo_by_id:
                        continue
                    item = dict(photo_by_id[pid])
                    item["duration_sec"] = float(scene["durations"].get(pid, 5.0))
                    item["effect_type"] = ANIMATION_OPTIONS.get(
                        scene["movements"].get(pid, "Slow Zoom In"),
                        "zoom_in",
                    )
                    if scene.get("talking_portrait_path") and pid == scene.get("portrait_photo_id"):
                        item["talking_portrait_path"] = scene["talking_portrait_path"]
                    items.append(item)

                audio_path = st.session_state.get(
                    f"scene_audio_{profile_id}_{scene_index}",
                    scene.get("narration_audio_path"),
                )
                if not audio_path or not file_exists_nonempty(audio_path):
                    missing_audio = True
                prepared_scenes.append(
                    {
                        "title": scene["title"],
                        "items": items,
                        "durations": {
                            pid: float(scene["durations"].get(pid, 5.0))
                            for pid in scene["photo_ids"]
                        },
                        "narration_audio_path": audio_path,
                        "narration_duration": float(scene.get("narration_duration", 0.0)),
                    }
                )

            if not prepared_scenes or any(not s["items"] for s in prepared_scenes):
                st.error("Every scene must contain at least one photograph.")
            elif missing_audio:
                st.error("Generate narration for every scene before creating the storyboard film.")
            else:
                progress = st.progress(0.0, text="Preparing storyboard film...")
                ok, result, duration, warning = create_storyboard_memory_film(
                    profile=active_profile,
                    storyboard_scenes=prepared_scenes,
                    music_path_str=active_music_path,
                    include_captions=include_captions,
                    closing_message=closing_message,
                    progress_callback=lambda pct, msg: progress.progress(
                        pct, text=msg
                    ),
                )
                progress.empty()
                if not ok:
                    st.error(result)
                else:
                    if warning:
                        st.warning(warning)
                    db.save_video_record(
                        profile_id,
                        video_type="memory_film",
                        title=f"Storyboard — {active_profile['full_name']}",
                        file_path=result,
                        duration_sec=duration,
                    )
                    st.session_state[f"latest_film_path_{profile_id}"] = result
                    st.success(
                        f"Storyboard memory film exported ({duration:.1f}s, 1280×720 MP4)."
                    )

        latest_film = st.session_state.get(f"latest_film_path_{profile_id}")
        if latest_film and file_exists_nonempty(latest_film):
            abs_film = resolve_local_path(latest_film)
            assert abs_film is not None
            st.markdown("#### Completed Memory Film Preview")
            st.video(str(abs_film))
            st.download_button(
                "Download Memory Film (.mp4)",
                data=abs_film.read_bytes(),
                file_name=abs_film.name,
                mime="video/mp4",
                type="primary",
                width="stretch",
            )
        return

    # --- STEP 1: SELECT & ORDER PHOTOGRAPHS ---
    with st.container(border=True):
        st.markdown("### 1. Select & Arrange Photographs")
        st.write(
            "Choose which photographs to include and arrange the order in which they appear in the film."
        )

        selected_ids_key = f"film_selected_ids_{profile_id}"
        order_state_key = f"film_ordered_ids_{profile_id}"

        if selected_ids_key not in st.session_state:
            st.session_state[selected_ids_key] = list(all_photo_ids)
        else:
            st.session_state[selected_ids_key] = [
                pid for pid in st.session_state[selected_ids_key] if pid in photo_by_id
            ]

        chosen_ids = st.multiselect(
            "Photographs included in film",
            options=all_photo_ids,
            default=st.session_state[selected_ids_key],
            format_func=lambda pid: (
                f"{photo_by_id[pid]['title']} ({photo_by_id[pid].get('event_date_display') or 'Date unknown'})"
            ),
        )
        st.session_state[selected_ids_key] = chosen_ids

        # Sync ordered list with multiselect choices while preserving custom user ordering
        prev_order = [
            pid for pid in st.session_state.get(order_state_key, all_photo_ids) if pid in chosen_ids
        ]
        for pid in chosen_ids:
            if pid not in prev_order:
                prev_order.append(pid)
        st.session_state[order_state_key] = prev_order
        ordered_ids: list[int] = st.session_state[order_state_key]

        if not ordered_ids:
            st.warning("Select at least one photograph above to include in your memory film.")
        else:
            st.markdown("**Film Sequence & Motion Style:**")
            for idx, pid in enumerate(ordered_ids):
                p_item = photo_by_id[pid]
                latest_anim = db.get_latest_photo_animation(pid)
                has_saved_anim = bool(latest_anim and file_exists_nonempty(latest_anim.get("file_path")))

                row_c1, row_c2, row_c3, row_c4 = st.columns([0.65, 2.2, 1.4, 0.9], gap="small")
                with row_c1:
                    img_p = resolve_local_path(p_item["file_path"])
                    if img_p and img_p.is_file():
                        st.image(str(img_p), width="stretch")
                with row_c2:
                    st.markdown(
                        f"**{idx + 1}. {p_item['title']}**  \n"
                        f"<span style='color:#B9AD9C;font-size:0.86rem;'>"
                        f"{html.escape(p_item.get('event_date_display') or 'Date unknown')}</span>",
                        unsafe_allow_html=True,
                    )
                with row_c3:
                    motion_choices = []
                    if has_saved_anim:
                        eff_lbl = EFFECT_LABELS.get(
                            latest_anim.get("effect_type", ""), "Animated"
                        )
                        motion_choices.append(f"Saved Clip ({eff_lbl})")
                    motion_choices.extend(["Auto Subtle Motion", "Slow Zoom In", "Slow Zoom Out", "Cinematic Pan"])
                    st.selectbox(
                        "Motion",
                        options=motion_choices,
                        key=f"film_motion_{profile_id}_{pid}",
                        label_visibility="collapsed",
                    )
                with row_c4:
                    up_col, dn_col = st.columns(2)
                    with up_col:
                        if st.button(
                            "↑",
                            key=f"move_up_{profile_id}_{pid}",
                            disabled=(idx == 0),
                            help="Move earlier in film",
                            width="stretch",
                        ):
                            ordered_ids[idx - 1], ordered_ids[idx] = ordered_ids[idx], ordered_ids[idx - 1]
                            st.session_state[order_state_key] = ordered_ids
                            st.rerun()
                    with dn_col:
                        if st.button(
                            "↓",
                            key=f"move_dn_{profile_id}_{pid}",
                            disabled=(idx == len(ordered_ids) - 1),
                            help="Move later in film",
                            width="stretch",
                        ):
                            ordered_ids[idx + 1], ordered_ids[idx] = ordered_ids[idx], ordered_ids[idx + 1]
                            st.session_state[order_state_key] = ordered_ids
                            st.rerun()

        opt_c1, opt_c2 = st.columns([1, 2])
        with opt_c1:
            include_captions = st.checkbox(
                "Show date & photograph captions",
                value=True,
                key=f"film_captions_{profile_id}",
            )
        with opt_c2:
            closing_message = st.text_input(
                "Closing Screen Tribute Message",
                value=DEFAULT_CLOSING_MESSAGE,
                key=f"film_closing_msg_{profile_id}",
            )

    # --- STEP 2: NARRATION ---
    stored_bio = db.get_biography(profile_id)
    default_narration_script = (
        stored_bio["content"]
        if (stored_bio and stored_bio.get("content"))
        else generate_biography(active_profile, photos)
    )

    tts_ok, tts_voices, tts_status_msg = get_available_tts_voices()
    active_narration_path: str | None = None

    with st.container(border=True):
        st.markdown("### 2. Biography Voice Narration")
        narration_modes = [
            "Offline Text-to-Speech (pyttsx3)",
            "Upload Recorded Narration Audio",
            "No Voice Narration",
        ]
        default_mode_idx = 0 if tts_ok else 1
        narration_mode = st.radio(
            "Narration Source",
            options=narration_modes,
            index=default_mode_idx,
            horizontal=True,
        )

        if narration_mode == "Offline Text-to-Speech (pyttsx3)":
            narration_script_key = f"film_narration_text_{profile_id}"
            if narration_script_key not in st.session_state:
                st.session_state[narration_script_key] = default_narration_script

            if st.button("Load Latest Saved Biography into Script", key=f"sync_script_{profile_id}"):
                latest_b = db.get_biography(profile_id)
                st.session_state[narration_script_key] = (
                    latest_b["content"]
                    if (latest_b and latest_b.get("content"))
                    else generate_biography(active_profile, photos)
                )
                st.rerun()

            narration_text = st.text_area(
                "Narration Script (edit freely before generating audio)",
                key=narration_script_key,
                height=190,
            )

            if not tts_ok:
                st.warning(tts_status_msg)
            else:
                vc1, vc2, vc3 = st.columns([1.8, 1.1, 1.1])
                voice_labels = {v["id"]: v["label"] for v in tts_voices}
                with vc1:
                    chosen_voice_id = st.selectbox(
                        "Choose Narration Voice",
                        options=list(voice_labels.keys()),
                        format_func=lambda vid: voice_labels[vid],
                    )
                with vc2:
                    pace_choice = st.selectbox(
                        "Speaking Pace",
                        options=["Slow & Reflective", "Warm Storytelling", "Standard"],
                        index=1,
                    )
                    pace_wpm = {
                        "Slow & Reflective": 138,
                        "Warm Storytelling": 152,
                        "Standard": 168,
                    }[pace_choice]
                with vc3:
                    st.write("")
                    st.write("")
                    gen_tts_clicked = st.button(
                        "Preview Voice Audio",
                        key=f"btn_gen_tts_{profile_id}",
                        width="stretch",
                    )

                if gen_tts_clicked:
                    with st.spinner("Generating offline voice narration..."):
                        ok_tts, tts_path_or_err, tts_dur = generate_tts_narration(
                            text=narration_text,
                            voice_id=chosen_voice_id,
                            rate=pace_wpm,
                            profile_name=active_profile["full_name"],
                        )
                    if not ok_tts:
                        st.error(tts_path_or_err)
                    else:
                        db.save_audio_record(
                            profile_id=profile_id,
                            audio_type="tts_narration",
                            label=f"TTS Narration ({voice_labels[chosen_voice_id]})",
                            file_path=tts_path_or_err,
                            duration_sec=tts_dur,
                        )
                        st.session_state[f"active_tts_path_{profile_id}"] = tts_path_or_err
                        st.session_state[f"active_tts_text_sig_{profile_id}"] = (
                            narration_text.strip(),
                            chosen_voice_id,
                            pace_wpm,
                        )
                        st.success(f"Narration audio generated ({tts_dur:.1f}s).")

                saved_tts = st.session_state.get(f"active_tts_path_{profile_id}")
                if saved_tts and file_exists_nonempty(saved_tts):
                    active_narration_path = saved_tts
                    st.audio(str(resolve_local_path(saved_tts)))

        elif narration_mode == "Upload Recorded Narration Audio":
            st.caption(
                "Upload a personal voice recording read by you or a family member (WAV, MP3, M4A, OGG, FLAC)."
            )
            rec_upload = st.file_uploader(
                "Upload Recorded Narration",
                type=["wav", "mp3", "m4a", "ogg", "flac", "aac"],
                key=f"rec_narr_upload_{profile_id}",
            )
            if rec_upload is not None:
                rec_sig = (rec_upload.name, len(rec_upload.getvalue()))
                if st.session_state.get(f"last_rec_sig_{profile_id}") != rec_sig:
                    ok_rec, rec_path_or_err, rec_dur = save_uploaded_narration(
                        rec_upload.getvalue(), rec_upload.name
                    )
                    if not ok_rec:
                        st.error(rec_path_or_err)
                    else:
                        db.save_audio_record(
                            profile_id=profile_id,
                            audio_type="recorded_narration",
                            label=rec_upload.name,
                            file_path=rec_path_or_err,
                            duration_sec=rec_dur,
                        )
                        st.session_state[f"last_rec_sig_{profile_id}"] = rec_sig
                        st.session_state[f"selected_rec_path_{profile_id}"] = rec_path_or_err

            saved_recordings = [
                a
                for a in db.get_audio_files(profile_id, audio_type="recorded_narration")
                if file_exists_nonempty(a.get("file_path"))
            ]
            if saved_recordings:
                rec_options = {a["file_path"]: f"{a['label']} ({a['duration_sec']:.1f}s)" for a in saved_recordings}
                chosen_rec_path = st.selectbox(
                    "Selected Recorded Narration",
                    options=list(rec_options.keys()),
                    format_func=lambda p: rec_options[p],
                )
                active_narration_path = chosen_rec_path
                st.audio(str(resolve_local_path(chosen_rec_path)))

    # --- STEP 3: BACKGROUND MUSIC ---
    active_music_path: str | None = None
    with st.container(border=True):
        st.markdown("### 3. Background Music (Optional)")
        st.caption(
            "Upload an instrumental or favorite song (MP3, WAV, M4A, OGG). Music volume automatically ducks softly whenever narration is speaking."
        )
        music_upload = st.file_uploader(
            "Upload Background Music File",
            type=["mp3", "wav", "m4a", "ogg", "flac", "aac"],
            key=f"bg_music_upload_{profile_id}",
        )
        if music_upload is not None:
            mus_sig = (music_upload.name, len(music_upload.getvalue()))
            if st.session_state.get(f"last_mus_sig_{profile_id}") != mus_sig:
                ok_mus, mus_path_or_err, mus_dur = save_uploaded_music(
                    music_upload.getvalue(), music_upload.name
                )
                if not ok_mus:
                    st.error(mus_path_or_err)
                else:
                    db.save_audio_record(
                        profile_id=profile_id,
                        audio_type="background_music",
                        label=music_upload.name,
                        file_path=mus_path_or_err,
                        duration_sec=mus_dur,
                    )
                    st.session_state[f"last_mus_sig_{profile_id}"] = mus_sig
                    st.session_state[f"selected_mus_path_{profile_id}"] = mus_path_or_err

        saved_music = [
            a
            for a in db.get_audio_files(profile_id, audio_type="background_music")
            if file_exists_nonempty(a.get("file_path"))
        ]
        if saved_music:
            mus_choices = {"": "No background music"}
            for m in saved_music:
                mus_choices[m["file_path"]] = f"{m['label']} ({m['duration_sec']:.1f}s)"
            default_mus_key = st.session_state.get(
                f"selected_mus_path_{profile_id}", saved_music[0]["file_path"]
            )
            if default_mus_key not in mus_choices:
                default_mus_key = saved_music[0]["file_path"]
            chosen_mus = st.selectbox(
                "Background Music Track",
                options=list(mus_choices.keys()),
                index=list(mus_choices.keys()).index(default_mus_key),
                format_func=lambda k: mus_choices[k],
            )
            if chosen_mus:
                active_music_path = chosen_mus
                st.audio(str(resolve_local_path(chosen_mus)))

    # --- STEP 4: GENERATE FINAL MEMORY FILM ---
    st.markdown("### 4. Generate & Preview Memory Film")
    generate_film_clicked = st.button(
        "Create Memory Film (.mp4)",
        type="primary",
        width="stretch",
    )

    if generate_film_clicked:
        if not ordered_ids:
            st.error("Please select at least one photograph in Step 1 before generating a memory film.")
        else:
            progress = st.progress(0.0, text="Preparing memory film elements...")
            narration_for_film = active_narration_path

            # Auto-synthesize TTS narration if user chose TTS and hasn't generated or edited script since
            if narration_mode == "Offline Text-to-Speech (pyttsx3)":
                script_txt = (st.session_state.get(f"film_narration_text_{profile_id}") or "").strip()
                if not script_txt:
                    st.warning("Narration script is empty — proceeding without voice narration.")
                    narration_for_film = None
                elif tts_ok:
                    current_sig = (script_txt, chosen_voice_id, pace_wpm)
                    cached_sig = st.session_state.get(f"active_tts_text_sig_{profile_id}")
                    if not narration_for_film or cached_sig != current_sig or not file_exists_nonempty(narration_for_film):
                        progress.progress(0.03, text="Synthesizing offline biography narration...")
                        ok_tts, tts_res, tts_dur = generate_tts_narration(
                            text=script_txt,
                            voice_id=chosen_voice_id,
                            rate=pace_wpm,
                            profile_name=active_profile["full_name"],
                        )
                        if ok_tts:
                            db.save_audio_record(
                                profile_id=profile_id,
                                audio_type="tts_narration",
                                label="Film Biography Narration",
                                file_path=tts_res,
                                duration_sec=tts_dur,
                            )
                            st.session_state[f"active_tts_path_{profile_id}"] = tts_res
                            st.session_state[f"active_tts_text_sig_{profile_id}"] = current_sig
                            narration_for_film = tts_res
                        else:
                            st.warning(f"{tts_res} Continuing film export without voice narration.")
                            narration_for_film = None
                else:
                    st.warning("Offline TTS is unavailable on this machine; exporting film without TTS audio.")
                    narration_for_film = None
            elif narration_mode == "Upload Recorded Narration Audio" and not narration_for_film:
                st.warning("No recorded narration file uploaded — exporting film without voice narration.")

            # Assemble ordered items with chosen motion / Feature Two clips
            ordered_film_items: list[dict] = []
            for pid in ordered_ids:
                base_photo = dict(photo_by_id[pid])
                motion_choice = st.session_state.get(
                    f"film_motion_{profile_id}_{pid}", "Auto Subtle Motion"
                )
                latest_anim = db.get_latest_photo_animation(pid)
                if motion_choice.startswith("Saved Clip") and latest_anim and file_exists_nonempty(latest_anim.get("file_path")):
                    base_photo["animation_clip_path"] = latest_anim["file_path"]
                    base_photo["effect_type"] = latest_anim.get("effect_type", "")
                elif motion_choice in ANIMATION_OPTIONS:
                    base_photo["effect_type"] = ANIMATION_OPTIONS[motion_choice]
                ordered_film_items.append(base_photo)

            ok_film, film_path_or_err, film_dur, warn_note = create_memory_film(
                profile=active_profile,
                selected_items=ordered_film_items,
                narration_path_str=narration_for_film,
                music_path_str=active_music_path,
                include_captions=include_captions,
                closing_message=closing_message,
                progress_callback=lambda pct, msg: progress.progress(min(1.0, max(0.0, pct)), text=msg),
            )
            progress.empty()

            if not ok_film:
                st.error(film_path_or_err)
            else:
                if warn_note:
                    st.warning(warn_note)
                db.save_video_record(
                    profile_id=profile_id,
                    video_type="memory_film",
                    title=f"Memory Lane — {active_profile['full_name']}",
                    file_path=film_path_or_err,
                    duration_sec=film_dur,
                )
                st.session_state[f"latest_film_path_{profile_id}"] = film_path_or_err
                st.success(
                    f"Memory film exported ({film_dur:.1f}s, 1280×720 MP4) and saved to `{film_path_or_err}`."
                )

    # Display latest or previously generated memory films
    latest_film = st.session_state.get(f"latest_film_path_{profile_id}")
    saved_films = [
        v
        for v in db.get_videos_for_profile(profile_id, video_type="memory_film")
        if file_exists_nonempty(v.get("file_path"))
    ]
    if (not latest_film or not file_exists_nonempty(latest_film)) and saved_films:
        latest_film = saved_films[0]["file_path"]

    if latest_film and file_exists_nonempty(latest_film):
        abs_film = resolve_local_path(latest_film)
        assert abs_film is not None
        st.markdown("#### Completed Memory Film Preview")
        st.video(str(abs_film))
        st.download_button(
            "Download Memory Film (.mp4)",
            data=abs_film.read_bytes(),
            file_name=abs_film.name,
            mime="video/mp4",
            type="primary",
            width="stretch",
        )


# ---------------------------------------------------------------------------
# APPLICATION ENTRYPOINT
# ---------------------------------------------------------------------------

def main() -> None:
    st.set_page_config(
        page_title="Memory Lane — Your family's story, brought to life.",
        page_icon="🎞️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    ensure_directories()
    db.init_db()
    inject_nostalgic_styles()

    if "current_page" not in st.session_state:
        st.session_state["current_page"] = "Home"

    profiles = db.list_profiles()
    active_profile = render_sidebar(profiles)

    page = st.session_state["current_page"]
    if page == "Home":
        render_home_page(profiles, active_profile)
    elif page == "Reconstruct a Life":
        render_reconstruct_page(profiles, active_profile)
    elif page == "Bring Memories to Life":
        render_animation_page(active_profile)
    elif page == "Create a Memory Film":
        render_memory_film_page(active_profile)


if __name__ == "__main__":
    main()

# Memory Lane

> *"Your family's story, brought to life."*

**Memory Lane** is a local, offline-first Python application that helps families preserve the life stories of elderly or deceased relatives.

---

## Development

This project was built collaboratively between the developer and **Kiro** (AI assistant, [Kiro IDE](https://kiro.dev)) working side by side in the same codebase. Architecture decisions, module design, and all implementation details were discussed and refined together. See `.kiro/steering/kiro-contributions.md` for a full record of technical decisions Kiro contributed to.

--- By combining treasured family photographs, approximate or exact historical dates, personal recollections, offline text-to-speech (or recorded family voices), and gentle Ken Burns cinematography, Memory Lane builds chronological biographies and exportable MP4 tribute films directly on your computer.

All profiles, photographs, audio files, biographies, and generated videos remain **100% local** inside `data/` — no cloud databases, paid APIs, or internet connection are required once dependencies are installed.

---

## Project Structure

```text
memory_lane/
├── app.py               # Streamlit user interface (Home + 3 core features)
├── database.py          # Local SQLite schema & safe media lifecycle operations
├── timeline.py          # Chronological sorting, era grouping, & milestone detection
├── biography.py         # Offline, strictly factual template-based biography generator
├── animation.py         # Pillow + FFmpeg Ken Burns photo animation (1280x720 MP4)
├── narration.py         # Offline pyttsx3 TTS synthesis & recorded audio handling
├── video_creator.py     # Final MP4 memory film assembly, cross-dissolves, & audio ducking
├── requirements.txt     # Minimal Python package dependencies
├── README.md            # Setup & usage documentation
├── data/
│   ├── memory_lane.db   # Local SQLite database (auto-created)
│   ├── photos/          # Locally stored family photographs
│   ├── audio/           # Locally generated TTS & uploaded narration/music
│   └── videos/          # Animated photo clips & exported memory films
└── utils/
    └── helpers.py       # Path helpers, date validation, media checks, & typography
```

*(Missing `data/` subdirectories and `memory_lane.db` are created automatically on startup.)*

---

## Prerequisites

1. **Python 3.11 or newer** (`python --version` or `python3 --version`).
2. **FFmpeg** installed and available on your system `PATH` (used for photo animations and MP4 film creation).
3. **Operating System Offline Speech Engine** *(optional — required only for automated text-to-speech narration; recorded audio uploads always work without it)*:
   - **Windows:** Built-in (`SAPI5` voices are preinstalled).
   - **macOS:** Built-in (`AVSpeechSynthesizer` / `NSSpeechSynthesizer` voices are preinstalled).
   - **Linux (Ubuntu / Debian):** Install `espeak-ng` and `libespeak1`:
     ```bash
     sudo apt-get update && sudo apt-get install -y espeak-ng libespeak1
     ```

---

## FFmpeg Installation Instructions

Verify whether FFmpeg is already installed by running:

```bash
ffmpeg -version
```

If FFmpeg is not installed yet:

- **Windows (Winget — built into Windows 10/11):**
  ```powershell
  winget install Gyan.FFmpeg
  ```
  *(Restart your terminal after installation so `ffmpeg` is added to `PATH`.)*

- **macOS (Homebrew):**
  ```bash
  brew install ffmpeg
  ```

- **Linux (Ubuntu / Debian):**
  ```bash
  sudo apt-get update && sudo apt-get install -y ffmpeg
  ```

---

## Installation & Virtual Environment Setup (`.venv`)

Always install dependencies inside a dedicated `.venv` virtual environment inside `memory_lane/` so your system Python installation remains untouched.

### Windows (PowerShell)

```powershell
cd memory_lane
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

### macOS / Linux (Bash / Zsh)

```bash
cd memory_lane
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

---

## Launching the Application

With `.venv` activated inside the `memory_lane/` directory, run:

```bash
streamlit run app.py
```

Streamlit will start a local server (typically at `http://localhost:8501`) and open Memory Lane in your browser.

---

## How to Use the Three Core Features

### 1. Reconstruct a Life
1. Open **Reconstruct a Life** from the sidebar or Home page.
2. In **1. Family Profile**, enter your relative's full name, birth date (exact date such as `1938-05-14` or approximate year such as `c. 1938` or `May 1938`), optional death date, family relationships, and personal description.
3. In **2. Add Photographs & Memories**, upload one or multiple family photographs (`JPG`, `PNG`, `WEBP`, `BMP`, `TIFF`) and record each photo's title, date or approximate year (e.g., `Summer 1962`, `1956-06-08`, `1970s`), event description, people pictured, and personal family story.
4. In **3. Visual Timeline**, browse the photographs automatically arranged in chronological order by era, and **Edit** or **Delete** individual entries at any time.
5. In **4. Family Biography**, generate a warm, chronological narrative strictly grounded in your entries (with uncertain or unrecorded details transparently noted), edit it freely, save changes to SQLite, or download it as a `.txt` keepsake.

### 2. Bring Memories to Life
1. Open **Bring Memories to Life**.
2. Choose any uploaded photograph (landscape or portrait — aspect ratio is automatically preserved on a warm blurred darkroom canvas without stretching or cropping faces).
3. Select one of the three nostalgic motion styles:
   - **Slow Zoom In**
   - **Slow Zoom Out**
   - **Cinematic Pan**
   - **Pan Left**
   - **Pan Right**
   - **Pan Up**
   - **Pan Down**
4. Choose a clip duration (5–7 seconds) and click **Generate Animated Memory (.mp4)**.
5. Preview the resulting `1280×720` MP4 right in the browser or download it; the original photograph file in `data/photos/` is never modified.

### 3. Create a Memory Film
1. Open **Create a Memory Film**.
2. Choose **Storyboard (multiple scenes)** for chronological, synchronized storytelling or keep the existing **Classic slideshow** workflow.
3. In storyboard mode, split the saved/generated biography into editable scenes; edit titles, periods, narration, photographs, durations, and camera movements for each scene.
4. Generate a separate offline `pyttsx3` narration file for every scene. Scene photographs are distributed across the narration duration, with crossfades between photographs.
5. Optionally enable an AI talking portrait for one scene. External processing is explicit opt-in; a clearly labeled generated portrait is used alongside the remaining photographs. Failed or unavailable AI requests fall back to ordinary cinematic animation.
6. Optionally upload background music. Memory Lane lowers its volume while scene narration is playing and exports one continuous synchronized MP4.
7. Click **Create Storyboard Memory Film (.mp4)** to export a `1280×720`, 24 FPS H.264/AAC film into `data/videos/`, preview it in-app, and download it.

---

## Offline Functionality & Limitations

- **100% Offline After Setup:** Once `.venv` packages and FFmpeg are installed, no internet connection is used or required.
- **Offline Text-to-Speech Quality:** `pyttsx3` relies on your operating system's built-in offline voices (`SAPI5` on Windows, `NSSpeechSynthesizer` on macOS, `espeak-ng` on Linux). Linux `espeak-ng` voices sound more robotic than recorded human speech; for the warmest emotional tribute, families can record their own voice reading the generated biography and upload the audio file directly in **Create a Memory Film**.
- **No Facial Recognition or Synthetic Voice Cloning:** Memory Lane does not perform automated facial recognition or clone voices. AI talking portraits are optional and require explicit consent before a portrait and narration are sent to the inspected public Hugging Face SadTalker endpoint. A failed, unavailable, or non-responsive hosted service automatically falls back to local Pillow/FFmpeg cinematic animation.

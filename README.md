# social-video-editor (`sve`)

[![tests](https://github.com/MetadHInd/social-video-editor/actions/workflows/tests.yml/badge.svg)](https://github.com/MetadHInd/social-video-editor/actions/workflows/tests.yml)

A Python + FFmpeg engine that turns raw phone clips into finished **vertical social videos**
(TikTok, Reels, Shorts). It analyzes your footage, proposes an editable plan, and renders it:
a hook in the first second, cuts that land on the music's beat, typed text cards with color emoji,
polaroid and collage pieces, ASMR-friendly audio, loudness mastering (targets −14 LUFS) and correct handling of
iPhone HDR footage.

It also makes **explainer videos from a script**: you write what you say and record yourself, and one
command (`sve make`) finds your best takes, draws animated graphics and illustrated scenes for what you
say, fetches licensed b-roll, cleans the voice, composes an original music track, reviews its own render
and fixes what it can.

And it turns **the photos of a trip into a reel cut to one song**: people and statues cut out as on a poster,
each photo arriving on the beat and becoming a paper print, the words of the title when they are sung, and flights
through the album in 3D with Blender.

| You have | You get | How |
|---|---|---|
| Phone clips | A vertical video cut on the beat | `unboxing`, `haul`, `tutorial`, `review`, `vlog`, `before_after`, `storytime` |
| A script and a recording of you (video or voice memo) | An explainer with graphics, b-roll, music and subtitles | `explainer` + `sve make` |
| Photos, a few clips and a song | A reel of up to a minute | [`edit`](#photo-reels-cut-to-a-song) |
| Hundreds of photos and a playlist | A long landscape slideshow | [`slideshow`](#photo-slideshows-landscape) |
| A meeting, a class or a screen recording | The same one without the long pauses | `talk` |
| A finished video or a voice note, no project | Its audio, its words or its checks | `sve audio`, `sve transcribe`, `sve check --video` |

Everything the engine decides is written to a plain `plan.json` that you (or an AI agent) can edit
and render again. Originals are never modified.

## Demo

The GIFs are excerpts of real `sve render` output. Every input is synthetic: a trip that never happened (low-poly places
rendered with Blender), FFmpeg gradients, Pillow-drawn shapes and photos, synthesized music and a voice memo read by a speech
synthesizer. [`scripts/make_demo.py`](scripts/make_demo.py) rebuilds them all from scratch.

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/media/demo_reel.gif" alt="Reel demo: a traveler and a lighthouse cut out in front of photos that arrive out of focus and become paper prints, with the words SUMMER and BEGINS behind them" width="270"><br>
      <sub><b>Photos cut to a song</b>: a folder of photos and a song, nothing else. Cut-out subjects, photos that arrive out of focus and become prints with their place and day, and the words when they are sung.</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/media/demo_flights.gif" alt="Reel demo after the drop: a flight through a tunnel of hanging photos with the word NIGHT, the traveler at night, and a big neon wheel made of the album" width="270"><br>
      <sub><b>…and the same video from the drop on</b>: a flight through the album and a big wheel made of it, in 3D with Blender.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/media/demo_explainer.gif" alt="Explainer demo: a title card, an illustrated battery that drains, bars, a list, a versus card and a big number, each over the sentence it explains, with word-by-word subtitles" width="270"><br>
      <sub><b>Explainer from a script</b> — a voice memo and a <code>script.md</code>: every cue becomes an animated graphic over its sentence (title, illustrated scene, bars, list, versus, number), with word-by-word subtitles.</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/media/demo_vertical.gif" alt="Vertical demo: typed hook card, whip and slide transitions, a polaroid and a collage, cut on the beat" width="270"><br>
      <sub><b>Vertical 9:16</b> — a hand-written <code>plan.json</code>: typed cards, zoom punch, beat pulse, polaroid, collage, every cut on the beat.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/media/demo_morph.gif" alt="Morph demo: a phone turns into a camera and then into a flashlight, each when it is said" width="270"><br>
      <sub><b>One thing turns into another</b>: a single line of data, <code>[morph items="Phone; Camera; Flashlight"]</code>. The shapes and the colors change in a scene drawn by Chrome.</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/media/demo_sketch.gif" alt="Sketch demo: a pencil draws a router line by line and then its antenna, chip and cable, with their names" width="270"><br>
      <sub><b>A drawing that traces itself</b>: <code>[sketch subject="Router" items="Antenna; Chip; Cable"]</code>. Each part comes in when the voice names it.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/media/demo_map.gif" alt="Map demo: a trip from Madrid to Lima with stops in New York and Mexico City on a relief map, while the kilometers add up" width="270"><br>
      <sub><b>A trip with its stops</b>: <code>[map from="Madrid" via="New York; Mexico City" to="Lima"]</code>. The map is offline and the kilometers are measured.</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/media/demo_code.gif" alt="Code demo: a loop typed on a laptop turns into a single line" width="270"><br>
      <sub><b>Code that turns into other code</b>: what both have in common travels to its new place and the rest is typed.</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" colspan="2">
      <img src="docs/media/demo_slideshow.gif" alt="Landscape slideshow demo: photos in chronological order with Ken Burns motion and crossfades" width="480"><br>
      <sub><b>Landscape 16:9 slideshow</b> (2× speed) — 12 photos sorted by EXIF date, Ken Burns, crossfades, auto-tone on a dark photo, a 2-song AutoMix with photo changes on the beat.</sub>
    </td>
  </tr>
</table>

```bash
python scripts/make_demo.py                 # a few minutes: renders the demos in a temp workspace → docs/media/*.gif
python scripts/make_demo.py --only reel     # just the photo reel (Blender and, for the cut-outs, macOS)
```

## Features

- **Analysis** — brightness, sharpness, motion and color per frame (OpenCV), scene changes
  (PySceneDetect), loudness and sound peaks (librosa), word-level transcription (faster-whisper).
- **Transcription of any recording, without a project** — `sve transcribe` takes a voice note (.opus,
  .ogg, .m4a), a WAV at any rate or a video and writes its words with their times (`words.json`) and,
  with `--srt`, subtitles. Audio is decoded by FFmpeg, every Whisper run has a time limit (120 s + 4 × the
  audio's length, + 15 min when the model is downloaded first; `SVE_TRANSCRIBE_TIMEOUT` sets another),
  all the attempts of one transcription share a total limit, a model download is announced with its size
  (`SVE_OFFLINE` turns Whisper downloads off), and a run that fails or runs out of time is retried once
  with the closest model already downloaded. Names it gets wrong are fixed with a vocabulary (`--context`) and
  replacements (`--replace "acmi flow=AcmeFlow"`); `--vad-pad-ms` changes how much sound
  is kept around speech (try other values, also 0, when a first or last word is lost). In a project: `transcription.context` / `replace` / `vad_pad_ms`.
- **The whole audio of a finished video, without a project** — `sve audio <video> --voice <recording>`: the voice
  cleaned over the whole recording (RNNoise), optionally given presence (leveler + EQ + compressor + soft limiter,
  `--voice-presence`), transcribed, its breaths lowered without touching words and placed at `--offset`;
  music composed by the engine for that voice (sections from a JSON file, from a script's `#` arc headings
  aligned to the transcription, or from the transcribed sentences; proof of origin next to the output) or a
  track given as it is, measured against the voice (`music.under_voice_db` / `under_pause_db` / `intro_db`, or the
  `--music-…-db` flags);
  sound effects at given seconds; all mixed under the picture (copied, never re-encoded) and mastered to
  `--loudness` / `audio.true_peak`. Stems and a `.summary.json` are written next to the result.
- **Automatic first plan** — scores every instant (motion, loudness, peaks, voice, keywords,
  sharpness, color), picks the best windows without cutting phrases or crossing scene changes,
  covers the whole footage, and starts with a *teaser* hook (the best moment first).
- **Beat-synced editing** — music beat grid and "drop" detection; the song can start so its drop
  lands at a chosen second; cuts snap to the nearest beat, or every cut lands exactly on a beat
  (`"beats": N` per shot); `beat_pulse` zooms on every beat.
- **Photo reels cut to a song**: the `edit` recipe takes a folder of photos, a few clips and one song. It finds the part around
  the drop, gives each photo the light it has (day, sunset, night), fills the frame with the words of the title exactly when they
  are sung, over photos that say the same, and signs the places by GPS, offline. Nearly the whole album is used, and the photos you
  name as `favorites` get a moment of their own. See [Photo reels](#photo-reels-cut-to-a-song).
- **Cut-out subjects**: people, statues and buildings are cut out on your machine (Apple Vision), graded so that only whole ones
  are used, and rise from the bottom edge as the largest thing in the picture. Behind them each photo arrives out of focus filling
  the frame and becomes a large paper print, sharp, taped, with the place and the day written by hand.
- **3D flights with Blender**: a tunnel of hanging photos and a big wheel made of the album. Blender is optional: without it the
  same shots are fast bursts of photos.
- **Words that move like what they say**: SHINE sparkles, NIGHT brings stars, DANCING sways on the beat, FEEL beats like a heart,
  BEGINS rises and EYES opens, in English and Spanish.
- **Animated graphics from data** — bars, line charts, versus (two things face to face), big numbers,
  product cards, titles, headlines, lists, a terminal that types code, a screenshot in a device frame
  with a zoom, code that turns into other code, two options and which one wins, a claim stamped true or false, a counter
  that adds up, a pile that grows, a radar, big words that move, a thing that turns into another one, a drawing that
  traces itself, animated scenes (20 actions: send, store, compare, search, download, share…) and
  maps in relief (a trip, with its stops and the kilometers of every leg, a list of places, your own GPX route, a country with its figure; 2,900 cities offline) and
  diagrams (chains, branches and loops) with 83 illustrations (phone, router, cell tower, server,
  chip…), written as a few key/value pairs and drawn locally: laid out for vertical or landscape,
  alive (scenery, blinking lights, a marker that travels), themeable per channel with packs — a pack
  can also draw its own characters and places. Real footage can go behind them (`backdrop`), toned with the theme and
  with the contrast of every word measured. Emoji are in color in every text, and signs the font lacks (→, ✓, Japanese) come from
  another font of the system. See [docs/GRAPHICS.md](docs/GRAPHICS.md).
- **Scenes drawn by a browser, when there is one**: the shapes of a thing that becomes another one are a scene of [Revideo](https://github.com/midrender/revideo) that come built with the package. With
  Chrome, Chromium or Edge installed the engine uses it by itself, with no window, no Node, no downloads and no telemetry. Without a
  browser the same graphics are drawn another way, with the same data at the same seconds. See [docs/RENDERER.md](docs/RENDERER.md).
- **The engine chooses the graphics** — in the `explainer` recipe a director reads each sentence and
  decides what to show without any cue: figures said aloud become bars (also across two sentences, and
  when the numbers are said in words, or as "half an hour" and "2 mil 500 millones"), dated figures a line chart, two named things a versus, a command
  a terminal, a flow between things a diagram, a list a list, a quote a headline, an action an animated
  scene. What is denied ("stop closing your apps") is not drawn. Cues in the script (`[bars …]`) are still there when you want to decide yourself.
- **One command that reviews itself** — `sve make` plans, fetches or draws the footage, renders a
  draft, checks it and fixes what it finds, step by step (another clip → another drawing → removed;
  a face cut by the frame → re-framed; text out of the safe area → moved; music over the voice →
  lowered), then tells you what is left to decide. `sve render` keeps what it adjusted. It works for every recipe.
- **From a script to the video** — write what you say with cues for what is on screen
  (`[bars data="…"]`), record yourself repeating whatever goes wrong, and the `explainer` recipe finds
  the best take of every sentence, puts them in script order and shows each graphic or photo over your
  voice, with subtitles that say what the script says. While the presenter is on screen, small
  illustrated notes pop up around them as things are named, and cuts and long shots rotate three
  framings and drift slowly, so one camera reads like several. Optionally the presenter stays in a
  corner window (picture-in-picture) over the graphics. The data of a graphic waits for the voice: each bar, point,
  row or step comes in when it is said. Mark stretches with `[short name]` … `[/short]`
  (or let the engine propose them, `script.shorts: auto`) and `sve render <project> --short name` makes each a
  vertical video of its own; a voice memo works as the recording too (drawn on the theme's backdrop), and
  `subtitles.style: caption` draws the subtitles in the graphics' narration box.
  See [docs/PLAN_FORMAT.md](docs/PLAN_FORMAT.md#scripts-and-cutaways-the-explainer-recipe).
- **B-roll with a paper trail** — a `[broll query="…"]` cue becomes a clip fetched from sources you
  allow: free stock libraries (Pexels, Pixabay), Wikimedia Commons (open licenses only) and the official
  channels of the brands you list (never anyone else's). The local vision model picks the clip and
  the piece of it that show the query best; every file is recorded (`footage/credits.json`: source,
  author, license, hash) and credited on screen and in `credits.txt`; `sve check` warns about clips that
  stay too long or have no record. Clips with printed text are avoided and every clip is framed by
  where its subject is. A **director** cuts to footage wherever the presenter would stay alone on camera
  too long; clips must show what is said, look alive and not repeat what is already on screen, and when none does the engine **draws the
  moment** instead (an animated scene, a figure, a list). See [docs/PLAN_FORMAT.md](docs/PLAN_FORMAT.md#third-party-footage-sve-broll).
- **Pieces** — video shots (speed ramps, freeze frames, zoom punch, push-in/pull-out, shake, flash),
  **polaroid** shots (last frame of a shot dropped in as an instant photo with a shutter sound),
  **collage** shots (frames of several shots popping in on the beat), **montage** shots (many photos in one shot: `silhouette`,
  `burst`, `depth`, `tunnel`, `wheel`), and groups of shots.
- **Transitions** — cut, fade, fade_black, flash, zoom, whip, slide_up, slide_left, circle, pixel,
  blur, radial, curtain (each with its own sound effect where it makes sense), and six drawn ones that connect a
  picture with the next, graphics included: a circle that opens from the subject, facets, into and out of a screen,
  after a dot, a slide with weight.
- **Text** — word-by-word auto subtitles with the active word highlighted; styled text cards
  (hook, label, card, counter, price, cta, simple) that pop in or are typed letter by letter with a
  soft keystroke sound; a card can have a hand-written-style description typed below its title;
  color emoji inside any text.
- **Audio** — denoise, high-pass, voice EQ, compression, extra gain for non-speech (ASMR) moments,
  an optional ASMR mode, music ducking under the voice (or under the ASMR sounds), sound effects
  (whoosh, pop, flash, keystroke, shutter — synthesized if you don't provide your own) and
  mastering that targets −14 LUFS integrated / −1 dBTP (EBU R128 measurement, capped gain +
  oversampled true-peak limiter, true peak re-verified after AAC; a warning in `summary.json` if it
  cannot get there); `sve check` verifies the result with the same measurement.
- **Voice** — for recordings of someone talking, the whole recording is cleaned once (RNNoise) so cuts
  have no seams, and the breaths and mouth noise between sentences are lowered without touching words
  (`audio.clean_voice`, `audio.breaths`; on in `explainer`).
- **Music that follows the voice — or composed for the video** — `music.relative_to_voice` keeps the
  music a fixed distance under the measured voice (7 dB while it speaks, 2 dB in pauses) instead of
  a fixed level. With `music.file: compose` the engine writes and synthesizes an **original
  instrumental track** for the video (no samples): a hit on the first frame, suspense at the conflict,
  the chorus at the question, a softer close — and a proof of origin (preset, seed, tempo, sections,
  hashes) so the same track can be regenerated. `sve music --compose` makes a standalone one, shaped by
  a script's arc headings (`--script`) or by a list of sections (`--sections`) if given.
- **Color** — iPhone HLG HDR → SDR (BT.709) via a generated 3D LUT, automatic levels, white
  balance and brightness matching across shots, optional creative `.cube` LUT and vignette. Photos in a montage keep their own colors
  (Display P3 → sRGB).
- **Export** — 1080×1920 H.264 High / yuv420p / BT.709 + AAC 48 kHz, CRF 17 with a 20 Mbps cap,
  `+faststart`; platform profiles; `.srt` subtitles; a cover image; `plan_used.json`,
  `config_used.json` and `summary.json` next to every version. Unchanged shots are cached and not
  re-encoded.
- **Versions** — every render goes to a new folder (`v1`, `v2`…); variants keep the number of the
  latest version (`v3SinMusica` / `v3NoMusic`, `v3Borrador` / `v3Draft`, `v3Youtube`…).
- **Pauses in speech** — `sve plan` shortens long pauses inside every shot with voice (breaths
  are kept) and joins them with a near-invisible 0.12 s crossfade.
- **Recipes** — layered YAML defaults per video type (unboxing, tutorial, review, vlog,
  before/after, storytime, haul, explainer, slideshow, photo edit, talk) that a project can override.
- **Cheap project overview** — `sve report` prints one screen (or JSON) with everything an editor
  or an AI agent needs to know about a project.
- **Product recognition (optional)** — a local CLIP model finds the products shown in the footage
  (`sve products`), picks windows from a text description (`search.text`) and proposes one shot
  per product in unboxing plans. With `vision.naming: decider` a local language model looks at the
  best frame and picks the product's name among the model's candidates (measured on a labeled video:
  exact names 3 → 10 of 16).

## Requirements

- **Python ≥ 3.11**
- **FFmpeg 7 or newer** (with `ffprobe`) on the `PATH` — the engine passes filter graphs with the
  `-/filter_complex <file>` syntax introduced in FFmpeg 7. On macOS: `brew install ffmpeg`; on
  Debian 13 / Ubuntu 25.04 or newer: `apt install ffmpeg`. FFmpeg 7.0 – 8.0 can deadlock when a
  shot's source is decoded with many threads, so on those versions shots decode with 2 threads
  (8.1 and newer use FFmpeg's default); `SVE_DECODER_THREADS=N` sets the count (`auto` = FFmpeg's
  default).
- **Fonts** are looked up by file name (no extension): on macOS in `~/Library/Fonts`,
  `/Library/Fonts`, `/System/Library/Fonts/Supplemental` and `/System/Library/Fonts`; on Linux in
  `~/.local/share/fonts`, `~/.fonts`, `/usr/local/share/fonts` and `/usr/share/fonts`; on Windows in
  `%WINDIR%\Fonts` and `%LOCALAPPDATA%\Microsoft\Windows\Fonts` (sub-folders included, names
  case-insensitive). The default styles use [Inter / Inter Display](https://rsms.me/inter/) (macOS: install
  the `.otf`/`.ttf` files; Debian/Ubuntu: `fonts-inter`) and *Bradley Hand Bold* (ships with macOS).
  A missing font falls back to an installed bold sans-serif (Arial Black, Inter, Segoe UI, DejaVu
  Sans, Noto Sans, Liberation Sans).
- **Color emoji** are drawn with *Apple Color Emoji* on macOS, *Noto Color Emoji* on Linux
  (`fonts-noto-color-emoji`) and *Segoe UI Emoji* on Windows; without an emoji font, or when Pillow
  cannot draw it in color, they are left out.
- **Optional:** [Rubber Band](https://breakfastquay.com/rubberband/) (`rubberband` on the `PATH`;
  `brew install rubberband` / `apt install rubberband-cli`; on Windows the command-line build from
  the Rubber Band site, added to the `PATH`) for AutoMix tempo matching; FFmpeg `atempo` is used
  without it.
- **Optional:** Chrome, Chromium or Edge, for the scenes drawn by a browser. It is found by itself; `SVE_CHROME=/path/to/it` names another one.
  Nothing fails without it.
- **Optional, for photo reels:** [Blender](https://www.blender.org) for the 3D shots (found on the `PATH` or in `/Applications`;
  `SVE_BLENDER=/path/to/it` names another one), the `[apple]` extra for cut-out subjects (macOS 14 or newer) and the `[heic]` extra
  to read the photos of an iPhone. `sve doctor` tells which are ready.
- **Hardware acceleration** (analysis proxies and drafts only; the final export always uses
  libx264): VideoToolbox on macOS, NVENC, VAAPI or Quick Sync on Linux and NVENC or Quick Sync on
  Windows, picked automatically after a one-frame test encode, with fallback to software.
  `SVE_HWACCEL=0` forces software; `SVE_HWACCEL=nvenc|vaapi|qsv|videotoolbox` picks one
  (`SVE_VAAPI_DEVICE` sets the VAAPI device). Only VideoToolbox decodes final-quality shots.
  NVENC, VAAPI and Quick Sync are tested with mocked FFmpeg output only (no GPU in CI).
- **Linux:** CI runs the whole suite on Debian 13 (FFmpeg 7.1), and the [Docker image](#docker)
  ships everything above. OpenCV needs `libgl1` and `libglib2.0-0`.
- **Windows 10 / 11:** install Python 3.11+ and FFmpeg 7 or newer (`winget install --id Gyan.FFmpeg
  -e`, `choco install ffmpeg` or `scoop install ffmpeg`; open a new terminal and check
  `ffmpeg -version`), then `pip install -e .` as below. Caches go to
  `%LOCALAPPDATA%\social_video_editor` (`XDG_CACHE_HOME` wins when set). CI runs the whole suite on
  `windows-latest` (FFmpeg 8.1, no GPU, Rubber Band not installed).
- **Speed:** video and photo shots render in parallel (`render.jobs`, default `auto` = half the
  CPUs, 1–3: 17 % faster than one at a time in the benchmark; `SVE_JOBS=1` renders one at a time),
  and numba's compiled librosa code is cached in the user cache folder (`NUMBA_CACHE_DIR`): the first song analysis of a new process took 13 s
  without it and ~3 s with it (measured on 4 cores). Sources are analyzed side by side too
  (`analysis.jobs`, default `auto` = `render.jobs`): the wavs are extracted first and Whisper
  transcribes them one at a time while the proxies and the picture analysis run (−30 % on 4 clips).
  `transcription.engine`: `faster-whisper` (default), `mlx` (Apple GPU, the `[apple]` extra; opt-in —
  measured not faster enough and less accurate on real speech) or `auto`. `python scripts/bench.py`
  measures render speed on synthetic 4K footage; `--scenario analyze | explainer75` measures the
  analysis of several clips / an explainer render.

## Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .              # the engine and the `sve` command
pip install -e ".[music]"     # + yt-dlp, for `sve music`
pip install -e ".[vision]"    # + sentence-transformers: local CLIP product recognition (optional)
pip install -e ".[graphics]"  # + skia-python: animated graphics (optional)
pip install -e ".[decider]"   # + transformers/torch: the local decider's small classifier (optional)
pip install -e ".[enhance]"   # + Real-ESRGAN (spandrel, torch): enlarge small photos (optional)
pip install -e ".[apple]"     # + Apple Vision cut-outs and mlx transcription, macOS only (optional)
pip install -e ".[heic]"      # + pillow-heif: HEIC photos (optional)
pip install -e ".[dev]"       # + pytest and ruff
```

The same CLI is available as `sve`, `social-video-editor` and `python -m social_video_editor`.

## Quick start

The **workspace** is the folder given by `$SVE_WORKSPACE` (or the current folder):

```
workspace/
├── projects/            one folder per video (created by `sve new`)
│   └── my_video/
│       ├── project.yaml     name, recipe, sources (in story order), settings
│       ├── plan.json        the editable edit plan (`sve plan`)
│       ├── cache/           probes, analyses, proxies, rendered shots, contact sheets
│       ├── v1/  v2/ …       one folder per render: video, .srt, cover, plan_used.json, summary.json…
│       └── v2SinMusica/ …   variants of the latest version
├── music/               tracks (the first one is used unless a project picks another)
├── recipes/             your own recipes (override the packaged ones with the same name)
└── sfx/                 optional sound effects (whoosh.wav, pop.wav…); generated when missing
```

Spanish names written by earlier versions are accepted too: `proyectos/`, `musica/`, `recetas/`,
`proyecto.yaml` (and Spanish keys inside the files — see [docs/LEGACY_KEYS.md](docs/LEGACY_KEYS.md)).

```bash
export SVE_WORKSPACE=~/videos
sve new my_video --recipe unboxing --sources ~/clips/a.mov ~/clips/b.mov
sve build my_video            # analyze + contact sheets + plan (if missing) + render v1
sve report my_video           # one-screen overview
# edit projects/my_video/plan.json (or project.yaml settings), then:
sve render my_video           # → v2
sve render my_video --no-music   # → v2SinMusica (same beat-aligned cuts, no song)
```

## Commands

| Command | Spanish alias | What it does |
|---|---|---|
| `sve new <name> --recipe R --sources F [F…]` | `nuevo` (`--receta`, `--fuentes`) | Create `projects/<name>/project.yaml` (recipe defaults to `base`). |
| `sve analyze <project> [--force]` | `analizar` (`--forzar`) | Probe every source, make proxies/16 kHz wav, analyze image, scenes, audio and speech (cached). |
| `sve thumbs <project> [--source N --start S --end S --every S]` | `vistazo` (`--fuente --desde --hasta --cada`) | Contact sheets (frames with time, motion and loudness bars) + transcript in `cache/thumbs/`. |
| `sve thumbs --video FILE [--at 1,2.5,4 \| --every 2 [--start S] [--end S]] [--out DIR]` | `vistazo` (`--en`, `--cada`, `--desde`, `--hasta`, `--salida`) | No project needed: the frames of any video, vertical or landscape, at those seconds, each with its second written on it → sheets in `<workspace>/cache/thumbs/` (or `--out`). Without `--at` / `--every`, about 24 frames over the whole video; at most 90. Frames are taken by their time, so a variable frame rate is fine. A second past the end of the picture is an error that says how long it lasts. |
| `sve plan <project> [--force]` | `planear` | Propose `plan.json` (an existing one is kept as `plan_previous.json` with `--force`). |
| `sve render <project> [--draft] [--profile P] [--no-music]` | `--borrador`, `--perfil`, `--sin-musica` | Render a new version folder (or a variant). Profiles: `tiktok`, `reels`, `shorts`, `youtube`, `landscape` (`horizontal`, 1920×1080), `square` (`cuadrado`). `--draft` = half resolution, fast encode. `--short NAME` / `--shorts` (`--corto`, `--cortos`): a short of the script (or all of them), each a vertical video in its own folder. |
| `sve enhance <project> [--force]` | `mejorar` (`--forzar`) | Photo sources: enlarge small photos (Real-ESRGAN when installed, else Lanczos) and reduce very large ones into `cache/photos/`; the originals are never modified. |
| `sve build <project> [render flags]` | `montar` | Analysis + contact sheets + plan if missing + render. |
| `sve view <project>` | `ver` | Plan and timeline, shot by shot, with the same beat alignment as the render (runs the analysis if it is missing). |
| `sve report <project> [--json] [--full]` | `informe` (`--completo`) | One compact screen (≲50 lines) or JSON. First `TO DO`: what the engine could not settle on its own (decisions left by `sve make`, a failed check, b-roll to fetch, unused clips, sentences not recorded…), each with the command or setting that resolves it; then sources, plan/timeline, script, cutaways, music, versions (the latest, a draft included when it is newer), products and check results. Long sections show their first items and `… N more (--full)`; `--full` shows everything, `--json` has everything plus `todo`. Reads only files on disk — instant. |
| `sve recipes` | `recetas` | List the available recipes. |
| `sve music "<artist song or URL>"` | `musica` | Download a track with yt-dlp into `music/` and analyze its tempo, beats and drop. |
| `sve music --compose [--preset P] [--seconds N] [--seed S] [--bpm B] [--out FILE] [--pack NAME] [--project P] [--script FILE \| --sections FILE] [--accents 7.2,24.3]` | `musica` (`--guion`, `--secciones`, `--acentos`) | An original track composed by the engine (no samples) and its proof of origin; in a project, `music.file: compose` composes one that follows the video. `--script`, `--sections` and `--accents` mean the same as in `sve audio`; with no voice to follow, the script's sentences are spread over the track by their length (`--seconds`, else the time it takes to read them; with `--sections`, up to the last end), so once the voice is recorded use `sve audio … --script` for the real times. |
| `sve products <project>` | `productos` | Recognize the products shown in the sources with the local CLIP model (optional `[vision]` extra; downloaded on first use) and print them; writes `cache/products.json`. See [Product recognition](#product-recognition-optional). |
| `sve check <project> [--version vN] [--platform P] [--out DIR]` | `verificar` | Checks a rendered version and writes `vN/check.json` plus short audio excerpts in `listen/` (`escuchar/`). Without `--version` it checks the most recently rendered one, draft or variant included (failed renders are skipped), and says which. |
| `sve check --video X.mp4 [--summary F] [--texts F] [--score F] [--stems DIR] [--platform tiktok\|reels\|shorts\|youtube] [--out DIR]` | `--resumen`, `--textos`, `--partitura`, `--pistas`, `--plataforma` | The same checks on any finished video, without a project: loudness, harshness, black / frozen frames, safe zone, cuts against the beat, length limits. The video is only read; the report goes to `X_check/`. What cannot be checked is said. Formats: [PLAN_FORMAT.md](docs/PLAN_FORMAT.md). |
| `sve graphic [<project>] --proof \| --shot N \| --cue '…' [--pack NAME] [--video] [--out DIR]` | `grafico` (`--prueba`, `--toma`, `--marca`, `--paquete`, `--salida`) | Previews animated graphics without rendering the video: every template on one sheet (`--proof`), graphic shot N of the plan, or one written as a cue. |
| `sve broll <project> [--dry-run] [--force]` | `tomas` (`--simular`, `--forzar`) | Fetches a clip for every `broll` cutaway of the plan from the allowed sources into `footage/`, records where it comes from (`footage/credits.json`) and adds the credit caption. `--dry-run` only lists the candidates. Keys: `PEXELS_API_KEY`, `PIXABAY_API_KEY` (environment variables). |
| `sve broll <project> --clean [--yes]` (or `--unused`) | `tomas` (`--limpiar`, `--sin-usar`, `--si`) | Lists the clips in `footage/` that the project does not use any more (turned down, replaced with `--force`) and the search cache, with their size; `--yes` deletes them (the clip, its record and its cached frame). Only files recorded as unused (`"used": false` in `credits.json`), really inside `footage/` and still the file that was downloaded (its `sha256`) go; a clip that a plan, `project.yaml`, a script or a rendered version (`vN/plan_used.json`) names, links, changed files and files without a record (your own) are never touched. Other projects are not looked at. `sve report` says when there are some. |
| `sve broll --query "…" [--source pexels] [--count 12] [--vertical \| --landscape] [--out DIR]` | `tomas` (`--consulta`, `--fuente`, `--cuantas`, `--horizontal`, `--salida`) | Without a project: searches the stock sources and makes one sheet with the still, id, length, size, author and license of each clip. |
| `sve broll --query "…" --pick pexels:123,pixabay:45` | `tomas` (`--elegir`) | Downloads those, framed around their subject (9:16 or 16:9) when a shape was asked for, with `credits.json` (the record) and `credits.txt` (for the video's description). |
| `sve make <project> [--final] [--force] [--short NAME \| --shorts]` | `hacer` (`--forzar`, `--corto`, `--cortos`) | The whole video with one command, for every recipe: plan if missing, footage (fetched or drawn), render (draft unless `--final`), review, the engine's own fixes — a ladder of remedies: another clip, another drawing, texts moved into the safe zone, faces framed again, the music lowered… (re-rendered, ≤ 3 renders, one version folder left) — and the decisions left for you (`review.json`). `--short` / `--shorts` also render the plan's shorts. |
| `sve transcribe <audio\|video> [--model M] [--language L] [--out FILE] [--srt] [--context TEXT] [--replace HEARD=WRITTEN]… [--vad-pad-ms MS]` | `transcribir` (`--modelo`, `--idioma`, `--salida`, `--contexto`, `--reemplazar`, `--margen-voz-ms`) | No project needed: transcribes any audio or video file FFmpeg reads (voice notes, WAV at any rate, videos) and writes `<stem>_words.json` (`[{word, start, end, prob}]`) next to it, or `--out`; `--srt` also writes `<stem>.srt` (phrases of up to 8 words, or up to the end of a sentence). Model and language default to the base recipe's `transcription` (small, the recipe's language). A model that is not downloaded is announced with its size; a run that fails or takes too long (`SVE_TRANSCRIBE_TIMEOUT` seconds overrides the limit; all attempts share a total limit) is retried once with the closest model already downloaded. `--context`, `--replace` (repeatable, added to the recipe's) and `--vad-pad-ms` set `transcription.context` / `replace` / `vad_pad_ms` for this run. |
| `sve audio <video> --voice FILE [--offset S] [--music compose\|FILE\|none] [--preset P] [--bpm N] [--seed S] [--script FILE \| --sections FILE] [--accents 7.2,24.3] [--sfx FILE] [--voice-presence] [--loudness L] [--music-under-voice-db DB] [--music-under-pause-db DB] [--music-intro-db DB] [--recipe NAME] [--out FILE] [--context TEXT] [--replace HEARD=WRITTEN]… [--vad-pad-ms MS]` | `audio` (`--voz`, `--desfase`, `--musica` (values `componer`, `ninguna`), `--estilo`, `--semilla`, `--guion`, `--secciones`, `--acentos`, `--efectos`, `--voz-presencia`, `--volumen`, `--musica-bajo-voz`, `--musica-bajo-pausa`, `--musica-intro`, `--receta`, `--salida`) | No project needed: the whole audio of a finished video from a voice recording. The voice is cleaned (RNNoise; FFmpeg's FFT denoiser offline), given presence with `--voice-presence` (or `audio.voice_presence`), transcribed (the recipe's `transcription`; `--context`, `--replace` and `--vad-pad-ms` as in `sve transcribe`), its pauses lowered 12 dB away from the words, and placed `--offset` seconds into the video. `--music compose` composes a track for it: sections from `--sections` (JSON `[{"kind", "start", "end"}]`, kinds intro, verse, chorus, break, silence, outro; gaps are silence), from `--script` (its arc headings and the script sentences found in the voice) or from the transcribed sentences alone; `--accents` adds a soft hit at those seconds; the track and its proof of origin go next to the output (`<out>_music.flac`, `.origin.json`). An audio file is used as it is (looped if short); without `--music` (or `none`), voice only; only the words `compose` and `none` are special, any other text is a file. The music level follows the voice (`music.under_voice_db` 10, `under_pause_db` 4, `intro_db` 4; `--music-under-voice-db`, `--music-under-pause-db`, `--music-intro-db` set them for one run, 0–40). The settings (transcription, audio, music, sfx, `audio.voice_presence`) come from the base recipe, or `--recipe NAME`. `--bpm` 40–220, `--loudness` −30…−5. `--sfx`: JSON `[["whoosh", 1.2, -11], …]` (whoosh, pop, flash, keystroke, shutter; gain optional, default `sfx.volume_db`). Everything is mixed with no level changes under the video's picture (copied as it is; its own sound is replaced) and mastered to `--loudness` (default `audio.loudness`, −14) / `audio.true_peak`. Writes `<video stem>_audio.mp4` (or `--out`), the pre-master stems in `<out>_stems/` (`original.wav` = the voice, `music.wav`, `sfx.wav`) and `<out>.summary.json`, shaped like a render's `summary.json` (`video`, `duration_sec`, `resolution`, `music`, `music_composed`, `audio`, `music_levels`, `stems`); temporary files go to `<workspace>/cache/audio/`. A video without a picture, a missing voice or one without an audio track, invalid JSON or an unknown preset are user errors that say what to fix. |
| `sve doctor` | — | Checks FFmpeg (version, filters, encoders), fonts, optional parts (graphics, vision, enhance, music), the b-roll sources and the workspace; exits 1 when something required is missing. |

`sve report` is the cheapest way to understand a project. Example (synthetic project):

```
PROJECT demo · recipe unboxing · language es
TO DO 2 · what the engine could not settle on its own → what does it
  ⚠ check v2: 1 errors (CHECK below) → sve make <project> fixes what it can; the rest stays in its decisions
  ⚠ 1 products of low confidence (marked ?) → look: sve thumbs <project> --source S --start A --end B
SOURCES 2 · 08:14.50 total
  0 clip_a.mov 08:02.00 HDR | 1 clip_b.mov 00:12.50 mute
PLAN 5 shots · ~8.5 s before beat alignment · 1 group · 3 texts (hook 1, card 1, cta 1)
  0 hook s1 4.3-6.5 2.2s +zoom_punch | 1 opening s0 9.9-12.3 2.5s /flash | 2 s0 ?100-130 x2 0.7s
  3 polaroid<2 1.2s | 4 collage<0,1,2 2.4s /zoom
  first text: Was it worth it? 👀
MUSIC Some Song.mp3 · start_at auto (rendered from 18.73 s) · 120.0 BPM · tempo_factor 1.5
VERSIONS v1 v2 v2SinMusica v10_failed · latest v2
  v2           demo.mp4 · 21.4 s · 5 shots · -14.05 LUFS · +srt · check.json · listen/ 1 files
  v2SinMusica  demo_sin_musica.mp4 · 21.4 s · 5 shots · -14.05 LUFS · +srt
PRODUCTS 2 segments (test-model, es) · ⚠ 1 low confidence (<0.5, marked ?)
  earrings s0 12.0-15.5 c0.71 | necklace s0 30.0-33.0 c0.31?
CHECK v2: FAILED · 1 errors · 2 warnings · listen: 1 files
  lufs=-14.05 | shots=5
  error: text 2 covers the product
  ...
```

Shot tokens read `index role source start-end [xspeed] duration [/transition] [+effects]`;
`?a-b` is a `search` window resolved at render time; `polaroid<k` / `collage<i,j` name the shots
they are drawn from.

## Recipes

Defaults live in [`recipes/base.yaml`](src/social_video_editor/recipes/base.yaml) (every key is
commented). Each recipe only overrides what it changes; a project overrides the recipe in
`project.yaml → settings` (deep merge: `base → recipe → settings`).

| Recipe | Formula |
|---|---|
| `base` | Generic defaults: 30 s target, teaser hook, 0.8–3.2 s shots. |
| `unboxing` | Hook with the result → opening with ASMR sounds → reveal with zoom → reaction / price → loop ending. |
| `haul` | Calm "aesthetic" unboxing: package opening → every product at real speed with plain cuts, one title at the start and a soft call to action at the end, steady music over the ASMR sounds. |
| `tutorial` | Final result first → short numbered steps (waiting sped up) → result again; progress bar. |
| `review` | Verdict or question → the good → the bad → verdict + question to the audience. |
| `vlog` | Most striking moment → fast chronological sequence on the beat → emotional/funny ending. |
| `before_after` | The "after" in 1 s → "before" → sped-up process → reveal with flash/zoom. |
| `storytime` | Strongest line first → story without silences, big subtitles, almost no effects. |
| `explainer` | A presenter talking to the camera from a script (`script.md`): the best take of every sentence in script order, long pauses shortened, punch-ins at the jump cuts, and the script's cues (graphics, photos) shown over the voice. Subtitles from the script's own words. |
| `talk` | Meeting, class or screen recording (landscape, long-form): the whole recording in order, only long pauses shortened, joined with a 0.12 s crossfade; neutral look and sound, no music, no texts. |
| `slideshow` | Photo slideshow (landscape): every photo in chronological order, gentle Ken Burns, soft crossfades, warm look, gentle exposure fix, a playlist blended back to back. |
| `edit` | Photos and clips cut to one song (up to a minute): cut-out subjects, as on a poster, while behind them each photo arrives out of focus and becomes a large print; the title's words when they are sung, the song's drop as an explosion of 3D photo flights, and a big wheel made of the album. |

Put `recipes/<name>.yaml` in your workspace to add a recipe or replace a packaged one. The first
line comment is shown by `sve recipes`.

How a configuration is resolved (`YamlRecipeRepository.load`): every file name is looked up first
in `<workspace>/recipes/` (or legacy `recetas/`), then among the packaged recipes, and the **first
file found is used whole — files with the same name are never merged with each other**. Then
`base.yaml` (the first one found) ← `<recipe>.yaml` (the first one found) ← `project.yaml →
settings` are deep-merged in that order. So a workspace `recipes/base.yaml` *replaces* the packaged
base for every recipe, and must therefore be a complete copy of it (a file with only a few keys
would lose every other default).

## The plan (`plan.json`)

Shot times are seconds **inside each source**; text times are seconds of the **final video**
(or relative to a shot). Minimal example:

```json
{
  "shots": [
    {"source": 1, "start": 4.2, "end": 6.4, "role": "hook", "effects": [{"type": "zoom_punch"}]},
    {"source": 0, "start": 9.8, "end": 12.3, "speed": 1.5, "transition": "flash", "beats": 3},
    {"source": 0, "search": {"range": [120, 135], "dur": 1.8, "criterion": "product"}},
    {"type": "polaroid", "from_shot": 2, "beats": 2, "text": "my favorite"},
    {"type": "collage", "from_shots": [0, 1, 2], "beats": 8}
  ],
  "texts": [
    {"text": "Was it worth it? 👀", "shot": 0, "style": "hook"},
    {"text": "Earrings", "description": "pastel colors ✨", "shot": 2, "style": "card"},
    {"text": "Which one is your favorite? 💬", "start": 9.0, "end": 12.0, "style": "cta"}
  ]
}
```

Full reference: [docs/PLAN_FORMAT.md](docs/PLAN_FORMAT.md).

## Product recognition (optional)

A local **CLIP** model (through `sentence-transformers`, CPU by default, nothing leaves your
machine) can recognize the products shown in the footage. It is an **optional extra**:

```bash
pip install -e ".[vision]"
```

The first use downloads the models once (**≈1.2 GB**, to the Hugging Face cache); frame
embeddings are cached per source in `cache/<id>_clip.npy`. Without the extra the engine works as
before. What uses it:

- **`sve products <project>`** — always uses the model (and downloads it if needed): prints a table
  of the product segments (source, start–end, best window, proposed name, confidence, score) and
  writes `cache/products.json`, which `sve report` summarizes. Names come from a packaged list of
  ~80 small products in the project language (`vision.vocabulary` sets your own list).
- **`search.text`** in a shot — `{"source": 0, "search": {"text": "phone case", "range": [40, 60]}}`
  picks the window that best matches the description. It uses the model **whenever it is
  available**; otherwise it falls back to the `product` heuristic with a warning.
- **Unboxing plans** — the `unboxing` recipe sets `vision.product_plan: true`: with the model
  available, `sve plan` proposes one shot per detected product (a card with its proposed name and
  an `n/N` counter; the most confident `vision.stars` products get a fast → slow ramp and a
  polaroid; a collage at the end). Without the model, the regular plan is made. The `haul` recipe
  uses the same plan without cards, counters, ramps, effects or collage (`vision.cards`,
  `counters`, `collage`, `product_effect`, `stars: 0`), plus `hook.text_duration` and `cta.text`.
- **CLIP product criterion (opt-in)** — with `vision.product_search: true`, a `search` with
  `criterion: product` scores frames with the model instead of the sharpness/color heuristic.
  It is off by default because it changes the windows of existing plans.

"Available" follows `vision.enabled`: `auto` (default) = used when installed **and** already
downloaded; `true` = may download it; `false` = never (except `sve products`). All keys:
[docs/PLAN_FORMAT.md](docs/PLAN_FORMAT.md#vision).

## Local decider (optional)

The engine's language and picture judgments (which words become notes, a card's title, a bar's
name, what a scene shows, which drawing fits a sentence, whether a stock clip shows what is said)
are made by hand rules. With `decider.enabled: auto` (on in the `explainer` recipe) the questions the
rules are **unsure of** are answered by **local** models, nothing paid per use:

1. a small zero-shot classifier (`MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7`, MIT,
   ≈560 MB; `pip install -e ".[decider]"`) — wired in but not used by the measured routes today, then
2. a local language model through [Ollama](https://ollama.com) (`qwen3.5:9b`, Apache-2.0; it can also look
   at a frame): `brew install ollama && brew services start ollama && ollama pull qwen3.5:9b`. After the
   pull the server does not have to be kept running (`brew services stop ollama`): the engine starts it
   when a step needs it and stops it when the command ends (`decider.llm_start`); a server that was
   already running is left as it was.

A model's answer replaces the rules' only when it is one of the options and at least as sure; when a model
is missing, fails or is unsure, the rules' answer stands, so the video is never worse than without them.
Answers are cached per project, one model is in memory at a time, and `sve doctor` says what is ready.
Details: [docs/PLAN_FORMAT.md](docs/PLAN_FORMAT.md#local-decider-optional).

## Photo reels cut to a song

The `edit` recipe makes a vertical video of up to a minute from a folder of photos, a few clips and one song:

```yaml
# projects/trip/project.yaml
name: trip
recipe: edit
sources: [/path/to/photos, /path/to/clips/sea.mov]
settings:
  music: {file: music/song.mp3}
  edit:
    favorites:                                  # optional: photos that must have a moment of their own
      - {photo: statue.heic, as: silhouette}    # cut out, in front of the other photos
      - {photo: everyone.heic, at: end}         # the last one
```

```bash
sve doctor            # are cut-outs, Blender and HEIC photos ready?
sve plan trip         # listens to the song, looks at the photos and writes plan.json
sve view trip         # the plan, shot by shot
sve render trip       # 1080×1920, cut on the beat
```

1. **The song sets the structure.** The part around its drop is taken in whole bars and never starts in the middle of a sung line:
   day before it goes quiet, sunset while it is quiet, night from the drop on.
2. **Each photo goes where its light belongs**, by its hour or else its brightness. Cities are named from the GPS of the photos with the
   atlas of the package: the sign says where the subject, or the photo that fills the frame, was taken.
3. **The title's words are seen when they are heard.** The song is transcribed once on your machine, and the photos behind a word go with it.
4. **Subjects stay in charge.** Cut-outs are sharp, rise from the bottom edge, and the big words pass behind them.

The plan is a proposal: change `subject` or `photos` of any shot in `plan.json` and render again. Only what changed is drawn, and 3D flights
that did not change are not made twice. Without Apple Vision there are no cut-outs, and without Blender no 3D; the rest works everywhere. All keys:
[docs/PLAN_FORMAT.md](docs/PLAN_FORMAT.md#edits-cut-to-a-song-the-edit-recipe).

## Photo slideshows (landscape)

Still photos are sources too: a source may be a photo or a **folder** (scanned recursively; every
photo becomes a source, ordered by capture time from EXIF). The `slideshow` recipe turns them into
a long 16:9 video: one shot per photo with a gentle Ken Burns motion and soft crossfades, photo
durations spread over the music with the changes on the beat, and a playlist mixed back to back
(AutoMix, beat-matched when the tempos are close).

```yaml
# projects/holidays/project.yaml
name: holidays
recipe: slideshow
sources:
  - /path/to/photo/folder         # every photo inside it (subfolders too)
settings:
  music:
    playlist: [slideshow_songs]   # tracks and/or folders (looked up in the project, then music/)
    automix: {enabled: true}
  photo:
    duration: 4.5                 # seconds per photo (fitted to the music: photo.fit_to_music)
    auto_tone: 0.6                # gentle exposure fix for dark / backlit photos (0 = off)
    skip_duplicates: true         # the same scene shot twice in a row: only the sharper one (default false)
    skip_blurred: true            # clearly blurred photos are left out (default false)
  color: {warmth: 0.25, vignette: 0.15}
```

```bash
sve enhance holidays                       # optional: upscale small photos, reduce huge ones (cached)
sve plan holidays                          # one "photo" shot per photo, chronological
sve thumbs holidays                        # contact sheets of the photos themselves
sve render holidays --profile landscape    # 1920×1080
sve report holidays                        # photo count, playlist (songs, minutes, AutoMix), summary
```

`photo.auto_tone` lifts underexposed photos with a smooth lightness curve and a little local
contrast, and recovers the shadows of backlit ones locally (subjects in front of a bright window or
sky get brighter, the window or sky does not); blacks and whites stay put, colors keep their hue,
and well-exposed photos are left untouched. `photo.skip_duplicates` / `photo.skip_blurred` (off by
default) leave out repeated shots of one scene (the sharpest is kept) and blurred photos; the plan and
`sve report` say which and why. Photo segments are cached at `render.photo_crf` (default 16). Long videos are joined in
chunks (`render.chunk_threshold` / `render.chunk_size`). Full keys: [docs/PLAN_FORMAT.md](docs/PLAN_FORMAT.md).

## Language

The default **content language is Spanish** (`language: es`); English (`en`) is the other
supported value. The code, logs, CLI and file keys are always English. The language affects:

- **Transcription** — Whisper's language (`transcription.language: null` follows `language`).
- **Localized defaults** — any recipe value written as `{es: …, en: …}` takes the value for the
  configured language: the keyword lists that boost the scoring (`selection.keywords` in
  `unboxing`, `tutorial`, `review`) and the Whisper context prompt (`transcription.context` in
  `unboxing`). On-screen texts are never generated in a language: you write them in `plan.json`
  (the recipes ship with `hook.text: null`).
- **Version folders and file names** — variants and output files are named in that language:

  | | `es` (default) | `en` |
  |---|---|---|
  | `--no-music` | `v3SinMusica/…_sin_musica.mp4` | `v3NoMusic/…_no_music.mp4` |
  | `--draft` | `v3Borrador/…_borrador.mp4` | `v3Draft/…_draft.mp4` |
  | `--profile square` | `v3Cuadrado/…_cuadrado.mp4` | `v3Square/…_square.mp4` |
  | cover image | `…_portada.jpg` | `…_cover.jpg` |
  | failed render | `v4_fallida/` | `v4_failed/` |

**To change it**, set `language` in a recipe or in the project's settings:

```yaml
# projects/my_video/project.yaml
name: my_video
recipe: unboxing
sources:
  - path: /path/to/clip.mov
settings:
  language: en              # es | en
  transcription:
    language: es            # optional: transcribe Spanish speech while naming files in English
```

Legacy Spanish project files work the same way: `ajustes: {idioma: en}` in `proyecto.yaml`.
To make English the default for **every** project in a workspace, copy the whole packaged
[`recipes/base.yaml`](src/social_video_editor/recipes/base.yaml) to `<workspace>/recipes/base.yaml`
and change its `language: es` line to `language: en`. Every recipe (packaged or yours) is merged on
top of that base, so all of them inherit English unless the recipe itself or a project's
`settings` sets `language`. (Copying only one recipe, e.g. `recipes/unboxing.yaml` with
`language: en`, changes only the projects that use that recipe; a `base.yaml` with nothing but
`language: en` replaces the packaged base and loses every other default — see
[Recipes](#recipes).) Any other value is rejected (`Unknown language`).

## Testing

```bash
python -m pytest -q                       # everything (integration tests need FFmpeg)
python -m pytest -q -m "not integration"  # fast unit tests only
ruff check .                              # lint (rules in pyproject.toml)
```

Integration tests generate synthetic media in a temporary folder; nothing is written outside it.

## Architecture

Hexagonal (ports and adapters): a pure `domain/`, `ports/` (Protocols), `adapters/` (FFmpeg,
OpenCV, librosa, Whisper, Pillow, skia, Chrome, Blender, Apple Vision, files, yt-dlp), `application/` use cases, and `container.py`
wiring them together. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The research behind the
defaults is summarized in [docs/RESEARCH.md](docs/RESEARCH.md).

## Design decisions

- **Hexagonal core, heavy tools at the edges.** FFmpeg, OpenCV, librosa, Whisper, Pillow and CLIP
  each sit behind a `typing.Protocol` port and are wired in one place (`container.py`). The domain
  (timeline, beat math, shot selection, text layout, AutoMix planning, photo timing, render checks)
  is pure Python, so it is unit-tested without media and an adapter can be swapped without touching
  a use case. Optional extras (CLIP, Real-ESRGAN/torch) are imported lazily, and Whisper runs in a
  subprocess because its PyAV libraries clash with OpenCV's in one process.
- **The video is a Composite of shots.** A `Sequence` holds video shots, still photos, groups and
  *drawn* shots (polaroid, collage) built from other shots' frames. `render_order()` renders
  dependencies first and rejects missing or circular references before anything is encoded;
  rendering is a visitor (`visit_video / visit_polaroid / visit_collage / visit_photo`), so a new
  shot type is a subclass plus one visitor method. Leaves wrap the plan's dicts without copying,
  so beat alignment writes straight into the plan that is saved as `plan_used.json`.
- **One cached segment per shot.** Each shot is encoded on its own, keyed by a hash of everything
  that changes its pixels or sound (shot keys, source identity, output size, relevant config,
  draft flag, segment version). Editing one shot in `plan.json` re-encodes only that shot; the
  final pass joins segments, transitions, the text layer, music and sound effects. Source ids
  include a hash of path, size and mtime, so a replaced file is never served from a stale cache.
- **Chunked compose for long renders.** A slideshow can have hundreds of crossfades, too many for
  one filter graph. Long timelines are joined in chunks; each chunk ends where the transition into
  the next one begins, and the next chunk starts with that same transition, so the chunks meet on
  plain cuts and the final pass reads them sequentially through the concat demuxer. Segment audio
  is trimmed to exactly its picture length so A/V never drifts over many transitions.
- **Beats decide the cuts.** Music analysis fits a regular beat grid to the detected onsets
  (disambiguating half / double tempo) and finds the drop. Cuts either snap to the nearest beat or
  half beat, or — when any shot asks for `"beats": N` — every cut lands exactly on a beat, with the
  middle of each transition on it. Texts can be anchored to shots, so they follow the re-timed cuts.
- **AutoMix as a plan, then a render.** For playlists, `domain/automix.py` decides (without audio
  I/O, from each song's beat grid and level envelope) its in-point, out-point, loudness gain and
  transition: a time-stretched beat-matched blend when tempos are close (also at ×2 / ×½), else a
  short crossfade, both with a bass swap. A beat-matched blend enters on the first strong downbeat
  and leaves at the end of an 8-bar phrase before the outro gets quiet. A short crossfade cannot
  hide a quiet stretch, so it leaves at the last loud phrase end before the outgoing song's energy
  drops and enters on the incoming song's first loud downbeat (quiet intros are skipped). The
  FFmpeg/numpy adapter measures the songs and renders that plan; the one thing it adds is a make-up
  gain on short crossfades that follows the rendered overlap's loudness (BS.1770, in the 1 s
  windows `sve check` uses), so a splice does not dip below the songs around it. Photo durations are
  then fitted to the mix so every photo change is on a beat, song boundaries are photo changes and
  the video ends with the music.
- **Orientation comes from the output size.** Portrait uses the TikTok / Reels safe zone (caption
  area at the bottom, button rail on the right); landscape uses title-safe margins on every side.
  Text sizes scale with the short side, polaroids and collage grids are laid out per orientation,
  and the summary records every drawn text box so `sve check` can flag boxes outside the zone.
  Text is drawn once per visual state as still PNGs (an ffconcat list), not frame by frame.
- **Privacy-first split between engine and workspace.** This repository contains only code,
  recipes and docs. Footage, photos, music and renders live in a separate workspace
  (`$SVE_WORKSPACE`), originals are never modified, `.gitignore` refuses media files (the synthetic
  demo GIFs are the only exception), the vision model runs locally, and generated assets such as
  LUTs go to the user cache, never into the package.
- **Tests on synthetic media only.** Unit tests cover the pure domain; integration tests generate
  their own media with FFmpeg `lavfi` sources, numpy click tracks and Pillow images in a temporary
  workspace, render real files, and assert on what can be measured: durations to the frame,
  loudness after mastering (same BS.1770 measurement as `sve check`), cuts on beats, AutoMix
  splices without dips, safe-zone boxes. Nothing personal is ever needed to run the suite.

## Roadmap

- Subject-aware framing: keep faces and subjects inside the crop for Ken Burns and 16:9 → 9:16 reframing.
- Harmonic (key-aware) song ordering and transitions in AutoMix.
- A lightweight timeline preview to edit `plan.json` visually.
- Publish the package on PyPI.

## Docker

The image runs `sve` on Linux with everything it needs: Python 3.12, FFmpeg 7, Rubber Band,
OpenCV's system libraries, Inter / Inter Display, fallback fonts and Noto Color Emoji.

```bash
docker build -t sve .
docker run --rm sve --help
docker run --rm -v "$PWD/workspace:/workspace" --user "$(id -u):$(id -g)" sve report my_video
```

The mounted folder is the workspace (`projects/`, `music/`, `sfx/`, `recipes/`); downloaded models
and caches go to `/workspace/.cache`, so they survive between runs. The container runs as an
unprivileged user; `--user` keeps the files it writes owned by you. VideoToolbox is macOS-only, so
the container always decodes in software.

## Music and copyright

Tracks you mix into the video are your responsibility. Platforms may mute or limit videos with
copyrighted music; `--no-music` renders the same edit without the song so you can add a sound
from inside the app instead. `music.file: compose` avoids the question: the track is generated by
the engine from a seed, and the proof of origin written next to it (`music_origin.json` in the version
folder) says so.

## License

[MIT](LICENSE)

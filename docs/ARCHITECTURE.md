# Architecture

`social_video_editor` follows a **hexagonal** (ports and adapters) layout. The domain is pure
Python (no FFmpeg, no files); everything that touches the outside world sits behind a port.

```
src/social_video_editor/
├── domain/        pure logic: models, configuration, pieces (Composite), timeline, beat math,
│                  shot selection, transitions/effects catalogs, text layout, color math,
│                  render checks, product detection math (products.py), still photos (photos.py:
│                  capture time, Ken Burns, slideshow plan, auto-tone curve), playlist mixing
│                  (automix.py), photo durations fitted to the music (slideshow_timing.py),
│                  animated graphics (graphics/: specs, theme, scenes, templates, illustrations),
│                  scripts (script.py: sentences and cues; script_align.py: finding each sentence in the
│                  recording; explainer.py: the plan built from them), cutaways (cutaways.py), the
│                  presenter's window (pip.py), the notes proposed around the presenter (support.py) and
│                  third-party footage (footage.py: licenses, brands, ranking, the piece used, credits, limits)
│                  and the director (director.py: footage where the presenter would stay alone too long, and
│                  what the engine draws instead: number, list, scene, title); edits cut to a song (edit.py),
│                  montage shots (montage.py) and how good a cut-out subject is (subjects.py)
├── ports/         typing.Protocol interfaces the application needs
├── adapters/      implementations: ffmpeg/, opencv/, librosa/, whisper/, pillow/, files/, system/, ytdlp/, clip/, upscale/, skia/,
│                  footage/, apple/ (subjects), blender/ (3D montages)
├── application/   use cases: analyze, plan (explainer), render (cutaways), edit, montage, thumbs, view, report, check, products,
│                  music, enhance, graphic, broll, broll_query (clips without a project), broll_unused, footage_use, make, project, transcribe, audio_track (sve audio)
├── container.py   composition root: wires every port to its adapter (build_services)
├── cli.py         argparse front end (`sve …`)
├── recipes/       packaged YAML recipes (base.yaml + one per video type)
├── data/vocabulary/  packaged product names (es/en) for the vision model
└── data/atlas/    packaged countries, regions and cities of the `map` graphic (docs/ATLAS.md)
```

Dependency rule: `domain` imports nothing from the other layers; `application` uses `domain` and
the `Services` bundle of ports (`application/services.py`); `adapters` implement ports and may use
`domain`; only `container.py` and `cli.py` know concrete adapters.

## Ports and adapters

| Port (`ports/__init__.py`) | Adapter | Role |
|---|---|---|
| `SubjectFinder` | `adapters/apple/subjects.py` · `AppleSubjectFinder` | The subject of a photo cut out, on the device (macOS 14+). |
| `MontageRenderer` | `adapters/opencv/montage_renderer.py` · `MontageFrames` | Frames of a montage shot; the 3D styles come from `adapters/blender/films.py`. |
| `MediaProbe` | `adapters/ffmpeg/probe.py` · `FfprobeMediaProbe` | Size (with rotation), fps, duration, audio, HDR/HLG flags. |
| `VideoEncoder` | `adapters/ffmpeg/encoder.py` · `FfmpegEncoder` | Proxies, 16 kHz wav, one segment per shot, raw-frame segments (opaque, or with transparency: `encode_overlay`), final compose (transitions, cutaways laid over the joined picture, text layer, music, sfx; long videos joined in chunks, `render.chunk_*`), loudness mastering, cover; for `sve audio` (`application/audio_track.py`): `lower_breaths` (the pauses of a voice track lowered), `place_audio` (a track at an offset of the video's timeline), `music_under_voice` (the music bed measured against a voice track, `voice_mix.py`) and `mix_audio` (tracks mixed under the picture, copied); AutoMix song features and the rendered playlist mix (`music_features`, `render_automix`, in `automix_render.py`; plan in `domain/automix.py`). Filter strings live in `adapters/ffmpeg/filters.py`; the HLG→SDR LUT in `luts.py`. |
| `VideoAnalyzer` | `adapters/opencv/video_analyzer.py` · `OpenCvVideoAnalyzer` | Per-frame samples (brightness, sharpness, motion, color), scene changes (PySceneDetect), frame reading, the presenter's face (`faces.py`: Haar cascade on OpenCV 4, YuNet on OpenCV 5 with a small model in the user cache), lines of printed text (`text.py`, no model). |
| `AudioAnalyzer` | `adapters/librosa/audio_analyzer.py` · `LibrosaAudioAnalyzer` | Loudness/peaks of a source; tempo, beat grid and drop of a song (math in `domain/music.py`). |
| `Transcriber` | `adapters/whisper/transcriber.py` · `WhisperTranscriber` | Word-level faster-whisper transcription, run in a subprocess (`worker.py`) because OpenCV and PyAV libraries clash in one process. The worker decodes any audio with FFmpeg (`decode.py`, 16 kHz mono through a pipe); `run_worker` gives each run a time limit, announces a model download and retries once with a model already downloaded. |
| `TextRenderer` | `adapters/pillow/text_layer.py` · `PillowTextRenderer` | Draws subtitles and text cards as still PNGs + an ffconcat list; returns keystroke times. Emoji-aware text in `rich_text.py`. |
| `ImageComposer` | `adapters/pillow/composer.py` · `PillowComposer` | Polaroid and collage frames, contact sheets (video frames, or the photos themselves: `photo_sheets`). |
| `PhotoRenderer` | `adapters/ffmpeg/photo_encoder.py` · `FfmpegPhotoEncoder` | Still photos: finding them (folders), and one photo → a segment (EXIF orientation, `photo.auto_tone` exposure fix with local shadow recovery for backlit photos, cover or blurred-background framing, sub-pixel Ken Burns, warmth / vignette, `render.photo_crf`). Tone curve math in `domain/photos.py`. |
| `ImageUpscaler` | `adapters/upscale/realesrgan.py` · `RealEsrganUpscaler` (fallback `lanczos.py` · `LanczosUpscaler`) | `sve enhance`: small photos enlarged ×4 (torch loaded lazily), big ones reduced, into `cache/photos/`. |
| `GraphicRenderer` | `adapters/skia/renderer.py` · `SkiaGraphicRenderer` | Animated graphics (optional `[graphics]` extra, skia imported lazily): the `Stage` with real text measuring, frames / overlay frames / stills of a `Scene`, contact sheets. Draws each distinct state of a scene once. |
| `PackRepository` | `adapters/files/packs.py` · `FilePackRepository` | Packs (`<workspace>/packs/<name>/`): a channel's theme, its Python module of elements, templates and illustrations, and its `brands.yaml` (brands whose official channel may be used for b-roll). |
| `AtlasSource` | `adapters/files/atlas.py` · `PackagedAtlas` | The countries, regions and cities of the `map` graphic (`domain/atlas.py`), read from the package when a map is asked for ([format](ATLAS.md)). |
| `TransitionRenderer` | `adapters/ffmpeg/transition_renderer.py` · `FfmpegTransitionRenderer` | The drawn transitions as short silent clips laid over the change: it reads both pictures as raw NV12, one frame at a time, paints them (`adapters/opencv/transition_painter.py`) and encodes the result. |
| `FootageSource` (one per source, `Services.footage` by name) | `adapters/footage/` · `PexelsSource`, `PixabaySource`, `WikimediaSource`, `OfficialChannelSource` | `sve broll`: search for clips and download one (`ready`, `search`, `download`). Stock libraries read their API key from the environment; the commons returns each file's license; the official source searches inside a listed brand's channel with yt-dlp, filters the download by channel id and fetches only the piece that is used. HTTP with the standard library (`http.py`; errors never show the request URL). |
| `SoundEffects` | `adapters/ffmpeg/sfx.py` · `FfmpegSoundEffects` | Mixes all sound effects into one track; synthesizes missing `sfx/*.wav`. |
| `RecipeRepository` | `adapters/files/recipes.py` · `YamlRecipeRepository` | `base → recipe → settings` merge and language resolution. |
| `ProjectRepository` | `adapters/files/projects.py` · `YamlProjectRepository` | project.yaml, plan.json, the narration script (`read_script`, `translate_cue`), a text file given by the user (`read_text`), version folders, outputs, music lookup (one track, or `music.playlist`: `find_playlist`). |
| `CacheStore` | `adapters/files/cache.py` · `JsonCacheStore` | Per-project JSON cache (media info, analyses, words, music analyses); temporary files and work folders (`file`, `discard`, `folder`, `discard_dir`). |
| `MusicDownloader` | `adapters/ytdlp/downloader.py` · `YtDlpDownloader` | `sve music`. |
| `RenderInspector` | `adapters/ffmpeg/inspector.py` · `FfmpegRenderInspector` | `sve check`: EBU R128 loudness series, decoded audio, black/frozen frames, listening snippets (rules in `domain/check.py`). |
| `VisualDetector` | `adapters/clip/detector.py` · `ClipVisualDetector` | Local CLIP via sentence-transformers (optional `[vision]` extra, imported lazily): frame, picture (crops) and text embeddings in one space; frame embeddings cached in `cache/<id>_clip.npy`. Scoring, segmentation and labeling live in `domain/products.py`. |

Supporting adapter modules: `adapters/files/legacy_es.py` translates Spanish files written by
earlier versions **when they are loaded** (the domain only sees English keys; tables in
[LEGACY_KEYS.md](LEGACY_KEYS.md)); `adapters/files/workspace.py` resolves the workspace
(`$SVE_WORKSPACE` or the current folder); `adapters/files/atomic.py` gives unique temporary names
and atomic publishing for every cached file; `adapters/system/` holds FFmpeg paths, font lookup and
hardware acceleration (`hwaccel.py`).

Hardware acceleration backends: VideoToolbox (macOS), NVENC (`cuda`), VAAPI and Quick Sync (`qsv`);
`auto` tries VideoToolbox on macOS, NVENC → VAAPI → Quick Sync on Linux and NVENC → Quick Sync on
Windows. A backend is used only when FFmpeg lists its hwaccel and encoder **and** a one-frame test
encode works; a hardware command that still fails is retried in software and hardware stays off for
the rest of the process. They decode and encode analysis proxies and draft segments only; final
segments are always libx264, decoded by VideoToolbox when it is available (software elsewhere).
`SVE_HWACCEL` = `auto` (default) / `videotoolbox` / `nvenc` / `vaapi` / `qsv` / `0` (software only);
`SVE_VAAPI_DEVICE` = the VAAPI render node (default `/dev/dri/renderD128`).

## The video as a Composite (`domain/pieces.py`)

```
Sequence (whole video)                     composite
  ├── VideoShot        cut of a source     leaf
  ├── Group "star"                         composite (consecutive shots with the same "group")
  │     ├── VideoShot (fast)
  │     ├── VideoShot (slow, "continuous")
  │     └── PolaroidShot (from_shot = k)   leaf drawn from another shot's last frame
  ├── CollageShot (from_shots = […])       leaf drawn from several shots' frames
  └── PhotoShot        a still photo       leaf (own "duration", Ken Burns "motion")
```

- Every `Piece` answers `duration()`, `children()`, `walk()`, `shots()` and `dependencies()`.
- Leaves (`Shot`) wrap the plan's dict **without copying** it, so beat alignment writes straight
  into the plan. They know how to fit a beat-aligned duration (`fit_to_duration`, `shift_end`),
  which source window they play (`source_window`), which sound effects they trigger
  (`sound_events`) and how to describe themselves (`summary`, `describe`).
- `DrawnShot` (polaroid, collage) has its own `dur` (default 0.6 s per beat).
- `Sequence.from_plan(plan)` builds the tree; `Sequence.render_order()` returns shot indices so that
  every drawn shot is rendered after the shots it depends on, and raises `PlanError` for missing
  or circular references before anything is encoded.
- Rendering is polymorphic: `piece.accept(visitor)` calls `visit_video / visit_polaroid /
  visit_collage / visit_photo` on a `PieceVisitor` (the renderer is `application/render.py:ShotRenderer`).

`domain/timeline.py` places the leaves on the output timeline (`Clip`: duration in whole frames,
overlap of the entry transition, start/end), aligns cuts to music beats (`snap_cuts_to_beats`,
`align_to_beats`) and converts shot-anchored texts to absolute times (`absolute_texts`).

## Text layout Composite (`domain/text_layout.py`)

```
Layer                     everything over the video
  ├── Caption             one auto-subtitle image (active word highlighted), optional pop
  └── Card                a plan text
        ├── TextElement   title units, typed one by one ("typewriter") or shown at once
        └── TextElement   optional description, typed after the title
```

Every node answers `cuts()` (instants where the picture changes) and `state(t)`; the layer turns
the cuts into a list of still frames with durations, which the Pillow adapter draws once each.
Typing speed adapts so a card is always fully typed with time left to read (≤ 75 % of its
duration). Units come from `domain/text_units.py` (a composed emoji is one unit).

## Animated graphics (`domain/graphics/`)

```
spec (cue / plan shot)  ──make_scene──▶  Scene (a template, laid out on a Stage for the frame and theme)
                                           │  frame_state(t) → (state key, time to draw)
                                           ▼
                        GraphicRenderer ──▶ frames (one drawing per distinct state) ──▶ encode_frames ──▶ segment
```

- `spec.py` reads cues, pairs, lists and numbers; `theme.py` holds the look as data (default ← pack ←
  project); `scene.py` has `Stage` (frame size, unit, safe zone, text measuring), `Scene` (layout once
  at the largest scale that fits, draw any instant) and the registries of templates and elements.
- Templates (`templates.py`) and illustrations (`icons.py`) draw through the small `Canvas` protocol
  (`canvas.py`), with shared house-style helpers (`kit.py`: shapes with outline / halo / off-register
  fill, dotted shadows, printed text, posters, tags, scenery, glow, sparkles, marching dashes) and
  timing curves (`motion.py`). No drawing library is imported in the domain: tests run them on a
  `RecordingCanvas`.
- Time is quantized where the theme asks (objects on twos); after the entrances a scene is a loop of
  `motion.LOOP_TICKS` states (ambient motion and stroke wobble are periodic in it), so the renderer
  draws at most that many more pictures however long the graphic stays.
- Depth: `camera.py` (pure math) gives the pose of each layer (`scenery`, `draw`, `foreground`) at each instant
  and fits the move to what the graphic draws (`Scene.extent`, measured on a `probe.py` canvas) and is about
  (`Scene.focus`); where a table cannot be enlarged to hide its ends (`Camera.loose`) the compositor continues it past
  the frame; `atmosphere.py` places the lights and particles. `adapters/skia/compositor.py` keeps a picture per layer and state (256 MB at
  most) and moves and blends them for every frame. `Scene.layered()` says whether that is needed; overlays and
  themes with everything off are drawn flat by `Scene.paint()`. `scene.vary_cameras` writes the move of each graphic of
  a video in its spec (no two in a row alike), so it is part of the key of its cached clip.
- Footage under a graphic: `backing.py` (pure) reads `backdrop`, says how a clip fills the time (`timing`), its color matrix
  (`matrix`), which words lie on the place (`words_on`) and how much of each point is footage, place or shade
  (`Shares.settle` grows the shade until the words are read). `adapters/skia/backing.py` works the footage at a third of the size and
  enlarges it onto a fixed full-size part. `application/backdrops.py` shares the project's clips out (`cutaways.graphic_specs`,
  so the file is part of the spec and of the cached clip's key) and writes the credits; whether a graphic takes footage at all is one
  rule for everybody (`cutaways.footage_rule` → `Scene.takes_footage`); `application/broll.py` resolves the queries.
- Beats: `prepare_music` leaves the beats in video time in `cfg["music"]["_beat_grid"]`; `render` takes them out
  and gives each graphic its own (`domain/music.beats_within`). They are part of the key of its cached clip
  (`application/graphic.look_signature`).
- A `GraphicShot` (`domain/pieces.py`) is a drawn shot without dependencies; `ShotRenderer.visit_graphic`
  builds the scene, records its sound effects on the shot (`_sounds`) and encodes the frames like a
  polaroid or collage. The segment is cached by spec + theme + size.

## Scripts and cutaways (`domain/script.py`, `script_align.py`, `explainer.py`, `cutaways.py`)

```
script.md ──parse_script──▶ Script (sentences, cues)
                               │        words of every source (analysis "words")
                               ▼                 ▼
                        script_align.align ──▶ per sentence: the take used (source, start, end, score, takes, words)
                               ▼
                        explainer.build_plan ──▶ plan: shots (script order) + sentences + cutaways
                               ▼  pauses.shorten_plan_pauses, then explainer.frame_shots (punch-ins, face focus)
                            plan.json
render: timeline ──cutaways.resolve──▶ Cutaway(start, end) ──▶ one silent segment each (cache/segments/cut_*)
        ──voice.follow_voice (domain/anchors.py)──▶ the spec each graphic is drawn with: the second its items are said (`times`)
        ──compose──▶ joined shots ▸ cutaways overlaid by time ▸ text layer ▸ audio (untouched by cutaways)
```

- Matching is word based and pure: tokens without case / accents, look-alike words equal, every place a
  sentence was said is a take, one is chosen per sentence and no two sentences share words of the
  recording. A missing sentence stays missing.
- A cutaway is anchored to **sentences** (their source times, stored in the plan), not to shot numbers:
  pause shortening splits and renumbers shots. `cutaways.sentence_spans` maps a sentence to the final
  video through the clips that play its piece of the source.
- The renderer lays each cutaway over the joined picture with a time-shifted `overlay`
  (`adapters/ffmpeg/filters.py:cutaways`), after the transitions and before the text layer, in the
  final pass (also for long, chunked videos). Templates drawn as overlays (`Scene.overlay`, e.g.
  `lower_third`) are encoded with transparency (`encode_overlay`, QuickTime Animation).
- Subtitles of an explainer plan come from the script's own words with the times they were said
  (`explainer.subtitle_analyses`).
- Illustrated scenes (`domain/graphics/scenes.py`, template `scene`): an illustration doing what a sentence
  says; `action_of(words)` reads the action from its verbs (Spanish and English).
- Overlays for a presenter who stays on screen live in `domain/graphics/overlays.py` (`callouts`,
  `bullets`, `pip_frame`). `domain/support.py` proposes `callouts` for the sentences with nothing else
  on screen (rules on the script's words; entries marked `_auto`); an overlay's `item_times` (source
  moments) are turned into the graphic's `times` by `cutaways.resolve`.
- Picture-in-picture is geometry (`domain/pip.py`: window, crop around the face, safe zone left for
  the graphic) plus one more kind of item in the same overlay chain: `filters.cutaways` splits the
  joined video once per window, crops and scales that copy and lays it over the full-frame cutaway;
  the window's paper frame is a transparent graphic laid on top. The graphic under a window is laid
  out with the reduced safe zone (theme `safe`), so no template knows about windows.
- Reframing (`script_align.join_shots(reframe_every)`) and the slow drift (`explainer.frame_shots`)
  only write ordinary shot keys (`continues`, `zoom`, `push_in` / `pull_out` effects).

## Third-party footage (`domain/footage.py`, `application/broll.py`)

```
plan cutaways {"type": "broll", "query"} ──▶ for each source in broll.sources (official only for a listed brand)
     search (cached a day) ──footage.rank──▶ download the best few ──vision: best clip and piece──▶ footage/<clip>
     ──▶ plan: "file", "clip_start" (+ "seconds" over the limit, credit captions)   footage/credits.json: one record per file
render: a clip cutaway is encoded like a video shot from the clip (silent, framed by broll.framing) ──▶ vN/credits.txt
check:  summary "cutaways" ──footage.issues──▶ third_party_too_long · third_party_share · footage_without_record
```

- The rules are pure (`domain/footage.py`): which licenses are open, which brand a query names (whole
  words), why a candidate is refused, how candidates are ranked for a frame, where a clip can be cropped
  (`crop_spans`), how much text a crop holds (`text_in`), which piece is used (`choose_piece`: vision
  score minus text), where the subject is (`detail_profile`, `subject_span`) and so how the clip fills the
  frame (`framing`: whole / crop / fit / scene, then `pick_crop` for a scene), the record and the credit
  lines, the limits per kind.
- `domain/director_flow.py` chooses how some cutaways come in and go by what is said (`script.auto_transitions`), once
  their place is known; `domain/suggest_solid.py` reads when a sentence asks for one of the solid graphics
  (`script.auto_templates`). The changes themselves: `domain/changes.py`.
- `domain/director.py` proposes b-roll (`_auto: director`, `from_word`, a `fallback` title card) where the
  presenter would stay alone on camera too long; `application/explainer.script_plan` adds them before
  the notes (`support.py`), so notes go where the presenter is still alone.
- A source that cannot answer raises `FootageError`; the use case notes it and tries the next source.
  Nothing is fetched at render time: a broll cutaway without a file is left out with a warning.
- `application/broll_query.py` (`sve broll --query`) reuses the search, the ranking and the framing without a plan:
  sources ──▶ sheet.jpg + candidates.json ──--pick──▶ the clips + credits.json + credits.txt. The license is
  checked again before each download, and each record is written before its clip is
  put in place (`publish_recorded`), and no file is replaced unless this command provably wrote it.
- `application/footage_use.py` is the one rule of which clips a project uses (the `used` flag, and what `--clean`
  may delete): when in doubt, a clip is in use. `--clean` also asks the plans of the rendered versions and the hash
  in the record.
- `credits.json` is always read again, changed and replaced in one go under `ProjectRepository.locked(folder)`
  (`adapters/files/lock.py`: the system's own lock on the folder, freed when the process ends, killed or not), so two
  runs at once lose no record. The lock is not held while something is searched or downloaded, and is never nested.
- What `sve broll` prints is in the project's language (`domain/broll_text.py`): the notes in the results
  stay in English and are translated when printed; a test requires a Spanish line for every one.
- A file inside `<project>/footage/` is third-party footage and must have a record whose hash matches;
  any other `file` is the user's own clip.

## Data flow

```
sources ──analyze──▶ cache/<id>_media.json, <id>_analysis.json (samples, scenes, audio, words, voice)
                      │
                      ├──thumbs──▶ cache/thumbs/ contact sheets + transcript (to look before deciding)
                      ▼
                    plan ──▶ plan.json (editable: shots + texts + extra_candidates)
                      │
                      ▼
                    render
                      1. resolve "search" windows (best_window), pick music, start offset, beat alignment
                      2. timeline → render_order → one cached segment per shot (cache/segments/)
                      3. compose: transitions + text layer + music (ducking) + sfx → premaster
                      4. master to −14 LUFS / −1 dBTP → vN/<name>.mp4, .srt, cover,
                         plan_used.json, config_used.json, summary.json
                      ▼
                    check  (`sve check`) ──▶ vN/check.json + listen/ excerpts
                      ▼
                    report ──▶ one screen / JSON from the files above (reads only)
```

`<id>` is the file name plus a short hash of the source's resolved path, size and modification
time (`clip_0001_3fa2c9d1`), so two clips with the same name in different folders never share a
cache and a replaced file is analyzed again. Caches written by earlier versions under the bare
file name (`clip_0001_media.json` / `_info.json`) keep being used while they record the same
resolved path (and size, once recorded).

Photo slideshows: folder sources are expanded to their photos (`application/analyze.py:expand_sources`;
photos only get a media info, no proxy or analysis); `sve enhance` (`application/enhance.py`,
`ImageUpscaler` port) writes resized copies to `cache/photos/`; `sve plan` writes one `photo` shot per
photo in chronological order (`domain/photos.py`); render step 1 with `music.playlist` analyzes every
song, plans and renders one AutoMix WAV (`application/music.py:prepare_playlist`, `domain/automix.py`)
and, with `photo.fit_to_music`, fits the photo durations to it (`domain/slideshow_timing.py`); step 2
renders each photo through the `PhotoRenderer` port; step 3 joins long timelines in chunks.

With the optional vision model (`application/products.py`, `VisualDetector` port):
`sve products` writes `cache/products.json` (summarized by `sve report`); `plan` proposes one shot
per detected product when `vision.product_plan` is on (the `unboxing` recipe) and falls back to
the regular planner otherwise; render step 1 scores `search` windows with it for `search.text`
(whenever the model is available) and for `criterion: product` when `vision.product_search` is
on (opt-in). `vision.enabled` (`auto` / `true` / `false`) decides when the model may be loaded or
downloaded.

Segment files are keyed by a hash of everything that affects them (shot keys, source, size,
relevant config, draft flag, `SEGMENT_VERSION`), so re-rendering after a plan edit only encodes
the shots that changed.

## Configuration

`domain/config.py`: `deep_merge` of `recipes/base.yaml → recipes/<type>.yaml → project settings`,
then `resolve()` applies `language` (picks `{es: …, en: …}` values, fills
`transcription.language`). Version-folder and file-name labels per language and the export
profiles are defined there too.

## Extension points

| To add… | Where |
|---|---|
| **A transition** | `domain/transitions.py:TRANSITIONS` (duration, fixed, sound) and `adapters/ffmpeg/filters.py:XFADE` (FFmpeg xfade name). Optional Spanish alias in `legacy_es.TRANSITIONS` + `docs/LEGACY_KEYS.md` (a test checks they match). |
| **A drawn transition** | `domain/transitions.py` (`drawn=True`; XFADE `fade` is what lies under it), where things go in `domain/transition_motion.py`, its pixels in a method `_<name>` of `adapters/opencv/transition_painter.py`. `application/transitions.py` finds the place it starts from; which cutaways it joins is `domain/changes.py`. |
| **A shot effect** | `domain/effects.py:EFFECT_TYPES` and its drawing in `adapters/ffmpeg/filters.py` (`zoom_expr`, `motion`, `flash_filters`…). If it adds a shot key that changes the picture, add it to `SHOT_SIGNATURE_KEYS` in `application/render.py`. |
| **A graphic template / illustration / element** | `@template("name")` on a `Scene` subclass in `domain/graphics/templates.py`, `@icon("name", words=…)` in `icons.py`, `@element("name")` in `kit.py` — or the same decorators in a pack's `elements.py` (no engine change). Document it in [GRAPHICS.md](GRAPHICS.md). |
| **A shot type** | Subclass `DrawnShot` (or `Shot`) in `domain/pieces.py`, register it in `SHOT_TYPES`, add `visit_<kind>` to `PieceVisitor` and `ShotRenderer`, and the drawing method to the `ImageComposer` port + Pillow adapter. |
| **A text style** | `texts.styles` in `recipes/base.yaml` (or in a recipe / project settings). |
| **A footage source** | A class with `name`, `kind`, `ready`, `search`, `download` (the `FootageSource` port) in `adapters/footage/`, added to `footage=` in `container.py`; its name goes in `broll.sources`. Candidates must carry `license_code` (`domain/footage.py:rejection` decides what is accepted). |
| **A script cue kind** | `domain/script.py` (`PLAIN_KINDS`, `_cue`), its cutaway type in `domain/cutaways.py:KINDS` and its rendering in `application/cutaways.py:render_cutaways`. A new graphic template is a cue already. |
| **A recipe** | `<workspace>/recipes/<name>.yaml` (or `src/social_video_editor/recipes/` to ship it). Only write what differs from `base.yaml` (a key nothing reads is silently ignored). |
| **An export profile** | `EXPORT_PROFILES` in `domain/config.py` (and its label per language in `_LABELS` if it needs one). |
| **An adapter** | Implement the Protocol from `ports/__init__.py` in `adapters/<tech>/` and wire it in `container.py:build_services`. Use cases don't change. |
| **A use case / command** | `application/<name>.py` taking `Services`, plus a subparser in `cli.py`. |

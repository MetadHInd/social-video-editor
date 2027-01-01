# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Recipe `edit`: a folder of photos and a few clips become a video cut to one song. It picks the part around the drop, gives
  each photo the light it has (day, sunset, night), names the places by GPS, shows the title's words exactly when they are sung
  over photos that say the same, and uses nearly the whole album. `favorites` get a moment of their own.
- Behind a cut-out each photo comes in on the beat filling the frame, out of focus, and becomes a large paper print, sharp and in its own
  colors. The cut-out is always the largest thing in the picture.
- Montage words move like what they say: `SHINE` sparkles, `NIGHT` brings stars, `DANCING` sways on the beat, `BEGINS` rises,
  `FEEL` beats like a heart, `EYES` opens (English and Spanish).
- Prints carry the place and the day of the photo, by hand (`captions`). The sign of a place says where the subject, or the
  photo that fills the frame, was taken.
- Cleaner cut-out edges; in `depth` shots the ground by the subject's feet moves with it.
- Shot `montage`: `silhouette`, `burst`, `depth`, and in 3D with Blender `tunnel` and `wheel` (drawn as a burst without it).
- Subjects cut out with Apple Vision, graded so that only whole ones are used; they always rise from the bottom edge.
- iPhone photos keep their colors (Display P3 → sRGB) in montages. Extras `[heic]` and `[apple]`; `sve doctor` tells what is ready.
- Photos tell where they were taken (`gps` in the media info).
- README demos of the photo reel, a trip on a map and code that turns into other code; `scripts/make_demo.py --only` makes just some. The
  trip of the reel is invented and drawn with Blender.
- Graphics follow the voice in amounts said without a number ("media hora", "hora y media", "tres cuartos de hora", "half a million",
  "medio giga"), and the pins of a `map` land when their places are said.
- `map`: `via` has the stops of a trip, drawn as one way with the kilometers of all its legs; the director uses it. Spanish: `paradas`.
- Emoji in color in every text of a graphic (code, titles, labels, thick letters with their edge and depth). Composed ones (flags, skin
  tones, families, keycaps) are one drawing, and typed code never shows half of one. Without an emoji font they are left out, with no box.
- Signs the theme's font lacks (→, ✓, Japanese…) are taken from a font of the system that has them; in code they take whole columns.

### Changed
- `sve render` uses the settings `sve make` adjusted (`review.json`) and says so in the log, while the track and the music levels of the
  project are the ones they were measured with; what you write in `project.yaml` afterwards wins. A `review.json` of an older version is not
  used until `sve make` runs again.
- A change in the Python of a pack is noticed: its cached graphics are drawn again without touching its version.
- B-roll: between clips that score nearly the same, one that shows something else than the clips already on screen goes first; more
  searches per illustration before one comes back.
- A figure in thousands is one note with what it counts ("17 mil apps").

### Fixed
- Figures: "2 mil 500 millones" is 2,500 millions, "17 mil millones" 17,000 millions, "2 mil 500" 2,500 and "$17 mil" $17,000; a comma
  after a figure ends it.
- Scenes: "deja de cerrar", "stop closing", "avoid", "instead of", "nobody" no longer draw the denied action, while "not only", "no dejes de"
  and "nadie te cuenta que puedes…" do; "the app is open", "a close friend", "the app store" are not verbs.
- A story told in clauses ("…, you check it, and nothing is there") is not drawn as a list; "los medimos" never names a bar.
- Credits: "derived from", "trabajo derivado", "basado en"… are cut from the author's name, which is never left empty.
- `sketch`: in square and 4:5 frames the parts go in one column beside the thing; their names were as small as 14 px and are now as large as in
  vertical video.
- `morph`: no more brown or gray frames halfway: each piece lights up, changes ink there and cools down.
- A page of Chrome that dies is known at once, and the film goes on in another one from the frame where it was (it took 30 s and was lost).
- The director no longer draws a trip for "the pass went from Jordan to London".

## [0.7.0] - 2026-12-24

### Added
- `renderer/`: a trimmed copy of Revideo (MIT) and a bridge that draws its scenes in Chrome, frame by frame and always the same, without Node,
  telemetry or another FFmpeg (`docs/RENDERER.md`). `sve doctor` says whether there is a Chrome; without one every graphic is drawn too.
- Graphic `morph`: a thing turns into another one when it is said, its pieces travelling and changing shape and color. Spanish: `transformar`.
- Graphic `sketch`: a pencil draws a thing line by line and then each of its parts as it is said. Spanish: `trazo`.
- The director proposes `morph` ("your phone turns into a camera") and `sketch` ("a router is made of an antenna, a chip and a cable").
- A template can draw a scene of `renderer/` inside its frame (`Film`), with the fonts of the theme (`Stage.font_file`).
- Illustrations `remote`, `flashlight` and `wallet`.
- `code` can turn into another piece of code (`becomes`, `becomes_at`): the words that stay travel to their new place, what is gone
  fades and what is new shines. Spanish: `cambia_a`, `cambia_en`.
- Composed music that never stops: `music.compose.silences: suspense` puts a tense part (a low chord, a heartbeat, a clock and a
  rise) where the track was cut dead before the question and at the twist. Spanish: `silencios: suspenso`.
- Graphic `map`: one place, a list, a trip, your own route (GeoJSON or GPX) or a country that rises with its figure, on a relief
  board with a camera that goes along. It names the country it shows, measures distances and says how, and shows tiny countries
  within their surroundings. Flat version with `decor.style: flat`. Works offline.
- Map data: 251 countries and territories, 4,596 regions and 2,920 cities of Natural Earth (public domain, 0.9 MB), with about 140
  wrong or awkward names corrected (`docs/ATLAS.md`, `scripts/build_atlas.py`).
- The director proposes a `map` for a trip said word by word, with all its stops; never for one that did not happen or is in
  doubt, and a figure is its distance only when the sentence says so (`script.auto_map`).
- Real footage behind a graphic: `backdrop` (a video, a photo, `footage`, `none`, or `{footage, start, focus_x, focus_y}`) and
  `backdrop_query`, which `sve broll` resolves with its license record. `graphics.backdrop: footage` does it for a whole project,
  only with licensed stock or the project's own photos and recordings where nobody talks; `diagram` takes it only when asked.
  The clip is toned with the theme but keeps its own colors and replaces only the place; the shade behind each word grows until
  it reads as well as over the plain place. Short clips slow down or loop without a jump. `credits.txt`, `credits.json`,
  `summary.json`, `sve check` and `sve report` include it. Wrong files or keys are told, with their shot, before the render.
- Graphics follow the voice: in the `explainer` recipe each bar, point, list item, row, step or figure appears when it is said,
  found by its figure ("two hours" is 120 min), its label or its value, in Spanish and English; in doubt the graphic keeps its
  own pace. `bars`, `line_chart`, `list`, `versus`, `diagram` and `number` accept `times` (partial too: `"0.5, -, 2"`), which
  always wins; `script.anchor_graphics: false` turns it off. `sve report` says which graphics follow the voice and warns about
  long still stretches. Templates with `hears = True` receive the words said while they are on screen (`heard`).
- Drawn transitions `wipe_circle`, `crystal`, `through`, `out_of`, `follow` and `glide` between any two full-frame pictures,
  graphics included; cutaways take them with `transition`, `transition_out` and `transition_at`. The voice and every start stay
  where they were.
- The director chooses some of them by meaning (`script.auto_transitions`) and proposes `device`, `stamps`, `flip_counter`,
  `options`, `pile`, `radar` and `kinetic_title` only from what was literally asserted (`script.auto_templates`): never from a
  negation, a doubt or a question. Both can be turned off.
- Template hooks `portal`, `traveler` and `words_level`.
- Solid look for `code`, `screen`, `list`, `product_card`, `headline`, `title`, `callouts`, `bullets` and `lower_third`: thick
  things in a lit place, in action from the first frame; the ones over the video land with a spring, clear of the face.
- `code` takes `result` (`ok`, `error`, `none`); without it a check or a cross appears only when the output leaves no doubt.
- `screen` brings out whole rows, cards and lines, with their switch. `title` takes its illustration from its words, and
  `icon: none` works in `title`, `list`, `product_card` and `headline`. `duration` is accepted for `dur`.
- Solid look for `diagram`, `versus`, `line_chart`, `bars` and `number`: thick things in a lit place with a camera, composed for
  vertical, landscape and low frames. `theme.decor.style: flat` (Spanish `plano`) brings back the previous drawings.
- `bars` takes 1–8 values and an `icon`; values below zero go to the other side of a real zero.
- A `diagram` chain without `edges` joins its things in order (`edges="-"` for none), and the engine says which labels had no room.
- **Graphics with depth.** Full-frame graphics are drawn in three layers (scenery, subject, optional foreground) and get a
  camera: `push`, `pull`, `pan`, `tilt`, `orbit`, `reveal` or `none` (`camera`, `camera_amount`, theme `motion.camera`; Spanish
  names work with or without accents and capitals). It leans towards what the graphic is about, is level when it is read and
  settles into a slow drift; two graphics in a row never move alike, words stay in the safe zone, no edge is ever empty and the
  caption does not move. Everything can be switched off in the theme.
- Color lights that breathe, floating particles and a soft light (never a flash) that peaks when the subject arrives; on light
  stages it tints. Fast markers leave a trail (`motion.trail`).
- Graphics beat with the music (`motion.pulse`), also when a short song loops, and half as much on charts, lists and code.
- For packs: canvas calls `fill_linear`, `fill_radial`, `light`, `push_blur`, `perspective`, `kept` and `later`;
  `space.draw(halo=…)`; `Scene.foreground`, `focus`, `shines`, `beat_share`, `on_stage` and `shot`.
- A graphic template can ask what is around it (`neighbours = True`): `around` (presenter, graphic, photo or clip, before and
  after) and `before` (what the last graphic left said, `Scene.leaves()`), across graphic shots and cutaways alike. The
  presenter's face always counts, also in a window or an instant photo; overlays are told what they are laid on.
  `sve graphic <project> --shot N` draws such a graphic with the same spec as the render.
- For packs: `Scene.entrance`, when a scene that never settles can be read, and `Scene.caption_level(t)`, to fade the caption
  before the end.
- Graphic templates `device` (a screen recording or screenshot on a solid phone, tablet or laptop), `stamps` (cards stamped one
  by one; a mark nobody wrote is never filled in), `flip_counter`, `options` (A or B, or a grid with one lit), `pile` (receipts
  that fall while the total counts up), `radar` and `kinetic_title`: each with its own composition for vertical, landscape and
  square, sounds, and Spanish names.
- Videos inside graphics, in step with the output, including variable frame rate, rotated clips and non-square pixels.
- `subtitles.style: kinetic`: the spoken words spring in one by one, readable over any picture and inside the safe zone.
- Amounts in `pile` and `flip_counter` are read whole by language (`$1,250`, `12,50 €`, `-$50`); an ambiguous value or mixed
  units are an error, and a written total that does not match its items gives a warning.
- `sve broll --query "…"` (no project): a sheet of the clips found, with id, length, size, license and author; `--pick`
  downloads the chosen ones with `credits.json` and `credits.txt`, framed around the subject with `--vertical` or
  `--landscape`. Options `--source`, `--count`, `--language`, `--out`. Nothing without an accepted license is downloaded,
  and no file of the folder is replaced unless the command wrote it.
- `sve broll <project> --clean` (same as `--unused`).
- `domain/graphics/timeline.py`: choreography for graphics. Tweens and springs composed with chain / all_ / sequence /
  stagger / delay / loop and read at any instant (numbers, colors, tuples), with 31 easings and 8 spring
  presets ported from Motion Canvas (MIT, see THIRD_PARTY_NOTICES.md).
- `domain/graphics/space.py`: light 3D on the 2D canvas. A camera (perspective or isometric) that frames a scene in vertical
  or landscape; boxes, rounded slabs, cylinders and extruded icons or words; flat shading, ink outline, halftone and
  ground shadow from the theme; content placed on a face in perspective; ink lines that stay still when the
  camera orbits touching solids; circles with as many sides as their size asks for; `lettering` reports characters the
  font lacks; a size of 0 or less draws nothing.
- `domain/graphics/colors.py`: mix, lighten and darken "#RRGGBB" colors in OKLab.
- 32 animated illustrations (transport, places, paperwork, people, devices), found by Spanish and English words; everyday
  words such as *casa* or *ruta* draw only when they are the whole label (`@icon(…, labels=…)`).
- Theme key `icon_depth` (off by default) gives illustrations a dotted shadow, a side and a lit rim.
- `transcription.replace` (`{"acmi flow": AcmeFlow}`) corrects misheard names wherever the words are used: subtitles,
  `.srt`, script matching. Whole words, any case or accents, one or several on either side. Changing it needs no new
  transcription; the later layer (recipe, project, `--replace`) wins.
- `transcription.vad_pad_ms` changes how much sound is kept around speech; try other values, also 0, when a first or
  last word is lost.
- `sve transcribe` and `sve audio`: `--context`, `--replace HEARD=WRITTEN` (repeatable), `--vad-pad-ms`.
- `sve music --compose --script FILE | --sections FILE` and `--accents`: a standalone track along a script's arc
  headings or a list of sections (script times are estimated).
- `sve thumbs --video FILE --at 1,2.5,4 | --every 2`: sheets of any video's frames, with the second on each; exact with a
  variable frame rate.
- `sve check --video X.mp4 [--summary] [--texts] [--score] [--stems] [--platform] [--out]`: the checks of a render on
  any finished video, without a project (reads what `sve audio` writes). The video is only read; the report goes to
  `X_check/`. Checks without data are listed in `metrics.skipped`.
- `sve audio` writes `video_sha256` in its summary, so `sve check --video` uses it by itself only for that very file.
- Length limits by platform (`output.platform`, `sve check --platform`; `sve render --profile` and automatic vertical
  shorts set it): an error over what TikTok, Reels, Shorts or YouTube accept, a warning over the length they recommend
  or allow to every account. Sources in docs/RESEARCH.md.
- `duration.strict`.
- **`sve transcribe <audio|video>`** (Spanish `transcribir`, `--modelo`, `--idioma`, `--salida`): transcribes
  one file without a project — a voice note (.opus, .ogg, .m4a), a WAV at any rate, a video — into
  `<stem>_words.json` (`[{word, start, end, prob}]`) next to it (or `--out`), and with `--srt` subtitles in
  `<stem>.srt` (phrases of up to 8 words, or up to the end of a sentence). A missing file, a file that is
  not audio or video and one without an audio track are user errors that say what to pass.
- **`sve audio <video> --voice <recording>`** (Spanish `audio`, `--voz`, `--desfase`, `--musica`, `--estilo`,
  `--semilla`, `--guion`, `--secciones`, `--acentos`, `--efectos`, `--voz-presencia`, `--volumen`,
  `--musica-bajo-voz`, `--musica-bajo-pausa`, `--musica-intro`, `--receta`, `--salida`):
  the whole audio of a finished video in one command, without a project. The voice is cleaned over the whole
  recording (RNNoise), transcribed, its pauses lowered away from the words and placed at `--offset`; `--music
  compose` composes a track for it (sections from `--sections` JSON, from a `--script`'s arc headings aligned
  to the transcription, or from the transcribed sentences; `--preset`, `--bpm`, `--seed`, `--accents`; proof
  of origin next to the output), or an audio file is used as it is; the music level follows the voice
  (`music.under_voice_db` / `under_pause_db` / `intro_db`, or `--music-under-voice-db` / `--music-under-pause-db`
  / `--music-intro-db` for one run; `--recipe` takes the settings from another recipe); `--sfx` JSON `[["whoosh", 1.2, -11], …]` adds
  sound effects; everything is mixed under the picture (copied, never re-encoded) and mastered to
  `--loudness` (default `audio.loudness`) / `audio.true_peak`. Writes `<stem>_audio.mp4`, the pre-master stems
  (`<out>_stems/original.wav`, `music.wav`, `sfx.wav`) and `<out>.summary.json`, shaped like a render's
  (`video`, `duration_sec`, `resolution`, `music`, `music_composed`, `audio`, `music_levels`, `stems`) for `sve check`.
- `audio.voice_presence` (Spanish `voz_presencia`, default `false`; `sve audio --voice-presence`): after the
  cleaning, a gentle leveler (so a quiet voice note reaches the compressor too), EQ (220 Hz −3 dB, 3 kHz +4 dB,
  5.5 kHz +2 dB), a 4:1 compressor from −24 dB (+6 dB makeup) and a soft limiter
  (`adapters/ffmpeg/voice.presence_chain`).
- Ports: `VideoEncoder.lower_breaths`, `place_audio`, `music_under_voice` and `mix_audio`;
  `ProjectRepository.read_text`; `CacheStore.folder` and `discard_dir` (work folders, removed whole).

### Changed
- A pack's `backdrop` element (what a voice memo shows between graphics) can say `fn.loops = False`: every frame is then
  drawn, so a longer story fits there, instead of one short stretch that repeats.
- Maps draw Crimea and Sevastopol, with their cities, as part of Ukraine; the rest of the borders are still the ones of Natural Earth.
- **Composed music never stops by default** (`music.compose.silences: suspense`; `true` brings back the dead cuts), and the music measured
  against the voice is heard a little more: 7 dB under it while it speaks and 2 dB in pauses (it was 10 and 4).
- Captions of the `explainer` recipe no longer leave a word alone, nor end on "and", "the", "of", "y", "que"… when the next
  caption has room.
- Between two graphics the words of the first fade together with their plates, once its last item has been read, before the next
  one comes in: two texts are never read at once.
- In new plans, shots and the cutaways over them take turns at the camera moves.
- A key a graphic does not read is reported with the one it looks like (an error in `sve graphic --cue`, a warning elsewhere).
- `versus` names a winner only with `*`, or when both figures share a measure and the label says which way is better; the score
  is shown in the VS emblem.
- Charts convert compatible units (`1h 20m` and `45 min`) and refuse to mix measures; the axis of `line_chart` includes zero
  unless `min` is given, and grows to hold every value.
- Long figures are said in fewer letters (`1.2M`, `37.4 billion`) only when no digit is lost.
- For packs: scenes can set `still_place` and `flat`; a pack built on a solid template keeps its own class.
- Spanish names of templates and keys accept accents and capitals; `en-US` or `EN` count as `en`.
- A background that never changes is drawn once per graphic (a template with its own `scenery` is drawn at each instant unless
  it sets `still_place = True`); words still flying in do not widen the room of the camera.
- Diagram labels stand beside their arrows. The theme's numbers are checked when a graphic is made, with an error that names
  the key.
- What `sve broll` prints is in the project's language (es / en).
- `--clean --yes` deletes only regular files inside `footage/` recorded as unused that are still the file downloaded
  (`sha256`) and that no plan, rendered version, `project.yaml`, source folder or script names; when in doubt a clip stays,
  with the reason. Without a readable plan, script and record it deletes nothing. Other projects are not looked at.
- Between b-roll clips that score nearly the same, one of an author not shown yet goes first; if none of
  those will do, the others are tried too.
- Clip names: an id with capitals or other signs gets a short hash; an existing file is never replaced.
- The package ships THIRD_PARTY_NOTICES.md next to LICENSE; building it needs setuptools 77 or newer.
- Labels are matched whole, with or without an article, and as `A / B`.
- Changing `transcription.context` or `vad_pad_ms` transcribes cached sources again (only the words). Older caches keep
  their words; the current context is recorded in them, except in old Spanish-format ones, which are not saved just for
  that.
- `transcription.context` also accepts a list of words.
- `sve audio --recipe NAME` now also takes the recipe's `transcription` settings (before: always the base recipe's).
- `sve music --compose` checks `--seconds` (2–3600) and `--bpm` (40–220).
- `sve check`: over `duration.max` is a warning, no longer an error (`duration.strict: true` keeps the error).
- `sve check` deletes only its own old snippets (`NN_<kind>.wav`), and says before the analysis when it cannot write its
  report.
- **The Whisper workers decode any audio with FFmpeg** (16 kHz mono float32 through a pipe) instead of
  reading a 16 kHz WAV with soundfile: no more `assert sr == 16000`. The 16 kHz WAV of the project analysis
  gives the same samples as before.
- **Every transcription has a time limit, per run and in total**: each Whisper run may take 120 s + 4 ×
  the audio's length (+ 900 s when the model has to be downloaded; `SVE_TRANSCRIBE_TIMEOUT` sets another in
  seconds), and all its attempts together — a fallback model, the fallback from the Apple GPU engine to
  faster-whisper — never take more than twice the first run's limit. A model that is not downloaded is
  announced with its approximate size before the download starts, and `HF_HUB_DOWNLOAD_TIMEOUT` defaults
  to 30 s in the worker. A run that fails or runs out of time is retried once with a model already
  downloaded: the closest one (the largest not bigger than the one asked for, else the smallest bigger
  one), or only a smaller one when the model asked for was downloaded already; the engine fallback does
  not repeat it. The analysis records the model that actually transcribed, and passes each source's length
  so it is not measured again.
- **`SVE_OFFLINE` now also turns off Whisper downloads**: a model that is not downloaded is not even
  started (`model X is not downloaded and SVE_OFFLINE is set; using Y`), and the worker reaches the hub with
  `HF_HUB_OFFLINE`.
- README demo: a third GIF, an explainer made from a script (`scripts/make_demo.py` builds a voice memo and a
  `script.md` whose cues become a title, an illustrated scene, bars, a list, a versus card and a number, with
  word-by-word subtitles); the vertical and slideshow GIFs are rebuilt with the current engine.

### Fixed
- A Chrome that opens and says nothing is closed and opened again, once, before giving the scene up.
- `becomes_at: "2,5"` is two and a half seconds, not two.
- A picture seen through a shape with other corners is no longer taken for a whole one when a transition goes into it.
- A program that ends while a scene of `renderer/` is halfway (an error, one picture of it) ends at once, instead of waiting forever.
- The colors of a shot no longer move when a graphic shot comes before it (15 levels of 255 with FFmpeg 7, 8 with FFmpeg 9): every
  picture is brought to the matrix of the finished video before it is joined.
- `through` and `out_of` with a screen of another shape than the frame (a phone in a wide video, a laptop in a vertical one): the
  next picture stays inside the screen, along its real corners and following it while it moves, until its edges leave the frame;
  the words of the graphic that comes in wait until then, or less when it is short, so that they can be read. A screen too narrow
  to go into opens a circle instead, and the log says so. Templates give the corners of a turned screen with
  `portal_corners(t)`.
- `sve broll --clean` reads plans written in Spanish, and deletes nothing if one of them cannot be read.
- The words of a graphic that never rests fade before a drawn change too: what counts is when its last item was said, not
  the end of its movement.
- Cutaway clips no longer repeat or skip a frame at some starts; the generated whoosh is the same in every render.
- Sources and kickers are never cut; code lines separated with `;` keep their indentation; `//` in a web address is no longer
  colored as a comment; no white fragments where a tilted page crosses the edge of the frame.
- A value of 0 no longer draws a sliver of a bar; titles and sources over a place are readable on light themes.
- `explainer`: words the transcription missed at the start or the end of a sentence are found in the sound of the recording, so
  the shot no longer begins or ends in the middle of the sentence, and its subtitles show them as the script says them.
- Spanish `fuente` is the `source` of a graphic; the second of `options` (`at`) is `segundo`.
- A relative path in `sources` is read from the project's folder (before: only from the folder the command ran in, which still
  works when the project has no such file).
- Halftone dots vanished in large illustrations.
- The marker of `bars` covered its figure in landscape, and full bars grew past their gauge.
- The rays of `number` and `line_chart` crossed the figure; the drops of a drained battery fell behind the caption.
- A negative music `start_at` shifted the beats.
- A subject that fits whole in the crop is cropped instead of shown over blurred bars.
- `broll.max_megabytes` is applied (it was always 250).
- An API key is no longer quoted in an error nor sent on after a redirect; only http(s) addresses are opened.
- Each clip is recorded before it is stored; one replaced with `--force` keeps its record; an unreadable `credits.json`
  is not overwritten.
- A cached search is asked again when more results are wanted.
- Two `sve broll` at once in one folder lose no record.
- What `--clean` could not delete (locked, read-only) is listed and not counted as deleted.
- A `credits.json` entry without `file` is kept as it is; `credits.txt` says when a license is unknown.
- `sve broll` reports a folder without permission or a full disk as a message, not a traceback.
- Composed music: a short last section crashed or made sections overlap.
- JSON and YAML files are written atomically: an interrupted write keeps the previous file.

## [0.6.0] - 2026-11-16

From a script to a finished explainer with one command: the engine chooses and draws the graphics, fetches
licensed footage, cleans the voice, composes the music, reviews its own render and fixes what it can.
Everything new is behind a setting; the old recipes render exactly as before.

### Added
- **The Ollama server on demand** (`decider.llm_start`, Spanish `arrancar_llm`, on by default): when the
  decider needs the local language model and no server is running on this machine, the engine starts
  `ollama serve` itself and stops it when the command ends, after unloading the model — nothing has to be
  kept running between videos. A server that was already running is never stopped, a server on another
  machine (`OLLAMA_HOST`) is never started, a server the engine started is left running when another
  program has a model loaded on it, and a start that fails is said once and the rules answer. `sve doctor`
  never starts it and says when it would be started. `false` keeps the previous behaviour.
- **Music the engine composes** (`music.file: compose`, Spanish `componer`): an original instrumental track
  for each video, synthesized with numpy (no samples, loops or downloads) from a style preset (`upbeat`,
  `calm`, `tense`, `warm`, `trap`, or a pack's own under `music:` in `pack.yaml`), a seed (default: from the
  project name) and the video's timing. It follows the explainer's arc: a hit on frame 0, cut dead at the
  conflict, the chorus on the first word of the question, cut dead at the twist, an emotive lower outro with
  a 1 s fade — from the script's `#` headings (scene, conflict, question, twist, solution…, English or
  Spanish) or, without them, from the first question, the full-screen graphics and the cuts. Its beat grid
  is exact (cuts follow `music.cuts_on_beat` / `align` as with any track; every shot gets the beats for
  `beat_pulse`). Cached in `cache/compose/` by preset + seed + sections (a new timing makes a new track),
  with a proof of origin next to it (`.origin.json`: engine version, preset, seed, tempo, key, sections,
  SHA-256 of the 24-bit samples and of the score, a statement in the project's language). Settings:
  `music.compose: {preset, seed, bpm, silences, accents, lufs}`. Default unchanged (`none` / `null`).
- `sve music --compose [--preset P] [--seconds N] [--seed S] [--bpm B] [--out FILE] [--pack NAME]
  [--project P]`: a standalone track (the arc in whole bars) or the one for a project's plan, with its proof
  of origin; `.m4a` / `.mp3` outputs keep the lossless `.flac` the proof describes.
- **The director chooses the newer graphics by itself** (`explainer`, no cue needed; each one a setting, all on):
  figures tied to three or more years, said in digits or in words, in one sentence or over up to three →
  `line_chart` (`script.auto_line_chart`); two things with a proper name and a figure each ("the iPhone lasts
  20 hours and the Pixel 18", or `vs` / `frente a`), rows gathered over two sentences about the same two →
  `versus` (`script.auto_versus`); a command between backticks or a shell command with its arguments → `code`
  (`script.auto_code`); a screenshot of the project the sentence names (`captura_ajustes_wifi.png`) → `screen`,
  and a `photo` cue whose file is a screenshot (by its name or a phone screen's shape) is shown as one
  (`script.auto_screen`); a flow between illustrated things ("your phone sends the photo to the router and then
  to the cloud", branches and loops too) → `diagram`, preferred to a scene (`script.auto_diagram`). They are
  drawn, never searched for, keep the variety rule and carry `"_auto": "director"`; `sve plan` logs what the
  director chose by kind. With all of them off the plan is exactly the one of before (pinned by a test).
- **Figures read in context** (`script.figure_context`, on): a figure whose unit is left unsaid takes the one
  said before it, so "in the morning it takes twelve seconds. / In the evening, four." is one `bars` graphic over
  both sentences (each bar named by its clause, figures in digits); "from 7 to 9 at night" is a time, not a figure;
  "at once" is not eleven. `script.scene_fit` (on): "open the shower" is not drawn as an app opening.
  `script.verb_bars` (off: it lowers the labelled bar checks 100 → 97.8 %): a bar with no noun is named by its
  verb ("You sleep eight hours and spend five on the phone" → Sleep / On the phone).
- **A voice memo is covered whole**: with no picture (the plan's `pictureless`, written from the media infos) the
  director has no camera time at all — every sentence, the closing ones too, gets a graphic, card or footage from
  its start, a sentence too short to stand alone goes on under its neighbour — and the notes over the backdrop
  keep only what reads alone (figures and illustrations).
- **Shorts from the same project** (stage 7): `[short name]` … `[/short]` (Spanish `[corto nombre]` … `[/corto]`)
  in an explainer script; `sve render <project> --short name` / `--shorts` (`--corto`, `--cortos`) renders each as
  a vertical video of its own (its sentences, the cutaways inside, framing, subtitles and sound; a variant folder
  such as `v3CortoName` that never overwrites). The long video's plan is the same (plus `shorts`).
  `script.shorts: auto` (off) proposes self-contained stretches of 20–60 s by a simple, explained score (starts
  with a question / hook, holds a graphic or a figure, ends on a statement, ≈40 s), recorded with `_auto: shorts`,
  `score` and `why` (`domain/shorts.py`).
- **Subtitles in the narration box** (`subtitles.style: caption`, Spanish `estilo: caja`; default unchanged): the
  pack's paper box (`kit.caption`) with the word being said marked, same groups and timing as the default
  subtitles, kept inside the safe zone, one transparent graphic track over the video, both orientations.
- **A voice memo as the recording**: a source with sound and no picture gets a plain proxy for the analysis and
  its shots are drawn on the theme's moving backdrop (never black), with the same voice chain.
- Graphics: a file a graphic names (`image` of `screen` / `product_card`) is found in the project folder, like a
  photo, in `sve render`, cutaways, `sve plan` and `sve graphic <project>`; a theme font role may be a list of
  fonts tried in order, and `mono` falls back to a monospace font (DejaVu Sans Mono, Consolas, Courier New…),
  never to a proportional one.
- `summary.json`: `short`, `breaths` (what `audio.breaths` lowered, per recording) and `music_levels` (what
  `music.relative_to_voice` measured).

- **Voice and music levels** (stage 6, `domain/voice_levels.py`): `audio.breaths` (Spanish `respiraciones`; on in
  `explainer`) lowers the pauses between sentences — breaths, mouth noise — by 12 dB in the same whole-recording
  pass as `clean_voice`, with short fades inside the pause and margins around the speech and the transcribed
  words (word starts and soft endings are never touched; measured on a real 47 s selfie: pause energy −8 dB,
  speech and word onsets unchanged). `audio.voice_leveler` (off: measured as a trade-off, not a clear gain) adds
  a slow leveler to that pass. `music.relative_to_voice` (Spanish `relativa_a_voz`; on in `explainer`): the music
  level is measured against the voice of the rendered segments — `under_voice_db` (10) under it while it speaks,
  `under_pause_db` (4) in pauses of 0.6 s or more, `intro_db` (4) louder before the first word, slew-limited and
  dipping just before each word — and mixed as a prepared bed; the measured numbers go to
  `vN/music_levels.json`. Without it the fixed music chain is unchanged. `sve check` reports how far the music
  sits under the voice (stems) and warns under `check.music_min_under_voice_lu` (6).
- **Local decider** (`decider:` section, Spanish `decisor:`; on in `explainer` with `auto`): the engine's language
  and picture judgments become closed questions (`domain/decide.py`). The ones the rules are unsure of are
  answered by local models, nothing paid per use: a zero-shot classifier (mDeBERTa XNLI, MIT, `[decider]` extra),
  then a language model through Ollama (`qwen3.5:9b`, Apache-2.0, which also sees a frame of borderline b-roll).
  A model only replaces an answer with a valid, surer one; answers are cached per project, one model is in
  memory at a time, and with no models the plan is byte-identical. Covers notes (verbs are not notes), card
  titles, bar labels, scene actions, card illustrations, the drawing chosen, shortened cards and borderline
  clips. Entries a model chose carry `_decided`. `sve doctor` reports both models. Routes measured on 215
  labeled real questions: the language model answers notes, titles, shortened cards and borderline clips;
  the rest stays with the rules (they were right more often). A failed answer never empties a choice, a
  several-answer question has a "none" option, and a shorter version never drops a negation. Notes: the model
  marks which words are conjugated verbs (every other word stays a note, so the presenter keeps as many notes);
  b-roll: only a clip the model is sure is bad is turned down, and the next candidate is fetched instead of a card.
- **Clean voice** (`audio.clean_voice`, on in `explainer` and `talk`): the background noise of each recording is
  taken out once, over the whole recording, with RNNoise (FFmpeg `arnndn`; a ≈300 KB speech model downloaded
  once to the user cache, FFT denoiser without it or with `SVE_OFFLINE=1`); every shot reads its piece of the
  clean track, so there are no seams at the cuts. Measured on a real selfie recording: noise −14.6 dB, voice −1.5 dB.
- **More notes around the presenter**: up to four per sentence, 0.6 s apart, six-letter key words, notes on the
  camera part of a sentence that ends in footage, and proposed again after `sve make` changes the cutaways;
  `callouts` / `bullets` end when a full-frame cutaway comes in.
- **`sve make` reviews and fixes itself** (`domain/review.py`, `review:` section). Before rendering, the plan is
  placed on the video and checked for cutaways too short to be read, text too long to read in time
  (`review.read_cps`; words the voice says count less), full-frame graphics held too long
  (`review.graphic_max`), the presenter alone too long and sentences missing from the recording; the
  engine applies a fixed remedy (start a word earlier, shorten an engine card, end a graphic earlier,
  ask the director for footage, remove what it proposed) and fetches footage again. After the render,
  what `sve check` finds on screen (a clip that stops moving) is fixed and rendered again, at most
  `review.rounds` renders. What it could not settle is a short list of **decisions** with options,
  printed, written to `<project>/review.json` and shown by `sve report`. `check.json` now lists the text
  boxes outside the safe zone. Spanish: `revision: {vueltas, lectura_cps, grafico_max, holgura_camara}`.
- **The director draws data said aloud**: figures compared in a sentence become `bars` (times put in one
  unit, bars named by "before / today" or the words next to them) and a quoted source ("according to X")
  becomes a `headline`, shown when it is said instead of searched for.
- **Soft joins in the explainer.** Camera shots are joined with a 0.2 s `dissolve` (new transition;
  `script.transition`), centered on the cut so no word is dimmed; full-frame graphics and clips fade in and out
  (`script.cutaway_fade`), and two in a row dissolve one over the other.
- **Natural look for the explainer** and `color.per_source`: one color correction measured over the whole
  recording, so the light does not jump at the cuts.
- **Third-party footage with a record: `sve broll`** (alias `tomas`; `--dry-run`, `--force`). Every
  `[broll query="…"]` cue / `broll` cutaway gets a clip from the sources of `broll.sources`: Pexels and
  Pixabay (free API keys in `PEXELS_API_KEY` / `PIXABAY_API_KEY`), Wikimedia Commons (only CC0, public
  domain, CC BY, CC BY-SA) and the official channels of the brands listed in `broll.brands` or a pack's
  `brands.yaml` (searched inside the channel, filtered by channel id, only the piece used is
  downloaded). Candidates are ranked for the frame; the vision model, when available, keeps the clip
  and the piece that show the query best. Writes `footage/<clip>`, `footage/credits.json` (source, page,
  author, license, SHA-256, date, query), the cutaway's `file` / `clip_start`, a credit caption the first
  time each author or brand appears, and `vN/credits.txt` at render time. A `broll` cutaway is now
  rendered (also with your own clip: `broll file="…"`). Spanish: `tomas_externas`, `[toma consulta="…"]`.
- B-roll avoids **printed text** (titles, captions, slide labels found with OpenCV, no model; `broll.text`)
  and crops a clip of another shape **where the query shows best** (`focus_x` / `focus_y`); only the piece
  that is used is stored, checked again for text in full quality.
- `lower_third` is smaller and sits in the bottom-left corner of the safe zone.
- **The director** (`script.auto_broll`, on in the `explainer` recipe): where the presenter would stay
  alone on camera longer than `script.opening` / `script.max_camera`, `sve plan` proposes b-roll that
  starts at a word of the sentence (`from_word`), with a search built from what is said. When no clip
  passes, `sve broll` puts an illustrated title card with what is said instead (`broll.fallback_card`).
- **`sve make`** (alias `hacer`): plan if missing, footage, render, review and summary with one command.
- B-roll is judged by **what is said** (the sentence, not only the search) and by **how alive it looks**
  (`broll.min_interest`, `broll.lively` / `broll.dull`); the libraries' stills are judged before any video
  is downloaded (`broll.thumbnails`); director searches go out in English and in the video's language.
- New `scene` template: an animated illustration doing what the sentence says (swipe, open, sleep, drain,
  charge, send, store, freeze, clean, work, wait, faster, slower). When no clip is good enough the director
  draws a `number`, a `list`, a `scene` or a `title`, by what the sentence says, never the same kind twice.
- B-roll never uses the same clip in two places, and its credit caption starts with the clip (`from_word`).
- B-roll: clips are framed by **where their subject is** (cropped around it, or shown whole and large
  over a blurred copy: `fit`), and a clip that does not look like the query is not used
  (`broll.min_match`).
- Fixed: shots framed with blurred borders (`framing.mode: blur`) showed green bands when the source was
  decoded by the hardware (VideoToolbox); segment caches are rebuilt once (`SEGMENT_VERSION` 7).
- `sve check`: `third_party_too_long`, `third_party_share` and `footage_without_record` warnings for
  third-party footage (`broll.max_seconds`, `broll.max_share`); `sve doctor` lists the b-roll sources and
  what each lacks; `sve report` counts the b-roll cues still without a clip.
- `sve render --profile …` with another frame shape frames the explainer plan's shots on the face again
  for that shape (a focus edited by hand is kept).
- `diagram` in vertical: larger illustrations, a light behind the thing the marker reaches, and the steps
  counted off (1, 2, 3…) in the corner the zigzag used to leave empty.
- **From a script to the video: the `explainer` recipe.** `script.md` holds what the presenter says,
  sentence by sentence, with `[cues]` for what is on screen (`[bars data="…"]`, `[photo file="…"]`,
  `[lower_third …]`, `[camera]`; `seconds=N`). `sve plan` finds every sentence in the word-level
  transcription of the recording (tolerant to misheard words), uses the last good take of each
  (`script.take`), keeps them in script order, joins sentences said in a row, shortens long pauses and
  alternates a punch-in at every visible jump cut (`script.punch_in`). Missing sentences are reported,
  never invented. Settings `script.*`; Spanish: `explicativo`, `guion` (`guion.md`, `[barras …]`,
  `[camara]`, `[foto …]`).
- **Cutaways** (`plan.cutaways`): graphics and photos shown over the main track while its sound keeps
  playing, anchored to script sentences (`at_sentence`, `until_sentence`, `seconds`) or to seconds of
  the video (`start`, `end`), in any plan. They stay long enough to be read, never overlap, and
  `lower_third` is laid over the picture with transparency. Rendered once and cached; their sound
  effects are mixed in; the audio of the main track is untouched.
- Subtitles of an explainer plan use the script's own words, timed by the voice
  (`script.subtitles: script`), so misheard words are written right.
- **Picture-in-picture** (`pip.*`, off by default): over a full-frame graphic or photo the presenter stays
  in a corner window with a paper frame (the `pip_frame` graphic), cropped around the face, and the
  graphic is laid out in the room the window leaves. Per cutaway: `pip=yes` / `pip=no`.
- **Overlays for a presenter on screen**: `callouts` (illustrated notes that pop up around the presenter,
  optionally linked into a small diagram) and `bullets` (short lines, one by one), each item at its own
  time (`times`). With one item per sentence under the cue, items follow the sentences.
- **Notes proposed by the engine** (`script.support`): where the presenter is alone on screen, `sve plan`
  adds `callouts` for figures, things that have an illustration and nouns, each timed to its word
  (entries marked `_auto`, shown with `~` in `sve report`).
- **One camera, several framings**: long shots are split between sentences without losing a frame
  (`script.reframe_every`, `continues`), visible cuts rotate wide → punch-in → wide → close-up
  (`script.close_up`), and every camera shot
  drifts slowly (`script.drift`). `sve check` does not count those picture-only cuts as cuts of the sound.
- `framing.face`: finds the presenter's face (OpenCV 4 Haar cascade, or YuNet on OpenCV 5 with a
  ≈230 KB model fetched once into the user cache) and frames the explainer plan's shots on it.
- `sve report` shows `SCRIPT` (sentences found / missing, takes used) and `CUTAWAYS` (what, when);
  `sve view` lists the cutaways; `summary.json` records `cutaways` and `cutaway_warnings`.
- **Animated graphics drawn from data** (`graphic` shots, optional `[graphics]` extra with skia-python):
  templates `title`, `bars`, `number`, `product_card`, `headline`, `list`, `diagram` and `lower_third`,
  each written as a few key/value pairs (or a one-line cue), laid out for vertical or landscape at the
  largest size that fits the safe zone, with their sound effects. Diagram nodes with a known name are
  drawn as illustrations (phone, router, globe, cloud, server, laptop, chip, ram, disk, battery, tower,
  app, user, lock; matched in Spanish and English). Every graphic sits on scenery (grid, circuit traces
  with pulses, chips, twinkling bits) and keeps moving after it has come in. See `docs/GRAPHICS.md`.
- Graphics themes and **packs** (`<workspace>/packs/<name>/`): a channel's colors, inks with a fixed
  meaning, fonts (variable-font instances), "printed" look (ink outlines, halftone shadows, registration
  offsets, text that prints, objects on twos, stroke wobble, paper grain) and its own elements,
  templates and illustrations in Python. Settings: `graphics.pack`, `graphics.theme`.
- `sve graphic` (`--proof`, `--shot N`, `--cue '…'`, `--pack`, `--video`): previews graphics in seconds
  without rendering the video.
- `sve doctor`: checks FFmpeg (version, filters, encoders), fonts, optional parts and the workspace.
- `sve report` shows graphic shots by template.
- `sve plan` shortens long pauses inside every shot with voice, in every recipe (`pauses.*`: on by
  default, 0.9 s pauses kept at 0.45 s; `storytime` tighter), joined with the new `soft_cut`
  transition (0.12 s crossfade of sound and picture). Pieces carry `pause_cut` and are never moved
  to the beat. Existing plans are unchanged.
- `talk` recipe (meetings, classes, screen recordings): the whole recording in order with only the
  long pauses shortened; neutral per-shot processing so nothing jumps at a cut.
  Spanish keys: `charla`, `pausas` (`pausa_minima`, `pausa_dejada`, `silencio_db`, `tramo_minimo`,
  `activo`, `transicion`).
- `haul` recipe: a calm "aesthetic" unboxing (real speed, plain cuts, every product, one title and a
  closing call to action, steady music over the ASMR sounds).
- Product plan options: `vision.cards`, `vision.counters`, `vision.collage`, `vision.product_effect`,
  `vision.opening_max`; `hook.text_duration`; a closing `cta` text (`cta.text`, `cta.duration`).
- Text styles without a background take `stroke` and `stroke_color` (outlined text in any color).
- `vision.unpacked` / `vision.packaging`: the product plan shows each product out of its box or wrapper
  instead of the packaging (on in `haul`).
- `color.reference`: copy the color look of a reference video (brightness, black/white points,
  saturation, color cast), with `color.reference_strength`.
- Color look: `color.fade` (lifted blacks, softer whites) and `color.tint` (green ↔ magenta).
- **34 more illustrations** (48 in all), each chosen by its Spanish and English words: `signal`, `building`,
  `shower`, `tap`, `clock`, `moon`, `download`, `gauge`, `crowd`, `video`, `cable`, `satellite`, `keyboard`,
  `shield`, `key`, `bug`, `folder`, `file`, `photo`, `camera`, `mic`, `speaker`, `message`, `bell`, `charger`,
  `trash`, `search`, `gear`, `money`, `calendar`, `pin`, `rocket`, `idea`, `warning` (two- and three-word names
  too: `hora pico`, `disco duro`). **Seven more scene actions**: `compare` (a balance), `search` (a magnifier
  that finds a spot), `connect` (a cable that plugs in), `delete` (into the trash), `download` (pieces fall in,
  a progress bar fills), `share` (one stream split among many), `queue` (a line waits at a gate). `freeze` now
  has frost ferns, an icy glaze, icicles that drip and real snowflakes; `store` ends with the thing kept beside
  what was stored before and the place it left marked.
- `sve broll <project> --unused` (`--sin-usar`) lists the clips no plan uses any more and the search cache, with
  their size; `--yes` (`--si`) deletes them (clip, record, cached frame). A clip a plan names is never deleted.
- `sve report` starts with `TO DO`: what the engine could not settle on its own (decisions left by `sve make`, a
  failed or missing check, b-roll to fetch, unused clips, sentences not recorded, sources not analyzed…), each with
  the command that resolves it; long sections collapse to their first items and `… N more (--full)`. New
  `--full` (`--completo`); `--json` keeps everything and adds `todo` and `footage`. The latest version is a draft
  when only drafts were rendered since the last final one (it said "none yet" for projects made with `sve make`).
  Measured on synthetic projects of each recipe: unboxing 24 → 22 lines, haul 26 → 21, talk 19 → 15,
  slideshow 9 → 12, a busy explainer 62 → 50.
- Slideshows: `photo.skip_duplicates` (`omitir_duplicadas`) shows only the sharpest of the photos that show the same
  scene in a row, and `photo.skip_blurred` (`omitir_borrosas`) leaves out clearly blurred ones (sharpness and lost
  fine detail, measured once per photo in `cache/photo_quality.json`). Both off by default; what was left out and
  why is in `plan.json` (`skipped_photos`), the log and `sve report`.
- Tests: the b-roll and check tests that render tiny synthetic videos use software x264 (`tests/software_encoder.py`;
  the hardware path keeps its own tests), about a quarter faster and steady when the GPU is busy.
- **Four graphic templates and diagram flows** (`docs/GRAPHICS.md`): `line_chart` (values over time; the line
  draws itself, points pop, the highlighted value is stamped; one or two series), `versus` (two things face to face,
  row by row, the better side checked and the winner crowned), `code` (a terminal or an editor where the lines are
  typed, with output and a marked line; theme font `mono`) and `screen` (a screenshot in a browser / phone frame
  that zooms to a region with a ring, or shows it in a loupe in the band the frame leaves empty). A `diagram`
  whose thing has two arrows out is laid out as a flow (branches and loops around; `layout: chain|flow`); chains
  draw exactly as before. Spanish names: `lineas`, `frente_a_frente`, `codigo`, `pantalla` and their keys.
  `domain/graphics/suggest.py` turns a sentence or data into these specs so the engine can choose them; `kit.caption`
  draws a subtitle line anywhere with the word being said marked. All are in the style proof.
- **The director reads sentences more carefully** (no setting; old recipes unchanged): a list needs the shape of
  one ("A, B y C", one join before the last item, no item opening like a clause), so a run of clauses is no
  longer drawn as a list; a bar is named by the thing measured ("Por semana", "La app", "Al mes") — a pronoun
  ("It", "Lo medí"), another figure ("Twenty a day") or a bare verb is not a name, and then the figure card is
  drawn instead of wrong bars; figures said in words of any size ("ciento sesenta y uno", "fifty-four"),
  thousands and millions ("17 mil apps" = 17000) and "un segundo" (a quantity with its unit); quotes with
  "dice / afirma / reportó / encontró que", "de acuerdo con", "says / reported / found that", "a study by X
  found that" — only from a named source. New scene actions take their subject and target from what is named
  ("borra las fotos" → the photos into the trash; "descargas … en el celular" → the cloud down to the phone).
  The icon question offers a shortlist (a question can no longer have more options than answer letters); a
  title that names nothing shows the topic's picture, the phone instead of the app (which read as a photo).
- `script.support_spread` (off by default): the notes of words said under a full-frame cutaway come in
  earlier, spread over the part said on camera, instead of being left out (+20 % notes on a real test plan).
  A word that says again what a sure note shows (its plural, the same illustration) is not asked about.
- `domain/flow.py`: a sentence describing a flow ("A manda B a C", "pasa de X a Y y luego a Z", "goes from X
  to Y") gives the ordered stops of a diagram (not wired to the director yet).
- **Sources analyzed side by side** (`analysis.jobs`, Spanish `trabajos`; `auto` = `render.jobs` / `$SVE_JOBS`,
  `1` = one after another): every source's 16 kHz wav is extracted first and Whisper transcribes them one after
  another on its own thread while the proxies and the picture / scene / sound analysis run. Results and cache
  files are the same as one at a time (a file listed twice is worked on once). 4 synthetic 30 s talking clips
  (`scripts/bench.py --scenario analyze`, M1 Pro, 3 runs each, alternated): 26.2 s → 18.4 s (−30 %).
- `transcription.engine` (Spanish `motor`): `faster-whisper` (default, unchanged), `mlx` (Whisper on the Apple
  GPU through mlx-whisper, `[apple]` extra) or `auto`. Same words contract; an engine that cannot run or fails
  falls back to faster-whisper; the analysis records which engine, model and device transcribed it
  (`transcription` in `<id>_analysis.json`) and `sve doctor` says which engine the settings pick. Transcripts
  stay cached per source: changing the engine never re-transcribes a finished project, and with `auto` a source
  analyzed again (`sve analyze --force`) keeps the engine its words came from. mlx stays opt-in: on a real 47 s
  Spanish recording (model `small`) its greedy decoding changed 9 % of the words and the script alignment found
  one sentence fewer, and it was 0.7–1.8× as fast as faster-whisper, not the 2× needed to adopt it.
- `scripts/bench.py --scenario analyze` (analysis and transcription time, engine / model / device recorded,
  `--engine`, `--analysis-jobs`) and `--scenario explainer75` (final render of a ~75 s explainer: a presenter-like
  recording, 6 full-frame graphics, subtitles). Both run only when named.
- `vision.naming` (default `clip`: names exactly as before): `frames` names each product from its frames
  with the highest product score, against the packaged vocabulary embedded with the image model's own text
  encoder; `decider` then lets the decider's local language model look at the best frame and pick among
  CLIP's `name_candidates` best names (new decider topic `product_name`; asking for it is enough, without
  the language model the CLIP names stand). On a labeled 8-minute unboxing (16 products): exact names
  3 → 8 (`frames`) → 10 (`decider`; 12 counting the right category), ≈4–5 s per product the first time,
  cached after. `products.json` keeps its format. Recommended for the unboxing and haul recipes when Ollama
  is installed.
- The decider's language model receives pictures larger than 960 pixels scaled down (a full-HD b-roll frame
  took ≈16 s a question).
- `sve make` goes further: a **remedy ladder** — a finding whose remedy did not hold gets the next one. A
  b-roll clip that freezes (or matches its search under `review.clip_match`, off by default) gets another
  clip, the next candidate of the same search (`_rejected` in the plan; `review.clip_tries`, 2), then ends
  where it stops, then a drawing of its sentence (the director's card, of a kind it has not had), then is
  removed; an engine card too long to read is shortened, then drawn another way, then removed. New findings:
  `face_out_of_frame` (the crop of a shot cuts the presenter's face: framed again, then plain framing),
  `text_too_short` (a plan text kept to the end of the next shot), plan texts outside the safe zone moved in,
  `music_covers_voice` (the music lowered by what was missing — a setting kept in `review.json` and listed
  under TO DO), `loudness_off`. A voice memo allows no camera time in the review either. `review.ladder:
  false` gives the remedies of before.
- `sve make` works for **every recipe** (talk, unboxing, haul, slideshow, vlog…) with the findings that apply
  to them; `sve plan` / `sve render` are unchanged. One run leaves one version folder: an attempt replaced by
  a later round of the same run is deleted (`review.keep_attempts: true` keeps them; folders from before the
  run are never touched). `sve make --short NAME` / `--shorts` also render the plan's shorts, each checked.
- `sve report`: who transcribed the words (SOURCES line), a SHORTS section (proposals with their why), the
  breaths lowered and the music levels of the latest render, how products are named and how many names are
  unsure, composed music (preset, tempo, key, sections); still one screen. `sve check` reviews the cuts of a
  composed track against the composer's own beat grid.
- `adapters/system/fonts.font_file_exact`: the exact font lookup (no fallback) is public; the graphics
  renderer uses it.
- Hooks for packs that draw places: a template's `scenery()` may draw a place instead of the theme's stage; a
  pack's `backdrop` element is drawn as the picture of a voice memo; `dresser` / `dress()` let a pack complete
  the graphic chosen for a sentence from the whole sentence; `SceneAction.arrange()` / `play()` put a scene's
  action in any box. Without a pack nothing changes.

### Fixed
- `sve check` with music: cuts off the beat are a warning only when the edit puts cuts on the beat
  (`music.cuts_on_beat` / `align: exact` / shots with `beats`); a silence inside a composed track's own
  silence is by design up to `check.composed_silence_max_sec` (1.5 s); a loudness jump where the voice stem
  shows speech starting after a pause filled by music is not flagged. A composed-music explainer rehearsal:
  3 warnings → 0, with a dropout elsewhere or a long gap still reported.
- A script sentence whose numbers are spelled out ("a cincuenta y cuatro") is found in a recording whose
  transcription writes digits ("a 54"), and the other way round: numbers are matched by value, as one word
  however they are written ("ciento sesenta y un" = "161", "17 mil" = "17.000" = "17,000", "2,5" = "2.5",
  "161Mbps", "54%"; Spanish and English), a different number never matches, a lone "un / one" stands for "1"
  only when the other side says 1, and the written words share the time of the one word heard (subtitles,
  notes and cut points stay right). The number parser moved from the director to `domain/numbers.py`
  (its figures are read exactly as before). A real rehearsal: a key sentence was reported missing; now
  found at 100 %, and two others went from 75–77 % to 92–100 %.
- Subtitles (both styles and the .srt) no longer lose the first word of a sentence that starts under a
  transition: a word heard under a dissolve now goes to the shot it is heard in, split at the transition's middle
  only when both shots play that same moment of the recording (so nothing is written twice). Before, every word
  starting inside the entry transition was dropped — with the explainer's 0.2 s dissolves, the first word of
  most sentences after a cut (a real voice memo: 6 of 191 words lost → 0; a real presenter: 3 of 116 → 0).
  The audio was never affected.
- Landscape renders: subtitles are raised into the safe zone `sve check` measures (a real 43 s explainer at
  1920×1080: 13 safe-zone warnings → 0).
- A full-frame clip held under the next one while that one fades in now stays on screen with FFmpeg 7 too
  (the overlay repeats its last frame — `eof_action=repeat` — instead of `tpad`, which FFmpeg 7 ignored there:
  one frame of the presenter showed through).
- A script sentence no longer begins or ends inside a stretch of speech: words said right against its edges
  that the transcription split or misheard are kept, so no word is cut in half.
- Illustrations and scene actions are read from whole words only: a label with no word that names an
  illustration has none (no more picture from a piece of a word), punctuation around a word no longer hides it
  (`celular.`), and `tus`/`your`-style words never pick the person. A scene's verb is read by its forms:
  negated verbs (`no tienes que limpiarlo`, `you don't have to clean it`, `sin cerrarla`) and look-alikes
  (`abiertas`, `abril`, `cuesta`, `tarde`, `trabajar` read as `freeze`, `quite`) no longer trigger an action;
  `cargar` without battery words is loading (`wait`) and `save` without them is `store`.
- `lower_third` in a landscape frame sat on the subtitles (0.72–0.82·H against subtitles from 0.77·H): it now
  ends at 0.74·H; vertical and square frames are unchanged.
- A b-roll clip the language model turned down on the second try was downloaded again by the next `sve
  broll`: it is now kept in `cache/footage_rejected.json` too. `sve broll`, `sve view` and `sve make` place
  a graphic that names a project-relative picture as the render does.
- One or two frames of the presenter showed between two full-frame cutaways in a row: clips are now
  laid on the frame grid and hold their last frame to the end of their window.
- `sve check <project>` without `--version` checks the most recently rendered version, draft or variant included
  (it failed with "Version folder not found: …/v1" when only drafts existed), skips failed renders and says
  which version it checked.
- `credits.txt` (the video's description) is written in the project's language (Spanish by default) and the
  author is shortened (a commons' "Name derivative work of / …" keeps the name); `credits.json` keeps it whole.

## [0.5.1] - 2026-11-04

Measured with `scripts/bench.py` on a 10-CPU Apple M1 Pro (16 GB), FFmpeg 9.0.2, Python 3.13; median
of 3 runs after a warm-up. Changes that did not pass their criteria were left out (see "Not adopted").

| scenario | 0.5.0 (s) | 0.5.1 (s) | change | shot stage | finish stage | max RSS (MB) |
|---|---:|---:|---:|---:|---:|---:|
| `vertical60` (60 s, 4K HEVC 30 / 60 fps) | 128.8 | 101.2 | −21.4 % | −25.6 % | −13.8 % | 2625 → 3066 |
| `slideshow600` (10 min of photos) | 493.5 | 472.0 | −4.3 % | −3.9 % | −4.2 % | 2862 → 2896 |

### Changed
- Shot segments apply speed and the output frame rate before any scaling: the frames a 60 fps source
  drops are no longer scaled from 4K, tone-mapped, corrected and zoomed. 38–44 % faster per 60 fps 4K
  shot, no change at 30 fps; the segment is identical for 30 / 60 fps sources at speed 1 (a fraction
  of a frame apart otherwise, because the zoom is evaluated at the output frame's time).
  `SEGMENT_VERSION` 6: cached segments are rebuilt once.
- `render.jobs: auto` is now half the CPUs between 1 and 3 (was 1–4). On `vertical60`:

  | jobs | wall (s) | vs 1 job | max RSS (GB) |
  |---|---|---|---|
  | 1 | 148.2 | — | 2.70 |
  | 2 | 124.3 | −16.1 % | 2.66 |
  | 3 | 122.6 | −17.3 % | 2.28 |
  | 4 (0.5.0's auto here) | 128.8 | −13.1 % | 2.63 |

- Audio mastering encodes only the AAC in each loudness pass and muxes the video once at the end
  (`-c copy -movflags +faststart`); `render.long_master_sec` is gone (it is ignored if set).
- Draft renders encode photo and drawn shots (polaroid, collage, text cards) with the draft settings
  (ultrafast, CRF 22) like video shots; `draft` is part of their cache signature.
- Temporary file names and atomic publishing are shared (`adapters/files/atomic.py`); the Real-ESRGAN
  JPEG and the CLIP embedding cache use them too.
- `scripts/bench.py` decodes its subprocess output as UTF-8.
- Scene times are read through PySceneDetect 0.7's `seconds` property (`get_seconds()` is deprecated
  there; 0.6 still works).

### Fixed
- Zooms grew from the top-left corner: the subject drifted down and right, and `focus_x` / `focus_y`
  and the shake did nothing while a zoom was running (since before 0.4.0). The zoomed frame is now
  padded onto a fixed canvas and cropped about the focus point. Same speed and sharpness (Laplacian
  variance within −2 %); shots with a zoom look different (better framed) than in 0.5.0 (SSIM(Y)
  0.87–0.89 against its off-centre output), and a shake now moves the frame during a zoom too.
- OpenCV readers and scene detection open videos in folders with non-ASCII names when OpenCV cannot
  open the path itself (some Windows builds): the file is handed to OpenCV as a stream.

### Documentation
- ARCHITECTURE: hardware backends (NVENC, VAAPI, Quick Sync, VideoToolbox), the `auto` order,
  `SVE_HWACCEL`, `SVE_VAAPI_DEVICE`.
- PLAN_FORMAT: `vision.device` accepts `auto`; `enhance.device: auto` = CUDA → MPS → CPU; where the
  Real-ESRGAN model is looked up.

### Not adopted (measured)
Per 4K shot, relative to 0.5.0's filters (A/C/D 60 fps sources, B/E 30 fps):

| change | time | sharpness (Laplacian var.) | SSIM(Y) | why not |
|---|---|---|---|---|
| `cas` after the zoom (M4) | −17 to −23 % | +25 to +34 % | 0.988–0.998 | below the 25 % bar; sharpness off by far more than ±5 % |
| `perspective` zoom (M2) | +1 to +18 % | −30 to −44 % | 0.875–0.893 | slower and blurrier |
| `perspective` zoom, input counter (M3) | +12 to +38 % | −19 to −35 % | 0.872–0.893 | slower and blurrier |
| `zoompan` | — | — | — | whole-pixel steps (visible stair-stepping) and blur |
| fps-first + M3 + M4 | −30 to +23 % | −15 to +4 % | 0.865–0.891 | slower at 30 fps, SSIM |

Intermediate preset `fast` → `veryfast` (CRF 12, shot segments, photo / drawn shots and long-render
chunks): final export −9.6 % (`vertical60`, 101.2 → 91.5 s) and −9.7 % (`slideshow600`, 472.0 →
426.4 s), below the 10 % bar, and the final export moved by more than 0.001 SSIM (SSIM(Y) between the two
exports 0.9930 and 0.9979). Kept `fast`.

### Not tested
- FFmpeg 7.x and 8.1 locally (only 9.0.2 installed here; CI covers 8.1 on Windows).
- NVENC, VAAPI and Quick Sync on real GPUs.
- Windows other than through CI.

## [0.5.0] - 2026-11-04

### Added
- Windows 10 / 11 support: FFmpeg and Rubber Band are found on the `PATH` (`ffmpeg.exe`), fonts in
  `%WINDIR%\Fonts` and `%LOCALAPPDATA%\Microsoft\Windows\Fonts` (Arial / Segoe UI fallbacks, Segoe UI
  Emoji), caches in `%LOCALAPPDATA%\social_video_editor` (`XDG_CACHE_HOME` still wins). A missing FFmpeg
  is a clear error with install hints.
- CI job on `windows-latest` (Python 3.12, FFmpeg 8.1): ruff, the full test suite and the CLI with
  redirected (cp1252) output.
- Parallel rendering: video and photo shots of the same dependency wave are encoded at the same time
  (`render.jobs`, default `auto` = half the CPUs, 1–4; `SVE_JOBS` overrides it). Polaroid and collage
  shots stay serial. Output is identical for any number of jobs (decoded frames compared in tests);
  the speed-up has not been benchmarked yet.
- Hardware acceleration for analysis proxies and drafts: NVENC, VAAPI and Quick Sync besides
  VideoToolbox, chosen after a one-frame test encode, with fallback to software (`SVE_HWACCEL`,
  `SVE_VAAPI_DEVICE`). The final export stays libx264. Untested on real GPUs.
- `scripts/bench.py`: render benchmark on synthetic 4K HEVC footage (60 s vertical, 10 min slideshow,
  `--quick`), with `--repeat` and `--compare`; helpers shared with `make_demo.py` in `scripts/_synth.py`.
- numba's compiled code is cached in the user cache folder (`NUMBA_CACHE_DIR`): the first song analysis
  of a process took 13 s without it and ~3 s with it.
- Torch models (Real-ESRGAN, and CLIP with `device: auto`) pick CUDA, then MPS, then CPU.

### Changed
- Every path inside an FFmpeg filter (LUTs) or concat list is escaped in one place, so drive letters,
  quotes, colons and spaces work.
- FFmpeg / ffprobe / yt-dlp / Whisper output is decoded as UTF-8; log lines and the console never crash
  on a legacy code page.
- Temporary files have unique names and are published with an atomic replace; failed render folders
  get a free name and survive Windows file locks.

### Fixed
- FFmpeg 7.x could abort a chunked (long) render with "Assertion best_input >= 0 failed": each chunk's
  graph now ends at the chunk border by itself instead of being cut by the output (~2% of runs on 7.1.1
  under load before; the test that hit it: 0/60 runs after); the runner also retries that abort up
  to twice.
- FFmpeg 8.1 could hang forever in `encode_frames` when the encoder failed while frames were piped in;
  a watchdog now stops it and reports FFmpeg's error.
- A path with `'` silently broke a LUT filter on every OS; a `C:\…` path broke it on Windows.
- Missing fonts no longer fall back to Pillow's tiny bitmap font.

## [0.4.0] - 2026-11-03

### Added
- Linux support: fonts are found in the Linux font folders (`~/.local/share/fonts`, `~/.fonts`,
  `/usr/local/share/fonts`, `/usr/share/fonts`, sub-folders included, case-insensitive names); a
  missing font falls back to an installed bold sans-serif; color emoji use Noto Color Emoji when
  Apple Color Emoji is not there, and are left out (no crash) when no emoji font is installed.
- Docker image: Python 3.12, FFmpeg 7, Rubber Band, OpenCV's system libraries and the default fonts;
  entry point `python -m social_video_editor`, runs as an unprivileged user, `/workspace` mount.
- CI workflow: ruff, the full test suite on Python 3.11 and 3.12 with FFmpeg 7.1 (Debian 13), and a
  Docker build with a smoke test.
- ruff configuration in `pyproject.toml`; `ruff` added to the `dev` extra.
- `SVE_DECODER_THREADS` environment variable: decoder threads for shot sources (a number, or
  `0` / `auto` for FFmpeg's default).
- AutoMix settings `short_loud_db` and `short_search` for short crossfades.
- `scripts/make_demo.py`: renders the README demo GIFs from synthetic media only.
- README: CI badge, Demo, Design decisions, Roadmap and Docker sections; this changelog.

### Changed
- AutoMix short (not beat-matched) crossfades pick their points on the songs' level envelopes: the
  outgoing song leaves at its last loud phrase end, the incoming one enters on its first loud
  downbeat (quiet intros are skipped). Their make-up gain follows the BS.1770 momentary loudness of
  the rendered overlap, is re-measured after the limiter and is slew-limited. Cached AutoMix plans
  and mixes are rebuilt once (new plan and render versions).
- `sve recipes` shows each recipe's first meaningful header line instead of a decorative rule.
- The package `__version__` matches `pyproject.toml` again (it still said 0.2.0).

### Fixed
- FFmpeg 7.1: segment joins reset timestamps before `fps` (7.1's `xfade` rejects inputs without a
  frame rate), and audio mastering allows up to 6 passes (7.1's AAC encoder overshoots the true peak
  more).
- Shot rendering could hang forever on FFmpeg 7.0 – 8.0 when the source decoder used 5 or more
  frame threads (FFmpeg's default on 4+ cores) while the audio chain denoised and padded. On those
  versions, and when the version is unknown, shot sources decode with 2 threads; FFmpeg 8.1 and
  newer keep FFmpeg's default.
- Test collection no longer imports torch: the Real-ESRGAN availability check looks for spandrel and
  torch without importing them, and a broken install falls back to Lanczos when it is used.
- The CLIP readiness test no longer needs the `vision` extra.

## [0.3.0] - 2026-11-02

### Added
- `sve report` (alias `informe`): one-screen project summary, `--json` for agents.
- `sve check` (alias `verificar`): loudness, true peak, clipping, silences, cut jumps, stem
  balance, typing density, harshness, black / frozen frames, beat deviation and safe-zone text
  boxes; writes `check.json` and short `listen/` snippets (`--out` to write elsewhere). Renders
  write music / original / sfx stems and text box positions for it.
- Tempo disambiguation (T/2, T, 2T scored by pulse clarity) with `music.bpm` and
  `music.tempo_factor` overrides.
- Varied typing sound: seeded per-keystroke pitch, level and timing.
- Local CLIP product recognition (`vision` extra): `sve products` (alias `productos`),
  `search.text` to find a shot by description, product-based unboxing plans
  (`vision.product_plan`) and an opt-in product criterion for search (`vision.product_search`).
- Landscape output (`landscape` / `horizontal`, 1920×1080) with orientation-aware safe zones;
  text and margins scale with the short side, so vertical output is unchanged.
- Photo slideshows: image files or folders as sources in EXIF capture order (orientation applied),
  a `photo` shot with sub-pixel Ken Burns motion, blurred-background framing, optional warmth /
  vignette and `photo.auto_tone`; a `slideshow` recipe.
- `sve enhance` (alias `mejorar`): Real-ESRGAN x4 upscaling (`enhance` extra) with a Lanczos
  fallback; cached copies, originals never modified.
- `music.playlist` with AutoMix: loudness matching, silence / tail trimming, phrase-aligned out and
  in points, beat-matched tail stretch when tempos are close, equal-power crossfade with bass swap.
  `photo.fit_to_music` puts photo changes on beats and song boundaries.
- Long renders: chunked compose with bounded memory, block-wise audio checks, optional stems,
  `output.fade_in` / `output.fade_out`, exact audio / video length.
- Documentation: README, ARCHITECTURE, PLAN_FORMAT, RESEARCH, CONTRIBUTING; MIT license.

### Changed
- Mastering shares one ebur128 (BS.1770) measurement with `sve check`, with a gain cap, an
  always-on true-peak limiter, post-encode verification and a non-convergence warning.
- Polaroid and collage shots play the continuing source audio at −6 dB.
- Typing clicks are thinned to `sfx.typing_max_per_sec` (16).
- The original beat grid is kept when the detected tempo is confirmed, so existing projects keep
  their cut times.

### Fixed
- Short renders landing louder than the loudness target.
- Source cache ids include a hash of path, size and mtime (no collisions between same-named files).
- Any render failure marks the version folder as failed.
- Probe falls back to `r_frame_rate`, then 30 fps.
- Group / Sequence durations account for transition overlaps.
- `encode_frames` cleans up FFmpeg and surfaces its errors.

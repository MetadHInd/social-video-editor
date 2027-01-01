# Plan, project and recipe reference

Three files describe a video:

| File | Who writes it | What it holds |
|---|---|---|
| `projects/<name>/project.yaml` | `sve new`, then you | Name, recipe, sources (story order), settings that override the recipe. |
| `projects/<name>/plan.json` | `sve plan`, then you / an agent | The edit: shots and texts. |
| `recipes/<recipe>.yaml` | packaged, or your own in `<workspace>/recipes/` | Defaults per video type. |

All keys below are the **English canonical names**. Files written by earlier versions with
Spanish keys (`proyecto.yaml`, `tomas`, `textos`, `ajustes`, `ritmo`…) are still read: every alias
is listed in [LEGACY_KEYS.md](LEGACY_KEYS.md).

---

## project.yaml

```yaml
name: my_video                 # default: the folder name
recipe: unboxing               # default: base
sources:                       # story order; a string or {path: …}; ~ is expanded; relative: from this file's folder; must exist
  - ~/clips/opening.mov
  - path: ~/clips/reveal.mov
settings:                      # optional: any recipe key (see below), deep-merged on top of the recipe
  language: en
  hook: {text: "Was it worth it? 👀"}
  music: {file: "music/My Track.mp3", start_at: auto}
```

Sources are referred to by their **index** (0, 1, …) in `plan.json`.

---

## plan.json

```json
{
  "note": "free text",
  "shots": [ … ],
  "texts": [ … ],
  "extra_candidates": [ … ],
  "cutaways": [ … ],
  "sentences": [ … ]
}
```

- **Shot times** (`start`, `end`) are seconds **inside the source**.
- **Text times** are seconds of the **final video**, unless the text is anchored to a shot.
- Shot indices (`from_shot`, `from_shots`, `shot`, `until_shot`) are **0-based** positions in
  `shots`.
- `extra_candidates` (written by `sve plan`) are good moments that were not used — handy to swap a
  shot. They are not rendered.
- `cutaways` (pictures over the main track while its sound goes on) and `sentences` (the script
  sentences found in the recording) are described in [Scripts and cutaways](#scripts-and-cutaways-the-explainer-recipe).
- `sve plan --force` keeps the previous plan as `plan_previous.json`. Each render copies the plan
  it actually used (search windows resolved, beat-aligned times) to `vN/plan_used.json`.

### Shots

Every shot has a `type` (default `video`). Common keys:

| Key | Type | Default | Meaning |
|---|---|---|---|
| `type` | `video` \| `polaroid` \| `collage` \| `photo` \| `graphic` | `video` | Kind of shot. |
| `transition` | name | `cut` | How the shot **enters** (see catalog). Ignored on the first shot. |
| `role` | text | — | Free label shown by `view` / `report` and in `summary.json`. The planner uses `hook`, `story`, `reveal`; others in use: `opening`, `product`, `star`, `outro`. |
| `beats` | int | — | Make the shot last exactly N music beats. If **any** shot has `beats`, every cut is placed exactly on a beat (shots without it get the nearest whole number of beats). |
| `group` | text | — | Consecutive shots with the same label form a `Group` (shown in `view` / `report`). |
| `note` | text | — | Free text (the planner stores what is said in the shot). |
| `score`, `peak`, `voice` | — | — | Informational, written by the planner. |

**Video shots** (`type: video`):

| Key | Type | Default | Meaning |
|---|---|---|---|
| `source` | int | required | Index of the source clip. |
| `start`, `end` | seconds | required unless `search` | Window inside the source. |
| `search` | object | — | Let the engine pick the window at render time: `{"range": [a, b], "dur": 1.8, "criterion": "product"}`. `range` defaults to the whole source, `dur` to 1.8 s. `criterion`: `product` (sharp, colorful, still image) or `action` (motion + loudness); with `vision.product_search: true` the `product` criterion is scored by the CLIP model. `text` (e.g. `{"text": "phone case", "range": [40, 60]}`) picks the window that best matches a description using the vision model whenever it is available (otherwise the `product` heuristic, with a warning). Recomputed on every render; the resolved window is kept as `_searched` in `plan_used.json`. |
| `speed` | float | `1.0` | Playback speed (audio is time-stretched). |
| `pause_cut` | bool | `false` | Written by the planner on a piece that continues the previous one after a shortened pause: its cut is never moved to the beat (`music.cuts_on_beat`). |
| `continuous` | bool | `false` | With beat alignment: start exactly where the previous shot (same source) ended — for fast→slow ramps. |
| `effects` | list | `[]` | Camera effects (see below). |
| `freeze` | seconds | `0` | Hold the last frame this long (adds to the duration). |
| `zoom` | float | `1.0` | Base zoom factor. |
| `focus_x`, `focus_y` | 0–1 | `framing.focus_x/y` | Where to center the crop (0 = left/top). |
| `color` | object | — | Per-shot overrides of the `color` settings (e.g. `{"saturation": 1.2}`). |
| `volume_db` | dB | `0` | Gain of the shot's own audio. |
| `mute` | bool | `false` | Silence the shot's own audio. |

**Polaroid** (`type: polaroid`) — the last frame of another shot drops in as an instant photo
with a flash and a shutter sound:

| Key | Default | Meaning |
|---|---|---|
| `from_shot` | required | Shot whose last frame is used. |
| `text` | `""` | Hand-written caption under the photo (`polaroid.font`). |
| `tilt` | `-4` | Final rotation in degrees. |
| `dur` | `0.6 × beats` (beats default 2) | Duration in seconds (set automatically with beat alignment). |

**Collage** (`type: collage`) — frames of several shots pop in on the beat over a blurred background:

| Key | Default | Meaning |
|---|---|---|
| `from_shots` | required | Shots to take a frame from (the frame at 55 % of each). |
| `background_from` | last of `from_shots` | Shot whose last frame, softened, is the background. |
| `columns` | `collage.columns` (4) | Grid columns. |
| `subdivision` | `collage.subdivision` (2) | Photos appear every 1/N beat. |
| `dur` | `0.6 × beats` | Duration in seconds. |

**Graphic** (`type: graphic`) — an animated graphic drawn from data (needs the `graphics` extra):

```json
{"type": "graphic", "template": "bars", "title": "Battery to open an app",
 "data": "Cold start:100, Asleep:20", "unit": "%", "dur": 3.5}
```

| Key | Default | Meaning |
|---|---|---|
| `template` | required | `title`, `bars`, `number`, `product_card`, `headline`, `list`, `diagram`, `line_chart`, `versus`, `code`, `screen`, `scene` or `lower_third` (or one a pack adds). A file a graphic names (`image` of `screen` / `product_card`) is relative to the project folder, like a photo's. |
| *the template's keys* | — | What it shows: every template and its keys are in [GRAPHICS.md](GRAPHICS.md). |
| `dur` | the template's (2.2–5 s) | Seconds on screen. |
| `caption` | — | What is being said, drawn in the narration box under the graphic. |
| `camera` | the theme's (`auto`) | Camera move: `push`, `pull`, `pan`, `tilt`, `orbit`, `reveal`, `none`. Not for graphics drawn over the video. |
| `backdrop` / `backdrop_query` | none | Real footage behind the graphic: a file, `footage`, `none`, `{footage: file, start, focus_x, focus_y}` or `{broll: "query"}` / words for `sve broll` to find it. See [GRAPHICS.md](GRAPHICS.md#real-footage-behind-a-graphic). |
| `camera_amount` | `1` | How far the camera goes (0 = still, 4 = the most). |

A graphic shot is silent; its whoosh and pops go to the sound-effects track. Its look comes from the
`graphics` settings: `pack` (a channel's look, `<workspace>/packs/<name>/`), `theme` (overrides) and `backdrop`
(`footage`: real footage under every graphic that says nothing; or a file; `null` = none).
Preview one without rendering: `sve graphic <project> --shot N`.

### Transitions

| Name | Duration | Sound |
|---|---|---|
| `cut` | 0 | — |
| `fade` | 0.35 s (fixed) | — |
| `soft_cut` | 0.12 s (fixed) | — (near-invisible crossfade; the planner uses it for shortened pauses) |
| `dissolve` | 0.2 s (fixed) | — (short crossfade; the explainer joins its camera shots with it) |
| `fade_black` | 0.4 s (fixed) | — |
| `flash` | `transitions.duration` | flash |
| `zoom`, `whip`, `slide_up`, `slide_left` | `transitions.duration` | whoosh |
| `circle` | 0.35 s (fixed) | whoosh |
| `pixel`, `blur` | 0.3 s (fixed) | — |
| `radial`, `curtain` | 0.3 s (fixed) | whoosh |
| `soft_slide`, `soft_zoom` | 0.8 s (fixed) | — |
| `wipe_circle` | 0.7 s (fixed) | whoosh |
| `crystal` | 0.9 s (fixed) | flash (a glassy chime) |
| `through`, `out_of` | 0.8 s (fixed) | whoosh |
| `follow` | 0.9 s (fixed) | whoosh |
| `glide` | 0.7 s (fixed) | whoosh |

"Fixed" transitions ignore `transitions.duration`. A transition is never longer than half of
either shot it joins.

**Drawn transitions** connect a picture with the next one. The engine paints them itself, between any two
full-frame pictures (graphic, clip, photo, presenter) in any shape of frame:

- `wipe_circle`: a circle opens and the next picture is inside. It opens from what the outgoing picture is about: the
  subject of a graphic, the presenter's face, else the centre.
- `crystal`: the picture breaks into a few large facets that turn and slide away over the next one.
- `through`: the camera goes into a screen or window of the outgoing graphic and the next picture is what was in it: the screen goes blank first, so two texts are never read on it.
  `out_of` is its reverse: the picture shrinks into the screen of the graphic that comes in. A graphic says where its
  screen is ([GRAPHICS.md](GRAPHICS.md#links-with-the-next-picture)); by default, the largest photo or capture it shows.
  When that screen and the frame have clearly different shapes (a phone in a wide frame, a laptop in a vertical one), the
  next picture stays inside the screen until its edges have left the frame, and the words of the graphic that comes in
  wait until they almost have (less in a graphic too short to read them after). A screen narrower than 1/13 of the frame is too small to go into: a `wipe_circle` opens from
  it instead, and the log says so.
- `follow`: a dot leaves the graphic, the camera goes after it over the edge, and it lands on what the next one is about.
  It goes to the right unless it starts at another edge.
- `glide`: the camera slides to what is next to it, with weight and a soft edge. `through`, `out_of` and
  `follow` become this one when they have nothing to go into or after.

`transition_at` on the shot or cutaway that comes in says the place instead: `"0.5, 0.3"` (a point) or
`"0.2, 0.1, 0.6, 0.4"` (x, y, width, height of an area), in shares of the frame. None of them darkens or lights up the
whole frame. With less than 0.3 s for it, and in a cutaway that changes just when the shots under it do so with a drawn
transition of their own, the plain dissolve is used (the second one is said in the log). A photo or a clip goes on moving
under the change; one that is over holds its last frame. Between two graphics joined by one, the words of the
first fade before the pictures move, so two titles are never read at once.

### Effects (`effects` list of a video shot)

| Effect | Parameters (default) | What it does |
|---|---|---|
| `zoom_punch` | `t` (0), `scale` (`effects.zoom_scale`, 1.12) | Sudden zoom-in. At `t` = 0 the shot starts zoomed in and settles. |
| `push_in` | `amount` (0.06) | Slow zoom-in over the whole shot (replaces the automatic `framing.slow_push`). |
| `pull_out` | `amount` (0.06) | Slow zoom-out. |
| `shake` | `t` (0), `dur` (0.3), `amplitude` (14 px) | Short shake. |
| `flash` | `t` (0) | Brief white flash. |
| `freeze` | `seconds` (0.6) | Freeze the last frame (like the shot key `freeze`). |
| `beat_pulse` | `amount` (`effects.pulse_amount`) | Small zoom on each music beat inside the shot (needs beat alignment). |

### Texts

```json
{"text": "Was it worth it? 👀", "start": 0, "end": 2.4, "style": "hook"}
{"text": "Earrings", "description": "pastel colors ✨", "shot": 3, "style": "card"}
{"text": "1/12", "shot": 3, "until_shot": 5, "style": "counter"}
```

| Key | Default | Meaning |
|---|---|---|
| `text` | required | The text (emoji allowed). |
| `style` | `simple` | A style from `texts.styles`: `hook`, `label`, `card`, `counter`, `price`, `cta`, `simple` or your own. |
| `start`, `end` | — | Final-video seconds; with `shot`, seconds **relative to that shot** (`start` default 0, `end` default the shot's duration). |
| `shot` | — | Anchor the text to a shot. It appears after the shot's entry transition and leaves before the next one. |
| `until_shot` | `shot` | Keep the text on screen until the end of this later shot. |
| `description` | — | Second line typed below the title once the title is done (`desc_font`, `desc_size`, `desc_color`). |
| `animation` | style's | `typewriter`, `pop` or `none`. |
| `speed` | style's (30) | Letters per second when typing (raised automatically so typing ends with ≥ 25 % of the time left to read). |
| `pop` | `true` | `false` = no pop-in scale animation. |
| `sound` | `true` | `false` = no pop sound when it appears. |
| `sfx` | — | Extra sound effect at its start: `whoosh`, `pop`, `flash`, `keystroke`, `shutter`. |
| `size`, `color`, `background`, `x`, `y`, `uppercase`, `max_width`, `font`, `desc_font`, `desc_color` | style's | Per-text style overrides. |

Texts that end up with zero length (e.g. past the end of the video) are dropped. When the video has
no speech, the `.srt` file contains the plan texts.

---

## Recipe and settings keys

Layering: `base.yaml` → `<recipe>.yaml` → `project.yaml settings` (deep merge: only what you write
changes). A value written as `{es: …, en: …}` is resolved by `language`. Defaults below are from
[`base.yaml`](../src/social_video_editor/recipes/base.yaml), which also comments every key.

### Top level

| Key | Default | Meaning |
|---|---|---|
| `language` | `es` | `es` \| `en`: Whisper language, localized defaults, version-folder and file names (see the README). |

### `output`, `duration`, `pacing`

| Key | Default | Meaning |
|---|---|---|
| `output.width` / `height` / `fps` | 1080 / 1920 / 30 | Output size (profiles override width/height). |
| `output.platform` | `null` | `tiktok` \| `reels` \| `shorts` \| `youtube`: where the video is published. `sve check` applies its length limits (table in "`sve check`: length and platforms"). `sve render --profile` with one of those names sets it, and so does the automatic vertical short of a landscape project (`shorts`, unless the project says `tiktok` or `reels`). |
| `output.fade_in` / `fade_out` | 0 / 0 | Seconds of fade from black at the start / to black at the end of the whole video (0 = off; the `slideshow` recipe uses 1.5 / 3.0). The fade-out reaches black on the last frame, at the very end of the audio; applied in the final pass (no extra encode). With `photo.fit_to_music` the last photo is fully on screen before the fade-out starts. `sve check` does not report these fades as black frames. |
| `duration.target` | 30 | Seconds the planner aims for. |
| `duration.max` | 60 | Hard maximum for the planner. A render over it is a warning of `sve check`. |
| `duration.strict` | `false` | `true` = a render over `duration.max` is an error of `sve check`, not a warning. |
| `pacing.shot_min` | 0.8 | Shortest shot (s). |
| `pacing.shot_max` | 3.2 | Longest shot without speech (s). |
| `pacing.phrase_max` | 5.0 | With speech, a shot may grow until the phrase ends, up to this. |
| `pacing.min_gap` | 0.6 | Minimum separation between two shots of the same source. |
| `pacing.speed_without_voice` | 1.0 | Speed of shots without speech (e.g. 1.2). |

### `hook`

| Key | Default | Meaning |
|---|---|---|
| `strategy` | `teaser` | `teaser` = open with the best moment, then tell the story; `start` = begin at the beginning. |
| `duration` | 1.6 | Seconds of the teaser. |
| `text` | `null` | If set, the planner adds it as a `hook`-style text at 0 s. |
| `text_duration` | `null` | Seconds the hook text stays on screen (`null` = only during the hook). |
| `transition` | `flash` | Transition from the hook to the story. |

### `cta`

| Key | Default | Meaning |
|---|---|---|
| `text` | `null` | Closing call to action added by the product plan (style `cta`), e.g. `"Link in bio 💕"`. |
| `duration` | 6 | Seconds at the end of the video it covers (rounded to whole shots). |

### `selection`, `analysis`, `transcription`

| Key | Default | Meaning |
|---|---|---|
| `selection.weights.motion` / `audio` / `peaks` / `voice` / `keywords` / `sharpness` / `color` | 1.0 / 0.7 / 0.8 / 1.0 / 2.0 / 0.6 / 0.4 | Weights of the per-instant score. |
| `selection.keywords` | `{es: [], en: []}` | Words that boost a moment when said (recipes fill them). |
| `selection.min_brightness` | 0.12 | Darker samples are penalized. |
| `selection.blur_percentile` | 12 | The blurriest N % are penalized. |
| `selection.use_all_sources` | true | Take the best moment of every source. |
| `selection.coverage` | 8 | Split the footage in N parts and take the best of each (0 = off). |
| `analysis.samples_per_sec` | 4 | Image samples per second. |
| `analysis.scene_threshold` | 27 | PySceneDetect content threshold. |
| `analysis.jobs` | `auto` | Sources prepared and analyzed at once: `auto` (= `render.jobs` / `$SVE_JOBS`) or 1–16 (1 = one after another). The wavs are extracted first and Whisper transcribes them one source at a time while proxies and picture analysis run. |
| `transcription.model` | `small` | faster-whisper model (`tiny` … `large-v3`). |
| `transcription.language` | `null` | `null` = follow `language`. |
| `transcription.context` | `""` | Names, brands and words to expect (text or a list): Whisper's initial prompt. Changing it transcribes the cached sources again (only the words are redone). An analysis cached before the context was recorded is not transcribed again: its words are kept (logged when there is a context) and `sve analyze <project> --force` redoes them. The current context is recorded in it, so later changes are noticed — except in a cache of the old Spanish format, which is never saved just for this. |
| `transcription.replace` | `{}` | What is heard → what to write, e.g. `{"acmi flow": AcmeFlow}`. Whole words only (`acmi` never touches `acmity` or `acmi-style`), whatever their case and accents (`ñ` is its own letter), one or several on either side; punctuation around them is kept, the longest match wins and a result is never replaced again. When two layers (recipe, project, `--replace`) hear the same, also with another case or accents, the later one wins. With as many words as before, each keeps its times; otherwise the span is shared out by word length, at least 0.04 s each (equal parts when the span is too short for that). Applied before anything uses the words: subtitles, `.srt`, script matching, keywords. Changing it needs no new transcription (the words as heard are kept in the analysis); sentences already in `plan.json` change when the plan is made again. |
| `transcription.vad_pad_ms` | `null` | Milliseconds of sound kept before and after every stretch of speech by the voice filter (0–3000; `null` = its default, 400). It changes how much sound is kept around speech; try other values, also 0, when a first or last word is lost. Changing it transcribes the cached sources again. |
| `transcription.min_probability` | 0.35 | Words below this probability are dropped (voice activity detection is always on). |
| `transcription.engine` | `faster-whisper` | Who runs Whisper: `faster-whisper` (CPU), `mlx` (Apple GPU, the `[apple]` extra; opt-in: measured not faster enough and less accurate on real speech) or `auto` (mlx when installed on Apple Silicon). A failing engine falls back to faster-whisper. The analysis records `transcription: {engine, model, device}` (`sve report` names it on the SOURCES line); cached transcripts are never redone because the engine changed, and with `auto` a source analyzed again keeps the engine it had. |

### `color`, `framing`

| Key | Default | Meaning |
|---|---|---|
| `color.auto` | true | Automatic correction per shot. |
| `color.hdr_white` | 0.62 | HLG → SDR white level of the generated LUT. |
| `color.levels` | true | Stretch blacks/whites. |
| `color.white_balance` | 0.5 | 0 = untouched, 1 = fully neutral. |
| `color.target_luma` | 0.47 | Mean brightness every shot is brought to. |
| `color.gamma_min` / `gamma_max` | 0.8 / 1.5 | Limits of the brightness correction. |
| `color.contrast` / `saturation` / `vibrance` | 1.05 / 1.10 / 0.12 | Creative look. |
| `color.temperature` | `null` | Kelvin, e.g. 6000 = warmer. |
| `color.reference` | `null` | A video whose look to copy (path, relative to the project or the workspace). `render` measures ~24 frames of it and brings every shot to its brightness, black/white points, saturation and color cast (replaces the automatic levels/white balance/exposure). |
| `color.reference_strength` | 1.0 | 0…1: how much of the reference look. |
| `color.per_source` | `false` (`true` in `explainer`) | One correction measured over the whole recording, the same for all its shots. |
| `color.fade` | 0 | Soft "matte" look: blacks lifted to this level, whites lowered by half of it (0.1–0.2 typical). |
| `color.tint` | 0 | Green ↔ magenta: + = pink/magenta, − = green (−1…1; 0.3 is subtle). |
| `color.sharpen` | 0.35 | CAS sharpening (0 = none). |
| `color.lut` | `null` | Path to a creative `.cube` LUT. |
| `color.vignette` | false | Add a vignette. |
| `framing.mode` | `auto` | `crop`, `blur` (blurred borders) or `auto` (blur when aspect ratios differ a lot). |
| `framing.focus_x` / `focus_y` | 0.5 / 0.5 | Crop center. |
| `framing.zoom_margin` | 1.25 | Extra working resolution so zooms keep quality (also the maximum zoom). |
| `framing.slow_push` | 0.04 | Automatic slow zoom on every shot, alternating in/out (0 = off). |
| `framing.face` | `false` | Find the presenter's face and frame the explainer plan's shots on it (see Scripts and cutaways). |

### `transitions`, `effects`

| Key | Default | Meaning |
|---|---|---|
| `transitions.rotation` | `[cut, cut, zoom, cut, whip, cut]` | Transitions the planner assigns in order. |
| `transitions.duration` | 0.22 | Duration of non-fixed transitions. |
| `effects.zoom_on_peaks` | true | Planner adds `zoom_punch` on shots with a sound peak. |
| `effects.zoom_scale` | 1.12 | Default `zoom_punch` scale. |
| `effects.pulse_amount` | 0.035 | Default `beat_pulse` amount. |
| `effects.zoom_ratio` | 0.3 | At most this share of shots get a zoom punch. |
| `effects.flash_on_reveal` | false | `reveal` shots enter with `flash`. |
| `effects.progress_bar` / `progress_bar_color` | false / `#FFFFFF` | Bar along the top that fills up. |

### `audio`, `music`, `sfx`

| Key | Default | Meaning |
|---|---|---|
| `audio.use_original` | true | Keep the sources' own sound. |
| `audio.denoise` | 10 | Noise reduction in dB (0 = off), shot by shot. |
| `audio.clean_voice` | `false` (`true` in `explainer` and `talk`) | The background noise of each recording (a fan, the room, the street) taken out **once, over the whole recording** with RNNoise (FFmpeg `arnndn`, a ≈300 KB speech model downloaded once to the user cache; `SVE_OFFLINE=1` never downloads, and FFmpeg's FFT denoiser is used instead). Every shot takes its piece of that clean track, so the noise reduction never restarts at a cut; `denoise` is then skipped. |
| `audio.clean_mix` | 1.0 | How much of the cleaned voice is used (0.8 keeps a little of the room). |
| `audio.breaths` | `false` (`true` in `explainer`) | With `clean_voice`: the pauses between sentences (breaths, mouth noise) 12 dB lower, in the same whole-recording pass. A pause is what is neither speech (frames less than 20 dB under the local speech level) nor inside a transcribed word; words keep 0.06 s before and 0.1 s after them untouched, gaps under 0.12 s are left alone and the fades (0.04 s) stay inside the pause. A dict overrides some of `{depth_db: 12, fade: 0.04, before_word: 0.06, after_word: 0.1, min_pause: 0.12, below_ref: 20}`. The counts go next to the cleaned wav and into `summary.json` (`breaths`). |
| `audio.voice_leveler` | `false` | With `clean_voice`: a slow leveler over the whole recording, so quiet sentences come up (no cut restarts it). |
| `audio.voice_presence` | `false` | `sve audio`: after the voice is cleaned, a chain that keeps it in front of the music — a gentle leveler first (`dynaudnorm`, speech toward −3 dBFS peaks, at most +15.6 dB over a ≈4 s window: a quiet voice note at −30 dBFS reaches the compressor's threshold too), EQ 220 Hz −3 dB, 3 kHz +4 dB (Q 1.1), 5.5 kHz +2 dB; compressor 4:1 from −24 dB (attack 5 ms, release 110 ms, makeup +6 dB); soft limiter at −1 dBFS. `--voice-presence` turns it on for one run. The render keeps its own per-shot `voice_eq` / `compressor`. |
| `audio.highpass` | 80 | High-pass filter (Hz). |
| `audio.voice_eq` | true | Voice presence EQ + de-esser on shots with speech. |
| `audio.compressor` | true | Gentle compression. |
| `audio.gain_without_voice_db` | 3 | Extra gain on shots without speech (ASMR sounds). |
| `audio.asmr` | false | Without speech: brighter EQ + strong compression so every crackle is heard. |
| `audio.loudness` / `true_peak` | −14 / −1.0 | Mastering target (integrated LUFS / dBTP). |
| `music.file` | `null` | Track path (relative to the project or the workspace); `null` = first track in `music.folder` (default `music/`); `none` = no music; `compose` = the engine composes an original track for the video ([Composed music](#composed-music)). |
| `music.compose` | see `base.yaml` | With `file: compose`: `preset` (`upbeat`, `calm`, `tense`, `warm`, `trap`, or a pack's `music.presets`), `seed` (default from the project name), `bpm`, `silences` (`suspense`, the default = a tense part at the conflict and the twist: the music never stops; `true` = cut dead there; `false` = the same music goes on), `accents` (cymbal + thump when a full-screen graphic comes in), `lufs`. |
| `music.folder` | — | Workspace-relative folder to take the first track from. |
| `music.volume_with_voice_db` / `volume_without_voice_db` | −20 / −11 | Music level. |
| `music.ducking` / `ducking_asmr` / `ducking_ratio` | true / false / 4 | Lower the music under the voice (and optionally under the video's own sounds). |
| `music.relative_to_voice` | `false` (`true` in `explainer`) | The music level is measured against the voice of the joined video (its loudness and where it speaks, from the rendered segments) and written once as a bed that follows it; replaces `volume_*` and `ducking` when there is voice (a voice quieter than −60 LUFS keeps the fixed mix). Down slightly before each word, back up in real pauses (≥ 0.6 s). What was measured goes to `vN/music_levels.json` and `summary.json` (`music_levels`). |
| `music.under_voice_db` / `under_pause_db` / `intro_db` | 7 / 2 / 4 | With `relative_to_voice`: the music this many dB (LUFS) under the voice while it speaks, this many under it in pauses, and this much louder than in pauses before the first word. |
| `music.start_at` | 0.0 | Second of the song to start from (below 0 = from its beginning; a song shorter than the video plays again from here), or `auto`: the song's drop lands at the end of the first shot (or at `drop_at`). |
| `music.drop_at` | — | Video second where the song's drop should land (with `start_at: auto`). |
| `music.align` | — | `exact` = every cut exactly on a beat (automatic when a shot has `beats`). |
| `music.cuts_on_beat` / `half_beats` | true / true | Otherwise, move cuts to the nearest beat (or half beat) within 0.3 s. |
| `music.fade_in` / `fade_out` | 0.25 / 1.0 | Fades (s). |
| `music.bpm` / `tempo_factor` | null / null | Force the tempo (e.g. 120) / multiply the detected one (2 = double, 0.5 = half) when detection picks half or double. `sve music` shows the alternatives; `sve report` shows them when set. |
| `sfx.enabled` | true | Sound effects on/off. |
| `sfx.volume_db` | −12 | Base level. |
| `sfx.pop_on_texts` / `typing` / `typing_db` / `whoosh_on_transitions` | true / true / −9 / true | Which effects play. |

### `subtitles`, `texts`

| Key | Default | Meaning |
|---|---|---|
| `subtitles.auto` | true | Word-by-word subtitles from the transcription when there is speech. |
| `subtitles.max_words` / `max_chars` | 3 / 18 | Words and characters per subtitle. |
| `subtitles.uppercase`, `font`, `size`, `color`, `highlight`, `stroke`, `stroke_color`, `shadow` | true, Inter-Black, 82, white, `#FFE14D`, 9, black, true | Look (active word in `highlight`). |
| `subtitles.y` | 0.64 | Vertical center (0 = top, 1 = bottom). In a landscape frame a subtitle is raised, if needed, so it ends above the bottom of the safe zone (`check.landscape_safe_bottom`, 0.90). |
| `subtitles.animation` | `pop` | `pop` or `none`. |
| `subtitles.style` | `pillow` | `caption`: every subtitle is drawn in the graphics' narration box (`kit.caption`: the pack's paper box and font), the word being said marked with an ink band that grows under it. Same words, timing and splitting as the default subtitles; the box is centered at `subtitles.y`, as wide as their lines may be and kept inside the safe zone `sve check` measures; drawn as one transparent graphic over the video (`cache/segments/subs_*.mov`). `kinetic`: the same words one by one, each springing in when it is said, larger and in the accent of the theme while it is; large letters with a dark edge, so they are read over any picture, in the same place and safe zone. Both need the graphics extra (otherwise the default subtitles are drawn). Spanish `estilo: caja`, `estilo: cinetico`. |
| `texts.styles.<name>` | see `base.yaml` | `size`, `font`, `color`, `background` (`#RRGGBBAA`), `x`, `y`, `max_width`, `uppercase`, `radius`, `outline`, `animation`, `speed`, `desc_font`, `desc_size`, `desc_color`; without a `background` the text is outlined with `stroke` px (default size/10) in `stroke_color` (default black). Sizes are for a 1080-px-wide output and scale with it. |

### `export`, `polaroid`, `collage`

| Key | Default | Meaning |
|---|---|---|
| `export.crf` / `maxrate` / `audio_kbps` | 17 / 20M / 192 | H.264 quality, bitrate cap, AAC bitrate. |
| `export.cover` / `cover_at` | true / 1.6 | Export a cover JPEG taken at that second. |
| `export.stems` | unset | `true` / `false`: always / never write `vN/stems/`; unset: only renders up to 600 s with original sound. |
| `polaroid.width` / `center_y` / `font` / `drop_time` / `flash` | 0.70 / 0.5 / Bradley Hand Bold / 0.16 / 0.10 | Photo size, crop center, caption font, landing time, flash duration. |
| `collage.columns` / `subdivision` / `y0` / `y1` | 4 / 2 / 0.215 / 0.72 | Grid columns, appearance rate, vertical zone (kept in the safe zone). |

### `vision`

Local CLIP model (optional extra `pip install -e ".[vision]"`, ≈1.2 GB downloaded on first use).
Used by `sve products`, by `search.text`, by `sve plan` when `product_plan` is on, and by
`criterion: product` searches when `product_search` is on.

| Key | Default | Meaning |
|---|---|---|
| `vision.enabled` | `auto` | `auto` = used when installed and already downloaded; `true` = may download the model; `false` = never (`sve products` always uses it). |
| `vision.model` / `text_model` | `sentence-transformers/clip-ViT-B-32` / `…/clip-ViT-B-32-multilingual-v1` | Image model; text model in the same space (Spanish, English and 50+ languages). |
| `vision.device` | `cpu` | `cpu` (does not import torch), `auto` (NVIDIA `cuda`, else Apple GPU `mps`, else CPU), `cuda` or `mps`. A GPU that is not available falls back to the CPU (warned once). |
| `vision.fps` | 2 | Frames per second embedded (from the proxy; cached in `cache/<id>_clip.npy`). |
| `vision.positive` / `negative` | see `base.yaml` | Prompts describing a product shot / what is not one (`{es: […], en: […]}`). |
| `vision.weights` | `{prompts: 0.5, objectness: 1.0, novelty: 1.0, sharpness: 0.5}` | Parts of the product score. |
| `vision.min_score` / `extend_score` | 0.35 / −0.25 | Standardized score where a product starts / that neighboring frames need to join it. |
| `vision.continuity` | 0.78 | Similarity between consecutive frames below which a new product starts. |
| `vision.min_duration` / `max_duration` | 1.0 / 25.0 | Seconds a product must be visible / longest segment. |
| `vision.same_product` | 0.82 | Two stretches this similar (and < 20 s apart) are merged as one product. |
| `vision.window` | 2.0 | Seconds of the best moment of each product (`best` in `products.json`). |
| `vision.max_products` | 15 | At most this many products (the best-scoring ones, kept in story order). |
| `vision.stars` | 3 | The most confident products get a fast → slow ramp and a polaroid in the product plan. |
| `vision.cards` / `counters` / `collage` | true | Product plan parts: a card with each product's name, an `n/N` counter, a collage at the end. |
| `vision.product_effect` | `beat_pulse` | Effect on each product shot of the product plan (`null` = none). |
| `vision.unpacked` | 0 (`haul`: 2) | Inside each product, prefer the frames that look least like its packaging (`vision.packaging` prompts), so the shot shows the product out of its box. |
| `vision.packaging` | box, wrapper with barcode | English prompts describing packaging (used by `unpacked`). |
| `vision.opening_max` | null | Seconds of the package-opening shot of the product plan (`null` = `pacing.shot_max`). |
| `vision.vocabulary` | null | null = packaged list of ~80 small products (es/en); or your own list of names. |
| `vision.product_plan` | false (`unboxing`: true) | `sve plan` makes one shot per detected product (card with its name + `n/N` counter, collage at the end). |
| `vision.product_search` | false | Opt-in: `search` with `criterion: product` uses the vision model (changes the windows of existing plans). `search.text` uses it regardless. |
| `vision.naming` | `clip` | How each product gets its name: `clip` = the vocabulary label closest to the whole segment (as before); `frames` = the label closest to its `name_frames` best frames, the packaged vocabulary embedded with the image model's own text encoder; `decider` = as `frames`, then the decider's local language model looks at the best frame (`cache/product_frames/`) and picks among CLIP's `name_candidates` best names. Asking for it is enough (it works with `decider.enabled: false`); without the language model the CLIP names stand. Measured on a labeled unboxing (16 products): exact names 3 → 8 → 10. Recommended for `unboxing` / `haul` when Ollama is installed. `sve report` says the mode and how many names are unsure. |
| `vision.name_frames` | 3 | `frames` / `decider`: the frames with the highest product score that name a product. |
| `vision.name_candidates` | 5 | `decider`: CLIP's best names offered to the language model. |

### Export profiles (`sve render --profile`)

| Profile | Size | CRF | Max rate |
|---|---|---|---|
| `tiktok` | 1080×1920 | 17 | 20M |
| `reels` | 1080×1920 | 17 | 15M |
| `shorts` | 1080×1920 | 17 | 20M |
| `youtube` | 1920×1080 | 18 | 16M |
| `square` | 1080×1080 | 17 | 15M |

---

## Outputs

A render writes a version folder `vN/` (or a variant such as `vNSinMusica/`, see the README's
Language section) with:

| File | Content |
|---|---|
| `<name>.mp4` | The video. |
| `<name>.srt` | Subtitles (auto subtitles, or the plan texts when there is no speech). |
| `<name>_portada.jpg` / `<name>_cover.jpg` | Cover image. |
| `plan_used.json` | The plan as rendered (resolved search windows, beat-aligned times, `_beats`). |
| `config_used.json` | The fully merged configuration. |
| `stems/original.wav`, `stems/music.wav`, `stems/sfx.wav` | Pre-master audio stems (written in the same FFmpeg pass as the video). Only for renders up to 600 s that contain original sound (a shot playing a source clip) unless `export.stems: true` (`false`: never). |
| `summary.json` | `video`, `duration_sec`, `shots`, `resolution`, `music` {`file`, `start_sec`} (`null` without music), `audio` {`before_lufs`, `after_lufs`, `true_peak_dbtp` (what the mastering measured), `gain_db` (gain applied before the true-peak limiter, capped at `audio.master_max_gain_db`), `converged` (`true` when the final file is within 0.5 LU of the target and under the true-peak ceiling), `warning` (only when it is not, or the audio could not be measured), `master_gain_db` (gain the mastering applied: brings the pre-master stems to the final level)}, `auto_subtitles`, `texts`, `sound_effects`, `render_time_sec`, `shot_details` [{`n`, `type`, `source`, `from`, `to`, `in_video`, `cut_sec`, `role`, `transition`}], `stems` {`original`, `music`, `sfx`: path relative to the version folder, e.g. `stems/music.wav`; only the stems that were written}, `text_boxes` [{`kind`, `text`, `x`, `y`, `w`, `h`, `start`, `end`}] (where every text box / subtitle was drawn, in pixels and seconds), `typing` [[`start`, `end`, `count`]] (typewriter keystroke bursts), and for plans with cutaways `cutaways` [{`n`, `type`, `what`, `start`, `end`, `overlay`, `sentences`, `pip` (it had the presenter's window), `auto` (who proposed it), and for a clip `file`, `third_party`, `recorded`, `source`, `kind`}], `cutaway_warnings` and `credits` (`credits.txt`, when third-party footage is shown); `short` (`{name, from_sentence, to_sentence, …}`, a render of one short), `breaths` (`{recording file name: {pauses, with_sound, …, depth_db, words}}`, with `audio.breaths`) and `music_levels` (`{voice_lufs, music_lufs, gain_db, under_voice_db, under_pause_db, intro_db, speech_spans}`, with `music.relative_to_voice`). `sve check` reads `stems`, `text_boxes` and `typing`. |

Written by other commands:

| File | Written by | Shape |
|---|---|---|
| `<out>.summary.json` | `sve audio` | Shaped like a render's `summary.json`, so `sve check` reads the same keys: `video` (the output's name), `video_sha256` (of that file: `sve check --video` uses the summary by itself only while it matches), `duration_sec`, `resolution`, `music` (`null`, or {`file`, `start_sec`: 0} — the composed track or the file given), `music_composed` (only when composed: {`file`, `origin`, `preset`, `seed`, `bpm`, `key`, `sections` [[`kind`, `start`, `end`]], `accents`, `beats`, `downbeats`, `gates`}), `audio` {`before_lufs`, `after_lufs`, `true_peak_dbtp`, `gain_db`, `converged`, `warning` (only when not converged), `master_gain_db` (brings the pre-master stems to the final level), `target_lufs`, `true_peak_target`}, `music_levels` ({`voice_lufs`, `music_lufs`, `gain_db`, `under_voice_db`, `under_pause_db`, `intro_db`, `speech_spans`}, or {`fixed_db`} when no voice was measured; `null` without music), `stems` {`original` (the voice), `music`, `sfx`: WAV paths relative to the summary, e.g. `<out>_stems/original.wav`; only the ones written}; and its own: `source_video`, `voice`, `offset_sec`, `recipe`, `voice_presence`, `words` (transcribed), `breaths` {`pauses`, `with_sound`, `seconds`, `depth_db`, `words`}, `sound_effects`, `sfx` [[`name`, `second`, `gain_db`]]. |
| `cache/products.json` | `sve products` (and `sve plan` with `vision.product_plan`) | `{"segments": [{"source", "start", "end", "best": [a, b], "label", "confidence", "score"}], "model", "language"}` |
| `cache/<id>_clip.npy`, `<id>_clip.json` | anything that uses the vision model | Frame embeddings of a source and their timestamps. |
| `footage/…`, `footage/credits.json` | `sve broll` | The fetched clips and the record of where each comes from (see [Third-party footage](#third-party-footage-sve-broll)). |
| `vN/check.json` (`<video stem>_check/check.json` with `--video`) | `sve check` | `{"version", "ok", "errors": [], "warnings": [], "metrics": {}, "listen": ["listen/01_….wav"]}`. With music and voice, `metrics.music_vs_voice` = `{speech_lu, pause_lu, worst_lu, worst_t}`: how far the music sits under the voice while it speaks and in pauses, and the closest moment; a warning when it is closer than `check.music_min_under_voice_lu` (6) while the voice speaks. |


---

## Pauses in speech

`sve plan` shortens the long pauses inside every shot with voice, in every recipe (`pauses.enabled`).
A shot is split at each pause of at least `pauses.min_pause` seconds; the pause keeps
`pauses.keep_pause` seconds (half on each side of the cut) and the new piece enters with
`pauses.transition` (`soft_cut`: a 0.12 s crossfade of sound and picture, added on top so the pause
heard is still `keep_pause`). Shorter pauses (breaths between sentences) are never cut. Pauses come
from the cached audio levels of the source (`cache/<id>_analysis.json`, every 0.1 s; the analysis also
records who transcribed its words, `transcription`); a quiet stretch
with a transcribed word inside is not a pause. Left alone: the hook, beat-locked shots (`beats`),
sped-up shots, drawn shots, and shots without voice. Shot indices in texts, polaroids and collages are
renumbered. Existing plans are not changed (only `sve plan` does this).

With `talk: true` (the `talk` recipe: meetings, classes, screen recordings) every video source is
kept whole and in order, and only its pauses are shortened (leading and trailing silence keep half
of `keep_pause`). The recipe also keeps every shot's look and sound the same (`color.auto: false`,
no per-shot denoise or compressor), since per-shot processing would change at every cut; the noise is
taken out of each whole recording once instead (`audio.clean_voice`).

| Key | Default | Meaning |
|---|---|---|
| `talk` | `false` | `sve plan` keeps every source whole (talk plan). |
| `pauses.enabled` | `true` | Shorten long pauses in shots with voice. |
| `pauses.min_pause` | 0.9 | Seconds: only pauses at least this long are shortened (`storytime`: 0.6). Lower = tighter, more cuts. |
| `pauses.keep_pause` | 0.45 | Seconds of pause left where a long one was cut (`storytime`: 0.3). |
| `pauses.silence_db` | `auto` | Quieter than this (dBFS) is a pause. `auto` = 12 dB under the source's median level, at most -25 (`talk`: -35). |
| `pauses.min_span` | 0.5 | No piece of speech shorter than this (the pause before it is kept instead). |
| `pauses.transition` | `soft_cut` | How the two sides of a shortened pause are joined (`cut` = plain jump cut). |

## Scripts and cutaways (the `explainer` recipe)

For a presenter talking to the camera with graphics, photos and clips shown **over the voice**. You
write the script, record yourself saying it (repeat any sentence that goes wrong, whole), and
`sve plan` + `sve render` make the video: the best take of every sentence in script order, long pauses
shortened, and each cue of the script on screen while you keep talking.

```
sve new talk --recipe explainer --sources presenter.mov
# write projects/talk/script.md
sve plan talk && sve report talk          # SCRIPT / CUTAWAYS: what was found, what is missing
sve render talk --draft
```

### `script.md`

```
# lines starting with # are comments
How does a message travel? It goes further than expected.
[bars title="Where messages travel" data="Under the sea:95, By satellite:5" unit="%"]
Every time you send one, the phone cuts it into packets.
[camera]
And they travel apart.
```

- Text lines are what is said. They are split into **sentences** at `. ? ! …` (a decimal such as `2.5`
  does not split). Sentences are numbered from 0 in the order they are written.
- A line wrapped in `[ ]` is a **cue**: what is on screen for the sentences after it, until the next
  cue. Without a cue the presenter is on camera; `[camera]` goes back to the presenter.
- A cue is written like a graphic cue ([GRAPHICS.md](GRAPHICS.md)): the name, then `key="value"`
  pairs. Names: any graphic template (`bars`, `number`, `list`, `diagram`, `title`, `headline`,
  `product_card`, `line_chart`, `versus`, `code`, `screen`, `scene`, `lower_third`, or a pack's own; a file it
  names, such as `screen image="shots/settings.png"`, is relative to the project folder), `photo file="photos/board.jpg"` (a still photo,
  path relative to the project; optional `motion`, `motion_amount`, `focus_x`, `focus_y`) and
  `broll query="…"` (a clip that `sve broll` fetches from the allowed sources, or `broll file="clip.mp4"`
  for a clip of your own; see [Third-party footage](#third-party-footage-sve-broll)). The overlays
  `callouts`, `bullets` and `lower_third` are drawn over the presenter instead of replacing the picture.
- Any cue takes `seconds=N`: at most that long on screen (a `lower_third` usually wants `seconds=4`).
- A cue needs at least one sentence after it. A graphic cue that cannot be drawn (missing key, unknown
  template) is an error at `sve plan`, with its script line.
- Spanish names work too (`[barras datos="…"]`, `[lineas …]`, `[frente_a_frente …]`, `[codigo …]`, `[pantalla …]`, `[camara]`, `[foto archivo="…"]`, `[toma consulta="…"]`,
  `segundos=`; the file may be called `guion.md`): see [LEGACY_KEYS.md](LEGACY_KEYS.md).

### How the script is matched to the recording

Every sentence is searched in the word-level transcription of all the sources. Words are compared
without case, accents or punctuation, and two words that look alike count as the same (the
transcription mishears letters). A place where at least `script.min_match` of the sentence's words
are heard, in order, is a **take** (sentences of up to three words must be heard whole). When a
sentence was said several times, the **last** take whose score is within 0.1 of the best one is used
(`script.take: best` = the highest score). Two sentences never use the same words of the recording,
and a sentence that was not said is reported as missing: nothing is invented. Sentences may be
recorded in any order, in one clip or several.

Each sentence keeps `script.pad_start` / `pad_end` seconds of air around it, and it never begins or ends
inside a stretch of speech: up to three words said right against its edges (less than 0.12 s apart) that no
other sentence uses are kept with it — a word the transcription split or misheard ("sc reens" for
"screens") is not chopped in half. Consecutive sentences
that were also said one after the other (less than `script.join_gap` apart) stay in one shot.
Afterwards the long pauses inside the shots are shortened like in any recipe (previous section).
At every **visible** jump cut inside the same clip the zoom alternates between 1 and
`script.punch_in`, so the jump reads as a change of shot; a cut hidden under a cutaway does not.
With `framing.face` the presenter's face is found (one frame per second) and the shots get
`focus_x` / `focus_y` on it: a punch-in grows around the face, and a picture cropped to another shape
keeps the face centered with the eyes on the upper third.

Subtitles show the **script's own words**, timed by the voice (`script.subtitles: script`), so a word
the transcription misheard is still written right; `speech` shows what was heard. In this recipe a caption
does not leave a word alone nor end on one that leads to the next ("and", "the", "of", "y", "que"…) when the
captions next to it have room; `subtitles.max_words` / `max_chars`, a pause and the end of a sentence still
separate them. It is the same for every `subtitles.style`.

### The plan

```json
{
  "note": "Explainer: 4 of 4 script sentences found, 3 shots, 1 cutaways",
  "script": "script.md",
  "shots": [{"source": 0, "start": 12.3, "end": 18.9, "transition": "cut", "sentences": [0, 1], "note": "How does a message…"}],
  "sentences": [{"n": 0, "text": "How does a message travel?", "source": 0, "start": 12.3, "end": 14.6,
                 "score": 1.0, "takes": 2, "alternatives": [[0, 3.1, 5.4, 0.8]], "words": [["Does", 12.38, 12.6], …]},
                {"n": 3, "text": "…", "missing": true}],
  "cutaways": [{"type": "graphic", "template": "bars", "data": "Under the sea:95, By satellite:5",
                "at_sentence": 2, "until_sentence": 2}],
  "texts": []
}
```

- `sentences`: where each sentence was found (source seconds), its match `score` (0–1), how many
  `takes` there were and the other ones (`alternatives`: `[source, start, end, score]`). To use
  another take, copy its times to the shot (and to the sentence, so its cutaway follows).
- `cutaways`: pictures shown over the main track **while its sound keeps playing**. Any plan can have
  them, not only explainer plans.

| Cutaway key | Meaning |
|---|---|
| `type` | `graphic` (default), `photo` or `broll`. |
| `template` + its keys | A graphic, exactly like a graphic shot (`dur` is set from its time on screen). `lower_third` (and any template drawn as an overlay) is laid **over** the picture with transparency; the others cover it. |
| `file` | `photo`: the picture, relative to the project folder. Optional `motion` (default `zoom_in`), `motion_amount`, `focus_x`, `focus_y`, `framing`, `auto_tone`. |
| `from_word` | `[source, seconds]`: the cutaway starts when that word is said (inside its first sentence), not with the sentence. Written by the director. |
| `query`, `file`, `clip_start` | `broll`: what to look for (`sve broll` fetches it and writes `file` and `clip_start`), or your own clip in `file` (relative to the project folder), played from second `clip_start`. Optional `brand`, `source`, `framing` (`crop` / `blur` / `auto`), `fit` (0–1: shown whole over a blurred copy, that share of the clip across the frame), `speed`, `focus_x`, `focus_y`, `zoom`. Only the picture is used. |
| `at_sentence`, `until_sentence` | Shown from the start of that sentence to the end of the last one (numbers of `sentences`). Sentences are anchors that survive pause shortening and shot renumbering. |
| `seconds` | At most this long on screen. |
| `pip` | `true` / `false`: the presenter's window over this cutaway, whatever `pip.enabled` says. |
| `transition` | How it comes in: `cut`, `dissolve`, `fade`, `soft_cut` or a [drawn transition](#transitions). Without it, the dissolve of `script.cutaway_fade`. It is painted over the start of the cutaway: the voice, the length of the video and the moment it starts are the same with any of them. At most a third of either picture. |
| `transition_out` | How it goes when the main track comes back after it (ignored when another full-frame cutaway follows: that one's `transition` counts). It is over when the cutaway ends. |
| `transition_at` | The point or area its transitions start from (see [Transitions](#transitions)). |
| `said_at` | Written by `sve plan` on `options`: `[source, seconds]`, when the chosen one is said. It becomes the graphic's `at`. |
| `item_times` | Written by `sve plan` for overlays whose items follow the voice: `[[source, seconds], …]`, the moment each item is said. They become the graphic's `times` when the cutaways are placed (so they survive pause shortening). |
| `_decided` | `"nli"` / `"llm"` / `"clip"` on a cutaway whose content a local model chose (see [Local decider](#local-decider-optional)). |
| `_auto` | `"support"` on the notes the engine proposed (see below); `"director"` on the footage the director proposed; `"credit"` on the credit captions `sve broll` adds; `"card"` on a cue turned into an illustrated card. |
| `start`, `end` | Instead of sentences: seconds of the final video (`end` optional: `seconds`, or 3 s). |

Placement rules: a cutaway stays at least its entrance plus 0.8 s (time to read it), growing up to
the next cutaway when its sentence is shorter; two full-frame cutaways never overlap (the first one
ends where the next starts) and the presenter is not flashed for less than 0.8 s between them; an
overlay may share the time with a full-frame one, but never grows onto one to reach its minimum
length; a `broll` cutaway with `seconds` never stays longer than that. What does not fit (less than 0.6 s, a sentence that
is not in the video) is left out with a warning in `sve plan`, `sve report`, the render log and
`summary.json` (`cutaway_warnings`). Cutaways are rendered once and cached (`cache/segments/cut_*`);
graphics bring their sound effects; the text layer (subtitles) is drawn over them.

### Graphics that follow the voice

In the `explainer` recipe the data of a graphic appears **when the voice says it**. While a graphic is on screen, its items
(the bars, the points of a line, the points of a list, the rows of a `versus`, the stops of a `diagram`, the figure of a
`number`, the `places` of a `map`; also the items of `stamps`, `pile`, `radar`, `morph`, `sketch`, `callouts` and `bullets`) are looked for in the words of the script,
or in the transcription where there is none, and each one gets the second it is said as its
[`times`](GRAPHICS.md#when-each-item-appears).

- An item is known by its figure ("two hours" is `120 min`, "forty percent" is `40 %`), by its label or by the words of its
  value, in Spanish and in English, with plurals and other endings. The figure wins over the label.
- What it is not sure of is left open (the graphic puts it between its neighbours): a word several items share, a small number
  without its unit or its label, a number that counts something else ("20 people" for `20 %`), a part of a longer amount
  ("two point five" is no 5, "an hour and twenty" is no hour), a half that may be of something else ("an hour and half a dozen"), another unit. When fewer than half of the items are found, or they are said in another order than the
  data, the graphic keeps its own pace: write the data in the order you say it.
- What is said of its sentence before the graphic comes in is there from its first frame.
- It is worked out when the video is rendered and never written in `plan.json`: another take, a faster shot or a shorter
  pause moves it by itself. `times` in the cue or the plan wins; `times="-"` leaves that graphic at its own pace, and
  `script.anchor_graphics: false` all of them.
- `sve report` says how many graphics follow the voice, and points at one of 4 s or more in which nothing new comes in for over 2.5 s.

### A presenter who is never alone on a still frame

Four things keep the picture moving without more cameras or more work in the script. Each one is a
setting, so any of them can be turned off.

**Notes proposed by the engine** (`script.support`, on). For every sentence said on camera with no
cue of its own, `sve plan` looks at the script's words and proposes `callouts` overlays: a figure
(`20`, `2 minutes`) becomes a bold label on the accent color, a word that names an illustration (phone,
memory, battery… the table in [GRAPHICS.md](GRAPHICS.md)) becomes that illustration with the word under
it, a noun (the word after an article or a possessive) becomes a label underlined by hand where there
is room, and a sentence with none of those gets its longest word that reads well alone. Each note pops
up **when its word is said**, at least 0.6 s apart, at most four per sentence and six per overlay (then
a new overlay starts), never in the first second of the video nor right before a full-frame cutaway. A
sentence whose footage starts at one of its words (`from_word`) gets notes on the part said on camera;
notes around the presenter (`callouts`, `bullets`) always end when a full-frame cutaway comes in, and
`sve make` proposes them again whenever its review changes the cutaways.
The proposals are ordinary entries of `cutaways` marked `"_auto": "support"`: edit their `items`,
delete the ones you do not want, or write your own cue for that sentence (a sentence under a cue gets
no proposal). `sve report` marks them with `~`.
When a full-frame cutaway starts inside a sentence (footage from one of its words), the notes of the
words said under it are left out; with `script.support_spread: true` (off by default) they come in
earlier instead, spread over the part of the sentence said on camera.

**Notes and bullets you write.** `[callouts items="Phone; Router; Internet" link=yes]` and
`[bullets items="No extra battery; Back in an instant"]` are cues like any other. When a `bullets` or
`callouts` cue has as many items as sentences under it (and no `times`), each item appears when its
sentence starts:

```
[bullets items="It leaves your phone; It crosses the ocean; It is back in a blink"]
It leaves your phone. It crosses the ocean under the sea. And it is back before you blink.
```

**The director** (`script.auto_broll`, on in the `explainer` recipe). The presenter does not stay alone on
camera for long: `sve plan` keeps a clock of camera seconds since something else was on screen and, when a
sentence would take it past `script.opening` (2.5 s, the face first at the start) or `script.max_camera`
(4 s), proposes a `broll` cutaway that starts **at a word of that sentence** (`from_word`; the first word
after the limit that names something, or the closest one when that would leave less than
`script.auto_min` = 1.8 s) and lasts to its end. Its `query` comes from what is said (a word with an
illustration — phone, battery, memory… — gives a stock-friendly English search, in turns; else the
script's topic) — plus `query_local`, a search in the video's language from the nouns of the sentence,
and `said`, the sentence itself — and it carries a `fallback`: what the engine draws when no clip passes. The last sentence (the closing) stays on camera; the
face shows at least 1.5 s before footage covers it. `sve broll` fetches them like any other.
Data said aloud is shown, not searched for: two or more figures of the same kind set against each other
("two minutes a week, two hours a year"; "15 % before, 40 % today"; "8 GB on one, 12 GB on the other") become
`bars` — times in the smallest unit said, each bar named by "before / today" or by the words next to its
figure; when a bar's thing cannot be named (only a pronoun and its verb next to the figure) the figure card is
drawn instead of a wrongly labeled bar — and a quoted source becomes a `headline` with X as its outlet:
"according to X, …" / "según X, …" / "de acuerdo con X, …"; "X says / said / reported / published / found that …" /
"X dice / afirma / reportó / publicó / encontró que …"; "a study by X found that …" / "un estudio de X encontró
que …" (the outlet is X). The source must be named (a word written with a capital; "my mom says…" or
"people say…" is not a source). They start when the figure (or the source) is said and are proposed wherever the sentence is not
already covered, whatever the clock says.

**Graphics the director chooses by itself** (each a `script.*` setting, on). Shown, never searched for, in
this order of preference: a screenshot of the project that the sentence names (a picture in the project
folder or in `photos/`, `fotos/`, `screens/`, `screenshots/`, `capturas/`, `pantallas/`, `images/`, whose name
says it is one — `screenshot_wifi_settings.png` — when every word of its name is said) → `screen`
(`auto_screen`; a `photo` cue whose file is a screenshot, by its name or a phone screen's shape, is shown as
one too, `"_auto": "screen"`); a command between backticks or a shell command with its arguments → `code`
(`auto_code`); figures tied to three or more years, in digits or in words, in one sentence or over up to
three → `line_chart` (`auto_line_chart`); two things with a proper name and a figure each (*vs*, *frente a*,
or a sentence giving each its figure; rows gathered over two sentences about the same two things) → `versus`
(`auto_versus`); then `bars` and `headline` as before. A flow between two or more illustrated things
(branches and loops too) → `diagram`, preferred to a scene (`auto_diagram`). A trip between two places the engine knows without
doubt ("from Madrid to Lima"), or to one → `map` (`auto_map`), never on a question, a negation or a condition, nor a trip that did not happen ([Maps](GRAPHICS.md#maps)). `script.figure_context` (on): a
figure whose unit is left unsaid takes the one said before it, so two sentences can make one `bars`, each bar
named by its clause ("the laptop lasts 9 hours. The tablet, 14."); "from 7 to 9" is a time, not a figure.
`script.scene_fit` (on): no "open an app" scene for a sentence that opens something else ("open the
window"). `script.verb_bars` (off): a bar with no noun is named by its verb. With all of these off, and the two
below, the plan is the one of before.

**The solid graphics** (`script.auto_templates`, on): proposed only when the voice says what they show, and only if the
template is there. No figure, verdict, winner or file is ever filled in, and only what was asserted counts: a sentence that
denies, asks, doubts or supposes ("did not", "maybe", "can", "if", "they say"; "no", "quizá", "puede", "si") gives none of
them. In doubt there is no graphic; a cue asks for one by hand.

| Proposed | When it is said |
|---|---|
| `flip_counter` | A change that was asserted, "it went **from $800 to $1,200**", or what is left of something, "**12 days left**" / "quedan 12 días". Never an opening time, a wait, or years that only say when. It lands when the last figure is said. |
| `pile` | Amounts with a name each **and the total they add up to**, said by the voice ("rent is $800, food $300 and transport $100: $1,200 in all"). Not "more than $300", nor alternatives, nor a total that is not their sum. |
| `radar` | One thing that **sends** something to three or more others, each with its name: "the router sends the signal to the phone, the TV and the laptop". |
| `morph` | One thing that **turns into** another, when there is an illustration of both: "your phone turns into a camera (and then into a flashlight)" / "se convierte en". Never "it becomes slow". |
| `sketch` | A thing and the two to six parts it is **made of** or has **inside**: "a router is made of an antenna, a chip and a cable" / "está hecho de", "tiene dentro". The thing and at least half of its parts need an illustration. |
| `stamps` | Two or more statements in a row, each one declared true or false: "Closing apps saves battery: a myth. Heat hurts it: true.", "Is heat bad for it? True." |
| `options` | "iPhone or Android?". Two nouns or names. One is lit only when the next sentence says it: "the answer is Android" / "la respuesta es Android". |
| `device` | A step in an app or a page ("open…", "tap…", "entra en…") and a capture of the project that the sentence names, or a video named `screen recording …` / `grabacion de pantalla …`. |
| `kinetic_title` | A line of 3 to 8 words: a turn ("but nobody told you why"), at most one every four graphics; or the hook and the closing line where a title card would be drawn. |

**From one picture to the next** (`script.auto_transitions`, on). Most changes stay the plain dissolve. Where a sentence
opens with a turn, the cutaway that starts with it gets a [drawn transition](#transitions) that says what the turn is:

| The sentence opens with | It is | Transition (the first that fits and is not the last one used) |
|---|---|---|
| "now let's talk about", "next", "second" · "ahora hablemos de", "otro tema" | a change of topic | `crystal`, `wipe_circle` |
| "for example", "look", "inside" · "por ejemplo", "mira", "por dentro" | a closer look | `through` (from a graphic with a screen), `wipe_circle` |
| "so", "that's why", "as a result" · "por eso", "entonces", "así que" | cause and effect | `follow` (between two graphics), `glide` |
| "instead", "while" · "en cambio", "mientras que"; or a `versus` / `options` graphic | a comparison | `glide`, `wipe_circle` |
| "back to", "remember", "in short" · "volviendo a", "recuerda", "en resumen" | a return | `out_of` (into a graphic with a screen), `wipe_circle`, `glide` |

A single word ("so", "next", "look", "mira") is a turn only when the voice stops after it, at a comma or a colon: "next, the
price", not "next week".

One of them comes after at least three plain changes (four when it is only suggested by the graphic), never the same one
twice in a row, never in the first second nor next to a picture shown for less than 1.6 s. A `transition` written in a
cue wins and counts. Between two graphics in a row the plain one is written as `dissolve`, so that the words of the
first are gone when those of the second come in. A graphic whose items wait for the voice (`times`) is not followed by
another until the last one has landed and been read for 0.8 s. What the director chose is in the plan as `transition` / `transition_out`, with the reason in
`_change`: edit or delete it.

**A voice memo.** When the recording has no picture (the plan's `"pictureless"`: the indices of those
sources), the director has no camera time: every sentence, the closing ones too, gets a graphic, card or
footage from its start (a sentence too short to stand alone goes on under its neighbour), and the notes over
the backdrop keep only figures and illustrations. `sve make` reviews it the same way: there, any stretch with
nothing on screen is `camera_too_long`.

**Picture-in-picture** (`pip.enabled`; off by default: graphics take the whole frame and the
presenter is seen in between). When it is on, while a full-frame graphic or
photo is on screen for at least `pip.min_seconds`, the presenter stays in a window in a corner
(`pip.corner`, `pip.size`) with a paper frame, cropped to head and shoulders around the face
(`framing.face`), and the graphic is laid out in the part of the frame the window leaves free (above
or below it in vertical video, beside it in landscape). One cutaway can say otherwise: `pip=no` on its
cue (`"pip": false` in the plan) gives it the whole frame, `pip=yes` puts the window on it even when
the setting is off. The frame is the `pip_frame` graphic, so a pack can redraw it. A cut of the main
track under a window is still seen, so the punch-in alternates there as well.

**One camera, several framings.** A run of sentences said without stopping is still split, between
two sentences, once a shot has lasted `script.reframe_every` seconds: the new shot starts exactly
where the previous one ends (`"continues": true`; no frame or sample is lost, and `sve check` does not
take it for a cut of the sound), and the framing changes at that cut like at any jump cut: wide →
`script.punch_in` → wide → `script.close_up`, three sizes of shot from one camera. On top
of that every camera shot zooms slowly while it plays (`script.drift`: in when it is wide, out when it
is punched in, continuous across the joins of its shortened pauses). These slow zooms are effects the
planner writes on the shots (`"auto": true`) and rewrites every time `sve plan` runs.

**Soft joins, no stray frames.** Camera shots are joined with `script.transition` (`dissolve`: a 0.2 s
crossfade of picture and sound; each side gets 0.1 s more, so the crossfade is centered on the old cut and
no word gets quieter). Every full-frame graphic or clip fades in over the presenter and back out in
`script.cutaway_fade` seconds; two in a row dissolve one over the other, so the presenter never shows
between them. Clips are laid on the frame grid and their last frame is held to the end of their window.
The `explainer` recipe keeps the camera's own look (`color`: no levels, white balance, contrast,
saturation or sharpening; exposure only nudged) and measures it once for the whole recording
(`color.per_source`), so the light does not change at the cuts.

### Settings

| Key | Default | Meaning |
|---|---|---|
| `explainer` | `false` | `sve plan` builds the plan from the script (the `explainer` recipe sets it). |
| `script.file` | `script.md` | The script, relative to the project folder. |
| `script.min_match` | 0.6 | Share of a sentence's words that must be heard for a take to count. |
| `script.take` | `last` | `last` (the last good take) or `best` (the highest score). |
| `script.pad_start` / `pad_end` | 0.08 / 0.12 | Seconds kept before the first word / after the last one. |
| `script.join_gap` | 0.6 | Consecutive sentences this close in the recording stay in one shot. |
| `script.punch_in` | 1.08 | Zoom alternated at every visible jump cut (0 = off). |
| `script.subtitles` | `script` | Subtitles from the script's words (`script`) or from the transcription (`speech`). |
| `script.anchor_graphics` | `true` in `explainer` | Each item of a graphic appears when the voice says it ([above](#graphics-that-follow-the-voice)); `false`: every graphic at its own pace. In another recipe `true` turns it on, from the transcription. |
| `script.support` | `true` | Propose `callouts` notes around the presenter where nothing else is on screen. |
| `script.support_spread` | `false` | The notes of words said under a full-frame cutaway come in earlier, over the part said on camera (instead of being left out). |
| `script.close_up` | 1.15 | A third framing: visible cuts go wide → punch-in → wide → close-up (0 = wide / punch-in only). |
| `script.reframe_every` | 4.0 | Seconds after which a shot is split between two sentences and reframed (0 = off). |
| `script.drift` | 0.04 | Slow zoom of every camera shot while it plays (0 = off). |
| `script.auto_broll` | `false` (`true` in `explainer`) | The director: footage where the presenter would stay alone on camera too long. |
| `script.opening` / `max_camera` | 2.5 / 4.0 | Seconds of camera at the start / afterwards before the director cuts to footage. |
| `script.auto_min` | 1.8 | Shortest footage the director proposes. |
| `script.auto_line_chart` / `auto_versus` / `auto_code` / `auto_screen` / `auto_diagram` / `auto_map` | `true` | The graphics the director chooses by itself (above): `line_chart`, `versus`, `code`, `screen`, `diagram`, `map`. |
| `script.figure_context` | `true` | A figure whose unit is left unsaid takes the one said before it (two sentences can make one `bars`). |
| `script.scene_fit` | `true` | No "open an app" scene for a sentence that opens something else. |
| `script.auto_templates` | `true` | The director also proposes `device`, `stamps`, `flip_counter`, `options`, `pile`, `radar`, `morph`, `sketch` and `kinetic_title`, and keeps away from the kind of graphic the cue next to it has. |
| `script.auto_transitions` | `true` | The director chooses how some cutaways come in and go by what is said, and shots and cutaways take turns at the camera moves. |
| `script.verb_bars` | `false` | A bar with no noun to name it is named by its verb. |
| `script.transition` | `dissolve` | How two camera shots are joined (`cut` = a plain jump cut). |
| `script.cutaway_fade` | 0.2 | Seconds a full-frame graphic / clip fades in and out (0 = hard cut). |
| `pip.enabled` | `false` | The presenter stays in a window over full-frame cutaways (a cutaway's own `pip` wins). |
| `pip.corner` | `bottom_right` | `bottom_right`, `bottom_left`, `top_right` or `top_left` (inside the graphics' safe zone). |
| `pip.size` | 0.32 | Window width as a share of the frame's short side (its height is 1.22 × that). |
| `pip.min_seconds` | 2.5 | A cutaway shorter than this takes the whole frame. |
| `framing.face` | `false` | `true` / `auto` / `false`: frame the shots on the presenter's face. OpenCV 4 uses its built-in detector; OpenCV 5 needs a ≈230 KB model in the user cache, downloaded once with `true` (the recipe's value) and only used if already there with `auto`. |

The recipe also turns off what would jump at every cut (slow push, per-shot noise reduction, zoom
punches), uses no music unless you set `music.file` (kept low under the voice, cuts not moved to
the beat) and puts the subtitles in the band under the graphics (`subtitles.y: 0.835`,
`check.safe_bottom: 0.88`).

### Shorts from the same project

A **short** is a stretch of the script rendered as a vertical video of its own: its sentences only, the
cutaways that fall inside them, the same framing on the face, subtitles and sound. Mark it in the script
(Spanish `[corto nombre]` … `[/corto]`):

```
How does a message travel?
[short packets]
Every time you send one, the phone cuts it into packets.
[bars data="Under the sea:95, By satellite:5" unit="%"]
And they travel apart.
[/short]
```

The marks are not cues (the cue in force goes on through them) and the long video ignores them: its plan is
the same, plus `"shorts": [{"name": "packets", "from_sentence": 1, "to_sentence": 2}]`. A short left open runs
to the end; shorts do not overlap. `sve plan` lists them with their estimated length.

```
sve render talk --short packets [--draft]      # one short (repeat --short for more); Spanish --corto
sve render talk --shorts                       # every short of the plan; Spanish --cortos
```

Each one goes to a new variant folder that never overwrites another — `v3CortoPackets` / `v3ShortPackets`
(+ `Borrador` / `Draft`…), files `<project>_corto_<name>` — and its `summary.json` has `short`. A camera shot
that also plays a sentence outside the short is trimmed halfway between the two sentences; a cutaway that starts
before the short (or ends after it) is clamped to it; cutaways placed by seconds of the long video and plan texts
are left out. A landscape project renders its shorts at 1080×1920 (`shorts` profile, framed on the face again);
`--profile` still wins.

**Shorts proposed by the engine** (`script.shorts: auto`, off by default). `sve plan` looks for stretches that
stand on their own and records them in `shorts` with `"_auto": "shorts"`, a `score` and a `why` (rendered like
any other short; `sve plan` runs again → proposed again). Every stretch of consecutive sentences found in the
recording that lasts `short_min`–`short_max` seconds and **starts with a question or a hook** (a first word like
*did you know*, *imagine*, *secret*, *nobody*, *never*, *mistake*, *truth* — `sabías`, `imagina`, `secreto`,
`nadie`, `nunca`, `error`, `verdad`… — or a figure) is a candidate, scored:

| Points | When |
|---|---|
| +3 / +2 | it starts with a question / with a hook word or a figure |
| −1 | its first word leans on what came before (`and`, `but`, `so`, `y`, `pero`, `entonces`…) |
| +2 / +1 | a full-frame graphic is shown inside it (a cue, or one the director proposed) / else it says a figure |
| +1 | it ends on a statement (`.` `!`), or with the script's last sentence |
| +1 | the sentence after it opens something new (a question or a hook) |
| +1 − \|s − 40\| / 40 | its length s in seconds: about 40 s is best |

The best ones that overlap neither each other nor a short written in the script are kept (`auto-1`, `auto-2`…).

| Key | Default | Meaning |
|---|---|---|
| `script.shorts` | `false` | `auto`: propose shorts (written marks work either way). |
| `script.shorts_max` | 3 | At most this many proposals. |
| `script.short_min` / `short_max` | 20 / 60 | Seconds a proposed short lasts (estimated from the sentences found). |

### A voice memo instead of a recording

The source of an `explainer` project may be sound only (a voice memo: `.m4a`, `.wav`, `.mp3`…). Nothing else
changes: the analysis runs on a plain stand-in picture (no scenes, no face), the script is matched to the
voice, and every shot of that source is drawn on the theme's own moving backdrop (the grid, circuit traces
with pulses, blinking chips of the pack — what is behind every full-frame graphic) with the voice going
through the same chain (`audio.clean_voice` included), so a stretch no graphic or clip covers is never black.

## The whole video with one command (`sve make`)

`sve make <project>` (alias `hacer`): the plan when there is none (`--force` makes it again), the footage
(fetched, or drawn by the engine when no clip is good enough), a draft render (`--final`: final quality),
the automatic review (`sve check`) and a short summary. Running it again keeps the plan, the clips and the
rendered segments. `--short NAME` (repeatable) / `--shorts` (Spanish `--corto` / `--cortos`) also render
those shorts of the plan once the video is settled, each checked like the video.

It works for **every recipe**. An explainer gets the whole review below; the others (`talk`, `unboxing`,
`haul`, `slideshow`, `vlog`…) the findings that apply to them: plan texts too short to read or outside the
safe zone, a face cut by the frame, a clip that stops moving, music covering the voice, the loudness. `sve
plan` and `sve render` never apply any of it: only `sve make` changes a plan that already exists.

**It reviews and fixes itself** (`domain/review.py`). Before rendering, the engine
places the plan on the video (nothing is rendered for this) and looks for what a viewer would notice; each
finding has a fixed remedy, applied once, and the footage is fetched again for anything it added:

| Finding | Remedy |
|---|---|
| `cutaway_too_short`: less on screen than it takes to come in and be read | proposed by the engine: it starts a word earlier when the presenter was already seen 1.5 s, else it is removed · written by hand: a decision |
| `cutaway_left_out`: it does not fit (its sentence is missing, the next one starts at once) | proposed: removed · by hand: a decision |
| `text_too_long_to_read`: its words need longer than it is shown (`review.read_cps`; words the voice says at the same time count 30 %: they are read along) | an engine card is shortened (fewer words, fewer items, no line under a figure) · by hand: a decision |
| `cutaway_too_long`: a full-frame graphic or photo over `review.graphic_max` | it ends earlier and the presenter comes back for the rest of the sentence (a cue spanning several sentences: a decision) |
| `camera_too_long`: the presenter alone longer than the director allows (+ `review.camera_slack`) | the director proposes footage for that stretch · nothing to propose: a decision |
| `sentence_unmatched`: a script sentence not found in the recording | a decision |
| `broll_low_relevance`: a fetched clip whose match score is under `review.clip_match` (off by default) | another clip → a drawing → removed (by hand: another clip, then a decision) |
| `face_out_of_frame`: the crop of a camera shot (framing, punch-in, slow zoom at its closest) cuts more than 10 % of the presenter's face (the face the analysis found: `framing.face`) | framed on the face again → plain framing (no punch-in, no slow zoom; kept when the punch-ins are placed again) → a decision |
| `text_too_short`: a plan text (unboxing card, hook…) shown less than it takes to read | a text anchored to a shot stays to the end of the next shot (when that one has no text) · else a decision |

Then it renders and runs `sve check`; what the check finds on screen is fixed the same way and the video
rendered again (only what changed; at most `review.rounds` renders):

| Finding (render) | Remedy |
|---|---|
| `frozen_picture`: a clip that stops moving | another clip for the same cue (the next candidate of its search; `review.clip_tries`) → it ends where it stops → a drawing of its sentence (engine cues) → removed |
| `text_outside_safe_zone` | a plan text: its `y` moved by what is out · a subtitle, or a text under the buttons on the right: a decision |
| `music_covers_voice`: the music less than `check.music_min_under_voice_lu` under the voice while it speaks | the music lowered by what was missing + 1 dB (`music.under_voice_db` with `music.relative_to_voice`, else its two volumes) |
| `loudness_off`, any other error of the check | a decision |

**The remedy ladder** (`review.ladder`, on). A finding may have several remedies, tried in order, one per
round: a remedy that did not hold is never tried twice and the next one is tried; with none left it becomes
a decision. A b-roll clip that does not work gets **another clip** first: the plan entry keeps the clips
turned down in `_rejected` and `sve broll` / `sve make` take the next candidate of the same search (never
one turned down, never one already on screen). Then a **drawing**: the card a director's cue carries
(`fallback`) or the director's card for the sentence (`domain/director.card`), of a kind it has not had
(`_was`). Then it is removed. A card whose text is too long is shortened, then drawn as another kind of
graphic, then removed. A plan entry a remedy changed keeps the codes in `_fixed`; what was removed is never
proposed again.

**One folder per run.** Each round renders a new attempt; once a later attempt is rendered, the one it
replaces (made by the same run) is deleted, so a run leaves one version folder — the last attempt's, with
its own number (`v1Borrador_2` when two rounds were needed). A folder that existed before the run is never
touched. `review.keep_attempts: true` keeps every attempt.

**Settings it adjusts.** A remedy that is a setting (the music level) is not written to project.yaml: it is
kept in `review.json` (`"settings"`), used by every later `sve make` and `sve render` (both say so in the log),
and listed under `TO DO` by `sve report`. `"settings_from"` is what the project said at that moment, the track
and the other music levels included: when you change any of them in project.yaml afterwards, yours is used and the
adjusted one is not (`sve make` measures again). A name or a value that is no setting is left out, and the log says so.

What was fixed and the **decisions** left — each with its options — are printed and written to
`<project>/review.json`; `sve report` shows them first, under `TO DO` (and a count under `MAKE`). That list is the only thing a person
(or the assistant coordinating the engine) has to answer.

| Key | Default | Meaning |
|---|---|---|
| `review.rounds` | 3 | At most this many renders. |
| `review.read_cps` | 15 | Characters a viewer reads per second. |
| `review.graphic_max` | 6.0 | Seconds a full-frame graphic or photo stays at most (0 = off). |
| `review.camera_slack` | 1.5 | Seconds the presenter alone may run over the director's limits before it counts. |
| `review.ladder` | `true` | Several remedies per finding, tried in order (above), and the findings of every recipe; `false` = the remedies of before (explainer only). |
| `review.clip_tries` | 2 | Other clips (the next candidates) tried for one b-roll cue before a drawing. |
| `review.clip_match` | 0 | A fetched clip whose match score (vision model) is under this is replaced (`broll_low_relevance`); 0 = off (`broll.min_match` is 0.27). |
| `review.faces` | `true` | Look for faces cut by the frame (needs `framing.face`). |
| `review.keep_attempts` | `false` | Keep the folder of every render of one `sve make`. |

## Local decider (optional)

Some of the engine's judgments are closed questions asked by the pure domain code (`domain/decide.py`):

| Question | Asked by | Options |
|---|---|---|
| `label_words` | the notes around the presenter | the unsure candidates and the sentence's other words: which are conjugated verbs (those are never notes; every other word is) |
| `title_span` | an illustrated card's title | 2–4 short spans of the sentence |
| `is_comparison` / `bar_labels` | bars drawn from a sentence | yes / no · candidate names per bar |
| `action` | an animated `scene` | the 13 actions + none |
| `icon` | a card's illustration | a shortlist: the things the sentence names, the rules' pick, the topic's illustration, none |
| `card_type` | what the director draws | the candidate drawings |
| `shorten` | a card too long to read | shorter versions |
| `product_name` | `sve products` / `sve plan` with `vision.naming: decider` | CLIP's best names for the product (with its best frame) |
| `clip_shows` / `clip_lively` | b-roll near the thresholds | is it related, even loosely? · does it look clear? (yes / no, with a frame); only a sure "no" (≥ 0.85) turns a clip down, and the next candidate is fetched before any drawing (`cache/footage_rejected.json`) |

Which stages may answer each question is `ROUTES` in `domain/decide.py`, set from a labeled set of 215
real questions (re-measured 15 Nov): `label_words`, `title_span`, `shorten`, `clip_shows` and `clip_lively`
go to the language model — it beat the rules on notes (verbs found, per word, 51 → 90 %; whole sentences
16 → 74 %), titles (59 → 85 %) and shortened cards (50 → 60 %), and it sees the frame of a clip; the rest
(`is_comparison`, `bar_labels`, `action`, `icon`, `card_type`) stay with the rules, which were right more
often on scene actions, illustrations and the kind of drawing (87 / 60 / 87 % against 37 / 50 / 63 %). The
zero-shot classifier helped nowhere, so today it is never loaded (it stays available for a route that needs
it). With the routes measured, a 2-minute script asks the language model about 15 questions (≈20 s).

The rules answer each with a confidence. Questions under `decider.threshold` go, in batches, first to a
small zero-shot classifier (when their route has it and the question has a hypothesis), then to a local
language model through Ollama (which sees the frame for clip questions; pictures larger than 960 pixels are sent scaled down); the vision model is unloaded before it and every model
after its batch. A model's answer replaces the previous one only when it is one of the options and at least
as sure (and, for the language model, at least `decider.llm_min`). The language model answers with an
option letter; its confidence comes from the token probabilities (when the server cannot force the answer's
format it answers in free text and the letter is read from it). `sve plan`, `sve broll` and `sve make` run
their step twice: once with the rules (writing down the questions) and again with the answers, which are
kept in `cache/decisions_<id>.json` (asked again when the models or `ROUTES_VERSION` change).

| Key | Default | Meaning |
|---|---|---|
| `decider.enabled` | `false` (`auto` in `explainer`) | `auto` = use what is installed · `true` = may download the small model · `false` = rules only. |
| `decider.threshold` | 0.8 | The rules' answers less sure than this go to the models. |
| `decider.nli_model` | `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7` | The small classifier (`pip install 'social-video-editor[decider]'`). |
| `decider.llm` | `auto` | `auto` = when a local Ollama server has `llm_model` · `false` = never. |
| `decider.llm_model` | `qwen3.5:9b` | The local language model (`ollama pull qwen3.5:9b`). |
| `decider.llm_start` | `true` | The Ollama server is not running → the engine starts it (`ollama serve`) when a step needs the language model and stops it when the command ends, after unloading the model. A server that was already running is left as it was; one on another machine (`OLLAMA_HOST`) is never started; one the engine started is left running when another program has a model loaded on it. `false` = never start it (rules only when it is not running). |
| `decider.llm_min` | 0.5 | A language-model answer less sure than this keeps the previous one. |
| `decider.timeout` | 60 | Seconds per language-model request. |
| `decider.device` | `cpu` | Device of the small classifier (`cpu`, `mps`, `cuda`). |

`OLLAMA_HOST` (default `127.0.0.1:11434`) points to another server; `SVE_OFFLINE=1` uses neither model.
Ollama does not have to be kept running: with it installed and the model pulled, the engine starts the
server for the commands that need it and stops it afterwards (`decider.llm_start`), so nothing stays in
the background between videos. `sve doctor` never starts it.

## Third-party footage (`sve broll`)

A `[broll query="a phone on a table"]` cue (or a `{"type": "broll", "query": …}` cutaway in any plan)
asks for a clip the engine fetches itself:

```
sve plan   <project>
sve broll  <project> --dry-run     # lists what it would fetch; downloads nothing, changes nothing
sve broll  <project>               # footage/<clip>, footage/credits.json, plan.json updated
sve render <project> --draft && sve check <project>
```

**Where clips come from** (`broll.sources`, tried in this order; the first that gives a usable clip wins):

| Source | Kind | Needs | What is used |
|---|---|---|---|
| `official` | `official` | yt-dlp (the `[music]` extra) and a list of brands | Only videos published by the **official channel of a brand you list**, and only when the query names that brand (or the cue says `brand="…"`). The search runs inside that channel, every result must carry its channel id and the download itself is filtered by it. Never other creators, news, films or music. |
| `pexels` | `stock` | `PEXELS_API_KEY` (free) | Pexels videos. |
| `pixabay` | `stock` | `PIXABAY_API_KEY` (free) | Pixabay videos. |
| `wikimedia` | `stock` | nothing | Wikimedia Commons videos under CC0, public domain, CC BY or CC BY-SA (`broll.licenses`); anything else (non-commercial, no-derivatives…) is refused. |

API keys are read from **environment variables only** — never write them in a file. `sve doctor` shows
which sources are ready. A cue can ask for one source: `[broll query="…" source=wikimedia]`.

**Brands.** `broll.brands` (settings) or `packs/<pack>/brands.yaml` list the brands whose own channel may
be used:

```yaml
brands:
  - {name: Acme, channel_id: UCxxxxxxxxxxxxxxxxxxxxxx, aliases: [Rocket Phone]}
```

`channel_id` is the channel's permanent id (24 characters starting with `UC`), not its handle: a handle
can be taken by anyone, an id cannot be imitated. Check each one yourself before listing it.

**How a clip is chosen.** Candidates are filtered (license, at least `broll.min_height` pixels, not
heavier than `broll.max_megabytes`, not longer than `broll.preview_minutes`) and ranked: the frame's
orientation first, enough pixels to cover the frame, long enough for its time on screen. Each one that
is downloaded is looked at:

- **Printed text** (titles, captions, labels on a slide) is searched four times per second with OpenCV
  (no model: letter-sized shapes joined into two-tone lines; rows of app icons, fabric or a phone's own
  screen are not text). The piece and the crop with no text are preferred; a clip whose best piece still
  shows text in more than a quarter of its frames is skipped (`broll.text: true` allows text).
- **What it shows**: with the vision model (`vision.enabled`, the `[vision]` extra) the clip and the
  piece that show the query best win among `broll.candidates`; without it the first clip is used, the
  piece with no text nearest its middle.
- **How it fills the frame**: a clip of another shape (a wide clip in a vertical video keeps only a third
  of its width) is framed by **where its subject is** (strong edges and what differs from the colour of
  its border): a subject that fits whole in the crop is cropped around
  (`focus_x` / `focus_y`); a wider one is
  shown **whole and large** over a blurred copy of the clip (`fit`: the share of the clip shown across the
  frame), never cut in half; a scene with detail everywhere (a landscape, a room) is cropped where the
  query shows best and there is no text, of five places from one side to the other. A clip that keeps
  most of itself is centered.
- **Stills first**: the stills the libraries give (`thumb`) of the best `broll.thumbnails` candidates
  are judged before any video is downloaded; the ones clearly off the subject or dull are left out and
  the rest are downloaded best first.
- **Does it show what is said?** With the vision model, relevance is the best of the likeness to the
  query and to the sentence itself (`said`; the text model reads Spanish). Under `broll.min_match`
  (0.27; an unrelated clip scores ≈0.22, a right one ≈0.28) the clip is not used.
- **Is it interesting?** `interest` = how much more it looks like something happening
  (`broll.lively`: hands using a phone, a product in action…) than like a backdrop (`broll.dull`: an
  abstract loop, a wallpaper, a shop front, a still), a little more when it clearly moves, less when it is
  a still picture. Under `broll.min_interest` (0.05) it is not used: dull clips are left out.
- **Nothing passed?** With `broll.fallback_card` (on) the engine draws the moment instead, by what the
  sentence says: figures compared → `bars`; a quoted source → `headline`; a figure → `number`; three or more items → `list`; something doing something → `scene`
  (an animated illustration: an app swiped away, a battery draining…); else a `title` with the
  illustration of what it names. The director never draws the same kind twice in a row, and a figure is
  shown directly (it is not searched for).

A clip is never used twice in a video. Between clips that score nearly the same, one of an author the video does not
show yet goes first (two clips of one author found with close searches are often the same shoot), and so does one that
shows something else than the clips already on screen (read from its title or its page: "a hand with a phone" again). That only changes
the order or adds downloads: when none of those will do, the ones the scores put first are tried too. A file already in `footage/` is never replaced: the new clip gets another name (`…_2.mp4`). Each clip
is written down in `credits.json` before it is put there.

Only the piece that is used (plus half a second on each side) is stored: a stock clip is cut out of the
download (picture only, re-encoded), an official one is downloaded again as that piece alone, in full
quality, after a 360p preview was looked at. The stored piece is checked for text once more in full
quality. Search answers are cached for a day in the project cache.

**What it writes.**

- `footage/<source>_<id>_<words>.mp4` — the clip.
- `footage/credits.json` — one record per file: `file`, `sha256`, `source`, `kind`, `url` (its page),
  `author`, `license`, `downloaded_at`, `query`, `used` (whether the plan uses it), and for official clips
  `brand`, `channel_id`; `piece`: the seconds of the original video that were kept; `behind`: when it is seen under a
  graphic (`graphic`, `start`, `end`: seconds of the video as the plan was then); `turned_down`: it was refused for a cue, so
  it never goes behind a graphic by itself, also when that cue is gone.
- In a graphic that asked for a clip behind it (`backdrop_query`): `backdrop: {broll, footage, start, focus_x, focus_y}`. It
  is looked for like any other, but nothing is drawn or removed when there is none, a stock clip has no time limit there
  and it gets no caption on screen (`credits.txt` names it, with its time).
- In `plan.json`: the cutaway's `file`, `clip_start` and `focus_x` / `focus_y` (where it is cropped); `seconds` when its time on screen is over the
  limit of its kind (`broll.max_seconds`); and, with `broll.credit`, a `lower_third` caption (`Video` +
  author and library, or the brand) the first time each author or brand is on screen (`"_auto": "credit"`).
  The previous plan is kept as `plan_previous.json`.
- At render time, `vN/credits.txt`: one line per clip shown, for the video's description, in the project's
  language (`language: es` by default: `Video: Ana / Pexels, Licencia de Pexels — <page>`, `Video: Acme (canal
  oficial) — <page>`). The author is shortened as on the caption, a little longer (up to 48 characters): a
  commons' "Name derivative work of / …" or "Name (team, …)" keeps "Name"; `credits.json` keeps it whole.

A cutaway that already has its file is left alone (`--force` fetches again). A file outside `footage/`
is your own clip: it needs no record.

**Cleaning up.** Clips that were turned down or replaced stay in `footage/` (`"used": false` in
`credits.json`), and search answers stay in `cache/footage_search.json`. `sve broll <project> --clean`
(`--limpiar`; `--unused` / `--sin-usar` is the same) lists them with their size and deletes nothing; with
`--yes` (`--si`) it deletes them: the clip, its record and its cached frame (`cache/footage_frames/`), and the
search cache. Only a regular file really inside `footage/` whose record says `"used": false`, and that is still
the file that was downloaded (its `sha256`), is deleted. When in doubt it stays. Never touched, and listed with the reason:

- a clip the project names anywhere: in `plan.json`, `plan_previous.json` or another `plan*.json` next to them, in
  `project.yaml` (any key or value), or in the script or another `.md` of the project folder (`script.md` and `guion.md`
  may both be there). Its file name in any folder or case is enough, and so is a path that leads to it (through a link,
  also one inside a source folder, or to the folder that holds it). `used` in `credits.json` follows the same rule for
  the current plan;
- a clip a rendered version shows (`plan_used.json` of any folder of the project): without it that version could not
  be rendered again. To let it go, delete the version first;
- a file that is not the one downloaded (you put your own video under its name), or whose record has no `sha256` to
  tell (records written by hand or by old versions): delete it by hand if you do not want it;
- a clip nothing names whose record (or another record of the same file) does not say it is unused: `sve broll
  <project>` brings the records up to date;
- links and what is behind them, there or not (a link to a disk that is not connected keeps its record), and a record
  that points outside `footage/`. A file without a record is yours.

Nothing at all is deleted, not even the search cache, when there is no `plan.json` or when a plan (a rendered version's
too), a script or `credits.json` cannot be read (`sve broll` does not write over such a `credits.json` either). A file
that could not be deleted (locked, a read-only folder) is listed as such and keeps its record. **Other projects are not
looked at**: before `--yes`, check that none of them names these clips by their path. `sve report` shows the count and size of unused clips.

**Without a project.** `sve broll --query "…"` finds clips for any other use:

```
sve broll --query "a phone on a table" --vertical          # cache/broll/a_phone_on_a_table/sheet.jpg
sve broll --query "a phone on a table" --pick pexels:123,pixabay:45
```

The first command downloads no video: it makes a sheet with the still of each clip, its id, length, size, license
and author (the same list is printed), and writes `candidates.json` next to it. `--count` (12, at most 60) clips
are taken from the sources in turns; `--source` keeps some of them (`pexels`, `pixabay`, `wikimedia`). `--pick`
downloads the ones named (the number alone is enough when only one source has it) into the same
folder, with `credits.json` (the same record as in a project; `file` is relative to that folder) and
`credits.txt` for the video's description. With `--vertical` (1080×1920) or `--landscape` (1920×1080) — in either
command — the whole clip is framed around its subject, by the same rules as a plan's clips, picture only;
without them the file is kept as the source gives it. `--out` chooses the folder: nothing in it is replaced or deleted
unless this command wrote it and nobody changed it since (another file gets another name, `sheet_2.jpg`; a
`candidates.json` made by something else, or edited before a new search, stops the command), and the folder of a rendered
version is refused. `--language es|en` the language of the
search and of `credits.txt` (by default the base recipe's; with `sve broll <project> --query`, the project's settings
are used). `broll.licenses`, `broll.min_height`, `broll.max_megabytes` and `broll.preview_minutes` apply; a clip
without an accepted license or without its page is never downloaded. Several `sve` may work in one folder at once:
each one adds its records to the others'. In `credits.txt`, a record without a license (written by hand) is listed as of
unknown license. Official channels are not searched here: their
footage is only used in the short pieces a plan decides.

**Limits and checks.** No number of seconds makes other people's footage safe to use; short pieces,
allowed sources and a record of every file lower the risk and leave a trail. `sve check` warns about:
`third_party_too_long` (a clip on screen longer than `broll.max_seconds` of its kind),
`third_party_share` (official footage over `broll.max_share` of the video) and `footage_without_record`
(a file in `footage/` that is not in `credits.json`, or that changed since it was recorded).

| Key | Default | Meaning |
|---|---|---|
| `broll.sources` | `[official, pexels, pixabay, wikimedia]` | Sources tried, in order. |
| `broll.candidates` | 2 | Clips downloaded per cue for the vision model to choose from. |
| `broll.search_limit` | 12 | Results asked of each source. |
| `broll.max_seconds` | `{official: 5, stock: 8}` | Longest a clip of each kind stays on screen. |
| `broll.max_share` | `{official: 0.15}` | Share of the video a kind of footage may take (checked by `sve check`). |
| `broll.credit` / `credit_seconds` | `true` / 3 | The credit caption and how long it stays. |
| `broll.min_height` | 720 | Short side in pixels below which a clip is not used. |
| `broll.max_megabytes` | 250 | Heavier files are not downloaded (for an official video: its preview). |
| `broll.licenses` | `[cc0, pd, cc-by, cc-by-sa]` | Open licenses accepted from a commons. |
| `broll.framing` | `crop` | How a clip of another shape fills the frame: `crop`, `blur` (blurred borders) or `auto`. |
| `broll.text` | `false` | `true`: clips that show printed text may be used (otherwise they are avoided). |
| `broll.min_match` | 0.27 | Vision score under which a clip shows neither the query nor the sentence (not used). |
| `broll.min_interest` | 0.05 | How alive a clip must look (lively − dull, by the vision model; 0 = any). |
| `broll.lively` / `broll.dull` | (lists) | What an interesting clip / a backdrop looks like, for the vision model (English). |
| `broll.thumbnails` | 8 | Candidates judged by their still before any video is downloaded. |
| `broll.fallback_card` | `true` | No clip passes: the engine draws the moment instead (number, list, scene or title). |
| `broll.preview_minutes` | 12 | Videos longer than this are not looked through (any source). |
| `broll.brands` | `[]` | Brands whose official channel may be used (a pack's `brands.yaml` adds to it). |

## Edits cut to a song (the `edit` recipe)

Give it a folder of photos, a few clips if you have them, and a song (`music.file`): `sve plan` does the rest.

```yaml
recipe: edit
sources: [photos, clips/sea.mov]
settings:
  music: {file: music/song.mp3}
```

- **The part of the song** goes around its drop, in whole bars, and never starts in the middle of a sung line.
- **Three lights.** The bars before the song goes quiet are the day, the quiet ones the sunset, and from the drop on it is
  night. Each photo goes to the light it has (its hour, else its brightness); the ones shown least go first.
- **The words of the title** fill the frame exactly when they are sung (the song is transcribed once), and the photos behind
  them say the same: *night* brings photos taken at night, *sun* brings daylight.
- **Places** are a small sign with the name of the city of the photos (GPS + the atlas of the package, offline).

| Key (`edit.`) | Default | Meaning |
|---|---|---|
| `length` | 58 | Seconds at most. |
| `drop_at` | 0.5 | Where in the video the song explodes (share of its length). |
| `words` | `auto` | The title's words when sung; your own `[{text: GO, at: 63.2}]` (seconds of the song); `[]` = none. |
| `places` | `true` | Cities by GPS; your own `[{name, lat, lon}]`; `false` = none. |
| `place_km` | 20 | How close to a place a photo has to be. |
| `use_3d` | `true` | Tunnels and wheels in Blender; without it, or with `false`, they are bursts. |
| `favorites` | `[]` | Photos that get a moment of their own: names, or `{photo, as: depth \| silhouette, mood: day \| sunset \| neon, place, focus: [x, y]}`; `at: end` closes the video with it; `behind: [names]` = what it has at its back; the ones with the same `group` are shown together. |

### Montage shots

```json
{"type": "montage", "style": "silhouette", "subject": "statue.jpg", "photos": ["a.jpg", "b.jpg"], "beats": 8,
 "look": "sunset", "rate": [1, 4], "words": [{"text": "NIGHT", "at": 1.2, "end": 2.4}]}
```

| Key | Default | Meaning |
|---|---|---|
| `style` | `burst` | `silhouette` (a cut-out subject rising from the bottom edge with a thin line around it; behind it each photo comes in filling the whole frame, out of focus, between the corners of a viewfinder; then it is taken and becomes a large paper print, taped, sharp and in its own colors), `burst` (full-frame photos), `depth` (one photo opened in two layers), `tunnel` and `wheel` (3D, Blender). |
| `photos` | required | Paths. |
| `subject` | required by `silhouette` | The photo whose subject is cut out. |
| `captions` | `[]` | One per photo: what is written by hand on its print (`null` = nothing). Shown only where the cut-out leaves room to read it. The `edit` recipe writes the place and the day of each photo. |
| `beats` / `dur` | | Its length, in beats of the song or seconds. |
| `rate` | 4 / 2 | Photos per beat: a number, or from one to another. Changes always meet the beat; 12 a second at most. |
| `look` | `day` | `day`, `sunset`, `neon`. |
| `words` | `[]` | `text`, `at`, `end` (seconds of the shot; `at` under 0 = it was there before the cut), `y`. They go behind the subject, where they can be read. |
| `flicker` | `false` | The typeface changes with every photo. |
| `focuses` | found | One `[x, y]` (or `null`) per photo: what stays in the frame when it is cropped. |
| `focus` | found | `[x, y]`: where to look in a `depth` photo with nobody to cut out. |

Cut-outs use Apple Vision (macOS 14+, extra `[apple]`), HEIC photos the extra `[heic]`, and 3D styles
[Blender](https://www.blender.org) (`$SVE_BLENDER` says where it is). `sve doctor` tells which are ready; everything else works
without them. Photos are prepared once (`cache/montage/`).

## Photos and slideshows

Still photos can be sources too: in `project.yaml`, a source may be a photo (`.jpg`, `.jpeg`, `.png`,
`.webp`, `.tif`, `.bmp`; `.heic` / `.heif` when `pillow-heif` is installed) or a **folder**, scanned
recursively (hidden files skipped; each photo becomes one source, sorted by path). Absolute paths are
fine. Photos only need their media info — no proxy, audio analysis, Whisper or scene detection:

| Media info key | Meaning |
|---|---|
| `image` | `true` for a photo. |
| `width`, `height` | Displayed size (EXIF orientation applied). |
| `orientation` | EXIF orientation (1–8). |
| `taken`, `taken_from` | Capture time (ISO, local time) and where it came from: `exif_original` (DateTimeOriginal), `exif` (DateTime, tag 306) or `mtime` (file modification time). |

```yaml
recipe: base
sources:
  - /path/to/album            # a folder: every photo inside it, recursively
settings:
  slideshow: true
  output: {width: 1920, height: 1080}
  photo: {duration: 4.5}
```

### Photo shots

```json
{"type": "photo", "source": "/path/to/album/IMG_0042.jpg", "duration": 4.5, "motion": "zoom_in", "transition": "fade"}
```

| Key | Default | Meaning |
|---|---|---|
| `source` | required | The photo: a source index, a source id, or a path (the planner writes the path). |
| `duration` | `photo.duration` (4.5) | Seconds on screen (whole frames). Beat alignment changes it; edit freely. |
| `motion` | alternating | Ken Burns move: `zoom_in`, `zoom_out`, `pan_left`, `pan_right` or `none`. |
| `motion_amount` | `photo.motion_amount` (0.06) | Maximum zoom of the move (0.06 = 6 %; pans travel the room that zoom leaves). |
| `auto_tone` | `photo.auto_tone` (0) | Exposure fix strength for this photo (0–1). |
| `transition` | `cut` | As any shot (the planner uses `photo.transition`, `fade`). |
| `framing` | `framing.mode` | `auto` (blurred background when the aspect ratio differs a lot — the same rule as video), `blur`, `crop` (cover) or `fit` (black bars). |
| `focus_x`, `focus_y` | `framing.focus_x/y` | Crop center with `crop`. |
| `color` | — | Per-shot `warmth` / `vignette` overrides. |

Rendering: the EXIF orientation is applied first; if `sve enhance` made an enhanced copy
(`cache/photos/`), it is used instead of the original. Every frame is resampled at sub-pixel
positions from a canvas slightly larger than the output, so the slow motion has no jitter. The
segment has a silent audio track, like polaroid and collage shots.

### `sve plan` for photos

When the settings have `slideshow: true`, or every source is a photo, `sve plan` proposes one photo
shot per photo in **chronological order** (capture time, then file name and path), `photo.duration`
seconds each, entering with `photo.transition` and alternating gentle motions (zoom in, pan right,
zoom out, pan left; photos whose aspect differs a lot from the output's — portrait photos in a
landscape video — only zoom in / out). Each shot's `note` is its capture time. With mixed
sources and no `slideshow`, the regular video plan is made from the videos only.

**Near-duplicates and blurred photos** (off by default, so existing plans do not change). With
`photo.skip_duplicates: true` (`omitir_duplicadas`), photos next to each other in that order that show the
same scene — a signature of their brightness steps differs by at most `photo.duplicate_difference`, and
they were taken at most `photo.duplicate_seconds` apart — form a group and only the sharpest is shown. With
`photo.skip_blurred: true` (`omitir_borrosas`), a photo is left out when its sharpness (variance of the
Laplacian at 512 pixels, the measure of the video samples) is under both `photo.min_sharpness` and
`photo.blur_share` × the album's median, **and** it lost its finest detail (a smooth but sharp picture —
fog, a sky — is kept). Each photo is read once (OpenCV) and measured in `cache/photo_quality.json`; a photo
that cannot be read is kept, and no setting leaves out every photo. What was left out is in the plan
(`skipped_photos`: `source`, `reason` `duplicate` | `blurred`, `why`, and for a duplicate the photo `kept`),
in the log of `sve plan` and in `sve report`; nothing needs to be reviewed by hand.

### `sve enhance` (alias `mejorar`)

`sve enhance <project> [--force]` prepares the photos for the output size, never touching the originals:

- short side below the output's (e.g. 640×480 for 1080p): enlarged ×4 with Real-ESRGAN
  (`RealESRGAN_x4plus`, optional extra `pip install -e ".[enhance]"`), then reduced with Lanczos to the
  output short side. Without spandrel / torch / the model file, Lanczos + a mild unsharp mask is used;
- short side above `enhance.headroom` × the output's: only reduced to that (room for Ken Burns, faster render);
- otherwise the original is used as is.

Results: `cache/photos/<hash of path + modification time>.jpg` (JPEG quality 95). Photos already done
are skipped (a replaced photo gets a new hash).

### Settings

| Key | Default | Meaning |
|---|---|---|
| `slideshow` | `false` | `sve plan` makes a photo slideshow (automatic when every source is a photo). |
| `photo.duration` | 4.5 | Seconds per photo proposed by the planner. |
| `photo.transition` | `fade` | Transition between photos proposed by the planner. |
| `photo.motion_amount` | 0.06 | Maximum Ken Burns zoom (at most 0.25). |
| `photo.skip_duplicates` / `skip_blurred` | `false` / `false` | Leave out near-duplicates (the sharpest of a group is shown) / clearly blurred photos (see above). |
| `photo.duplicate_seconds` / `duplicate_difference` | 30 / 0.2 | Near-duplicates: taken at most this far apart (when both times are known) / share of the signature that may differ (a 5 % reframing ≈ 0.15; unrelated photos ≥ 0.4). |
| `photo.min_sharpness` / `blur_share` | 60 / 0.3 | Blurred: sharpness under this and under this share of the album's median (a sharp photo ≈ 500–2000). |
| `photo.auto_tone` | 0 | Gentle automatic exposure fix at render time, 0–1 (0 = off; the `slideshow` recipe uses 0.6). Dark or backlit photos get a smooth lightness lift (CIE Lab: blacks and whites stay put, hue kept) plus a little local contrast; backlit photos (people in shadow before a bright window or sky) get their shadows lifted locally along an edge-aware illumination map, so the bright areas stay as they are; well-exposed photos are left untouched. Applied before framing, so the blurred background matches. A shot may override it with `"auto_tone"`. |
| `color.warmth` | 0 | Photos only: gentle warm tint, 0–1 (0 = off). |
| `color.vignette` | `false` | Photos: strength 0–1 (`true` = 0.5); videos keep their on/off vignette. |
| `enhance.model` | — | Path of the Real-ESRGAN `.pth` file. Default: `RealESRGAN_x4plus.pth` in the user cache's `models/` folder (`$XDG_CACHE_HOME/social_video_editor/models/`, else `%LOCALAPPDATA%\social_video_editor\models\` on Windows, `~/.cache/social_video_editor/models/` elsewhere), then the earlier `$XDG_CACHE_HOME/social-video-editor/models/` and `~/.cache/social-video-editor/models/` (never downloaded automatically). |
| `enhance.device` | `auto` | `auto` (NVIDIA `cuda`, else Apple GPU `mps`, else CPU), `cuda`, `mps` or `cpu`. A GPU that is not available, or that fails, falls back to the CPU. |
| `enhance.tile` | 384 | Tile size in pixels (the model works tile by tile to bound memory). |
| `enhance.headroom` | 1.25 | Large photos are reduced to this × the output short side. |

---

## Composed music

`music.file: compose`: the engine writes an original instrumental track for the video — no samples, no
loops — into `cache/compose/`, with `<track>.origin.json` next to it (engine version, preset, seed, tempo,
key, sections, SHA-256 of the samples and of the score). It follows the video: a hit on frame 0; the chorus on
the first word of the question; a tense part at the conflict and another at
the twist (at most 8 s); an emotive outro with a 1 s fade. These moments come from the script's `#` arc headings, else from
the first question, the full-screen graphics (the twist is the first sentence after the last one, at 55–90 %)
or the 72 % point; without sentences, from the cuts at 30 % / 72 %. The music never stops: a tense
part is a low chord that rubs, a heartbeat, a clock and a rise; with `silences: true` it is a silence instead, cut dead in 60 ms. The beat grid is exact and continuous
inside a run of music, and an entry after a silence or a tense part lands exactly on it (`sve check` reviews the cuts against
that grid). Pack presets: `music: {preset: name, presets: {name: {base: trap, bpm: …, key: …, mode: …,
progressions: …}}}`. The render writes `summary.music_composed` (file, origin, preset, seed, bpm, key,
sections) and copies the proof to `vN/music_origin.json` (`summary.music_origin`); `sve report` shows the
preset, tempo, key and sections on its MUSIC line. `sve check` judges cuts off the beat only when the edit puts
them there (`music.cuts_on_beat`, `align: exact`, a shot with `beats`: an explainer cuts on the voice, so the
metric is kept in `check.json` without a warning), and a silence of the mix inside one of the track's own
silences is by design up to `check.composed_silence_max_sec` (1.5 s; longer, the gap is in the voice). A
loudness jump at a cut where the voice stem shows speech starting or stopping after a pause the music fills is
not a jump of the edit (`cut_jumps_speech` in `check.json`).

## Playlists, AutoMix and long videos

### `music.playlist`

```yaml
settings:
  music:
    playlist: [set/first.mp3, set/second.mp3, /abs/path/third.flac]   # or one folder: "set"
    automix: {max_overlap: 10}                                         # optional, see below
  photo: {fit_to_music: true}
```

Entries are files or folders (a folder = its audio files sorted by name), absolute or relative to
the project folder, then the workspace `music/` folder, then the workspace. `music.file` keeps its
single-track meaning; `music.file: none` disables the playlist too. With a playlist the songs are
mixed into **one continuous track** (AutoMix, cached as `cache/automix/mix_<hash>.wav`), which then
goes through the regular music chain (volume, ducking, fade-in at the start, fade-out ending exactly
at the end of the video). `music.start_at` (seconds) still applies, to the mix; `auto` means 0.

AutoMix, per song: every song is brought to the same integrated loudness; leading silence and the
record's long fade-out are trimmed; a song leaves at the end of a musical phrase (8 bars from its
first downbeat, 4/4) before its outro gets quiet, and the next one enters on its first strong
downbeat (a long quiet intro is skipped, an energetic one kept). When the tempos are within
`tempo_tolerance` (also at half / double tempo), the outgoing tail is time-stretched (Rubber Band;
FFmpeg `atempo` when it is not installed) to the incoming tempo over 8, 4, 2 or 1 bars so the beats
line up, with the incoming first downbeat on an outgoing downbeat; otherwise a short crossfade at a
phrase end. Both use an equal-power crossfade with a bass swap: the incoming song starts high-passed
(the cutoff opens from `crossover_hz` to full over the overlap), the outgoing one loses its lows in
the second half.

| Key (`music.automix.…`) | Default | Meaning |
|---|---|---|
| `enabled` | `true` | `false` (or `automix: false`): songs one after another with a plain 2 s crossfade. |
| `max_overlap` | 12.0 | Seconds: longest beat-matched transition. |
| `short_overlap` | 3.5 | Seconds: transition between songs whose tempos differ a lot. |
| `tempo_tolerance` | 0.08 | Tempos within ±8 % (×1, ×2, ×½) are beat-matched. |
| `target_lufs` | −16 | Integrated loudness every song is brought to before mixing. |
| `crossover_hz` / `gentle_hz` | 250 / 150 | Start cutoff of the incoming high-pass (beat-matched / short transition). |
| `silence_db` | −50 | Leading / trailing silence threshold (dBFS, 0.1 s RMS). |
| `intro_drop_db` / `outro_drop_db` | 6 / 9 | An intro / outro this far below the song's body level is quiet (skipped / cut). |
| `end_fade` | 3.0 | The last song fades out over this many seconds where its outro starts. |
| `min_play` | 20 | Seconds every song plays outside its transitions (when it is long enough). |
| `phrase_bars` | 8 | Out-points on multiples of this many bars. |
| `short_loud_db` | 3.0 | Short (not beat-matched) crossfade: the outgoing tail and the incoming head must stay within this many dB of their song's body level. |
| `short_search` | 30 | Seconds searched for that: back from the outro for the out-point, into the intro for the in-point (0 = off). |

A short crossfade cannot hide a quiet stretch, so its points are picked on each song's level
envelope: the outgoing song leaves at its last loud phrase end (then bar end) before its energy
drops, and the incoming one enters on its first downbeat whose head is loud (a quieter intro is
skipped). When no loud point exists within `short_search`, the loudest one is taken if it is
clearly (1.5 dB) louder than the usual point. Beat-matched transitions keep the usual points.

The short crossfade then gets a smooth make-up gain wherever its loudness falls below the quieter of
the two songs around it. It follows the K-weighted loudness curve (BS.1770 momentary loudness, in
the same 1 s windows `sve check` uses) measured on the rendered overlap and on 1 s of each song
around it. The gain is measured again after the limiter and corrected, up to 4 passes. It aims
0.5 dB under the quieter neighbour and gives some back where the mix gets louder than both. It
stays between 0 and +6 dB, changes by at most 12 dB per second (no pumping) and is 0 dB 1 s before
and 1 s after the overlap. Peaks are still limited (true peak under −1 dBTP).

A playlist render also writes `vN/automix.json`: `{"duration", "songs": [{"index", "name", "start",
"end", "region": [a, b], "tempo", "energy", "gain_db"}], "boundaries", "overlaps", "beats",
"downbeats"}` (video seconds; `boundaries` = middle of every transition, on a beat). `config_used.json`
keeps a short `music._automix` (`songs`, `splices` [{`t`, `start`, `end`, `matched`}], `duration`) and
`summary.json` adds `music.playlist` (file names). Cuts are aligned to the mix's merged beat grid as
with a single song. The beat list of a song is no longer capped at 600 s.

### Photos fitted to the music

| Key | Default | Meaning |
|---|---|---|
| `photo.fit_to_music` | `false` | Plans made only of photo shots: their durations are recomputed at render time (the plan.json is not modified; `plan_used.json` has the result) so the video lasts exactly as long as the music (the playlist mix, or the single song from `music.start_at` to its end), every photo change lands on a beat (bar boundaries preferred), every song change of the mix is a photo change, and energetic / faster songs get shorter photos. |
| `photo.min_duration` / `photo.max_duration` | 3.5 / 5.5 | Range of the time between two photo changes (middle of one transition to the middle of the next). Too few photos for the music: they cover its beginning (ending on a bar); too many: they get shorter than the minimum. |

### Transitions for slideshows

| Key / name | Default | Meaning |
|---|---|---|
| `transitions.<name>_duration` | — | Duration of one transition, fixed or not, e.g. `fade_duration: 1.0` (without it `fade` stays 0.35 s). |
| `soft_slide` | 0.8 s | Soft sliding wipe, no sound effect. |
| `soft_zoom` | 0.8 s | Zoom-in dissolve, no sound effect. |

### Parallel rendering (`render.jobs`)

| Key | Default | Meaning |
|---|---|---|
| `render.jobs` | `auto` | How many video / photo shots are encoded at the same time (each one is its own FFmpeg process). `auto` = half the CPUs this process may use, between 1 and 3 (on a 10-CPU machine 2 / 3 / 4 jobs were 16 / 17 / 13 % faster than 1, see the 0.5.1 changelog); or a whole number 1–16 (higher values are capped at 16; `1` = one shot after another). Polaroid and collage shots are always drawn one at a time, after the shots they come from. The output (segments, video, `summary.json`) is the same for any number of jobs; only memory use and speed change. |
| `SVE_JOBS` (environment) | — | Overrides `render.jobs` for one run, e.g. `SVE_JOBS=1 sve render demo`. Same values (`auto` or 1–16); anything else stops the render with an error. |

### Long videos (`render.…`)

| Key | Default | Meaning |
|---|---|---|
| `render.chunk_threshold` | 60 | More shots than this **and** longer than `render.chunk_min_seconds` (or a `slideshow: true` recipe): segments are joined in chunks first (0 = never). Other videos are composed exactly as before. |
| `render.chunk_min_seconds` | 300 | See `chunk_threshold`. |
| `render.chunk_size` | 20 | Segments per chunk (bounds the memory of one FFmpeg pass). A chunk ends where the transition into the next chunk begins, and the next chunk renders that transition from the tail of the previous segment, so the final pass reads the chunks one after another (one open input) and transitions at chunk borders look identical. |
| `render.photo_crf` | 16 | x264 CRF of the cached photo segments (a still photo compresses well). |
| `render.chunk_crf` | 14 | x264 CRF of the intermediate chunk files (PCM audio). Deleted after the compose. |

A playlist mix at least as long as the video is not looped (single tracks keep the looping chain).
`sve check` analyses the audio of renders longer than 600 s block by block (same measurements).

`duration.max` / `duration.target` set to `null` or `0` disable the length checks of `sve check`;
a slideshow with `photo.fit_to_music` is not flagged for its own length (it follows the music). A platform's
limits are checked in every case.

### `sve check`: length and platforms

Over `duration.max` is a **warning** (an error with `duration.strict: true`). A platform
(`output.platform`, or `sve check --platform`) adds its own limits; the sources are in
[RESEARCH.md](RESEARCH.md) section 5:

| Platform | Error over | Warning over |
|---|---|---|
| `tiktok` | 60 min | 10 min (the longest upload depends on the account) |
| `reels` | 20 min | 3 min (not recommended to people who do not follow the account) |
| `shorts` | 3 min (it is no longer a Short) | — ; also when the video is wider than tall |
| `youtube` | 12 h | 15 min (verified accounts only) |

Without a platform, a landscape video is checked as `youtube` (its 15 min advice is then only a note) and a
vertical or square one has no platform limit (`metrics.skipped.platform`). The safe zone never depends on the
platform but on the picture: title-safe margins on every side in landscape, the app's caption and buttons
in vertical and square.

### `sve check --video`: any finished video, without a project

```
sve check --video final.mp4 [--summary final.summary.json] [--texts boxes.json] [--score score.json]
          [--stems DIR] [--platform tiktok|reels|shorts|youtube] [--out DIR]
```

The same checks as for a render, with the settings of the base recipe. The video is only read; `check.json`
and the snippets go to `<video stem>_check/` next to it, or to `--out` (an earlier report there is replaced: `check.json` and its `NN_<kind>.wav` snippets, no other file).

- `--summary`: a render's `summary.json` or the `<out>.summary.json` of `sve audio`. Its loudness target, stems,
  text boxes and shots are used; size and length are always the file's own. Its text boxes are scaled when the
  video is a smaller or bigger copy, and not checked when the copy has another shape. Legacy Spanish keys work.
  Without this option, a `<video stem>.summary.json` next to the video is read by itself, but only when it is
  surely about that file: its `video` and `duration_sec` match and so does its `video_sha256` (`sve audio`
  writes it; copying both files keeps it valid) or, without one, it was written after the video. Any other is
  ignored with a warning; pass it with `--summary` to use it anyway.
- `--texts`: `[{"text", "x", "y", "w", "h", "start", "end"}]`, pixels of the video (top-left corner) and seconds;
  without `start` / `end`, the whole video. A summary with `text_boxes` works too.
- `--score`: the beats of the music in seconds of the video: `{"beats": [0.5, 1.0]}`, a summary's
  `music_composed`, or the `_origin.json` of a composed track that starts with the video. The cuts are checked
  against them.
- `--stems`: a folder with `original.wav` (the voice), `music.wav` and/or `sfx.wav`, all as long as the video.

Without shots in the summary, the cuts are the ones scene detection finds (dissolves can be missed). A check
that has no data is never passed in silence: it is listed with its reason in `metrics.skipped`
(`audio`, `stems`, `music_vs_voice`, `typing`, `safe_zone`, `beats`, `footage`, `platform`) and printed as a note.

### `sve check` on a playlist render

Around every AutoMix transition: no silence longer than `check.splice_silence_sec` (0.3 s), no dip of
the momentary loudness of more than `check.splice_dip_db` (2 dB) below the neighbouring music
(warnings), no true peak above `audio.true_peak` (error). Results in `metrics.automix.splices`.
Cut-to-beat deviations use the mix beat grid from `vN/automix.json`. Photo shots are not reported as
frozen pictures.

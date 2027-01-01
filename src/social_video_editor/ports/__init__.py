"""Ports: the interfaces the application needs from the outside world (typing.Protocol).

Adapters in social_video_editor.adapters implement them; container.py wires them together.
All data crossing a port uses English keys (legacy Spanish files are translated by the files adapter).
"""
from __future__ import annotations

from collections.abc import Iterable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol

from ..domain.models import Project


class MediaProbe(Protocol):
    def probe(self, path: str | Path) -> dict:
        """{"path", "duration", "has_audio", "audio_channels", "audio_index", "width", "height",
        "rotation", "fps", "codec", "pix_fmt", "transfer", "primaries", "hdr", "hlg"}"""

    def duration(self, path: str | Path) -> float: ...

    def fingerprint(self, path: str | Path) -> dict:
        """Identity of a file on disk: {"path": resolved path, "size": bytes, "mtime_ns"}
        (size/mtime_ns are None when the file does not exist)."""


class VideoEncoder(Protocol):
    def make_proxy(self, info: dict, out: Path, hdr_white: float) -> Path:
        """Small SDR copy for analysis."""

    def extract_wav(self, info: dict, out: Path) -> Path:
        """Mono 16 kHz audio for transcription / analysis."""

    def lower_breaths(self, src: Path, out: Path, settings: dict, words: list | None = None) -> dict:
        """A voice track with its pauses between sentences (breaths, mouth noise) lowered → out.
        settings: domain.voice_levels.breath_settings; words: [[start, end]] seconds of the track never
        touched. Returns the counts {"pauses", "with_sound", "seconds", "depth_db", "words"}."""

    def place_audio(self, src: Path, out: Path, start: float, total: float) -> Path:
        """`src`'s audio starting at second `start` of a `total`-second timeline (silence around it, cut
        at `total`) → out (48 kHz stereo WAV)."""

    def music_under_voice(self, voice_track: Path, music: Path, cfg: dict, total: float, out: Path,
                          workdir: Path) -> dict:
        """The music cut / looped / faded to `total` with its level following a voice track on the same
        timeline (music.under_voice_db / under_pause_db / intro_db) → out (WAV); workdir: a folder for its
        temporary files. Returns the levels measured
        {"voice_lufs", "music_lufs", "gain_db", "under_voice_db", "under_pause_db", "intro_db",
        "speech_spans"}, or {"fixed_db"} when no voice was measured (music.volume_without_voice_db)."""

    def mix_audio(self, video: Path, tracks: list[Path], total: float, out: Path) -> Path:
        """The video's picture copied as it is (no re-encoding) with `tracks` mixed without level changes
        as its only audio, `total` seconds → out (.mov / .mkv with PCM audio: the input of master_audio)."""

    def clean_voice(self, info: dict, out: Path, mix: float = 1.0, highpass: int = 80,
                    polish: dict | None = None) -> Path:
        """The source's whole audio track with the background noise taken out (48 kHz stereo WAV);
        polish (domain.voice_levels.polish_settings): leveler / lowered breaths, also over the whole track."""

    def encode_shot(self, shot: dict, info: dict, cfg: dict, stats: dict, has_voice: bool,
                    W: int, H: int, draft: bool, out: Path) -> Path:
        """Renders one video shot from the ORIGINAL source (color, framing, speed, effects, audio)."""

    def encode_frames(self, frames: Iterable[bytes], n: int, W: int, H: int, fps: int, out: Path,
                      audio: dict | None = None, crf: int | None = None, draft: bool = False) -> Path:
        """Encodes raw RGB frames as a segment like the other shots. Audio: silent, or with `audio`
        {"info", "start", "shot", "voice", "cfg", "gain_db", "fade"} a piece of a source (from
        `start`, source seconds) through the same per-shot audio chain, gain_db lower, faded in/out.
        crf: x264 quality (None = the drawn shots' default; photos pass render.photo_crf).
        draft: encode like a draft video shot (faster, lower quality; `crf` ignored)."""

    def encode_overlay(self, frames: Iterable[bytes], n: int, W: int, H: int, fps: int, out: Path) -> Path:
        """Encodes n raw RGBA frames (straight alpha) as a silent clip that keeps its transparency
        (a graphic laid over the picture). `out` is a .mov file."""

    def extract_frame(self, video: Path, out_png: Path, at: float | None = None) -> Path:
        """One frame of a segment (at=None → the last frame)."""

    def frame_reader(self, video: str | Path):
        """A function t → the RGB frame on screen at second t (None: cannot be decoded), exact with a variable
        frame rate too; its `length` is how long the picture lasts (0 without frames)."""

    def cut_clip(self, src: Path, start: float, end: float, out: Path) -> Path:
        """The piece [start, end] (seconds) of a video as its own .mp4 file, picture only → its path."""

    def frame_clip(self, src: Path, info: dict, W: int, H: int, out: Path, focus: tuple[float, float] | None = None,
                   fit: float | None = None) -> Path:
        """A whole video framed to W×H as its own .mp4 file, picture only → its path. focus: (x, y), where
        it is cropped (0–1; None = the middle). fit: instead, that share of it shown whole over a blurred
        copy of itself."""

    def compose(self, segments: list[dict], segment_files: list[Path], layer: Path | None,
                music: Path | None, sfx: Path | None, cfg: dict, W: int, H: int, total: float,
                has_voice: bool, draft: bool, workdir: Path, out: Path, stems_dir: Path | None = None,
                cutaways: list[dict] | None = None) -> Path:
        """Joins the segments with their transitions, overlays texts, mixes music/sfx (premaster).
        With stems_dir, also writes original.wav / music.wav / sfx.wav there in the same pass.
        cutaways: [{"file", "start", "end", "alpha"}] clips the size of the video shown over the joined
        picture between `start` and `end` (seconds of the final video), under the text layer; only
        their picture is used (the sound is untouched). alpha: the clip has transparency.
        An item {"pip": True, "start", "end", "crop": (x, y, w, h), "rect": (x, y, w, h)} instead shows
        that part of the joined picture (as it is before any cutaway) scaled into `rect`: the
        presenter's window over the cutaways listed before it. Items are laid in the order given."""

    def master_audio(self, src: Path, out: Path, cfg: dict) -> dict:
        """Brings the audio to the target LUFS / true peak; returns {"before_lufs", "after_lufs",
        "true_peak_dbtp", "gain_db", "converged"[, "warning"]} (EBU R128, as measured by `sve check`)."""

    def measure_loudness(self, path: Path, cfg: dict | None = None) -> dict:
        """{"integrated" LUFS, "true_peak" dBTP, "lra" LU} (EBU R128)."""

    def cover(self, video: Path, t: float, out: Path) -> Path: ...

    def music_features(self, path: Path, analysis: dict, cache_dir: Path) -> dict:
        """Loudness, level envelope, onset rate and beat accents of a song, for AutoMix (cached in cache_dir)."""

    def render_automix(self, paths: list[Path], plan: dict, cache_dir: Path) -> Path:
        """The continuous mix of a playlist (a domain.automix.plan_mix plan) as one WAV (cached)."""

    def parallel_jobs(self, cfg: dict) -> int:
        """How many shots the render may encode at once (render.jobs / $SVE_JOBS and the CPUs available)."""


class VideoAnalyzer(Protocol):
    def samples(self, video: str, per_second: float) -> list[dict]:
        """[{"t", "brightness", "sharpness", "motion", "color"}, …]"""

    def scenes(self, video: str, threshold: float) -> list[list[float]]: ...

    def read_frames(self, video: str, times: Iterable[float]) -> list:
        """BGR frames (numpy arrays) at the given times (missing ones are skipped)."""

    def text_boxes(self, video: str, per_second: float) -> tuple[list[float], list[list[tuple]]]:
        """Lines of printed text (titles, captions, labels) in frames sampled `per_second` times per
        second → (times, [[(x, y, w, h) as shares of the frame], …] one list per frame)."""

    def face(self, video: str, download: bool = False) -> dict | None:
        """Where the presenter's face is, from one frame per second: {"x", "y" (center), "size" (height),
        "eyes" (height of the eyes), all 0–1 of the picture, medians; "ratio": share of the frames with
        a face; "detector"}. None when no face detector is available (download=True may fetch a small
        model once)."""


class AudioAnalyzer(Protocol):
    def levels(self, wav: str) -> dict:
        """{"step", "db": […], "peaks": […], "median_db"}"""

    def music(self, path: Path) -> dict:
        """{"duration", "tempo", "interval", "beats", "drop"} (see domain.music)"""


class Transcriber(Protocol):
    def transcribe(self, wav: str, settings: dict, workdir: Path) -> list[dict]:
        """[{"word", "start", "end", "prob"}, …]"""


class TextRenderer(Protocol):
    def render_layer(self, texts: list[dict], groups: list[dict], cfg: dict, W: int, H: int,
                     total: float, folder: Path, boxes: list | None = None) -> tuple[Path | None, list[float]]:
        """Draws texts/subtitles as still images + an ffconcat list → (list path, keystroke times).
        If `boxes` is a list it receives the placed boxes {"kind", "text", "x", "y", "w", "h", "start", "end"}."""


class ImageComposer(Protocol):
    def polaroid_frames(self, frame_png: Path, shot: dict, W: int, H: int, fps: int, cfg: dict) -> Iterable[bytes]: ...

    def collage_frames(self, frame_pngs: list[Path], background_png: Path, shot: dict, times: list[float],
                       W: int, H: int, fps: int, cfg: dict) -> Iterable[bytes]: ...

    def contact_sheets(self, info: dict, analysis: dict, frames_at, out_dir: Path, start: float = 0,
                       end: float | None = None, every: float | None = None) -> list[Path]: ...

    def frame_sheets(self, times: list[float], read_frame, out_dir: Path, name: str) -> list[Path]:
        """Grids of a video's frames (read_frame: second → RGB frame or None), the second written on each."""

    def photo_sheets(self, photos: list[dict], out_dir: Path, name: str = "photos") -> list[Path]:
        """Grids of still photos (media infos with "path", optional "taken" and "index") → JPEG sheets."""

    def clip_sheet(self, clips: list[dict], out: Path) -> Path:
        """One JPEG sheet of clips that are not downloaded yet: [{"still": a picture's path or None,
        "lines": [text under it, …]}]."""


class SoundEffects(Protocol):
    def mix_track(self, events: list[tuple[str, float, float]], total: float, out: Path) -> Path:
        """Mixes all sound effects (name, second, gain dB) into ONE track."""


class RecipeRepository(Protocol):
    def load(self, name: str, settings: dict | None = None) -> dict:
        """base → recipe → settings, merged and resolved (English keys)."""

    def available(self) -> dict[str, Path]: ...

    def read(self, name: str) -> dict:
        """One recipe file alone (English keys); UserError if it does not exist."""

    def description(self, name: str) -> str:
        """First line of a recipe file (its comment header), "" if empty."""

    def vocabulary(self, language: str) -> list[str]:
        """Packaged product names in `language` (es | en), line-aligned across languages."""


class ProjectRepository(Protocol):
    def resolve(self, name_or_path: str) -> Path: ...
    def load(self, folder: str | Path) -> Project: ...
    def create(self, name: str, recipe: str, sources: list[str]) -> Path: ...
    def load_plan(self, project: Project) -> dict | None: ...
    def save_plan(self, project: Project, plan: dict) -> Path: ...
    def new_version(self, project: Project) -> Path: ...
    def variant_folder(self, project: Project, suffix: str) -> Path: ...
    def last_version(self, project: Project) -> Path | None: ...
    def versions(self, project: Project) -> list[Path]: ...
    def latest_rendered(self, folder: str | Path) -> Path | None:
        """The most recently rendered version folder, drafts and variants included (failed renders skipped)."""
        ...
    def load_version(self, folder: str | Path, version: str | None = None) -> dict:
        """A rendered version (read only): {"dir", "name", "video", "summary", "plan", "config", "stems"}."""

    def mark_failed(self, folder: Path, suffix: str) -> Path: ...
    def write_json(self, path: Path, data) -> None: ...
    def read_json(self, path: Path) -> dict | list | None: ...
    def read_plan(self, path: Path) -> dict | None: ...
    def load_summary(self, folder: Path) -> dict | None: ...

    def translate_summary(self, data: dict | list | None) -> dict | list | None:
        """A summary with legacy Spanish keys → English keys."""

    def folder_problem(self, folder: Path) -> str | None:
        """Why nothing can be written in `folder` (it may not exist yet), None when it can. Creates nothing."""

    def write_text(self, path: Path, text: str) -> None: ...

    def read_text(self, path: Path) -> str | None:
        """A text file (UTF-8) given by the user, or None if it is missing or unreadable."""

    def read_script(self, project: Project) -> tuple[str, str]:
        """(file name, text) of the project's narration script (settings script.file, default
        script.md); UserError when it is missing."""

    def translate_cue(self, spec: dict) -> dict:
        """A script cue written with legacy Spanish names → English names."""
    def exists(self, path: Path) -> bool: ...
    def remove(self, path: Path) -> None:
        """Deletes a file or a folder (missing ones are ignored)."""

    def clear_files(self, folder: Path, pattern: str) -> None:
        """Deletes the files of `folder` matching `pattern` (nothing if the folder is missing)."""

    def list_files(self, folder: Path) -> list[Path]:
        """Files (not folders) directly inside `folder`; [] if it does not exist."""

    def file_size(self, path: Path) -> int:
        """Bytes of a file, or of everything inside a folder; 0 when it does not exist."""
        ...
    def is_there(self, path: Path) -> bool:
        """Whether the disk has something under that name (a link whose target is missing included)."""
        ...
    def is_gone(self, path: Path, folder: Path) -> bool:
        """Whether it is certain that `folder` no longer has this file (never through a link)."""
        ...
    def delete_file(self, path: Path) -> None:
        """Deletes one file; OSError when it cannot be."""

    def locked(self, folder: Path) -> AbstractContextManager:
        """`with`: no other process changes the records of `folder` meanwhile. Not to be nested."""
        ...
    def links_in(self, folder: Path) -> list[Path]:
        """What the links inside a folder, at any depth, lead to, as real paths."""
        ...
    def project_data(self, project: Project) -> dict:
        """The project's file as it is written, with the keys the engine does not know."""
        ...
    def used_plans(self, project: Project) -> dict[str, dict | None]:
        """The plan each rendered version was made with, by its path in the project (None: it cannot be read)."""
        ...
    def is_plain_file(self, path: Path, folder: Path) -> bool:
        """A regular file really inside `folder`, with no link on the way (what may be deleted there)."""
        ...
    def named_paths(self, project: Project, names: list[str]) -> list[Path]:
        """What of `names` (any texts) exists on disk, as real paths (relative to the project, the current
        folder or the workspace; links followed)."""
        ...
    def leads_to(self, project: Project, named: Path, file: str) -> bool:
        """Whether a path the project names is this file of the project, or the folder that holds it."""
        ...
    def replace_json(self, path: Path, data) -> None:
        """Like write_json, but whole or not at all (a record is never left half-written)."""

    def temp_folder(self, parent: Path) -> Path:
        """A new, empty folder inside `parent` that nobody else has."""
        ...
    def make_folder(self, path: Path) -> None:
        """Creates it (and what is above it) if it is not there."""

    def is_folder(self, path: Path) -> bool: ...

    def names_in(self, folder: Path) -> set[str]:
        """The name of everything directly inside `folder`; empty when it is missing."""
        ...
    def move_new(self, src: Path, dst: Path) -> Path:
        """Moves a file to a name nobody uses; FileExistsError instead of replacing anything."""
        ...
    def rendered_version(self, folder: Path) -> Path | None:
        """The rendered version folder that `folder` is or is inside of; None otherwise."""
        ...
    def same_file(self, a: Path, b: Path) -> bool:
        """Whether two paths are one file on disk (a link, another spelling); False when either is missing."""
        ...
    def file_hash(self, path: Path) -> str | None:
        """SHA-256 of a file's content (hex), None if it does not exist."""

    def find_music(self, music_cfg: dict, project_dir: Path) -> Path | None: ...

    def find_playlist(self, music_cfg: dict, project_dir: Path) -> list[Path]:
        """music.playlist: its tracks in order (folders expanded to their audio files); [] without one."""
    def music_dir(self) -> Path: ...


class RenderInspector(Protocol):
    """Measures a finished render (sve check)."""

    def loudness(self, path: Path) -> dict:
        """EBU R128: {"integrated", "true_peak", "lra", "t", "momentary", "short_term"} (series every 0.1 s)."""

    def audio(self, path: Path, sr: int = 48000):
        """The audio as a float32 numpy array, shape (samples, 2)."""

    def audio_blocks(self, path: Path, sr: int = 48000, block_sec: float = 30.0):
        """The same audio streamed as consecutive (samples, 2) float32 blocks (long renders)."""

    def video_events(self, path: Path, black_min: float, freeze_min: float) -> dict:
        """{"black": [[start, end]], "freeze": [[start, end]]}"""

    def snippet(self, path: Path, start: float, dur: float, out: Path) -> Path:
        """A short wav of the audio for a human to listen to."""


class CacheStore(Protocol):
    """Per-project cache of probes/analyses (reads legacy Spanish cache files too)."""

    def load(self, cache_dir: Path, kind: str, key: str, newer_than: Path | None = None) -> dict | list | None: ...
    def save(self, cache_dir: Path, kind: str, key: str, data) -> Path: ...

    def is_legacy(self, cache_dir: Path, kind: str, key: str) -> bool:
        """Whether load() would read a file of the old Spanish format (there is no current one)."""

    def file(self, cache_dir: Path, name: str) -> Path:
        """Path of a cache file (e.g. "segments/<hash>.mkv"); its parent folder is created."""

    def has(self, path: Path) -> bool: ...

    def discard(self, path: Path) -> None:
        """Deletes a temporary cache file (missing ones are ignored)."""

    def folder(self, cache_dir: Path, name: str) -> Path:
        """A work folder inside the cache (created)."""

    def discard_dir(self, path: Path) -> None:
        """Deletes a temporary work folder and everything in it (a missing one is ignored)."""


class MusicDownloader(Protocol):
    def download(self, query: str, dest: Path) -> Path: ...


class VisualDetector(Protocol):
    """Image–text model (e.g. CLIP): video frames and texts embedded in ONE space (unit vectors).

    `settings` is the `vision` section of the configuration (model, text_model, device, fps…).
    The similarity math lives in domain.products.
    """

    def ready(self, settings: dict, download: bool = False) -> str | None:
        """None when the model can be used; otherwise why not (not installed, not downloaded…).
        download=True may download the model the first time."""

    def model_name(self, settings: dict) -> str: ...

    def frame_embeddings(self, video: str, cache_dir: Path, key: str, settings: dict) -> tuple:
        """(times [n], embeddings [n, d]) of frames sampled `fps` times per second (cached per source)."""

    def text_embeddings(self, texts: list[str], settings: dict):
        """Embeddings [len(texts), d] of texts in any supported language."""

    def english_text_embeddings(self, texts: list[str], settings: dict):
        """Embeddings [len(texts), d] of English texts with the image model's own text encoder (more
        precise than the multilingual one, English only), in the same space as the frames."""

    def image_embeddings(self, images: list, settings: dict):
        """Embeddings [len(images), d] of RGB pictures (H×W×3 arrays), e.g. parts of a frame."""

    def picture_embeddings(self, files: list, settings: dict):
        """Embeddings [len(files), d] of picture files (unreadable ones get a zero row)."""

    def release(self) -> None:
        """Frees the loaded models (memory for the next model); they load again when used."""


class TextClassifier(Protocol):
    """A zero-shot text classifier (NLI): how well each of several labels fits a text.

    `settings` is the `decider` section of the configuration (nli_model, device…)."""

    def ready(self, settings: dict, download: bool = False) -> str | None:
        """None when it can be used; otherwise why not (not installed, model not downloaded, offline…)."""

    def classify(self, items: list[tuple[str, list[str], str, bool]], settings: dict) -> list[list[float]]:
        """For each (text, labels, hypothesis template with "{}", several may be true): a score in
        [0, 1] per label, in order. An item that cannot be scored gets an empty list."""

    def release(self) -> None:
        """Frees the model from memory."""


class Reasoner(Protocol):
    """A local language model that answers closed questions with one (or several) option letters.

    `settings` is the `decider` section of the configuration (llm_model, timeout…)."""

    def ready(self, settings: dict, download: bool = False) -> str | None:
        """None when it can be used; otherwise why not (server not running, model not pulled, offline…)."""

    def choose(self, prompt: str, keys: list[str], settings: dict, image: Path | None = None,
               many: bool = False) -> tuple[list[str], float | None]:
        """The letters chosen among `keys` and how sure the model is (0–1; None when it cannot tell).
        Never raises for a model or network failure: it returns ([], None)."""

    def release(self, settings: dict) -> None:
        """Unloads the model (frees its memory)."""


class PhotoRenderer(Protocol):
    """Still photos as sources: finding them and turning one into a segment like the other shots."""

    def is_image(self, path: str | Path) -> bool:
        """A still photo the engine can read."""

    def scan(self, folder: str | Path) -> list[str]:
        """Photos inside a folder and its subfolders, sorted by path."""

    def encode_photo(self, image: Path, shot: dict, cfg: dict, W: int, H: int, fps: int, out: Path,
                     draft: bool = False) -> Path:
        """A segment of exactly shot["dur"] seconds at W×H/fps with a silent audio track (like a drawn
        shot): EXIF orientation applied, framed like a video (blurred background when the aspect differs
        a lot, otherwise cover), smooth Ken Burns (shot "motion", "motion_amount"), optional
        photo.auto_tone exposure fix and color.warmth / color.vignette (0–1), x264 quality
        render.photo_crf."""


class SubjectFinder(Protocol):
    """Cuts what stands in front of a photo out of its background (montage shots)."""

    def problem(self) -> str | None:
        """None when it works on this machine; otherwise the reason."""

    def find(self, photo: Path) -> dict:
        """{"mask": float32 H×W 0–1 or None, "largest_piece": 0–1, "salient": [x0, y0, x1, y1] or None}."""


class MontageRenderer(Protocol):
    """Draws montage shots (domain/montage.py)."""

    def problem_3d(self) -> str | None:
        """None when the 3D styles can be drawn; otherwise the reason (they become a burst)."""

    def working_photo(self, src: Path, out: Path, side: int) -> tuple[int, int]:
        """An upright sRGB JPEG copy with its long side at most `side`; → its size."""

    def save_mask(self, mask, out: Path) -> None:
        """A 0–1 mask as a grey PNG."""

    def frames(self, shot: dict, photos: list[dict], subject: dict | None, W: int, H: int, fps: int, n: int,
               beats: list[list], work: Path):
        """n raw RGB frames (bytes). shot: domain.montage.check_shot; photos / subject: {"path", "small", "w", "h",
        "mask": path or None, "focus"}; beats: [[second, downbeat]]; work: a folder for temporary files."""


class ImageUpscaler(Protocol):
    """Enlarges / reduces photos for `sve enhance` (the originals are never modified)."""

    def describe(self, settings: dict) -> str:
        """Which method will be used with these `enhance` settings (e.g. "Real-ESRGAN x4 on mps")."""

    def enhance(self, src: Path, out: Path, short_side: int, upscale: bool, settings: dict) -> str:
        """Writes `src` (EXIF orientation applied) to `out` as JPEG (quality 95) with its short side equal
        to `short_side`. upscale=True first enlarges it with the model (×4), then reduces it with
        Lanczos. Returns the method used ("realesrgan" | "lanczos")."""


class GraphicRenderer(Protocol):
    """Draws animated graphics (domain/graphics): a Scene laid out on a Stage → frames."""

    def ready(self) -> str | None:
        """None when graphics can be drawn; otherwise the reason (e.g. the drawing library is missing)."""

    def stage(self, W: int, H: int, theme: dict, language: str = "es"):
        """The Stage for a frame size and theme, measuring text with the theme's real fonts."""

    def footage_problem(self, file: str) -> str | None:
        """Why a video or a photo cannot go behind a graphic (its first picture is read), or None."""

    def frames(self, scene, fps: int, n: int) -> Iterable[bytes]:
        """n raw RGB frames (rgb24, W×H of the scene's stage)."""

    def overlay_frames(self, scene, fps: int, n: int) -> Iterable:
        """n RGBA pictures (H×W×4 arrays, straight alpha) on a transparent background."""

    def still(self, scene, t: float):
        """The frame at `t` seconds as an RGB array (H×W×3)."""

    def save_sheet(self, pictures: list, out: Path, columns: int, tile_width: int) -> Path:
        """A contact sheet (PNG) of RGB pictures, `columns` per row."""

    def save_picture(self, picture, out: Path) -> Path: ...

    def sample_image(self, out: Path) -> Path:
        """A stand-in product picture (PNG cut-out) for the style proof."""


class AtlasSource(Protocol):
    """The countries, regions and main cities the `map` graphic draws."""

    def load(self):
        """The domain/atlas.Atlas, read the first time it is asked for and never from the network."""


class TransitionRenderer(Protocol):
    """Draws the transitions that connect a picture with the next one (domain/transition_motion.py)."""

    def render(self, name: str, before: dict, after: dict, n: int, W: int, H: int, fps: int, marks, out: Path) -> Path:
        """The n frames of transition `name` as a silent clip: the first is `before` as it is, the last `after`.
        Both: {"file", "first": frame it is read from} (its last frame goes on when it ends), or
        {"segments", "files", "first"}: consecutive shots joined as `compose` does. marks: transition_motion.Marks."""


class PackRepository(Protocol):
    """Packs: the look and reusable drawings of a channel (<workspace>/packs/<name>/)."""

    def available(self) -> list[str]: ...

    def load(self, name: str) -> dict:
        """{"name", "dir", "theme"}; registers the pack's templates and elements."""

    def brands(self, name: str) -> list[dict]:
        """The pack's brands.yaml: the brands whose official channel may be used for b-roll
        ([{"name", "channel_id", "aliases"}]); [] without that file."""


class FootageSource(Protocol):
    """One place third-party clips (b-roll) come from: a stock library, a commons, the official
    channels of listed brands. Candidates are the dicts described in domain/footage.py; a source that
    cannot answer raises domain.footage.FootageError."""

    name: str            # "pexels", "wikimedia", "official"…
    kind: str            # "stock" | "official"
    max_bytes: int       # heavier files are not downloaded; the use case sets it from broll.max_megabytes

    def ready(self) -> str | None:
        """None when it can be used; otherwise why not (a missing API key, a missing program)."""

    def search(self, query: str, limit: int, orientation: str | None, language: str = "en",
               brand: dict | None = None) -> list[dict]:
        """Up to `limit` candidates for a query, most relevant first. orientation: portrait |
        landscape | square (the output frame), None for any. brand: the listed brand the query names (an official
        source searches only that brand's channel and returns nothing without one)."""

    def preview(self, candidate: dict, dest: Path) -> Path | None:
        """The still the source gives for a candidate (candidate "thumb"), saved next to `dest`, to judge
        it before downloading the video; None when there is none."""

    def download(self, candidate: dict, dest: Path, piece: tuple[float, float] | None = None,
                 preview: bool = False) -> Path:
        """Downloads a candidate next to `dest` (the extension is the file's own) → its path.
        piece: only those seconds (start, end) of a long video. preview: a small copy to look
        through (sources of short clips ignore both and download the clip)."""


class MusicSynthesizer(Protocol):
    """Turns a composed score (domain/compose.py) into audio: every sound synthesized, no samples."""

    def render(self, score: dict, out: Path, settings: dict | None = None) -> dict:
        """The score → a stereo 24-bit file at `out` (.flac or .wav) → {"file", "sha256" (of the
        24-bit samples), "lufs", "peak_db", "duration", "sample_rate", "channels", "bits"}.
        settings: {"lufs", "ceiling_db", "voice_dip_db", "mix" (LU of each role from the drums),
        "pad": {"cutoff"}, "sample_rate"}."""

    def pack_presets(self, pack: str) -> dict:
        """The `music:` block of a pack's pack.yaml ({"preset": default name, "presets": {name: {…}}});
        {} without one."""

    def encode(self, src: Path, out: Path) -> Path:
        """A compressed copy for listening (.m4a / .mp3 / .ogg, chosen by the extension)."""

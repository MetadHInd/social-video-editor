"""The set of ports a use case can use (built by container.py)."""
from __future__ import annotations

from dataclasses import dataclass

from ..ports import (AtlasSource, AudioAnalyzer, CacheStore, FootageSource, GraphicRenderer, ImageComposer, ImageUpscaler, MediaProbe, MontageRenderer,
                     MusicDownloader, MusicSynthesizer, PackRepository, PhotoRenderer, ProjectRepository, RecipeRepository,
                     Reasoner, RenderInspector, SoundEffects, SubjectFinder, TextClassifier, TextRenderer, Transcriber,
                     TransitionRenderer, VideoAnalyzer, VideoEncoder, VisualDetector)


@dataclass
class Services:
    probe: MediaProbe
    encoder: VideoEncoder
    video: VideoAnalyzer
    audio: AudioAnalyzer
    transcriber: Transcriber
    text: TextRenderer
    composer: ImageComposer
    sfx: SoundEffects
    recipes: RecipeRepository
    projects: ProjectRepository
    cache: CacheStore
    downloader: MusicDownloader
    visual: VisualDetector | None = None
    inspector: RenderInspector | None = None
    photos: PhotoRenderer | None = None
    upscaler: ImageUpscaler | None = None
    graphics: GraphicRenderer | None = None
    packs: PackRepository | None = None
    atlas: AtlasSource | None = None                     # countries and cities of the `map` graphic
    footage: dict[str, FootageSource] | None = None      # by name, for `sve broll`
    classifier: TextClassifier | None = None             # the decider's small model (zero-shot NLI)
    reasoner: Reasoner | None = None                     # the decider's local language model
    synth: MusicSynthesizer | None = None                # composes original music (music.file: compose)
    transitions: TransitionRenderer | None = None        # the drawn transitions (domain/transitions.DRAWN)
    subjects: SubjectFinder | None = None                # cuts the subject of a photo out (montage shots)
    montages: MontageRenderer | None = None              # draws montage shots (domain/montage.py)

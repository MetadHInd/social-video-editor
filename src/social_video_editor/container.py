"""Composition root: wires every port to its adapter."""
from __future__ import annotations

from .adapters.apple.subjects import AppleSubjectFinder
from .adapters.blender.films import BlenderFilms
from .adapters.clip.detector import ClipVisualDetector
from .adapters.ffmpeg.encoder import FfmpegEncoder
from .adapters.ffmpeg.inspector import FfmpegRenderInspector
from .adapters.ffmpeg.photo_encoder import FfmpegPhotoEncoder
from .adapters.ffmpeg.probe import FfprobeMediaProbe
from .adapters.ffmpeg.sfx import FfmpegSoundEffects
from .adapters.ffmpeg.transition_renderer import FfmpegTransitionRenderer
from .adapters.files.atlas import PackagedAtlas
from .adapters.files.cache import JsonCacheStore
from .adapters.footage.official import OfficialChannelSource
from .adapters.footage.pexels import PexelsSource
from .adapters.footage.pixabay import PixabaySource
from .adapters.footage.wikimedia import WikimediaSource
from .adapters.files.packs import FilePackRepository
from .adapters.files.projects import YamlProjectRepository
from .adapters.files.recipes import YamlRecipeRepository
from .adapters.files.workspace import subdir
from .adapters.librosa.audio_analyzer import LibrosaAudioAnalyzer
from .adapters.mlx_whisper.transcriber import MlxWhisperTranscriber
from .adapters.nli.classifier import NliClassifier
from .adapters.ollama.reasoner import OllamaReasoner
from .adapters.opencv.montage_renderer import MontageFrames
from .adapters.opencv.video_analyzer import OpenCvVideoAnalyzer
from .adapters.pillow.composer import PillowComposer
from .adapters.pillow.text_layer import PillowTextRenderer
from .adapters.skia.renderer import SkiaGraphicRenderer
from .adapters.synth.renderer import NumpySynthesizer
from .adapters.upscale.lanczos import LanczosUpscaler
from .adapters.upscale.realesrgan import RealEsrganUpscaler
from .adapters.whisper.transcriber import EngineTranscriber, WhisperTranscriber
from .adapters.ytdlp.downloader import YtDlpDownloader
from .application.services import Services


def build_services() -> Services:
    recipes = YamlRecipeRepository()
    encoder = FfmpegEncoder()
    atlas = PackagedAtlas()              # lazy: read when a map is asked for
    return Services(
        probe=FfprobeMediaProbe(),
        encoder=encoder,
        video=OpenCvVideoAnalyzer(),
        audio=LibrosaAudioAnalyzer(),
        transcriber=EngineTranscriber(WhisperTranscriber(), [MlxWhisperTranscriber()]),   # transcription.engine
        text=PillowTextRenderer(),
        composer=PillowComposer(),
        sfx=FfmpegSoundEffects(lambda: subdir("sfx")),
        recipes=recipes,
        projects=YamlProjectRepository(recipes),
        cache=JsonCacheStore(),
        downloader=YtDlpDownloader(),
        visual=ClipVisualDetector(),     # lazy: loads sentence-transformers only when vision is used
        inspector=FfmpegRenderInspector(),
        photos=FfmpegPhotoEncoder(encoder),
        upscaler=RealEsrganUpscaler(fallback=LanczosUpscaler()),   # lazy: torch only loaded by sve enhance
        graphics=SkiaGraphicRenderer(atlas=atlas),  # lazy: skia only loaded when a graphic is drawn
        packs=FilePackRepository(),
        atlas=atlas,
        footage={s.name: s for s in (OfficialChannelSource(), PexelsSource(), PixabaySource(), WikimediaSource())},
        classifier=NliClassifier(),      # lazy: transformers only loaded when the decider asks it
        reasoner=OllamaReasoner(),       # plain HTTP to a local Ollama server (nothing loaded here)
        synth=NumpySynthesizer(),        # lazy: numpy / scipy / soundfile only loaded when it composes
        transitions=FfmpegTransitionRenderer(),      # lazy: cv2 only loaded when one is drawn
        subjects=AppleSubjectFinder(),   # lazy: Vision only loaded when a subject is cut out
        montages=MontageFrames(BlenderFilms()),      # lazy: Blender only started for a 3D montage
    )

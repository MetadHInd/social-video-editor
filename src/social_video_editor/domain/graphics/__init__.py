"""Animated graphics (bars, big numbers, product cards, titles, headlines, lists, captions,
diagrams) described as data and drawn locally.

    domain/graphics/
      spec.py       reading a cue / plan shot (pairs, lists, numbers)
      theme.py      the look as data (colors, fonts, strokes, printed effects)
      scene.py      Stage, Scene and the registries of templates and elements
      canvas.py     the canvas interface templates draw on (+ a recording canvas for tests)
      camera.py     camera moves and the pose of each depth layer
      atmosphere.py lights and particles of a living background
      probe.py      a canvas that only measures (where the words and shapes fall)
      paths.py      vector paths as data
      motion.py     timing curves
      kit.py        shared drawing helpers (house style)
      templates.py  the built-in templates
      charts.py     line_chart and versus
      screens.py    code (a terminal / editor) and screen (a screenshot in a frame)
      suggest.py    which of those a sentence asks for (so the engine chooses them by itself)
      overlays.py   the ones drawn over the picture for a presenter who stays on screen
      scenes.py     illustrated scenes: a thing doing what the sentence says (swipe, drain, sleep…)

Packs (workspace `packs/<name>/`) add a theme and may register their own templates and elements (an element
"backdrop" is the picture of a voice memo; a template's `scenery()` may draw a place instead of the stage;
a `dresser` completes the graphic chosen for a sentence):

    from social_video_editor.domain.graphics import element, template, Scene, kit, paths, motion
"""
from . import (charts, device, flip_counter, kinetic_title, kit, motion, options, overlays, paths, pile, radar, scenes, screens, sets, stamps, templates)  # noqa: F401  (they register the built-in templates)
from .canvas import Canvas, RecordingCanvas, fake_measure, saved
from .scene import DRESSERS, ELEMENTS, TEMPLATES, Scene, Stage, dress, dresser, element, make_scene, template
from .spec import parse_cue
from .theme import DEFAULT_THEME, build_theme

__all__ = ["Canvas", "DEFAULT_THEME", "DRESSERS", "ELEMENTS", "RecordingCanvas", "Scene", "Stage", "TEMPLATES", "build_theme",
           "dress", "dresser", "element", "fake_measure", "kit", "make_scene", "motion", "parse_cue", "paths", "saved", "template"]

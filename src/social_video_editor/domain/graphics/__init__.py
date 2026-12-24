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
      data_*.py     the solid look of diagram, versus, line_chart, bars and number (the flat one stays in the two above)
      data_map.py   the map: its board, its camera and its pins (the places and borders come from domain/atlas.py)
      solids.py     what those share: the lit place, the step, blocks, thick illustrations, heavy letters
      measures.py   which figures can be compared, and which way is better
      screens.py    code (a terminal / editor) and screen (a screenshot in a frame)
      suggest.py    which of those a sentence asks for (so the engine chooses them by itself)
      overlays.py   the ones drawn over the picture for a presenter who stays on screen
      scenes.py     illustrated scenes: a thing doing what the sentence says (swipe, drain, sleep…)

Packs (workspace `packs/<name>/`) add a theme and may register their own templates and elements (an element
"backdrop" is the picture of a voice memo; a template's `scenery()` may draw a place instead of the stage;
a `dresser` completes the graphic chosen for a sentence):

    from social_video_editor.domain.graphics import element, template, Scene, kit, paths, motion
"""
from . import (charts, device, flip_counter, kinetic_title, kit, morph, motion, options, overlays, paths, pile, radar, scenes, screens, sets, sketch, stamps, templates)  # noqa: F401  (they register the built-in templates)
from . import data_bars, data_diagram, data_line, data_number, data_versus  # noqa: F401  (after the flat ones, whose names they take)
from . import solid_cards, solid_overlays, solid_screens, solid_title  # noqa: F401  (after the flat ones: the same names, with volume)
from . import data_map  # noqa: F401
from .canvas import Canvas, RecordingCanvas, fake_measure, saved
from .scene import DRESSERS, ELEMENTS, TEMPLATES, Scene, Stage, dress, dresser, element, make_scene, template
from .spec import parse_cue
from .theme import DEFAULT_THEME, build_theme

__all__ = ["Canvas", "DEFAULT_THEME", "DRESSERS", "ELEMENTS", "RecordingCanvas", "Scene", "Stage", "TEMPLATES", "build_theme",
           "dress", "dresser", "element", "fake_measure", "kit", "make_scene", "motion", "parse_cue", "paths", "saved", "template"]

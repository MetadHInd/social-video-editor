"""Backward compatibility with Spanish files (the only place that knows the old names).

Projects created by earlier versions use Spanish keys and values: proyecto.yaml, plan.json with
"tomas"/"textos", recipes in recetas/ with "ritmo", "seleccion"…, cache files with "muestras",
"palabras"… Everything is translated to English WHEN LOADED, so the domain only sees English.
English input passes through unchanged (keys/values not in the tables are kept as they are).

Each file type is described by a Ctx (context) tree:
  keys      Spanish key → English key (for the dict at this level)
  values    English key → {Spanish value → English value} (scalars or lists of scalars)
  children  English key → Ctx applied to the nested dict (or to every dict of a nested list)
  entry     for "map" dicts whose keys are names (e.g. text styles): Ctx of every entry value;
            entry_names translates those names
  removed   keys (Spanish or English) that are no longer used and are dropped on load

The full table is documented in docs/LEGACY_KEYS.md.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from unicodedata import combining, normalize

from ...domain.graphics.camera import SPANISH


@dataclass
class Ctx:
    keys: dict[str, str] = field(default_factory=dict)
    values: dict[str, dict] = field(default_factory=dict)
    children: dict[str, Ctx] = field(default_factory=dict)
    entry: Ctx | None = None
    entry_names: dict[str, str] = field(default_factory=dict)
    removed: frozenset = frozenset()


def translate(data, ctx: Ctx):
    """Translates a loaded YAML/JSON value with the given context (returns a new value)."""
    if isinstance(data, list):
        return [translate(x, ctx) for x in data]
    if not isinstance(data, dict):
        return data
    if ctx.entry is not None:
        return {ctx.entry_names.get(k, k): translate(v, ctx.entry) for k, v in data.items()}
    out = {}
    for k, v in data.items():
        ek = _value(k, ctx.keys)
        if k in ctx.removed or ek in ctx.removed:
            continue
        if ek in ctx.values:
            v = _value(v, ctx.values[ek])
        if ek in ctx.children:
            v = translate(v, ctx.children[ek])
        out[ek] = v
    return out


class AsSaid(dict):
    """A table of values (or keys) that are found with accents and capitals too ("Órbita", "Título"), however the table writes them."""

    def __init__(self, *args):
        super().__init__(*args)
        self.plain = {plain(k): v for k, v in self.items()}


def plain(text: str) -> str:
    return "".join(c for c in normalize("NFD", text.strip().lower()) if not combining(c))


def _value(v, table: dict):
    if isinstance(v, list):
        return [_value(x, table) for x in v]
    if isinstance(v, str) and v not in table and isinstance(table, AsSaid):
        return table.plain.get(plain(v), v)
    return table.get(v, v) if isinstance(v, str) else v


# ── enum values ──────────────────────────────────────────────────────────────

TRANSITIONS = {"corte": "cut", "fundido": "fade", "negro": "fade_black", "slide_arriba": "slide_up",
               "desliz_izq": "slide_left", "circulo": "circle", "difuminar": "blur", "cortina": "curtain",
               "disolvencia": "dissolve", "circulo_abre": "wipe_circle", "cristal": "crystal",
               "atravesar": "through", "salir_de": "out_of", "seguir": "follow", "deslizar": "glide"}
# unchanged: flash, zoom, whip, pixel, radial
EFFECT_TYPES = {"zoom_golpe": "zoom_punch", "empuje": "push_in", "alejar": "pull_out", "sacudida": "shake",
                "congelar": "freeze", "pulso_ritmo": "beat_pulse"}
# unchanged: flash
SHOT_TYPES: dict[str, str] = {"grafico": "graphic"}  # polaroid, collage: same in both languages
# graphic shots / cues (docs/GRAPHICS.md): template names and their keys
GRAPHIC_TEMPLATES = AsSaid({"barras": "bars", "cifra": "number", "ficha": "product_card", "cartel": "title",
                     "titular": "headline", "lista": "list", "rotulo": "lower_third", "diagrama": "diagram",
                     "apuntes": "callouts", "vinetas": "bullets", "marco_ventana": "pip_frame", "escena": "scene",
                     "lineas": "line_chart", "frente_a_frente": "versus", "codigo": "code", "pantalla": "screen",
                     "dispositivo": "device",
                     "sellos": "stamps",
                     "contador": "flip_counter",
                     "opciones": "options",
                     "monton": "pile",
                     "transformar": "morph",
                     "trazo": "sketch",
                     "mapa": "map",
                     "titulo_cinetico": "kinetic_title"})
GRAPHIC_KEYS = AsSaid({"plantilla": "template", "titulo": "title", "datos": "data", "unidad": "unit", "prefijo": "prefix",
                "resaltar": "highlight", "maximo": "max", "valor": "value", "etiqueta": "label", "icono": "icon",
                "debajo": "sub", "desde": "from", "contar": "count", "nombre": "name", "imagen": "image",
                "caracteristicas": "specs", "precio": "price", "antetitulo": "kicker", "medio": "outlet",
                "fecha": "date", "elementos": "items", "marcas": "marks", "nodos": "nodes", "iconos": "icons",
                "flechas": "edges", "subtitulo": "caption", "tiempos": "times", "enlazar": "link",
                "accion": "action", "sujeto": "subject", "destino": "target",
                "datos2": "data2", "minimo": "min", "izquierda": "left", "derecha": "right", "filas": "rows",
                "lineas": "lines", "salida": "output", "resultado": "result", "cambia_a": "becomes", "cambia_en": "becomes_at", "lenguaje": "lang", "indicador": "prompt", "aumento": "zoom",
                "marco": "frame", "direccion": "url", "disposicion": "layout",
                "camara": "camera", "cantidad_camara": "camera_amount",
                "dispositivo": "device", "inicio_clip": "clip_start", "imagen2": "image2", "dispositivo2": "device2",
                "inicio_clip2": "clip_start2", "área": "area", "area_en": "area_at", "toques": "taps",
                "hasta": "to", "paso": "step", "lugares": "places", "paradas": "via", "ruta": "route", "distancia": "distance",
                "segundo": "at", "fuente": "source",
                "aspecto": "look",
                "centro": "hub", "icono_centro": "hub_icon",
                "fondo": "backdrop", "consulta_fondo": "backdrop_query"})
# values of graphic keys
CAMERA_MOVES = AsSaid({**{es: en for en, es in SPANISH.items()}, "ninguno": "none"})
BACKDROPS = AsSaid({"tomas": "footage", "metraje": "footage", "ninguno": "none", "ninguna": "none"})      # any other text is a file
BACKDROP = Ctx(keys=AsSaid({"archivo": "footage", "consulta": "broll", "desde": "start", "enfoque_x": "focus_x", "enfoque_y": "focus_y"}))
DIAGRAM_LAYOUTS = {"cadena": "chain", "flujo": "flow"}
CODE_RESULTS = {"bien": "ok", "mal": "error", "fallo": "error", "ninguno": "none"}
SCREEN_FRAMES = {"navegador": "browser", "celular": "phone", "ventana": "window", "ninguno": "none"}
DEVICES = AsSaid({"celular": "phone", "telefono": "phone", "tableta": "tablet", "portatil": "laptop", "computadora": "laptop"})
PILE_LOOKS = AsSaid({"recibo": "receipt", "tarjeta": "card"})
# script cues (script.md): the cue names that are not graphic templates, and their keys
CUE_KINDS = {"camara": "camera", "foto": "photo", "toma": "broll"}
CUE_KEYS = {"segundos": "seconds", "archivo": "file", "consulta": "query", "ventana": "pip", "marca": "brand",
            "origen": "source", "encuadre": "framing", "inicio_clip": "clip_start", "velocidad": "speed"}
PIP_CORNERS = {"abajo_derecha": "bottom_right", "abajo_izquierda": "bottom_left", "arriba_derecha": "top_right",
               "arriba_izquierda": "top_left"}
SCRIPT_TAKES = {"ultima": "last", "mejor": "best"}
SCRIPT_SUBTITLES = {"guion": "script", "voz": "speech"}
SUBTITLE_STYLES = AsSaid({"caja": "caption", "recuadro": "caption", "cinetico": "kinetic", "normal": "pillow"})
ROLES = {"gancho": "hook", "historia": "story", "revelacion": "reveal", "cierre": "outro",
         "apertura": "opening", "producto": "product", "estrella": "star"}
# unchanged: polaroid, collage; any other role (free text) is kept
CRITERIA = {"producto": "product", "accion": "action"}
TEXT_STYLES = {"gancho": "hook", "etiqueta": "label", "tarjeta": "card", "contador": "counter", "precio": "price"}
# unchanged: cta, simple
ANIMATIONS = {"escribir": "typewriter", "ninguna": "none"}
# unchanged: pop
HOOK_STRATEGIES = {"inicio": "start"}                # unchanged: teaser
FRAMING_MODES = {"recortar": "crop", "desenfoque": "blur"}   # unchanged: auto
FOOTAGE_KINDS = {"oficial": "official", "banco": "stock"}     # b-roll: a brand's own channel / a free library
MUSIC_ALIGN = {"exacto": "exact"}
MUSIC_FILE = {"ninguna": "none", "no": "none", "componer": "compose"}   # none = no music; compose = the engine's
MUSIC_SILENCES = {"suspenso": "suspense"}
MUSIC_ARG = {k: v for k, v in MUSIC_FILE.items() if k != "no"}   # sve audio --music: a file named "no" stays a file
SFX_NAMES = {"tecla": "keystroke", "obturador": "shutter"}   # unchanged: whoosh, pop, flash
RECIPE_NAMES = {"resena": "review", "antes_despues": "before_after"}
# unchanged: base, unboxing, tutorial, vlog, storytime
PROFILES = {"cuadrado": "square"}                    # unchanged: tiktok, reels, shorts, youtube

# ── configuration (recipes and project "settings") ───────────────────────────

COLOR = Ctx(keys={"hdr_blanco": "hdr_white", "niveles": "levels", "balance_blancos": "white_balance",
                  "luma_objetivo": "target_luma", "contraste": "contrast", "saturacion": "saturation",
                  "temperatura": "temperature", "nitidez": "sharpen", "vineta": "vignette",
                  "calidez": "warmth", "desvanecido": "fade", "tinte": "tint",
                  "referencia": "reference", "fuerza_referencia": "reference_strength",
                  "por_fuente": "per_source"})
# unchanged: auto, gamma_min, gamma_max, vibrance, lut

TEXT_STYLE_KEYS = {"tam": "size", "fuente": "font", "fondo": "background", "mayusculas": "uppercase",
                   "max_ancho": "max_width", "radio": "radius", "contorno": "outline",
                   "animacion": "animation", "velocidad": "speed", "desc_fuente": "desc_font",
                   "desc_tam": "desc_size"}
# unchanged: color, x, y, desc_color
TEXT_STYLE = Ctx(keys=TEXT_STYLE_KEYS, values={"animation": ANIMATIONS})

VISION = Ctx(
    keys={"activado": "enabled", "modelo": "model", "modelo_texto": "text_model", "dispositivo": "device",
          "positivos": "positive", "negativos": "negative", "pesos": "weights", "puntaje_min": "min_score", "puntaje_extender": "extend_score",
          "continuidad": "continuity", "duracion_min": "min_duration", "duracion_max": "max_duration",
          "mismo_producto": "same_product", "ventana": "window", "max_productos": "max_products",
          "estrellas": "stars", "vocabulario": "vocabulary", "plan_productos": "product_plan",
          "busqueda_producto": "product_search", "tarjetas": "cards", "contadores": "counters",
          "efecto_producto": "product_effect", "apertura_max": "opening_max",
          "sin_empaque": "unpacked", "empaques": "packaging",
          "nombres": "naming", "fotogramas_nombre": "name_frames", "candidatos_nombre": "name_candidates"},
    values={"naming": {"fotogramas": "frames", "decididor": "decider"}},
    # unchanged: fps
    children={"weights": Ctx(keys={"indicaciones": "prompts", "objeto": "objectness", "novedad": "novelty",
                                   "nitidez": "sharpness"})},
)

PHOTO = Ctx(   # new section: still photos and slideshows
    keys={"duracion": "duration", "transicion": "transition", "cantidad_movimiento": "motion_amount",
          "ajustar_a_musica": "fit_to_music", "duracion_min": "min_duration", "duracion_max": "max_duration",
          "tono_auto": "auto_tone", "omitir_duplicadas": "skip_duplicates", "omitir_borrosas": "skip_blurred",
          "segundos_duplicadas": "duplicate_seconds", "diferencia_duplicadas": "duplicate_difference",
          "nitidez_min": "min_sharpness", "parte_borrosa": "blur_share"},
    values={"transition": TRANSITIONS},
)

CONFIG = Ctx(
    keys={"idioma": "language", "salida": "output", "duracion": "duration", "ritmo": "pacing",
          "gancho": "hook", "seleccion": "selection", "analisis": "analysis",
          "transcripcion": "transcription", "encuadre": "framing", "transiciones": "transitions",
          "efectos": "effects", "musica": "music", "subtitulos": "subtitles", "textos": "texts",
          "exportar": "export", "verificacion": "check", "visión": "vision", "foto": "photo",
          "presentacion": "slideshow", "llamada": "cta", "charla": "talk", "pausas": "pauses",
          "graficos": "graphics", "explicativo": "explainer", "guion": "script", "ventana": "pip",
          "tomas_externas": "broll", "revision": "review", "decisor": "decider"},
    removed=frozenset({"cierre"}),
    children={
        "output": Ctx(keys={"ancho": "width", "alto": "height", "plataforma": "platform"}, removed=frozenset({"perfiles"})),
        "cta": Ctx(keys={"texto": "text", "duracion": "duration"}),
        "pauses": Ctx(keys={"pausa_minima": "min_pause", "pausa_dejada": "keep_pause",
                            "silencio_db": "silence_db", "tramo_minimo": "min_span",
                            "activo": "enabled", "transicion": "transition"},
                      values={"transition": TRANSITIONS}),
        "script": Ctx(keys={"archivo": "file", "coincidencia_min": "min_match", "toma": "take",
                            "margen_inicio": "pad_start", "margen_fin": "pad_end", "union_max": "join_gap",
                            "acercamiento": "punch_in", "subtitulos": "subtitles", "reencuadre_cada": "reframe_every",
                            "deriva": "drift", "apoyos": "support", "apoyos_repartir": "support_spread", "primer_plano": "close_up",
                            "tomas_auto": "auto_broll", "apertura": "opening", "camara_max": "max_camera",
                            "toma_min": "auto_min", "transicion": "transition", "fundido_tomas": "cutaway_fade",
                            "cortos": "shorts", "cortos_max": "shorts_max", "corto_min": "short_min",
                            "corto_max": "short_max",
                            "lineas_auto": "auto_line_chart", "versus_auto": "auto_versus", "codigo_auto": "auto_code",
                            "capturas_auto": "auto_screen", "diagramas_auto": "auto_diagram", "mapas_auto": "auto_map",
                            "cifras_en_contexto": "figure_context", "escenas_ajustadas": "scene_fit",
                            "barras_con_verbos": "verb_bars", "graficos_con_la_voz": "anchor_graphics",
                            "transiciones_auto": "auto_transitions", "plantillas_auto": "auto_templates"},
                      values={"take": SCRIPT_TAKES, "subtitles": SCRIPT_SUBTITLES, "transition": TRANSITIONS}),
        "pip": Ctx(keys={"activo": "enabled", "esquina": "corner", "tam": "size", "segundos_min": "min_seconds"},
                   values={"corner": PIP_CORNERS}),
        "duration": Ctx(keys={"objetivo": "target", "maximo": "max", "estricta": "strict"}, removed=frozenset({"minimo"})),
        "pacing": Ctx(keys={"toma_min": "shot_min", "toma_max": "shot_max", "frase_max": "phrase_max",
                            "separacion_min": "min_gap", "acelerar_sin_voz": "speed_without_voice"}),
        "hook": Ctx(keys={"estrategia": "strategy", "duracion": "duration", "texto": "text",
                          "transicion": "transition", "duracion_texto": "text_duration"},
                    values={"strategy": HOOK_STRATEGIES, "transition": TRANSITIONS}),
        "selection": Ctx(
            keys={"pesos": "weights", "palabras_clave": "keywords", "luz_minima": "min_brightness",
                  "borroso_percentil": "blur_percentile", "usar_todas_las_fuentes": "use_all_sources",
                  "cobertura": "coverage"},
            children={"weights": Ctx(keys={"movimiento": "motion", "picos": "peaks", "voz": "voice",
                                           "palabras_clave": "keywords", "nitidez": "sharpness"})}),
        "analysis": Ctx(keys={"muestras_por_seg": "samples_per_sec", "umbral_escena": "scene_threshold",
                              "trabajos": "jobs"}),
        "transcription": Ctx(keys={"modelo": "model", "idioma": "language", "contexto": "context",
                                   "prob_min": "min_probability", "motor": "engine",
                                   "reemplazar": "replace", "margen_voz_ms": "vad_pad_ms"}),
        "color": COLOR,
        "framing": Ctx(keys={"modo": "mode", "enfoque_x": "focus_x", "enfoque_y": "focus_y",
                             "margen_zoom": "zoom_margin", "empuje_lento": "slow_push", "cara": "face"},
                       values={"mode": FRAMING_MODES}),
        "transitions": Ctx(keys={"rotacion": "rotation", "duracion": "duration"},
                           values={"rotation": TRANSITIONS}, removed=frozenset({"sonido"})),
        "effects": Ctx(keys={"zoom_en_picos": "zoom_on_peaks", "zoom_escala": "zoom_scale",
                             "pulso_cantidad": "pulse_amount", "zoom_proporcion": "zoom_ratio",
                             "flash_en_reveal": "flash_on_reveal", "barra_progreso": "progress_bar",
                             "color_barra": "progress_bar_color"}),
        "audio": Ctx(keys={"usar_original": "use_original", "ruido": "denoise",
                           "voz_limpia": "clean_voice", "mezcla_limpieza": "clean_mix", "paso_alto": "highpass",
                           "eq_voz": "voice_eq", "compresor": "compressor",
                           "ganancia_sin_voz_db": "gain_without_voice_db", "pico": "true_peak",
                           "ganancia_max_master_db": "master_max_gain_db", "dibujadas_db": "drawn_shot_db",
                           "respiraciones": "breaths", "nivelador_voz": "voice_leveler",
                           "voz_presencia": "voice_presence"}),
        "music": Ctx(keys={"archivo": "file", "carpeta": "folder", "volumen_con_voz_db": "volume_with_voice_db",
                           "volumen_sin_voz_db": "volume_without_voice_db", "entrada_seg": "start_at",
                           "fundido_salida": "fade_out", "fundido_entrada": "fade_in",
                           "cortes_en_beat": "cuts_on_beat", "medio_tiempo": "half_beats",
                           "drop_en_seg": "drop_at", "alinear": "align", "_entrada": "_start",
                           "bpm": "bpm", "factor_tempo": "tempo_factor", "lista": "playlist",
                           "relativa_a_voz": "relative_to_voice", "bajo_voz_db": "under_voice_db",
                           "bajo_pausa_db": "under_pause_db", "entrada_mas_db": "intro_db",
                           "componer": "compose"},
                     values={"file": MUSIC_FILE, "align": MUSIC_ALIGN},
                     children={"compose": Ctx(keys={"estilo": "preset", "semilla": "seed", "silencios": "silences",
                                                    "acentos": "accents", "volumen_lufs": "lufs"},
                                              values={"silences": MUSIC_SILENCES})}),
        "sfx": Ctx(keys={"activado": "enabled", "volumen_db": "volume_db", "pop_en_textos": "pop_on_texts",
                         "tecleo": "typing", "tecleo_db": "typing_db", "tecleo_max_por_seg": "typing_max_per_sec",
                         "whoosh_en_transiciones": "whoosh_on_transitions"}),
        "subtitles": Ctx(keys={"max_palabras": "max_words", "max_caracteres": "max_chars",
                               "mayusculas": "uppercase", "fuente": "font", "tam": "size", "resalte": "highlight",
                               "borde": "stroke", "borde_color": "stroke_color", "sombra": "shadow",
                               "animacion": "animation", "estilo": "style"},
                         values={"animation": ANIMATIONS, "style": SUBTITLE_STYLES}),
        "texts": Ctx(keys={"estilos": "styles"},
                     children={"styles": Ctx(entry=TEXT_STYLE, entry_names=TEXT_STYLES)}),
        "export": Ctx(keys={"portada": "cover", "portada_seg": "cover_at"}),
        "polaroid": Ctx(keys={"ancho": "width", "centro_y": "center_y", "fuente": "font", "caida": "drop_time",
                              "destello": "flash"}),
        "collage": Ctx(keys={"columnas": "columns"}),
        "check": Ctx(keys={"tolerancia_volumen_lu": "loudness_tolerance_lu", "silencio_db": "silence_db",
                           "silencio_seg": "silence_sec", "silencio_compuesto_max_seg": "composed_silence_max_sec", "salto_corte_lu": "cut_jump_lu",
                           "sfx_max_vs_mezcla_lu": "sfx_max_vs_mix_lu",
                           "musica_max_vs_original_lu": "music_max_vs_original_lu",
                           "musica_min_bajo_voz_lu": "music_min_under_voice_lu",
                           "tecleo_max_por_seg": "typing_max_per_sec", "tecleo_max_vs_mezcla_lu": "typing_max_vs_mix_lu",
                           "aspereza": "harsh_ratio", "aspereza_ventana": "harsh_window_ratio",
                           "negro_min_seg": "black_min_sec", "congelado_min_seg": "freeze_min_sec",
                           "tolerancia_beat_seg": "beat_tolerance_sec", "seguro_arriba": "safe_top",
                           "seguro_abajo": "safe_bottom", "seguro_derecha": "safe_right",
                           "columna_botones": "right_rail", "tolerancia_duracion": "duration_tolerance",
                           "escuchar_max": "listen_max", "escuchar_seg": "listen_sec"}),
        "decider": Ctx(keys={"activado": "enabled", "umbral": "threshold", "modelo_nli": "nli_model",
                             "modelo_llm": "llm_model", "llm": "llm", "llm_min": "llm_min", "espera_max": "timeout",
                             "dispositivo": "device", "arrancar_llm": "llm_start"}),
        "review": Ctx(keys={"vueltas": "rounds", "lectura_cps": "read_cps", "grafico_max": "graphic_max",
                            "holgura_camara": "camera_slack", "escalera": "ladder", "intentos_toma": "clip_tries",
                            "parecido_toma": "clip_match", "caras": "faces", "guardar_intentos": "keep_attempts"}),
        "vision": VISION,
        "photo": PHOTO,
        "graphics": Ctx(keys={"paquete": "pack", "tema": "theme", "fondo": "backdrop"}, values={"backdrop": BACKDROPS},
                        children={"backdrop": BACKDROP}),      # the theme's own keys are English only
        "broll": Ctx(keys={"fuentes": "sources", "candidatos": "candidates", "limite_busqueda": "search_limit",
                           "segundos_max": "max_seconds", "proporcion_max": "max_share", "credito": "credit",
                           "segundos_credito": "credit_seconds", "alto_min": "min_height", "megas_max": "max_megabytes",
                           "licencias": "licenses", "encuadre": "framing", "minutos_vista_previa": "preview_minutes",
                           "marcas": "brands", "texto": "text", "parecido_min": "min_match",
                           "tarjeta_reserva": "fallback_card", "interes_min": "min_interest",
                           "miniaturas": "thumbnails", "vivas": "lively", "aburridas": "dull"},
                     values={"framing": FRAMING_MODES, "sources": FOOTAGE_KINDS},
                     children={"max_seconds": Ctx(keys=FOOTAGE_KINDS), "max_share": Ctx(keys=FOOTAGE_KINDS),
                               "brands": Ctx(keys={"nombre": "name", "canal": "channel_id", "alias": "aliases"})}),
    },
)

# ── plan.json ────────────────────────────────────────────────────────────────

EFFECT = Ctx(keys={"tipo": "type", "escala": "scale", "cantidad": "amount", "amplitud": "amplitude",
                   "seg": "seconds"},
             values={"type": EFFECT_TYPES})
SEARCH = Ctx(keys={"en": "range", "criterio": "criterion", "texto": "text"}, values={"criterion": CRITERIA})
SHOT = Ctx(
    keys=AsSaid({"fuente": "source", "ini": "start", "fin": "end", "velocidad": "speed", "rol": "role",
          "transicion": "transition", "efectos": "effects", "golpes": "beats", "continua": "continuous",
          "buscar": "search", "_buscado": "_searched", "tipo": "type", "de_toma": "from_shot",
          "de_tomas": "from_shots", "fondo_de": "background_from", "texto": "text", "giro": "tilt",
          "columnas": "columns", "enfoque_x": "focus_x", "enfoque_y": "focus_y", "volumen_db": "volume_db",
          "silenciar": "mute", "congelar": "freeze", "nota": "note", "puntaje": "score", "pico": "peak",
          "voz": "voice", "grupo": "group", "_golpes": "_beats", "duracion": "duration",
          "movimiento": "motion", "cantidad_movimiento": "motion_amount", "tono_auto": "auto_tone",
          "transicion_en": "transition_at", **GRAPHIC_KEYS}),
    # unchanged: dur, zoom, subdivision, color (its keys use the color table)
    values={"role": ROLES, "transition": TRANSITIONS, "type": SHOT_TYPES, "template": GRAPHIC_TEMPLATES,
            "layout": DIAGRAM_LAYOUTS, "frame": SCREEN_FRAMES, "result": CODE_RESULTS, "camera": CAMERA_MOVES, "device": DEVICES, "device2": DEVICES, "look": PILE_LOOKS,
            "backdrop": BACKDROPS},
    children={"backdrop": BACKDROP, "effects": EFFECT, "search": SEARCH, "_searched": SEARCH, "color": COLOR},
    removed=frozenset({"_apariciones"}),
)
TEXT = Ctx(
    keys={**TEXT_STYLE_KEYS, "texto": "text", "descripcion": "description", "ini": "start", "fin": "end",
          "toma": "shot", "hasta_toma": "until_shot", "estilo": "style", "sonido": "sound"},
    # unchanged: pop, sfx (its value uses the sound table), color, x, y, desc_color
    values={"style": TEXT_STYLES, "animation": ANIMATIONS, "sfx": SFX_NAMES},
)
# a cutaway (plan "cutaways") or a script cue: a graphic's keys plus where / how long it shows
CUTAWAY = Ctx(
    keys=AsSaid({"tipo": "type", "en_frase": "at_sentence", "hasta_frase": "until_sentence", "ini": "start", "fin": "end",
          "nota": "note", "texto": "text", "movimiento": "motion", "cantidad_movimiento": "motion_amount",
          "duracion": "duration", "desde_palabra": "from_word", "encaje": "fit", "dicho": "said", "consulta_local": "query_local",
          "idioma_consulta": "query_lang", "reserva": "fallback",
          "enfoque_x": "focus_x", "enfoque_y": "focus_y", "transicion": "transition",
          "transicion_salida": "transition_out", "transicion_en": "transition_at", **CUE_KEYS, **GRAPHIC_KEYS}),
    values={"transition": TRANSITIONS, "transition_out": TRANSITIONS, "type": {**SHOT_TYPES, **CUE_KINDS},
            "template": AsSaid({**GRAPHIC_TEMPLATES, **CUE_KINDS}), "framing": FRAMING_MODES,
            "source": FOOTAGE_KINDS, "layout": DIAGRAM_LAYOUTS, "frame": SCREEN_FRAMES, "result": CODE_RESULTS,
            "camera": CAMERA_MOVES, "device": DEVICES, "device2": DEVICES, "look": PILE_LOOKS, "backdrop": BACKDROPS},
    children={"backdrop": BACKDROP},
)
PLAN = Ctx(keys={"nota": "note", "tomas": "shots", "textos": "texts", "candidatos_extra": "extra_candidates",
                 "guion": "script", "frases": "sentences", "tomas_encima": "cutaways"},
           children={"shots": SHOT, "texts": TEXT, "extra_candidates": SHOT, "cutaways": CUTAWAY})

# ── project file (proyecto.yaml → project.yaml) ─────────────────────────────

PROJECT = Ctx(keys={"nombre": "name", "receta": "recipe", "fuentes": "sources", "ajustes": "settings"},
              values={"recipe": RECIPE_NAMES},
              children={"sources": Ctx(keys={"ruta": "path"}), "settings": CONFIG})

# ── cache files ──────────────────────────────────────────────────────────────

MEDIA_INFO = Ctx(keys={"ruta": "path", "duracion": "duration", "audio": "has_audio",
                       "audio_canales": "audio_channels", "audio_indice": "audio_index", "ancho": "width",
                       "alto": "height", "rotacion": "rotation"})
# unchanged: id, fps, codec, pix_fmt, transfer, primaries, hdr, hlg, proxy, wav
WORD = Ctx(keys={"p": "word", "ini": "start", "fin": "end"})          # unchanged: prob
ANALYSIS = Ctx(
    keys={"duracion": "duration", "muestras": "samples", "escenas": "scenes", "palabras": "words", "voz": "voice"},
    children={"samples": Ctx(keys={"luz": "brightness", "nitidez": "sharpness", "movimiento": "motion"}),
              "audio": Ctx(keys={"paso": "step", "picos": "peaks", "db_medio": "median_db"}),
              "words": WORD,
              "voice": Ctx(keys={"tramos": "segments", "proporcion": "ratio"})},
)
MUSIC_ANALYSIS = Ctx(keys={"duracion": "duration", "intervalo": "interval", "golpes": "beats"})

# ── rendered summary (resumen.json → summary.json), read only by tools ──────

SUMMARY = Ctx(
    keys={"duracion_seg": "duration_sec", "tomas": "shots", "resolucion": "resolution", "musica": "music",
          "subtitulos_auto": "auto_subtitles", "textos": "texts", "efectos_sonido": "sound_effects",
          "tiempo_render_seg": "render_time_sec", "tomas_detalle": "shot_details"},
    children={"music": Ctx(keys={"archivo": "file", "desde_seg": "start_sec"}),
              "audio": Ctx(keys={"antes_lufs": "before_lufs", "despues_lufs": "after_lufs",
                                 "pico_dbtp": "true_peak_dbtp"}),
              "shot_details": Ctx(keys={"tipo": "type", "fuente": "source", "de": "from", "a": "to",
                                        "en_video": "in_video", "corte_seg": "cut_sec", "rol": "role",
                                        "transicion": "transition"},
                                  values={"role": ROLES, "transition": TRANSITIONS})},
)

# ── file and folder names ────────────────────────────────────────────────────

FILES = {"project.yaml": "proyecto.yaml", "plan_used.json": "plan_usado.json",
         "config_used.json": "config_usada.json", "summary.json": "resumen.json", "script.md": "guion.md"}
FOLDERS = {"projects": "proyectos", "recipes": "recetas", "music": "musica", "sfx": "sfx"}
# cache: <id>_media.json ← <id>_info.json, <id>_analysis.json ← <id>_analisis.json,
#        <wav>_words.json ← <wav>_palabras.json, music_<song>.json ← musica_<song>.json
CACHE_FILES = {"media": ("{key}_media.json", "{key}_info.json", MEDIA_INFO),
               "analysis": ("{key}_analysis.json", "{key}_analisis.json", ANALYSIS),
               "words": ("{key}_words.json", "{key}_palabras.json", WORD),
               "music": ("music_{key}.json", "musica_{key}.json", MUSIC_ANALYSIS),
               "decisions": ("decisions_{key}.json", "decisiones_{key}.json", Ctx())}
ENV_WORKSPACE = ("SVE_WORKSPACE", "MOTOR_ESPACIO")


def config(d: dict) -> dict:
    return translate(d or {}, CONFIG)


def plan(d: dict) -> dict:
    return translate(d or {}, PLAN)


def project(d: dict) -> dict:
    return translate(d or {}, PROJECT)


def summary(d: dict) -> dict:
    return translate(d or {}, SUMMARY)


def recipe_name(name: str) -> str:
    return RECIPE_NAMES.get(name, name)


def legacy_recipe_name(name: str) -> str | None:
    """Spanish file name of a recipe (resena for review…), or None if it has none."""
    return next((es for es, en in RECIPE_NAMES.items() if en == name), None)


def profile_name(name: str | None) -> str | None:
    return PROFILES.get(name, name) if name else name


def legacy_sfx_name(name: str) -> str | None:
    return next((es for es, en in SFX_NAMES.items() if en == name), None)


def graphic(spec: dict) -> dict:
    """A graphic cue / shot with Spanish keys and template name → English ("barras" → "bars")."""
    return translate(spec, SHOT)


def cue(spec: dict) -> dict:
    """A script cue with Spanish names → English ("barras" → "bars", "camara" → "camera", "segundos" → "seconds")."""
    return translate(spec, CUTAWAY)

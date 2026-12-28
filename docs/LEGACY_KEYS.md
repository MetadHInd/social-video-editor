# Legacy Spanish keys → English

Earlier versions of this engine used Spanish names everywhere. Files written by them keep working:
`adapters/files/legacy_es.py` translates them **when they are loaded**, so the domain only sees English.
English input passes through unchanged; keys or values that are not in these tables are kept as they are.
New outputs (`plan_used.json`, `config_used.json`, `summary.json`, cache files) are always written in English.
This file is the human-readable copy of the tables in that module (a test checks it lists every mapping).

## Files and folders

### File names

| Spanish | English |
|---|---|
| `proyecto.yaml` | `project.yaml` |
| `plan_usado.json` | `plan_used.json` |
| `config_usada.json` | `config_used.json` |
| `resumen.json` | `summary.json` |
| `guion.md` | `script.md` |

### Workspace folders (the English one is used when it exists)

| Spanish | English |
|---|---|
| `proyectos` | `projects` |
| `recetas` | `recipes` |
| `musica` | `music` |

### Cache files (legacy files are read, never modified)

| Spanish | English |
|---|---|
| `<id>_info.json` | `<id>_media.json` |
| `<id>_analisis.json` | `<id>_analysis.json` |
| `<id>_palabras.json` | `<id>_words.json` |
| `musica_<id>.json` | `music_<id>.json` |
| `decisiones_<id>.json` | `decisions_<id>.json` |

### Environment variables

| Spanish | English |
|---|---|
| `MOTOR_ESPACIO` | `SVE_WORKSPACE` |

### Recipe names (files `recetas/resena.yaml` … are found too)

| Spanish | English |
|---|---|
| `resena` | `review` |
| `antes_despues` | `before_after` |

### Export profiles (`--profile`)

| Spanish | English |
|---|---|
| `cuadrado` | `square` |

### Sound effect files in `sfx/` (a legacy file is used if present)

| Spanish | English |
|---|---|
| `tecla` | `keystroke` |
| `obturador` | `shutter` |

## Command line

| Spanish | English |
|---|---|
| `motor` | `sve / social-video-editor` |
| `nuevo` | `new` |
| `analizar` | `analyze` |
| `vistazo` | `thumbs` |
| `planear` | `plan` |
| `render` | `render` |
| `montar` | `build` |
| `ver` | `view` |
| `informe` | `report` |
| `recetas` | `recipes` |
| `musica` | `music` |
| `verificar` | `check` |
| `productos` | `products` |
| `hacer` | `make` |
| `mejorar` | `enhance` |
| `grafico` | `graphic` |
| `tomas` | `broll` |
| `transcribir` | `transcribe` |
| `audio` | `audio` |
| `davinci` | `(removed)` |
| `--borrador` | `--draft` |
| `--perfil` | `--profile` |
| `--sin-musica` | `--no-music` |
| `--forzar` | `--force` |
| `--receta` | `--recipe` |
| `--fuentes` | `--sources` |
| `--fuente` | `--source` |
| `--desde` | `--start` |
| `--hasta` | `--end` |
| `--cada` | `--every` |
| `--salida` | `--out` |
| `--simular` | `--dry-run` |
| `--sin-usar` | `--unused` |
| `--limpiar` | `--clean` |
| `--consulta` | `--query` |
| `--cuantas` | `--count` |
| `--elegir` | `--pick` |
| `--horizontal` | `--landscape` |
| `--si` | `--yes` |
| `--completo` | `--full` |
| `--corto` | `--short` |
| `--cortos` | `--shorts` |
| `--modelo` | `--model` |
| `--idioma` | `--language` |
| `--voz` | `--voice` |
| `--desfase` | `--offset` |
| `--musica` | `--music` |
| `--estilo` | `--preset` |
| `--semilla` | `--seed` |
| `--guion` | `--script` |
| `--secciones` | `--sections` |
| `--acentos` | `--accents` |
| `--efectos` | `--sfx` |
| `--voz-presencia` | `--voice-presence` |
| `--volumen` | `--loudness` |
| `--musica-bajo-voz` | `--music-under-voice-db` |
| `--musica-bajo-pausa` | `--music-under-pause-db` |
| `--musica-intro` | `--music-intro-db` |
| `--resumen` | `--summary` |
| `--textos` | `--texts` |
| `--partitura` | `--score` |
| `--pistas` | `--stems` |
| `--plataforma` | `--platform` |
| `--contexto` | `--context` |
| `--reemplazar` | `--replace` |
| `--margen-voz-ms` | `--vad-pad-ms` |
| `--en` | `--at` |

## Recipes and project settings

Recipes (`recipes/*.yaml`, legacy `recetas/*.yaml`) and the `settings` of a project use these keys.

### Keys of `config`

| Spanish | English |
|---|---|
| `idioma` | `language` |
| `salida` | `output` |
| `duracion` | `duration` |
| `ritmo` | `pacing` |
| `gancho` | `hook` |
| `seleccion` | `selection` |
| `analisis` | `analysis` |
| `transcripcion` | `transcription` |
| `encuadre` | `framing` |
| `transiciones` | `transitions` |
| `efectos` | `effects` |
| `musica` | `music` |
| `subtitulos` | `subtitles` |
| `textos` | `texts` |
| `exportar` | `export` |
| `verificacion` | `check` |
| `visión` | `vision` |
| `foto` | `photo` |
| `presentacion` | `slideshow` |
| `llamada` | `cta` |
| `charla` | `talk` |
| `explicativo` | `explainer` |
| `guion` | `script` |
| `ventana` | `pip` |
| `pausas` | `pauses` |
| `graficos` | `graphics` |
| `tomas_externas` | `broll` |
| `revision` | `review` |
| `decisor` | `decider` |

Removed (dropped on load) in `config`: `cierre`

### Keys of `config.output`

| Spanish | English |
|---|---|
| `ancho` | `width` |
| `alto` | `height` |
| `plataforma` | `platform` |

Removed (dropped on load) in `config.output`: `perfiles`

### Keys of `config.cta`

| Spanish | English |
|---|---|
| `texto` | `text` |
| `duracion` | `duration` |

### Keys of `config.pauses`

| Spanish | English |
|---|---|
| `pausa_minima` | `min_pause` |
| `pausa_dejada` | `keep_pause` |
| `silencio_db` | `silence_db` |
| `tramo_minimo` | `min_span` |
| `activo` | `enabled` |
| `transicion` | `transition` |

### Keys of `config.script` (the explainer recipe's script)

| Spanish | English |
|---|---|
| `archivo` | `file` |
| `coincidencia_min` | `min_match` |
| `toma` | `take` |
| `margen_inicio` | `pad_start` |
| `margen_fin` | `pad_end` |
| `union_max` | `join_gap` |
| `acercamiento` | `punch_in` |
| `subtitulos` | `subtitles` |
| `reencuadre_cada` | `reframe_every` |
| `deriva` | `drift` |
| `apoyos` | `support` |
| `apoyos_repartir` | `support_spread` |
| `primer_plano` | `close_up` |
| `tomas_auto` | `auto_broll` |
| `apertura` | `opening` |
| `camara_max` | `max_camera` |
| `toma_min` | `auto_min` |
| `transicion` | `transition` |
| `fundido_tomas` | `cutaway_fade` |
| `cortos` | `shorts` |
| `cortos_max` | `shorts_max` |
| `corto_min` | `short_min` |
| `corto_max` | `short_max` |
| `lineas_auto` | `auto_line_chart` |
| `versus_auto` | `auto_versus` |
| `codigo_auto` | `auto_code` |
| `capturas_auto` | `auto_screen` |
| `diagramas_auto` | `auto_diagram` |
| `mapas_auto` | `auto_map` |
| `cifras_en_contexto` | `figure_context` |
| `escenas_ajustadas` | `scene_fit` |
| `barras_con_verbos` | `verb_bars` |
| `graficos_con_la_voz` | `anchor_graphics` |
| `transiciones_auto` | `auto_transitions` |
| `plantillas_auto` | `auto_templates` |

### Values of `config.script.take`

| Spanish | English |
|---|---|
| `ultima` | `last` |
| `mejor` | `best` |

### Values of `config.script.subtitles`

| Spanish | English |
|---|---|
| `guion` | `script` |
| `voz` | `speech` |

### Keys of `config.pip` (the presenter's window over full-frame cutaways)

| Spanish | English |
|---|---|
| `activo` | `enabled` |
| `esquina` | `corner` |
| `tam` | `size` |
| `segundos_min` | `min_seconds` |

### Values of `config.pip.corner`

| Spanish | English |
|---|---|
| `abajo_derecha` | `bottom_right` |
| `abajo_izquierda` | `bottom_left` |
| `arriba_derecha` | `top_right` |
| `arriba_izquierda` | `top_left` |

### Keys of `config.duration`

| Spanish | English |
|---|---|
| `objetivo` | `target` |
| `maximo` | `max` |
| `estricta` | `strict` |

Removed (dropped on load) in `config.duration`: `minimo`

### Keys of `config.pacing`

| Spanish | English |
|---|---|
| `toma_min` | `shot_min` |
| `toma_max` | `shot_max` |
| `frase_max` | `phrase_max` |
| `separacion_min` | `min_gap` |
| `acelerar_sin_voz` | `speed_without_voice` |

### Keys of `config.hook`

| Spanish | English |
|---|---|
| `estrategia` | `strategy` |
| `duracion` | `duration` |
| `texto` | `text` |
| `transicion` | `transition` |
| `duracion_texto` | `text_duration` |

### Values of `config.hook.strategy`

| Spanish | English |
|---|---|
| `inicio` | `start` |

### Values of `config.hook.transition`

| Spanish | English |
|---|---|
| `corte` | `cut` |
| `fundido` | `fade` |
| `negro` | `fade_black` |
| `slide_arriba` | `slide_up` |
| `desliz_izq` | `slide_left` |
| `circulo` | `circle` |
| `difuminar` | `blur` |
| `cortina` | `curtain` |
| `disolvencia` | `dissolve` |
| `circulo_abre` | `wipe_circle` |
| `cristal` | `crystal` |
| `atravesar` | `through` |
| `salir_de` | `out_of` |
| `seguir` | `follow` |
| `deslizar` | `glide` |

### Keys of `config.selection`

| Spanish | English |
|---|---|
| `pesos` | `weights` |
| `palabras_clave` | `keywords` |
| `luz_minima` | `min_brightness` |
| `borroso_percentil` | `blur_percentile` |
| `usar_todas_las_fuentes` | `use_all_sources` |
| `cobertura` | `coverage` |

### Keys of `config.selection.weights`

| Spanish | English |
|---|---|
| `movimiento` | `motion` |
| `picos` | `peaks` |
| `voz` | `voice` |
| `palabras_clave` | `keywords` |
| `nitidez` | `sharpness` |

### Keys of `config.analysis`

| Spanish | English |
|---|---|
| `muestras_por_seg` | `samples_per_sec` |
| `umbral_escena` | `scene_threshold` |
| `trabajos` | `jobs` |

### Keys of `config.transcription`

| Spanish | English |
|---|---|
| `modelo` | `model` |
| `idioma` | `language` |
| `contexto` | `context` |
| `prob_min` | `min_probability` |
| `motor` | `engine` |
| `reemplazar` | `replace` |
| `margen_voz_ms` | `vad_pad_ms` |

### Keys of `config.color`

| Spanish | English |
|---|---|
| `hdr_blanco` | `hdr_white` |
| `niveles` | `levels` |
| `balance_blancos` | `white_balance` |
| `luma_objetivo` | `target_luma` |
| `contraste` | `contrast` |
| `saturacion` | `saturation` |
| `temperatura` | `temperature` |
| `nitidez` | `sharpen` |
| `vineta` | `vignette` |
| `calidez` | `warmth` |
| `desvanecido` | `fade` |
| `tinte` | `tint` |
| `referencia` | `reference` |
| `fuerza_referencia` | `reference_strength` |
| `por_fuente` | `per_source` |

### Keys of `config.framing`

| Spanish | English |
|---|---|
| `modo` | `mode` |
| `enfoque_x` | `focus_x` |
| `enfoque_y` | `focus_y` |
| `margen_zoom` | `zoom_margin` |
| `empuje_lento` | `slow_push` |
| `cara` | `face` |

### Values of `config.framing.mode`

| Spanish | English |
|---|---|
| `recortar` | `crop` |
| `desenfoque` | `blur` |

### Keys of `config.transitions`

| Spanish | English |
|---|---|
| `rotacion` | `rotation` |
| `duracion` | `duration` |

Values of `config.transitions.rotation`: same as `config.hook.transition`.

Removed (dropped on load) in `config.transitions`: `sonido`

### Keys of `config.effects`

| Spanish | English |
|---|---|
| `zoom_en_picos` | `zoom_on_peaks` |
| `zoom_escala` | `zoom_scale` |
| `pulso_cantidad` | `pulse_amount` |
| `zoom_proporcion` | `zoom_ratio` |
| `flash_en_reveal` | `flash_on_reveal` |
| `barra_progreso` | `progress_bar` |
| `color_barra` | `progress_bar_color` |

### Keys of `config.audio`

| Spanish | English |
|---|---|
| `usar_original` | `use_original` |
| `ruido` | `denoise` |
| `voz_limpia` | `clean_voice` |
| `mezcla_limpieza` | `clean_mix` |
| `paso_alto` | `highpass` |
| `eq_voz` | `voice_eq` |
| `compresor` | `compressor` |
| `ganancia_sin_voz_db` | `gain_without_voice_db` |
| `pico` | `true_peak` |
| `ganancia_max_master_db` | `master_max_gain_db` |
| `dibujadas_db` | `drawn_shot_db` |
| `respiraciones` | `breaths` |
| `nivelador_voz` | `voice_leveler` |
| `voz_presencia` | `voice_presence` |

### Keys of `config.music`

| Spanish | English |
|---|---|
| `archivo` | `file` |
| `carpeta` | `folder` |
| `volumen_con_voz_db` | `volume_with_voice_db` |
| `volumen_sin_voz_db` | `volume_without_voice_db` |
| `entrada_seg` | `start_at` |
| `fundido_salida` | `fade_out` |
| `fundido_entrada` | `fade_in` |
| `cortes_en_beat` | `cuts_on_beat` |
| `medio_tiempo` | `half_beats` |
| `drop_en_seg` | `drop_at` |
| `alinear` | `align` |
| `_entrada` | `_start` |
| `bpm` | `bpm` |
| `factor_tempo` | `tempo_factor` |
| `lista` | `playlist` |
| `relativa_a_voz` | `relative_to_voice` |
| `bajo_voz_db` | `under_voice_db` |
| `bajo_pausa_db` | `under_pause_db` |
| `entrada_mas_db` | `intro_db` |
| `componer` | `compose` |

### Keys of `config.music.compose`

| Spanish | English |
|---|---|
| `estilo` | `preset` |
| `semilla` | `seed` |
| `silencios` | `silences` |
| `acentos` | `accents` |
| `volumen_lufs` | `lufs` |

### Values of `config.music.compose.silences`

| Spanish | English |
|---|---|
| `suspenso` | `suspense` |

### Values of `config.music.file`

| Spanish | English |
|---|---|
| `ninguna` | `none` |
| `no` | `none` |
| `componer` | `compose` |

### Values of `config.music.align`

| Spanish | English |
|---|---|
| `exacto` | `exact` |

### Keys of `config.sfx`

| Spanish | English |
|---|---|
| `activado` | `enabled` |
| `volumen_db` | `volume_db` |
| `pop_en_textos` | `pop_on_texts` |
| `tecleo` | `typing` |
| `tecleo_db` | `typing_db` |
| `tecleo_max_por_seg` | `typing_max_per_sec` |
| `whoosh_en_transiciones` | `whoosh_on_transitions` |

### Keys of `config.subtitles`

| Spanish | English |
|---|---|
| `max_palabras` | `max_words` |
| `max_caracteres` | `max_chars` |
| `mayusculas` | `uppercase` |
| `fuente` | `font` |
| `tam` | `size` |
| `resalte` | `highlight` |
| `borde` | `stroke` |
| `borde_color` | `stroke_color` |
| `sombra` | `shadow` |
| `animacion` | `animation` |
| `estilo` | `style` |

### Values of `config.subtitles.animation`

| Spanish | English |
|---|---|
| `escribir` | `typewriter` |
| `ninguna` | `none` |

### Values of `config.subtitles.style`

| Spanish | English |
|---|---|
| `caja` | `caption` |
| `recuadro` | `caption` |
| `cinetico` | `kinetic` |
| `normal` | `pillow` |

### Keys of `config.texts`

| Spanish | English |
|---|---|
| `estilos` | `styles` |

### Names of the entries of `config.texts.styles`

| Spanish | English |
|---|---|
| `gancho` | `hook` |
| `etiqueta` | `label` |
| `tarjeta` | `card` |
| `contador` | `counter` |
| `precio` | `price` |

### Keys of `config.texts.styles.<name>`

| Spanish | English |
|---|---|
| `tam` | `size` |
| `fuente` | `font` |
| `fondo` | `background` |
| `mayusculas` | `uppercase` |
| `max_ancho` | `max_width` |
| `radio` | `radius` |
| `contorno` | `outline` |
| `animacion` | `animation` |
| `velocidad` | `speed` |
| `desc_fuente` | `desc_font` |
| `desc_tam` | `desc_size` |

Values of `config.texts.styles.<name>.animation`: same as `config.subtitles.animation`.

### Keys of `config.export`

| Spanish | English |
|---|---|
| `portada` | `cover` |
| `portada_seg` | `cover_at` |

### Keys of `config.polaroid`

| Spanish | English |
|---|---|
| `ancho` | `width` |
| `centro_y` | `center_y` |
| `fuente` | `font` |
| `caida` | `drop_time` |
| `destello` | `flash` |

### Keys of `config.collage`

| Spanish | English |
|---|---|
| `columnas` | `columns` |

### Keys of `config.graphics`

| Spanish | English |
|---|---|
| `paquete` | `pack` |
| `tema` | `theme` |
| `fondo` | `backdrop` |

`backdrop` here takes the same values as in a graphic (`tomas` = `footage`, `ninguno` = `none`).

The keys inside `theme` (colors, fonts, strokes…) are English only: see [GRAPHICS.md](GRAPHICS.md). The values of
`decor.style` are also read in Spanish: `solido` = `solid`, `plano` = `flat`.

### Keys of `config.decider` (local models for what the rules are unsure of)

| Spanish | English |
|---|---|
| `activado` | `enabled` |
| `umbral` | `threshold` |
| `modelo_nli` | `nli_model` |
| `modelo_llm` | `llm_model` |
| `llm` | `llm` |
| `llm_min` | `llm_min` |
| `espera_max` | `timeout` |
| `dispositivo` | `device` |
| `arrancar_llm` | `llm_start` |

### Keys of `config.review` (the engine's own review in `sve make` / `sve hacer`)

| Spanish | English |
|---|---|
| `vueltas` | `rounds` |
| `lectura_cps` | `read_cps` |
| `grafico_max` | `graphic_max` |
| `holgura_camara` | `camera_slack` |
| `escalera` | `ladder` |
| `intentos_toma` | `clip_tries` |
| `parecido_toma` | `clip_match` |
| `caras` | `faces` |
| `guardar_intentos` | `keep_attempts` |

### Keys of `config.broll` (third-party footage fetched by `sve broll` / `sve tomas`)

| Spanish | English |
|---|---|
| `fuentes` | `sources` |
| `candidatos` | `candidates` |
| `limite_busqueda` | `search_limit` |
| `segundos_max` | `max_seconds` |
| `proporcion_max` | `max_share` |
| `credito` | `credit` |
| `segundos_credito` | `credit_seconds` |
| `alto_min` | `min_height` |
| `megas_max` | `max_megabytes` |
| `licencias` | `licenses` |
| `encuadre` | `framing` |
| `minutos_vista_previa` | `preview_minutes` |
| `marcas` | `brands` |
| `texto` | `text` |
| `parecido_min` | `min_match` |
| `tarjeta_reserva` | `fallback_card` |
| `interes_min` | `min_interest` |
| `miniaturas` | `thumbnails` |
| `vivas` | `lively` |
| `aburridas` | `dull` |

`encuadre` takes the values of `config.framing.mode` (`recortar`, `desenfoque`, `auto`).

### Kinds of footage: keys of `config.broll.max_seconds` / `max_share`, values of `config.broll.sources`

| Spanish | English |
|---|---|
| `oficial` | `official` |
| `banco` | `stock` |

The other source names (`pexels`, `pixabay`, `wikimedia`) are the same in both languages.

### Keys of `config.broll.brands` (each brand whose official channel may be used)

| Spanish | English |
|---|---|
| `nombre` | `name` |
| `canal` | `channel_id` |
| `alias` | `aliases` |

### Keys of `config.check`

| Spanish | English |
|---|---|
| `tolerancia_volumen_lu` | `loudness_tolerance_lu` |
| `silencio_db` | `silence_db` |
| `silencio_seg` | `silence_sec` |
| `silencio_compuesto_max_seg` | `composed_silence_max_sec` |
| `salto_corte_lu` | `cut_jump_lu` |
| `sfx_max_vs_mezcla_lu` | `sfx_max_vs_mix_lu` |
| `musica_max_vs_original_lu` | `music_max_vs_original_lu` |
| `musica_min_bajo_voz_lu` | `music_min_under_voice_lu` |
| `tecleo_max_por_seg` | `typing_max_per_sec` |
| `tecleo_max_vs_mezcla_lu` | `typing_max_vs_mix_lu` |
| `aspereza` | `harsh_ratio` |
| `aspereza_ventana` | `harsh_window_ratio` |
| `negro_min_seg` | `black_min_sec` |
| `congelado_min_seg` | `freeze_min_sec` |
| `tolerancia_beat_seg` | `beat_tolerance_sec` |
| `seguro_arriba` | `safe_top` |
| `seguro_abajo` | `safe_bottom` |
| `seguro_derecha` | `safe_right` |
| `columna_botones` | `right_rail` |
| `tolerancia_duracion` | `duration_tolerance` |
| `escuchar_max` | `listen_max` |
| `escuchar_seg` | `listen_sec` |

### Keys of `config.vision` (new section: local CLIP model)

| Spanish | English |
|---|---|
| `activado` | `enabled` |
| `modelo` | `model` |
| `modelo_texto` | `text_model` |
| `dispositivo` | `device` |
| `positivos` | `positive` |
| `negativos` | `negative` |
| `pesos` | `weights` |
| `puntaje_min` | `min_score` |
| `puntaje_extender` | `extend_score` |
| `continuidad` | `continuity` |
| `duracion_min` | `min_duration` |
| `duracion_max` | `max_duration` |
| `mismo_producto` | `same_product` |
| `ventana` | `window` |
| `max_productos` | `max_products` |
| `estrellas` | `stars` |
| `vocabulario` | `vocabulary` |
| `plan_productos` | `product_plan` |
| `busqueda_producto` | `product_search` |
| `tarjetas` | `cards` |
| `contadores` | `counters` |
| `efecto_producto` | `product_effect` |
| `apertura_max` | `opening_max` |
| `sin_empaque` | `unpacked` |
| `empaques` | `packaging` |
| `nombres` | `naming` |
| `fotogramas_nombre` | `name_frames` |
| `candidatos_nombre` | `name_candidates` |

### Values of `config.vision.naming`

| Spanish | English |
|---|---|
| `fotogramas` | `frames` |
| `decididor` | `decider` |

### Keys of `config.vision.weights`

| Spanish | English |
|---|---|
| `indicaciones` | `prompts` |
| `objeto` | `objectness` |
| `novedad` | `novelty` |
| `nitidez` | `sharpness` |

### Keys of `config.photo` (new section: still photos and slideshows)

| Spanish | English |
|---|---|
| `duracion` | `duration` |
| `transicion` | `transition` |
| `cantidad_movimiento` | `motion_amount` |
| `ajustar_a_musica` | `fit_to_music` |
| `duracion_min` | `min_duration` |
| `duracion_max` | `max_duration` |
| `tono_auto` | `auto_tone` |
| `omitir_duplicadas` | `skip_duplicates` |
| `omitir_borrosas` | `skip_blurred` |
| `segundos_duplicadas` | `duplicate_seconds` |
| `diferencia_duplicadas` | `duplicate_difference` |
| `nitidez_min` | `min_sharpness` |
| `parte_borrosa` | `blur_share` |

`config.photo.transition` values use the same table as `config.hook.transition`.

## Project file (`proyecto.yaml` → `project.yaml`)

### Keys of `project`

| Spanish | English |
|---|---|
| `nombre` | `name` |
| `receta` | `recipe` |
| `fuentes` | `sources` |
| `ajustes` | `settings` |

### Values of `project.recipe`

| Spanish | English |
|---|---|
| `resena` | `review` |
| `antes_despues` | `before_after` |

### Keys of `project.sources`

| Spanish | English |
|---|---|
| `ruta` | `path` |

`project.settings` uses the same table as `config`.

## Plan (`plan.json`)

### Keys of `plan`

| Spanish | English |
|---|---|
| `nota` | `note` |
| `tomas` | `shots` |
| `textos` | `texts` |
| `candidatos_extra` | `extra_candidates` |
| `guion` | `script` |
| `frases` | `sentences` |
| `tomas_encima` | `cutaways` |

### Keys of `plan.shots`

| Spanish | English |
|---|---|
| `fuente` | `source` |
| `ini` | `start` |
| `fin` | `end` |
| `velocidad` | `speed` |
| `rol` | `role` |
| `transicion` | `transition` |
| `efectos` | `effects` |
| `golpes` | `beats` |
| `continua` | `continuous` |
| `buscar` | `search` |
| `_buscado` | `_searched` |
| `tipo` | `type` |
| `de_toma` | `from_shot` |
| `de_tomas` | `from_shots` |
| `fondo_de` | `background_from` |
| `texto` | `text` |
| `giro` | `tilt` |
| `columnas` | `columns` |
| `enfoque_x` | `focus_x` |
| `enfoque_y` | `focus_y` |
| `volumen_db` | `volume_db` |
| `silenciar` | `mute` |
| `congelar` | `freeze` |
| `nota` | `note` |
| `puntaje` | `score` |
| `pico` | `peak` |
| `voz` | `voice` |
| `grupo` | `group` |
| `_golpes` | `_beats` |
| `duracion` | `duration` |
| `movimiento` | `motion` |
| `transicion_en` | `transition_at` |
| `cantidad_movimiento` | `motion_amount` |
| `tono_auto` | `auto_tone` |
| `omitir_duplicadas` | `skip_duplicates` |
| `omitir_borrosas` | `skip_blurred` |
| `segundos_duplicadas` | `duplicate_seconds` |
| `diferencia_duplicadas` | `duplicate_difference` |
| `nitidez_min` | `min_sharpness` |
| `parte_borrosa` | `blur_share` |

Keys of a graphic shot (`type: graphic`, also accepted in a graphic cue; see [GRAPHICS.md](GRAPHICS.md)):

| Spanish | English |
|---|---|
| `plantilla` | `template` |
| `titulo` | `title` |
| `datos` | `data` |
| `unidad` | `unit` |
| `prefijo` | `prefix` |
| `resaltar` | `highlight` |
| `maximo` | `max` |
| `valor` | `value` |
| `etiqueta` | `label` |
| `icono` | `icon` |
| `debajo` | `sub` |
| `desde` | `from` |
| `contar` | `count` |
| `nombre` | `name` |
| `imagen` | `image` |
| `caracteristicas` | `specs` |
| `precio` | `price` |
| `antetitulo` | `kicker` |
| `medio` | `outlet` |
| `fecha` | `date` |
| `elementos` | `items` |
| `marcas` | `marks` |
| `nodos` | `nodes` |
| `iconos` | `icons` |
| `flechas` | `edges` |
| `subtitulo` | `caption` |
| `tiempos` | `times` |
| `enlazar` | `link` |
| `accion` | `action` |
| `sujeto` | `subject` |
| `destino` | `target` |
| `datos2` | `data2` |
| `minimo` | `min` |
| `izquierda` | `left` |
| `derecha` | `right` |
| `filas` | `rows` |
| `lineas` | `lines` |
| `salida` | `output` |
| `resultado` | `result` |
| `cambia_a` | `becomes` |
| `cambia_en` | `becomes_at` |
| `lenguaje` | `lang` |
| `indicador` | `prompt` |
| `aumento` | `zoom` |
| `marco` | `frame` |
| `direccion` | `url` |
| `disposicion` | `layout` |
| `camara` | `camera` |
| `cantidad_camara` | `camera_amount` |
| `dispositivo` | `device` |
| `inicio_clip` | `clip_start` |
| `imagen2` | `image2` |
| `dispositivo2` | `device2` |
| `inicio_clip2` | `clip_start2` |
| `área` | `area` |
| `area_en` | `area_at` |
| `toques` | `taps` |
| `centro` | `hub` |
| `icono_centro` | `hub_icon` |
| `aspecto` | `look` |
| `segundo` | `at` |
| `fuente` | `source` |
| `hasta` | `to` |
| `paso` | `step` |
| `fondo` | `backdrop` |
| `consulta_fondo` | `backdrop_query` |
| `lugares` | `places` |
| `paradas` | `via` |
| `ruta` | `route` |
| `distancia` | `distance` |

Values of `backdrop` (any other text is a file):

| Spanish | English |
|---|---|
| `tomas` | `footage` |
| `metraje` | `footage` |
| `ninguno` | `none` |
| `ninguna` | `none` |

Keys of `backdrop` written as a group:

| Spanish | English |
|---|---|
| `archivo` | `footage` |
| `consulta` | `broll` |
| `desde` | `start` |
| `enfoque_x` | `focus_x` |
| `enfoque_y` | `focus_y` |

Values of `camera` (any full-frame graphic), with or without accents and capitals (`Órbita`):

| Spanish | English |
|---|---|
| `acercar` | `push` |
| `alejar` | `pull` |
| `paneo` | `pan` |
| `inclinar` | `tilt` |
| `orbita` | `orbit` |
| `revelar` | `reveal` |
| `ninguna` / `ninguno` | `none` |

Values of `layout` (diagram):

| Spanish | English |
|---|---|
| `cadena` | `chain` |
| `flujo` | `flow` |

Values of `frame` (screen):

| Spanish | English |
|---|---|
| `navegador` | `browser` |
| `celular` | `phone` |
| `ventana` | `window` |
| `ninguno` | `none` |

Values of `result` (code):

| Spanish | English |
|---|---|
| `bien` | `ok` |
| `mal` | `error` |
| `fallo` | `error` |
| `ninguno` | `none` |

Values of `device` and `device2` (device):

| Spanish | English |
|---|---|
| `celular` | `phone` |
| `telefono` | `phone` |
| `tableta` | `tablet` |
| `portatil` | `laptop` |
| `computadora` | `laptop` |

Values of `look` (pile):

| Spanish | English |
|---|---|
| `recibo` | `receipt` |
| `tarjeta` | `card` |

The names of templates and of the keys above are found with accents and capitals too (`Título`, `Cámara`).

### Values of `plan.shots.type`

| Spanish | English |
|---|---|
| `grafico` | `graphic` |

### Values of `plan.shots.template`

| Spanish | English |
|---|---|
| `barras` | `bars` |
| `cifra` | `number` |
| `ficha` | `product_card` |
| `cartel` | `title` |
| `titular` | `headline` |
| `lista` | `list` |
| `rotulo` | `lower_third` |
| `apuntes` | `callouts` |
| `vinetas` | `bullets` |
| `marco_ventana` | `pip_frame` |
| `escena` | `scene` |
| `diagrama` | `diagram` |
| `lineas` | `line_chart` |
| `frente_a_frente` | `versus` |
| `codigo` | `code` |
| `pantalla` | `screen` |
| `dispositivo` | `device` |
| `sellos` | `stamps` |
| `contador` | `flip_counter` |
| `opciones` | `options` |
| `monton` | `pile` |
| `transformar` | `morph` |
| `trazo` | `sketch` |
| `mapa` | `map` |
| `titulo_cinetico` | `kinetic_title` |

### Values of `plan.shots.role`

| Spanish | English |
|---|---|
| `gancho` | `hook` |
| `historia` | `story` |
| `revelacion` | `reveal` |
| `cierre` | `outro` |
| `apertura` | `opening` |
| `producto` | `product` |
| `estrella` | `star` |

Values of `plan.shots.transition`: same as `config.hook.transition`.

Removed (dropped on load) in `plan.shots`: `_apariciones`

### Keys of `plan.shots.effects`

| Spanish | English |
|---|---|
| `tipo` | `type` |
| `escala` | `scale` |
| `cantidad` | `amount` |
| `amplitud` | `amplitude` |
| `seg` | `seconds` |

### Values of `plan.shots.effects.type`

| Spanish | English |
|---|---|
| `zoom_golpe` | `zoom_punch` |
| `empuje` | `push_in` |
| `alejar` | `pull_out` |
| `sacudida` | `shake` |
| `congelar` | `freeze` |
| `pulso_ritmo` | `beat_pulse` |

### Keys of `plan.shots.search`

| Spanish | English |
|---|---|
| `en` | `range` |
| `criterio` | `criterion` |
| `texto` | `text` |

`plan.shots.search.range` may also be written `in` (e.g. `{"text": "phone case", "in": [40, 60]}`);
without a range the whole source is searched. A `text` search needs the vision model (`vision`).

### Values of `plan.shots.search.criterion`

| Spanish | English |
|---|---|
| `producto` | `product` |
| `accion` | `action` |

`plan.shots._searched` uses the same table as `plan.shots.search`.

`plan.shots.color` uses the same table as `config.color`.

### Keys of `plan.cutaways` and of the cues of a script (`script.md` / `guion.md`)

A cutaway or a cue also takes every graphic key of `plan.shots` (`plantilla`, `titulo`, `datos`…) and
`texto`, `movimiento`, `cantidad_movimiento`, `enfoque_x`, `enfoque_y`, `ini`, `fin`, `nota`, `tipo`.

| Spanish | English |
|---|---|
| `en_frase` | `at_sentence` |
| `hasta_frase` | `until_sentence` |
| `segundos` | `seconds` |
| `archivo` | `file` |
| `consulta` | `query` |
| `ventana` | `pip` |
| `marca` | `brand` |
| `origen` | `source` |
| `encuadre` | `framing` |
| `inicio_clip` | `clip_start` |
| `velocidad` | `speed` |
| `desde_palabra` | `from_word` |
| `encaje` | `fit` |
| `dicho` | `said` |
| `consulta_local` | `query_local` |
| `idioma_consulta` | `query_lang` |
| `reserva` | `fallback` |
| `transicion` | `transition` |
| `transicion_salida` | `transition_out` |
| `transicion_en` | `transition_at` |

`transicion` and `transicion_salida` take the values of `config.hook.transition`.
`origen` takes a source name (`oficial` → `official`; `pexels`, `pixabay`, `wikimedia` as they are) and
`encuadre` the values of `config.framing.mode`.

### Values of `plan.cutaways.type` and names of the script cues that are not graphics

| Spanish | English |
|---|---|
| `camara` | `camera` |
| `foto` | `photo` |
| `toma` | `broll` |

The marks of a short, `[corto nombre]` … `[/corto]` (also `[corto nombre="…"]`), are `[short name]` … `[/short]`
(read by the script parser itself, domain/script.py).

### Keys of `plan.texts`

| Spanish | English |
|---|---|
| `tam` | `size` |
| `fuente` | `font` |
| `fondo` | `background` |
| `mayusculas` | `uppercase` |
| `max_ancho` | `max_width` |
| `radio` | `radius` |
| `contorno` | `outline` |
| `animacion` | `animation` |
| `velocidad` | `speed` |
| `desc_fuente` | `desc_font` |
| `desc_tam` | `desc_size` |
| `texto` | `text` |
| `descripcion` | `description` |
| `ini` | `start` |
| `fin` | `end` |
| `toma` | `shot` |
| `hasta_toma` | `until_shot` |
| `estilo` | `style` |
| `sonido` | `sound` |

### Values of `plan.texts.style`

| Spanish | English |
|---|---|
| `gancho` | `hook` |
| `etiqueta` | `label` |
| `tarjeta` | `card` |
| `contador` | `counter` |
| `precio` | `price` |

Values of `plan.texts.animation`: same as `config.subtitles.animation`.

### Values of `plan.texts.sfx`

| Spanish | English |
|---|---|
| `tecla` | `keystroke` |
| `obturador` | `shutter` |

`plan.extra_candidates` uses the same table as `plan.shots`.

## Analysis cache

### Keys of `media`

| Spanish | English |
|---|---|
| `ruta` | `path` |
| `duracion` | `duration` |
| `audio` | `has_audio` |
| `audio_canales` | `audio_channels` |
| `audio_indice` | `audio_index` |
| `ancho` | `width` |
| `alto` | `height` |
| `rotacion` | `rotation` |

### Keys of `analysis`

| Spanish | English |
|---|---|
| `duracion` | `duration` |
| `muestras` | `samples` |
| `escenas` | `scenes` |
| `palabras` | `words` |
| `voz` | `voice` |

### Keys of `analysis.samples`

| Spanish | English |
|---|---|
| `luz` | `brightness` |
| `nitidez` | `sharpness` |
| `movimiento` | `motion` |

### Keys of `analysis.audio`

| Spanish | English |
|---|---|
| `paso` | `step` |
| `picos` | `peaks` |
| `db_medio` | `median_db` |

### Keys of `analysis.words`

| Spanish | English |
|---|---|
| `p` | `word` |
| `ini` | `start` |
| `fin` | `end` |

### Keys of `analysis.voice`

| Spanish | English |
|---|---|
| `tramos` | `segments` |
| `proporcion` | `ratio` |

### Keys of `music_analysis`

| Spanish | English |
|---|---|
| `duracion` | `duration` |
| `intervalo` | `interval` |
| `golpes` | `beats` |

## Rendered summary (`resumen.json` → `summary.json`)

### Keys of `summary`

| Spanish | English |
|---|---|
| `duracion_seg` | `duration_sec` |
| `tomas` | `shots` |
| `resolucion` | `resolution` |
| `musica` | `music` |
| `subtitulos_auto` | `auto_subtitles` |
| `textos` | `texts` |
| `efectos_sonido` | `sound_effects` |
| `tiempo_render_seg` | `render_time_sec` |
| `tomas_detalle` | `shot_details` |

### Keys of `summary.music`

| Spanish | English |
|---|---|
| `archivo` | `file` |
| `desde_seg` | `start_sec` |

### Keys of `summary.audio`

| Spanish | English |
|---|---|
| `antes_lufs` | `before_lufs` |
| `despues_lufs` | `after_lufs` |
| `pico_dbtp` | `true_peak_dbtp` |

### Keys of `summary.shot_details`

| Spanish | English |
|---|---|
| `tipo` | `type` |
| `fuente` | `source` |
| `de` | `from` |
| `a` | `to` |
| `en_video` | `in_video` |
| `corte_seg` | `cut_sec` |
| `rol` | `role` |
| `transicion` | `transition` |

Values of `summary.shot_details.role`: same as `plan.shots.role`.

Values of `summary.shot_details.transition`: same as `config.hook.transition`.

## Removed or changed configuration keys

| Key | What happened |
|---|---|
| `salida.perfiles` | removed: the profile is chosen with `--profile` |
| `duracion.minimo` | removed: nothing read it |
| `cierre.bucle`, `cierre.fundido_audio` | removed: nothing read them |
| `transiciones.sonido` | removed: duplicate of `sfx.whoosh_on_transitions` |
| `exportar.portada` → `export.cover` | now implemented: `false` skips the cover image |
| `transcripcion.idioma` → `transcription.language` | `null` (default) follows the new top-level `language` |
| (new) `language` | `es` (default) or `en`: Whisper language, version folder/file names, default keywords |
| (new) `framing.focus_y` | vertical crop position, inherited by shots like `focus_x` |
| (new) `music.bpm`, `music.tempo_factor` | force the tempo / multiply the detected one (0.5, 2) |
| (new) `check` | thresholds of `sve check` (Spanish command alias `verificar`) |
| (new) `vision` | local CLIP model: `sve products`, `search.text`, one shot per product in unboxing plans |

## Version folders

| | `language: es` | `language: en` |
|---|---|---|
| main | `v3` | `v3` |
| draft | `v3Borrador` | `v3Draft` |
| no music | `v3SinMusica` | `v3NoMusic` |
| profile | `v3Youtube`, `v3Cuadrado` | `v3Youtube`, `v3Square` |
| files | `name_borrador_sin_musica.mp4`, `name_portada.jpg` | `name_draft_no_music.mp4`, `name_cover.jpg` |
| failed render | `v3_fallida` | `v3_failed` |
| `sve check` snippets | `v3/escuchar/` | `v3/listen/` |

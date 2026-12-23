"""What `sve broll` prints, in the project's language (progress messages stay in English, as everywhere).

The use cases and the sources write their notes in English (that is what a program reads in the
result); `translate` turns a finished note into the other language by matching it against the
templates below. A note nobody translated is shown as it is: better in English than lost.
"""
from __future__ import annotations

import re

# English template → the same in Spanish. {why} is itself a note (translated too); the other fields are data.
# The first template that matches wins: the general ones ("{where}: {why}") go last.
ES = {
    # ── sve broll <project>: the summary
    'The plan has no broll cutaways (a [broll query="…"] cue in the script adds one).':
        'El plan no tiene tomas externas (una marca [toma consulta="…"] en el guion agrega una).',
    "B-roll: {n} cues · {fetched} fetched · {kept} already had a clip · {missing} without a clip":
        "Tomas externas: {n} marcas · {fetched} descargadas · {kept} ya tenían toma · {missing} sin toma",
    "B-roll (dry run, nothing downloaded): {n} cues · {kept} already have a clip":
        "Tomas externas (simulación, no se descargó nada): {n} marcas · {kept} ya tienen toma",
    "{cue}: keeps {file}": "{cue}: conserva {file}",
    "{cue}: would look at": "{cue}: miraría",
    "{cue}: no clip found": "{cue}: no se encontró toma",
    "{cue}: ⚠ no clip": "{cue}: ⚠ sin toma",
    "match {score}": "parecido {score}",
    "unknown author": "autor desconocido",
    "size unknown": "tamaño desconocido",
    "Record: {file} · next: sve render <project> --draft": "Registro: {file} · sigue: sve render <proyecto> --draft",
    # ── its notes
    'no query to search with (query="…"), and its file is missing':
        'no hay qué buscar (consulta="…") y falta su archivo',
    "brand '{brand}' is not in the list of official channels (broll.brands)":
        "la marca '{brand}' no está en la lista de canales oficiales (broll.brands)",
    "{name}: unknown source ({known})": "{name}: fuente desconocida ({known})",
    "{name}: nothing usable among {n} results ({why})": "{name}: nada que sirva entre {n} resultados ({why})",
    "{name}: nothing usable among {n} results": "{name}: nada que sirva entre {n} resultados",
    "on screen {had} s → held to {held} s ({key})": "en pantalla {had} s → limitada a {held} s ({key})",
    "no source could be tried (broll.sources)": "no se pudo probar ninguna fuente (broll.sources)",
    "no clip passed: an illustrated card instead ({template} “{shown}”)":
        "ninguna toma pasó: en su lugar, un gráfico ilustrado ({template} “{shown}”)",
    "no clip passed: removed (the presenter stays on camera)":
        "ninguna toma pasó: se quitó (el presentador sigue en cámara)",
    "{name}: {off} of {n} left out by their still (off the subject or dull)":
        "{name}: {off} de {n} descartadas por su foto (fuera de tema o aburridas)",
    "{clip}: does not look like the query (match {score}, below broll.min_match {least}); not used":
        "{clip}: no se parece a lo buscado (parecido {score}, menos que broll.min_match {least}); no se usa",
    "{clip}: looks dull (interest {score}, below broll.min_interest {least}); not used":
        "{clip}: se ve aburrida (interés {score}, menos que broll.min_interest {least}); no se usa",
    "{clip}: shows printed text (titles, captions) in {share} of its best piece; not used (broll.text)":
        "{clip}: muestra texto impreso (títulos, letreros) en el {share} de su mejor parte; no se usa (broll.text)",
    "{clip}: its piece shows printed text in {share} of its frames (checked in full quality); not used (broll.text)":
        "{clip}: su parte muestra texto impreso en el {share} de sus cuadros (revisado en calidad completa); "
        "no se usa (broll.text)",
    "{clip}: passed only just, and the language model says its frame does not show it well; not used":
        "{clip}: pasó por poco y el modelo de lenguaje dice que su cuadro no lo muestra bien; no se usa",
    # ── why a candidate cannot be used (domain/footage.py: rejection)
    "no file to download": "no hay archivo que descargar",
    "its address is not a web one (http, https)": "su dirección no es de la web (http, https)",
    "not from a listed official channel": "no es de un canal oficial de la lista",
    "longer than {n} min": "dura más de {n} min",
    "license {license} is not accepted (broll.licenses)": "la licencia {license} no se acepta (broll.licenses)",
    "license not accepted: unknown": "licencia no aceptada: desconocida",
    "license not accepted: {license}": "licencia no aceptada: {license}",
    "too small ({size})": "muy pequeña ({size})",
    "{cue}: not looked for": "{cue}: no se busca",
    "the graphic {template} has no place that footage can take: it would not be seen":
        "el gráfico {template} no tiene un lugar que la toma pueda ocupar: no se vería",
    # ── why a source could not answer (adapters/footage)
    "{key} is not set (free key: {url})": "falta {key} (clave gratis: {url})",
    "the API key was not accepted": "no se aceptó la clave de la API",
    "access refused (check the API key)": "acceso negado (revisa la clave de la API)",
    "too many requests for now (rate limit); try again later": "demasiadas consultas por ahora; intenta más tarde",
    "the server answered {code}": "el servidor respondió {code}",
    "no connection ({reason})": "sin conexión ({reason})",
    "the request could not be sent (does the API key have a line break or a space in it?)":
        "no se pudo enviar la consulta (¿la clave de la API tiene un salto de línea o un espacio?)",
    "the connection was cut before the answer was complete": "se cortó la conexión antes de terminar la respuesta",
    "the server's answer was not JSON": "la respuesta del servidor no era JSON",
    "the download took longer than {n} s": "la descarga tardó más de {n} s",
    "the file is larger than {n} MB (broll.max_megabytes)": "el archivo pesa más de {n} MB (broll.max_megabytes)",
    "the download was empty": "la descarga llegó vacía",
    "the download failed ({reason})": "falló la descarga ({reason})",
    "yt-dlp took too long": "yt-dlp tardó demasiado",
    "yt-dlp's answer was not JSON": "la respuesta de yt-dlp no era JSON",
    "an official clip without its channel id is never downloaded":
        "una toma oficial sin el id de su canal nunca se descarga",
    "nothing was downloaded (the video is not from the listed channel, or it is unavailable)":
        "no se descargó nada (el video no es del canal de la lista, o no está disponible)",
    # ── sve broll <project> --clean
    "B-roll: every clip in footage/ is used; no search cache to clean.":
        "Tomas externas: todas las de footage/ se usan; no hay caché de búsquedas que limpiar.",
    "B-roll deleted: {clips} clips, {cache} cache files · {size}":
        "Tomas externas borradas: {clips} tomas, {cache} archivos de caché · {size}",
    "B-roll not used by the project: {clips} clips, {cache} cache files · {size}":
        "Tomas externas que el proyecto no usa: {clips} tomas, {cache} archivos de caché · {size}",
    "(file already gone: only its record)": "(el archivo ya no está: solo su registro)",
    "… {n} more": "… {n} más",
    "(search answers, cached a day)": "(respuestas de búsqueda, se guardan un día)",
    "Nothing was deleted. To delete them: sve broll <project> --clean --yes":
        "No se borró nada. Para borrarlas: sve broll <proyecto> --clean --yes",
    "Kept: {n} clips marked unused that the project still names ({files})":
        "Se conservan: {n} tomas marcadas sin usar que el proyecto todavía nombra ({files})",
    "Never touched: {file} — {why}": "No se toca: {file} — {why}",
    "its record says it is used, though nothing in the project names it (sve broll <project> brings the record up to date)":
        "su registro dice que se usa, aunque nada del proyecto la nombra (sve broll <proyecto> actualiza el registro)",
    "its record points outside footage/": "su registro apunta fuera de footage/",
    "it is a link, or it is inside one": "es un enlace, o está dentro de uno",
    "another record of the same file does not say it is unused":
        "otro registro del mismo archivo no dice que esté sin usar",
    "it cannot be reached now (is it on a disk that is not connected?)":
        "no se puede llegar a él ahora (¿está en un disco que no está conectado?)",
    "the rendered version {version} shows it: without it that version could not be rendered again":
        "la versión ya hecha {version} la muestra: sin ella no se podría volver a hacer esa versión",
    "its record has no hash, so there is no telling it is still the clip that was downloaded (delete it by hand)":
        "su registro no tiene la suma del archivo, así que no se sabe si sigue siendo la toma descargada (bórrala a mano)",
    "it is not the file that was downloaded: it was changed or replaced":
        "no es el archivo que se descargó: alguien lo cambió o lo reemplazó",
    "it cannot be read ({reason})": "no se puede leer ({reason})",
    "no file can have that name (fix its record)": "ningún archivo puede llamarse así (arregla su registro)",
    "⚠ Not deleted: {file} — {why}": "⚠ No se borró: {file} — {why}",
    "it could not be written ({why}); the records of the deleted clips are still in it":
        "no se pudo escribir ({why}); los registros de las tomas borradas siguen ahí",
    "Other projects are not looked at: one that names these clips by their path would miss them":
        "No se miran otros proyectos: si uno nombra estas tomas por su ruta, le harían falta",
    "Nothing is cleaned: {why}": "No se limpia nada: {why}",
    "there is no plan.json, so there is no telling which clips are used (sve plan <project> makes one)":
        "no hay plan.json, así que no se sabe qué tomas se usan (sve plan <proyecto> lo crea)",
    "{file} cannot be read, so there is no telling which clips it uses (fix it first)":
        "{file} no se puede leer, así que no se sabe qué tomas usa (arréglalo primero)",
    "{file}, the record of where the clips come from, cannot be read (fix its JSON first)":
        "{file}, el registro de dónde vienen las tomas, no se puede leer (arregla su JSON primero)",
    # ── sve broll --query
    "“{query}”: {n} clips found": "“{query}”: {n} tomas encontradas",
    "Sheet: {file}": "Hoja: {file}",
    "To download: sve broll --out {folder} --pick {ids}": "Para descargar: sve broll --out {folder} --pick {ids}",
    "Downloaded: {n} clips → {folder}": "Descargadas: {n} tomas → {folder}",
    "{ref}: {file} — {author}, {license}": "{ref}: {file} — {author}, {license}",
    "{ref}: already there ({file})": "{ref}: ya estaba ({file})",
    "{ref}: ⚠ not downloaded: {why}": "{ref}: ⚠ no se descargó: {why}",
    "its subject is wider than the frame: shown whole over a blurred copy":
        "el sujeto es más ancho que el cuadro: se ve entero sobre una copia desenfocada",
    "it comes without a license or its page: a clip that cannot be recorded is never downloaded":
        "viene sin licencia o sin su página: una toma que no se puede registrar nunca se descarga",
    "Record: {record} · for the video's description: {credits}":
        "Registro: {record} · para la descripción del video: {credits}",
    # ── general
    "{where}: {why}": "{where}: {why}",
}
TABLES = {"es": ES}
NESTED = "why"
_FIELD = re.compile(r"\{(\w+)\}")


def _pattern(template: str) -> re.Pattern:
    out, end = "", 0
    for m in _FIELD.finditer(template):
        out += re.escape(template[end:m.start()]) + f"(?P<{m.group(1)}>.+?)"
        end = m.end()
    return re.compile(out + re.escape(template[end:]), re.S)


_PATTERNS = {lang: [(_pattern(en), other) for en, other in table.items()] for lang, table in TABLES.items()}


def _fill(template: str, values: dict) -> str:
    return _FIELD.sub(lambda m: str(values[m.group(1)]), template)


def say(template: str, language: str = "en", **values) -> str:
    """A line of the table in the project's language (English for a language without a table)."""
    return _fill(TABLES.get(language, {}).get(template, template), values)


def translate(note: str, language: str = "en") -> str:
    """A finished English note in the project's language; as it is when no template matches."""
    for pattern, other in _PATTERNS.get(language, ()):
        m = pattern.fullmatch(note)
        if m:
            values = m.groupdict()
            if NESTED in values:
                values[NESTED] = translate(values[NESTED], language)
            return _fill(other, values)
    return note

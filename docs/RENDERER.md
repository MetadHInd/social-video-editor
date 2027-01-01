# Scenes drawn in Chrome

Most graphics are drawn by Skia, in Python. Some animations (code that turns into other code, shapes that become other shapes, text laid
out like a web page) are easier to write for [Revideo](https://github.com/midrender/revideo), and the engine carries a trimmed copy of it
in `renderer/`. The template `morph` uses it. A video without such scenes needs none of what follows, and without Chrome the template is drawn in another way.

## What it needs

Google Chrome, Chromium or Microsoft Edge (`sve doctor` says whether there is one; `$SVE_CHROME` points to another). Not Node: the scenes
go with the engine already built, in `src/social_video_editor/data/renderer/page.js` (about 170 KB).

## How a scene is drawn

`adapters/revideo/bridge.py` serves the page on this computer only (`127.0.0.1`, a port of its own, a key per scene that works once), opens Chrome without
a window and with an empty profile, and takes the frames one by one:

```python
from social_video_editor.adapters.revideo.bridge import Job, draw

for rgb in draw(Job("code", 1080, 1920, 30, range(90), data={"steps": ["a = 1", "a = 2"]}, background="#141a24")):
    ...                                                   # raw rgb24, width × height × 3 bytes
```

| Of a `Job` | |
|---|---|
| `scene` | a name of `renderer/src/scenes/index.ts` |
| `width`, `height`, `fps` | of the video |
| `frames` | the numbers of the frames wanted, in order, from 0 on; after the end of the scene, its last frame stays |
| `data` | what the scene shows: each scene says its own |
| `background` | a color |
| `fonts` | family → font file |

The same job gives the same bytes on the same computer. A page that dies while Chrome goes on (it happens when the computer
is short of memory) is known at once: another Chrome is opened, one time, for the frames that are left. A scene that fails, a Chrome that closes and
one that gives no frame in 30 s (60 s for the first) stop the render and say why; nothing is left open or on the disk,
not even when the engine itself is killed (`keeper.py` closes Chrome then). Sound is never part of a scene: the engine lays it.

## Inside a graphic

A template shows a scene with `domain/graphics/films.Film`, on a transparent background, so it keeps the place, the camera and the light of any other
graphic:

```python
self.film = Film("code", 900, 600, self.dur, {"steps": ["a = 1", "a = 2"]})      # in layout()
cv.image(self.film.at(t), x, y, w, h)                                           # in draw()
```

A scene that writes takes the letters of the theme: `fonts={"Mono": self.st.font_file("mono")}` (None where the font is not a file that can be given).

`Stage.films` is "" where there is no Chrome: a template always has another way to be drawn. Its cached clip is made again when the scenes change.

## Writing scenes

With Node 20 or newer, in `renderer/`: `npm ci`, then `npm run check` (types, and whether `page.js` is up to date) and `npm run build` (writes `page.js`,
which is committed). A scene is a generator that receives the view, like in Revideo, in `renderer/src/scenes/`. A package that ends up inside `page.js`
needs its notice in `THIRD_PARTY_NOTICES.md`: the build stops without it. No Remotion code: its license does not allow it.

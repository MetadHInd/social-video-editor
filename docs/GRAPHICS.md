# Animated graphics

Graphics that explain something — a comparison, a figure, a product, a headline, a list, how a thing
works — are **described as data and drawn locally**. No drawing code per video: a graphic is a few
key/value pairs, and the engine lays it out for the frame (vertical or landscape), animates it and
keeps it alive.

Needs the optional extra: `pip install "social-video-editor[graphics]"` (skia-python).
`sve doctor` says whether it is installed.

```bash
sve graphic --proof [--pack NAME] [--video]      # every template on one sheet, vertical and landscape
sve graphic --cue 'bars data="Before:15, 2026:40" unit="%"'   # one graphic, in seconds
sve graphic <project> --shot 2                   # graphic shot 2 of the plan
```

Each preview is a contact sheet of four instants plus the final frame at full size
(`cache/graphics/`, or `--out DIR`). Look at it before rendering the video.

## Writing a graphic

In `plan.json` a graphic is a shot (see [PLAN_FORMAT.md](PLAN_FORMAT.md)):

```json
{"type": "graphic", "template": "bars", "title": "Battery to open an app",
 "data": "Cold start:100, Asleep:20", "unit": "%", "source": "Source: maker", "dur": 3.5}
```

The same thing as a cue (one line): `bars title="Battery to open an app" data="Cold start:100, Asleep:20" unit="%"`.

A graphic can also be a **cutaway**: shown over the main track while a presenter keeps talking, written
as a cue in a script (`[bars data="…"]`) or as an entry of the plan's `cutaways`
(see [Scripts and cutaways](PLAN_FORMAT.md#scripts-and-cutaways-the-explainer-recipe)).

- **Lists** are text split on `;` (or `|`), else on `,` — or a JSON list.
- **Pairs** are `label:value` items of a list (`"A:15, B:40"`; use `;` between pairs when a value has a
  comma) — or a JSON list of `[label, value]`.
- **Numbers** are written plainly (`14900`, `2.5`) and shown for the language (`14.900` / `14,900`).
- `dur` (or `duration`; in Spanish `duracion`) is the seconds on screen (each template has a default). `color` is an ink of the theme, a theme
  color name or `#RRGGBB`. `caption` draws what is being said in the narration box under the graphic.
- `camera` and `camera_amount` choose the camera move of a full-frame graphic ([Camera and depth](#camera-and-depth)).
- Spanish keys and template names are accepted, with or without accents and capitals (`barras`, `datos`, `Título`…): [LEGACY_KEYS.md](LEGACY_KEYS.md).
- A key that the template does not read is reported with the one it looks like (`durr`: did you mean `dur`?): an error in
  `sve graphic --cue`, a warning in a script or a plan, which still render. A pack's template declares keys of its own
  with `keys = ("speed", "route")` in its class.

## Templates

| Template | Shows | Keys (required in **bold**) | Default `dur` |
|---|---|---|---|
| `title` | A section title or hook phrase as thick words that stand on a stage. Its illustration falls on them (beside them in a landscape frame) and the knock runs from word to word; without one the marker does it, and rays of light open behind | **`text`** (`\|` forces line breaks), `kicker` (a hanging sign, never cut), `icon` (default: what the text names, only when it is sure; `none`), `color` | 2.2 |
| `bars` | 1–8 values as solid columns that rise from zero, on one scale, while their numbers count up; the one that is the point is the last to grow and leaves a line at its height to compare the others with. Values below zero hang from it. In a landscape frame the words have a column of their own on the left. With long names or figures the bars lie on their side | **`data`** (pairs, one measure), `unit`, `prefix`, `title`, `source`, `highlight` (label or row number; default the last), `icon` (the thing that is measured; default the illustration of the labels or of the title, `-` = none), `max`, `color`, [`times`](#when-each-item-appears) | 3.5 |
| `number` | One heavy figure that counts while it comes down, lands on its step and makes what is around it jump; the thing it is about (`icon`) rides on it in a vertical frame and stands beside it in a landscape one. A long unit goes under the figure, a value of several words takes up to three rows. In a vertical frame a figure of many digits is said in millions or billions when none of them is lost (`37400000000` → `37.4 billion`) | **`value`** (a number counts up; other text is shown as is), `label` (above it), `unit`, `prefix`, `sub` (under it), `source`, `icon`, `from`, `count=false`, `color`, [`times`](#when-each-item-appears) | 3.0 |
| `product_card` | A product that turns slowly on a lit stand before a curtain; each fact (up to 4, each in an ink of the theme) lights a point of it and comes out on a plate. A long value goes in two rows and the source is never cut | **`name`**, `image` (file; a PNG cut-out looks best), `icon` (an illustration when there is no image; default: by the name, else a parcel), `specs` (pairs), `price`, `source`, `color` | 4.0 |
| `headline` | The front page of a newspaper on a table: a marker pen goes over the key words (without `highlight` it underlines the headline) and its picture is alive. The paper is light and its ink dark on any stage; one to three words are printed very large | **`text`**, `outlet` (the name of the paper, up to two rows; without it the page only says "News", or "Noticias" in Spanish), `date`, `highlight` (words of the text), `icon` (what its picture shows; default: by the text; `none` = no picture), `color` | 4.0 |
| `list` | 1–6 points thrown to their places by a large illustration that jumps for the good ones and shakes for the bad ones; then they light up in turns | **`items`** (list), `title`, `marks` (`n` numbers, `+` checks, `-` crosses, or one per item: `"+,+,-"`), `icon` (who throws them; default: by the title or the points, a warning when all the marks are `-`; `none` = the points alone, wide and in the middle), `color`, [`times`](#when-each-item-appears) | 4.5 |
| `diagram` | 2–8 things on lit plinths on a board seen from above, and the cables between them; the camera follows what travels, step by step, and opens at the end so everything is read at once. A thing with two arrows out to things after it makes it a **flow** (laid out in steps: a branch opens into two; an arrow back to an earlier thing is a loop around the outside); otherwise a chain (a row, or a zigzag in vertical; rows from 6 things on, each one turning back so the path is clear). What a cable says goes beside its own cable and over nothing; what has no such place in a low frame is left out and the engine says so | **`nodes`** (list; `Name:ink` colors one), `edges` (`A>B` or `A>B:label`, in the order they happen; without it a chain joins its things in order, and `-` is no arrows: the things are then read in rows, like a text), `icons` (one per node; `-` = plain box), `title`, `layout` (`chain` / `flow`; default by the edges), [`times`](#when-each-item-appears) | 5.0 |
| `line_chart` | Values over time as ground that rises: the line draws itself with the marker on its tip and builds the ground under it, the highlighted value comes out on a sign, the others stand on the ground. Nothing is drawn where the line has not arrived yet. Years are spaced by their value. Every figure stays beside its own point, in the ink of its line when there are two; where they do not fit they are said in fewer letters (`$1.2M`, only when no digit is lost) or left out, except the first, the last, the highest, the lowest and the highlighted one as far as they fit | **`data`** (pairs: `"2015:12, 2018:30, 2024:75"`; one measure: `2 h` and `35 min` are converted, `3 km` and `2 h` are an error), `data2` (a second line, same labels), `series` (their names), `unit`, `prefix`, `title`, `source`, `highlight` (label or point number; default the last), `min`, `max` (the ends of the axis, which grows if a value is outside them; see [The axis of `line_chart`](#the-axis-of-line_chart)), `color`, [`times`](#when-each-item-appears) | 4.0 |
| `versus` | Two things face to face on their podiums (an illustration when the name is known) and the VS between them; one row at a time, both figures as solid bars that grow from the middle on one scale; with a single row the podiums are the bars. The better side of a row, when there is one, gets the check, and the side that wins more rows is crowned while the VS turns into the score | **`left`**, **`right`**, **`rows`** (`"Battery:20 h\|9 h; Price:900*\|1200"`: `Label:left\|right`; a `*` marks the better value; see "Who wins in `versus`" below), `icons` (two; `-` = none), `title`, `source`, `color`, [`times`](#when-each-item-appears) | 5.0 |
| `code` | A laptop on a desk with a terminal (a prompt before each command, the output printed under them) or an editor (line numbers, the output on a slip that comes out below): the lines are typed one by one with a cursor, colored by token; one line can be marked. Long lines wrap in a vertical frame | **`lines`** (`"npm install; npm run build"`; or `text` with line breaks — `\n` in a cue — when a line has `;`; both keep the indentation), `lang` (empty / `bash` / `zsh`… = terminal; `python`, `js`… = editor), `prompt` (`$` in a terminal), `output` (lines), `highlight` (line number or words of a line), `result` (`ok`, `error`, `none`: the coin at the end; without it there is one only when the output leaves no doubt, see below), `file` (name on the window bar), `title`, `color`, `becomes` and `becomes_at` (an editor whose code turns into another one, see below) | 5.0 |
| `screen` | A screenshot on a real monitor, phone or board that stands on a desk; the marker touches the part that matters and that part comes out as a thick, magnified plate. It takes whole rows or cards, with their switch (the marker presses it), and whole lines of text; running text without a gap comes out at its full width. A point with nothing around it goes to the nearest content | **`image`** (file, relative to the project like a photo), `focus_x`, `focus_y` (0–1; default the middle), `zoom` (1–8; default 2.2), `frame` (`browser`, `phone`, `window`, `none`; default by the picture's shape), `url`, `label` (a note by the ring), `title`, `source`, `color` | 4.5 |
| `device` | A **screen recording** or a screenshot on the screen of a solid phone, tablet or laptop that turns, comes closer and settles; the recording plays while it moves. One area of the screen can rise from it as a slab; finger taps; a second screen beside it ([Screens on a device](#screens-on-a-device)) | **`image`** (a picture or a video, relative to the project), `device` (`phone`, `tablet`, `laptop`; default by its shape), `clip_start` (second of the video it starts at), `area` (`"x, y, width, height"`, 0–1), `area_at` (second), `taps` (`"x, y, second; …"`), `image2`, `device2`, `clip_start2`, `label` (a note: on a strip that hangs from the area that rises), `title`, `kicker`, `source`, `color` | 5.0 |
| `stamps` | A grid of thick cards (illustration and name) that get a tilted **stamp** one after another: a rubber stamp comes down, presses and leaves "MYTH", "TRUE", "APPROVED", a check, a cross or a word of yours ([Stamps, choices and piles](#stamps-choices-and-piles)) | **`items`** (`"Item; Item"`, 1 to 9), **`marks`** (one for all the items, or exactly one per item: `myth`, `true`, `false`, `correct`, `incorrect`, `approved`, `check`, `cross` or any short word; `-` or a blank = no stamp), `icons` (one per item, `-` = none; default by its words), `times` (seconds, one per item), `title`, `kicker`, `source`, `color` | 5.0 |
| `flip_counter` | A number that **turns like a split-flap calendar** until it lands: days that are left, hours, money. It comes in already turning and each leaf waits a little more than the one before; a count down keeps its zeros (07) | **`to`** (what is written with it is shown too: `$1,250`, `80%`), `from` (default 0), `step` (how much each leaf changes; it turns 16 leaves at most and skips the rest evenly), `prefix` (`$`), `unit` (large, on a tag: "days"), `label`, `times` (the second it lands), `icon`, `title`, `kicker`, `source`, `color` | 4.5 |
| `options` | 2 to 8 **choices, one lit when it is said**: two split the whole screen along a diagonal that moves towards the loser; more are thick tiles in a staggered grid, the chosen one comes forward with a check and the others go out | **`items`** (`"Option; Option"`), `highlight` (the chosen one: its label or its number; none = nobody wins), `at` (second it is said), `icons` (one per item, `-` = its letter; default by its words), `title`, `kicker`, `source`, `color` | 4.5 |
| `pile` | Receipts or cards that **fall, turn in the air and stack**, each one leaving the name of the one before in sight; the total counts up as they land | **`items`** (`"Rent:$800; Food:$300"` or only names, 1 to 8), `total` (`yes` or `1` = their sum, counting up; `no` or `0` = none; or a text shown at the end: `$0`, `Too much`), `label` (beside the total; default "Total"), `look` (`receipt`, `card`; default: receipts when there are values), `icons` (one per item, `-` = none), `times` (second each one lands), `title`, `kicker`, `source`, `color` | 5.0 |
| `radar` | A **hub that sends waves** over a tilted floor: the nodes around it light up when a wave reaches them and get a check | **`items`** (`"Node; Node"`, 1 to 8), `hub` (what sends them), `hub_icon` (default by its name; a router without a name), `icons` (one per item, `-` = its letter), `times` (second each one lights up), `title`, `kicker`, `source`, `color` | 5.0 |
| `morph` | A thing on a lit pedestal **turns into another one**: its pieces travel, change shape and take the new colors (each one lights up, changes ink there and cools down: no browns or grays in between), and the plate under it turns over with the new name. What is still to come is three dots until it is said. The change is drawn in Chrome ([RENDERER.md](RENDERER.md)); without it the thing spins like a coin and comes round as the next one, at the same seconds | **`items`** (`"Phone; Camera"`, 2 to 4: each one becomes the next; all need an illustration), `icons` (one per item; default by its words), `times` (second each one is said; the first is there from the start), `title`, `kicker`, `source`, `color` | 5.0 |
| `sketch` | On a sheet of squared paper a pencil **draws a thing line by line** and then, as each one is said, the parts it has, each joined to it; when a drawing is done its colors run in. The parts go under the thing in a vertical frame, at both its sides in a landscape one and in one column beside it in a square or 4:5 one | **`subject`** (the thing; it needs an illustration), **`items`** (its parts, 1 to 6), `icon` (of the thing), `icons` (one per item, `-` = its number), `times` (seconds, one per item), `title`, `kicker`, `source`, `color` | 5.5 |
| `map` | A **relief map**: countries as thick plates over a lit sea, pins that land on them, and a marker that draws the way while the camera goes with it and opens at the end. One place, a list of places, a trip from one to another, the user's own route, or a country that rises ([Maps](#maps)) | One of: **`from`** and **`to`** (`via="Quito; Lima"`: the stops between them, 1 to 6); **`places`** (`"Lima; Cusco"`, 1 to 8); **`route`** (a GeoJSON or GPX file); **`highlight`** (a country or a region). `distance` and `unit` (default: measured, in `km` or `mi`; `no` = none), `zoom` (0.2–8, default 1), `title`, `kicker`, `label` (a line on the plate; one that starts with a figure shows it large), `source`, `times`, `color` | 5.0 |
| `kinetic_title` | Solid **words that spring in one by one**, in rows as wide as the frame, with the size each row allows; the chosen one stands on a thick slab of color. What is still to come is seen as a faint outline | **`text`** (up to 14 words; `\|` starts a row, else the rows are chosen so that the words are large), `highlight` (the word or words on the slab, or a number), `times` (second each word is said), `kicker`, `source`, `color` | 3.0 |
| `lower_third` | A small thick plate **over the video** (transparent background), in the bottom-left corner of the safe zone so it covers little of the picture: who, what, or where a clip comes from. In a landscape frame it ends at 0.74·H, clear of the subtitles (which start at 0.77·H in the explainer recipe) | **`text`**, `kicker`, `color` | 3.0 |
| `callouts` | **Over the video**: 1–6 solid notes that spring up around the presenter, clear of the face, each an illustration on a thick token with its label, a figure on the accent color, or a word underlined by hand | **`items`** (list), `times` (second each one appears; default one every 0.6 s), `icons` (one per item; `-` = label alone; default: by label), `link=true` (up to 4, in a row joined by arrows: a small diagram that builds up), `color` | 4.0 |
| `bullets` | **Over the video**: 1–4 short lines on thick plates that slide in one by one at the presenter's side (all their words are shown: long ones get smaller) | **`items`** (list), `times`, `color` | 4.5 |
| `scene` | An **illustrated scene**: a thing doing what the sentence says, played once and then alive in a loop — an app swiped away (`swipe`), opened (`open`), asleep (`sleep`), a battery that drains or charges (`drain`, `charge`), a packet that travels (`send`), something stored (`store`), frozen (`freeze`), cleaned (`clean`), working hard (`work`), waiting (`wait`), faster or slower (`faster`, `slower`), two things compared on a balance (`compare`), a magnifier that finds (`search`), a cable that plugs in (`connect`), something thrown in the trash (`delete`), pieces downloaded into a device (`download`), one stream shared among many (`share`), a line waiting at a gate (`queue`). The engine's director draws one when no footage is good enough | **`action`**, `subject` (an illustration; default by action), `target` (send / store / connect / delete / download: where it goes; compare: the other thing; share / queue: who receives or waits), `text` (a short poster above), `kicker`, `color` | 3.5 |
| `pip_frame` | **Over the video**: the paper frame of the presenter's window (picture-in-picture). The engine draws it by itself; a pack can replace it | **`rect`** (`"x, y, w, h"` as shares of the frame), `label`, `color` | 3.0 |

### Code that becomes other code
`becomes` is the code the first one turns into, written like `lines` / `text` (an editor only: say the `lang`). The first code is typed;
then the words that stay travel to their new place, what is gone fades and what is new comes in with a light behind it. `output`,
`highlight` and `result` are those of the new code. `becomes_at` is the second of the graphic when it changes (without it, soon after
it is typed); the typing hurries up to be on time. Give it 5 to 8 s. A pack that draws its own `code` and does not know the change
types the new code. In one line, `;` separates lines here too: when the code itself has a `;`, end it with `\n` or give a list.

```json
{"type": "graphic", "template": "code", "lang": "python", "dur": 6,
 "text": "s = 0\nfor item in cart:\n    s = s + item.price", "becomes": "s = sum(item.price for item in cart)", "becomes_at": 3}
```

### What `code` says about a result

A check or a cross is a claim, so without `result` the engine gives one only when the output is unambiguous: `12 passed,
0 failed`, `No errors found` or `sin errores` are good, `Error: disk not found` or `hubo 3 errores` are bad, and `Sat Mar 12`
or a bare `ls` get nothing. Write `result="ok"`, `result="error"` or `result="none"` (`resultado` with `bien`, `error`,
`ninguno` in Spanish) to decide it yourself.

### When each item appears

`bars` (its values), `line_chart` (its points), `list` (its items), `versus` (its rows), `diagram` (the stops of its way: the
thing it leaves from, then where each arrow ends) and `number` (one: its figure) take `times`: the seconds, from the start of
the graphic, at which each one is read, in the order of the data.

```
[bars title="Battery left" data="Before:15, Today:40, Tomorrow:25" times="0.8, 2.4, -"]
```

- An item is read **at** its time: it starts to come in up to 0.35 s before. What is not an item (titles, names, empty
  gauges) is there from the first frame, and the picture settles after the last one.
- `-` leaves an item to the graphic, which puts it in order between its neighbours; so do missing times at the end. Times
  never go back and none is later than 0.6 s before the end. More times than items is an error.
- The sounds of the items go with them. Without `times` every graphic keeps its own pace.
- In a video with a script the engine writes them itself, from the voice ([PLAN_FORMAT.md](PLAN_FORMAT.md#graphics-that-follow-the-voice)).

### Solid or flat

The data graphics (`diagram`, `versus`, `line_chart`, `bars` and `number`) are drawn **solid**: things with volume, light and shadow in a place that fills the
frame. The fronts whose sizes are compared always face the camera, from the same zero and on the same scale, so depth
never changes a comparison. `theme: {decor: {style: flat}}` (or `plano`) brings back the drawings without a place, on the
theme's stage; the engine also uses them by itself for what would not be read in the solid one. The same key works for the
graphics that show an object in a room (`code`, `screen`, `list`, `product_card`, `headline`, `title`) and for the ones over the
video (`callouts`, `bullets`, `lower_third`). The other templates do not change with it.

The five data graphics share the title of the templates over a place (large, with its outline and a shadow of the accent), and nothing that is
read in them is smaller than 34 px in a frame 1080 wide (28 px in a landscape one).

### The axis of `line_chart`

Zero is always in the scale unless you write `min`. With a `min` above zero the ground starts at `min`, not at zero, so the
differences look larger than they are: use it when the change is the point (a temperature, a price that hardly moves) and not
to compare sizes, for which there is `bars`, which always starts at zero.

### Who wins in `versus`

A check is a claim, so the engine gives one only when it is true for sure:

- a `*` after a value always decides (`Price:900*|1200`, `Camera:Good|Great*`);
- without a star, both figures must measure the same: equal units, or units it can convert (`35 min` and `2 hours`,
  `900 g` and `1.2 kg`). `$120` against `45 kg`, `$` against `€`, or one figure without its unit are not compared;
- and the label must say which way is better, in English or Spanish: **more** for battery, speed, memory, storage,
  resolution, performance, score, warranty…; **less** for price, cost, weight, waiting and charging time, latency, heat,
  noise, consumption, errors… Any other label (`Hours`, `Size`, `Max weight`) has no winner: use a `*`.

A row without a winner shows its two figures with no check, and with bars only when they can be compared. The crown and
the score come at the end only when one side wins more rows and most of the rows have a winner.

### Screens on a device

```
[device image="footage/app.mp4" clip_start=2 title="Every expense in one place" taps="0.82, 0.93, 1.5"]
[device image="orders.png" device=laptop area="0.34, 0.12, 0.32, 0.22" area_at=1.4 label="318 orders this week"]
[device image="before.mp4" image2="after.mp4" title="Before and after"]
```

- `image` may be a video (`.mp4 .mov .m4v .mkv .webm .avi .gif …`): it plays at its own speed from `clip_start`, each output
  frame showing the frame of the recording that belongs to that second, also when its frame rate varies or the phone was
  held sideways or its pixels are not square. When it ends its last frame stays. It is silent, and it is read as it goes: a long one takes no more memory.
- `taps` and `area` are fractions of the screen as it is seen (0, 0 = its top left corner). `area_at` and the seconds of
  the taps count from the start of the graphic. Without a second, the taps come one after another.
- A picture much taller than the screen (a whole page) goes down through it; then `area` is a fraction of the whole
  picture, and it stops there.
- Replacing the file draws the graphic again (its size and date are part of the key of the cached clip).
- `screen` brings one detail of a screenshot out to read it. Use `device` to present an app or a page, and for videos.

### Stamps, choices and piles

```
[stamps title="Is it true about your phone?" items="Closing apps saves battery; Heat hurts the battery; Restarting helps" marks="myth, true, true" times="1.2, 2.6, 3.9"]
```

- `marks` are never filled in or repeated by the engine, because a stamp says that something is true or false: write one for
  all or one per item (`marks="myth, -, true"`: the second card gets no stamp).
- `marks` in Spanish work too (`mito`, `verdad`, `verdadero`, `falso`, `falsa`, `correcto`, `incorrecto`, `aprobado`, `si`, `no`); the word on the stamp is in the language of
  the project. The good ones are green (the color `good` of the theme or its ink `green`), the bad ones in the color `alert`;
  a word of your own takes the color of the graphic.
- Without `times` everything happens in order in the time there is, also in a graphic of a second and a half. `times` count
  from the start of the graphic: write the second each thing is said. Fewer times than things: the rest follow; `-` = between its neighbours.

```
[options title="Where do you keep your photos?" items="On the phone; In the cloud" highlight=2 at=1.8]
```

```
[pile title="Where the money goes" items="Rent:$800; Food:$320; Phone:$45; Movies:$30" total=yes]
```

```
[radar title="One signal, the whole house" hub="Router" items="Phone; Laptop; TV; Speaker; Camera"]
```

```
[morph title="All in your pocket" items="Phone; Camera; Flashlight"]
```

```
[sketch title="What is in a router?" subject="Router" items="Antenna; Chip; Lights; Cable"]
```

```
[kinetic_title text="Your phone does not need more memory" highlight="memory"]
```

### Maps

```
[map title="Straight over the ocean" from="Madrid" to="Lima"]
[map title="Three flights" from="Madrid" via="Lima; Quito" to="Bogotá"]
[map title="The road to the coast" route="ride.gpx" from="Home" to="The beach"]
[map title="Five capitals in ten days" places="Madrid; Paris; Rome; Berlin; London" times="0.5, 1.2, 1.9, 2.6, 3.3"]
[map title="Two seas" highlight="Colombia" label="51 million people" source="Source: example figure"]
```

- **Names.** The engine knows the countries, their first-level regions and some 2,900 cities, in Spanish and in English, with or
  without accents and capitals. A name of several places is an error that lists them: write "Córdoba, Spain" (a country, its
  code or a region after the comma; "Georgia, country" also works). Any other point is `Name@latitude,longitude`
  (`Home@4.65,-74.05`). In `places` separate them with `;`. A name has the spelling you give it, with its accents put right. Places
  less than half a kilometer apart are one pin with both names ("Home / Shop").
- **What rises says its name**, on it or beside it with a tip that points to it, unless the `title`, the `label` or the `kicker` say it
  already. A small country (San Marino, Andorra) is first seen with what is around it, and the camera goes in; one too small to have a shape in
  the data (the Vatican, Monaco) is a pin with its name.
- **It never stands still.** Once all can be read, the camera goes on very slowly until the cut, and at about 3 seconds a light goes along
  the border of the subject. A trip rests at its end, with the light along its way.
- **Source.** The last row of the plate with the figure; without one, it has a plate of its own.
- **Distance.** Between two cities it is measured over the surface of the Earth (the great circle) and it says so: "≈ 9,510 km · in a
  straight line". It is not the distance by road. Along a `route` file it adds up the line of the file: "≈ 314 km · along the route". One
  written in `distance` is shown as it is written. A country or a region as an end has no measured distance. A trip of less than half a
  kilometer is an error: show it as one place. A `label` that starts with a figure counts it, but for a year alone ("1999", "2026 World Cup").
- **Route.** A file of the project: GeoJSON (`LineString`, `MultiLineString`, or the features that hold them) or GPX (tracks, else
  routes). Its first and last points are the ends; `from` and `to` are then only the names written on them. Nothing looks up a road.
- **Stops.** `via` has the stops between `from` and `to`, in order (`via="Lima; Quito"`): one way that touches the ground in each one, whose
  pin lands when the marker gets there. The distance adds up the legs ("≈ 11,560 km · in straight legs"). Each place goes once.
- **times.** In a trip, the seconds it leaves and arrives (`"0.5, 3"`; its stops come on the way); with `places`, the second each pin lands.
- **zoom.** Above 1 the camera ends nearer to one place or to what rises; with several places it never leaves one out, so
  only values under 1 change it.
- **Projection.** Lambert's azimuthal equal-area one, around the middle of what is shown: sizes compare as they really do, a region is seen
  without distortion, the poles and the line of 180° are like anywhere else (Fiji and Russia are whole, Tokyo to Los Angeles
  goes over the Pacific), and the shortest way between two places is a straight line on the ground. Shapes stretch far from the
  middle: a map of places all around the world warns.
- **Borders** are those of Natural Earth, as they come ([The map data](ATLAS.md)): the engine has no opinion on them. In a view inside
  one country, its regions are the plates.
- With `decor.style: flat`, it is the same map from right above, without volume.
- The engine's director proposes a `map` (`script.auto_map`) only when a sentence says a trip with two names the table knows without
  doubt ("from Madrid to Lima", "de Bogotá a Medellín"; with more stops, in `via`) or that somebody travels to one. Never on a question, a
  negation or a condition, nor when the trip was cancelled, missed, planned or dreamed, comes back or goes through a place it does not know, is the name of a
  film or a book, or when its two names are people's too ("from Jordan to London") and nothing says a journey. A figure
  in km or miles is the distance of the map only when the sentence says so ("there are 9,500 kilometers", "we flew 9,500 km") and it can be: at
  least the straight line and at most four times it. Otherwise it is a `number`, as always.

### Illustrations

A diagram node whose name is known is drawn as an **illustration** with its name on a tag instead of
a box; `title` and `number` take one with `icon`. Names are matched in Spanish and English, with or
without accents, singular or plural (`Tu celular` → `phone`). `versus` draws one for each side whose name is known.

Words are matched whole (with their plural), never as a piece of a word; a label with no such word gets no illustration.

| Illustration | Also answers to |
|---|---|
| `phone` | celular, telefono, movil, smartphone, iphone, android, cel |
| `router` | wifi, wi-fi, wi fi, modem, enrutador, routers, modems |
| `globe` | internet, web, network, world, online |
| `cloud` | nube, icloud |
| `server` | servidor, servidores, datacenter, backend |
| `laptop` | pc, computador, computadora, portatil, mac, ordenador, computer |
| `chip` | cpu, procesador, processor, gpu, soc |
| `ram` | memoria, memory, ddr |
| `disk` | disco, ssd, almacenamiento, storage, hdd, disco duro, hard drive, hard disk |
| `battery` | bateria, batteries |
| `tower` | antena, antenas, torre, torres, operador, operadora, 4g, 5g, antenna, cell tower, torre celular, torre de celular |
| `app` | aplicacion, apps, aplicaciones, software |
| `user` | tu, usuario, persona, you, cliente, yo, person, customer |
| `lock` | candado, seguridad, contrasena, contrasenas, password, passwords, cifrado, privacidad, security, privacy, encryption, padlock |
| `signal` | senal, senales, cobertura, coverage, rayitas |
| `building` | edificio, edificios, apartamento, apartment, condominio, oficina, bloque de pisos, torre de departamentos |
| `shower` | ducha, duchas, regadera, showers, banarse, duchar |
| `tap` | grifo, grifos, canilla, llave de agua, faucet, agua, water, gota, gotas, tuberia, tuberias, caneria, pipe, pipes |
| `clock` | reloj, relojes, clocks, hora, horas, horario, hour, hours, minuto, minutos, minute, minutes, alarma, alarm, despertador, hora pico, rush hour, cronometro, timer, temporizador |
| `moon` | luna, noche, noches, nocturno, nocturna, madrugada, medianoche, night, nights, midnight, tonight, de noche |
| `download` | descarga, descargas, descargar, downloads, downloading, bajada, descargando |
| `gauge` | velocidad, velocidades, velocimetro, speed, speeds, speedometer, megas, mbps, megabits, ancho de banda, bandwidth, latencia, latency, ping, speed test |
| `crowd` | gente, personas, multitud, muchedumbre, vecinos, vecino, usuarios, crowds, people, users, neighbors, neighbours, todo el mundo |
| `video` | videos, pelicula, peliculas, streaming, reproductor, movie, movies, youtube, netflix, tiktok, cargando, loading, buffering, buffer, reel, reels |
| `cable` | cables, enchufe, enchufes, plug, plugs, conector, connector, usb, fibra, fiber, fibre, ethernet, fibra optica, cableado |
| `satellite` | satelite, satelites, satellites, orbita, orbit |
| `keyboard` | teclado, teclados, keyboards, tecla, teclas, keystroke |
| `shield` | escudo, escudos, proteccion, protection, antivirus, firewall, cortafuegos |
| `key` | llave, llaves, keys |
| `bug` | bugs, virus, malware, glitch, insecto |
| `folder` | carpeta, carpetas, folders, directorio, directory |
| `file` | archivo, archivos, documento, documentos, files, document, documents, pdf, fichero, ficheros |
| `photo` | foto, fotos, fotografia, fotografias, imagen, imagenes, photos, image, images, galeria, gallery, selfie, selfies |
| `camera` | camara, camaras, cameras, webcam, lens, fotografo, photographer |
| `mic` | microfono, microfonos, microphone, microphones, podcast, grabacion, recording |
| `speaker` | altavoz, parlante, parlantes, bocina, bocinas, speakers, sonido, sonidos, audio, musica, music, cancion, song |
| `message` | mensaje, mensajes, messages, chat, chats, whatsapp, sms, mensajeria, messaging, comentario, comentarios, dm |
| `bell` | campana, campanas, campanita, bells, notificacion, notificaciones, notification, notifications, timbre |
| `charger` | cargador, cargadores, chargers, adaptador, adaptadores, adapter, carga rapida, fast charging |
| `trash` | basura, papelera, papeleras, bin, garbage, bote de basura, reciclaje, recycle, desechos, waste bin |
| `search` | lupa, lupas, busqueda, busquedas, buscador, buscadores, searches, magnifier, google |
| `gear` | ajustes, configuracion, settings, engranaje, engranajes, gears |
| `money` | dinero, plata, moneda, monedas, pago, pagos, precio, precios, costo, costos, coin, coins, cash, price, prices, cost, costs, dolar, dolares, dollar, dollars, euro, euros, billete, billetes, factura, facturas, tarifa, ahorros, savings, sueldo, salary |
| `calendar` | calendario, calendarios, fecha, fechas, calendars, mes, meses, month, months, semana, semanas, week, weeks, agenda, schedule, fin de semana, weekend |
| `pin` | mapa, mapas, ubicacion, ubicaciones, gps, map, maps, location, locations, ciudad, city |
| `rocket` | cohete, cohetes, rockets, despegue, despegar, liftoff |
| `idea` | ideas, bombilla, bombillas, bombillo, bulb, lightbulb, truco, trucos, tip, tips, consejo, consejos, hack, hacks, trick, tricks |
| `warning` | alerta, alertas, advertencia, advertencias, peligro, peligros, warnings, alert, alerts, danger |

Things outside the screen, and more devices. The words of the last column are too common to draw something each
time a sentence says them, so they count only as a **whole label** (a node, a side of `versus`, a note, `icon=`),
with or without an article, or as one of two (`Casa / Hogar`): a node `La casa` is drawn, the sentence "llega a
casa" draws nothing.

| Illustration | Also answers to | Only as a whole label |
|---|---|---|
| `truck` | camion, camiones, trucks, lorry, lorries, camioneta, camionetas, furgoneta, furgonetas, camionero, trucker | — |
| `fleet` | flota, flotas, flotilla, fleets | — |
| `car` | carro, carros, coche, coches, autos, automovil, automoviles, cars, automobile | auto, vehiculo, vehicle |
| `parcel` | encomienda, encomiendas, parcels, paqueteria, caja de carton, cardboard box | paquete, caja, box, package, pedido, envio, shipment |
| `warehouse` | centro de distribucion, centros de distribucion, distribution center, distribution centers | almacen, almacenes, bodega, bodegas, warehouse, warehouses, deposito, inventario, inventory |
| `fuel` | gasolina, gasolinera, gasolineras, combustible, combustibles, diesel, surtidor, surtidores, gasoline, petrol, gas station, fuel pump | — |
| `road` | carretera, carreteras, autopista, autopistas, highway, highways, motorway, freeway | camino, via |
| `route` | itinerario, itinerarios, itinerary, trayecto, trayectos, mejor ruta, best route | ruta, rutas, route, routes, recorrido, recorridos |
| `thermometer` | termometro, termometros, temperatura, temperaturas, temperature, temperatures, fiebre, fever | calor, heat |
| `snowflake` | nieve, copo de nieve, copos de nieve, snow, snowflakes | nevada, nevadas, frio, cold, invierno, winter, hielo, ice |
| `receipt` | recibos, receipts, comprobante, comprobantes, invoice, invoices, recibo de luz, recibo de compra, ticket de compra | recibo, ticket, boleta |
| `bank` | cuenta bancaria, cuentas bancarias, bank account, bank accounts, bancario, bancaria, bancarios, bancarias, banking | banco, bancos, bank |
| `clipboard` | portapapeles, clipboards, checklist, checklists, lista de tareas, lista de verificacion, to do list, formulario, formularios | tareas, tasks |
| `id_card` | cedula, cedulas, carnet, carnets, id card, id cards, documento de identidad, licencia de conducir, driver's license | identificacion, credencial, badge, id |
| `stamp` | rubber stamp, rubber stamps, sello de goma, sello de caucho | sello, sellos, stamp, aprobado, approved |
| `deadline` | deadlines, fecha limite, fechas limite, due date, due dates, vencimiento, vencimientos, appointment, appointments | cita, plazo, plazos, turno |
| `house` | houses, vivienda, viviendas, casa inteligente, smart home, casita | casa, casas, hogar, house, home |
| `shop` | supermercado, supermercados, supermarket, supermarkets, minimarket, tienda fisica, storefront, local comercial | tienda, tiendas, shop, shops, store, stores, negocio, comercio |
| `remote` | control remoto, controles remotos, mando a distancia, remote control, remote controls | — |
| `flashlight` | linterna, linternas, flashlight, flashlights, torch light | — |
| `wallet` | billetera, billeteras, monedero, monederos, wallet, wallets | cartera, carteras, purse |
| `worker` | obrero, obreros, obrera, obreras, construction worker, hard hat, casco de seguridad | ingeniero, ingeniera, engineer, casco, helmet, tecnico, tecnica, technician, trabajador, trabajadora, worker, operario, operaria |
| `star` | cinco estrellas, 5 estrellas, five stars, 5 stars | estrella, estrellas, star, stars, favorito, favorite, calificacion, rating |
| `trophy` | trofeo, trofeos, trophies, premio, premios, award, awards, campeon, campeones, campeona, campeonas, champion, champions | ganador, ganadora, winner, logro |
| `graphics_card` | tarjeta grafica, tarjetas graficas, tarjeta de video, tarjetas de video, graphics card, graphics cards, video card, video cards | — |
| `memory_modules` | modulo de memoria, modulos de memoria, memory module, memory modules, memory stick, memory sticks, kit de memoria | — |
| `usb_c` | usb c, usb-c, usbc, usb tipo c, cable tipo c, cargador tipo c, puerto tipo c, usb type c, type c cable, type c charger, type c port | tipo c, type c, type-c |
| `headphones` | audifono, audifonos, auricular, auriculares, headphone, headset, headsets, earbuds, earphones | — |
| `smartwatch` | reloj inteligente, relojes inteligentes, smartwatches, smart watch, smart watches | — |
| `gamepad` | videojuego, videojuegos, video game, video games, videogame, videogames, gamepads, joystick, joysticks, game controller, control de videojuegos, gaming, gamer, gamers | consola, mando, controller, juego, juegos, game, games |
| `printer` | impresora, impresoras, printers, fotocopiadora, photocopier | — |
| `robot` | robots, bot, bots, chatbot, chatbots, chatgpt, ia, ai, inteligencia artificial, artificial intelligence, asistente virtual, asistente de ia, ai assistant | asistente, assistant, modelo de lenguaje |
| `qr_code` | qr, codigo qr, codigos qr, qr code, qr codes | — |
| `hourglass` | reloj de arena, relojes de arena, hourglasses, sand clock | espera, waiting |
| `magnet` | iman, imanes, magnets, magnetico, magnetica, magnetic | — |

### Choosing a graphic without a cue

`domain/graphics/suggest.py` turns what a sentence says into a ready spec (or None), so the engine can pick
these graphics by itself: figures tied to three or more years / months / quarters → `line_chart`; two things
set against each other (`vs`, `contra`, `frente a`, `compared to`) with figures on both sides → `versus`; a
command in backticks or a known command with its arguments → `code`; a screenshot file → `screen`; things
that branch (`… al servidor o a la nube`) or loop back (`… vuelve al celular`) → a `diagram` flow.

### The narration box as a subtitle line

`kit.caption(cv, st, text, t, highlight=…, x=…, y=…, width=…, anchor="left" | "center", size=…, max_rows=2,
mark=1.0)` draws the paper narration box anywhere (its top at `y`, its left end or middle at `x`, at most
`width` wide) and marks the word being said with an ink band (`highlight`: the word, or its 0-based
position; `mark`: how far the band has grown). It returns the box `(x, y, w, h)`. Without those
arguments it is the narration box under a graphic, as before.

## What every graphic has

- **A place, not a blank page.** Behind every graphic: a grid, circuit traces with pulses of data,
  small chips with a blinking light and twinkling bits — low contrast and outside the safe zone.
- **Three layers:** the subject; context around it (empty gauges behind bars, tags, tape, a second
  sheet, sparkles, a glow); and ambient life that never stops (the marker bobs, lights blink, dashes
  march along the connection in use).
- **A first frame that is never empty**: titles and labels are there at 0 s; values come in.
- **Depth**: a gentle camera move, color lights that breathe, floating particles and a soft light when it comes in
  (below). Each can be switched off in the theme.
- **The largest size that fits** the safe zone of the frame. Vertical frames leave the band below the
  safe zone for the narration box.
- **Sound**: a whoosh when it enters and a pop on each impact, on the effects track.

## Camera and depth

A full-frame graphic is drawn in three layers, and the camera moves each one by its depth (`motion.parallax`):
the scenery behind (0.4), the subject (1.0) and an optional foreground (1.4). The narration caption is fixed on
top. Overlays over the video (`callouts`, `bullets`, `lower_third`, `pip_frame`) never get a camera.

| `camera` | Move |
|---|---|
| `push` / `pull` | Slowly closer / away |
| `pan` / `tilt` | Sideways / up or down |
| `orbit` | Around the subject: what is behind and in front cross in opposite directions. It comes in slightly turned and is level by the time it is read |
| `reveal` | Opens on the graphic while it comes in, then drifts |
| `none` | Still |
| `auto` (default) | Vertical: `push`, `tilt`, `pull` or `reveal`. Landscape: `pan`, `orbit`, `pull` or `reveal`. Chosen by the graphic's words, and never the one of the graphic before it (also with a list of moves in the theme) |

`camera_amount` is how far it goes (1 = gentle, up to 4; 0 = still). Two things hold during the whole move: no layer
shows an empty edge, and the words stay inside the safe zone. To make room the subject may be drawn up to 7 %
smaller; when something of it reaches the edge of the frame (a table) *and* its words fill the safe zone, its drawing
is continued past the frame by mirroring the last few pixels. A move that still does not fit is made as long as it can
be: asking for more camera never gives less. When a strong beat takes the room of the move, the two share it.

The camera arrives while the graphic comes in (almost half of the move, already going at the cut) and settles into
a slow drift that lasts until the next cut, so the words are read almost still. A graphic of more than 4.5 s moves a
bit further, so it never looks stopped. It leans towards what the graphic is about: the main bar, the figure, the
highlighted point, the product.

**With music**, the picture beats: it grows 0.7 % on a beat and 1.6 % on the first beat of a bar. It swells during
the 0.09 s before it and lets go in about 0.2 s (`motion.pulse`: 1; 0 = off, 4 at most); `line_chart`, `versus`, `code`
and `list`, where small things are read, beat half as much. The render takes the beats of the song (again each time a
short one starts over), the playlist or the composed track.
Bars are counted in fours from the song's drop. Without music, or with `--no-music`, nothing beats.

**Lights are never a flash**: the light a graphic comes in with is a spot on what it is about, at most 0.35 opaque
whatever the theme says, and it grows over several frames, to its brightest when that thing gets there (the point of a
line lands, the ring of a screenshot closes). Then it stays on low (about 40 %) behind the subject, so it stands out
from the stage. On a light stage (paper) the lights tint it with their color instead of adding to it.

## Real footage behind a graphic

A graphic can stand in front of a video or a photo instead of its drawn place:

```
[bars data="Before:15, Now:40" backdrop="footage/street.mp4"]          a file (relative to the project folder)
[bars data="Before:15, Now:40" backdrop_query="city street at night"]  sve broll finds it, with its license on record
```

| `backdrop` | What goes behind |
|---|---|
| `"file.mp4"`, `"photo.jpg"` | That video or photo |
| `{footage: file, start: 2, focus_x: 0.3, focus_y: 0.5}` | The same, from second 2, keeping that part of it (0–1) in the crop. Without `focus_*` the crop keeps the side with the detail |
| `{broll: "query"}` = `backdrop_query="query"` | What `sve broll` finds for those words; it then writes the file here |
| `footage` | One of the project's: the clips of `footage/` whose license is on record (never a brand's own video, nor one that was turned down) or, without any, its own photos and the recordings known to have nobody talking, by face and by voice |
| `none` | The drawn place, also when the project asks for footage everywhere |

`graphics.backdrop: footage` (settings) puts footage under every graphic that says nothing; a clip whose name or query
shares words with the graphic goes first, and none twice in a row while there is another. It can also be one file for all.
`diagram` is left out: what it tells is its whole board, so it takes footage only when it is written on that graphic.
In Spanish: `fondo`, `consulta_fondo`, `tomas`, `ninguno`.

**The render never searches.** A query without its clip keeps the drawn place, and the log, `sve report` and its to-do
list say to run `sve broll <project>`. A file that is not there or cannot be read, or a wrong key, is an error that names the
shot, told before anything is drawn.

**Only the place changes.** The objects, the floor they stand on, their shadows and the lights of the stage stay (5 % of
the footage shows on the floor), and the beams of light of a `title` go on over it, faint. The picture is cut to fill the frame,
toned with the theme but keeping its own colors (skin stays skin; `tint` 1 = only the theme's), a little out of focus, darker at the edges and where it meets the floor, and grows slowly. One tone serves the whole clip, so
its light never pumps. `diagram` has no wall: the footage goes over the ground of its town, which still shows through.

**Words are measured.** A moment of the clip every 0.27 s is compared with the plain place under every word that lies
directly on it, and the shade behind each word, the same for the whole graphic, grows until its contrast is at least that of the plain place (counted up to 7:1) and never under
4.5:1 (3:1 for letters over 96 px); 94 % is the most it gets. On the floor, whose picture is the scene's own, it is as good as without footage. A
color of the theme that does not reach 4.5:1 on its own stage does not get there with footage either. While the light a
graphic comes in with passes, a figure that is still counting may be under 4.5:1 for a moment, as over the plain place.

**Time.** The clip plays at its own speed whatever its frame rate. One that is too short starts earlier, then plays
slower (down to half speed, with its frames blended), then goes round with each pass dissolving into the next.

**Who ignores it.** Graphics drawn over the video (`callouts`, `bullets`, `lower_third`, `pip_frame`) have no place, and
the solid `headline` draws its whole frame: they say so when it was written on them. So does a pack's template that draws a
place of its own, or sets `own_picture = True`. A theme with `backdrop: {footage: false}` turns it off. Nothing is looked for,
downloaded or credited for a graphic that ignores it, and `sve report` says how many do.

**Credits.** A clip of `footage/` seen under a graphic is in `vN/credits.txt` with its time, in `summary.json`
(`backdrops`) and in `footage/credits.json` (`behind`); `sve report` lists them. It gets no caption on screen.

**Cost.** Rendering takes 1.2 to 1.6 times the same graphic over its place with a 720p or 1080p clip (reading it is part of
it: a 4K one costs more).

## Theme

The look is data (`domain/graphics/theme.py:DEFAULT_THEME`). The default is a flat dark stage. A theme
with an ink outline, a halftone shadow, registration offsets and "printed" motion gives a risograph
look: outlined shapes whose color prints slightly off, dotted shadows instead of blur, text that
prints from two color ghosts, objects animated on twos, strokes that wobble.

Override any part from a pack or a project (`graphics.theme` in the settings):

| Key | Meaning |
|---|---|
| `colors` | `bg`, `grid`, `paper` (light text, boxes), `ink` (outlines, text on paper), `muted`, `accent`, `alert`, `shadow`, `ghost_a` / `ghost_b`, `trace`, `device`, `metal` |
| `inks` | Named colors with a fixed meaning (`{green: "#00A95C"}`); `color="green"` picks one. `accent_ink` names the default |
| `icon_inks` | Illustration → ink it is drawn with (`{phone: blue}`) |
| `icon_depth` | Depth for the illustrations, off by default: `1`, or any of `{amount: 1, shadow: 1, side: 1, rim: 1}` (0 to 2; what is left out is 1, a part at 0 is not drawn). Light from the upper left: a shadow to the lower right (flat, then dots), a side on that edge, a thin lit rim on the other. It follows parts that fade, leaves out small loose details (sparkles, waves, marks) and is lighter on drawings over 240 px |
| `registration` | Ink → `[dx, dy]` px: how far its fill prints from its outline |
| `fonts` | `display`, `number`, `label`, `mono` (code): a font file name or path, a family name the system knows, or `{file: …, wght: 900, wdth: 72}` for an instance of a variable font — or a **list** of those, tried in order (the first one installed wins; then the bold sans). `mono` falls back only to monospaced fonts (Menlo, SF Mono, DejaVu Sans Mono, Consolas, Liberation Mono, Noto Sans Mono, Courier New…), never to a proportional one whose columns would not line up |
| `stroke` | `outline`, `halo` (light line around ink), `thread`, `thread_halo` (px at 1080) |
| `halftone` | `cell`, `angle`, `radius`, `shadow_offset` (0 = no shadows) |
| `grid`, `grain` | `cell` / `width`; `strength` / `fps` |
| `motion` | `on_twos`, `boil`, `print_in`, `ambient`; `camera` (a move, a list to vary between, or `{vertical: …, landscape: …}`), `camera_amount`, `parallax` (`[scenery, subject, foreground]`), `pulse`, `trail` (what the marker leaves behind when it moves fast: `copies`, `blur`, `none`) |
| `decor` | `style`: `solid` (default; also `solido`) or `flat` (also `plano`), see below; `traces`, `chips`, `bits`, `sparkles` (how many), `glow`; `lights` (0–4 color lights that breathe), `particles` (0–60), `entrance_light` (opacity, 0–0.35) |
| `backdrop` | Real footage under a graphic: `footage` (`false` = never), `tint` (0 its own colors – 1 only the theme's), `strength` (how much of it is seen), `blur` (px), `zoom` (how much it grows on screen), `vignette`, `floor` (how much of it shows on the floor) |
| `poster`, `box`, `sticker` | `extrude` / `outline` / `tilt`; `tilts` / `radius`; `border` |
| `scale` | `max`, `max_vertical`, `fill`: how large a graphic may grow |
| `safe` | `vertical` / `landscape`: the safe zone as fractions `[x0, y0, x1, y1]` |

Any text of a graphic can have **emoji**: they are drawn in color with the font of the system (Apple Color Emoji, Noto Color Emoji, Segoe UI
Emoji), also in the thick letters of a title, where they get the same edge and depth. A composed one (a flag, a skin tone, a family) is one drawing,
and typed code never shows half of it. Without such a font they are left out with their space (a flag is written with its two letters). Another
sign the font lacks (`→`, `✓`, a Japanese word) is taken from a font of the system that has it, if there is one. In `mono` all of them take whole columns.

Every number is checked when the graphic is made (`nan`, infinity or a word is an error that names the key); a part left
empty (`motion:` alone) keeps its defaults.

A flat, still graphic — one picture without camera, lights, particles, beat or trail. The drawing itself is today's: next
to graphics made before the camera existed, the rays of `number` and `line_chart` start beside the figure, the labels of a
`diagram` stand beside their arrows, a full bar no longer grows past its gauge, the grid of `line_chart` is a see-through
line, the drained battery leaves room for its drops, and halftone dots keep their size in large drawings:

```yaml
motion: {camera: none, pulse: 0, trail: none}
decor: {lights: 0, particles: 0, entrance_light: 0, style: flat}
```

## Packs

A pack is the look and the reusable drawings of one channel: `<workspace>/packs/<name>/`.

```
packs/mychannel/pack.yaml      theme: {…}   (overrides of the theme)
packs/mychannel/elements.py    optional Python that registers elements, templates, illustrations
packs/mychannel/fonts/…        font files the theme points to (paths relative to the pack)
```

Use it with `graphics: {pack: mychannel}` in a project's settings, or `--pack mychannel`. A change in its Python (any `.py` of its
folder) is noticed by the next `sve`: the graphics drawn before are drawn again.

```python
from social_video_editor.domain.graphics import element, template, Scene, kit, paths, motion
from social_video_editor.domain.graphics.icons import icon

@element("marker")                      # the dot that rides bars and travels along arrows
def marker(cv, st, x, y, t=0.0, scale=1.0, **options): ...

@icon("drone", words=("dron",), labels=("quad",))  # a new illustration, drawn in a 100 × 100 box
def drone(pen): ...                     # labels: words that name it only as a whole label

@template("timeline")                   # a new template
class Timeline(Scene):
    def layout(self): ...               # read self.spec, place things with self.z(), set self.block
    def draw(self, cv, t): ...          # draw the instant t on the canvas
```

A template draws its layers in up to three methods; only `draw` is required:

```python
@template("window")
class Window(Scene):
    camera = None                       # or a move this template always takes ("none": still)
    parallax = None                     # or its own depths; (1, 1, 1.4) glues the subject to its place

    def scenery(self, cv, t): ...       # behind: a place of its own instead of the theme's stage
    def draw(self, cv, t): ...          # the subject and its words
    def foreground(self, cv, t): ...    # in front: leaves, a window frame (keep it off the words)
    def focus(self): return x, y        # the point it is about: the camera leans towards it, the light falls on it
                                        # (default: None, the middle of what is drawn)
    def shines(self): return 0.8        # second at which that light is brightest: when the point gets there (None: at once)
    beat_share = 1.0                    # how much of the theme's pulse it takes (0.5 where small text is read)
    still_place = False                 # True: nothing moves in scenery(), so it is drawn only once (faster); with a
                                        # parallax of two equal depths, what stands on it stays exactly in its place.
                                        # A class with its own scenery() has to say it again
    flat = None                         # another class to draw it with `decor.style: flat`, and when it does not fit
                                        # (not inherited: a template built on an engine's one is drawn by itself in both styles)
    def on_stage(self): return False    # whether the theme's lights and particles are added
                                        # (default: only when scenery() is not overridden)
```

- Draw a place, a floor or a table up to the edge of the frame, or better some 60 px beyond: the engine enlarges the
  layer just enough to keep that edge out of sight, or continues the drawing. A thin line drawn on top (the rim of a
  table) that stops exactly at the frame may show its end for a moment: carry it past the edge.
- A thing that rests on another belongs on the same layer, or the camera slides them apart (or use `parallax`).
- After the entrance a template is a loop of about 2 s (32 steps), its `scenery()` too: move things with `motion.loop` or
  `motion.wave`, which come back to where they were. What `kit.sparkles` draws in the subject changes places from one loop
  to the next (three different ones), so a long shot does not look like a loop; `cv.later(draw, t)` does the same for
  something small of your own that goes on top.
- A template that wants a camera of its own returns it from `shot()`: any object with `matrix(layer, t, depth=None)` (the
  six numbers of `camera.Camera.matrix`) and `margin(layer)` (pixels drawn beyond the frame). It does not get the
  engine's promises (words in the safe zone, no empty edge) nor its beat: `camera.beat_scale(self.beats, t)` gives it.
- A template that overrides `paint()` is taken as one flat picture: no camera, lights or particles.
- `kit.trail(cv, st, "marker", at, t)` leaves a trail behind an element that moves fast (`at(t)` → its place);
  `kit.element_box("marker", st, scale=…)` says how much room an element needs, also when a pack replaced it.

The canvas also has gradients (`fill_linear`, `fill_radial` with `(position, color, alpha)` stops), a spot of light
(`light`, screen or add), a blurred layer (`push_blur(sigma)` … `restore()`; `clip()` first to keep it fast) and
`perspective(box, quad)`, which draws what follows as if the rectangle had its corners at four points.
`kept(key, draw)` draws a part that never changes once and copies it from then on (a detailed place, a blurred wall):
four per canvas at most, counted in the memory a graphic may take. It is a picture laid over what is there, so a light in
it adds only to what it paints itself; under a scale that changes with every frame it saves nothing.

Templates draw on a small canvas interface (`domain/graphics/canvas.py`), so they can be tested
without the drawing library.

A pack may also draw places and decide how a card is dressed:

- a template's `scenery(cv, t)` (default: the theme's stage) can be overridden to draw a room or a
  street instead;
- an element `studio` (`fn(cv, st, x, y, t, color=…, kind=…, shelf=…)`) is the room of the graphics that show an object:
  `kind` is `desk`, `stage` (under a string of lamps), `curtain`, `rays` or `table` (seen from above), `x` where its lamp is and `y` where the desk or the floor
  starts. It is drawn once per graphic;
- a pack's class that extends a built-in one (`class Mine(templates.Title)`) keeps the drawing it extended, whatever
  `decor.style` says;
- an element `backdrop` (`fn(cv, st, x, y, t, **options)`) is drawn as the picture of a voice memo;
- `@dresser def fn(spec, words, language) -> dict | None` completes the graphic the engine chose for a
  sentence with what the whole sentence says (the director calls `dress(spec, words, language)` on
  every card it draws; without a pack nothing is registered and the plan is unchanged);
- a template class with `neighbours = True` finds in its spec `around`, always two values: what is on screen just
  before and just after it, over the main track or in it (`"presenter"`, `"graphic"`, `"photo"`, `"clip"`, or `""`:
  nothing, or not known, as in `--cue`, `--proof` and the check of a script). Wherever the presenter's face is seen
  it is `"presenter"`: also in their window over a cutaway, or in an instant photo of their shot. An overlay is told
  what it is laid on when it comes in and when it goes. It also finds `before`: what the last full-frame graphic
  that started before it, shot or cutaway, returned from `leaves()` (e.g. `{"place": "street"}`); one that returns
  nothing is skipped, and **the first graphic has no `before` key**: read it with `spec.get("before")`. So a
  template can leave the drawn person out next to a real face, or not repeat a place. A value written in the plan
  wins (in a cue, `around="clip, photo"`); templates that do not ask keep their cached clips. Before it is drawn, the
  scene is built once more only to read `leaves()`: `layout()` must give the same result each time;
- a template class with `hears = True` finds in its spec `heard`: what is said while it is on screen, `[[word, start, end], …]`
  in seconds from its start, with the words as the subtitles write them; `[]` when nobody speaks and no key where nobody
  knows (`--cue`, `--proof`): read it with `spec.get("heard")`. Only those templates get it, so only their cached clips depend
  on the words. `times` reaches a pack's template like a built-in one: `lands.lands(spec, n, dur, name)` gives when each of its n
  items has to be read (`None`: it says nothing, keep your own pace) and `lands.LEAD` how long before it may start to come in;
- a scene that never settles (`self.settle = self.dur`) says in `entrance` after how many seconds it can be
  read: that is what keeps a cutaway on screen long enough;
- `caption_level(t)` (0 to 1) says how visible the caption is: a scene can fade it just before the end, so the words are
  gone when the next picture comes in.
- `SceneAction.arrange((x0, y0, x1, y1), tall=None)` and `play(cv, t)` draw a scene's action in any box
  (for example inside a speech bubble).

## Links with the next picture

The [drawn transitions](PLAN_FORMAT.md#transitions) ask a graphic a few things. Each has a default, so a template only
writes the ones it can answer better:

```python
    def portal(self, t): return x0, y0, x1, y1     # the screen or window to go into (`through`) or come out of (`out_of`);
                                                   # default: the largest photo or capture it shows; None: there is none
    def portal_corners(self, t): return a, b, c, d # its four corners (x, y) from the top left one on, if it is drawn turned;
                                                   # default: those of that photo or capture; None: the portal is upright
    def traveler(self, t): return x, y             # where the dot of `follow` leaves from, or lands; default: focus()
    def words_level(self, t): return 0.0           # how visible its words are, 0-1 (after words_from, before words_until)
```

Places are where the template draws them: what the camera does to them is added by the engine. The words of a graphic
followed by another one fade in the last 0.25 s before the pictures move (`words_until`): everything drawn with `text` or as
an outline of letters goes, the rest stays. A template whose words are made of something else (solid letters) applies
`self.words_level(t)` to them itself. When its items wait for the voice, the words stay until the last one has been on screen
0.8 s. A graphic that something comes `out_of` in a vertical or square frame shows its words late (`words_from`), and so does one that is seen
through a screen of another shape than the frame, with `through` too. In a graphic too short for that they come earlier, so
that they are still whole for 0.8 s.

The camera goes very close to a screen of another shape than the frame (a phone in a wide one fills it at 5 to 13 times its
size), and the next picture is cut along its edges: there the corners matter. They are asked for at several moments of
the change, because the graphic goes on moving under it. A template with its own turned screen writes `portal_corners`: four
points (x, y), in any order; anything else counts as no corners. Without them the window is the upright box of `portal`, which
does not match a turned screen: the box that fits in the screen leaves a strip of it beside the next picture, and the box
around it lets the next picture cover part of the device.

While the words are going the engine draws the graphic without them, and `links.wordless(cv)` is true: **leave out the plates
that are only there to carry a word** (a label, a stamp, a total, the ring around a detail), or they stay blank. What is
written but is a picture (the letter of a tile without an icon) goes inside `with links.figures(cv):` and stays;
`with links.figures(cv, self.figures_stay):` is for the figures that are the subject (the leaves of a counter): they stay
when the next picture comes in beside this one (`glide`, `follow`) and go when it comes over it. `caption_level(t)` is the same for its narration box, and follows it by default.

## Choreography and 3D in a template

Two modules help a template (built in or of a pack) go beyond a flat drawing. Both are pure functions of
time, so the frames can be drawn in any order.

A third one, **`sets`**, is what the built-in templates with volume share: `Placed` (a scene in the element `"place"`: a wall lit
from the horizon and a floor in perspective; register your own `"place"` in a pack and all of them move there (take `**_`: it is
told `color`, `kind` and `floor`, how much more light falls on it when nothing is written at the foot of the frame); it is
drawn once, with `t = 0`, and kept for the whole graphic, so nothing in it can move), `plate` (a
thick card turned in the air; it returns the corners of its face) with `on_quad` (draw on it as on a flat page),
`heading`, `times`, `palette`, `floaters`. A `scenery()` that never changes says so with `still_place = True` and is drawn once;
a template that writes its own `scenery(cv, t)` without saying so is drawn at each instant, also over one of these.
`canvas.image(sets.moment("clip.mp4", 1.25), …)` draws the frame a video shows at that second, and `stage.clip(file)` tells its
width, height and seconds; a template that plays one returns a new state for each frame (`frame_state`), as `device` does.

**`timeline`** composes tweens and reads them at any instant: `tween`, `spring`, `hold` and `wait` are the
pieces; `chain` (one after another), `all_` (at once), `sequence(step, …)` (each a little later),
`stagger(step, items, make)`, `delay` and `loop` put them together. `tl.dur` is how long it lasts, `tl.at(t)`
every value by name, `tl.value(name, t)` one of them, `tl.span(name)` when it starts and ends (to place a
sound). Values are numbers, `#RRGGBB` colors or tuples of them. Easings go by name (`"out_back"`,
`"in_out_cubic"`: `in_` / `out_` / `in_out_` + sine, quad, cubic, quart, quint, expo, circ, back, elastic,
bounce) or are any function of 0–1. A tween without `start` goes on from the value the name has by then. When
two tracks of one name overlap, the one that started last rules from then on.

**`space`** draws solids seen by a camera: `box`, `slab` (a plate with round corners: phones, cards),
`cylinder` (coins, databases) and `extrude` (any path with thickness, holes included: an icon, or a word
with `lettering(cv, text, font, size)`, which says so when the font lacks a character), plus `ground` and `ground_grid`. The world has y up and the ground at 0; units are
yours, because `Camera(yaw, pitch, fov=…).fit(points, box)` frames them in vertical or landscape
(`Camera.isometric()` has no perspective). `draw` lights the faces, casts the shadow on the ground, hides what
is behind and paints far to near; `Look.of(stage)` takes the ink outline and the halftone of the theme.
`draw(…, halo={"name": ("#F4F4F0", 6)})` puts a line of that color and width around the solids it names, outside the ink:
for something dark in a dark place.

```python
from social_video_editor.domain.graphics import Scene, paths, space, template
from social_video_editor.domain.graphics import timeline as tl

@template("skyline")
class Skyline(Scene):
    def layout(self):
        self.heights = (1.2, 3.4, 2.1)
        grow = tl.stagger(0.12, range(3), lambda i: tl.spring(f"h{i}", self.heights[i], "smooth", start=0.05))
        self.tl = tl.chain(tl.all_(grow, tl.tween("yaw", 0.0, 1.4, start=-14.0, ease="out_cubic")),
                           tl.tween("mark", 1.0, 0.3, start=0.0, ease="out_back"))
        self.settle = self.tl.dur
        # framed once, with everything at its final size: the camera does not breathe while things grow
        self.cam = space.Camera(30, 22).fit(space.corners(self.solids(self.tl.at(self.settle))), self.st.safe)

    def solids(self, v):
        return [space.box(i * 1.3, 0, 0, 1, v[f"h{i}"], 1, "#2F7BFF", name=f"bar{i}") for i in range(3)]

    def draw(self, cv, t):
        v, c = self.tl.at(t), self.st.theme["colors"]
        cam = self.cam.turned(yaw=v["yaw"])
        cv.fill(space.ground(cam, -1.5, -1.5, 4.1, 1.5), c["trace"])

        def label(solid):                          # just painted, before what stands in front of it
            front = solid.face("front", cam)
            if solid.name == "bar1" and front.visible and v["mark"] > 0:
                r = 28 * v["mark"]                 # designed on a flat 100 × 340 page, seen in perspective
                cv.fill(front.place(paths.circle(50, 60, r), 100, 340), c["accent"])

        space.draw(cv, self.solids(v), cam, look=space.Look.of(self.st), after=label)
```

Good to know:

- Give each thing its own solid. Solids may touch, but two that go through each other (or one in the hollow
  of another) have no right order, and shadows fall only on the ground.
- A solid with a size of 0 or less draws nothing and casts no shadow, so a spring or an easing that goes a
  little under 0 on the way is fine.
- The ink line runs half inside and half outside the silhouette: solids that touch share one line, whichever is
  in front. Circles get as many sides as their size asks for when the camera is fitted, and keep them during the
  shot. For a curved shape that fills the frame, give `extrude` a smaller `tolerance`.
- Leave room when the camera moves: fit into a box a little smaller than the safe zone, then use `turned`.
- 40 boxes, coins and phones take about 6 ms of a frame to project and sort; with the painting at 1080 × 1920,
  25 ms flat and 40 ms with ink and halftone. A word of six letters adds 5 ms (7 and 20 ms painted; its outline
  is worked out once, in about 40 ms).

## Speed

A graphic says which frames look the same: each state of a layer is drawn once and reused. Objects move on
twos when the theme says so (half the drawings), and after the entrance each layer is a loop of 32 states (≈2.1 s); the
camera, the lights, the particles, the data pulses and the sparkles do not repeat with it: they are drawn over those
pictures. A frame only moves and blends the kept pictures, at the full frame rate. They take at most 256 MB per graphic: what does not fit is
drawn again. A 4 s graphic at 1080 × 1920 takes about 2 to 4 s to draw (the ones with a place and an object, the most); its segment is cached, so only a
graphic whose data or theme changed is drawn again.

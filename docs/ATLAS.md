# The map data

`src/social_video_editor/data/atlas/world.npz` (0.9 MB) holds what the [`map` graphic](GRAPHICS.md#maps) draws and the names it
knows: 251 countries and territories, 4,596 first-level regions (states, departments, provinces…) and 2,920 cities. It comes with
the package and is read the first time a map is asked for; a render never uses the network.

**Where it comes from.** [Natural Earth](https://www.naturalearthdata.com) 1:10m, version 5.2.0-pre, from
[nvkelso/natural-earth-vector](https://github.com/nvkelso/natural-earth-vector) (commit `ca96624a56bd078437bca8184e78163e5039ad19`).
It is in the [public domain](https://www.naturalearthdata.com/about/terms-of-use/).

**Borders are Natural Earth's, but for Crimea.** Some are disputed: Natural Earth draws, in general, who controls a place in
fact, and that is what is drawn here too. The one exception is Crimea, with Sevastopol: both and their cities are part of Ukraine,
as [resolution 68/262](https://undocs.org/A/RES/68/262) of the United Nations General Assembly says. It is the table `BELONG` of
`scripts/build_atlas.py`: a region of the source and the country it is put in.

**Names are Natural Earth's, with its mistakes corrected.** Some translations of the source are of another place (Hail was "Saudi
Arabia" in English, Mazatlán "Juarez", Cuttack "Pochinki"), and a few cities are not where it puts them. The corrections are three tables at the top of
`scripts/build_atlas.py` (`CITIES`, `COUNTRIES`, `REGIONS`), found by reading every name whose Spanish or English is far from the local one, all
the capitals and all the cities of over a million people. Besides, a rule turns down a translation of a city that is the name of
a country (a capital may: Singapore) or of another city more than 50 km away, and drops a "City", "Ciudad de" or "governorate" that adds
nothing. The script prints what it turns down, and stops when a correction no longer matches the source.

## Rebuilding it

Download these files of the repository's `geojson/` folder into a folder, with its `VERSION` file, and run the script (only numpy is needed):

```
ne_10m_admin_0_countries.geojson   ne_10m_admin_1_states_provinces_lakes.geojson   ne_10m_populated_places.geojson
python scripts/build_atlas.py FOLDER
```

What it does: the outlines are cut into **arcs**, each border once, with the region at each side; the cut at 180° is joined again; the
points go to a grid of 1/250 of a degree (about 0.4 km); a point that moves its line less than 0.7 km is dropped, and of each one that
stays it is noted up to which scale it matters. The names are corrected as said above. A city is in the table when it has 200,000 people or more (the capital of a region, 40,000; those of the countries, all), except one that shares its name with
another ten times larger, so "London" is one place. Seven tiny territories with no regions in the data are left out.

## The format

A NumPy `.npz` (compressed). Texts are UTF-8 bytes, one name per line. A *varint* is a list of whole numbers: each one zigzag
(`0, -1, 1, -2…` → `0, 1, 2, 3…`), then 7 bits a byte, the lowest first, with the high bit on all its bytes but the last.

| Array | Type | What |
|---|---|---|
| `about` | JSON | `format` (1), `source`, `grid` (points in a degree), `finest_km`, `levels` |
| `arc_points` | u16 | How many points each arc has |
| `arc_left`, `arc_right` | i16 | The region at the left and at the right of the arc as it runs (−1: water) |
| `arc_level` | u8 | Above this level of detail the whole arc is left out (a small island) |
| `arc_start` | varint | First point of each arc, as the difference with the one before: all the longitudes, then all the latitudes (grid units) |
| `steps_lon`, `steps_lat` | varint | From each point of an arc to the next one, arc after arc |
| `levels` | u8 | Of each point, the coarsest level that needs it. The lines of level *n* are off by `finest_km`·2ⁿ at most |
| `country_code`, `country_a3`, `country_es`, `country_en`, `country_name` | text | ISO codes and names (the last one: the local or the shortest) |
| `country_at` | f32 | Longitude and latitude of its label |
| `region_country` | i16 | The country of each region |
| `region_es`, `region_en`, `region_name`, `region_at` | text, f32 | Like a country's |
| `city_country`, `city_region` | i16 | Where the city is (−1: not known) |
| `city_es`, `city_en`, `city_name` | text | Its names |
| `city_at` | i32 | Longitude and latitude, in thousandths of a degree |
| `city_people` | u16 | Thousands of people |
| `city_capital` | u8 | 1: capital of its country |

Longitudes may go past 180° so that an arc never jumps. `adapters/files/atlas.py` reads the file; `domain/atlas.py` finds the names and
puts the arcs together.

"""Which piece of a screenshot to show close: the one around a point, whole lines and whole blocks of it.

A box of a fixed size around the point cuts words in half. Here what is written near the point is found first: its
lines, and in them the blocks (a paragraph, a label, a switch) with clear space between them. The box holds complete
ones. Running text has no empty column, so its lines are taken in their full width. When the whole row (a card: its
words and the switch at its end) is still read well at the size it will have, the whole row is taken.
A photo, or anything else without lines, gets the plain box, its sides moved to the quietest place nearby.
Pure arithmetic on a small gray copy of the picture.
"""
from __future__ import annotations

from typing import NamedTuple

Box = tuple[float, float, float, float]             # x, y, w, h in fractions of the picture
LEAST = 0.45                                        # no side of the box ends under this share of what was asked
LETTERS = 0.72                                      # the ink of a line of text is about this share of its font size


def around(fx: float, fy: float, w: float, h: float) -> Box:
    """The box of w × h around a point, moved inside the picture."""
    w, h = min(w, 1.0), min(h, 1.0)
    return min(max(fx - w / 2, 0.0), 1 - w), min(max(fy - h / 2, 0.0), 1 - h), w, h


def clean(gray, fx: float, fy: float, w: float, h: float, room: tuple[float, float] | None = None, least: float = 0.0) -> Box:
    """The box to show for a point. gray: rows × columns (0-255); None gives the plain box. Around a point with nothing
    to see, the nearest thing there is. `room`: the pixels the box will be shown in, and `least`: the size a text has
    to have there to be read; with them the whole row is taken when it fits."""
    box = around(fx, fy, w, h)
    if gray is None:
        return box
    import numpy as np

    a = np.asarray(gray, dtype=float)
    rows, cols = a.shape
    if rows < 16 or cols < 16:
        return box
    ink = _ink(a)
    if not ink.any():
        return box
    px, py = _nearest(ink, fx * cols, fy * rows, w * cols, h * rows)
    ask_w, ask_h = box[2] * cols, box[3] * rows
    if room and (card := _card(a, ink, px, py, ask_w, max(ask_h, LEAST * rows * 0.5), room, least)):
        return card
    found = _lines(a, ink, px, py, ask_w, ask_h, room, least)
    if found is None:
        found = _quiet_box(a, px, py, ask_w, ask_h)
    x0, y0, x1, y1 = found
    if not (0 <= x0 <= px <= x1 <= cols and 0 <= y0 <= py <= y1 <= rows) or x1 - x0 < LEAST * ask_w - 1 or y1 - y0 < LEAST * ask_h - 1:
        return around(px / cols, py / rows, w, h)
    return x0 / cols, y0 / rows, (x1 - x0) / cols, (y1 - y0) / rows


def control(gray, box: Box, fy: float) -> tuple[float, float] | None:
    """The middle of the small thing at the end of the card at height `fy` (a switch, a button), in fractions of the
    picture; None when it is not a card or nothing ends it."""
    if gray is None:
        return None
    import numpy as np

    a = np.asarray(gray, dtype=float)
    rows, cols = a.shape
    if rows < 16 or cols < 16:
        return None
    ink = _ink(a)
    inside = [c for c in _cards(a, ink) if box[0] * cols <= c.x0 and c.x1 <= (box[0] + box[2]) * cols and box[1] * rows <= c.y0 and c.y1 <= (box[1] + box[3]) * rows]
    if not inside:
        return None
    card = min(inside, key=lambda c: abs((c.y0 + c.y1) / 2 - fy * rows))
    if card.end is None:
        return None
    left, right = card.end
    tall = _runs(ink[card.y0 + 3:card.y1 - 3, left:right].any(axis=1), 0.3 * (card.y1 - card.y0))
    top, low = max(tall, key=lambda r: r[1] - r[0])
    return (left + right) / 2 / cols, (card.y0 + 3 + (top + low) / 2) / rows


# ── cards ────────────────────────────────────────────────────────────────────
class _Card(NamedTuple):
    """A row of a list with a line over it and another under it."""

    x0: int
    y0: int
    x1: int
    y1: int
    font: float                                         # size of its main text, in pixels of the picture
    text: tuple[int, int]                               # the columns of what it says
    end: tuple[int, int] | None                         # the columns of the small thing at its end


def _cards(a, ink) -> list[_Card]:
    """The cards of a page, from top to bottom: something written between two lines, however pale, of the same width."""
    rows, cols = a.shape
    lines = _crossings(a)
    out: list[_Card] = []
    for i, (y, x0, x1) in enumerate(lines):
        for y2, a0, a1 in lines[i + 1:]:
            if y2 - y > 0.3 * rows:
                break
            if abs(a0 - x0) > 0.015 * cols or abs(a1 - x1) > 0.015 * cols:
                continue
            left, right = min(x0, a0), max(x1, a1)
            inset = max(round(0.012 * cols), 3)          # (the round corners)
            inner = ink[y + 3:y2 - 2, left + inset:right - inset]
            if y2 - y > 12 and inner.sum() > 20:
                blocks = [(left + inset + m, left + inset + n) for m, n in _runs(inner.any(axis=0), 0.03 * cols)]
                last, wide = blocks[-1], right - left
                end = last if len(blocks) > 1 and last[1] - last[0] < 0.2 * wide and last[0] - blocks[-2][1] > 0.08 * wide and last[0] > left + 0.6 * wide else None
                out.append(_Card(left, y, right, y2, _font(ink, y + 3, y2 - 2, blocks[0][0], blocks[-2 if end else -1][1]),
                                 (blocks[0][0], blocks[-2 if end else -1][1]), end))
            break
    return out


def _crossings(a) -> list[tuple[int, int, int]]:
    """The lines that cross the page, however pale: (height, left end, right end)."""
    import numpy as np

    step = np.abs(np.diff(a, axis=0)) > 3
    n = max(round(0.25 * a.shape[1]), 8)
    sums = np.cumsum(np.pad(step, ((0, 0), (1, 0))), axis=1, dtype=np.int32)
    out: list[tuple[int, int, int]] = []
    for y in np.flatnonzero((sums[:, n:] - sums[:, :-n] == n).any(axis=1)):
        x0, x1 = max(_runs(step[y], 1), key=lambda r: r[1] - r[0])
        if not out or y + 1 - out[-1][0] > 4:           # the two sides of a line are one
            out.append((int(y) + 1, x0, x1))
    return out


def _card(a, ink, x: float, y: float, w: float, h: float, room: tuple[float, float], least: float) -> Box | None:
    """The whole card at a point and those next to it that fit, when they are read well at the size they will have."""
    rows, cols = a.shape
    cards = [c for c in _cards(a, ink) if c.x0 - 0.05 * cols <= x <= c.x1 + 0.05 * cols]
    if not cards:
        return None
    k = min(range(len(cards)), key=lambda i: max(cards[i].y0 - y, y - cards[i].y1, 0))
    card = cards[k]
    if max(card.y0 - y, y - card.y1, 0) > 0.6 * (card.y1 - card.y0):
        return None
    pad = 0.018 * max(rows, cols)
    x0, x1 = max(card.x0 - pad, 0.0), min(card.x1 + pad, float(cols))
    enough = (0.5 if card.end else 1.0) * least          # with its switch it is worth being smaller
    if card.font * min(room[0] / (x1 - x0), room[1] / (card.y1 - card.y0 + pad)) < enough and (card.end is None or x < card.end[0] - pad):
        if card.end is None:
            return None
        x1 = min(max(card.text[1] + pad, x0 + 0.6 * w), (card.text[1] + card.end[0]) / 2)      # its words alone
    first = last = k
    while True:
        more = [(abs((cards[i].y0 + cards[i].y1) / 2 - y), i) for i in (first - 1, last + 1) if 0 <= i < len(cards)]
        more = [(d, i) for d, i in more if abs(cards[i].x0 - card.x0) < 0.02 * cols and abs(cards[i].x1 - card.x1) < 0.02 * cols
                and min(abs(cards[i].y0 - cards[last].y1), abs(cards[first].y0 - cards[i].y1)) < card.y1 - card.y0]
        more = [(d, i) for d, i in more if (tall := max(cards[i].y1, cards[last].y1) - min(cards[i].y0, cards[first].y0) + pad) <= h
                and room[1] / tall >= 0.98 * room[0] / (x1 - x0)]      # as large as it was
        if not more:
            break
        i = min(more)[1]
        first, last = min(first, i), max(last, i)

    def outside(edge: int, far: int | None) -> float:
        """Half of the space to the next card (some air when there is none)."""
        gap = abs(edge - far) / 2 if far is not None else pad
        return min(max(gap, 1.0), pad)

    y0 = max(cards[first].y0 - outside(cards[first].y0, cards[first - 1].y1 if first else None), 0.0)
    y1 = min(cards[last].y1 + outside(cards[last].y1, cards[last + 1].y0 if last + 1 < len(cards) else None), float(rows))
    return x0 / cols, y0 / rows, (x1 - x0) / cols, (y1 - y0) / rows


# ── what is written ──────────────────────────────────────────────────────────
def _ink(a):
    """Where the picture changes from one pixel to the next: letters, icons, small things."""
    import numpy as np

    down, across = np.zeros_like(a), np.zeros_like(a)
    across[:, 1:] = np.abs(np.diff(a, axis=1))
    down[1:] = np.abs(np.diff(a, axis=0))
    change = np.maximum(across, down)
    ink = change > max(14.0, 0.16 * float(np.percentile(change, 99.7)))
    side = max(a.shape)
    rules = _long(ink, round(0.09 * side)) | _long(ink.T, round(0.03 * side)).T
    return ink & ~rules                                 # rules and the edges of cards are not text


def _long(m, n: int):
    """The thin lines of a mask along its rows: runs of n or more that are 4 rows thick at most."""
    import numpy as np

    out = np.zeros_like(m)
    if m.shape[1] <= n or n < 2:
        return out
    sums = np.cumsum(np.pad(m, ((0, 0), (1, 0))), axis=1, dtype=np.int32)
    full = np.pad(sums[:, n:] - sums[:, :-n] == n, ((0, 0), (n, n))).astype(np.int32)       # a run starts here
    reach = np.cumsum(full, axis=1)
    out[:] = (reach[:, n:n + m.shape[1]] - reach[:, :m.shape[1]]) > 0
    thick = np.zeros_like(out)
    thick[5:] |= out[:-5]
    thick[:-5] |= out[5:]
    return out & ~thick


def _runs(busy, gap: float) -> list[tuple[int, int]]:
    """The stretches of a row of yes / no, those less than `gap` apart as one."""
    import numpy as np

    edges = np.flatnonzero(np.diff(np.concatenate(([0], np.asarray(busy, dtype=np.int8), [0]))))
    out: list[tuple[int, int]] = []
    for a, b in zip(edges[::2], edges[1::2]):
        if out and a - out[-1][1] < gap:
            out[-1] = (out[-1][0], int(b))
        else:
            out.append((int(a), int(b)))
    return out


def _nearest(ink, x: float, y: float, w: float, h: float) -> tuple[float, float]:
    """The point, or the nearest thing written when next to nothing is written around it."""
    import numpy as np

    rows, cols = ink.shape
    n = max(round(0.012 * max(rows, cols)), 2)
    r, c = rows // n, cols // n
    cells = ink[:r * n, :c * n].reshape(r, n, c, n).sum(axis=(1, 3)) >= max(0.06 * n * n, 2)
    near = cells[_span((y - 0.35 * h) / n, (y + 0.35 * h) / n, r), _span((x - 0.35 * w) / n, (x + 0.35 * w) / n, c)]
    if near.mean() > 0.08 or not cells.any():
        return x, y
    ys, xs = np.nonzero(cells)
    k = int((((xs + 0.5) * n - x) ** 2 + (((ys + 0.5) * n - y) * 1.6) ** 2).argmin())       # sooner beside than above
    return (xs[k] + 0.5) * n, (ys[k] + 0.5) * n


def _span(a: float, b: float, n: int) -> slice:
    lo = min(max(int(a), 0), max(n - 2, 0))
    return slice(lo, max(min(int(round(b)), n), lo + 2))


def _peak(count, n: int):
    """The most there is within `n` places of each one."""
    import numpy as np

    return np.lib.stride_tricks.sliding_window_view(np.pad(count, n), 2 * n + 1).max(axis=1)


def _between(count, a: int, b: int) -> float:
    """Where to cut between two lines that end and start at a and b: the middle of the emptiest stretch."""
    import numpy as np

    if b - a < 2:
        return (a + b) / 2
    empty = np.flatnonzero(count[a:b] == count[a:b].min())
    return a + float(empty[len(empty) // 2])


def _lines(a, ink, x: float, y: float, w: float, h: float, room, least: float):
    """The box in whole lines and whole blocks; None where nothing is written in lines."""
    import numpy as np

    rows, cols = ink.shape
    asked, wide, whole = w, False, False
    x0, x1 = max(x - w / 2, 0.0), min(x + w / 2, float(cols))
    for _ in range(5):                                  # the lines depend on the columns and the other way round
        part = ink[:, _span(x0, x1, cols)]
        count = part.sum(axis=1)                        # (a line is where there is more than the tails of its letters)
        lines = _runs(count > np.maximum(max(3, 0.004 * part.shape[1]), 0.28 * _peak(count, max(round(0.012 * max(rows, cols)), 3))), 1)
        text = [r for r in lines if r[1] - r[0] >= 3] or lines
        if not text:
            return None
        letters, text = text, _tied(part, text)
        k = min(range(len(text)), key=lambda i: max(text[i][0] - y, y - text[i][1], 0.0))
        if not whole and max(text[k][0] - y, y - text[k][1]) > 0.2 * h:
            x0, x1, whole = 0.0, float(cols), True      # between two things of a row: the row
            continue
        if text[k][1] - text[k][0] > min(1.15 * h, 0.3 * rows):
            return None                                 # a photo, a drawing: no lines
        font = _font(ink, *text[k], x0, x1)
        if room and least:                              # small print: less of it, to read it
            w = min(w, room[0] * font / least)
        first = last = k
        while True:                                     # the lines next to it, the nearest first, while they are in the box
            size = text[last][1] - text[first][0]
            more = [(abs((text[i][0] + text[i][1]) / 2 - y), i) for i in (first - 1, last + 1) if 0 <= i < len(text)]
            more = [(d, i) for d, i in more if max(text[i][1], text[last][1]) - min(text[i][0], text[first][0]) <= (h if size >= LEAST * h else 1.35 * h)]
            if room and least and wide:                 # …and are read well there
                more = [(d, i) for d, i in more
                        if font * room[1] / (max(text[i][1], text[last][1]) - min(text[i][0], text[first][0])) >= min(least, 0.98 * font * room[0] / (x1 - x0))]
            if not more:
                break
            i = min(more)[1]
            first, last = min(first, i), max(last, i)
        top, low = text[first][0], text[last][1]
        tall = max([b - a for a, b in letters if a >= top and b <= low] or [low - top])
        band = ink[top:low]
        blocks = _runs(band.sum(axis=0) > (2 if low - top > 24 else 0), max(1.5 * tall if tall < 0.05 * rows else 0.6 * tall, 0.014 * max(rows, cols)))
        if not blocks:
            return None
        i = j = min(range(len(blocks)), key=lambda b: max(blocks[b][0] - x, x - blocks[b][1], 0.0))
        while True:                                     # the blocks next to it that are in the box
            more = [(max(blocks[b][0] - x, x - blocks[b][1]), b) for b in (i - 1, j + 1) if 0 <= b < len(blocks)]
            more = [(d, b) for d, b in more if max(blocks[b][1], blocks[j][1]) - min(blocks[b][0], blocks[i][0]) <= w]
            if not more:
                break
            b = min(more)[1]
            i, j = min(i, b), max(j, b)
        if room and (i or j < len(blocks) - 1):         # the whole row, when it is still read well
            across = blocks[-1][1] - blocks[0][0] + 0.03 * cols
            ends = blocks[-1][1] - blocks[-1][0] < 0.2 * across       # in a switch, a button: never without its name
            alone = ends and i == len(blocks) - 1
            size = _font(ink, *text[k], blocks[0][0], blocks[-1][1]) * min(room[0] / across, room[1] / max(text[k][1] - text[k][0], 1))
            if alone or size >= (0.5 if ends else 1.0) * least:
                i, j = 0, len(blocks) - 1
        air = 0.018 * max(rows, cols)
        left = blocks[i][0] - min(air, (blocks[i][0] - (blocks[i - 1][1] if i else 0)) * (0.5 if i else 1))
        right = blocks[j][1] + min(air, ((blocks[j + 1][0] if j + 1 < len(blocks) else cols) - blocks[j][1]) * (0.5 if j + 1 < len(blocks) else 1))
        same = abs(left - x0) < 2 and abs(right - x1) < 2
        x0, x1, wide = left, right, True
        if same:
            break
    # some air above and below, half of what is free at most
    count = ink[:, _span(x0, x1, cols)].sum(axis=1)
    over = _between(count, text[first - 1][1], top) if first else 0
    under = _between(count, low, text[last + 1][0]) if last + 1 < len(text) else rows
    want = max(LEAST * h - (low - top), 0.0) / 2 + air
    y0, y1 = max(top - want, over), min(low + want, under)
    # whole cards: as far as the line between them
    span = _span(x0, x1, cols)
    if (cut := _border(a, text[first - 1][1] if first else 0, top, span, up=True)) is not None and top - cut < h:
        y0 = cut
    if (cut := _border(a, low, text[last + 1][0] if last + 1 < len(text) else rows, span, up=False)) is not None and cut - low < h:
        y1 = cut
    free = LEAST * asked - (x1 - x0)                         # a lone icon: with the empty space around it
    if free > 0:
        before, after = (blocks[i - 1][1] if i else 0), (blocks[j + 1][0] if j + 1 < len(blocks) else cols)
        give = min(free, max(after - x1, 0) + max(x0 - before, 0))
        to_right = min(max(after - x1, 0), max(give / 2, give - max(x0 - before, 0)))
        x0, x1 = x0 - (give - to_right), x1 + to_right
    return _uncut(ink, min(x0, x), min(y0, y), max(x1, x), max(y1, y))


def _uncut(ink, x0: float, y0: float, x1: float, y1: float) -> tuple[float, float, float, float]:
    """The box with the sides that still go through a word moved out to the next clear place."""
    import numpy as np

    rows, cols = ink.shape

    def clear(busy, at: float, way: int) -> float:
        """The first place from `at` on, going out, with nothing on it (the edge of the picture if there is none)."""
        n, i = len(busy), int(round(at))
        while 0 < i < n and busy[max(i - 1, 0):i + 1].any():
            i += way
        return float(i) if i != int(round(at)) else at

    for _ in range(3):
        was = (x0, y0, x1, y1)
        across = ink[_span(y0, y1, rows)].any(axis=0)
        x0, x1 = clear(across, x0, -1), clear(across, x1, 1)
        span = _span(x0, x1, cols)
        near = ink[_span(y0 - 0.1 * rows, y1 + 0.1 * rows, rows), span]
        busy = np.zeros(rows, dtype=bool)
        for a, b in _runs(near.any(axis=0), 0.02 * cols):                 # word by word: a small one counts as much as a long line
            count = ink[:, span.start + a:span.start + b].sum(axis=1)
            busy |= count > np.maximum(0.28 * _peak(count, max(round(0.012 * max(rows, cols)), 3)), 1)
        y0, y1 = clear(busy, y0, -1), clear(busy, y1, 1)
        if was == (x0, y0, x1, y1):
            break
    return x0, y0, x1, y1


def _font(ink, top: int, low: int, x0: float, x1: float) -> float:
    """The font size, in pixels of the picture, of the largest line of the widest thing written between two heights."""
    span = _span(x0, x1, ink.shape[1])
    band = ink[top:low, span]
    blocks = _runs(band.any(axis=0), max(min(0.8 * (low - top), 0.03 * ink.shape[1]), 6))
    if not blocks:
        return (low - top) / LETTERS
    a, b = max(blocks, key=lambda r: r[1] - r[0])
    count = band[:, a:b].sum(axis=1)
    return max((m - n for n, m in _runs(count > 0.28 * count.max(), 1)), default=low - top) / LETTERS


def _crossed(a, top: int, low: int, span: slice) -> list[tuple[int, int]]:
    """The heights, from top to low, where a line crosses (the edge of a card, a rule), however pale."""
    import numpy as np

    lo = max(top - 1, 0)
    step = np.abs(np.diff(a[lo:low, span], axis=0)) > 3
    n = max(round(0.3 * step.shape[1]), 8)
    if not len(step) or step.shape[1] <= n:
        return []
    sums = np.cumsum(np.pad(step, ((0, 0), (1, 0))), axis=1, dtype=np.int32)
    return [(lo + p, lo + q) for p, q in _runs((sums[:, n:] - sums[:, :-n] == n).any(axis=1), 5)]


def _border(a, top: int, low: int, span: slice, up: bool) -> float | None:
    """Where to cut in the empty space from top to low when lines cross it (the edges of two cards, a rule): between
    the edge of the card that is taken and the next one; None without them."""
    marks = _crossed(a, top, low, span) if low - top >= 3 else []
    if not marks:
        return None
    if up:
        mine, other = marks[-1][0], (marks[-2][1] + 1 if len(marks) > 1 else top)
    else:
        mine, other = marks[0][1] + 1, (marks[1][0] if len(marks) > 1 else low)
    return min(max((mine + other) / 2 if len(marks) > 1 else mine + (-2 if up else 2), top), low)


def _tied(part, lines: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The lines, those that something stands across (a switch or an icon beside two of them) as one."""
    out = [lines[0]]
    for a, b in lines[1:]:
        top, low = out[-1][1], a
        gap = part[top:low]
        across = gap.mean(axis=0) > 0.7 if low - top >= 2 else None
        if across is not None and across.any():
            tall = 3 * (b - out[-1][0])                  # (the side of a card goes on much further)
            border = part[max(top - tall, 0):low + tall, across].mean(axis=0) > 0.8
            if (~border).sum() >= 1 and gap.any(axis=1).all():
                out[-1] = (out[-1][0], b)
                continue
        out.append((a, b))
    return out


# ── what has no lines ────────────────────────────────────────────────────────
def _quiet_box(a, x: float, y: float, w: float, h: float):
    """The box around a point, each side on the quietest line within a fourth of its size; the point stays inside."""
    import numpy as np

    rows, cols = a.shape
    bx, by, bw, bh = around(x / cols, y / rows, w / cols, h / rows)
    x0, y0, x1, y1 = bx * cols, by * rows, (bx + bw) * cols, (by + bh) * rows

    def side(lines, at: float, far: float, low: float, high: float, n: int) -> float:
        if at <= 1 or at >= n - 1:
            return min(max(at, 0.0), float(n))
        lo, hi = max(int(max(at - far, low)), 1), min(int(min(at + far, high)), n - 1)
        if hi <= lo:
            return at
        busy = np.abs(np.diff(lines[lo:hi + 1], axis=1)).max(axis=1)
        return float(lo + int((np.maximum(busy - 7.0, 0) / 255 + 0.15 * np.abs(np.arange(lo, hi + 1) - at) / max(far, 1)).argmin()))

    across, down = a[:, _span(x0, x1, cols)], a[_span(y0, y1, rows), :].T
    return (side(down, x0, 0.25 * (x1 - x0), 0, x, cols), side(across, y0, 0.25 * (y1 - y0), 0, y, rows),
            side(down, x1, 0.25 * (x1 - x0), x, cols, cols), side(across, y1, 0.25 * (y1 - y0), y, rows, rows))

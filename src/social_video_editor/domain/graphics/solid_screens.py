"""`code` and `screen` with volume: a computer on a desk where the lines are typed, and a device in a room whose
important part comes out of it. The flat drawings (screens.py) stay for decor.style: flat, and as a base for packs."""
from __future__ import annotations

import math
import re

from ..models import PlanError
from ..text_units import whole
from . import kit, motion, props, region, screens
from .canvas import Canvas, saved
from .colors import mix
from .links import wordless
from .paths import circle, poly, rect, round_rect
from .props import Heading, Placed, legible, on, place_on, slab, tone

KEYBOARD = ("1234567890-=", "qwertyuiop[]", "asdfghjkl;'\\", "zxcvbnm,./_~")
KEY_PAGE = (1300.0, 430.0)                 # the flat page the keyboard is drawn on
KEY, KEY_H = 92.0, 58.0
RESULTS = {"ok": "ok", "error": "error", "none": "none", "true": "ok", "false": "none", "-": "none"}
_ERRORS = r"(?:errors?|errores|fail(?:s|ed|ures?|ing)?|fallos?|fallas?|fallid[oa]s?|problems?|problemas?)"
# "0 failed", "no errors found", "errors: 0", "sin errores", "ningún error": nothing went wrong
HARMLESS = re.compile(rf"\b(?:0|no|zero|without|sin|cero|ning[uú]n[oa]?)\s+(?:(?:any|un|hubo|se encontraron|se encontró|known|new)\s+)?{_ERRORS}\b|\b{_ERRORS}\s*[:=]\s*(?:0|none|ninguno)\b", re.IGNORECASE)
WRONG = re.compile(rf"\b(?:{_ERRORS}|falló|fallaron|fatal|denied|denegad[oa]s?|not found|no encontrad[oa]s?|no (?:se )?(?:encontró|encontraron|pudo|pudieron|existe)|"
                   r"invalid|inválid[oa]s?|refused|rechazad[oa]s?|traceback|exception|excepción|panic|cannot|can't|could not|couldn't|unable to|no such file)\b", re.IGNORECASE)
DOUBT = re.compile(r"\b(?:not|never|isn't|aren't|wasn't|nunca|no)\s", re.IGNORECASE)
RIGHT = re.compile(r"\b(?:ok|okay|done|success|successful|successfully|succeeded|pass|passed|passes|ready|completed?|finished|installed|updated|up to date|all good|"
                   r"listo|lista|listos|listas|éxito|correct[oa]s?|correctamente|complet(?:o|a|ado|ada)|terminad[oa]|instalad[oa]s?|actualizad[oa]s?|aprobad[oa]s?|todo bien)\b|[✓✔✅]", re.IGNORECASE)


def verdict(output: list[str]) -> str:
    """How a program says it went: "ok" or "error" when what it prints leaves no doubt, else "none"."""
    said = "\n".join(output)
    rest = HARMLESS.sub(" ", said)
    if WRONG.search(rest):
        return "error"
    if DOUBT.search(rest):
        return "none"
    return "ok" if rest != said or RIGHT.search(rest) else "none"


def key_box(ch: str) -> tuple[float, float, float, float]:
    """Where the key of a character is on the page of the keyboard."""
    ch = {'"': "'", ":": ";", "$": "4", "(": "9", ")": "0", "*": "8", "|": "\\", "&": "7", "+": "=", "?": "/", "!": "1", "#": "3",
          "%": "5", "@": "2", "{": "[", "}": "]", "<": ",", ">": "."}.get(ch, ch.lower())
    if ch == " ":
        return 370, 44 + 4 * 70, 520, KEY_H
    for r, row in enumerate(KEYBOARD):
        if ch in row:
            return 62 + 16 * r + row.index(ch) * 98, 44 + r * 70, KEY, KEY_H
    return 62 + (ord(ch[:1] or "a") * 7 % 12) * 98, 44, KEY, KEY_H


@props.solid("code", flat=screens.Code)
class Code(Placed, screens.Code):
    """A computer on a desk. The first line is already there, the others are typed on its keyboard one by one,
    what the program answers is printed, the marked line comes out of the screen and the room takes the light of the
    screen when it is done. A shell (`lang` empty, bash, zsh…) gets a prompt before each line; any other language gets
    line numbers, and its output on a slip of paper.

    lines="npm install; npm run build" (or `text` with line breaks) · lang (bash, python, js…) ·
    prompt ("$" in a shell) · output (what it prints; lines like `lines`) · highlight (line number or
    words of a line) · result (ok, error, none: the coin with a check or a cross; default: only when the output
    leaves no doubt) · file (name on the window bar) · title · color ·
    becomes (in an editor: the code it turns into, written like `lines`: the words that stay travel to their new place and
    what is new shines; output and highlight are then those of the new code) · becomes_at (the second when it does)
    """

    def layout(self) -> None:
        st, sp, px = self.st, self.spec, self.st.px
        self._read()
        asked = "" if sp.get("result") is None else str(sp["result"]).strip().lower()
        if asked and asked not in RESULTS:
            raise PlanError(f"Graphic 'code': result '{sp['result']}' is not one of ok, error, none")
        self.result = RESULTS[asked] if asked else verdict(self.output)
        x0, y0, x1, y1 = st.safe
        wide = st.W > 1.4 * st.H
        title = sp.get("title")
        # the title beside the computer (a wide frame) or over it
        self.deck_h = px(250 if st.vertical else 176)
        low = y1 - (px(196) if st.vertical else px(62))                   # where the screen ends and the keyboard starts
        if wide and title:
            col = st.safe_w * 0.285
            self.head = Heading(st, title, px(86), x0, y0 + px(26), col, 5)
            left, right, top = x0 + col + px(64), x1 + px(24), y0 + px(4)
        else:
            self.head = Heading(st, title, px(92 if st.vertical else 62), x0, y0, st.safe_w, 2)
            half = min(st.safe_w * (1.0 if st.vertical else 0.78), px(1300)) / 2 + px(6)
            left, right, top = st.center[0] - half, st.center[0] + half, self.head.bottom + (px(18) if self.head.rows else px(8))
        self.outer = (left, top, right - left, low - top)
        self.title_rows = self.head.rows
        self.bezel = px(20)
        self.bar_h = px(62)
        self.win = (left + self.bezel, top + self.bezel, right - left - 2 * self.bezel, low - top - 2 * self.bezel)
        wx, wy, ww, wh = self.win
        self.pad = px(30)
        inner_x0 = max(wx + self.pad, x0 + px(4))
        inner = min(wx + ww - self.pad, x1 - px(4)) - inner_x0
        # the letters: as large as the longest line and the number of lines allow; long lines wrap before they get small
        gut = 62.0 * (len(str(max(len(self.code), len(self.typed_code)))) + 1.4) if not self.prompt else st.measure(self.prompt + " ", "mono", 100)
        panel = bool(self.output) and not self.inline_out
        widest = max([st.measure(row, "mono", 100) for row in self.code + self.typed_code + (self.output if self.inline_out else [])] + [600.0])
        size = max(min(100 * inner / (widest + gut), px(94 if st.vertical else 74)), px(52 if st.vertical else 34))
        room = wh - self.bar_h - 1.4 * self.pad
        while True:
            cols = max(int((inner - gut * size / 100) / max(st.measure("M" * 20, "mono", size) / 20, 1e-6) + 0.02), 8)
            self.out_rows = [part for row in self.output for part in screens._wrap_text(row, cols if self.inline_out else cols + 2)]
            rows = self._wrap_rows(cols) + (len(self.out_rows) + 0.35 if self.inline_out else 0) + (1 if self.shell else 0.2)
            self.panel_h = (len(self.out_rows) + 0.75) * size * 1.5 if panel else 0.0
            covered = max(self.panel_h - (y1 - low) + px(16), 0.0) if panel else 0.0
            if rows * size * 1.55 <= room - covered or size <= px(15):
                break
            size *= 0.94
        self.size, self.gutter = size, gut * size / 100
        self.lh = min(max((room - covered) / max(rows, 1), size * 1.55), size * 1.85)       # few lines breathe
        self.text_x = inner_x0
        self.panel_box = (wx + ww * 0.09, y1 - self.panel_h, ww * 0.82, self.panel_h) if panel else None
        self.block = (st.safe_w, min(y1 - y0, st.safe_h * 0.93)) if size > px(15) else (st.safe_w * 2, 0)
        # the keyboard, in perspective in front of the screen
        cx, grow = left + (right - left) / 2, px(48 if st.vertical else 120)
        self.deck = [(left, low), (right, low), (cx + (right - left) / 2 + grow, low + self.deck_h), (cx - (right - left) / 2 - grow, low + self.deck_h)]
        self.horizon = low - px(120 if st.vertical else 110)
        self.lamp_x, self.shelf = cx, y0 + 0.40 * (low - y0) if st.vertical else self.horizon - px(70)
        self._plan()

    def _plan(self) -> None:
        """When each thing happens: the longer the graphic, the calmer the typing and the more it is spread."""
        dur, typed, n = self.dur, self.typed_code, len(self.typed_code)
        done = 0 if n > 1 else int(len(typed[0]) * 0.4)               # the first line is there from the first frame
        rest = sum(len(row) for row in typed[1:]) if n > 1 else len(typed[0]) - done
        budget = min(max(rest * 0.062, 0.35), 0.38 * dur if self.output or self.hi is not None else 0.6 * dur)
        if n > 1:
            budget = min(max(budget, min(rest * 0.09, 0.3 * dur)), 0.42 * dur)
        gap = min(0.16, 0.12 * dur / n)
        budget = self._typing_room(budget, n * gap)
        self.cps = max(rest, 1) / budget
        self.line_t, t = [], 0.0
        for i, row in enumerate(typed):
            if i == 0:
                self.line_t.append(-(len(row) if n > 1 else done) / self.cps)
                t = self.line_t[0] + len(row) / self.cps + gap
            else:
                self.line_t.append(t)
                t += len(row) / self.cps + (gap if row.strip() else gap * 0.3)
        self.typed = t
        t = self._plan_change(t)
        end = max(0.80 * dur - 0.25, t + 0.1)
        self.out_t = props.spread(len(self.out_rows), t + min(0.16, 0.05 * dur), end, max(0.42, 0.06 * dur))
        self.mark_t = max((self.out_t[-1] if self.out_t else t) + min(0.24, 0.07 * dur), 0.3 * dur)
        self.wipe = min(0.18, 0.05 * dur)
        self.done_t = self.mark_t + (self.wipe + min(max(0.25, 0.04 * dur), 0.07 * dur) if self.hi is not None else 0.0)
        self.settle = self.done_t + 0.95

    def focus(self) -> tuple[float, float]:
        x, y, w, h = self.win
        if self.hi is None:
            return x + w / 2, y + h / 2
        return x + w / 2, self._row_y(self.first_row[self.hi])

    def shines(self) -> float:
        return self.mark_t

    def _row_y(self, row: float) -> float:
        return self.win[1] + self.bar_h + self.pad * 0.75 + self.size * 0.95 + row * self.lh

    # ── the computer ─────────────────────────────────────────────────────────
    def _computer(self, cv: Canvas) -> None:
        """What never changes: the keyboard, the lid and the empty window."""
        st, c, p, px = self.st, self.st.theme["colors"], tone(self.st), self.st.px
        x, y, w, h = self.outer
        tl, tr, br, bl = self.deck
        props.contact(cv, st, (bl[0] + br[0]) / 2, br[1] + px(14), (br[0] - bl[0]) * 0.60, 0.75, 0.10)
        thick = px(20)
        front = poly([bl, br, (br[0] - px(14), br[1] + thick), (bl[0] + px(14), bl[1] + thick)])
        cv.fill_linear(front, (bl[0], 0), (br[0], 0), [(0, mix(p.metal, "#FFFFFF", 0.25), 1), (0.5, mix(p.metal, p.shadow, 0.2), 1), (1, mix(p.metal, p.shadow, 0.5), 1)])
        top = poly(self.deck)
        cv.fill_linear(top, tl, bl, [(0, mix(p.metal, p.shadow, 0.55), 1), (0.25, mix(p.metal, p.shadow, 0.12), 1), (1, mix(p.metal, "#FFFFFF", 0.14), 1)])
        props.inked(cv, st, front)
        props.inked(cv, st, top)
        caps = mix(p.screen, p.metal, 0.16)

        def keys(page: Canvas) -> None:
            page.fill(round_rect(38, 24, 1224, 380, 16), p.screen, 0.55)
            for r, row in enumerate(KEYBOARD):
                for i in range(len(row)):
                    kx, ky = 62 + 16 * r + i * 98, 44 + r * 70
                    page.fill(round_rect(kx, ky, KEY - (16 * r if i == 11 else 0), KEY_H, 10), mix(caps, p.shadow, 0.55))
                    page.fill(round_rect(kx, ky - 4, KEY - (16 * r if i == 11 else 0), KEY_H - 6, 10), caps)
                    if i < 11:
                        page.fill(rect(kx + 34, ky + 20, 18, 6), p.on_screen, 0.42)
            for kx, kw in ((62, 292), (370, 520), (906, 330)):
                page.fill(round_rect(kx, 324, kw, KEY_H, 10), mix(caps, p.shadow, 0.55))
                page.fill(round_rect(kx, 320, kw, KEY_H - 6, 10), caps)

        place_on(cv, self.deck, *KEY_PAGE, keys)
        slab(cv, st, x, y, w, h, px(26), mix(p.metal, p.shadow, 0.16), px(30), shadow=0.0)
        cv.fill(round_rect(x + px(5), y + px(5), w - px(10), h - px(10), px(26)), mix(p.screen, "#000000", 0.35))
        wx, wy, ww, wh = self.win
        r = px(16)
        cv.fill_linear(round_rect(wx, wy, ww, wh, r), (wx, wy), (wx + ww * 0.3, wy + wh), [(0, mix(p.screen, self.color, 0.09), 1), (0.6, p.screen, 1), (1, p.screen, 1)])
        with saved(cv):
            cv.clip(round_rect(wx, wy, ww, wh, r))
            cv.fill(rect(wx, wy, ww, self.bar_h), mix(p.screen, p.on_screen, 0.13))
            cv.fill(rect(wx, wy + self.bar_h - px(3), ww, px(3)), "#000000", 0.35)
        for i, dot in enumerate((c["alert"], c["metal"], self.color)):
            cv.fill(circle(wx + px(38) + i * px(34), wy + self.bar_h / 2, px(11)), dot)
        name = props.shortened(st, self.file, "label", px(30), ww * 0.6)
        kit.text(cv, st, name, wx + ww / 2, wy + self.bar_h / 2 + px(10.5), "label", px(30), mix(p.on_screen, p.screen, 0.32), "center")
        cv.fill(rect(x + w * 0.36, y + h - px(5), w * 0.28, px(9)), mix(p.metal, p.shadow, 0.6))        # the hinge

    def _tone(self, kind: str) -> tuple[str, float]:
        c, p = self.st.theme["colors"], tone(self.st)
        pick = {"comment": c["muted"], "string": mix(c["ghost_b"], "#FFFFFF", 0.25), "number": c["metal"], "flag": mix(c["ghost_a"], "#FFFFFF", 0.35),
                "keyword": self.color, "command": self.color}.get(kind)
        return (legible(pick, p.screen, p.on_screen, 4.0) if pick else p.on_screen), 1.0

    def draw(self, cv: Canvas, t: float) -> None:
        st, px = self.st, self.st.px
        x, y, w, h = self.outer
        ready = motion.ease_out(motion.progress(t, self.done_t, 0.5))
        lamp = 0.30 + 0.05 * props.sway(st, t) + 0.30 * ready
        props.lit(cv, st, x + w / 2, y + h * 0.45, max(w, h) * 0.7, self.color, lamp * 0.62)
        props.lit(cv, st, x + w / 2, self.deck[2][1] + px(30), w * 0.72, self.color, lamp, 0.24)
        self.head.draw(cv, t)
        cv.kept("computer", self._computer)
        self._keys(cv, t, ready)
        self._body(cv, t)
        if self.panel_box:
            self._panel(cv, t)
        self._result(cv, t)

    def _typing(self, t: float) -> list[tuple[str, float]]:
        """The characters struck lately, with how much of the blow is left."""
        out = []
        for row, start in zip(self.typed_code, self.line_t):
            n = (t - start) * self.cps
            for i in range(max(int(n) - 2, 0), min(int(n) + 1, len(row))):
                since = (n - i) / self.cps
                if 0 <= since < 0.13 and i / self.cps + start >= -0.05:
                    out.append((row[i], 1 - since / 0.13))
        return out

    def _keys(self, cv: Canvas, t: float, ready: float) -> None:
        st, p = self.st, tone(self.st)
        struck = self._typing(t)

        def light(page: Canvas) -> None:
            page.clip(round_rect(38, 24, 1224, 380, 16))
            at = -300 + 1900 * (motion.loop(t) if props.alive(st) else 0.4)           # a wave of light under the keys
            page.fill_linear(rect(at - 260, 24, 520, 380), (at - 260, 0), (at + 260, 0),
                             [(0, self.color, 0), (0.5, self.color, 0.16 + 0.2 * ready), (1, self.color, 0)])
            for ch, left in struck:
                kx, ky, kw, kh = key_box(ch)
                page.fill(round_rect(kx - 7, ky - 7, kw + 14, kh + 14, 14), self.color, 0.45 * left)
                page.fill(round_rect(kx, ky + 3, kw, kh - 6, 10), mix(p.screen, self.color, 0.35 + 0.65 * left))

        place_on(cv, self.deck, *KEY_PAGE, light)

    def _body(self, cv: Canvas, t: float) -> None:
        st, p, px = self.st, tone(self.st), self.st.px
        left, tx = self.text_x, self.text_x + self.gutter
        bright = self._tone("keyword")[0]
        quiet = mix(p.on_screen, p.screen, 0.5)
        page, line_t = self._page(t)
        digits = len(str(max(len(self.code), len(self.typed_code))))
        cursor, moving = None, self.change_t <= t < self.changed
        self._news(cv, t, tx, self._row_y)
        for i, (row, start, parts, at) in enumerate(zip(page.code, line_t, page.wrapped, page.first_row)):
            ly = self._row_y(at)
            marked = motion.progress(t, self.mark_t, self.wipe) if self.hi == i else 0.0
            if marked >= 1:                                          # painted from side to side: then it comes out
                self._raised(cv, t, i, props.spring(t, self.mark_t + self.wipe, 0.55))
                continue
            if self.prompt:
                if t >= start - 0.12:
                    cv.text(self.prompt, left, ly, "mono", self.size, bright)
            else:
                cv.text(str(i + 1).rjust(digits), left, ly, "mono", self.size, quiet)
            if t < start or moving:
                continue
            n = whole(row, min(len(row), int((t - start) * self.cps + 1e-6)))
            end, last = tx, ly
            for k, (a, b) in enumerate(parts):
                if n <= a and k:
                    break
                ind = st.measure(" " * screens.continuation_indent(row, self.cols), "mono", self.size) if k else 0.0
                last = ly + k * self.lh
                end = self._typed_line(cv, row, tx + ind, last, a, min(n, b))
            if marked > 0:
                with saved(cv):
                    cv.clip(rect(self.win[0], ly - 2 * self.lh, self.win[2] * motion.ease_in_out(marked), (len(parts) + 3) * self.lh))
                    self._raised(cv, t, i, 0.0)
            if n < len(row) or i == len(page.code) - 1 or t < line_t[i + 1]:
                cursor = (end, last, n < len(row))
        if moving:
            self._changing(cv, t, tx, self._row_y)
        wx, wy, ww, wh = self.win
        floor = min(wy + wh - self.pad * 0.3, self.panel_box[1] - px(30) if self.panel_box else math.inf)
        if not self.prompt:                                          # an editor numbers its empty lines too
            k = page.rows
            while self._row_y(k) < floor:
                cv.text(str(len(page.code) + k - page.rows + 1).rjust(digits), left, self._row_y(k), "mono", self.size, quiet, 0.45)
                k += 1
        base = self.code_rows + 0.2
        if self.inline_out:
            for i, (row, start) in enumerate(zip(self.out_rows, self.out_t)):
                if t >= start:
                    oy = self._row_y(base + i)
                    flash = 1 - motion.progress(t, start, 0.45)
                    if flash > 0:                                    # the line that was just printed glows
                        cv.fill_linear(rect(wx, oy - self.size * 1.0, ww, self.lh * 0.94), (wx, 0), (wx + ww, 0),
                                       [(0, self.color, 0.34 * flash), (1, self.color, 0)])
                    kit.text(cv, st, row, tx, oy, "mono", self.size, mix(p.on_screen, p.screen, 0.14), p=motion.clamp01((t - start) / 0.12 + 0.3))
        if t >= self.typed and self.prompt and self.shell and (not self.out_rows or t >= self.out_t[-1] + 0.12):
            ny = self._row_y(base + len(self.out_rows) + 0.1 if self.inline_out else self.code_rows)     # it waits for the next command
            if ny < wy + wh:
                cv.text(self.prompt, left, ny, "mono", self.size, bright)
                cursor = (tx, ny, False)
        if cursor:
            cxp, cyp, typing = cursor
            if typing or not props.alive(st) or (motion.loop(t) * 4) % 1 < 0.55:
                cv.fill(rect(cxp + px(3), cyp - self.size * 0.82, self.size * 0.55, self.size), bright, 0.95)

    def _raised(self, cv: Canvas, t: float, i: int, p: float) -> None:
        """The marked line, out of the screen on a plate of its own."""
        if wordless(cv):
            return
        st, px = self.st, self.st.px
        row, parts = self.code[i], self.wrapped[i]
        wx, _, ww, _ = self.win
        ly = self._row_y(self.first_row[i])
        depth = px(24) * p
        x, y, w, h = wx + self.pad * 0.3, ly - self.size * 0.34 - self.lh * 0.48, ww - self.pad * 0.6, self.lh * (len(parts) - 0.04)
        ox, oy = -px(8) * p, px(4) * p
        slab(cv, st, x + ox, y + oy, w, h, depth, self.color, px(12), lift=px(20) * p, shadow=0.5 * min(p, 1.0), ink_name=self.ink,
             shake=motion.shake(t - self.mark_t - 0.15))
        words = on(st, self.color)
        sign = self.prompt or str(i + 1).rjust(len(str(len(self.code))))
        cv.text(sign, self.text_x + ox, ly + oy, "mono", self.size, words, 0.62)
        for k, (a, b) in enumerate(parts):
            ind = st.measure(" " * screens.continuation_indent(row, self.cols), "mono", self.size) if k else 0.0
            at = self.text_x + self.gutter + ind + ox
            for dx in (0.0, px(0.9)):                              # a little bolder than the rest
                cv.text(row[a:b], at + dx, ly + oy + k * self.lh, "mono", self.size, words)

    def _panel(self, cv: Canvas, t: float) -> None:
        """What an editor's program prints: a slip of paper that comes out of the screen."""
        st, c, px = self.st, self.st.theme["colors"], self.st.px
        p = props.spring(t, self.out_t[0] - 0.12, 0.5)
        if p <= 0 or wordless(cv):
            return
        x, y, w, h = self.panel_box
        up = (1 - p) * px(70)
        with kit.tilted(cv, kit.box_tilt(st, 1), x + w / 2, y + h / 2, 0.86 + 0.14 * p):
            slab(cv, st, x, y + up, w, h, px(16), c["paper"], px(12), lift=px(22), shadow=0.5)
            cv.fill(round_rect(x + px(14), y + up + px(14), px(12), h - px(28), px(6)), self.color)
            for i, (row, start) in enumerate(zip(self.out_rows, self.out_t)):
                if t >= start - 0.05:
                    kit.text(cv, st, row, x + px(52), y + up + h / 2 + ((i - len(self.out_rows) / 2 + 0.5) * 1.5 + 0.34) * self.size, "mono", self.size, on(st, c["paper"]), p=motion.clamp01((t - start) / 0.12 + 0.4))

    def _result(self, cv: Canvas, t: float) -> None:
        """How it went: a coin that lands on the corner of the screen (when it is known), and somebody on the desk who
        celebrates it, or is sorry."""
        st, c, px = self.st, self.st.theme["colors"], self.st.px
        x, y, w, _ = self.outer
        cx, cy, r = x + w - px(34), y + px(6), px(56 if st.vertical else 50)
        wrong, since = self.result == "error", t - self.done_t
        if since > -0.05 and self.result != "none":
            fall = props.spring(t, self.done_t - 0.05, 0.5)
            props.shock(cv, st, cx, cy, since - 0.1, r * 2.4, self.color)
            coin(cv, st, cx, cy - (1 - fall) * px(150), r, c["alert"] if wrong else self.color, "cross" if wrong else "check",
                 motion.ease_out(motion.progress(since, 0.1, 0.25)))
            if not wrong:
                props.bits(cv, st, cx, cy, since - 0.1, px(210), props.many(st, self.color), seed=3)
        # the one who watches: it leans to the screen while the lines are typed and jumps when it is over
        at = (st.W - px(178), st.H * 0.975, px(218)) if st.vertical else (
            (st.safe[0] + st.safe_w * 0.13, st.H * 0.89, px(250)) if self.head.rows and self.head.width < st.safe_w * 0.5 else None)
        if at is None or (not st.vertical and self.head.bottom > at[1] - at[2]):
            return
        typing = 1.0 if t < self.typed else 0.0
        if wrong and since > 0:                                        # it lowers its head
            return props.standee(cv, st, "robot", *at, self.color, t, active=-1.0, turn=4 * props.ring(t, self.done_t, 0.9, 3) - 4 * motion.ease_out(motion.progress(t, self.done_t, 0.4)),
                                 squash=0.05 * motion.ease_out(motion.progress(t, self.done_t, 0.4)) + 0.006 * props.sway(st, t, 0.2))
        jump = abs(math.sin(math.pi * min(max(since, 0) / 0.42, 2.0))) * (1.0 if since < 0.42 else 0.4) if 0 <= since < 0.84 else 0.0
        props.standee(cv, st, "robot", at[0], at[1], at[2], self.color, t, active=motion.shake(since), turn=-5 * typing + 2.5 * props.sway(st, t),
                      hop=jump * px(90), squash=0.10 * props.ring(t, self.done_t + 0.42, 0.5) + 0.012 * props.sway(st, t, 0.2, 2))

    def _marker(self, cv: Canvas, t: float) -> None:
        """(the coin takes its place)"""

    def sounds(self):
        keys = [("keystroke", s + k / self.cps) for row, s in zip(self.typed_code, self.line_t) for k in range(0, len(row), 3)]
        return [("whoosh", 0.0), *((name, at) for name, at in keys if at >= 0), *([("whoosh", self.change_t)] if self.becomes else []), *([("pop", self.mark_t)] if self.hi is not None else []),
                *([("pop", self.done_t + 0.1)] if self.result != "none" else [])]


def coin(cv: Canvas, st, x: float, y: float, r: float, color: str, mark: str, p: float = 1.0) -> None:
    """A thick token with a check, a cross or a short text (a number) on it."""
    dx, dy = r * 0.30 * props.SIDE, -r * 0.30 * props.RISE
    if props.printed(st):
        props.dots(cv, st, circle(x + r * 0.18, y + r * 0.24, r), 0.8)
    else:
        cv.fill(circle(x + r * 0.12, y + r * 0.2, r * 1.04), tone(st).shadow, 0.28)
    dark = mix(color, tone(st).shadow, 0.5)
    n = 5
    if props.line(st) > 0:
        for f in (1.0, 0.0):
            cv.stroke(circle(x + dx * f, y + dy * f, r), st.theme["colors"]["ink"], 2 * props.line(st))
    for i in range(n, 0, -1):
        cv.fill(circle(x + dx * i / n, y + dy * i / n, r), dark)
    cv.fill_linear(circle(x, y, r), (x - r, y - r), (x + r, y + r), [(0, mix(color, "#FFFFFF", 0.35), 1), (0.5, color, 1), (1, mix(color, tone(st).shadow, 0.12), 1)])
    cv.stroke(circle(x, y, r * 0.82), mix(color, tone(st).shadow, 0.3), r * 0.05, 0.8)
    if mark in ("check", "cross"):
        kit.draw_element(mark, cv, st, x, y, 0.0, color=on(st, color), size=r * 0.95, p=p)
    else:
        size = kit.fit_size(st, mark, "number", r * 1.12, r * 1.3)
        kit.text(cv, st, mark, x, y + size * 0.36, "number", size, on(st, color), "center", p=p)


@props.solid("screen", flat=screens.Screen)
class Screen(Placed, screens.Screen):
    """A screenshot on a real device in a room: the marker flies to the part that matters and touches it, that part
    lights up, comes out of the screen as a thick plate and is read large. What comes out is whole lines and whole
    blocks of what is written there (the whole row, with its switch, when it is still read well), never half a word;
    running text comes out in its full width. When the row ends in a switch or a button, the marker taps it.

    image (file, relative to the project like a photo) · focus_x, focus_y (0-1: where to look; default
    the middle) · zoom (how much closer; default 2.2) · frame (browser, phone, window, none; default by
    the picture's shape) · url (browser bar) · label (a note under the plate) · title · source · color
    """

    def layout(self) -> None:
        st, sp, px = self.st, self.spec, self.st.px
        self._read()
        x0, y0, x1, y1 = st.safe
        wide, title = st.W > 1.4 * st.H, sp.get("title")
        tall = self.aspect < (0.95 if st.vertical else 0.9)
        self.loupe = "over" if tall == st.vertical else "beside" if tall else "below"
        self.bezel = {"phone": (px(20), px(20), px(20), px(20)), "none": (px(16), px(16), px(16), px(16))}.get(
            self.frame, (px(18), px(18 + (62 if self.frame == "browser" else 46)), px(18), px(18)))
        # where it is from: beside the label when it is short, else at the foot; `room`: for both, under the plate
        self.aside = self.loupe == "below" and bool(self.label) and st.measure(self.source, "label", px(30)) <= 0.36 * st.safe_w and bool(self.source)
        self.credit, self.credit_size = props.whole(st, self.source, "label", px(30), (1.0 if st.vertical else 0.27) * st.safe_w, 2 if st.vertical else 4)
        rows = 1.2 * self.credit_size * len(self.credit) if st.vertical and not self.aside else 0.0
        room = px(92) if self.label else px(16)
        if rows:
            room += rows + px(10) if self.loupe == "below" else max(rows - px(36), 0)
        if wide and title:
            col = st.safe_w * (0.28 if self.loupe == "over" else 0.31)
            self.head = Heading(st, title, px(86), x0, y0 + px(26), col, 5)
            left, top = x0 + col + px(56), y0
        else:
            self.head = Heading(st, title, px(92 if st.vertical else 62), x0, y0, st.safe_w, 2)
            left, top = x0, self.head.bottom + (px(26) if self.head.rows else px(14))
        self.title_rows = self.head.rows
        standing = self.frame in ("browser", "window")
        foot = px(96) if standing else px(44)                            # neck and foot of a monitor
        self.stand = standing
        if self.loupe == "below":
            deep = max(min((y1 - top) * 0.42, px(470)), px(260))          # what the plate and its label take
            fw, fh = self._fit(x1 - x0 + px(20), y1 - top - deep - px(44))
            fx, fy = (x0 + x1) / 2 - fw / 2, top
            area = (x0 + px(6), fy + fh + px(56), x1 - px(16), y1 - room)
            top += px(40) if not self.head.rows else 0
            aspect = min(max((area[2] - area[0]) / (area[3] - area[1]), 1.6), 3.2)
            self.horizon = fy + fh * 0.80
            self.base = min(fy + fh + px(150), y1)
        elif self.loupe == "beside":
            fw, fh = self._fit((x1 - left) * 0.40, y1 - top - foot)
            fx, fy = left, top
            area = (fx + fw + px(56), top + px(40), x1 - px(16), y1 - room - px(20))
            if not title:
                fx, area = x0 + st.safe_w * 0.07, (x0 + st.safe_w * 0.07 + fw + px(70), area[1], x1 - px(16), area[3])
            aspect = min(max((area[2] - area[0]) / (area[3] - area[1]), 1.1), 2.0)
            self.horizon, self.base = y1 - px(150), fy + fh + foot * 0.4
        else:
            fw, fh = self._fit(x1 - left + (0 if st.vertical else px(20)), y1 - top - foot)
            fx, fy = (left + x1) / 2 - fw / 2, top + max(y1 - top - foot - fh, 0) * 0.5
            free = left - px(30) if wide and title else x0 + px(4)
            area = (free, top + (px(30) if st.vertical else self.bezel[1] + px(8)), x1 - px(16), y1 - room)
            aspect = 1.9 if st.vertical else 2.1
            self.base = fy + fh + foot
            self.horizon = self.base - px(150 if st.vertical else 130)
        bl, bt, br, bb = self.bezel
        self.frame_box = (fx, fy, fw, fh)
        self.view = (fx + bl, fy + bt, fw - bl - br, fh - bt - bb)
        # the part: about 1/zoom² of the picture, in whole lines
        rw = min(math.sqrt(aspect / self.aspect) / self.zoom, 1.0)
        rh = min(rw * self.aspect / aspect, 1.0)
        gray, wide_room, high_room = st.gray(self.image), *self._room(area)
        self.region = region.clean(gray, self.fx, self.fy, rw, rh, (wide_room, high_room), px(34))
        self.control = region.control(gray, self.region, self.fy)
        self.plate = self._plate(area)
        self.block = (st.safe_w, min(max(fh, 0.6 * (y1 - y0)), 0.93 * st.safe_h))
        self.shelf, self.lamp_x = (y0 + 0.36 * (y1 - y0) if st.vertical else self.horizon - px(70)), fx + fw / 2
        d = self.dur
        self.ring_t = min(max(0.10 * d, 0.16), 0.6)                       # the marker touches the screen
        self.zoom_t = self.ring_t + min(max(0.09 * d, 0.14), 0.7)         # the part starts to come out
        self.zoom_dur = min(max(0.15 * d, 0.3), 0.8)
        self.out_t = self.zoom_t + self.zoom_dur
        self.label_t = self.out_t + min(0.12 * d, 0.7)
        self.tap_t = self.out_t + min(0.10 * d, 0.45)                      # the marker presses the switch of the part
        self.settle = min(self.label_t + 0.55, 0.97 * d)

    def _room(self, area: tuple[float, float, float, float]) -> tuple[float, float]:
        """The largest a part can be on its plate."""
        w, h = area[2] - area[0], area[3] - area[1]
        edges = 2 * self.st.px(12)
        if self.loupe == "over":                                         # the screen it came from still shows
            return min(w - edges, 0.94 * w), min(h - edges, 0.62 * h)
        return w - edges, h - edges

    def _plate(self, area: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        """Where the part ends up: as large as its place allows, centered on where it came from when it comes out
        over the screen."""
        edge = self.st.px(12)
        x, y, w, h = self._ring_rect(0.0)
        ax, ay, bx, by = area
        room = self._room(area)
        k = max(min(room[0] / w, room[1] / h), 0.5)
        w2, h2 = w * k + 2 * edge, h * k + 2 * edge
        if self.loupe == "over":
            cx, cy = x + w / 2, y + h / 2
        else:
            cx, cy = (ax + bx) / 2, ((ay + by) / 2 if self.loupe == "beside" else ay + h2 / 2)
        return min(max(cx - w2 / 2, ax), bx - w2), min(max(cy - h2 / 2, ay), max(by - h2, ay)), w2, h2

    def _image_box(self, t: float) -> tuple[float, float, float, float]:
        return self.view

    def focus(self) -> tuple[float, float]:
        x, y, w, h = self._ring_rect(self.settle)
        return x + w / 2, y + h / 2

    def shines(self) -> float:
        return self.ring_t + 0.05

    # ── the device ───────────────────────────────────────────────────────────
    def _device(self, cv: Canvas) -> None:
        st, c, p, px = self.st, self.st.theme["colors"], tone(self.st), self.st.px
        x, y, w, h = self.frame_box
        cx = x + w / 2
        body = mix(p.metal, p.shadow, 0.3)
        if self.stand:
            props.contact(cv, st, cx, self.base, w * 0.34, 0.8, 0.10)
            foot = w * 0.21
            for k, col in ((1, mix(body, p.shadow, 0.5)), (0, mix(body, "#FFFFFF", 0.12))):
                cv.fill(poly([(cx - foot, self.base + k * px(12)), (cx - foot * 0.8, self.base - px(34) + k * px(12)),
                              (cx + foot * 0.8, self.base - px(34) + k * px(12)), (cx + foot, self.base + k * px(12))]), col)
            neck = rect(cx - w * 0.055, y + h - px(6), w * 0.11, max(self.base - px(16) - y - h, 1))
            cv.fill_linear(neck, (cx - w * 0.055, 0), (cx + w * 0.055, 0), [(0, mix(body, "#FFFFFF", 0.3), 1), (0.5, body, 1), (1, mix(body, p.shadow, 0.6), 1)])
            cv.fill_linear(neck, (0, y + h), (0, y + h + px(50)), [(0, p.shadow, 0.55), (1, p.shadow, 0)])
            props.inked(cv, st, neck, 0.8)
        else:
            props.contact(cv, st, cx + px(14), y + h + px(4), w * 0.66, 0.8, 0.09)
        r = min(w, h) * 0.12 if self.frame == "phone" else px(10) if self.frame == "none" else px(24)
        color = c["paper"] if self.frame == "none" else body
        slab(cv, st, x, y, w, h, px(34 if self.frame == "phone" else 28), color, r, shadow=0.0)
        if self.frame != "none":
            cv.fill(round_rect(x + px(5), y + px(5), w - px(10), h - px(10), max(r - px(5), 0)), mix(p.screen, "#000000", 0.4))
        vx, vy, vw, vh = self.view
        if self.stand:
            bar = self.bezel[1]
            cv.fill(round_rect(vx, y + px(16), vw, bar, px(12)), mix(p.screen, p.on_screen, 0.15))
            by = y + px(16) + (bar - px(14)) / 2
            for i, dot in enumerate((c["alert"], c["metal"], self.color)):
                cv.fill(circle(vx + px(32) + i * px(32), by, px(10)), dot)
            if self.frame == "browser" and vw > px(330):
                cv.fill(round_rect(vx + px(130), by - px(22), vw - px(160), px(44), px(22)), mix(p.screen, p.on_screen, 0.9))
                url = props.shortened(st, self.url, "label", px(30), vw - px(240)) if self.url else ""
                cv.fill(circle(vx + px(156), by, px(7)), c["muted"])
                cv.text(url, vx + px(178), by + px(10.5), "label", px(30), on(st, mix(p.screen, p.on_screen, 0.9)), 0.8)
        elif self.frame == "phone":
            for a, b in ((0.18, 0.06), (0.28, 0.10)):                   # its buttons
                cv.fill(rect(x + w + px(34) * props.SIDE - px(2), y + h * a - px(18), px(7), h * b), mix(body, "#FFFFFF", 0.25))
        with saved(cv):
            cv.clip(round_rect(vx, vy, vw, vh, max(r - px(16), 0) if self.frame == "phone" else 0))
            cv.fill(rect(vx, vy, vw, vh), "#FFFFFF")
            cv.image(self.image, vx, vy, vw, vh)

    def draw(self, cv: Canvas, t: float) -> None:
        st, px = self.st, self.st.px
        x, y, w, h = self.frame_box
        props.lit(cv, st, x + w / 2, y + h / 2, max(w, h) * 0.66, self.color, 0.20 + 0.05 * props.sway(st, t))
        props.lit(cv, st, x + w / 2, self.base + px(20), w * 0.8, self.color, 0.30, 0.2)
        self.head.draw(cv, t)
        cv.kept("device", self._device)
        vx, vy, vw, vh = self.view
        screen = rect(vx, vy, vw, vh)
        out = motion.ease_in_out(motion.progress(t, self.zoom_t, self.zoom_dur))
        rx, ry, rw, rh = self._ring_rect(t)
        touched = motion.ease_out(motion.progress(t, self.ring_t, 0.3))
        if wordless(cv):                                                  # the part goes back to its place: only the screen is left
            out = touched = 0.0
        with saved(cv):
            cv.clip(screen)
            wake = motion.progress(t, 0.0, 0.5)                           # it has just been switched on
            if wake < 1:
                cv.fill(screen, "#FFFFFF", 0.22 * (1 - wake))
            props.gloss(cv, st, screen, vx, vy, vw, vh, motion.progress(t, 0.0, 0.8), 0.22)
            if touched > 0:                                               # everything but the part goes back
                veil, night = 0.55 * touched, tone(st).shadow if tone(st).light else "#05060A"
                for part in ((vx, vy, vw, ry - vy), (vx, ry + rh, vw, vy + vh - ry - rh), (vx, ry, rx - vx, rh), (rx + rw, ry, vx + vw - rx - rw, rh)):
                    if part[2] > 0 and part[3] > 0:
                        cv.fill(rect(*part), night, veil)
                props.shock(cv, st, rx + rw / 2, ry + rh / 2, t - self.ring_t, max(rw, rh) * 0.7, self.color)
        if touched > 0:
            m, r = px(5), px(10)
            cv.stroke(round_rect(rx - m, ry - m, rw + 2 * m, rh + 2 * m, r), tone(st).shadow, px(13), 0.5 * touched)
            cv.stroke(round_rect(rx - m, ry - m, rw + 2 * m, rh + 2 * m, r), self.color, px(7), touched)
        if out > 0:
            self._lifted(cv, t, out, (rx, ry, rw, rh))
        if not wordless(cv):
            self._pointer(cv, t, out)
        if self.source:
            x0, _, x1, y1 = st.safe
            if self.aside:                                                # on the other side of the label
                props.credit(cv, st, self.credit, self.credit_size, x1 - px(16), y1 - px(20), "right")
            else:
                props.credit(cv, st, self.credit, self.credit_size, x0, y1 + (px(26) if self.loupe == "over" and st.vertical else -px(4)))

    def _now(self, out: float) -> tuple[float, float, float, float]:
        """The plate on its way from the screen (0) to its place (1)."""
        a, b = self._ring_rect(0.0), self.plate
        return tuple(motion.lerp(p, q, out) for p, q in zip(a, b))

    def _lifted(self, cv: Canvas, t: float, out: float, ring) -> None:
        st, px, c = self.st, self.st.px, self.st.theme["colors"]
        rx, ry, rw, rh = ring
        x, y, w, h = self._now(out)
        rest = 1 - math.exp(-6 * max(t - self.out_t, 0)) if out >= 1 else 0.0
        y += px(5) * props.sway(st, t, 0.1) * rest                       # it floats
        if self.loupe != "over":                                         # the light it came out in
            quad = [(rx, ry + rh), (rx + rw, ry + rh), (x + w, y), (x, y)] if self.loupe == "below" else [(rx + rw, ry), (x, y), (x, y + h), (rx + rw, ry + rh)]
            a, b = ((0, ry + rh), (0, y)) if self.loupe == "below" else ((rx + rw, 0), (x, 0))
            cv.fill_linear(poly(quad), a, b, [(0, self.color, 0.42), (1, self.color, 0.10)])
        props.lit(cv, st, x + w / 2, y + h / 2, max(w, h) * 0.72, self.color, 0.30 * out)
        depth, edge = px(30) * out, px(12) * min(out * 2, 1.0)
        slab(cv, st, x, y, w, h, depth, self.color, px(16), lift=px(46) * out, shadow=0.55)
        page = round_rect(x + edge, y + edge, w - 2 * edge, h - 2 * edge, px(8))
        with saved(cv):
            cv.clip(page)
            cv.fill(page, "#FFFFFF")
            fx, fy, fw, fh = self.region
            iw, ih = (w - 2 * edge) / fw, (h - 2 * edge) / fh
            cv.image(self.image, x + edge - fx * iw, y + edge - fy * ih, iw, ih)
            if out >= 1 and props.alive(st):
                props.gloss(cv, st, page, x, y, w, h, (motion.loop(t, 1.0) * 1.7 - 0.3), 0.20)
        if props.line(st) > 0:
            cv.stroke(page, c["ink"], props.line(st) * 0.6)
        landed = props.spring(t, self.label_t, 0.5)
        if self.label and landed > 0:
            size, wide = px(44), (0.6 if self.aside else 0.94) * min(max(w, px(700)), st.safe_w) - px(56)
            row = props.fitted(st, self.label, "label", size, wide, 1)
            text, size = row[0][0], row[1]
            tw = st.measure(text, "label", size) + px(56)
            lx = min(max(x + px(26), st.safe[0]), st.safe[2] - tw - px(10))
            if self.aside:
                lx = max(min(lx, st.safe[2] - px(44) - st.measure(self.credit[0], "label", self.credit_size) - tw), st.safe[0])
            ly = min(y + h + px(18), st.safe[3] - px(66))
            with kit.tilted(cv, kit.box_tilt(st, 1), lx, ly, 0.6 + 0.4 * landed):
                slab(cv, st, lx, ly, tw, px(68), px(12), c["paper"], px(12), lift=px(8), shadow=0.4 * min(landed, 1.0))
                kit.text(cv, st, text, lx + px(28), ly + px(34) + size * 0.35, "label", size, on(st, c["paper"]), p=min(max(landed, 0.0), 1.0))

    def _on_plate(self, point: tuple[float, float]) -> tuple[float, float]:
        """Where a point of the picture is on the plate, once it is in its place."""
        (x, y, w, h), (fx, fy, fw, fh), edge = self.plate, self.region, self.st.px(12)
        return x + edge + (point[0] - fx) / fw * (w - 2 * edge), y + edge + (point[1] - fy) / fh * (h - 2 * edge)

    def _pointer(self, cv: Canvas, t: float, out: float) -> None:
        """The marker: it comes in, touches the part and rides the corner of the plate."""
        st, px = self.st, self.st.px
        rx, ry, rw, rh = self._ring_rect(0.0)
        x, y, w, h = self._now(out)
        near = (rx + rw / 2, ry + rh / 2)
        far = (near[0] + px(330), near[1] + px(240))
        if t < self.ring_t:
            p = motion.ease_in_out(motion.progress(t, -0.08, self.ring_t + 0.08))
            at = (motion.lerp(far[0], near[0], p), motion.lerp(far[1], near[1], p) - px(70) * math.sin(math.pi * p))
        else:
            up = motion.ease_in_out(motion.progress(t, self.zoom_t - 0.02, self.zoom_dur))
            corner = (min(x + w - px(8), st.safe[2] - px(6)), y - px(2))
            at = (motion.lerp(near[0], corner[0], up), motion.lerp(near[1], corner[1], up) - px(60) * math.sin(math.pi * up))
            if self.control and out >= 1:                                # it goes to the switch, presses it and stays beside it
                button = self._on_plate(self.control)
                aside = (button[0] + px(46), button[1] + px(34))
                go, back = motion.ease_in_out(motion.progress(t, self.out_t, self.tap_t - self.out_t)), motion.ease_in_out(motion.progress(t, self.tap_t + 0.14, 0.4))
                at = tuple(motion.lerp(motion.lerp(a, b, go), c, back) for a, b, c in zip(corner, button, aside))
                at = (at[0], at[1] - px(50) * math.sin(math.pi * go))
                props.shock(cv, st, *button, t - self.tap_t, px(120), self.color)
            if up >= 1:
                at = (at[0], at[1] + px(6) * props.sway(st, t, 0.1, 2))
        press = (props.ring(t, self.ring_t, 0.35) + (props.ring(t, self.tap_t, 0.35) if self.control else 0.0)) * 0.16
        kit.draw_element("marker", cv, st, *at, t, color=self.color, scale=self.st.u * (1.6 - press))
        props.bits(cv, st, *near, t - self.ring_t, px(170), props.many(st, self.color), n=10, seed=5, spread_deg=330, dur=0.6)

    def sounds(self):
        return [("whoosh", 0.0), ("pop", self.ring_t), ("whoosh", self.zoom_t), *([("pop", self.tap_t)] if self.control else []), *([("pop", self.label_t)] if self.label else [])]

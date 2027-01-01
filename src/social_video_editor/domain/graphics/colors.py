"""Mixing "#RRGGBB" colors the way the eye does (OKLab), as plain numbers: used by the timeline (a color
that changes) and by space (the light and dark faces of a solid)."""
from __future__ import annotations

import math
import re
from functools import lru_cache

HEX = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\Z")


def is_color(value) -> bool:
    return isinstance(value, str) and HEX.match(value) is not None


def _linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _coded(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


@lru_cache(maxsize=1024)
def to_oklab(color: str) -> tuple[float, float, float, float]:
    """(lightness 0…1, green-red, blue-yellow, alpha 0…1)."""
    if not is_color(color):
        raise ValueError(f"not a color: {color!r} (write it as #RRGGBB)")
    r, g, b = (_linear(int(color[i:i + 2], 16) / 255) for i in (1, 3, 5))
    alpha = int(color[7:9], 16) / 255 if len(color) == 9 else 1.0
    lc = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    mc = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    sc = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return (0.2104542553 * lc + 0.7936177850 * mc - 0.0040720468 * sc,
            1.9779984951 * lc - 2.4285922050 * mc + 0.4505937099 * sc,
            0.0259040371 * lc + 0.7827717662 * mc - 0.8086757660 * sc, alpha)


def from_oklab(lightness: float, a: float, b: float, alpha: float | None = None) -> str:
    """The nearest color a screen can show; `alpha` adds the two last digits."""
    lc = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    mc = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    sc = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = (4.0767416621 * lc - 3.3077115913 * mc + 0.2309699292 * sc,
           -1.2684380046 * lc + 2.6097574011 * mc - 0.3413193965 * sc,
           -0.0041960863 * lc - 0.7034186147 * mc + 1.7076147010 * sc)
    out = [round(255 * _coded(min(max(c, 0.0), 1.0))) for c in rgb]
    if alpha is not None:
        out.append(round(255 * min(max(alpha, 0.0), 1.0)))
    return "#" + "".join(f"{c:02X}" for c in out)


@lru_cache(maxsize=1024)
def contrast(a: str, b: str) -> float:
    """How well one is read on the other: 1 (the same) to 21; letters need 4.5 (WCAG 2)."""
    x, y = (sum(k * _linear(int(c[i:i + 2], 16) / 255) for k, i in ((0.2126, 1), (0.7152, 3), (0.0722, 5))) for c in (a, b))
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


@lru_cache(maxsize=4096)
def mix(a: str, b: str, p: float) -> str:
    """`a` at p = 0, `b` at p = 1. Outside 0…1 (an easing that overshoots) it goes on past them."""
    if p == 0:
        return a
    if p == 1:
        return b
    x, y = to_oklab(a), to_oklab(b)
    lightness, green_red, blue_yellow, alpha = (u + (v - u) * p for u, v in zip(x, y))
    return from_oklab(lightness, green_red, blue_yellow, alpha if len(a) == 9 or len(b) == 9 else None)


@lru_cache(maxsize=4096)
def turn(a: str, b: str, p: float) -> str:
    """Like mix, but around the wheel of hues (the short way): halfway between two lively colors there is a lively one."""
    if p <= 0 or p >= 1:
        return a if p <= 0 else b
    (l0, a0, b0, k0), (l1, a1, b1, k1) = to_oklab(a), to_oklab(b)
    c0, c1 = math.hypot(a0, b0), math.hypot(a1, b1)
    if min(c0, c1) < 0.03:                                   # a gray has no hue to turn from
        return mix(a, b, p)
    h0 = math.atan2(b0, a0)
    hue = h0 + math.remainder(math.atan2(b1, a1) - h0, 2 * math.pi) * p
    chroma = c0 + (c1 - c0) * p
    return from_oklab(l0 + (l1 - l0) * p, chroma * math.cos(hue), chroma * math.sin(hue), k0 + (k1 - k0) * p if len(a) == 9 or len(b) == 9 else None)


def lighten(color: str, amount: float) -> str:
    """The color moved `amount` (0…1) of the way to white."""
    return mix(color, "#FFFFFF", amount)


def darken(color: str, amount: float) -> str:
    """The color with its lightness cut by `amount` (0…1); it keeps most of its tint, so the shaded side
    of a yellow box is a deep yellow and not a gray."""
    lightness, a, b, alpha = to_oklab(color)
    k = 1 - min(max(amount, 0.0), 1.0)
    return from_oklab(lightness * k, a * k ** 0.6, b * k ** 0.6, alpha if len(color) == 9 else None)

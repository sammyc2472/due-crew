"""What Diner and Mixtape hang on the wall: laminate and stools, stripes and daisies. Drawn here, as SVG, from numbers
(looks/ says how a look is put together). Everything's a data: picture, so nothing is fetched."""

import functools as _functools
import math as _math
from urllib.parse import quote as _quote


def _svg(w, h, inner):
    return 'url("data:image/svg+xml,%s")' % _quote("<svg xmlns='http://www.w3.org/2000/svg' width='%d' height='%d' viewBox='0 0 %d %d'>%s</svg>" % (w, h, w, h, inner), safe="/:=,'()! ")


# Diner, 1955. A wall: ground, seat, then the laminate's three colours and its stars'.
DINER = {"cherry": ("#9adbd3", "#c4272f", "#f7f3e6", "#e8564c", "#f6b8c0", "#c4272f"),
         "mint": ("#f6bccb", "#14857a", "#fff6ec", "#36b3a4", "#e8564c", "#14857a"),
         "butter": ("#fbe6a2", "#c4272f", "#fffdf2", "#e8564c", "#54bdb4", "#1f1d1d"),
         "blue": ("#f7e9d2", "#1c6aa8", "#8fd3e8", "#e8564c", "#f6b8c0", "#1c6aa8"),
         "shake": ("#f7b6cf", "#1f1d1d", "#fff4f8", "#54bdb4", "#e0447c", "#1f1d1d"),
         "": ("#17122a", "#e0447c", "#2b2150", "#4a2350", "#1f3f55", "#5a3a63")}  # "" is night


def _boomerang(x, y, turn, fill, size=1.0):
    return ("<g transform='translate(%d %d) rotate(%d) scale(%s)'><path d='M-34 14C-30-6-12-20 0-20S30-6 34 14c2 9-9 11-13 4C15 6 9 1 0 1S-15 6-21 18c-4 7-15 5-13-4z' fill='%s'/></g>"
            % (x, y, turn, size, fill))


def star(x, y, r, fill):
    pts = []
    for i in range(16):
        a = _math.pi * i / 8
        q = (r if i % 4 == 0 else r * .55) if i % 2 == 0 else r * .13
        pts.append("%.1f %.1f" % (x + q * _math.sin(a), y - q * _math.cos(a)))
    return "<path d='M%sz' fill='%s'/>" % ("L".join(pts), fill)


@_functools.lru_cache(maxsize=None)
def laminate(col):
    g, _seat, a, b, c, s = DINER[col]
    return _svg(260, 220, _boomerang(50, 46, -18, a) + _boomerang(190, 40, 34, b, .8) + _boomerang(128, 118, 170, c) + _boomerang(226, 150, -60, a, .75)
                + _boomerang(44, 170, 60, b, .9) + _boomerang(150, 196, -8, s, .7) + star(118, 38, 15, s) + star(210, 96, 11, c) + star(92, 150, 11, s)
                + star(20, 104, 12, c) + star(178, 150, 8, s)) + " 50% 0 / 260px 220px, linear-gradient(" + g + ", " + g + ")"


@_functools.lru_cache(maxsize=None)
def stools(col):
    seat, light, dark = DINER[col][1], "#fdfbf4" if col else "#b9b3c9", "#1f1d1d" if col else "#0d0a18"
    floor = "<rect y='56' width='150' height='36' fill='%s'/>" % light + "".join("<rect x='%.2f' y='%d' width='18.75' height='18' fill='%s'/>" % (i * 18.75, 56 + (i % 2) * 18, dark) for i in range(8))
    return _svg(150, 92, floor + "<ellipse cx='75' cy='84' rx='30' ry='6' fill='#8d959c'/><ellipse cx='75' cy='81' rx='30' ry='6' fill='#dfe3e6'/><rect x='69' y='26' width='12' height='56' fill='#aab1b7'/>"
                "<rect x='71.5' y='26' width='3' height='56' fill='#f7f8f9'/><rect x='35' y='17' width='80' height='11' rx='4' fill='#c5cbd0'/><path d='M35 21h80M35 24.5h80' stroke='#7d858c' stroke-width='1.2'/>"
                "<path d='M34 17q0-14 14-15h54q14 1 14 15z' fill='" + seat + "'/><path d='M44 10q4-4 14-4.5h20' stroke='#fff' stroke-width='2.6' fill='none' stroke-linecap='round'/>")


# Mixtape, 1974. A wall: ground, then its five stripes from the outside in.
SUNSET = ("#7a3420", "#d9502b", "#f0922e", "#f6c344", "#2a9088")
TAPE = {"harvest": ("#f7e6bf", SUNSET),
        "tangerine": ("#f6a04d", ("#7a3420", "#c43d1f", "#f6c344", "#fbe6b4", "#2a9088")),
        "avocado": ("#a9b665", ("#4d5a26", "#2a9088", "#f6c344", "#fbe6b4", "#d9502b")),
        "plum": ("#c99bcf", ("#5a2a63", "#a13d86", "#f0922e", "#f6c344", "#fbe6b4")),
        "sun": ("#f8ce56", ("#7a3420", "#d9502b", "#f0922e", "#fbe6b4", "#2a9088")),
        "": ("#1c1022", ("#2b1530", "#5a2350", "#8f3a2a", "#a8681f", "#1f5a58"))}


def daisy(x, y, r, petal="#fffaf0", heart="#f0922e", n=8):
    return ("<g transform='translate(%s %s)'>" % (x, y) + "".join("<ellipse cx='0' cy='%.1f' rx='%.1f' ry='%.1f' transform='rotate(%.1f)' fill='%s'/>" % (-r * .62, r * .27, r * .42, i * 360.0 / n, petal) for i in range(n))
            + "<circle r='%.1f' fill='%s'/></g>" % (r * .3, heart))


def _bands(cs, w, d):
    return "".join("<path d='%s' fill='none' stroke='%s' stroke-width='%d' stroke-linecap='round'/>" % (d, c, w * (len(cs) - i) * 2 - w) for i, c in enumerate(cs))


def _petals(col):
    return ("#c9a6c4", "#f0922e") if not col else ("#fffaf0", "#d9502b" if col == "tangerine" else "#f0922e")


@_functools.lru_cache(maxsize=None)
def swirls(col):
    """The wall: two rivers of stripes and some daisies; the lower half is the upper in a mirror, so it meets itself."""
    ground, cs = TAPE[col]
    p, h = _petals(col)
    one = (_bands(cs, 30, "M1500 60C1240 40 1160 210 1220 330S1480 600 1330 740 1060 860 1060 1000") + _bands(cs, 26, "M-60 300C120 260 210 380 150 520S-60 620 20 770 120 900 120 1000")
           + "".join(daisy(x, y, r, p, h) for x, y, r in ((1010, 150, 54), (300, 120, 38), (1290, 900, 60), (420, 820, 34), (70, 110, 48), (1060, 560, 30))))
    # each half keeps to its own side of the mirror (a hair over, or a line shows where they meet)
    return (_svg(1440, 2000, "<clipPath id='c'><rect width='1440' height='1001'/></clipPath><g id='w' clip-path='url(#c)'>%s</g><use href='#w' transform='matrix(1 0 0 -1 0 2000)'/>" % one)
            + " 50%% 0 / max(100%%, 960px) auto repeat-y, linear-gradient(%s, %s)" % (ground, ground))


@_functools.lru_cache(maxsize=None)
def hills(col):
    p, h = _petals(col)
    out = ""
    for i, c in enumerate(reversed(TAPE[col][1])):
        y = 20 + i * 15
        out += "<path d='M0 %dC60 %d 120 %d 180 %dS300 %d 360 %dV110H0z' fill='%s'/>" % (y, y - 26, y - 26, y, y + 26, y, c)
    return _svg(360, 96, out + daisy(92, 70, 19, p, h) + daisy(276, 82, 14, p, h) + daisy(196, 84, 10, p, h))


def wave():
    """Four stripes that end in a ripple."""
    out = ""
    for i, c in enumerate(SUNSET[1:]):
        y = (i + 1) * 6
        out = "<path d='M0 0V%dQ15 %d 30 %dT60 %dV0z' fill='%s'/>" % (y, y + 9, y, y, c) + out
    return _svg(60, 36, out)


def flower():
    """A flower's outline, to cut things out with."""
    return _svg(48, 48, "".join("<circle cx='%.1f' cy='%.1f' r='8.5'/>" % (24 + 15.2 * _math.sin(i * _math.pi / 3), 24 - 15.2 * _math.cos(i * _math.pi / 3)) for i in range(6)) + "<circle cx='24' cy='24' r='14'/>")


def sign():
    """Diner's done sign: an arrow with bulbs."""
    dots = [(14 + i * 13, y) for i in range(9) for y in (17, 43)] + [(138, 24), (150, 30), (138, 36)]
    return _svg(172, 60, "<path d='M8 10h116l42 20-42 20H8q-6 0-6-6V16q0-6 6-6z' fill='#c4272f' stroke='#dfe3e6' stroke-width='4'/>"
                + "".join("<circle cx='%d' cy='%d' r='3' fill='#fffbe0' stroke='#ffb52e' stroke-width='1.4'/>" % d for d in dots))

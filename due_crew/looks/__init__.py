"""Looks: a whole outfit for Anki's window (the Decks screen, the bars, the review screen's surround), picked in the
Look window in a background's place (`backdrop` is one of `IDS`). Pure: a setting in, styles out.

`backdrop` draws one as it draws a scene: its wall is the picture behind, its styles go in after the background's own.
A look is a CSS file here (its parts: deck, bar, card) over `base.css`, on the colours below. It never styles what's on a
card, only the frame round it, and never moves or hides anything of the board's: a look is paint. `backdrop_hue`
holds the colour picked in each look; Anki's dark mode has one night version of it. This computer's, as a background is.

Every drawing here is ours, in CSS and SVG. The faces are under the SIL Open Font License, Yellowtail
under Apache 2.0 (their licences beside them, in fonts/).
"""

import functools as _functools
import html as _html
import json as _json
import math as _math
import os as _os
import re as _re

from . import art as _art
from ..words import later as _later, t

IDS = ("stickers", "mail", "subway", "diner", "tape")
_HERE = _os.path.dirname(_os.path.abspath(__file__))
PARTS = {"deck": "deck", "over": "deck", "bar": "bar", "card": "card"}  # a page's kind (backdrop.view): the part of a file it takes

# The first colour of a look is the one it starts on. (id, name, the swatch: its wall, or its line in Subway)
COLOURS = {
    "stickers": (("sky", _later("Sky"), "#86d3f8"), ("gum", _later("Pink"), "#ffb1ca"), ("lime", _later("Lime"), "#bfe57a"), ("lilac", _later("Lilac"), "#cbb8ff"), ("sun", _later("Yellow"), "#ffd45c")),
    "mail": (("air", _later("Airmail"), "#b9d8ec"), ("box", _later("Red"), "#cf4a3b"), ("kraft", _later("Kraft"), "#d2ab78"), ("mint", _later("Mint"), "#a8d8c0"), ("vio", _later("Lilac"), "#c9bce8")),
    "subway": (("red", _later("Red"), "#c9302a"), ("blue", _later("Blue"), "#1f55a5"), ("green", _later("Green"), "#1c7a48"), ("orange", _later("Orange"), "#d9660f"), ("violet", _later("Purple"), "#8a3a94")),
    "diner": (("cherry", _later("Cherry"), "#c4272f"), ("mint", _later("Mint"), "#14857a"), ("butter", _later("Butter"), "#fbe6a2"), ("blue", _later("Blue"), "#1c6aa8"), ("shake", _later("Pink"), "#f7b6cf")),
    "tape": (("harvest", _later("Harvest"), "#d9502b"), ("tangerine", _later("Tangerine"), "#f6a04d"), ("avocado", _later("Avocado"), "#a9b665"), ("plum", _later("Plum"), "#c99bcf"), ("sun", _later("Yellow"), "#f8ce56")),
}
_YOU = {"red": "#fde3df", "blue": "#dcebfb", "green": "#dcf2e2", "orange": "#fdeccf", "violet": "#ebe3f8"}  # Subway: my row, by its line

FACES = {"stickers": "Outfit, sans-serif", "mail": '"Zilla Slab", Georgia, serif', "subway": '"Helvetica Neue", Helvetica, Arial, sans-serif',
         "diner": "Barlow, sans-serif", "tape": "Outfit, sans-serif"}
_EXT = "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF"
FONTS = {  # look: (family, weight, file); each has its -ext twin
    "stickers": (("Outfit", "100 900", "outfit"),),
    "mail": (("Zilla Slab", "400 500", "zilla-400"), ("Zilla Slab", "600", "zilla-600"), ("Zilla Slab", "700 900", "zilla-700")),
    "subway": (("VT323", "400", "vt323"),),
    "diner": (("Yellowtail", "400", "yellowtail"), ("Barlow", "400 500", "barlow-400"), ("Barlow", "600 900", "barlow-600")),
    "tape": (("Shrikhand", "400", "shrikhand"), ("Outfit", "100 900", "outfit")),
}
FONT_FILES = r"looks/fonts/[a-z0-9-]+\.woff2"  # what Anki's own server may hand the page (glue.joined)


def names():
    return {"stickers": t("Stickers"), "mail": t("Snail mail"), "subway": t("Subway"), "diner": t("Diner"), "tape": t("Mixtape")}


def at(cfg):
    """The look that's on, or ""."""
    what = str(cfg.get("backdrop") or "")
    return what if what in IDS else ""


def hue(cfg, look):
    """The colour picked in a look (its first, till one is)."""
    kept = cfg.get("backdrop_hue")
    ids = [c[0] for c in COLOURS[look]]
    got = kept.get(look) if isinstance(kept, dict) else None
    return got if got in ids else ids[0]


def _swatch(look, col):
    return next(c[2] for c in COLOURS[look] if c[0] == col)


def _tiles(grout, light, face):
    """Subway's wall: tile laid half a tile over, row by row. Gradients, not a picture: at night Anki's forced dark
    mode paints a drawn picture over in its own colours (backdrop.JS, bitmap)."""
    row = "conic-gradient(at %s %s, transparent 270deg, %s 0) %s / 76px 76px"
    return ", ".join([
        "linear-gradient(%s 1.6px, transparent 1.6px) 0 0 / 76px 38px" % grout,
        row % ("1.6px", "38px", grout, "0 0"), row % ("1.6px", "38px", grout, "38px 38px"),
        "linear-gradient(transparent 2px, %s 2px 4px, transparent 4px) 0 0 / 76px 38px" % light]) + ", " + face


def wall(look, col, night):
    """What's behind everything, as one CSS background (its tile's too)."""
    if look == "stickers":
        return "radial-gradient(rgba(255,255,255,%s) 2px, transparent 2.6px) 0 0 / 22px 22px, %s" % (".14" if night else ".5", "#232a4d" if night else _swatch(look, col))
    if look == "mail":
        return "linear-gradient(#16213a, #16213a)" if night else "linear-gradient(%s, %s)" % ((_swatch(look, col),) * 2)
    if look == "diner":
        return _art.laminate("" if night else col)
    if look == "tape":
        return _art.swirls("" if night else col)
    return _tiles("#101417", "rgba(255,255,255,.07)", "#23282e") if night else _tiles("#bcb7a8", "#fff", "#f6f4ec")


def tokens(look, col, night):
    """A look's colours, as the names its files use: cd paper, ik ink, mu quieter ink, ln a rule, wl a well, hi my row,
    ol an outline, fd faded; the bars: bb their ground, bi ink, bt a button, bk its ink (bi, if none), be its edge, bh a tab pointed at.
    Diner's and Mixtape's others are named where they're used (signs.css)."""
    if look == "stickers":
        v = ({"cd": "#333b66", "ik": "#f5f6ff", "mu": "#cbd0ec", "ln": "#5b659c", "wl": "#262d52", "hi": "#4b5590", "ol": "#0a0d1a", "fd": "#a3abd6"} if night else
             {"cd": "#fff", "ik": "#1b1b1b", "mu": "#4c4c4c", "ln": "#cfcfc6", "wl": "#f0f0ea", "hi": "#bfe6ff" if col == "sun" else "#ffe27a", "ol": "#1b1b1b", "fd": "#75756f"})
        v.update({"rim": "#fff", "bb": v["cd"], "bi": v["ik"], "bt": v["cd"], "be": v["ol"], "bh": v["hi"]})
    elif look == "mail":
        v = ({"cd": "#263556", "ik": "#f3efe2", "mu": "#c0c8dc", "ln": "#4a5b82", "wl": "#1c2845", "hi": "#3d4d78", "fd": "#93a0c0", "r1": "#ec7363", "r2": "#7fb0ee"} if night else
             {"cd": "#fffdf5", "ik": "#22304a", "mu": "#56617a", "ln": "#d6cfbd", "wl": "#f1ecdd", "hi": "#fdeeb5", "fd": "#76798a", "r1": "#d8412f", "r2": "#2c5fa8"})
        v.update({"ol": v["ln"], "bb": v["cd"], "bi": v["ik"], "bt": v["cd"], "be": v["ln"], "bh": v["wl"]})
    elif look == "diner":
        seat = _art.DINER["" if night else col][1]
        v = ({"cd": "#2d2a3c", "ik": "#fff6ea", "mu": "#c9c3d6", "ln": "#514c68", "wl": "#211e2e", "hi": "#544536", "ol": "#0f0d18", "fd": "#a9a3bd", "sk": "#ff9dbd", "gc": "#33304a"} if night else
             {"cd": "#fffdf6", "ik": "#22201f", "mu": "#5f5a57", "ln": "#dcd8ce", "wl": "#f0ede4", "hi": "#ffe9a8", "ol": "#22201f", "fd": "#76716d", "sk": "#c4272f", "gc": "#eaf3dc"})
        v.update({"li": seat, "hd": "#c4272f", "hk": "#fff", "hx": "#ffe08a", "tb": v["sk"], "ti": "#241736" if night else "#fff", "foot": _art.stools("" if night else col), "fh": "92px", "fw": "150px", "sign": _art.sign(),
                  "bb": "#8f1d46" if night else seat, "bi": "#fff", "bt": "#fffdf6", "be": "#fffdf6", "bh": "rgba(255,255,255,.18)", "bk": "#22201f"})
    elif look == "tape":
        v = ({"cd": "#38223c", "ik": "#fff0d6", "mu": "#dcc3c6", "ln": "#6b4a68", "wl": "#29172e", "hi": "#6d4726", "ol": "#120914", "fd": "#b99bb4", "sk": "#ff9a6a"} if night else
             {"cd": "#fff6df", "ik": "#3a1d10", "mu": "#73503a", "ln": "#e6d2a8", "wl": "#f5e6c2", "hi": "#fbd97c", "ol": "#3a1d10", "fd": "#8a6a52", "sk": "#c23f1c"})
        wood = ("repeating-linear-gradient(1deg, rgba(0,0,0,.3) 0 1px, transparent 1px 5px), linear-gradient(#54301c, #3b1d10)" if night else
                "repeating-linear-gradient(1deg, rgba(40,16,4,.26) 0 1px, transparent 1px 5px, rgba(255,200,140,.08) 5px 7px, transparent 7px 11px), linear-gradient(#8a4a26, #6d3819)")
        v.update({"li": "#d9502b", "hd": wood, "hk": "#fff0cf", "ha": "#f6c344", "hx": "#f6c344", "hl": "#b98252", "tb": "#f6c344", "ti": "#4a2110", "foot": _art.hills("" if night else col), "fh": "96px", "fw": "360px",
                  "wave": _art.wave(), "bloom": _art.flower(), "bb": wood, "bi": "#fff0cf", "bt": v["cd"], "be": v["cd"], "bh": "rgba(255,240,207,.2)", "bk": v["ik"]})
    else:
        v = ({"cd": "#2f363f", "ik": "#f5f7f9", "mu": "#c3cad2", "ln": "#55606c", "wl": "#242a31", "hi": "#46505b", "ol": "#0d1013", "edge": "#000", "fd": "#a3a9b5"} if night else
             {"cd": "#fff", "ik": "#16181b", "mu": "#565b62", "ln": "#d5d8dc", "wl": "#eef0f2", "hi": _YOU[col], "ol": "#16181b", "edge": "#111315", "fd": "#73777c"})
        v.update({"li": _swatch(look, col), "bb": "#111315", "bi": "#fff", "bt": "#111315", "be": "#7b8187", "bh": "#33383d"})
    return v


def _said(text):
    """Words as a CSS string."""
    return '"%s"' % _re.sub(r'[\\"\n<]', lambda m: "\\%x " % ord(m.group()), str(text))


def words(look):
    """What a look's done sign says (w1, and under it w2)."""
    return {"stickers": (t("done!"), ""), "mail": (t("DONE"), ""), "subway": (t("Last stop"), t("Go get some rest")),
            "diner": (t("All served!"), ""), "tape": (t("End of side A"), "")}[look]


@_functools.lru_cache(maxsize=None)
def _parts(name):
    with open(_os.path.join(_HERE, name + ".css"), encoding="utf-8") as f:
        text = f.read()
    got = _re.split(r"/\* == (\w+) \*/", text)
    return {got[i]: _re.sub(r"\s+", " ", _re.sub(r"/\*.*?\*/", "", got[i + 1], flags=_re.S)).strip() for i in range(1, len(got), 2)}


def _faces(look, base):
    return "".join('@font-face{font-family:"%s";font-weight:%s;font-display:swap;src:url("%sfonts/%s-%s.woff2") format("woff2");%s}'
                   % (fam, w, base, f, part, "unicode-range:%s;" % _EXT if part == "ext" else "")
                   for fam, w, f in FONTS[look] for part in ("latin", "ext"))


def css(look, col, night, kind, accent=("#2e7d32", "#ffffff"), base=""):
    """A page's styles in a look. kind: backdrop.view's; accent: (mine, the ink on it); base: the address of this folder."""
    part = PARTS[kind]
    w1, w2 = words(look)
    v = dict(tokens(look, col, night), ac=accent[0], ai=accent[1], ff=FACES[look], w1=_said(w1), w2=_said(w2))
    return (_faces(look, base) + "html.dc-lk{" + "".join("--%s:%s;" % kv for kv in v.items()) + "}"
            + _parts("base").get(part, "") + (_parts("signs").get(part, "") if look in ("diner", "tape") else "") + _parts(look).get(part, ""))


def tile(look, col, night):
    """The Look window's small picture of a look: its wall, a card's look, the band on its head and its lines' ink."""
    v = tokens(look, col, night)
    card = {"stickers": "border:2px solid %(ol)s;border-radius:7px;box-shadow:3px 3px 0 %(ol)s;" % v,
            "mail": "border:3px solid transparent;border-image:repeating-linear-gradient(-45deg,%(r1)s 0 5px,%(cd)s 5px 9px,%(r2)s 9px 14px,%(cd)s 14px 18px) 3;" % v if "r1" in v else "",
            "subway": "border-radius:2px;box-shadow:0 1px 3px rgba(0,0,0,.4);",
            "diner": "border:3px solid #cfd5d9;border-radius:10px;box-shadow:0 0 0 1px #7d858c,0 2px 4px rgba(30,10,10,.35);", "tape": "border-radius:10px;box-shadow:0 2px 4px rgba(58,29,16,.35);"}[look]
    head = {"stickers": "", "mail": "", "subway": "height:15px;background:linear-gradient(transparent 3px,#fff 3px 4px,transparent 4px 11px,%s 11px),#111315;" % v.get("li", ""),
            "diner": "height:16px;background:#241736;border:2px solid #ff86b0;border-radius:6px 6px 0 0;box-shadow:inset 0 0 4px #ff508c;", "tape": "height:18px;background:%s 0 0 / 30px 18px repeat-x;" % v.get("wave", "")}[look]
    dot = {"stickers": "border-radius:50%;box-shadow:0 0 0 1.5px #fff,0 0 0 2.5px rgba(0,0,0,.35);", "mail": "box-shadow:0 0 0 1.5px #fff,0 0 0 2.5px rgba(0,0,0,.3);",
           "subway": "border-radius:50%;box-shadow:0 0 0 2px #111315;", "diner": "border-radius:50%;box-shadow:0 0 0 1.5px #cfd5d9,0 0 0 2.5px #7d858c;", "tape": "border-radius:50%;box-shadow:0 0 0 1.5px #f6c344;"}[look]
    return {"bg": wall(look, col, night), "card": "background:%s;%s" % (v["cd"], card), "head": head, "dot": dot, "dots": ["#1e5fb4", "#b03052", "#2e7d32"], "ink": v["ik"]}


# A cheer comes in the look's own way: a sticker slapped on, a letter dropped in, a train pulling in. A click opens it
# (or a few seconds do), and then the cheer lands as it always has. `{pip}` is where the sender's Pip stands.
def _sticker(who, a):
    return (150, 150, '<circle cx="75" cy="75" r="68" fill="%s" stroke="#1b1b1b" stroke-width="4"/><circle cx="75" cy="75" r="68" fill="#fff" opacity=".55"/>'
            '<rect x="12" y="98" width="126" height="32" rx="16" fill="#fff" stroke="#1b1b1b" stroke-width="3"/>'
            '<text x="75" y="120" text-anchor="middle" font-family="Outfit" font-weight="700" font-size="17" fill="#1b1b1b">%s</text>' % (a, who), (32, 12, 86), "")


def _letter(who, a):
    return (230, 140, '<rect x="2" y="2" width="226" height="136" fill="#fffdf5" stroke="#d8412f" stroke-width="5" stroke-dasharray="12 10"/>'
            '<rect x="2" y="2" width="226" height="136" fill="none" stroke="#2c5fa8" stroke-width="5" stroke-dasharray="12 10" stroke-dashoffset="11"/>'
            '<g font-family="Zilla Slab" fill="#22304a"><text x="22" y="86" font-size="22" font-weight="700">%s</text><text x="22" y="109" font-size="15">%s</text></g>'
            '<rect x="154" y="16" width="58" height="62" fill="%s" stroke="#fff" stroke-width="4"/><rect x="156" y="18" width="54" height="58" fill="#fff" opacity=".7"/>'
            % (_html.escape(t("For you")), who, a), (158, 21, 50), "")


def _train(who, a):
    ribs = "".join('<path d="M6 %gh458" stroke="#8f989f" stroke-width="1.2"/><path d="M6 %gh458" stroke="#fff" stroke-width="1.2" opacity=".8"/>' % (y, y + 1.6) for y in (74, 79, 84, 89, 94, 99))
    panes = "".join('<rect x="%d" y="30" width="50" height="34" rx="4" fill="#23333d"/><path d="M%d 60l16-26h8l-16 26z" fill="#fff" opacity=".16"/>' % (x, x + 6) for x in (66, 122, 300, 356))
    wheels = "".join('<circle cx="%d" cy="119" r="12"/>' % x for x in (62, 116, 352, 406))
    sign = '<rect x="%d" y="14" width="106" height="13" rx="2" fill="#0c0d0e"/><text x="%d" y="24.5" text-anchor="middle" font-family="VT323" font-size="14" fill="#ffb52e" style="text-transform:uppercase">%s</text>'
    art = ('<defs><linearGradient id="dc-arr-s" x2="0" y2="1"><stop stop-color="#eef1f3"/><stop offset=".45" stop-color="#c3cbd0"/><stop offset="1" stop-color="#dfe4e7"/></linearGradient></defs>'
           '<g fill="#1b1e21"><rect x="40" y="108" width="100" height="10"/><rect x="330" y="108" width="100" height="10"/>' + wheels + '</g>'
           '<path d="M16 8h438q12 0 12 14v88H4V22Q4 8 16 8z" fill="url(#dc-arr-s)" stroke="#3b4247" stroke-width="2.5"/>' + ribs +
           '<rect x="4" y="66" width="462" height="5" fill="var(--li)"/>' + panes + sign % (66, 119, _html.escape(t("For you"))) + sign % (300, 353, who) +
           '<rect x="20" y="30" width="33" height="33" rx="2" fill="%s"/><rect x="23" y="33" width="27" height="27" fill="none" stroke="#fff" stroke-opacity=".6" stroke-width="1.6"/>' % a +
           '<rect x="426" y="30" width="28" height="34" rx="4" fill="#23333d"/><rect x="190" y="14" width="92" height="95" fill="#fff3c9"/>')
    doors = '<g class="dl"><rect x="190" y="14" width="17" height="95" fill="#c3cbd0" stroke="#3b4247" stroke-width="1.6"/></g><g class="dr"><rect x="265" y="14" width="17" height="95" fill="#c3cbd0" stroke="#3b4247" stroke-width="1.6"/></g>'
    return (470, 134, art, (193, 20, 86), doors)


def _tray(who, a):
    rays = " ".join("%.1f,%.1f" % (165 + (88 if i % 2 else 68.6) * _math.sin(_math.pi * i / 14), 82 - (88 if i % 2 else 68.6) * _math.cos(_math.pi * i / 14)) for i in range(28))
    art = ('<polygon points="%s" fill="#ffd45c" stroke="#fff" stroke-width="5" stroke-linejoin="round"/><circle cx="165" cy="82" r="53" fill="#fff3c9"/>' % rays
           + _art.star(56, 42, 22, "#54bdb4") + _art.star(284, 40, 17, "#fff"))
    front = ('<path d="M44 72h46l-7 72H51z" fill="#f6b8c0" stroke="#22201f" stroke-width="2.4"/><path d="M40 72q4-24 27-24t27 24z" fill="#fff" stroke="#22201f" stroke-width="2.4"/><circle cx="66" cy="44" r="8" fill="#c4272f" stroke="#22201f" stroke-width="2"/>'
             '<path d="M78 50L92 18" stroke="#c4272f" stroke-width="5"/><path d="M50 86h34M52 104h30M53 122h27" stroke="#fff" stroke-width="3" opacity=".8"/>'
             '<path d="M246 78l6 40M258 70l2 44M270 74v40M282 70l-4 44M294 80l-8 38" stroke="#22201f" stroke-width="10"/><path d="M246 78l6 40M258 70l2 44M270 74v40M282 70l-4 44M294 80l-8 38" stroke="#ffd45c" stroke-width="7"/>'
             '<path d="M238 102h64l-8 42h-48z" fill="#c4272f" stroke="#22201f" stroke-width="2"/><path d="M247 103l5 40M262 103l2 40M278 103l-2 40M293 103l-5 40" stroke="#fff" stroke-width="5"/>'
             '<path d="M14 144h302q-6 17-24 17H38q-18 0-24-17z" fill="#cfd5d9" stroke="#7d858c" stroke-width="2.5"/><path d="M26 150h278" stroke="#fff" stroke-width="3"/>'
             '<rect x="62" y="158" width="206" height="48" rx="24" fill="#241736" stroke="#ff86b0" stroke-width="3"/><g text-anchor="middle"><text x="165" y="181" font-family="Yellowtail" font-size="25" fill="#ffd0e0">%s</text>'
             '<text x="165" y="198" font-family="Barlow" font-weight="600" font-size="13.5" fill="#d8fffa">%s</text></g>' % (_html.escape(t("Order up!")), who))
    return (330, 210, art, (117, 36, 98), front)


def _tape(who, a):
    waves = "".join('<path d="M14 %dq35-26 70 0t70 0 70 0 70 0" stroke="%s"/>' % (132 + i * 10, c) for i, c in enumerate(_art.SUNSET))
    front = ('<rect x="8" y="72" width="294" height="160" rx="24" fill="#3a1d10"/><rect x="24" y="86" width="262" height="110" rx="14" fill="#fff6df"/><clipPath id="dc-arr-c"><rect x="24" y="86" width="262" height="110" rx="14"/></clipPath>'
             '<g clip-path="url(#dc-arr-c)" fill="none" stroke-width="10">' + waves + '</g><text x="155" y="112" text-anchor="middle" font-family="Shrikhand" font-size="19" fill="#4a2110">%s</text>' % who
             + '<rect x="70" y="128" width="170" height="50" rx="25" fill="#3a1d10"/>' + _art.daisy(97, 153, 21) + _art.daisy(213, 153, 21)
             + '<rect x="130" y="140" width="50" height="26" rx="6" fill="#8a4a26"/><path d="M76 232l12-26h134l12 26z" fill="#241008"/>' + _art.daisy(292, 214, 20, "#fffaf0", "#2a9088"))
    return (310, 236, _art.daisy(34, 62, 34) + _art.daisy(278, 52, 40, "#f6c344", "#d9502b"), (108, 2, 94), front)


ARRIVE_MS = 4000  # an arrival nobody clicks opens itself after this long
_ARRIVE = {"stickers": (_sticker, 170, "rotate(-6deg)", "0%{opacity:0;transform:rotate(14deg) scale(1.9)}100%{opacity:1;transform:rotate(-6deg)}", 420),
           "mail": (_letter, 250, "none", "0%{opacity:0;transform:translateY(-150px) rotate(-9deg)}100%{opacity:1;transform:none}", 700),
           "subway": (_train, 490, "none", "0%{transform:translateX(130vw)}100%{transform:none}", 1100),
           "diner": (_tray, 340, "none", "0%{opacity:0;transform:translateX(-60vw) rotate(-8deg)}70%{opacity:1;transform:translateX(10px) rotate(2deg)}100%{opacity:1;transform:none}", 800),
           "tape": (_tape, 310, "rotate(-3deg)", "0%{opacity:0;transform:translateY(-160px) rotate(16deg) scale(.8)}100%{opacity:1;transform:rotate(-3deg)}", 750)}


def arrive_js(look, names, pip, then):
    """A landing cheer in a look (`then`: the script that lands it, board.flurry_js). names: who sent it, as one line;
    pip: the first sender's (board.cheer_pips), or None. With Reduce motion, or one already there, it just lands."""
    if look not in _ARRIVE:
        return then
    draw, width, rest, frames, ms = _ARRIVE[look]
    a = _html.escape(str((pip or {}).get("a", ["#2e7d32"])[0]), quote=True)
    line = names if look == "stickers" else t("from {name}", name=names)
    short = line if len(line) <= 17 else line[:16].rstrip() + "…"
    w, h, art, (px, py, size), over = draw(_html.escape(short), a)
    view = {"name": t("Open {name}’s cheer", name=names), "ms": ARRIVE_MS, "w": width, "rest": rest, "in": frames, "inms": ms,
            "html": '<svg viewBox="0 0 %d %d" style="display:block;width:100%%;overflow:visible" aria-hidden="true">%s</svg>' % (w, h, art)
            + '<span class="p" style="left:%.2f%%;top:%.2f%%;width:%.2f%%;--sv-a:%s">%s</span>' % (100.0 * px / w, 100.0 * py / h, 100.0 * size / w, a, (pip or {}).get("svg", ""))
            + ('<svg viewBox="0 0 %d %d" class="o" aria-hidden="true">%s</svg>' % (w, h, over) if over else "")}
    return """(function(V){
  function land(){%s}
  var calm=window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if(calm||!document.body.animate||document.getElementById('dc-arrive')){land();return;}
  var wrap=document.createElement('div'),b=document.createElement('button'),st=document.createElement('style'),gone=false;
  wrap.id='dc-arrive';b.type='button';b.setAttribute('aria-label',V.name);
  st.textContent='#dc-arrive{position:fixed;z-index:70;left:0;right:0;top:17vh;display:flex;justify-content:center;pointer-events:none;}'+
    '#dc-arrive button{-webkit-appearance:none;appearance:none;position:relative;display:block;width:'+V.w+'px;max-width:94vw;margin:0;padding:0;border:0 !important;background:none !important;box-shadow:none !important;cursor:pointer;pointer-events:auto;'+
    'color:#1b1b1b;transform:'+V.rest+';filter:drop-shadow(0 5px 7px rgba(10,15,25,.4));animation:dc-arr '+V.inms+'ms cubic-bezier(.15,.8,.3,1) both;}'+
    '#dc-arrive button:focus-visible{outline:3px solid currentColor !important;outline-offset:6px;}'+
    '#dc-arrive .p{position:absolute;line-height:0;}#dc-arrive .p svg{width:100%%;height:auto;overflow:visible;}#dc-arrive .o{position:absolute;inset:0;width:100%%;}'+
    '#dc-arrive .dl,#dc-arrive .dr{transition:transform .35s;}#dc-arrive .op .dl{transform:translateX(-24px);}#dc-arrive .op .dr{transform:translateX(24px);}@keyframes dc-arr{'+V.in+'}';
  b.innerHTML=V.html;wrap.appendChild(st);wrap.appendChild(b);document.body.appendChild(wrap);
  function open(){if(gone){return;}gone=true;b.classList.add('op');
    setTimeout(function(){b.animate([{opacity:1},{opacity:0}],{duration:200,fill:'forwards'}).onfinish=function(){wrap.remove();};land();},b.querySelector('.dl')?400:60);}
  b.onclick=open;setTimeout(open,V.ms);
})(%s);""" % (then, _json.dumps(view).replace("</", "<\\/"))

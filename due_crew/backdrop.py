"""3.11.4 Backgrounds: a picture behind Anki's Decks, Overview and review screens. Pure: a setting in,
the page's script out. `backdrop_flow` is its glue.

One picture a window: each of Anki's three pages (the top bar, the screen, the bottom bar) draws a box the
size of the window, moved by where that page sits in it, so the three read as one. A scene is drawn in CSS
(nothing to download, a night version each); a moving scene's layers move by transform alone, for a few
seconds after a card or a screen and never with Reduce motion; a photo is a file Due Crew copied into its
own folder on this computer, never sent. A look (`looks/`: Stickers, Snail mail, …) takes a scene's place and
dresses the board, the bars and the frame round a card too. This computer's, like the theme: `backdrop` ("" none,
a scene's id, "photo", a look's id), `backdrop_hue` (each look's colour), `backdrop_card` (how a card sits on it), `backdrop_soft`, `backdrop_photo` (the file's name).
"""

import json as _json
import math as _math
import random as _random
from urllib.parse import quote as _quote

from . import looks
from .words import t

CARD = ("sheet", "plain")  # the card on its own colour, or its words straight on the picture
LIVE_MS = 12 * 3600 * 1000  # a moving scene moves while Anki is the app in front (backdrop_flow.rest stops it when it isn't)
PHOTO_TYPES = ("jpg", "jpeg", "png", "webp")
PHOTO_MAX = 40 * 1024 * 1024

# The scenes are drawn here, as SVG (a data: picture, so nothing is fetched): a sky, its light, layers of land.
# Everything is worked out from a seed, so a scene is the same picture every time.
_W, _H = 1600, 1000


def _ridge(seed, base, amp, step=50, rough=0):
    """A line of land across the picture, closed to its foot: three slow waves, and `rough` for peaks."""
    r = _random.Random(seed)
    ph = [r.uniform(0, 6.28) for _ in range(3)]
    pts = []
    for x in range(0, _W + step, step):
        y = base + amp * (0.6 * _math.sin(x / 260.0 + ph[0]) + 0.3 * _math.sin(x / 110.0 + ph[1]) + 0.1 * _math.sin(x / 47.0 + ph[2]))
        pts.append("%d,%d" % (x, y + (r.uniform(-rough, rough) if rough else 0)))
    return "M0,%d L%s L%d,%d Z" % (_H, " L".join(pts), _W, _H)


def _land(layers):
    """layers: (seed, base, amp, colour[, rough[, step]]), far to near."""
    return "".join("<path d='%s' fill='%s'/>" % (_ridge(x[0], x[1], x[2], x[5] if len(x) > 5 else 50, x[4] if len(x) > 4 else 0), x[3]) for x in layers)


def _sky(stops):
    n = len(stops) - 1
    return ("<defs><linearGradient id='s' x1='0' y1='0' x2='0' y2='1'>%s</linearGradient></defs><rect width='1600' height='1000' fill='url(#s)'/>"
            % "".join("<stop offset='%.2f' stop-color='%s'/>" % (i / float(n), c) for i, c in enumerate(stops)))


def _glow(x, y, r, colour, alpha=1.0, gid="g"):
    return ("<defs><radialGradient id='%s'><stop offset='0' stop-color='%s' stop-opacity='%s'/><stop offset='1' stop-color='%s' stop-opacity='0'/></radialGradient></defs>"
            "<circle cx='%d' cy='%d' r='%d' fill='url(#%s)'/>" % (gid, colour, alpha, colour, x, y, r, gid))


def _stars(seed, n, alpha=1.0, low=600):
    r = _random.Random(seed)
    return "".join("<circle cx='%d' cy='%d' r='%.1f' fill='#fff' opacity='%.2f'/>"
                   % (r.randint(0, _W), r.randint(0, low), r.choice((0.7, 0.9, 1.1, 1.1, 1.5, 2.0)), alpha * r.uniform(0.35, 1.0)) for _ in range(n))


def _svg(inner, ratio="xMidYMid slice", w=_W, h=_H):
    return "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 %d %d' preserveAspectRatio='%s'>%s</svg>" % (w, h, ratio, inner)


def _url(svg):
    return 'url("data:image/svg+xml,%s")' % _quote(svg, safe="/:=,'()! ")


def _pic(inner):
    return _url(_svg(inner)) + " center / cover no-repeat"


def _clouds(colour, alpha):
    """A strip of clouds, soft-edged, that meets itself at its ends (it slides round)."""
    r = _random.Random(11)
    out = ["<defs><filter id='b' x='-20%' y='-50%' width='140%' height='200%'><feGaussianBlur stdDeviation='9'/></filter></defs><g filter='url(#b)' fill='" + colour + "' opacity='%s'>" % alpha]
    for cx, cy, k in ((180, 150, 1.0), (560, 300, 0.7), (900, 120, 1.25), (1290, 260, 0.85), (1480, 470, 0.6), (380, 500, 0.55)):
        for _ in range(5):
            out.append("<ellipse cx='%d' cy='%d' rx='%d' ry='%d'/>" % (cx + r.randint(-90, 90) * k, cy + r.randint(-14, 14) * k, r.randint(60, 120) * k, r.randint(20, 34) * k))
    return _url(_svg("".join(out) + "</g>", "none", 1600, 700))


def _flakes(seed, n, alpha):
    r = _random.Random(seed)
    return _url(_svg("".join("<circle cx='%d' cy='%d' r='%.1f' fill='#fff' opacity='%.2f'/>" % (r.randint(0, 360), r.randint(0, 360), r.uniform(1.2, 3.2), alpha * r.uniform(0.5, 1))
                             for _ in range(n)), "none", 360, 360))


def _moon(x, y, r, sky=None):
    """A crescent: the disc with a bite masked out of it (so the sky behind shows, whatever it is there)."""
    return (_glow(x, y, r * 4, "#fff7dc", 0.22, "m")
            + "<defs><mask id='mm'><rect width='1600' height='1000' fill='#fff'/><circle cx='%d' cy='%d' r='%d' fill='#000'/></mask></defs>" % (x + r * 0.42, y - r * 0.22, r * 0.94)
            + "<circle cx='%d' cy='%d' r='%d' fill='#f6f2dc' mask='url(#mm)'/>" % (x, y, r))


_STREAK = "left:%s;top:%s;width:%dpx;height:2px;border-radius:2px;background:linear-gradient(90deg, transparent, rgba(255,255,255,%s))"
_RIBBON = "left:-20%%;right:-20%%;top:%s;height:%s;background:radial-gradient(%s at %s 50%%, %s, transparent 70%%);filter:blur(26px)"


def _scenes():
    """id: (moving, day ground, night ground, layers). A layer: (day css, night css, its move, seconds).
    Moves: "slide" (a strip twice as wide, one width to the left, round again), "fall" (one tile down),
    "sway" (there and back), "streak" (a shooting star's pass)."""
    cl = "left:0;top:0;width:200%%;height:72%%;background:%s repeat-x;background-size:50%% 100%%"
    fl = "left:0;top:-360px;right:0;bottom:0;background:%s;background-size:%dpx %dpx"
    return {
        "dawn": (True,
                 _pic(_sky(("#b9b8e4", "#e3bccb", "#f6cdb6", "#fde6c6")) + _glow(800, 690, 420, "#fff1d2", 0.95) + "<circle cx='800' cy='700' r='44' fill='#fff8e6'/>"
                      + _land(((1, 700, 34, "#e0b4bd"), (2, 770, 46, "#c497b4"), (3, 850, 52, "#9c7aa6"), (4, 935, 40, "#77608f")))),
                 _pic(_sky(("#0c0f2a", "#231d44", "#4a2f55", "#7a4a60")) + _stars(5, 70, 0.8, 480) + _glow(800, 700, 380, "#c9788a", 0.5)
                      + _land(((1, 700, 34, "#3a2a4c"), (2, 770, 46, "#2c2140"), (3, 850, 52, "#201834"), (4, 935, 40, "#151027")))),
                 ((cl % _clouds("#fff1e8", 0.5), cl % _clouds("#9080b0", 0.16), "slide", 230),)),
        "sky": (True,
                _pic(_sky(("#5aa6ea", "#8fc6f5", "#c5e2fa", "#eef7fe")) + _glow(1250, 170, 330, "#ffffff", 0.55)),
                _pic(_sky(("#081428", "#132a4c", "#22406a", "#35547a")) + _stars(6, 110, 0.9, 700) + _moon(1250, 190, 40, "#0d1e3a")),
                ((cl % _clouds("#ffffff", 0.92), cl % _clouds("#b8c8e6", 0.2), "slide", 170),)),
        "dusk": (True,
                 _pic(_sky(("#57539a", "#a070a8", "#e98d7c", "#ffc78e")) + _glow(800, 720, 420, "#ffe0a6", 0.9) + "<circle cx='800' cy='728' r='58' fill='#ffedc2'/>"
                      + _land(((12, 700, 60, "#9a6695", 16, 40), (13, 790, 60, "#6c4680", 14, 40), (14, 880, 50, "#412d5c", 10, 40)))),
                 _pic(_sky(("#090818", "#1c1436", "#40264e", "#6e3a55")) + _stars(9, 100, 0.85, 520) + _glow(800, 730, 360, "#b0607a", 0.45)
                      + _land(((12, 700, 60, "#2a1d40", 16, 40), (13, 790, 60, "#1d1430", 14, 40), (14, 880, 50, "#110c20", 10, 40)))),
                 ((cl % _clouds("#ffd8c4", 0.42), cl % _clouds("#8070a8", 0.15), "slide", 230),)),
        "night": (True,
                  _pic(_sky(("#7888cc", "#a9b3e4", "#d3d4f1", "#ecebf8")) + _stars(3, 80, 0.9, 520) + _moon(1240, 210, 44, "#8c9ad6")
                       + _land(((15, 760, 60, "#98a0d4", 14, 40), (16, 860, 50, "#7880bd", 10, 40)))),
                  _pic(_sky(("#040716", "#0b1232", "#18234c", "#2a3660")) + _stars(3, 170, 1.0, 700) + _moon(1240, 210, 44, "#080e28")
                       + _land(((15, 760, 60, "#0c1230", 14, 40), (16, 860, 50, "#070a1c", 10, 40)))),
                  ((_STREAK % ("16%", "8%", 130, ".95"), _STREAK % ("16%", "8%", 130, ".95"), "streak", 9),
                   (_STREAK % ("56%", "16%", 96, ".9"), _STREAK % ("56%", "16%", 96, ".9"), "streak", 14))),
        "aurora": (True,
                   _pic(_sky(("#cfe6ee", "#dceef0", "#e9f4f1", "#f4f8f6")) + _land(((18, 800, 36, "#c2d6e0"), (19, 880, 34, "#a9c2d0", 14, 16), (20, 950, 26, "#8fadbf", 16, 14)))),
                   _pic(_sky(("#030c18", "#07182a", "#0c2636", "#143642")) + _stars(4, 150, 0.9, 640)
                        + _land(((18, 800, 36, "#0a1c28"), (19, 880, 34, "#06121b", 14, 16), (20, 950, 26, "#030a10", 16, 14)))),
                   ((_RIBBON % ("2%", "50%", "50% 50%", "38%", "rgba(70,200,150,.34)"), _RIBBON % ("2%", "50%", "50% 50%", "38%", "rgba(60,235,160,.50)"), "sway", 38),
                    (_RIBBON % ("12%", "42%", "45% 50%", "64%", "rgba(140,120,225,.26)"), _RIBBON % ("12%", "42%", "45% 50%", "64%", "rgba(140,110,245,.42)"), "sway", 52),
                    (_RIBBON % ("0%", "34%", "30% 50%", "52%", "rgba(90,210,210,.20)"), _RIBBON % ("0%", "34%", "30% 50%", "52%", "rgba(80,220,230,.30)"), "sway", 67))),
        "snow": (True,
                 _pic(_sky(("#c4d4e6", "#dbe6f0", "#edf2f7", "#f8fafc")) + _land(((22, 690, 40, "#d3deea"), (23, 780, 44, "#e3ebf3"), (24, 880, 40, "#f1f5f9"), (25, 950, 24, "#ffffff")))),
                 _pic(_sky(("#0b1320", "#172235", "#26344c", "#33435c")) + _stars(7, 60, 0.6, 420)
                      + _land(((22, 690, 40, "#2a3850"), (23, 780, 44, "#35445e"), (24, 880, 40, "#42526d"), (25, 950, 24, "#52637f")))),
                 ((fl % (_flakes(1, 16, 1.0), 360, 360), fl % (_flakes(1, 16, 0.75), 360, 360), "fall", 15),
                  (fl % (_flakes(2, 7, 0.8), 360, 360), fl % (_flakes(2, 7, 0.55), 360, 360), "fall", 24))),
        "paper": (False,
                  "repeating-linear-gradient(0deg, rgba(120,100,70,.035) 0 1px, transparent 1px 3px), radial-gradient(120% 90% at 50% 30%, #faf6ec, #ece4d2)",
                  "repeating-linear-gradient(0deg, rgba(255,240,210,.02) 0 1px, transparent 1px 3px), radial-gradient(120% 90% at 50% 30%, #2a2823, #1c1a17)", ()),
    }


class _Scenes(dict):
    """The scenes, drawn when one is first asked for, not as the add-on loads (3.11.5: drawing all seven, their
    night versions too, was the largest single part of loading it, and most launches use none or one)."""
    built = False

    def _build(self):
        if not self.built:
            self.built = True
            dict.update(self, _scenes())
        return self

    def __getitem__(self, k):
        return dict.__getitem__(self._build(), k)

    def __contains__(self, k):
        return dict.__contains__(self._build(), k)

    def __iter__(self):
        return dict.__iter__(self._build())

    def __len__(self):
        return dict.__len__(self._build())

    def __eq__(self, other):
        return dict.__eq__(self._build(), other)

    def keys(self):
        return dict.keys(self._build())

    def items(self):
        return dict.items(self._build())

    def get(self, k, default=None):
        return dict.get(self._build(), k, default)


SCENES = _Scenes()
ORDER = ("dawn", "sky", "dusk", "night", "aurora", "snow", "paper")
DAY = ("dawn", "sky", "dusk", "night")  # Follow the day's four: never picked one by one (the picture says what time it is)
PICKS = ("aurora", "snow", "paper")  # with None, Follow the day and a photo's +: one line of the window

_MOVES = {
    "slide": "@keyframes dc-bg-slide { from { transform: translateX(0); } to { transform: translateX(-50%); } }",
    "fall": "@keyframes dc-bg-fall { from { transform: translateY(0); } to { transform: translateY(360px); } }",
    "sway": "@keyframes dc-bg-sway { 0% { transform: translateX(-8%) skewX(-6deg); } 50% { transform: translateX(8%) skewX(6deg); } 100% { transform: translateX(-8%) skewX(-6deg); } }",
    "streak": ("@keyframes dc-bg-streak { 0% { transform: translate(-30px, -18px) rotate(24deg); opacity: 0; } 4% { opacity: 1; }"
               " 12% { transform: translate(300px, 132px) rotate(24deg); opacity: 0; } 100% { transform: translate(300px, 132px) rotate(24deg); opacity: 0; } }"),
}


def names():
    """What each scene is called, in the reader's language."""
    return {"aurora": t("Aurora"), "snow": t("Snow"), "paper": t("Paper")}


PHOTOS_MAX = 8
DIM_MAX = 80  # the veil over a picture, in hundredths
TEXT = {"small": 0.9, "normal": 1.0, "large": 1.15, "larger": 1.3}  # card text on the review screen


def scene_now(hour):
    """Follow the day: the scene for this hour of the person's clock."""
    return "dawn" if 5 <= hour < 9 else "sky" if 9 <= hour < 17 else "dusk" if 17 <= hour < 21 else "night"


def picked(cfg):
    """What the person picked: "" (none), "day" (follow the day), a scene's id, a look's id or "photo" (only with one kept)."""
    what = str(cfg.get("backdrop") or "")
    if what == "photo":
        return "photo" if photo_name(cfg) else ""
    if what in DAY:
        return "day"  # one of the day's four, picked on its own for a day
    return what if what == "day" or what in PICKS or what in looks.IDS else ""


def dim(cfg):
    d = cfg.get("backdrop_dim")
    if not isinstance(d, int) or isinstance(d, bool):
        d = 55 if cfg.get("backdrop_soft") else 0  # the switch it was for a day
    return max(0, min(DIM_MAX, d))


def chosen(cfg, hour=12):
    """The setting as it can be drawn: (what, card, dim). what: "" (none), a scene's id or "photo"."""
    what = picked(cfg)
    if what == "day":
        what = scene_now(hour)
    if what in looks.IDS:
        return what, "sheet", 0  # a look frames the card its own way, and its wall is a pattern: nothing to dim
    card = cfg.get("backdrop_card")
    return what, (card if card in CARD else "plain"), dim(cfg)  # 3.11.5: words on the picture unless a sheet was picked


def _photo_ok_name(name):
    name = str(name or "")
    stem, _dot, ext = name.rpartition(".")
    return stem.startswith("photo-") and stem[6:].isdigit() and ext in PHOTO_TYPES


def photos(cfg):
    """The kept photos' file names (plain names of ours, never a path), oldest first."""
    got = cfg.get("backdrop_photos")
    names = [str(n) for n in got if _photo_ok_name(n)] if isinstance(got, list) else []
    one = str(cfg.get("backdrop_photo") or "")
    if _photo_ok_name(one) and one not in names:
        names.append(one)  # the one photo there was for a day
    return names[:PHOTOS_MAX]


def photo_name(cfg):
    """The photo in use: its file name, or ""."""
    name = str(cfg.get("backdrop_photo") or "")
    return name if _photo_ok_name(name) and name in photos(cfg) else ""


def photo_ok(path, size):
    """A file a person picked: one of the picture types, not past the ceiling."""
    return str(path).rpartition(".")[2].lower() in PHOTO_TYPES and 0 < size <= PHOTO_MAX


FONTS = {"card": "",  # as the note type has it
         "sans": '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",sans-serif',
         "serif": '"Iowan Old Style",Charter,"Palatino Linotype",Georgia,serif',
         "round": 'ui-rounded,"SF Pro Rounded","Arial Rounded MT Bold",Nunito,system-ui,sans-serif'}


def text_look(cfg):
    """(scale, font family or "") for card text on the review screen."""
    return TEXT.get(cfg.get("card_text"), 1.0), FONTS.get(cfg.get("card_font"), "")


def text_js(scale, font=""):
    """Card text on the review screen: a step smaller or larger (everything on the card with it; a session's own
    size, when it varies, multiplies it), and in another face (the card's own where a part of it names one)."""
    css = ((":root{--dc-text-z:%s;}#qa{zoom:calc(var(--dc-text-z, 1) * var(--dc-bg-fs, 1));}" % float(scale)) if scale != 1 else "") + (
        "#qa{font-family:%s !important;}" % font if font else "")
    return ("(function(c){var e=document.getElementById('dc-text');if(e){e.remove();}if(!c){return;}"
            "e=document.createElement('style');e.id='dc-text';e.textContent=c;document.head.appendChild(e);})(%s);" % _json.dumps(css))


def moving(what):
    return bool(what) and what in SCENES and SCENES[what][0]


def ground(what, night, photo_url=""):
    """A scene's still picture as one CSS background (its thumbnail too)."""
    if what == "photo":
        dim = "linear-gradient(rgba(0,0,0,.38), rgba(0,0,0,.38)), " if night else ""
        return dim + "url('%s') center / cover no-repeat" % photo_url.replace("'", "%27")
    return SCENES[what][2 if night else 1]


# 3.11.5: a session's look. With Vary on, one combination is drawn as a review begins and kept till it's left
# (nothing shifts between a question and its answer, or card to card), from the kinds picked: the card's width (in
# hundredths of the widest it goes as it is: never wider), where it sits, how its lines are set, and its text's size.
# So nobody learns a card by where its words fall; a one-line card, which no width re-wraps, still moves.
VARY = ("width", "place", "align", "size")
WIDTHS = (76, 82, 88, 94, 100)
PLACES_H = ("", "left", "right")  # "" as it is (centred)
PLACES_V = ("", "", "upper", "middle")
ALIGNS = ("", "", "left")  # as the card has it, or from the left (the easy one to read; never the right)
SIZES = (0.95, 1.0, 1.08)


def vary(cfg):
    """The kinds that vary: a list of VARY's (3.11.4's switch, on, was the width alone)."""
    got = cfg.get("backdrop_vary")
    if got is True:
        return ["width"]
    return [k for k in VARY if isinstance(got, list) and k in got]


def draw_look(kinds, pick):
    """One session's look from the kinds picked ({} with none). pick: random.choice."""
    out = {}
    if "width" in kinds:
        out["w"] = pick(WIDTHS) / 100.0
    if "place" in kinds:
        out["h"], out["v"] = pick(PLACES_H), pick(PLACES_V)
    if "align" in kinds:
        out["a"] = pick(ALIGNS)
    if "size" in kinds:
        out["z"] = pick(SIZES)
    return out


def session_js(look):
    return "if(window.dcBackdrop){dcBackdrop.look(%s);}" % _json.dumps(look or {})


def view(cfg, night, kind, photo_url="", look=None, hour=12, accent=("#2e7d32", "#ffffff"), base=""):
    """What a page is told to draw, or None (no background). kind: "deck" (Decks), "over" (Overview),
    "card" (the review screen), "bar" (the top bar, a bottom bar). accent, base: a look's own (looks.css)."""
    what, card, veil = chosen(cfg, hour)
    if not what:
        return None
    if what in looks.IDS:
        col = looks.hue(cfg, what)
        return {"bg": looks.wall(what, col, night), "layers": [], "keys": "", "night": bool(night), "card": card, "dim": 0, "kind": kind,
                "look": dict(look or {}) if kind == "card" else {}, "outfit": what, "pip": bool(cfg.get("sev", True)),
                "css": looks.css(what, col, night, kind, accent, base)}
    layers = []
    if what in SCENES:
        for day_css, night_css, move, secs in SCENES[what][3]:
            layers.append({"css": night_css if night else day_css, "move": move, "secs": secs})
    moves = sorted(set(x["move"] for x in layers))
    return {"bg": ground(what, night, photo_url), "layers": layers, "keys": " ".join(_MOVES[m] for m in moves),
            "night": bool(night), "card": card, "dim": veil / 100.0, "kind": kind,
            "look": dict(look or {}) if kind == "card" else {}}


# The page's side. dcBackdrop.set(view, box, played, live): draws (or, view null, clears); at(box) moves the
# picture when the window or the page in it has moved; go(played, ms) plays a moving scene from where the
# window's clock says, ms long. box: [x, y, w, h], the page's place in the window and the window's size.
JS = r"""
(function () {
  if (window.dcBackdrop) { return; }
  var timer = null;
  function still() { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }
  function el(id) { return document.getElementById(id); }
  function studied(on) {  /* Anki's Studied line: in the deck list with a picture on, where Anki has it without, on this page as on the next */
    var l = el('studiedToday'), t = document.querySelector('center > table[cellpadding="3"]'), r = document.querySelector('tr.dc-st');
    if (!l || !t) { return; }
    if (on && !r) { r = t.insertRow(-1); r.className = 'dc-st'; r.insertCell(0).colSpan = 12; r.cells[0].appendChild(l); }
    else if (!on && r) { t.parentNode.insertBefore(l, t.nextSibling); r.remove(); }
  }
  function drop() { ['dc-bg', 'dc-bg-css'].forEach(function (i) { var e = el(i); if (e) { e.remove(); } }); document.documentElement.classList.remove('dc-bg-on', 'dc-bg-sheet', 'dc-bg-plain', 'dc-lk', 'dc-lk-night', 'dc-lk-pip', 'dc-lk-top', 'dc-lk-foot'); if (document.body) { document.body.classList.remove('dc-lk-over'); } }
  function place(box) {
    var b = el('dc-bg');
    if (!b || !box) { return; }
    b.style.left = (-box[0]) + 'px'; b.style.top = (-box[1]) + 'px'; b.style.width = box[2] + 'px'; b.style.height = box[3] + 'px';
  }
  function go(played, ms) {
    var b = el('dc-bg');
    if (!b || still() || !b.getAnimations) { return; }
    var all = [];
    [].forEach.call(b.querySelectorAll('.dc-bg-l'), function (l) { all = all.concat(l.getAnimations()); });
    all.forEach(function (a) { try { a.currentTime = played; if (ms > 0) { a.play(); } else { a.pause(); } } catch (x) { /* a layer that went */ } });
    clearTimeout(timer);
    if (ms > 0) { timer = setTimeout(function () { all.forEach(function (a) { try { a.pause(); } catch (x) { /* gone */ } }); }, ms); }
  }
  // Anki's deck list as wide as the board under it (whatever width the board has here)
  function deckw() {
    var b = el('due-crew'), w = b ? Math.round(b.getBoundingClientRect().width) : 0;
    var keep = {};
    if (w > 200) { document.documentElement.style.setProperty('--dc-bg-deckw', w + 'px'); keep['--dc-bg-deckw'] = w + 'px'; }
    // and in the board's own colours (its Theme can differ from Anki's): its ground, ink, muted ink and line
    if (b) {
      var cs = getComputedStyle(b);
      [['bg', 'card'], ['ink', 'ink'], ['muted', 'mute'], ['line', 'line']].forEach(function (p) {
        var v = cs.getPropertyValue('--dc-' + p[0]).trim();
        if (v) { document.documentElement.style.setProperty('--dc-bg-' + p[1], v); keep['--dc-bg-' + p[1]] = v; }
      });
    }
    try { if (b) { sessionStorage.setItem('dcBgDeck', JSON.stringify(keep)); } } catch (x) { /* not kept: measured again */ }
  }
  window.addEventListener('resize', function () { if (el('dc-bg')) { deckw(); } });
  // Words on the picture: a card's timer that its note type colours into the card's own ground (there, never
  // seen) would show on a picture, in the halo. One that can't be read on the card isn't shown here either.
  function lum(c) {
    var m = /rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/.exec(c || '');
    if (!m || (m[4] !== undefined && parseFloat(m[4]) < 0.5)) { return null; }
    var v = [m[1], m[2], m[3]].map(function (x) { x = parseFloat(x) / 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); });
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
  }
  var TIMERS = '[class*="timer" i],[id*="timer" i],[class*="countdown" i],[id*="countdown" i],#s2';
  function hush() {
    if (!document.documentElement.classList.contains('dc-bg-plain') || !document.body) { return; }
    var night = /night/i.test(document.body.className + ' ' + document.documentElement.className);
    var bg = lum(getComputedStyle(document.body).backgroundColor);
    if (bg === null) { bg = night ? 0.02 : 1; }  // no ground of its own: Anki's page
    function unseen(e) {
      var col = getComputedStyle(e).color, c = lum(col);
      return c === null ? /rgba?\(/.test(col) : (Math.max(c, bg) + 0.05) / (Math.min(c, bg) + 0.05) < 1.6;  // see-through ink, or ink in the ground's colour
    }
    var q = document.getElementById('qa');
    if (!q) { return; }
    var seen = [].slice.call(q.querySelectorAll(TIMERS));
    // and anything that reads as a clock (0:08), whatever its note type calls it
    [].forEach.call(q.querySelectorAll('span,div,p,b,i,small'), function (e) {
      if (!e.children.length && /^\s*\d{1,2}:\d{2}\s*$/.test(e.textContent || '') && seen.indexOf(e) < 0) { seen.push(e); }
    });
    seen.forEach(function (e) { if (e.style.visibility !== 'hidden' && unseen(e)) { e.style.setProperty('visibility', 'hidden', 'important'); e.style.textShadow = 'none'; } });
  }
  // a card's script draws its timer after the card, and again as it ticks: looked at again whenever the card changes
  var hushing = 0;
  function watch() {
    var q = document.getElementById('qa');
    if (!q || q._dcHush || typeof MutationObserver === 'undefined') { return; }
    q._dcHush = 1;
    new MutationObserver(function () { if (!hushing) { hushing = setTimeout(function () { hushing = 0; hush(); }, 60); } }).observe(q, { childList: true, subtree: true, characterData: true });
  }
  // At night Anki turns Chromium's forced dark mode on, which repaints the dark shapes inside a drawn (SVG) picture
  // light: the land goes white, the moon full. A bitmap is left as it is, so at night the scene is drawn once to
  // a canvas and shown as that (kept for the page's session; till it's ready, the sky's own dark, never the wrong picture).
  function bitmap(el, bg, night) {
    var m = /url\("(data:image\/svg\+xml,[^"]+)"\)/.exec(bg || '');
    if (!night || !m) { return; }
    var key = 'dcBgPng:' + m[1].length + ':' + m[1].slice(-48);
    function show(u) { el.style.backgroundImage = 'url("' + u + '")'; el.style.backgroundSize = 'cover'; el.style.backgroundPosition = 'center'; }
    try { var kept = sessionStorage.getItem(key); if (kept) { show(kept); return; } } catch (x) { /* not kept */ }
    el.style.backgroundImage = 'none';
    var im = new Image();
    im.onload = function () {
      try {
        var cv = document.createElement('canvas'); cv.width = 1600; cv.height = 1000;
        cv.getContext('2d').drawImage(im, 0, 0, 1600, 1000);
        var u = cv.toDataURL('image/jpeg', 0.9);
        show(u);
        try { sessionStorage.setItem(key, u); } catch (x) { /* drawn again next time */ }
      } catch (x) { el.style.backgroundImage = ''; }
    };
    im.onerror = function () { el.style.backgroundImage = ''; };
    im.src = m[1];
  }
  // a look's wall at night, behind a card: its picture as a bitmap at its own size, the rest of the background as it is
  function wall(el, bg) {
    var m = /url\("(data:image\/svg\+xml,[^"]+)"\)/.exec(bg || '');
    if (!m) { return; }
    var key = 'dcLkPng:' + m[1].length + ':' + m[1].slice(-48), rest = bg.slice(m.index + m[0].length);
    function show(u) { el.style.background = 'url("' + u + '")' + rest; }
    try { var kept = sessionStorage.getItem(key); if (kept) { show(kept); return; } } catch (x) { /* not kept */ }
    el.style.background = rest.slice(rest.indexOf('linear-gradient('));  // the ground alone, till it's drawn
    var im = new Image();
    im.onload = function () {
      try {
        var cv = document.createElement('canvas'); cv.width = im.naturalWidth; cv.height = im.naturalHeight;
        cv.getContext('2d').drawImage(im, 0, 0);
        var u = cv.toDataURL('image/png');
        show(u);
        try { sessionStorage.setItem(key, u); } catch (x) { /* drawn again next time */ }
      } catch (x) { /* the ground alone */ }
    };
    im.src = m[1];
  }
  window.dcBackdrop = {
    at: place, go: go, bitmap: bitmap,
    hush: function () { hush(); watch(); setTimeout(hush, 350); },
    // a session's look (backdrop.draw_look): the card's width, where it sits, how its lines are set, its text's size
    look: function (L) {
      var r = document.documentElement.style, H = { left: ['5vw', 'auto'], right: ['auto', '5vw'] }, V = { upper: '11vh', middle: '24vh' };
      L = L || {};
      function put(name, val) { if (val) { r.setProperty(name, val); } else { r.removeProperty(name); } }
      put('--dc-bg-w', L.w ? String(L.w) : '');
      put('--dc-bg-ml', H[L.h] ? H[L.h][0] : ''); put('--dc-bg-mr', H[L.h] ? H[L.h][1] : '');
      put('--dc-bg-mt', V[L.v] || '');
      put('--dc-bg-ta', L.a === 'left' ? 'left' : '');
      put('--dc-bg-fs', L.z && L.z !== 1 ? String(L.z) : '');
    },
    set: function (V, box, played, live) {
      drop();
      studied(!!V);
      if (!V || !document.body) { return; }
      var veil = (V.night ? 'rgba(18,18,22,' : 'rgba(255,255,255,') + (V.dim || 0) + ')', ink = V.night ? '#f2f2f7' : '#1c1c1e', halo = V.night ? 'rgba(10,10,14,.85)' : 'rgba(255,255,255,.9)';
      // (color-scheme: Anki turns Chromium's forced dark mode on at night, which repaints a dark picture light: the picture is ours, as drawn)
      var css = '#dc-bg{position:fixed;z-index:-1;overflow:hidden;pointer-events:none;color-scheme:only light;background:' + V.bg + ';}' +
        '#dc-bg *{color-scheme:only light;}' +
        '#dc-bg .dc-bg-l{position:absolute;animation-timing-function:linear;animation-iteration-count:infinite;animation-play-state:paused;will-change:transform;}' +
        '#dc-bg .dc-bg-soft{position:absolute;inset:0;background:' + veil + ';}' +
        'html.dc-bg-on{background:none !important;}' + V.keys;
      var FONT = '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif', cardc = V.night ? '#2c2c2e' : '#ffffff',
          edge = V.night ? 'rgba(255,255,255,.14)' : 'rgba(0,0,0,.08)', tint = V.night ? 'rgba(255,255,255,.09)' : 'rgba(0,0,0,.055)',
          mute = V.night ? '#a1a1a6' : '#6b6b70', lift = '0 1px 3px rgba(0,0,0,.10),0 8px 28px rgba(0,0,0,.12)';
      if (V.kind === 'bar') {
        // Anki's bars go clear, and the top bar's tabs are one pill in the board's look (Anki's slabs read as cut off on a picture)
        css += 'html.dc-bg-on body,html.dc-bg-on #outer,html.dc-bg-on #header,html.dc-bg-on .header{background:transparent !important;border-color:transparent !important;box-shadow:none !important;}' +
          'html.dc-bg-on body{text-shadow:0 0 6px ' + halo + ';}' +
          // the tabs' pill in the bar's middle, where Due Crew's chips are (one line)
          'html.dc-bg-on .header{padding:4px 0 !important;}' +  // (never a height of the window's: Anki sizes the bar by what's in it)
          'html.dc-bg-on .toolbar{background:' + cardc + ' !important;border:1px solid ' + edge + ' !important;border-radius:999px !important;padding:2px 5px !important;margin:0 !important;' +
          'box-shadow:0 1px 2px rgba(0,0,0,.10),0 2px 8px rgba(0,0,0,.08) !important;text-shadow:none;display:inline-flex;align-items:center;gap:1px;}' +
          'html.dc-bg-on .toolbar .hitem{background:transparent !important;border:0 !important;border-radius:999px !important;box-shadow:none !important;padding:4px 12px !important;margin:0 !important;' +
          'font:650 13px/1.3 ' + FONT + ';}' +
          'html.dc-bg-on .toolbar .hitem:hover{background:' + tint + ' !important;text-decoration:none;}' +
          // a bottom bar's buttons in the same pill (not Quiet review's bar: it has its own look)
          'html.dc-bg-on body:not(.dc-quiet) #outer button:not(#dc-look){-webkit-appearance:none;appearance:none;background:' + cardc + ' !important;color:' + ink + ' !important;' +
          'border:1px solid ' + edge + ' !important;border-radius:999px !important;padding:0 14px !important;height:28px;min-width:0;font:600 13px/1 ' + FONT + ';' +
          'box-shadow:0 1px 2px rgba(0,0,0,.10),0 2px 8px rgba(0,0,0,.08) !important;text-shadow:none;cursor:pointer;}' +
          'html.dc-bg-on body:not(.dc-quiet) #outer button:not(#dc-look):hover{filter:brightness(' + (V.night ? '1.18' : '.96') + ');}' +
          'html.dc-bg-on body:not(.dc-quiet) #outer button:focus-visible{outline:2px solid ' + ink + ' !important;outline-offset:2px;}';
      } else if (V.kind === 'card') {
        css += 'html.dc-bg-on #dc-quiet-foot{background:transparent !important;}' +
          'html.dc-bg-sheet #qa{background:inherit;position:relative;transform:translateZ(0);max-width:calc(min(100vw - 44px, max(780px, 56vw)) * var(--dc-bg-w, 1));margin:var(--dc-bg-mt, 22px) var(--dc-bg-mr, auto) 22px var(--dc-bg-ml, auto);text-align:var(--dc-bg-ta);padding:22px 26px;border-radius:14px;box-sizing:border-box;' +
          'box-shadow:0 1px 3px rgba(0,0,0,.12),0 8px 28px rgba(0,0,0,.14);}' +
          'html.dc-bg-on #qa{zoom:calc(var(--dc-text-z, 1) * var(--dc-bg-fs, 1));}' +
          'html.dc-bg-plain #qa{max-width:calc(100% * var(--dc-bg-w, 1));margin:var(--dc-bg-mt, 0px) var(--dc-bg-mr, auto) 0 var(--dc-bg-ml, auto);text-align:var(--dc-bg-ta);text-shadow:0 0 2px ' + halo + ',0 0 8px ' + halo + ',0 0 14px ' + halo + ';}';
      } else {
        // Decks and Overview: Anki's deck list as a card of the board's (its ground, corners, shadow and type), so it
        // isn't the odd one out above the board; the line under it reads on the picture
        var T = 'html.dc-bg-on center > table[cellpadding="3"]';
        css += 'html.dc-bg-on body{background:transparent !important;}' +
          T + '{color-scheme:only light;background:var(--dc-bg-card,' + cardc + ') !important;color:var(--dc-bg-ink,' + ink + ');border:1px solid var(--dc-bg-line,' + edge + ') !important;border-radius:12px !important;padding:12px 14px 12px !important;' +
          'box-shadow:0px 2px 1px -1px rgba(20,20,20,.12),0px 1px 1px 0px rgba(20,20,20,.06),0px 1px 3px 0px rgba(20,20,20,.04) !important;' +
          'width:var(--dc-bg-deckw, 640px);max-width:calc(100vw - 32px);box-sizing:border-box;border-collapse:separate;border-spacing:0;' +
          'font-family:' + FONT + ';font-size:14px;line-height:1.35;text-align:left;font-variant-numeric:tabular-nums;}' +
          T + ' th{font-size:12px;font-weight:600;color:var(--dc-bg-mute,' + mute + ');border-bottom:1px solid var(--dc-bg-line,' + edge + ');padding:2px 10px 8px;}' +
          T + ' th.count,' + T + ' td:not(.decktd):not(.opts){text-align:right;width:62px;min-width:62px;}' +
          T + ' tr.top-level-drag-row td{padding:0 !important;height:6px;line-height:6px;font-size:1px;}' +
          T + ' tr.deck td{padding:7px 10px !important;border:0 !important;}' +
          T + ' td.decktd{width:100%;max-width:none;}' +
          T + ' .current td,' + T + ' tr.deck:hover td{background:' + tint + ' !important;}' +
          T + ' a.deck{font-weight:600;color:var(--dc-bg-ink,' + ink + ');}' +
          // 3.11.5: Anki's Studied line is the card's last line (glue.render._studied_in): a rule over it, centred, no pill
          T + ' tr.dc-st td{padding:11px 10px 0 !important;border:0 !important;border-top:1px solid var(--dc-bg-line,' + edge + ') !important;text-align:center !important;width:auto !important;background:transparent !important;}' +
          // nothing in it answers a pointer: it takes no hover, so the row above keeps its own and the rule over it stays still
          T + ' tr.dc-st{pointer-events:none;}' +
          T + ' tr.dc-st:hover td{background:transparent !important;}' +
          T + ' #studiedToday{display:block;background:none;border:0;border-radius:0;padding:0;margin:0;box-shadow:none;font:500 12px/1.3 ' + FONT + ';color:var(--dc-bg-mute,' + mute + ');}' +
          'html.dc-bg-on #studiedToday{display:inline-block;background:var(--dc-bg-card,' + cardc + ');border:1px solid var(--dc-bg-line,' + edge + ');border-radius:999px;padding:5px 14px;margin:14px 0 6px;' +
          'font:500 12.5px/1.3 ' + FONT + ';color:' + mute + ';box-shadow:0 1px 2px rgba(0,0,0,.08);}';
        if (V.kind === 'over') {
          // Overview (3.11.5): no card round it. The deck's name, its counts and Study Now sit on the picture, with a halo to read by
          css += 'html.dc-bg-on body > center{font-family:' + FONT + ';color:' + ink + ';text-shadow:0 0 2px ' + halo + ',0 0 8px ' + halo + ',0 0 16px ' + halo + ';}' +
            'html.dc-bg-on body > center h3{font-size:17px;font-weight:650;margin:4px 0 12px;}' +
            'html.dc-bg-on body > center button{border-radius:999px !important;text-shadow:none;}' +
            'html.dc-bg-on body > center #dc-heat{text-shadow:none;}';
        }
      }
      var st = document.createElement('style'); st.id = 'dc-bg-css'; st.textContent = css + (V.css || ''); document.head.appendChild(st);
      var b = document.createElement('div'); b.id = 'dc-bg'; b.setAttribute('aria-hidden', 'true');
      (V.layers || []).forEach(function (L) {
        var l = document.createElement('div'); l.className = 'dc-bg-l';
        l.style.cssText = L.css + ';animation-name:dc-bg-' + L.move + ';animation-duration:' + L.secs + 's;';
        b.appendChild(l);
      });
      if (V.dim) { var s = document.createElement('div'); s.className = 'dc-bg-soft'; b.appendChild(s); }
      if (!V.outfit) { b.style.backgroundColor = V.night ? '#0a1024' : ''; }
      document.body.appendChild(b);
      if (!V.outfit) { bitmap(b, V.bg, V.night); }
      else if (V.night && V.kind === 'card') { wall(b, V.bg); }  // (a look's other pages have forced dark off)
      document.documentElement.classList.add('dc-bg-on');
      if (V.outfit) {  // a look's own styles go by these (looks/)
        var has = document.documentElement.classList;
        has.add('dc-lk');
        if (V.night) { has.add('dc-lk-night'); }
        if (V.pip) { has.add('dc-lk-pip'); }
        if (V.kind === 'bar') { has.add(document.querySelector('.toolbar') ? 'dc-lk-top' : 'dc-lk-foot'); }
        if (V.kind === 'over') { document.body.classList.add('dc-lk-over'); }
      }
      if (V.kind === 'card') { document.documentElement.classList.add(V.card === 'plain' ? 'dc-bg-plain' : 'dc-bg-sheet'); }
      if (V.kind === 'card') { window.dcBackdrop.look(V.look); }
      if (V.kind === 'card') { window.dcBackdrop.hush(); }
      if (V.kind === 'deck' || V.kind === 'over') {
        // as the board was when this page last measured it (a page built again doesn't jump), then measured anew
        try { var kept = JSON.parse(sessionStorage.getItem('dcBgDeck') || '{}'); Object.keys(kept).forEach(function (k) { if (/^--dc-bg-[a-z]+$/.test(k)) { document.documentElement.style.setProperty(k, String(kept[k])); } }); } catch (x) { /* none kept */ }
      }
      if (V.kind === 'deck') { [0, 300, 1200].forEach(function (ms) { setTimeout(deckw, ms); }); }
      place(box || [0, 0, window.innerWidth, window.innerHeight]);
      if (V.layers && V.layers.length) { go(played || 0, live || 0); }
    }
  };
})();
"""


def set_js(v, box, played=0, live=0):
    """The page's script and one call: draw this view here (None: clear)."""
    return JS + "dcBackdrop.set(%s, %s, %d, %d);" % (_json.dumps(v), _json.dumps([int(x) for x in box]), int(played), int(live))


HUSH_JS = "if(window.dcBackdrop){dcBackdrop.hush();}"  # a card was drawn: its hidden timer stays hidden


def at_js(box):
    return "if(window.dcBackdrop){dcBackdrop.at(%s);}" % _json.dumps([int(x) for x in box])


def go_js(played, live):
    return "if(window.dcBackdrop){dcBackdrop.go(%d, %d);}" % (int(played), int(live))


def clock(played, since, until, now):
    """The window's clock for a moving scene: how many ms it has played by now. It played from `since`
    until `until` (both monotonic seconds; None: at rest) after `played` ms before that."""
    if since is None:
        return played
    return played + max(0, int((min(now, until) - since) * 1000))


# Due Crew's chips in a bottom bar, on the line of Anki's own buttons: Look (bottom left, Decks and Overview) and
# the dance floor's folded chip (bottom right, Decks). In Due Crew's pill, the accent's ink.
def _chip_css(accent, night, side):
    ground, edge = ("#2c2c2e", "rgba(255,255,255,.16)") if night else ("#ffffff", "rgba(0,0,0,.10)")
    return ("position:fixed;%s:12px;bottom:9px;z-index:5;-webkit-appearance:none;appearance:none;margin:0;display:inline-flex;align-items:center;gap:7px;"
            "height:28px;box-sizing:border-box;border-radius:14px;border:1px solid %s;background:%s;color:%s;--dc-accent:%s;"
            "font:650 13px/1 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;letter-spacing:0;text-shadow:none;"
            "box-shadow:0 1px 2px rgba(0,0,0,.10),0 2px 8px rgba(0,0,0,.08);cursor:pointer;min-width:0;" % (side, edge, ground, accent, accent))


LOOK_NEW = 2  # raised when Look gains a switch: a dot on its button until it's next opened (cfg look_seen)


def button_html(accent="#2e7d32", night=False, fresh=False):
    swatch = ("<span aria-hidden='true' style='width:14px;height:14px;border-radius:4px;flex:none;"
              "background:linear-gradient(160deg,%s 0 46%%,rgba(255,255,255,.75) 46%% 54%%,%s 54%%);opacity:.9;'></span>" % (accent, accent))
    return ('<button id="dc-look" class="dc-chip" title="%s" onclick="pycmd(\'duecrew:lookopen\');return false;" style="%spadding:0 13px 0 9px;">%s%s%s</button>'
            % (t("Background and more"), _chip_css(accent, night, "left"), swatch, t("Look"),
               "<span id='dc-look-new' aria-label='%s' style='width:7px;height:7px;border-radius:50%%;background:%s;flex:none;'></span>" % (t("New"), accent) if fresh else ""))


def song_html(record, n, fresh, accent="#2e7d32", night=False):
    """The folded dance floor's chip, in the Decks bar. record: its picture (board.DANCE_RECORD)."""
    ink = "#f2f2f7" if night else "#1c1c1e"
    said = t("Open the dance floor")
    return ('<button id="dc-song" class="dc-chip" title="%s" aria-label="%s" onclick="pycmd(\'duecrew:dancechip\');return false;" style="%spadding:0 11px 0 3px;color:%s;">'
            '<span style="width:22px;height:22px;display:block;flex:none;">%s</span><span>&#9834;%s</span>%s</button>'
            % (said, said, _chip_css(accent, night, "right"), ink, record, " %d" % n if n else "", '<b style="color:#d99a00">&#9733;</b>' if fresh else ""))


# on Anki's buttons' line, whatever height the bar gives them; again when the bar changes size
LINE_JS = ("(function(){function line(){var b=document.querySelector('#outer button:not(.dc-chip)');if(!b){return;}var r=b.getBoundingClientRect();"
           "if(!r.height){return;}[].forEach.call(document.querySelectorAll('.dc-chip'),function(e){e.style.height=Math.round(r.height)+'px';"
           "e.style.borderRadius=Math.round(r.height/2)+'px';e.style.top=Math.round(r.top)+'px';e.style.bottom='auto';});}"
           "window.dcChipLine=line;line();setTimeout(line,200);setTimeout(line,900);if(!window.dcChipHeard){window.dcChipHeard=1;window.addEventListener('resize',function(){window.dcChipLine();});}})();")


def song_js(html):
    """The Decks bar's song chip as it is now (None: none)."""
    return ("(function(h){var e=document.getElementById('dc-song');if(e){e.remove();}if(!h||!document.body){return;}"
            "document.body.insertAdjacentHTML('beforeend',h);})(%s);" % _json.dumps(html)) + LINE_JS


# The Look window (a dcPop on the Decks screen): `look_view` is its view. Each click is one duecrew:look
# command; the window marks a pick itself, and is drawn again when a pick changes what it holds.
LOOK_JS = r"""
(function (V) {
  var T = window.dcPop.theme(), tok = T.tok;
  var pop = window.dcPop.make({ id: 'dc-look-pop', label: V.title, z: 80, pad: '5vh 16px 16px' }), back = pop.back;
  // the board's own tokens (Settings' controls are the model: its headings, boxes of rows, pills and switches)
  var ink = tok('ink', '#1c1c1e', '#f2f2f7'), mute = tok('muted', '#6b6b70', '#a1a1a6'), card = tok('bg', '#ffffff', '#2c2c2e'),
      line = tok('line', 'rgba(0,0,0,.12)', 'rgba(255,255,255,.14)'), accent = tok('accent', '#2f9e5b', '#46c079');
  var st = document.createElement('style');
  st.textContent = pop.css(
    '#dc-look-pop .lk{width:min(560px,100%);background:' + card + ';color:' + ink + ';border-radius:14px;padding:16px 18px 14px;text-align:left;' +
      'font:13px/1.4 ' + T.font + ';box-shadow:0 12px 40px rgba(0,0,0,.28);}' +
    '#dc-look-pop h2{font-size:15px;font-weight:700;margin:0;}' +
    '#dc-look-pop h3{font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:' + mute + ';margin:14px 0 6px;}' +
    '#dc-look-pop h3:first-child{margin-top:0;}' +
    // 3.11.5: its three parts fold, each saying what's on in a few words while shut
    '#dc-look-pop .lk-h{-webkit-appearance:none;appearance:none;display:flex;align-items:baseline;gap:8px;width:100%;margin:0;padding:10px 0 7px;border:0;border-top:1px solid ' + line + ';border-radius:0;' +
      'box-shadow:none;background:none;color:' + ink + ';font:inherit;cursor:pointer;text-align:left;min-width:0;}' +
    '#dc-look-pop .lk-h:first-child{border-top:0;padding-top:0;}' +
    '#dc-look-pop .lk-ht{font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:' + mute + ';white-space:nowrap;}' +
    '#dc-look-pop .lk-hs{flex:1;min-width:0;font-size:11.5px;color:' + mute + ';text-align:right;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}' +
    '#dc-look-pop .lk-h[aria-expanded="true"] .lk-hs{visibility:hidden;}' +
    '#dc-look-pop .lk-hc{color:' + mute + ';font-size:13px;line-height:1;transition:transform .15s;}' +
    '#dc-look-pop .lk-h[aria-expanded="true"] .lk-hc{transform:rotate(90deg);}' +
    '#dc-look-pop .lk-b{padding-bottom:10px;}' +
    '#dc-look-pop .lk-b[hidden]{display:none;}' +
    '#dc-look-pop .lk-b > .lk-box:first-child{margin-top:0;}' +
    '@media (prefers-reduced-motion:reduce){#dc-look-pop .lk-hc{transition:none;}}' +
    '#dc-look-pop .lk-grid{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;}' +
    '#dc-look-pop .lk-t{display:block;width:100%;padding:0;border:0;background:none;color:' + mute + ';font:inherit;font-size:11.5px;font-weight:600;cursor:pointer;text-align:center;position:relative;}' +
    '#dc-look-pop .lk-t.on{color:' + ink + ';}' +
    '#dc-look-pop .lk-p{color-scheme:only light;display:block;height:54px;border-radius:9px;border:1px solid ' + line + ';margin-bottom:3px;position:relative;overflow:hidden;background-size:cover;background-position:center;}' +
    '#dc-look-pop .lk-t.on .lk-p{box-shadow:0 0 0 2px ' + card + ',0 0 0 4px ' + accent + ';}' +
    '#dc-look-pop .lk-t:focus-visible{outline:none !important;}' +
    '#dc-look-pop .lk-t:focus-visible .lk-p{box-shadow:0 0 0 2px ' + card + ',0 0 0 4px ' + ink + ';}' +
    '#dc-look-pop .lk-cv{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block;}' +
    '#dc-look-pop .lk-sheet,#dc-look-pop .lk-plain{position:relative;}' +
    '#dc-look-pop .lk-m{position:absolute;right:4px;bottom:4px;font-size:9.5px;font-weight:700;line-height:1;padding:2px 5px;border-radius:99px;background:rgba(0,0,0,.45);color:#fff;}' +
    '#dc-look-pop .lk-none{display:flex;align-items:center;justify-content:center;color:' + mute + ';background:transparent;font-size:16px;font-weight:400;}' +
    '#dc-look-pop .lk-day{display:grid;grid-template-columns:repeat(4,1fr);}' +
    '#dc-look-pop .lk-day i{color-scheme:only light;display:block;background-size:cover;background-position:center;}' +
    '#dc-look-pop .lk-x{position:absolute;right:4px;top:4px;width:17px;height:17px;border-radius:50%;border:0;padding:0;background:rgba(0,0,0,.55);color:#fff;font:700 11px/17px ' + T.font + ';' +
      'cursor:pointer;opacity:0;}' +
    '#dc-look-pop .lk-ph:hover .lk-x,#dc-look-pop .lk-x:focus-visible{opacity:1;}' +
    '#dc-look-pop .lk-ph{position:relative;}' +
    '#dc-look-pop .lk-box{border:1px solid ' + line + ';border-radius:9px;margin-top:8px;}' +
    '#dc-look-pop .lk-row{display:flex;align-items:center;justify-content:space-between;gap:6px 12px;padding:7px 11px;}' +
    '#dc-look-pop .lk-row + .lk-row{border-top:1px solid ' + line + ';}' +
    '#dc-look-pop .lk-lab{display:grid;gap:1px;min-width:0;}' +
    '#dc-look-pop .lk-lab small{font-size:11.5px;color:' + mute + ';max-width:44ch;}' +
    '#dc-look-pop .lk-seg{display:inline-flex;flex:none;}' +
    '#dc-look-pop .lk-seg button{font:inherit;font-size:11.5px;font-weight:700;cursor:pointer;border:1px solid ' + line + ';background:transparent;color:' + mute + ';padding:2px 10px;border-radius:0;}' +
    '#dc-look-pop .lk-seg button:first-child{border-radius:99px 0 0 99px;}' +
    '#dc-look-pop .lk-seg button:last-child{border-radius:0 99px 99px 0;}' +
    '#dc-look-pop .lk-seg button + button{border-left:none;}' +
    '#dc-look-pop .lk-seg button.on{background:' + accent + ';border-color:' + accent + ';color:' + tok('accent-ink', '#fff', '#122912') + ';}' +
    '#dc-look-pop .lk-pills{display:inline-flex;gap:5px;flex-wrap:wrap;justify-content:flex-end;}' +
    '#dc-look-pop .lk-pills button{font:inherit;font-size:11.5px;font-weight:700;cursor:pointer;border:1px solid ' + line + ';background:transparent;color:' + mute + ';padding:2px 10px;border-radius:99px;}' +
    '#dc-look-pop .lk-pills button.on{border-color:' + accent + ';background:' + accent + ';color:' + tok('accent-ink', '#fff', '#122912') + ';}' +
    '#dc-look-pop .lk-sw{width:30px;height:17px;padding:0;box-sizing:border-box;border-radius:99px;border:0;background:' + line + ';position:relative;cursor:pointer;flex:none;}' +
    '#dc-look-pop .lk-sw::after{content:"";position:absolute;left:2px;top:2px;width:13px;height:13px;border-radius:50%;background:' + card + ';}' +
    '#dc-look-pop .lk-sw.on{background:' + accent + ';}' +
    '#dc-look-pop .lk-sw.on::after{left:15px;}' +
    '#dc-look-pop .lk-dim{width:170px;accent-color:' + accent + ';margin:0;}' +
    '#dc-look-pop .lk-dots{display:inline-flex;gap:7px;}' +
    '#dc-look-pop .lk-dot{width:18px;height:18px;border-radius:50%;border:0;padding:0;cursor:pointer;box-shadow:0 0 0 2px ' + card + ';}' +
    '#dc-look-pop .lk-dot.on{box-shadow:0 0 0 2px ' + card + ',0 0 0 4px ' + ink + ';}' +
    // the looks: a wall with a card on it, its head and a line's words, bigger than a scene's tile
    '#dc-look-pop .lk-looks{display:grid;grid-template-columns:repeat(3,1fr);gap:10px 8px;}' +
    '#dc-look-pop .lk-looks .lk-p{height:92px;border-radius:11px;}' +
    '#dc-look-pop .lk-card{position:absolute;left:17%;right:17%;top:17px;bottom:15px;box-sizing:border-box;display:block;overflow:hidden;}' +
    '#dc-look-pop .lk-card b{display:block;}' +
    '#dc-look-pop .lk-card i{display:flex;align-items:center;gap:6px;margin:7px 9px 0;}' +
    '#dc-look-pop .lk-card u{display:block;width:8px;height:8px;flex:none;}' +
    '#dc-look-pop .lk-card s{display:block;height:3px;border-radius:2px;flex:1;opacity:.75;}' +
    '#dc-look-pop .lk-hue{color-scheme:only light;width:22px;height:22px;}' +
    '#dc-look-pop .lk-off[hidden]{display:none;}' +
    '#dc-look-pop .lk-ways{display:grid;grid-template-columns:1fr 1fr;gap:10px;}' +
    '#dc-look-pop .lk-way .lk-p{height:78px;display:flex;align-items:center;justify-content:center;}' +
    '#dc-look-pop .lk-sheet,#dc-look-pop .lk-plain{display:flex;flex-direction:column;align-items:center;gap:5px;width:58%;box-sizing:border-box;}' +
    '#dc-look-pop .lk-sheet{background:' + (T.night ? '#2c2c2e' : '#fff') + ';border-radius:7px;padding:10px 10px;box-shadow:0 1px 2px rgba(0,0,0,.14),0 4px 12px rgba(0,0,0,.16);}' +
    '#dc-look-pop .lk-way i,#dc-look-pop .lk-sheet{color-scheme:only light;}' +
    '#dc-look-pop .lk-way i{display:block;height:4px;border-radius:2px;background:' + (T.night ? '#e8e8ec' : '#3a3a3e') + ';}' +
    '#dc-look-pop .lk-plain i{box-shadow:0 0 0 2px ' + (T.night ? 'rgba(10,10,14,.55)' : 'rgba(255,255,255,.7)') + ';}' +
    '#dc-look-pop .lk-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:14px;}' +
    '#dc-look-pop .lk-note{font-size:11.5px;color:' + mute + ';}' +
    '#dc-look-pop button:focus-visible{outline:2px solid ' + ink + ' !important;outline-offset:2px;}' +
    '@media (max-width:520px){#dc-look-pop .lk-grid{grid-template-columns:repeat(3,1fr);}}');
  back.appendChild(st);
  function send(what, val) { if (typeof pycmd !== 'undefined') { pycmd('duecrew:look:' + what + ':' + val + '|' + window.dcBK); } }
  // a small picture of a scene. At night Anki's forced dark mode repaints a small image light (a drawn one's dark
  // shapes, and any small bitmap): a canvas is left alone, so at night the picture is drawn on one inside the tile
  function thumb(el, css) {
    var old = el.querySelector(':scope > canvas.lk-cv');
    if (old) { old.remove(); }
    var m = /url\("(data:image\/svg\+xml,[^"]+)"\)/.exec(css || '');
    el.style.background = css || '';
    if (!V.night || !m) { return; }
    el.style.background = '#0a1024';
    var cv = document.createElement('canvas'), im = new Image();
    cv.className = 'lk-cv'; cv.width = 480; cv.height = 300; cv.setAttribute('aria-hidden', 'true');
    el.insertBefore(cv, el.firstChild);
    im.onload = function () { try { cv.getContext('2d').drawImage(im, 0, 0, 480, 300); } catch (x) { cv.remove(); el.style.background = css; } };
    im.src = m[1];
  }
  function mk(tag, cls, text) { var e = document.createElement(tag); if (cls) { e.className = cls; } if (text != null) { e.textContent = text; } return e; }
  var box = mk('div', 'lk'), grid = mk('div', 'lk-grid'), tiles = [], wayp = [], offs = [], cur = null;  // offs: what a look decides itself
  var into = box;
  function boxed() { cur = mk('div', 'lk-box'); into.appendChild(cur); }
  window.dcLookOpen = window.dcLookOpen || { looks: true, bg: true };  // kept while the page is, so a pick that draws it again leaves it as it was
  function sect(key, title, sum) {
    var h = mk('button', 'lk-h'), b = mk('div', 'lk-b');
    h.type = 'button';
    h.appendChild(mk('span', 'lk-ht', title)); h.appendChild(mk('span', 'lk-hs', sum || '')); h.appendChild(mk('span', 'lk-hc', '\u203a'));
    function set(o) { h.setAttribute('aria-expanded', o ? 'true' : 'false'); b.hidden = !o; window.dcLookOpen[key] = o; }
    h.onclick = function () { set(b.hidden); };
    set(!!window.dcLookOpen[key]);
    box.appendChild(h); box.appendChild(b); into = b;
  }
  // the looks (looks/): one takes a background's place, so the two mark each other
  sect('looks', V.looks.title, V.looks.sum);
  var lgrid = mk('div', 'lk-looks'), huebox = null, byname = {};
  function dress(p, L) {
    p.textContent = ''; p.style.background = L.bg;
    var c = mk('span', 'lk-card'); c.style.cssText = L.card;
    if (L.head) { var h = mk('b'); h.style.cssText = L.head; c.appendChild(h); }
    [0, 1, 2].forEach(function (n) {
      if (n === 2 && L.head) { return; }
      var r = mk('i'), d = mk('u'), s = mk('s');
      d.style.cssText = L.dot + 'background:' + L.dots[n] + ';'; s.style.background = L.ink; s.style.marginRight = [8, 22, 14][n] + 'px';
      r.appendChild(d); r.appendChild(s); c.appendChild(r);
    });
    p.appendChild(c);
  }
  function a_look() { return byname[V.at] || null; }
  function hues() {  // the picked look's colours, under the looks
    var L = a_look();
    huebox.hidden = !L;
    huebox.textContent = '';
    if (!L) { return; }
    cur = huebox;
    var g = mk('span', 'lk-dots');
    g.setAttribute('role', 'group'); g.setAttribute('aria-label', V.looks.hue);
    L.hues.forEach(function (h) {
      var d = mk('button', 'lk-dot lk-hue' + (h.id === L.at ? ' on' : ''));
      d.type = 'button'; d.style.background = h.css; d.title = h.name; d.setAttribute('aria-label', h.name); d.setAttribute('aria-pressed', h.id === L.at ? 'true' : 'false');
      d.onclick = function () { L.at = h.id; dress(L.el, h.tile); hues(); send('hue', h.id); var on = huebox.querySelector('.on'); if (on) { on.focus(); } };
      g.appendChild(d);
    });
    row({ title: V.looks.hue }).appendChild(g);
  }
  V.looks.items.forEach(function (L) {
    byname[L.id] = L;
    var b = mk('button', 'lk-t'), p = mk('span', 'lk-p');
    b.type = 'button'; L.el = p;
    dress(p, L.hues.filter(function (h) { return h.id === L.at; })[0].tile);
    b.appendChild(p); b.appendChild(mk('span', '', L.name));
    b.onclick = function () { V.at = V.at === L.id ? '' : L.id; mark(); send('bg', V.at || 'none'); };
    tiles.push({ b: b, is: function () { return V.at === L.id; } });
    lgrid.appendChild(b);
  });
  into.appendChild(lgrid);
  huebox = mk('div', 'lk-box lk-off'); into.appendChild(huebox);
  sect('bg', V.bg.title, V.bg.sum);
  function now_css() {
    if (V.at === 'photo') { return (V.photos.filter(function (p) { return p.name === V.photo_at; })[0] || {}).css; }
    if (V.at === 'day') { return V.day_css; }
    return (V.tiles.filter(function (s) { return s.id === V.at; })[0] || {}).css;
  }
  function scene() { var css = now_css(); wayp.forEach(function (p) { if (css) { thumb(p, css); } else { thumb(p, ''); p.style.background = V.plain; } }); }
  function mark() { tiles.forEach(function (x) { var on = x.is(); x.b.classList.toggle('on', on); x.b.setAttribute('aria-pressed', on ? 'true' : 'false'); }); hues(); var L = !!a_look(); offs.forEach(function (e) { e.hidden = L; }); scene(); }
  function tile(name, css, is, go) {
    var b = mk('button', 'lk-t'), p = mk('span', 'lk-p' + (css ? '' : ' lk-none'), css ? null : '–');
    b.type = 'button';
    if (css) { thumb(p, css); }
    b.appendChild(p); b.appendChild(mk('span', '', name));
    b.onclick = go;
    tiles.push({ b: b, is: is });
    return b;
  }
  function scene_tile(id, name, css, moving) {
    var b = tile(name, css, function () { return V.at === id; }, function () { V.at = id; mark(); send('bg', id || 'none'); });
    if (moving) { b.firstChild.appendChild(mk('span', 'lk-m', V.bg.moves)); }
    grid.appendChild(b);
    return b;
  }
  scene_tile('', V.bg.none, '', false);
  var day = scene_tile('day', V.bg.day, 'none', false).firstChild;
  day.classList.add('lk-day'); day.style.background = '';
  var dm = mk('span', 'lk-m', V.bg.moves); dm.style.gridColumn = '4'; day.appendChild(dm);
  V.day_strip.forEach(function (css) { var i = mk('i'); i.style.position = 'relative'; i.style.overflow = 'hidden'; thumb(i, css); day.insertBefore(i, day.firstChild); });
  V.tiles.forEach(function (s) { scene_tile(s.id, s.name, s.css, s.moving); });
  V.photos.forEach(function (ph, n) {
    var wrap = mk('span', 'lk-ph'), x = mk('button', 'lk-x', '×');
    var b = tile(V.bg.photo + (V.photos.length > 1 ? ' ' + (n + 1) : ''), ph.css,
      function () { return V.at === 'photo' && V.photo_at === ph.name; }, function () { V.at = 'photo'; V.photo_at = ph.name; mark(); send('use', ph.name); });
    x.type = 'button'; x.title = V.bg.drop; x.setAttribute('aria-label', V.bg.drop);
    x.onclick = function () { send('drop', ph.name); };
    wrap.appendChild(b); wrap.appendChild(x); grid.appendChild(wrap);
  });
  if (V.can_add) {
    var add = mk('button', 'lk-t'), ap = mk('span', 'lk-p lk-none', '+');
    add.type = 'button'; add.appendChild(ap); add.appendChild(mk('span', '', V.bg.add));
    add.onclick = function () { send('photo', '1'); };
    grid.appendChild(add);
  }
  into.appendChild(grid);
  function row(S) {
    var r = mk('div', 'lk-row'), lab = mk('span', 'lk-lab', S.title);
    if (S.sub) { lab.appendChild(mk('small', '', S.sub)); }
    r.appendChild(lab); cur.appendChild(r);
    return r;
  }
  function flip(S, key) {
    var sw = mk('button', 'lk-sw' + (S.on ? ' on' : ''));
    sw.type = 'button'; sw.setAttribute('role', 'switch'); sw.setAttribute('aria-checked', S.on ? 'true' : 'false'); sw.setAttribute('aria-label', S.title);
    sw.onclick = function () { var on = !sw.classList.contains('on'); sw.classList.toggle('on', on); sw.setAttribute('aria-checked', on ? 'true' : 'false'); send(key, on ? '1' : '0'); };
    row(S).appendChild(sw);
  }
  function seg(S, key) {
    var g = mk('span', 'lk-seg');
    g.setAttribute('role', 'group'); g.setAttribute('aria-label', S.title);
    S.items.forEach(function (it) {
      var b = mk('button', it[0] === S.at ? 'on' : '', it[1]);
      b.type = 'button'; b.setAttribute('aria-pressed', it[0] === S.at ? 'true' : 'false');
      b.onclick = function () {
        [].forEach.call(g.children, function (x) { x.classList.toggle('on', x === b); x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
        send(key, it[0]);
      };
      g.appendChild(b);
    });
    row(S).appendChild(g);
  }
  boxed();
  var dim = mk('input', 'lk-dim');
  dim.type = 'range'; dim.min = 0; dim.max = V.dim.max; dim.step = 5; dim.value = V.dim.at; dim.setAttribute('aria-label', V.dim.title);
  dim.onchange = function () { send('dim', dim.value); };
  row(V.dim).appendChild(dim);
  cur.classList.add('lk-off'); offs.push(cur);
  // the review screen: the two ways a card sits on it, each as a small picture of itself on the scene picked
  sect('card', V.card.title, V.card.sum);
  var ways = mk('div', 'lk-ways');
  ways.setAttribute('role', 'group'); ways.setAttribute('aria-label', V.card.title);
  V.card.items.forEach(function (it) {
    var b = mk('button', 'lk-t lk-way' + (it[0] === V.card.at ? ' on' : '')), p = mk('span', 'lk-p'), in_ = mk('span', 'lk-' + it[0]);
    b.type = 'button'; b.setAttribute('aria-pressed', it[0] === V.card.at ? 'true' : 'false');
    [70, 88, 52].forEach(function (w) { var l = mk('i'); l.style.width = w + '%'; in_.appendChild(l); });
    p.appendChild(in_); b.appendChild(p); b.appendChild(mk('span', '', it[1]));
    b.onclick = function () {
      [].forEach.call(ways.children, function (x) { x.classList.toggle('on', x === b); x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      send('card', it[0]);
    };
    wayp.push(p); ways.appendChild(b);
  });
  ways.classList.add('lk-off'); offs.push(ways);
  into.appendChild(ways);
  boxed();
  var vr = row(V.vary), vg = mk('span', 'lk-pills');
  vg.setAttribute('role', 'group'); vg.setAttribute('aria-label', V.vary.title);
  V.vary.items.forEach(function (it) {
    var b = mk('button', it[2] ? 'on' : '', it[1]);
    b.type = 'button'; b.setAttribute('aria-pressed', it[2] ? 'true' : 'false');
    b.onclick = function () { var on = b.getAttribute('aria-pressed') !== 'true'; b.setAttribute('aria-pressed', on ? 'true' : 'false'); b.classList.toggle('on', on); send('varyk', it[0]); };
    vg.appendChild(b);
  });
  vr.appendChild(vg);
  seg(V.text, 'text');
  seg(V.font, 'font');
  flip(V.quiet, 'quiet');
  if (V.quiet.on) { seg(V.answers, 'answers'); }
  sect('board', V.board.title, V.board.sum);
  boxed();
  seg(V.theme, 'theme');
  flip(V.counts, 'counts');
  flip(V.detail, 'detail');
  flip(V.heat, 'heat');
  if (V.heat.on) { seg(V.heatby, 'heatby'); }
  var dots = mk('span', 'lk-dots');
  dots.setAttribute('role', 'group'); dots.setAttribute('aria-label', V.accent.title);
  V.accent.items.forEach(function (it) {
    var d = mk('button', 'lk-dot' + (it[0] === V.accent.at ? ' on' : ''));
    d.type = 'button'; d.style.background = it[1]; d.title = it[2]; d.setAttribute('aria-label', it[2]); d.setAttribute('aria-pressed', it[0] === V.accent.at ? 'true' : 'false');
    d.onclick = function () { send('accent', it[0]); };
    dots.appendChild(d);
  });
  row(V.accent).appendChild(dots);
  var foot = mk('div', 'lk-foot'), done = mk('button', 'go', V.done);
  done.type = 'button'; done.onclick = function () { pop.close(); };
  foot.appendChild(mk('span', 'lk-note', V.bg.note)); foot.appendChild(done);
  box.appendChild(foot);
  mark();
  back.appendChild(box);
  pop.show(box);
  var first = tiles.filter(function (x) { return x.is(); })[0];
  (first && first.b.offsetParent ? first.b : box.querySelector('.lk-h') || done).focus();
})(__VIEW__);
"""


def look_view(cfg, night, urls=None, hour=12, accents=(), theme="auto"):
    """The Look window's view. urls: {a kept photo's name: its address}; accents: [(id, colour, name)]."""
    from . import quiet
    urls = urls or {}
    what, card, veil = chosen(cfg, hour)
    nm = names()
    answers = cfg.get("quiet_answers")
    at = picked(cfg)
    ways = {"sheet": t("Card on a sheet"), "plain": t("Words on the picture")}
    themes = {"auto": t("System"), "light": t("Light"), "dark": t("Dark")}
    on_decks = [w for w, on in ((t("Heat map"), cfg.get("heat_map")), (t("Deck progress"), cfg.get("deck_pill", True) is not False)) if on]
    sums = {"bg": {"": t("None"), "day": t("Follow the day"), "photo": t("Photo")}.get(at) or nm.get(at, ""),
            "card": " · ".join([ways[card]] + ([t("Quiet review")] if cfg.get("quiet") else [])),
            "board": " · ".join([themes.get(theme, themes["auto"])] + on_decks)}
    worn = at if at in looks.IDS else ""
    if worn:
        sums["bg"], sums["card"] = "", t("Quiet review") if cfg.get("quiet") else ""
    return {"title": t("Look"), "looks": {"title": t("Looks"), "sum": looks.names()[worn] if worn else t("None"), "hue": t("Color"), "items": [
                {"id": k, "name": looks.names()[k], "at": looks.hue(cfg, k),
                 "hues": [{"id": c, "name": t(name), "css": css, "tile": looks.tile(k, c, night)} for c, name, css in looks.COLOURS[k]]} for k in looks.IDS]},
            "done": t("Done"), "night": bool(night), "at": picked(cfg), "photo_at": photo_name(cfg),
            "bg": {"title": t("Background"), "sum": sums["bg"], "none": t("None"), "day": t("Follow the day"), "photo": t("Photo"), "add": t("Add a photo…"), "moves": t("Moves"),
                   "drop": t("Remove this photo"), "note": t("Photos stay on this computer.")},
            "tiles": [{"id": k, "name": nm[k], "css": ground(k, night), "moving": SCENES[k][0]} for k in PICKS],
            "day_css": ground(scene_now(hour), night),
            "day_strip": [ground(k, night) for k in reversed(DAY)],
            "photos": [{"name": n, "css": ground("photo", night, urls[n])} for n in photos(cfg) if n in urls],
            "can_add": len(photos(cfg)) < PHOTOS_MAX,
            "dim": {"title": t("Dim the picture"), "at": veil, "max": DIM_MAX},
            "card": {"title": t("On the review screen"), "sum": sums["card"], "items": [["sheet", t("Card on a sheet")], ["plain", t("Words on the picture")]], "at": card},
            "vary": {"title": t("A new look each session"), "sub": t("So you learn the card, not where its words sit. Kept from the first card to the last."),
                     "items": [[k, {"width": t("Width"), "place": t("Placement"), "align": t("Alignment"), "size": t("Text size")}[k], k in vary(cfg)] for k in VARY]},
            "text": {"title": t("Card text"), "items": [["small", t("Small")], ["normal", t("Normal")], ["large", t("Large")], ["larger", t("Larger")]],
                     "at": cfg.get("card_text") if cfg.get("card_text") in TEXT else "normal"},
            "font": {"title": t("Card font"), "items": [["card", t("The card’s")], ["sans", t("Sans")], ["serif", t("Serif")], ["round", t("Rounded")]],
                     "at": cfg.get("card_font") if cfg.get("card_font") in FONTS else "card"},
            "quiet": {"title": t("Quiet review"), "on": bool(cfg.get("quiet"))},
            "answers": {"title": t("Answers"), "items": [["colour", t("Color")], ["plain", t("Plain")], ["hidden", t("Hidden")]],
                        "at": answers if answers in quiet.ANSWERS else "colour"},
            "board": {"title": t("Anki and the board"), "sum": sums["board"]},
            "counts": {"title": t("Deck counts leave out buried siblings"), "sub": t("Anki counts every card of a note, then buries the siblings as you study. On, the list shows what you’ll do."),
                       "on": cfg.get("deck_counts", True) is not False},
            "detail": {"title": t("Deck progress"), "sub": t("An icon on the deck list: bars beside each deck"), "on": cfg.get("deck_pill", True) is not False},
            "heatby": {"title": t("Shaded by"), "items": [["count", t("Reviews")], ["time", t("Time")]],
                       "at": "time" if cfg.get("heat_by") == "time" else "count"},
            "heat": {"title": t("Heat map"), "sub": t("Your year of reviews on the Decks screen, and each deck’s on its own"), "on": bool(cfg.get("heat_map"))},
            # Anki's own theme (the whole app; the board follows it)
            "theme": {"title": t("Theme"), "items": [["auto", t("System")], ["light", t("Light")], ["dark", t("Dark")]],
                      "at": theme if theme in ("auto", "light", "dark") else "auto"},
            "accent": {"title": t("Accent"), "items": [list(a) for a in accents], "at": cfg.get("accent") or "green"},
            "plain": "linear-gradient(180deg, #3a3a40, #2a2a2e)" if night else "linear-gradient(180deg, #e9e9ee, #dcdce3)"}


def look_js(v):
    return JS + LOOK_JS.replace("__VIEW__", _json.dumps(v))  # (JS: its bitmap, for the tiles at night)

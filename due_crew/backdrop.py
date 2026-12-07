"""3.11.4 Backgrounds: a picture behind Anki's Decks, Overview and review screens. Pure: a setting in,
the page's script out. `backdrop_flow` is its glue.

One picture a window: each of Anki's three pages (the top bar, the screen, the bottom bar) draws a box the
size of the window, moved by where that page sits in it, so the three read as one. A scene is drawn in CSS
(nothing to download, a night version each); a moving scene's layers move by transform alone, for a few
seconds after a card or a screen and never with Reduce motion; a photo is a file Due Crew copied into its
own folder on this computer, never sent. This computer's, like the theme: `backdrop` ("" none, a scene's
id, "photo"), `backdrop_card` (how a card sits on it), `backdrop_soft`, `backdrop_photo` (the file's name).
"""

import json as _json

from .words import t

CARD = ("sheet", "plain")  # the card on its own colour, or its words straight on the picture
LIVE_MS = 10000  # a moving scene moves this long after a card or a screen, then rests
PHOTO_TYPES = ("jpg", "jpeg", "png", "webp")
PHOTO_MAX = 40 * 1024 * 1024

_STARS = ("radial-gradient(1.2px 1.2px at 12% 18%, {s} 50%, transparent 51%),"
          "radial-gradient(1px 1px at 27% 42%, {s} 50%, transparent 51%),"
          "radial-gradient(1.4px 1.4px at 41% 12%, {s} 50%, transparent 51%),"
          "radial-gradient(1px 1px at 58% 31%, {s} 50%, transparent 51%),"
          "radial-gradient(1.3px 1.3px at 73% 16%, {s} 50%, transparent 51%),"
          "radial-gradient(1px 1px at 86% 38%, {s} 50%, transparent 51%),"
          "radial-gradient(1.2px 1.2px at 93% 9%, {s} 50%, transparent 51%),"
          "radial-gradient(1px 1px at 6% 55%, {s} 50%, transparent 51%),"
          "radial-gradient(1.1px 1.1px at 49% 58%, {s} 50%, transparent 51%),")
_CLOUDS = ("radial-gradient(60px 18px at 12% 30%, {c} 60%, transparent 100%),"
           "radial-gradient(90px 24px at 18% 34%, {c} 60%, transparent 100%),"
           "radial-gradient(70px 20px at 58% 18%, {c} 60%, transparent 100%),"
           "radial-gradient(110px 26px at 64% 22%, {c} 60%, transparent 100%),"
           "radial-gradient(80px 20px at 88% 44%, {c} 60%, transparent 100%)")
_FLAKES = ("radial-gradient(2px 2px at 20px 30px, {f} 50%, transparent 51%),"
           "radial-gradient(3px 3px at 90px 110px, {f} 50%, transparent 51%),"
           "radial-gradient(2px 2px at 140px 60px, {f} 50%, transparent 51%),"
           "radial-gradient(1.5px 1.5px at 60px 150px, {f} 50%, transparent 51%)")

# id: (moving, day ground, night ground, layers). A layer: (day css, night css, its move, seconds).
# Moves: "slide" (a strip twice as wide, one width to the left, round again), "fall" (one tile down),
# "sway" (there and back), "streak" (a shooting star's pass).
SCENES = {
    "dawn": (False,
             "radial-gradient(60% 40% at 50% 100%, #ffe9c9 0, transparent 70%), linear-gradient(180deg, #f6dcc8 0%, #f3c9b8 38%, #e6bccb 68%, #cbbcdf 100%)",
             "radial-gradient(60% 40% at 50% 100%, #6d4257 0, transparent 70%), linear-gradient(180deg, #17172e 0%, #2b2440 45%, #4a2f4c 100%)", ()),
    "sky": (False,
            _CLOUDS.format(c="rgba(255,255,255,.75)") + ", linear-gradient(180deg, #9ccdf3 0%, #cfe7fb 70%, #eef7ff 100%)",
            _STARS.format(s="rgba(255,255,255,.7)") + "linear-gradient(180deg, #0c1930 0%, #1a3050 70%, #27425f 100%)", ()),
    "meadow": (False,
               "radial-gradient(120% 46% at 18% 108%, #86c47f 0 60%, transparent 60.5%), radial-gradient(120% 40% at 86% 110%, #a3d596 0 60%, transparent 60.5%),"
               " linear-gradient(180deg, #bfe3f7 0%, #eaf6ea 100%)",
               "radial-gradient(120% 46% at 18% 108%, #173522 0 60%, transparent 60.5%), radial-gradient(120% 40% at 86% 110%, #1e432b 0 60%, transparent 60.5%),"
               " linear-gradient(180deg, #0e1c2c 0%, #1a2c38 100%)", ()),
    "dusk": (False,
             "linear-gradient(180deg, #f6c7a1 0%, #eda59b 45%, #b48bbb 80%, #8583b8 100%)",
             "linear-gradient(180deg, #231a36 0%, #45294a 50%, #241d3a 100%)", ()),
    "night": (False,
              _STARS.format(s="rgba(255,255,255,.9)") + "linear-gradient(180deg, #dfe3f4 0%, #c9cfea 100%)",
              _STARS.format(s="rgba(255,255,255,.85)") + "linear-gradient(180deg, #070b1d 0%, #141a3a 100%)", ()),
    "paper": (False,
              "repeating-linear-gradient(0deg, rgba(120,100,70,.035) 0 1px, transparent 1px 3px), linear-gradient(180deg, #f6f1e6, #efe8d9)",
              "repeating-linear-gradient(0deg, rgba(255,240,210,.02) 0 1px, transparent 1px 3px), linear-gradient(180deg, #26241f, #1f1d19)", ()),
    "aurora": (True,
               "linear-gradient(180deg, #e3f3f1 0%, #dbe9f6 100%)",
               _STARS.format(s="rgba(255,255,255,.6)") + "linear-gradient(180deg, #051220 0%, #0b2231 100%)",
               (("left:-20%;right:-20%;top:4%;height:46%;background:radial-gradient(50% 50% at 40% 50%, rgba(92,214,160,.38), transparent 70%);filter:blur(24px)",
                 "left:-20%;right:-20%;top:4%;height:46%;background:radial-gradient(50% 50% at 40% 50%, rgba(70,230,160,.42), transparent 70%);filter:blur(24px)",
                 "sway", 38),
                ("left:-20%;right:-20%;top:14%;height:40%;background:radial-gradient(45% 50% at 62% 50%, rgba(150,120,230,.30), transparent 70%);filter:blur(28px)",
                 "left:-20%;right:-20%;top:14%;height:40%;background:radial-gradient(45% 50% at 62% 50%, rgba(140,110,240,.36), transparent 70%);filter:blur(28px)",
                 "sway", 52))),
    "drift": (True,
              "linear-gradient(180deg, #9ccdf3 0%, #cfe7fb 70%, #eef7ff 100%)",
              _STARS.format(s="rgba(255,255,255,.6)") + "linear-gradient(180deg, #0c1930 0%, #1a3050 70%, #27425f 100%)",
              (("left:0;top:0;width:200%;height:70%;background:" + _CLOUDS.format(c="rgba(255,255,255,.8)") + ";background-size:50% 100%",
                "left:0;top:0;width:200%;height:70%;background:" + _CLOUDS.format(c="rgba(190,205,230,.16)") + ";background-size:50% 100%",
                "slide", 150),)),
    "starfall": (True,
                 _STARS.format(s="rgba(255,255,255,.9)") + "linear-gradient(180deg, #dcdff2 0%, #c3c9e8 100%)",
                 _STARS.format(s="rgba(255,255,255,.85)") + "linear-gradient(180deg, #070b1d 0%, #151b3c 100%)",
                 (("left:18%;top:6%;width:120px;height:2px;border-radius:2px;background:linear-gradient(90deg, transparent, rgba(255,255,255,.95))",
                   "left:18%;top:6%;width:120px;height:2px;border-radius:2px;background:linear-gradient(90deg, transparent, rgba(255,255,255,.9))",
                   "streak", 9),
                  ("left:58%;top:14%;width:90px;height:2px;border-radius:2px;background:linear-gradient(90deg, transparent, rgba(255,255,255,.9))",
                   "left:58%;top:14%;width:90px;height:2px;border-radius:2px;background:linear-gradient(90deg, transparent, rgba(255,255,255,.85))",
                   "streak", 14))),
    # the seasons
    "snow": (True,
             "linear-gradient(180deg, #dbe6f1 0%, #f3f7fa 100%)",
             "linear-gradient(180deg, #131b29 0%, #253146 100%)",
             (("left:0;top:-180px;right:0;bottom:0;background:" + _FLAKES.format(f="rgba(255,255,255,.95)") + ";background-size:180px 180px",
               "left:0;top:-180px;right:0;bottom:0;background:" + _FLAKES.format(f="rgba(255,255,255,.7)") + ";background-size:180px 180px",
               "fall", 16),)),
    "blossom": (False,
                "radial-gradient(40% 30% at 12% 8%, rgba(255,255,255,.7), transparent 70%), radial-gradient(50% 36% at 90% 96%, #f6bdd0 0, transparent 70%),"
                " linear-gradient(180deg, #fdeaf0 0%, #f9d6e1 100%)",
                "radial-gradient(50% 36% at 90% 96%, #5a2f48 0, transparent 70%), linear-gradient(180deg, #27171f 0%, #3c2236 100%)", ()),
    "shore": (False,
              "linear-gradient(180deg, #a9dcf1 0%, #d6eef6 44%, #58b4cf 44.2%, #3c9fbe 66%, #f3e4c0 66.2%, #ecd9ac 100%)",
              "linear-gradient(180deg, #0d1a2c 0%, #1c2f44 44%, #123448 44.2%, #0e2a3c 66%, #3b3424 66.2%, #2e281c 100%)", ()),
    "autumn": (False,
               "radial-gradient(60% 40% at 50% 104%, #c96f3f 0, transparent 70%), linear-gradient(180deg, #f8e6c4 0%, #f0c48d 55%, #dd9a62 100%)",
               "radial-gradient(60% 40% at 50% 104%, #5c2f17 0, transparent 70%), linear-gradient(180deg, #21160f 0%, #3a2416 100%)", ()),
}
ORDER = ("dawn", "sky", "meadow", "dusk", "night", "paper", "aurora", "drift", "starfall", "snow", "blossom", "shore", "autumn")

_MOVES = {
    "slide": "@keyframes dc-bg-slide { from { transform: translateX(0); } to { transform: translateX(-50%); } }",
    "fall": "@keyframes dc-bg-fall { from { transform: translateY(0); } to { transform: translateY(180px); } }",
    "sway": "@keyframes dc-bg-sway { 0% { transform: translateX(-8%) skewX(-6deg); } 50% { transform: translateX(8%) skewX(6deg); } 100% { transform: translateX(-8%) skewX(-6deg); } }",
    "streak": ("@keyframes dc-bg-streak { 0% { transform: translate(-30px, -18px) rotate(24deg); opacity: 0; } 4% { opacity: 1; }"
               " 12% { transform: translate(300px, 132px) rotate(24deg); opacity: 0; } 100% { transform: translate(300px, 132px) rotate(24deg); opacity: 0; } }"),
}


def names():
    """What each scene is called, in the reader's language."""
    return {"dawn": t("Dawn"), "sky": t("Sky"), "meadow": t("Meadow"), "dusk": t("Dusk"), "night": t("Night"),
            "paper": t("Paper"), "aurora": t("Aurora"), "drift": t("Drift"), "starfall": t("Starfall"),
            "snow": t("Snow"), "blossom": t("Blossom"), "shore": t("Shore"), "autumn": t("Autumn")}


def chosen(cfg):
    """The setting as it can be drawn: (what, card, soft). what: "" (none), a scene's id or "photo" (only
    with a photo's name kept)."""
    what = str(cfg.get("backdrop") or "")
    if what == "photo":
        what = "photo" if photo_name(cfg) else ""
    elif what not in SCENES:
        what = ""
    card = cfg.get("backdrop_card")
    return what, (card if card in CARD else "sheet"), bool(cfg.get("backdrop_soft"))


def photo_name(cfg):
    """The kept photo's file name, or "": a plain name of ours, never a path."""
    name = str(cfg.get("backdrop_photo") or "")
    stem, _dot, ext = name.rpartition(".")
    ok = stem.startswith("photo-") and stem[6:].isdigit() and ext in PHOTO_TYPES
    return name if ok else ""


def photo_ok(path, size):
    """A file a person picked: one of the picture types, not past the ceiling."""
    return str(path).rpartition(".")[2].lower() in PHOTO_TYPES and 0 < size <= PHOTO_MAX


def moving(what):
    return what in SCENES and SCENES[what][0]


def ground(what, night, photo_url=""):
    """A scene's still picture as one CSS background (its thumbnail too)."""
    if what == "photo":
        dim = "linear-gradient(rgba(0,0,0,.38), rgba(0,0,0,.38)), " if night else ""
        return dim + "url('%s') center / cover no-repeat" % photo_url.replace("'", "%27")
    return SCENES[what][2 if night else 1]


# a card's widths when they vary, in hundredths of the widest it goes as it is (a sheet's own width, which follows the
# window; on the picture, the page's): never wider than that, and the lines break somewhere new each card
WIDTHS = (76, 82, 88, 94, 100)


def vary(cfg):
    return bool(cfg.get("backdrop_vary"))


def next_width(last, pick):
    """A sheet's width for a new card: any of WIDTHS but the last one. pick: random.choice."""
    return pick([w for w in WIDTHS if w != last])


def wide_js(share):
    return "if(window.dcBackdrop){dcBackdrop.wide(%.2f);}" % (int(share) / 100.0)


def view(cfg, night, kind, photo_url="", wide=0):
    """What a page is told to draw, or None (no background). kind: "deck" (Decks), "over" (Overview),
    "card" (the review screen), "bar" (the top bar, a bottom bar)."""
    what, card, soft = chosen(cfg)
    if not what:
        return None
    layers = []
    if what in SCENES:
        for day_css, night_css, move, secs in SCENES[what][3]:
            layers.append({"css": night_css if night else day_css, "move": move, "secs": secs})
    moves = sorted(set(x["move"] for x in layers))
    return {"bg": ground(what, night, photo_url), "layers": layers, "keys": " ".join(_MOVES[m] for m in moves),
            "night": bool(night), "card": card, "soft": soft, "kind": kind,
            "wide": int(wide) / 100.0 if kind == "card" else 0}


# The page's side. dcBackdrop.set(view, box, played, live): draws (or, view null, clears); at(box) moves the
# picture when the window or the page in it has moved; go(played, ms) plays a moving scene from where the
# window's clock says, ms long. box: [x, y, w, h], the page's place in the window and the window's size.
JS = r"""
(function () {
  if (window.dcBackdrop) { return; }
  var timer = null;
  function still() { return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }
  function el(id) { return document.getElementById(id); }
  function drop() { ['dc-bg', 'dc-bg-css'].forEach(function (i) { var e = el(i); if (e) { e.remove(); } }); document.documentElement.classList.remove('dc-bg-on', 'dc-bg-sheet', 'dc-bg-plain'); }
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
    if (w > 200) { document.documentElement.style.setProperty('--dc-bg-deckw', w + 'px'); }
  }
  window.addEventListener('resize', function () { if (el('dc-bg')) { deckw(); } });
  window.dcBackdrop = {
    at: place, go: go,
    wide: function (share) { document.documentElement.style.setProperty('--dc-bg-w', share); },
    set: function (V, box, played, live) {
      drop();
      if (!V || !document.body) { return; }
      var veil = V.night ? 'rgba(18,18,22,.55)' : 'rgba(255,255,255,.55)', halo = V.night ? 'rgba(10,10,14,.85)' : 'rgba(255,255,255,.9)';
      var css = '#dc-bg{position:fixed;z-index:-1;overflow:hidden;pointer-events:none;background:' + V.bg + ';}' +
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
          'html.dc-bg-on .toolbar{background:' + cardc + ' !important;border:1px solid ' + edge + ' !important;border-radius:999px !important;padding:2px 5px !important;margin:4px 0 0 !important;' +
          'box-shadow:0 1px 2px rgba(0,0,0,.10),0 2px 8px rgba(0,0,0,.08) !important;text-shadow:none;display:inline-flex;align-items:center;gap:1px;}' +
          'html.dc-bg-on .toolbar .hitem{background:transparent !important;border:0 !important;border-radius:999px !important;box-shadow:none !important;padding:4px 12px !important;margin:0 !important;' +
          'font:650 13px/1.3 ' + FONT + ';}' +
          'html.dc-bg-on .toolbar .hitem:hover{background:' + tint + ' !important;text-decoration:none;}';
      } else if (V.kind === 'card') {
        css += 'html.dc-bg-on #dc-quiet-foot{background:transparent !important;}' +
          'html.dc-bg-sheet #qa{background:inherit;position:relative;transform:translateZ(0);max-width:calc(min(100vw - 44px, max(780px, 56vw)) * var(--dc-bg-w, 1));margin:22px auto;padding:22px 26px;border-radius:14px;box-sizing:border-box;' +
          'box-shadow:0 1px 3px rgba(0,0,0,.12),0 8px 28px rgba(0,0,0,.14);}' +
          'html.dc-bg-plain #qa{max-width:calc(100% * var(--dc-bg-w, 1));margin-left:auto;margin-right:auto;text-shadow:0 0 2px ' + halo + ',0 0 8px ' + halo + ',0 0 14px ' + halo + ';}';
      } else {
        // Decks and Overview: Anki's deck list as a card of the board's (its ground, corners, shadow and type), so it
        // isn't the odd one out above the board; the line under it reads on the picture
        var T = 'html.dc-bg-on center > table[cellpadding="3"]';
        css += 'html.dc-bg-on body{background:transparent !important;}' +
          T + '{background:' + cardc + ' !important;border:1px solid ' + edge + ' !important;border-radius:12px !important;padding:12px 14px 12px !important;' +
          'box-shadow:0px 2px 1px -1px rgba(20,20,20,.12),0px 1px 1px 0px rgba(20,20,20,.06),0px 1px 3px 0px rgba(20,20,20,.04) !important;' +
          'width:var(--dc-bg-deckw, 640px);max-width:calc(100vw - 32px);box-sizing:border-box;border-collapse:separate;border-spacing:0;' +
          'font-family:' + FONT + ';font-size:14px;line-height:1.35;text-align:left;font-variant-numeric:tabular-nums;}' +
          T + ' th{font-size:12px;font-weight:600;color:' + mute + ';border-bottom:1px solid ' + edge + ';padding:2px 10px 8px;}' +
          T + ' th.count,' + T + ' td:not(.decktd):not(.opts){text-align:right;width:62px;min-width:62px;}' +
          T + ' tr.top-level-drag-row td{padding:0 !important;height:6px;line-height:6px;font-size:1px;}' +
          T + ' tr.deck td{padding:7px 10px !important;border:0 !important;}' +
          T + ' td.decktd{width:100%;max-width:none;}' +
          T + ' .current td,' + T + ' tr.deck:hover td{background:' + tint + ' !important;}' +
          T + ' a.deck{font-weight:600;}' +
          'html.dc-bg-on #studiedToday{font-family:' + FONT + ';font-size:13px;text-shadow:0 0 6px ' + halo + ',0 0 12px ' + halo + ';}' +
          'html.dc-bg-on .overview,html.dc-bg-on #overview{text-shadow:0 0 6px ' + halo + ';}';
      }
      var st = document.createElement('style'); st.id = 'dc-bg-css'; st.textContent = css; document.head.appendChild(st);
      var b = document.createElement('div'); b.id = 'dc-bg'; b.setAttribute('aria-hidden', 'true');
      (V.layers || []).forEach(function (L) {
        var l = document.createElement('div'); l.className = 'dc-bg-l';
        l.style.cssText = L.css + ';animation-name:dc-bg-' + L.move + ';animation-duration:' + L.secs + 's;';
        b.appendChild(l);
      });
      if (V.soft) { var s = document.createElement('div'); s.className = 'dc-bg-soft'; b.appendChild(s); }
      document.body.appendChild(b);
      document.documentElement.classList.add('dc-bg-on');
      if (V.kind === 'card') { document.documentElement.classList.add(V.card === 'plain' ? 'dc-bg-plain' : 'dc-bg-sheet'); }
      if (V.wide) { window.dcBackdrop.wide(V.wide); }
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


# The Look button, bottom left in the Decks and Overview bars (Anki's own button look, like its neighbours).
def button_html(accent="#2e7d32", night=False):
    """In Due Crew's look (the Fifteen chip's pill, the accent's ink), so it reads as ours among Anki's buttons."""
    ground, edge = ("#2c2c2e", "rgba(255,255,255,.16)") if night else ("#ffffff", "rgba(0,0,0,.10)")
    css = ("position:fixed;left:12px;bottom:9px;z-index:5;-webkit-appearance:none;appearance:none;margin:0;display:inline-flex;align-items:center;gap:7px;"
           "height:28px;padding:0 13px 0 9px;border-radius:14px;border:1px solid %s;background:%s;color:%s;"
           "font:650 13px/1 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;letter-spacing:0;text-shadow:none;"
           "box-shadow:0 1px 2px rgba(0,0,0,.10),0 2px 8px rgba(0,0,0,.08);cursor:pointer;min-width:0;" % (edge, ground, accent))
    swatch = ("<span aria-hidden='true' style='width:14px;height:14px;border-radius:4px;flex:none;"
              "background:linear-gradient(160deg,%s 0 46%%,rgba(255,255,255,.75) 46%% 54%%,%s 54%%);opacity:.9;'></span>" % (accent, accent))
    return ('<button id="dc-look" title="%s" onclick="pycmd(\'duecrew:lookopen\');return false;" style="%s">%s%s</button>'
            % (t("Background and more"), css, swatch, t("Look")))


# The Look window (a dcPop on the Decks screen). V: {title, bg: {title, none, photo, pick, moves}, tiles:
# [{id, name, css, moving}], at, card: {title, items: [[id, name]], at}, vary and soft: {title, on}, note, done}.
# Each click is one duecrew:look command; the window marks what was picked itself.
LOOK_JS = r"""
(function (V) {
  var T = window.dcPop.theme(), tok = T.tok;
  var pop = window.dcPop.make({ id: 'dc-look-pop', label: V.title, z: 80, pad: '8vh 16px 16px' }), back = pop.back;
  var ink = tok('text', '#1c1c1e', '#f2f2f7'), mute = tok('muted', '#6b6b70', '#a1a1a6'), card = tok('card', '#ffffff', '#2c2c2e'),
      line = tok('border', 'rgba(0,0,0,.12)', 'rgba(255,255,255,.14)'), accent = tok('accent', '#2f9e5b', '#46c079');
  var st = document.createElement('style');
  st.textContent = pop.css(
    '#dc-look-pop .lk{width:min(560px,100%);background:' + card + ';color:' + ink + ';border-radius:16px;padding:18px 20px 16px;text-align:left;' +
      'font:14px/1.4 ' + T.font + ';box-shadow:0 12px 40px rgba(0,0,0,.28);}' +
    '#dc-look-pop h2{font-size:17px;font-weight:650;margin:0 0 12px;}' +
    '#dc-look-pop h3{font-size:12px;font-weight:600;color:' + mute + ';margin:14px 0 8px;}' +
    '#dc-look-pop .lk-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:10px;}' +
    '#dc-look-pop .lk-t{display:block;width:100%;padding:0;border:0;background:none;color:' + ink + ';font:inherit;font-size:12px;cursor:pointer;text-align:center;}' +
    '#dc-look-pop .lk-p{display:block;height:58px;border-radius:10px;border:1px solid ' + line + ';margin-bottom:4px;position:relative;overflow:hidden;background-size:cover;}' +
    '#dc-look-pop .lk-t.on .lk-p{outline:2px solid ' + accent + ';outline-offset:2px;}' +
    '#dc-look-pop .lk-t:focus-visible .lk-p{outline:2px solid ' + ink + ' !important;outline-offset:2px;}' +
    '#dc-look-pop .lk-m{position:absolute;right:5px;bottom:4px;font-size:10px;line-height:1;padding:2px 5px;border-radius:8px;background:rgba(0,0,0,.45);color:#fff;}' +
    '#dc-look-pop .lk-none{display:flex;align-items:center;justify-content:center;color:' + mute + ';background:transparent;}' +
    '#dc-look-pop .lk-row{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:12px;}' +
    '#dc-look-pop .lk-sw{width:38px;height:22px;padding:0;box-sizing:border-box;border-radius:11px;border:0;background:' + line + ';position:relative;cursor:pointer;flex:none;}' +
    '#dc-look-pop .lk-sw::after{content:"";position:absolute;left:2px;top:2px;width:18px;height:18px;border-radius:50%;background:#fff;transition:transform .15s;}' +
    '#dc-look-pop .lk-sw.on{background:' + accent + ';}' +
    '#dc-look-pop .lk-sw.on::after{transform:translateX(16px);}' +
    '#dc-look-pop .lk-ways{display:grid;grid-template-columns:1fr 1fr;gap:12px;}' +
    '#dc-look-pop .lk-way .lk-p{height:92px;display:flex;align-items:center;justify-content:center;}' +
    '#dc-look-pop .lk-sheet,#dc-look-pop .lk-plain{display:flex;flex-direction:column;align-items:center;gap:6px;width:62%;box-sizing:border-box;}' +
    '#dc-look-pop .lk-sheet{background:' + (T.night ? '#2c2c2e' : '#fff') + ';border-radius:7px;padding:12px 10px;box-shadow:0 1px 2px rgba(0,0,0,.14),0 4px 12px rgba(0,0,0,.16);}' +
    '#dc-look-pop .lk-way i{display:block;height:4px;border-radius:2px;background:' + (T.night ? '#e8e8ec' : '#3a3a3e') + ';}' +
    '#dc-look-pop .lk-plain i{box-shadow:0 0 0 2px ' + (T.night ? 'rgba(10,10,14,.55)' : 'rgba(255,255,255,.7)') + ';}' +
    '#dc-look-pop .lk-lab small{display:block;font-size:12px;color:' + mute + ';margin-top:2px;max-width:40ch;}' +
    '#dc-look-pop .lk-foot{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:16px;}' +
    '#dc-look-pop .lk-note{font-size:12px;color:' + mute + ';}' +
    '#dc-look-pop .lk-btn{border:1px solid ' + line + ';background:none;color:' + ink + ';font:inherit;font-size:13px;padding:6px 14px;border-radius:9px;cursor:pointer;}' +
    '#dc-look-pop .lk-btn.main{background:' + accent + ';border-color:' + accent + ';color:#fff;}' +
    '#dc-look-pop button:focus-visible{outline:2px solid ' + ink + ' !important;outline-offset:2px;}');
  back.appendChild(st);
  function send(what, val) { if (typeof pycmd !== 'undefined') { pycmd('duecrew:look:' + what + ':' + val + '|' + window.dcBK); } }
  function mk(tag, cls, text) { var e = document.createElement(tag); if (cls) { e.className = cls; } if (text != null) { e.textContent = text; } return e; }
  var box = mk('div', 'lk'), grid = mk('div', 'lk-grid'), tiles = {};
  box.appendChild(mk('h2', '', V.title));
  box.appendChild(mk('h3', '', V.bg.title));
  function tile(id, name, css, moving) {
    var b = mk('button', 'lk-t' + (V.at === id ? ' on' : '')), p = mk('span', 'lk-p' + (css ? '' : ' lk-none'), css ? null : '–');
    b.type = 'button'; b.setAttribute('aria-pressed', V.at === id ? 'true' : 'false');
    if (css) { p.style.background = css; }
    if (moving) { p.appendChild(mk('span', 'lk-m', V.bg.moves)); }
    b.appendChild(p); b.appendChild(mk('span', '', name));
    b.onclick = function () {
      if (id === 'photo' && !V.photo) { send('photo', '1'); return; }
      pick(id); send('bg', id || 'none');
    };
    tiles[id] = b; grid.appendChild(b);
    return b;
  }
  function pick(id) {
    V.at = id;
    if (window.dcLookScene) { window.dcLookScene(); }
    Object.keys(tiles).forEach(function (k) { tiles[k].classList.toggle('on', k === id); tiles[k].setAttribute('aria-pressed', k === id ? 'true' : 'false'); });
  }
  tile('', V.bg.none, '', false);
  V.tiles.forEach(function (s) { tile(s.id, s.name, s.css, s.moving); });
  tile('photo', V.bg.photo, V.photo || '', false);
  if (!V.photo) { tiles.photo.firstChild.textContent = '+'; tiles.photo.firstChild.classList.add('lk-none'); }
  box.appendChild(grid);
  var prow = mk('div', 'lk-row'), pbtn = mk('button', 'lk-btn', V.bg.pick);
  pbtn.type = 'button'; pbtn.onclick = function () { send('photo', '1'); };
  prow.appendChild(mk('span', 'lk-note', V.note)); prow.appendChild(pbtn);
  box.appendChild(prow);
  // the two ways a card sits on it, each as a small picture of itself on the scene picked
  box.appendChild(mk('h3', '', V.card.title));
  var ways = mk('div', 'lk-ways'), wayp = [];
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
  box.appendChild(ways);
  function scene() {
    var css = V.at === 'photo' ? V.photo : (V.tiles.filter(function (s) { return s.id === V.at; })[0] || {}).css;
    wayp.forEach(function (p) { p.style.background = css || V.plain; p.style.backgroundSize = 'cover'; });
  }
  scene();
  window.dcLookScene = scene;
  function flip(S, key) {
    var row = mk('div', 'lk-row'), sw = mk('button', 'lk-sw' + (S.on ? ' on' : ''));
    sw.type = 'button'; sw.setAttribute('role', 'switch'); sw.setAttribute('aria-checked', S.on ? 'true' : 'false'); sw.setAttribute('aria-label', S.title);
    sw.onclick = function () { var on = !sw.classList.contains('on'); sw.classList.toggle('on', on); sw.setAttribute('aria-checked', on ? 'true' : 'false'); send(key, on ? '1' : '0'); };
    var lab = mk('span', 'lk-lab', S.title);
    if (S.sub) { lab.appendChild(mk('small', '', S.sub)); }
    row.appendChild(lab); row.appendChild(sw);
    box.appendChild(row);
  }
  flip(V.vary, 'vary');
  flip(V.soft, 'soft');
  var foot = mk('div', 'lk-foot'), done = mk('button', 'lk-btn main', V.done);
  done.type = 'button'; done.onclick = function () { pop.close(); };
  foot.appendChild(mk('span', '')); foot.appendChild(done);
  box.appendChild(foot);
  // a photo just chosen: its tile shows it and is the one picked
  window.dcLookPhoto = function (css) {
    V.photo = css;
    var p = tiles.photo && tiles.photo.firstChild;
    if (p) { p.textContent = ''; p.classList.remove('lk-none'); p.style.background = css; p.style.backgroundSize = 'cover'; }
    pick('photo');
  };

  back.appendChild(box);
  pop.show(box);
  (tiles[V.at] || done).focus();
})(__VIEW__);
"""


def look_view(cfg, night, photo_url=""):
    """The Look window's view."""
    what, card, soft = chosen(cfg)
    nm = names()
    return {"title": t("Look"),
            "bg": {"title": t("Background"), "none": t("None"), "photo": t("Your photo"), "pick": t("Choose a photo…"), "moves": t("Moves")},
            "tiles": [{"id": k, "name": nm[k], "css": ground(k, night), "moving": SCENES[k][0]} for k in ORDER],
            "photo": ground("photo", night, photo_url) if photo_url else "",
            "at": what,
            "card": {"title": t("On the review screen"), "items": [["sheet", t("Card on a sheet")], ["plain", t("Words on the picture")]], "at": card},
            "vary": {"title": t("Vary the card's width"), "on": vary(cfg),
                     "sub": t("Each card's lines break somewhere new, so you learn the card, not where its words sit.")},
            "plain": "linear-gradient(180deg, #3a3a40, #2a2a2e)" if night else "linear-gradient(180deg, #e9e9ee, #dcdce3)",
            "soft": {"title": t("Soften the picture"), "on": soft},
            "note": t("A photo stays on this computer."),
            "done": t("Done")}


def look_js(v):
    return LOOK_JS.replace("__VIEW__", _json.dumps(v))

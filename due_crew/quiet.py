"""3.11.3, Quiet review: the review screen with less on it. Pure: what's injected, and the sums.

A switch, off by default (Settings › Study). On, while I review: Anki's top bar is put away by Anki's own
means (it comes back when the pointer leaves the card for the window's edge, as its "hide the top bar"
setting does: the bar takes its room back while it's out, and never covers the card); the bottom bar
loses its line and takes the card's own ground, its answer buttons plain words, each in its
own colour with its interval in brackets (a line under one only under the pointer); Show Answer in my
colour with a line under it; Edit and More are there when the pointer is
over the bar; Anki's counts are not on it (they have their home below); and one thin line across the
very top says how far through today's cards in this deck I am. The bar floats over the middle of the
page's foot (quiet_flow) and the page draws the rest of its strip itself, edge to edge, solid, in the card's
colour (GROUND_FIND): it reads as one whole bar, and a Pip comes up from the window's foot in front of it. What's left (Anki's three counts: new, learning, to review) is the
line itself: cut in what's done (grey, at the left) and what's left of each, in Anki's colours, with the
numbers when I point at it. (A pill for the counts was a second home, a choice in Settings: taken out.) The card itself is never touched: its template, its fonts,
its layout are its own. Pips come up from the corner as they always do.

Nothing here answers a card: the buttons are Anki's own, restyled where they stand, so every key, the
type-in-the-answer box and other add-ons' buttons work as they did. `quiet_flow.py` is the glue."""

import json

from .words import later as _later

# Anki's bottom bar (reviewer._bottomHTML): #outer > #innertable: td.stat (Edit), td#middle (the answer
# buttons; .nobold their intervals, .stattxt the counts and the timer), td.stat (More).
BAR_CSS = """
body.dc-quiet { background: var(--dc-quiet-bg, var(--canvas, transparent)) !important; }
body.dc-quiet #outer { background: transparent !important; border-top: 0 !important; box-shadow: none !important; }
body.dc-quiet .stat > button { opacity: 0; transition: opacity .15s; }
body.dc-quiet:hover .stat > button, body.dc-quiet .stat > button:focus-visible { opacity: 1; }
body.dc-quiet #middle button { appearance: none; -webkit-appearance: none; background: transparent !important; border: 0 !important;
  border-bottom: 2px solid transparent !important; border-radius: 0 !important; box-shadow: none !important; min-width: 0 !important;
  margin: 0 8px !important; padding: 4px 2px !important; font-weight: 500; color: var(--fg-subtle, #68685f) !important; cursor: pointer; }
body.dc-quiet #middle button:hover { color: var(--fg, #2b2b28) !important; }
body.dc-quiet #middle button[data-ease="1"] { color: __E1__ !important; }
body.dc-quiet #middle button[data-ease="1"]:hover, body.dc-quiet #middle button[data-ease="1"]:active { border-bottom-color: __E1__ !important; }
body.dc-quiet #middle button[data-ease="2"] { color: __E2__ !important; }
body.dc-quiet #middle button[data-ease="2"]:hover, body.dc-quiet #middle button[data-ease="2"]:active { border-bottom-color: __E2__ !important; }
body.dc-quiet #middle button[data-ease="3"] { color: __E3__ !important; }
body.dc-quiet #middle button[data-ease="3"]:hover, body.dc-quiet #middle button[data-ease="3"]:active { border-bottom-color: __E3__ !important; }
body.dc-quiet #middle button[data-ease="4"] { color: __E4__ !important; }
body.dc-quiet #middle button[data-ease="4"]:hover, body.dc-quiet #middle button[data-ease="4"]:active { border-bottom-color: __E4__ !important; }
body.dc-quiet #middle button#ansbut { color: __ACC__ !important; font-weight: 700; border-bottom-color: __ACC__ !important; }
body.dc-quiet .stat { display: table-cell !important; }
body.dc-quiet.dc-quiet-plain #middle button[data-ease] { color: var(--fg-subtle, #68685f) !important; }
body.dc-quiet.dc-quiet-plain #middle button[data-ease]:hover { color: var(--fg, #2b2b28) !important; border-bottom-color: currentColor !important; }
body.dc-quiet.dc-quiet-pic button { color: var(--fg, #222) !important; text-shadow: 0 0 2px var(--canvas, #fff), 0 0 6px var(--canvas, #fff); }
body.dc-quiet #middle button:focus-visible { outline: 2px solid __ACC__ !important; outline-offset: 3px; }
body.dc-quiet #middle .nobold { position: static !important; display: inline !important; margin: 0 0 0 5px !important; padding: 0 !important;
  font-weight: 400 !important; opacity: .75; color: inherit !important; }
body.dc-quiet #middle .nobold::before { content: "("; }
body.dc-quiet #middle .nobold::after { content: ")"; }
body.dc-quiet #middle .stattxt { display: none !important; }
"""


# an answer's own colour, under the pointer (light, dark)
BAR_INK = {"E1": ("#dc2626", "#f87171"), "E2": ("#b26a00", "#f0b45a"), "E3": ("#16a34a", "#4ade80"), "E4": ("#2563eb", "#93c5fd")}


STILL_MS = 3000  # 3.11.4: how long the pointer rests over the card before it's hidden
AIR = 12  # 3.11.4: how much more room the card's first line has under the line, in px

ANSWERS = ("colour", "plain", "hidden")  # 3.11.4, how the answers are shown; the first is the default


def answers_mode(value):
    return value if value in ANSWERS else ANSWERS[0]


def bar_js(on, accent=("#2e7d32", "#7cc47f"), answers="colour"):
    """Put the quiet look on Anki's bottom bar, or take it off. It can be run again and again: one style
    sheet, one class. accent: (light, dark). answers (3.11.4): "plain" takes the four answers' colours
    off (one ink; Show Answer keeps mine); "hidden" is the glue's (the bar itself is away till the pointer
    is at the window's foot: quiet_flow), and looks as "colour" does when it's there."""
    if not on:
        return ("(function(){var s=document.getElementById('dc-quiet-css');if(s){s.remove();}document.body.classList.remove('dc-quiet');"
                "document.body.style.removeProperty('--dc-quiet-bg');var d=document.getElementById('dc-quiet-bg');if(d){d.remove();}"
                "document.body.classList.remove('dc-quiet-pic');document.body.classList.remove('dc-quiet-plain');})();")
    ink = dict({k: list(v) for k, v in BAR_INK.items()}, ACC=list(accent))
    return ("(function(T){var n=/night/i.test(document.body.className)||document.documentElement.classList.contains('night-mode')?1:0,"
            "s=document.getElementById('dc-quiet-css');if(!s){s=document.createElement('style');s.id='dc-quiet-css';document.head.appendChild(s);}"
            "var css=%s.replace(/__([A-Z0-9]+)__/g,function(m,k){return T[k]?T[k][n]:m;});if(s.textContent!==css){s.textContent=css;}"
            "document.body.classList.add('dc-quiet');document.body.classList.toggle('dc-quiet-plain',%s);})(%s);"
            % (json.dumps(BAR_CSS), "true" if answers_mode(answers) == "plain" else "false", json.dumps(ink)))


# The card's own ground, as its page has it: the first of the page's body, its root, the card's holder
# and the card that has a colour of its own (a note type may put it on any of them); none, and it's
# Anki's. And its picture, when the page has one that stays put as the card scrolls (a background add-on's:
# an image on the body or the root, fixed to the window): then the strip the page draws under the answers
# shows the picture running through it, and the bar is told the picture and the page's size, to do the
# same. A picture that scrolls with the card can't be followed: the solid colour. The page keeps the
# colour (--dc-quiet-ground) and says both, as JSON.
GROUND_FIND = ("(function(){var c='',bg='',e=[document.body,document.documentElement,document.getElementById('qa'),document.querySelector('.card')];"
               "for(var i=0;i<e.length&&!c;i++){if(!e[i]){continue;}var g=getComputedStyle(e[i]).backgroundColor;"
               "if(g&&g!=='transparent'&&!/,\\s*0\\)$/.test(g)){c=g;}}"
               "for(var j=0;j<2&&!bg;j++){var s=getComputedStyle(e[j]);"
               "if(s.backgroundImage&&s.backgroundImage!=='none'&&/fixed/.test(s.backgroundAttachment)){bg=s.background;}}"
               "var r=document.documentElement,f=document.getElementById('dc-quiet-foot');"
               "if(c){r.style.setProperty('--dc-quiet-ground',c);}else{r.style.removeProperty('--dc-quiet-ground');}"
               "if(f){f.style.background=bg||'';if(!bg){f.style.backgroundColor='var(--dc-quiet-ground, var(--canvas, #f5f5f5))';}}"
               "return JSON.stringify({c:c,bg:bg,w:innerWidth,h:innerHeight});})()")

# (over a picture the answers' words are full ink with a soft halo of Anki's ground, to stay readable)
# the bar's own copy of the picture: a box the size of the card's page, set where that page stands behind
# the bar, so every way a picture can be sized or placed comes out the same in both
_PICTURE_JS = ("(function(P){var d=document.getElementById('dc-quiet-bg');document.body.classList.toggle('dc-quiet-pic',!!P);"
               "if(!P){if(d){d.remove();}return;}"
               "if(!d){d=document.createElement('div');d.id='dc-quiet-bg';d.setAttribute('aria-hidden','true');"
               "document.body.insertBefore(d,document.body.firstChild);}"
               "d.style.cssText='position:fixed;left:'+(-P.x)+'px;top:'+(-P.y)+'px;width:'+P.w+'px;height:'+P.h+'px;"
               "transform-origin:0 0;transform:scale('+P.k+');z-index:-1;pointer-events:none;';"
               "d.style.background=P.bg;d.style.backgroundAttachment='scroll';})(%s);")


def found(said):
    """What GROUND_FIND said, read: (colour or "", picture or None). A picture is {bg, w, h}: the page's
    computed background and its size. Each is checked before it's used."""
    import re
    try:
        got = json.loads(said) if isinstance(said, str) else {}
    except Exception:
        got = {}
    got = got if isinstance(got, dict) else {}
    colour = got.get("c")
    ok = isinstance(colour, str) and re.fullmatch(r"rgba?\([0-9., ]{5,40}\)", colour) and not colour.replace(" ", "").endswith(",0)")
    bg = got.get("bg")
    picture = None
    if isinstance(bg, str) and 0 < len(bg) <= 4000 and not re.search(r"[;{}<>\\]", bg) and "fixed" in bg:
        try:
            w, h = float(got.get("w")), float(got.get("h"))
            if 0 < w < 20000 and 0 < h < 20000:
                picture = {"bg": bg, "w": w, "h": h}
        except Exception:
            picture = None
    return (colour if ok else ""), picture


def ground_js(colour, picture=None, at=None):
    """The bottom bar takes the card's own ground, so the two read as one page. colour: found()'s;
    picture: found()'s, with at = (x, y, k): where the bar stands in the card's page, in the bar's own
    px, and how much bigger the card's page is drawn than the bar's (their zooms). No picture, or no
    place: the colour alone."""
    pic = None
    if picture and at:
        pic = {"bg": picture["bg"], "w": picture["w"], "h": picture["h"], "x": float(at[0]), "y": float(at[1]), "k": float(at[2] or 1)}
    return ("document.body.style.setProperty('--dc-quiet-bg', %s);" % json.dumps(colour or "")) + (_PICTURE_JS % json.dumps(pic))


def progress(done, left):
    """How far through the sitting: cards answered since I sat down, of those and what's left. 0..1."""
    done, left = max(0, int(done or 0)), max(0, int(left or 0))
    return round(done / (done + left), 4) if done + left else 0.0


# Anki's own colours for what's left (new, learning, to review), light and dark
COUNT_INK = (("#2563eb", "#93c5fd"), ("#dc2626", "#f87171"), ("#16a34a", "#4ade80"))
COUNT_NAMES = (_later("New"), _later("Learning"), _later("To review"))  # said with _t where shown


# the answers float over the middle of the card's foot, a corner each side left to the Pips
BAR_NARROW, BAR_WIDE, CORNER = 440, 600, 200  # the bar's least and most width; a corner's least
BUBBLE_SHADE = 14  # how far over the bar a Pip's bubble stands: its shadow's reach here (BUBBLE_SHADOW), and a little
BUBBLE_SHADOW = "0 2px 10px rgba(0,0,0,.2)"  # a bubble's shadow on the quiet screen: close, so it ends above the bar


# The top bar comes out over the card's page (quiet_flow._slide), and the card's own words step down
# from under it first. They move by a transform alone: the page is never laid out again as they go
# (a first try moved them by padding, a layout of the whole card at every frame, and it stuttered on a
# card with a picture). px: how far down (the bar's height in the page's px; 0: back up). The card's
# holder is touched only while the bar is out or on its way: at rest it has no transform of ours. The
# line goes with it. still: Reduce motion, no easing.
_TOP_JS = ("(function(PX,MS,STILL){var r=document.documentElement,s=document.getElementById('dc-quiet-topcss');"
           "if(!s){s=document.createElement('style');s.id='dc-quiet-topcss';document.head.appendChild(s);}"
           "var e=STILL?'none':'transform '+MS+'ms cubic-bezier(.215,.61,.355,1)',"
           "css='html.dc-quiet-anim #qa,html.dc-quiet-anim #dc-quiet-line,html.dc-quiet-anim #dc-quiet-nums{transition:'+e+';will-change:transform;}'"
           "+'html.dc-quiet-out #qa,html.dc-quiet-out #dc-quiet-line,html.dc-quiet-out #dc-quiet-nums{transform:translateY(var(--dc-quiet-top,0px));}';"
           "if(s.textContent!==css){s.textContent=css;}"
           "var has=r.classList.contains('dc-quiet-out');"
           "if(PX>0?(has&&r.style.getPropertyValue('--dc-quiet-top')===PX+'px'):!has){return;}"
           "r.classList.add('dc-quiet-anim');void r.offsetHeight;"
           "if(PX>0){r.style.setProperty('--dc-quiet-top',PX+'px');}r.classList.toggle('dc-quiet-out',PX>0);"
           "clearTimeout(window.dcQuietTopT);window.dcQuietTopT=setTimeout(function(){r.classList.remove('dc-quiet-anim');"
           "if(!r.classList.contains('dc-quiet-out')){r.style.removeProperty('--dc-quiet-top');}},STILL?0:MS+80);})(%s,%d,%s);")


def top_js(px, ms=260, still=False):
    return _TOP_JS % (json.dumps(round(max(0.0, float(px or 0)), 2)), max(0, int(ms)), "true" if still else "false")


def bar_width(window):
    """How wide the floating answers are in a window this wide; None when it's too narrow to leave the
    corners free (then the bar stands under the card, as Anki has it)."""
    window = int(window or 0)
    # (no wider than its words need, Edit and More at its ends: the rest of the foot is the corners', where a
    # Pip's bubble can sit by its Pip)
    return min(BAR_WIDE, window - 2 * CORNER) if window >= BAR_NARROW + 2 * CORNER else None


_CARD_JS = r"""
(function (F, A, C, AT, INK, NAMES, CLOCK, PAD, SHADE, SHADOW, CORNER) {
  var night = /night/i.test(document.body.className) || document.documentElement.classList.contains('night-mode') ? 1 : 0;
  function el(id, css) {
    var e = document.getElementById(id);
    if (!e) { e = document.createElement('div'); e.id = id; e.setAttribute('aria-hidden', 'true'); document.body.appendChild(e); }
    e.style.cssText = css; e.textContent = ''; return e;
  }
  function drop(id) { var e = document.getElementById(id); if (e) { e.remove(); } }
  function num(i, into) {
    var b = document.createElement('b');
    b.textContent = String(C[i]); b.title = NAMES[i];
    b.style.cssText = 'font-weight:700;color:' + INK[i][night] + ';' + (AT === i ? 'text-decoration:underline;' : '');
    into.appendChild(b);
  }
  function bit(into, w, colour, alpha) {
    var i = document.createElement('i');
    i.style.cssText = 'display:block;height:100%;flex:none;width:' + (Math.max(0, w) * 100).toFixed(2) + '%;background:' + colour + ';opacity:' + alpha + ';';
    into.appendChild(i);
  }
  F = Math.max(0, Math.min(1, F));
  // 3.11.4, the pointer goes when it's still: __STILL__ ms without a move over the card and it's hidden, back at
  // the first move. One timer, set again as the pointer moves; nothing runs while it rests
  if (!window.dcQuietIdle) {
    window.dcQuietIdle = 1;
    var hide = document.createElement('style');
    hide.id = 'dc-quiet-idle';
    hide.textContent = 'html.dc-quiet-still, html.dc-quiet-still * { cursor: none !important; }';
    document.head.appendChild(hide);
    var rest = function () {
      clearTimeout(window.dcQuietIdleT);
      if (!window.dcQuietCard) { return; }  // Quiet review went off: the pointer is Anki's again
      window.dcQuietIdleT = setTimeout(function () { if (window.dcQuietCard) { document.documentElement.classList.add('dc-quiet-still'); } }, __STILL__);
    };
    var moved = function () { document.documentElement.classList.remove('dc-quiet-still'); rest(); };
    document.addEventListener('mousemove', moved, {passive: true});
    document.addEventListener('mousedown', moved, {passive: true});
    rest();
  }
  // 3.11.4, a little air: with the top bar away the card's first line sat right under the line. A spacer of
  // ours before the card's holder (AIR px); the card's own template and margins are not touched
  var air = document.getElementById('dc-quiet-air');
  if (!air) { air = document.createElement('div'); air.id = 'dc-quiet-air'; air.setAttribute('aria-hidden', 'true'); }
  if (document.body.firstChild !== air) { document.body.insertBefore(air, document.body.firstChild); }
  air.style.cssText = 'height:__AIR__px;pointer-events:none;';
  // the answers float over the foot of this page (PAD, their height): the card can scroll clear of them, and
  // a Pip's bubble stands above them (cards.py reads --dc-quiet-lift)
  var pad = document.getElementById('dc-quiet-pad');
  if (PAD > 0) {
    if (!pad) { pad = document.createElement('div'); pad.id = 'dc-quiet-pad'; pad.setAttribute('aria-hidden', 'true'); document.body.appendChild(pad); }
    pad.style.cssText = 'height:' + PAD + 'px;pointer-events:none;';
    // the bar's strip, drawn here in the card's own colour from edge to edge: the answers stand on its
    // middle, and a Pip comes up in front of it from the window's foot
    var foot = document.getElementById('dc-quiet-foot');
    if (!foot) { foot = document.createElement('div'); foot.id = 'dc-quiet-foot'; foot.setAttribute('aria-hidden', 'true'); document.body.appendChild(foot); }
    foot.style.cssText = 'position:fixed;left:0;right:0;bottom:0;height:' + PAD + 'px;background-color:var(--dc-quiet-ground, var(--canvas, #f5f5f5));z-index:50;pointer-events:none;';
    __FIND__;
    // (a bubble stands just over the bar, its shadow close (SHADOW): none of it runs under the bar, where it
    // would be cut in a straight line; lifted by a full shadow's reach it stood far above its Pip)
    document.documentElement.style.setProperty('--dc-quiet-lift', (PAD + SHADE) + 'px');
    document.documentElement.style.setProperty('--dc-quiet-shadow', SHADOW);
    document.documentElement.style.setProperty('--dc-quiet-corner', (CORNER || 0) + 'px');  // (cards.py: a bubble that fits a corner stays by its Pip)
  } else {
    if (pad) { pad.remove(); }
    var gone = document.getElementById('dc-quiet-foot'); if (gone) { gone.remove(); }
    document.documentElement.style.removeProperty('--dc-quiet-lift');
    document.documentElement.style.removeProperty('--dc-quiet-shadow');
    document.documentElement.style.removeProperty('--dc-quiet-corner');
    document.documentElement.style.removeProperty('--dc-quiet-ground');
  }
  if (window.dcQuietTick) { clearInterval(window.dcQuietTick); window.dcQuietTick = null; }
  var left = C ? C[0] + C[1] + C[2] : 0, cut = C && left > 0 && !CLOCK;
  // the line: how far through, or (cut) what's done and what's left of each
  var line = el('dc-quiet-line', 'position:fixed;left:0;top:0;right:0;z-index:2147483000;display:flex;height:' + (cut ? 4 : 3) + 'px;'
    + 'pointer-events:' + (cut ? 'auto;padding-bottom:5px;' : 'none;') + (cut ? 'gap:2px;' : ''));
  if (cut) {
    bit(line, F, night ? '#aaaaaa' : '#777777', 0.5);
    for (var k = 0; k < 3; k++) { if (C[k] > 0) { bit(line, (1 - F) * C[k] / left, INK[k][night], 1); } }
    line.firstChild.style.flex = '1 1 auto';  // the gaps come out of what's done
    var say = el('dc-quiet-nums', 'position:fixed;right:10px;top:9px;z-index:2147483000;display:none;gap:9px;padding:2px 9px;border-radius:8px;'
      + 'font:12px system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;pointer-events:none;'
      + 'background:' + (night ? 'rgba(40,40,40,.92)' : 'rgba(255,255,255,.94)') + ';border:1px solid rgba(128,128,128,.3);');
    for (var j = 0; j < 3; j++) { num(j, say); }
    line.onmouseenter = function () { say.style.display = 'flex'; };
    line.onmouseleave = function () { say.style.display = 'none'; };
  } else if (CLOCK) {
    // a Fifteen is running: the line is its clock (it empties toward the right as the minutes go), with
    // the minutes left at its end; a break's is amber. It moves on by itself, a few seconds at a time.
    // What's left is one point away: over the line, its end says the three counts
    drop('dc-quiet-nums');
    line.style.height = '4px';
    line.style.pointerEvents = C ? 'auto' : 'none';
    line.style.paddingBottom = C ? '5px' : '0';
    line.style.backgroundClip = 'content-box';
    line.style.background = 'rgba(128,128,128,.16)';  // a clock has a face: the track shows what's still to run
    bit(line, 0, CLOCK.brk ? (night ? '#f0b45a' : '#b26a00') : A[night], 1);
    var mins = el('dc-quiet-nums', 'position:fixed;right:10px;top:8px;z-index:2147483000;padding:1px 8px;border-radius:8px;pointer-events:none;'
      + 'font:600 11.5px system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;'
      + 'color:' + (night ? '#dddddd' : '#555555') + ';background:' + (night ? 'rgba(40,40,40,.7)' : 'rgba(255,255,255,.75)') + ';');
    var over = false;
    var tick = function () {
      var ms = Math.max(0, CLOCK.end - Date.now()), done = CLOCK.total > 0 ? 1 - ms / (CLOCK.total * 1000) : 1;
      line.firstChild.style.width = (Math.max(0, Math.min(1, done)) * 100).toFixed(2) + '%';
      if (!over) { mins.textContent = CLOCK.say.replace('{n}', String(Math.ceil(ms / 60000))); }
      if (ms <= 0 && window.dcQuietTick) { clearInterval(window.dcQuietTick); window.dcQuietTick = null; }
    };
    tick();
    line.onmouseenter = C ? function () { over = true; mins.textContent = ''; mins.style.display = 'flex'; mins.style.gap = '9px'; for (var q = 0; q < 3; q++) { num(q, mins); } } : null;
    line.onmouseleave = C ? function () { over = false; mins.style.display = 'block'; tick(); } : null;
    window.dcQuietTick = setInterval(tick, 5000);
  } else {
    drop('dc-quiet-nums');
    line.onmouseenter = line.onmouseleave = null;
    bit(line, F, A[night], 1);
  }
})(__ARGS__);
"""

CARD_OFF = ("(function(){if(window.dcQuietTick){clearInterval(window.dcQuietTick);window.dcQuietTick=null;}"
            "['--dc-quiet-lift','--dc-quiet-ground','--dc-quiet-shadow','--dc-quiet-top','--dc-quiet-corner'].forEach(function(v){document.documentElement.style.removeProperty(v);});"
            "document.documentElement.classList.remove('dc-quiet-out');document.documentElement.classList.remove('dc-quiet-anim');"
            "window.dcQuietCard=null;window.dcQuietIdle=0;clearTimeout(window.dcQuietIdleT);"
            "document.documentElement.classList.remove('dc-quiet-still');"
            "['dc-quiet-line','dc-quiet-nums','dc-quiet-pad','dc-quiet-foot','dc-quiet-topcss','dc-quiet-air','dc-quiet-idle'].forEach(function(i){var e=document.getElementById(i);if(e){e.remove();}});})();")


def card_args(frac, accent=("#2e7d32", "#7cc47f"), counts=None, at=None, names=COUNT_NAMES, clock=None, pad=0, corner=0):
    """What the card's page is told to draw, as the text of its arguments (compared, to send it only when
    it changes). counts: (new, learning, to review) left, or None when Anki isn't showing them: then the
    line is plain. names: the three counts' names, as said here. clock: a Fifteen is running: {end: when
    its round (or break) ends, in ms since 1970; total: its length in seconds; brk; say: "{n} min left" as
    said here}: then the line is its clock, and what's left is said at its end when I point at it. pad:
    the height of the answers floating over the page's foot, in px (0: they stand under it, as Anki has
    them); corner: how wide the foot is beside them, each side, in px (a bubble that fits there sits by its
    Pip)."""
    counts = [max(0, int(n)) for n in counts[:3]] if counts is not None and len(counts) >= 3 else None
    args = [float(frac), list(accent), counts, at if at in (0, 1, 2) else None,
            [list(c) for c in COUNT_INK], [str(n) for n in names][:3],
            ({"end": int(clock["end"]), "total": float(clock.get("total") or 0), "brk": bool(clock.get("brk")),
              "say": str(clock.get("say") or "{n}")} if clock else None), max(0, int(pad or 0)), BUBBLE_SHADE, BUBBLE_SHADOW,
            max(0, int(corner or 0))]
    return ", ".join(json.dumps(a) for a in args)


def card_def():
    """The card's page's own drawing, as a function it keeps (window.dcQuietCard): sent once a page
    (3.11.3, the efficiency pass: it was 7 KB sent and run again at every question and every answer)."""
    body = _CARD_JS.strip().replace("__FIND__", GROUND_FIND).replace("__AIR__", str(AIR)).replace("__STILL__", str(STILL_MS))
    assert body.endswith("(__ARGS__);")
    return "window.dcQuietCard = " + body[:-len("(__ARGS__);")] + ";"


def card_call(args):
    """Draw with these (card_args): a line of script, for a page that has card_def."""
    return "if(window.dcQuietCard){window.dcQuietCard(%s);}" % args


def card_js(frac, accent=("#2e7d32", "#7cc47f"), counts=None, at=None, names=COUNT_NAMES, clock=None, pad=0, corner=0):
    """The card's page: the line across its top (decoration: it sends nothing, and takes only a hover),
    whole: its drawing and one draw of it. frac None takes it off."""
    if frac is None:
        return CARD_OFF
    return card_def() + card_call(card_args(frac, accent, counts, at, names, clock, pad, corner))

"""3.11.3, Quiet review: the review screen with less on it. Pure: what's injected, and the sums.

A switch, off by default (Settings › Study). On, while I review: Anki's top bar is put away by Anki's own
means (it comes back when the pointer leaves the card for the window's edge, as its "hide the top bar"
setting does); the bottom bar loses its ground, and its answer buttons are plain words, each with its
interval in brackets beside it, the one Anki would press on Space marked; Edit, More and the counts are
there when the pointer is over the bar (Anki's counts are not: they have their home below); and one thin
line across the very top says how far through today's cards in this deck I am. Both of Anki's bars float
over the card's page while it's on (quiet_flow): the line is the window's top edge, and a Pip comes up from its foot. What's left (Anki's three counts: new, learning, to review) has one of two
homes, mine to choose (`quiet_counts`): a small glass pill at the bottom left, opposite the Pips; or
the line itself, cut in what's done and what's left of each, with the numbers only when I point at it. The card itself is never touched: its template, its fonts,
its layout are its own. Pips come up from the corner as they always do.

Nothing here answers a card: the buttons are Anki's own, restyled where they stand, so every key, the
type-in-the-answer box and other add-ons' buttons work as they did. `quiet_flow.py` is the glue."""

import json

from .words import later as _later

# Anki's bottom bar (reviewer._bottomHTML): #outer > #innertable: td.stat (Edit), td#middle (the answer
# buttons; .nobold their intervals, .stattxt the counts and the timer), td.stat (More).
BAR_CSS = """
body.dc-quiet, body.dc-quiet #outer { background: var(--dc-quiet-bg, var(--canvas, transparent)) !important; border-top: 0 !important; box-shadow: none !important; }
body.dc-quiet .stat > button { opacity: 0; transition: opacity .15s; }
body.dc-quiet:hover .stat > button, body.dc-quiet .stat > button:focus-visible { opacity: 1; }
body.dc-quiet #middle button { appearance: none; -webkit-appearance: none; background: transparent !important; border: 0 !important;
  border-bottom: 2px solid transparent !important; border-radius: 0 !important; box-shadow: none !important; min-width: 0 !important;
  margin: 0 8px !important; padding: 4px 2px !important; font-weight: 500; color: var(--fg-subtle, #68685f) !important; cursor: pointer; }
body.dc-quiet #middle button:hover { color: var(--fg, #2b2b28) !important; }
body.dc-quiet #middle button#defease, body.dc-quiet #middle button#ansbut { color: __ACC__ !important; font-weight: 700; border-bottom-color: __ACC__ !important; }
body.dc-quiet #middle button:focus-visible { outline: 2px solid __ACC__ !important; outline-offset: 3px; }
body.dc-quiet #middle .nobold { position: static !important; display: inline !important; margin: 0 0 0 5px !important; padding: 0 !important;
  font-weight: 400 !important; opacity: .75; color: inherit !important; }
body.dc-quiet #middle .nobold::before { content: "("; }
body.dc-quiet #middle .nobold::after { content: ")"; }
body.dc-quiet #middle .stattxt { display: none !important; }
"""


def bar_js(on, accent=("#2e7d32", "#7cc47f")):
    """Put the quiet look on Anki's bottom bar, or take it off. It can be run again and again: one style
    sheet, one class. accent: (light, dark)."""
    if not on:
        return "(function(){var s=document.getElementById('dc-quiet-css');if(s){s.remove();}document.body.classList.remove('dc-quiet');})();"
    return ("(function(A){var n=/night/i.test(document.body.className)||document.documentElement.classList.contains('night-mode')?1:0,"
            "s=document.getElementById('dc-quiet-css');if(!s){s=document.createElement('style');s.id='dc-quiet-css';document.head.appendChild(s);}"
            "var css=%s.split('__ACC__').join(A[n]);if(s.textContent!==css){s.textContent=css;}document.body.classList.add('dc-quiet');})(%s);"
            % (json.dumps(BAR_CSS), json.dumps(list(accent))))


def ground_js(colour):
    """The bottom bar takes the card's own ground, so the two read as one page. colour: what the card's
    page says its body is (an rgb()/rgba() it computed), checked before it's used; anything else, Anki's."""
    import re
    ok = isinstance(colour, str) and re.fullmatch(r"rgba?\([0-9., ]{5,40}\)", colour) and not colour.replace(" ", "").endswith(",0)")
    return "document.body.style.setProperty('--dc-quiet-bg', %s);" % json.dumps(colour if ok else "")


def progress(done, left):
    """How far through the sitting: cards answered since I sat down, of those and what's left. 0..1."""
    done, left = max(0, int(done or 0)), max(0, int(left or 0))
    return round(done / (done + left), 4) if done + left else 0.0


COUNTS = ("pill", "line")   # where what's left is shown; the first is the default
# Anki's own colours for what's left (new, learning, to review), light and dark
COUNT_INK = (("#2563eb", "#93c5fd"), ("#dc2626", "#f87171"), ("#16a34a", "#4ade80"))
COUNT_NAMES = (_later("New"), _later("Learning"), _later("To review"))  # said with _t where shown


# the answers floating over the card's foot: how wide, with a corner each side left to the Pips
BAR_WIDE, BAR_NARROW, CORNER = 720, 440, 200


def bar_width(window):
    """How wide the floating answers are in a window this wide; None when it's too narrow to leave the
    corners free (then the bar stands under the card, as Anki has it)."""
    window = int(window or 0)
    return min(BAR_WIDE, window - 2 * CORNER) if window >= BAR_NARROW + 2 * CORNER else None


def counts_mode(value):
    return value if value in COUNTS else COUNTS[0]


_CARD_JS = r"""
(function (F, A, C, AT, MODE, INK, NAMES, CLOCK, PAD) {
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
  // the answers float over the foot of this page (PAD, their height): the card can scroll clear of them, and
  // a Pip's bubble stands above them (cards.py reads --dc-quiet-lift)
  var pad = document.getElementById('dc-quiet-pad');
  if (PAD > 0) {
    if (!pad) { pad = document.createElement('div'); pad.id = 'dc-quiet-pad'; pad.setAttribute('aria-hidden', 'true'); document.body.appendChild(pad); }
    pad.style.cssText = 'height:' + PAD + 'px;pointer-events:none;';
    document.documentElement.style.setProperty('--dc-quiet-lift', PAD + 'px');
  } else { if (pad) { pad.remove(); } document.documentElement.style.removeProperty('--dc-quiet-lift'); }
  if (window.dcQuietTick) { clearInterval(window.dcQuietTick); window.dcQuietTick = null; }
  var left = C ? C[0] + C[1] + C[2] : 0, cut = MODE === 'line' && C && left > 0 && !CLOCK;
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
    // the minutes left at its end; a break's is amber. It moves on by itself, a few seconds at a time
    drop('dc-quiet-nums');
    line.onmouseenter = line.onmouseleave = null;
    line.style.height = '4px';
    line.style.background = 'rgba(128,128,128,.16)';  // a clock has a face: the track shows what's still to run
    bit(line, 0, CLOCK.brk ? (night ? '#f0b45a' : '#b26a00') : A[night], 1);
    var mins = el('dc-quiet-nums', 'position:fixed;right:10px;top:8px;z-index:2147483000;padding:1px 8px;border-radius:8px;pointer-events:none;'
      + 'font:600 11.5px system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;'
      + 'color:' + (night ? '#dddddd' : '#555555') + ';background:' + (night ? 'rgba(40,40,40,.7)' : 'rgba(255,255,255,.75)') + ';');
    var tick = function () {
      var ms = Math.max(0, CLOCK.end - Date.now()), done = CLOCK.total > 0 ? 1 - ms / (CLOCK.total * 1000) : 1;
      line.firstChild.style.width = (Math.max(0, Math.min(1, done)) * 100).toFixed(2) + '%';
      mins.textContent = CLOCK.say.replace('{n}', String(Math.ceil(ms / 60000)));
      if (ms <= 0 && window.dcQuietTick) { clearInterval(window.dcQuietTick); window.dcQuietTick = null; }
    };
    tick();
    window.dcQuietTick = setInterval(tick, 5000);
  } else {
    drop('dc-quiet-nums');
    line.onmouseenter = line.onmouseleave = null;
    bit(line, F, A[night], 1);
  }
  // the pill: the three counts on glass, bottom left, opposite the Pips; it takes no clicks
  if ((MODE === 'pill' || CLOCK) && C) {
    var pill = el('dc-quiet-pill', 'position:fixed;left:12px;bottom:12px;z-index:2147482999;display:flex;gap:9px;padding:4px 12px;border-radius:999px;'
      + 'font:12.5px system-ui,-apple-system,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;pointer-events:none;'
      + 'background:' + (night ? 'rgba(52,52,52,.55)' : 'rgba(255,255,255,.6)') + ';'
      + '-webkit-backdrop-filter:blur(10px) saturate(1.4);backdrop-filter:blur(10px) saturate(1.4);'
      + 'border:1px solid ' + (night ? 'rgba(255,255,255,.14)' : 'rgba(0,0,0,.08)') + ';'
      + 'box-shadow:inset 0 1px 0 ' + (night ? 'rgba(255,255,255,.08)' : 'rgba(255,255,255,.6)') + ',0 4px 14px rgba(0,0,0,' + (night ? '.3' : '.08') + ');');
    for (var m = 0; m < 3; m++) { num(m, pill); }
  } else { drop('dc-quiet-pill'); }
})(__ARGS__);
"""

CARD_OFF = ("(function(){if(window.dcQuietTick){clearInterval(window.dcQuietTick);window.dcQuietTick=null;}"
            "document.documentElement.style.removeProperty('--dc-quiet-lift');"
            "['dc-quiet-line','dc-quiet-nums','dc-quiet-pill','dc-quiet-pad'].forEach(function(i){var e=document.getElementById(i);if(e){e.remove();}});})();")


def card_js(frac, accent=("#2e7d32", "#7cc47f"), counts=None, at=None, mode="pill", names=COUNT_NAMES, clock=None, pad=0):
    """The card's page: the line across its top, and the pill (decoration: neither sends anything; the
    pill takes no clicks, the line only a hover). frac None takes them off. counts: (new, learning, to
    review) left, or None when Anki isn't showing them: then the line is plain and there's no pill.
    names: the three counts' names, as said here. clock: a Fifteen is running: {end: when its round (or
    break) ends, in ms since 1970; total: its length in seconds; brk; say: "{n} min left" as said here}:
    then the line is its clock, and what's left is on the pill whichever home I chose. pad: the height of
    the answers floating over the page's foot, in px (0: they stand under it, as Anki has them)."""
    if frac is None:
        return CARD_OFF
    counts = [max(0, int(n)) for n in counts[:3]] if counts is not None and len(counts) >= 3 else None
    args = [float(frac), list(accent), counts, at if at in (0, 1, 2) else None, counts_mode(mode),
            [list(c) for c in COUNT_INK], [str(n) for n in names][:3],
            ({"end": int(clock["end"]), "total": float(clock.get("total") or 0), "brk": bool(clock.get("brk")),
              "say": str(clock.get("say") or "{n}")} if clock else None), max(0, int(pad or 0))]
    return _CARD_JS.replace("__ARGS__", ", ".join(json.dumps(a) for a in args))

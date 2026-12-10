"""3.11.5: Anki's deck list with each deck's progress. Progress, a small icon in the list's
heading, slides two bars in beside every deck: today (done of what there was to do) and the
whole deck (mature, young, not seen, suspended). A deck's bars open its numbers under it, one
deck at a time: Today, Deck, Size.

Pure: three queries' rows in (the glue reads them on the main thread, only while Detail is on),
each deck's own added up over the decks under it, and Anki's own page out with the bars in it. A
deck's numbers ride its bars' cell as eleven integers; the page's script draws the panel from
them. Nothing is sent anywhere, and it changes what's shown, never a card. A page that isn't
shaped as expected is left exactly as it was. Kept per computer (`deck_detail`, off to start).
"""
import html as _html
import json
import re

SWITCH = "deck_detail"
MATURE = 21  # days: Anki's own line between young and mature
# a card in a filtered deck counts in the deck it came from
_HOME = "CASE WHEN odid THEN odid ELSE did END"
CARDS = (f"SELECT {_HOME}, "
         f"SUM(queue != -1 AND type = 2 AND ivl >= {MATURE}), "
         f"SUM(queue != -1 AND type IN (1, 2, 3) AND NOT (type = 2 AND ivl >= {MATURE})), "
         "SUM(queue != -1 AND type = 0), SUM(queue = -1), SUM(queue IN (-2, -3)), COUNT(*), COUNT(DISTINCT nid) "
         "FROM cards GROUP BY 1")
MARKED = (f"SELECT {_HOME.replace('odid', 'c.odid').replace(' did', ' c.did')}, COUNT(*) FROM cards c JOIN notes n ON n.id = c.nid "
          "WHERE n.tags LIKE '% marked %' GROUP BY 1")
# today's answers (never a reschedule: ease 0), by the deck the card lives in; ? is the day's start in ms
TODAY = (f"SELECT {_HOME.replace('odid', 'c.odid').replace(' did', ' c.did')}, COUNT(*), SUM(r.ease = 1) "
         "FROM revlog r JOIN cards c ON c.id = r.cid WHERE r.id >= ? AND r.ease > 0 GROUP BY 1")
# done, again, buried, mature, young, unseen, suspended, cards, notes, marked
N = 10


def roll_up(cards, marked, today, names):
    """{deck id: [done, again, buried, mature, young, unseen, suspended, cards, notes, marked]}, each deck
    with the decks under it. names: {did: its full name}."""
    own = {}

    def at(did):
        return own.setdefault(int(did), [0] * N)
    for did, mature, young, unseen, susp, buried, n_cards, n_notes in cards:
        v = at(did)
        for i, x in ((2, buried), (3, mature), (4, young), (5, unseen), (6, susp), (7, n_cards), (8, n_notes)):
            v[i] += int(x or 0)
    for did, n in marked:
        at(did)[9] += int(n or 0)
    for did, done, again in today:
        v = at(did)
        v[0] += int(done or 0)
        v[1] += int(again or 0)
    by_name = {name: did for did, name in names.items()}
    out = {did: [0] * N for did in names}
    for did, v in own.items():
        name = names.get(did)
        if name is None:
            continue
        parts = name.split("::")
        for k in range(1, len(parts) + 1):  # itself, and every deck above it
            up = by_name.get("::".join(parts[:k]))
            if up is not None:
                o = out[up]
                for i in range(N):
                    o[i] += v[i]
    return out


def _pct(n, of):
    return max(0.0, min(100.0, 100.0 * n / of)) if of > 0 else 0.0


def cell(v, left):
    """A deck's bars: today (done of done + left) and the deck. Its numbers ride `data-d`."""
    done = v[0]
    sus = v[6]
    whole = v[3] + v[4] + v[5] + sus  # 3.11.5: every part its real share of the deck (a capped suspended pile made a fifth look like half)
    data = ",".join(str(int(x)) for x in [done, left] + list(v[1:]))
    seg = "".join(f'<i class="{c}" style="width:{_pct(n, whole):.2f}%"></i>'
                  for c, n in (("m", v[3]), ("y", v[4]), ("u", v[5]), ("s", sus)) if n > 0)
    return (f'<td class="dc-dd" data-d="{data}" onclick="event.stopPropagation();dcDD.open(this)">'
            f'<span class="dc-dd-w"><span class="dc-dd-b t"><i class="m" style="width:{_pct(done, done + left):.2f}%"></i></span>'
            f'<span class="dc-dd-b"><span class="dc-dd-g">{seg}</span></span></span></td>')


_HEAD = re.compile(r"(<tr>\s*<th colspan=5 align=start>)(.*?)(</th>)(.*?)(<th class=optscol>)", re.S)
_ROW = re.compile(r"(<tr class='[^']*' id='(\d+)'.*?)(<td align=center class=opts>.*?</tr>)", re.S)
_COUNT = re.compile(r'<span class="(?:new-count|learn-count|review-count|zero-count)"[^>]*>(\d+)</span>')


def rewrite(tree, on, detail, words):
    """Anki's deck list with the Detail pill in its heading and, when on, each deck's bars before its gear.
    detail: roll_up's; words: {"detail", "today", "deck"} as the person reads them (escaped here)."""
    e = _html.escape
    try:
        # 3.11.5, after a look: a small icon of three bars, grey till it's on; its word (Progress) is its tooltip
        word = e(words["detail"], quote=True)
        pill = (f'<button id="dc-dd-pill" type="button" title="{word}" aria-label="{word}" aria-pressed="{"true" if on else "false"}" '
                f'onclick="event.stopPropagation();dcDD.flip(this)"><i></i><i></i><i></i></button>')
        cols = (f'<th class="dc-dd-h"><span class="dc-dd-w"><span>{e(words["today"])}</span><span></span></span></th>'
                if on else "")
        # the pill is the heading of the last column, right of Due (and of the bars, when they're in)
        out, n = _HEAD.subn(lambda m: m.group(1) + m.group(2) + m.group(3) + m.group(4) + cols + '<th class="optscol dc-dd-o">' + pill,
                            tree, count=1)
        if not n:
            return tree
        if not on:
            return out

        def row(m):
            v = detail.get(int(m.group(2)))
            if v is None:
                return m.group(1) + '<td class="dc-dd"></td>' + m.group(3)
            left = sum(int(x) for x in _COUNT.findall(m.group(1)))
            return m.group(1) + cell(v, left) + m.group(3)
        return _ROW.sub(row, out)
    except Exception:
        return tree


T = 'center > table[cellpadding="3"]'


def css(light, dark, by_theme, lift=""):
    """Its styles: the accent by theme (by_theme: board._by_theme's shape, already given the config)."""
    return by_theme(T, f"--dc-dd-a: {light};", f"--dc-dd-a: {dark};") + _CSS.replace("__SHH__", lift or "inherit")


_CSS = """
#dc-dd-pill { -webkit-appearance: none; appearance: none; margin: 0; box-shadow: none; min-width: 0; min-height: 0; text-shadow: none;
  background: transparent; color: inherit; border: 0; border-radius: 5px; padding: 3px 4px; cursor: pointer; opacity: .5;
  display: inline-flex; gap: 2px; align-items: flex-end; height: 18px; box-sizing: border-box; vertical-align: middle; }
#dc-dd-pill i { display: block; width: 3px; border-radius: 1px; background: currentColor; }
#dc-dd-pill i:nth-child(1) { height: 5px; } #dc-dd-pill i:nth-child(2) { height: 10px; } #dc-dd-pill i:nth-child(3) { height: 7px; }
#dc-dd-pill:hover { opacity: 1; background: color-mix(in srgb, currentColor 10%, transparent); }
#dc-dd-pill:focus-visible { outline: 2px solid var(--dc-dd-a) !important; outline-offset: 2px; }
#dc-dd-pill[aria-pressed="true"] { color: var(--dc-dd-a); opacity: 1; }
html.dc-dd-on.dc-bg-on """ + T + """ { width: min(880px, calc(100vw - 32px)); }
html.dc-bg-on """ + T + """ { transition: width .32s cubic-bezier(.2,.7,.2,1), box-shadow .2s; }
""" + T + """ td.dc-dd, """ + T + """ th.dc-dd-h { padding: 0 6px !important; text-align: left !important; width: 1px !important; min-width: 0 !important; }
""" + T + """ th.dc-dd-h { padding: 2px 6px 8px !important; }
""" + T + """ th.dc-dd-o { text-align: right !important; white-space: nowrap; width: 1px !important; padding-left: 12px !important; }
html.dc-bg-on """ + T + """:hover { box-shadow: __SHH__ !important; }
""" + T + """ td.dc-dd { cursor: pointer; }
.dc-dd-w { display: flex; gap: 12px; align-items: center; width: 232px; overflow: hidden; border-radius: 6px; padding: 5px 4px; box-sizing: border-box;
  transition: width .32s cubic-bezier(.2,.7,.2,1), opacity .25s; }
.dc-dd-in .dc-dd-w { width: 0; opacity: 0; padding-left: 0; padding-right: 0; }
th.dc-dd-h .dc-dd-w { padding-top: 0; padding-bottom: 0; }
th.dc-dd-h .dc-dd-w > span { font: inherit; }
.dc-dd-w > :first-child { flex: 0 0 84px; }
.dc-dd-w > :last-child { flex: 1 1 auto; text-align: right; min-width: 0; }
tr.deck:hover td.dc-dd .dc-dd-w, tr.dc-dd-open td.dc-dd .dc-dd-w { background: color-mix(in srgb, currentColor 8%, transparent); }
.dc-dd-b { display: block; height: 8px; border-radius: 99px; overflow: hidden; background: color-mix(in srgb, currentColor 13%, transparent); }
.dc-dd-g { display: flex; gap: 2px; height: 100%; }
.dc-dd-b i { display: block; height: 100%; flex: none; }
.dc-dd-b.t i { border-radius: 99px; }
.dc-dd-b i.m, .dc-dd-k i.m { background: var(--dc-dd-a); }
.dc-dd-b i.y, .dc-dd-k i.y { background: color-mix(in srgb, var(--dc-dd-a) 48%, transparent); }
.dc-dd-b i.u { background: transparent; }
.dc-dd-k i.u { box-shadow: inset 0 0 0 1px color-mix(in srgb, currentColor 30%, transparent); }
.dc-dd-b i.s, .dc-dd-k i.s { background: repeating-linear-gradient(45deg, color-mix(in srgb, currentColor 45%, transparent) 0 2px, transparent 2px 5px); }
tr.dc-dd-row > td { padding: 0 !important; border: 0 !important; background: transparent !important; text-align: left !important; width: auto !important; }
.dc-dd-fold { display: grid; grid-template-rows: 0fr; transition: grid-template-rows .3s cubic-bezier(.2,.7,.2,1); }
.dc-dd-fold.on { grid-template-rows: 1fr; }
.dc-dd-fold > div { overflow: hidden; min-height: 0; }
.dc-dd-p { margin: 4px 8px 10px; padding: 12px 14px; border-radius: 10px; background: color-mix(in srgb, var(--dc-dd-a) 9%, transparent);
  display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px 26px; font-size: 12px; line-height: 1.4;
  font-variant-numeric: tabular-nums; text-align: left; }
.dc-dd-p .g { display: grid; gap: 5px; align-content: start; min-width: 0; }
.dc-dd-p h4 { margin: 0; display: flex; justify-content: space-between; gap: 8px; font-size: 10.5px; font-weight: 700; letter-spacing: .05em;
  text-transform: uppercase; opacity: .62; }
.dc-dd-p h4 b { opacity: 1; letter-spacing: 0; text-transform: none; font-size: 12px; }
.dc-dd-k { display: flex; justify-content: space-between; gap: 10px; }
.dc-dd-k > span { opacity: .68; }
.dc-dd-k.q { opacity: .72; }
.dc-dd-k b { font-weight: 600; }
.dc-dd-k b { margin-left: auto; }
.dc-dd-k em { font-style: normal; opacity: .62; min-width: 34px; text-align: right; }
.dc-dd-k i { display: inline-block; width: 8px; height: 8px; border-radius: 3px; margin-right: 6px; }
@media (max-width: 640px) { .dc-dd-w { width: 96px; } .dc-dd-w > :first-child { display: none; } }
@media (prefers-reduced-motion: reduce) { .dc-dd-w, .dc-dd-fold, """ + T + """ { transition: none !important; } }
"""


# The page's part. flip: the pill (the bars slide out before Detail goes); swap: the list drawn again in place,
# the bars sliding in when Detail has just come on; open: a deck's numbers under it, one at a time.
JS = r"""
(function () {
  if (window.dcDD) { return; }
  var W = %s, SEL = 'center > table[cellpadding="3"]';
  function f(n) { return Number(n).toLocaleString(); }
  function kv(k, v, c, q, of) {
    var pc = '<em>' + (of ? Math.round(100 * v / of) + '%%' : '') + '</em>';
    return '<div class="dc-dd-k' + (q ? ' q' : '') + '"><span>' + (c ? '<i class="' + c + '"></i>' : '') + k + '</span><b>' + f(v) + '</b>' + pc + '</div>';
  }
  function shut() {
    var o = document.querySelector('tr.dc-dd-open'); if (o) { o.classList.remove('dc-dd-open'); }
    var was = document.querySelector('tr.dc-dd-row:not(.out)');
    if (!was) { return; }
    was.classList.add('out'); was.firstChild.firstChild.classList.remove('on');
    setTimeout(function () { if (was.parentNode) { was.parentNode.removeChild(was); } }, 320);
  }
  // the doodles pinned beside the board step out of the list's way once it has settled (board/fridge.py's place)
  function settle() { setTimeout(function () { if (window.dcFridge) { try { window.dcFridge(); } catch (e) {} } }, 380); }
  window.dcDD = {
    flip: function (b) {
      var on = b.getAttribute('aria-pressed') !== 'true';
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      if (!on) { shut(); var t = document.querySelector(SEL); if (t) { t.classList.add('dc-dd-in'); } document.documentElement.classList.remove('dc-dd-on'); }
      pycmd('duecrew:deckdetail:' + (on ? '1' : '0') + '|' + (window.dcBK || ''));
    },
    swap: function (h, on, fresh) {
      var t = document.querySelector(SEL); if (!t) { return; }
      var go = function () {
        if (on && fresh) { t.classList.add('dc-dd-in'); }
        t.innerHTML = h;
        document.documentElement.classList.toggle('dc-dd-on', !!on);
        if (typeof init === 'function') { try { init(); } catch (e) {} }
        if (on && fresh) { void t.offsetWidth; requestAnimationFrame(function () { t.classList.remove('dc-dd-in'); }); }
        else { t.classList.remove('dc-dd-in'); }
        settle();
      };
      if (!on && fresh) { setTimeout(go, 300); } else { go(); }
    },
    open: function (td) {
      var tr = td.parentNode, again = tr.classList.contains('dc-dd-open');
      shut();
      if (again || !td.getAttribute('data-d')) { settle(); return; }
      var d = td.getAttribute('data-d').split(',').map(Number);
      // done, left, again, buried, mature, young, unseen, suspended, cards, notes, marked
      var all = d[4] + d[5] + d[6] + d[7], bars = td.querySelectorAll('.dc-dd-b');  // of the whole deck, suspended too
      var p = '<div class="dc-dd-p">' +
        '<div class="g"><h4>' + W.today + ' <b>' + (d[0] + d[1] ? Math.round(100 * d[0] / (d[0] + d[1])) + '%%' : '') + '</b></h4>' + bars[0].outerHTML +
        kv(W.done, d[0], '', 0, d[0] + d[1]) + kv(W.left, d[1], '', 0, d[0] + d[1]) + kv(W.again, d[2], '', 1, d[0]) + kv(W.buried, d[3], '', 1) + '</div>' +
        '<div class="g"><h4>' + W.deck + ' <b>' + (all ? W.seen.replace('{n}', Math.round(100 * (d[4] + d[5]) / all)) : '') + '</b></h4>' + bars[1].outerHTML +
        kv(W.mature, d[4], 'm', 0, all) + kv(W.young, d[5], 'y', 0, all) + kv(W.unseen, d[6], 'u', 0, all) + kv(W.suspended, d[7], 's', 0, all) + '</div>' +
        '<div class="g"><h4>' + W.size + '</h4>' + kv(W.cards, d[8]) + kv(W.notes, d[9]) + kv(W.marked, d[10], '', 1) + '</div></div>';
      var row = document.createElement('tr'); row.className = 'dc-dd-row';
      row.innerHTML = '<td colspan="' + (tr.cells.length + 4) + '"><div class="dc-dd-fold"><div>' + p + '</div></div></td>';
      tr.parentNode.insertBefore(row, tr.nextSibling);
      tr.classList.add('dc-dd-open');
      void row.offsetHeight; row.firstChild.firstChild.classList.add('on');
      settle();
    }
  };
})();
"""


def js(words):
    """The page's script, with the panel's words (escaped: they go into the page as markup)."""
    return JS % json.dumps({k: _html.escape(str(v)) for k, v in words.items()})

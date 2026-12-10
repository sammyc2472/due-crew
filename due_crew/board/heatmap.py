"""3.11.5: the heat map's panel, under Anki's deck list (heat.py is its view). Drawn with the
Decks page, never by a swap, so it carries its own sheet, tokens and script, as Magic search's
field does. Its squares fit the panel's width: no sideways scroll, a year or the last 365 days."""
import html as _html
import json as _json
import re as _re

from .. import plans as _P
from .. import words as _words
from ..words import t as _t, tn as _tn
from .base import CARD_SHADOW, CARD_SHADOW_HOVER, _fmt_time, button_reset, DEFAULT_ACCENT, _by_theme, _token_block, palette

HEAT_ID = "dc-heat"

_HEAT_CSS = """
#dc-heat { box-sizing: border-box; width: var(--dc-bg-deckw, 640px); max-width: calc(100vw - 32px); margin: 14px auto 4px; padding: 12px 14px 10px;
  background: var(--dc-bg); color: var(--dc-ink); border: 1px solid var(--dc-line); border-radius: 12px; box-shadow: __SH__;
  font: 12px/1.35 Inter, -apple-system, "Segoe UI", sans-serif; text-align: left; font-variant-numeric: tabular-nums; }
#dc-heat { position: relative; transition: box-shadow .2s; }
#dc-heat:hover { box-shadow: __SHH__; }
#dc-heat .gr { display: grid; grid-template-columns: 10px minmax(0, 1fr); gap: 4px 6px; }
#dc-heat .wd { display: grid; grid-template-rows: repeat(7, 1fr); gap: 2px; font-size: 9px; line-height: 1; color: var(--dc-muted); }
#dc-heat .wd span { display: flex; align-items: center; }
#dc-heat .co { color: var(--dc-accent); font-weight: 600; margin-top: 5px; }
#dc-heat .mo { display: grid; column-gap: 2px; font-size: 10.5px; color: var(--dc-muted); text-align: center; }
#dc-heat .mo span { white-space: nowrap; overflow: hidden; }
#dc-heat .hm { display: grid; grid-auto-flow: column; grid-template-rows: repeat(7, auto); gap: 2px; }
#dc-heat .hm i { display: block; aspect-ratio: 1; border-radius: 22%; background: var(--dc-well); cursor: pointer; }
#dc-heat .hm i.x { visibility: hidden; cursor: default; }
#dc-heat .l1 { background: color-mix(in srgb, var(--dc-accent) 28%, var(--dc-well)) !important; }
#dc-heat .l2 { background: color-mix(in srgb, var(--dc-accent) 52%, var(--dc-well)) !important; }
#dc-heat .l3 { background: color-mix(in srgb, var(--dc-accent) 78%, var(--dc-well)) !important; }
#dc-heat .l4 { background: var(--dc-accent) !important; }
#dc-heat .g1 { background: color-mix(in srgb, var(--dc-muted) 22%, var(--dc-well)) !important; }
#dc-heat .g2 { background: color-mix(in srgb, var(--dc-muted) 42%, var(--dc-well)) !important; }
#dc-heat .g3 { background: color-mix(in srgb, var(--dc-muted) 66%, var(--dc-well)) !important; }
#dc-heat .hm i.sd { background: color-mix(in srgb, var(--dc-accent) var(--p), var(--dc-well)); }
#dc-heat .hm i.gd { background: color-mix(in srgb, var(--dc-muted) calc(var(--p) * .7), var(--dc-well)); }
#dc-heat .key i.ramp { width: 44px; border-radius: 3px; background: linear-gradient(90deg, var(--dc-well),
  color-mix(in srgb, var(--dc-accent) 22%, var(--dc-well)) 12%, var(--dc-accent)); }
#dc-heat .key i.ramp.due { width: 22px; background: linear-gradient(90deg, color-mix(in srgb, var(--dc-muted) 16%, var(--dc-well)),
  color-mix(in srgb, var(--dc-muted) 70%, var(--dc-well))); }
#dc-heat .hm i.now { box-shadow: inset 0 0 0 2px var(--dc-ink); }
#dc-heat .hm i[data-d]:hover { box-shadow: inset 0 0 0 1.5px var(--dc-ink); }
#dc-heat .pop { position: absolute; z-index: 3; pointer-events: none; transform: translate(-50%, -100%); white-space: nowrap;
  background: var(--dc-ink); color: var(--dc-bg); border-radius: 7px; padding: 4px 9px; font-size: 11.5px; box-shadow: 0 2px 8px rgba(0,0,0,.25); }
#dc-heat .pop b { font-weight: 700; }
#dc-heat .ft { display: flex; justify-content: space-between; align-items: center; gap: 4px 12px; flex-wrap: wrap; margin-top: 7px; }
#dc-heat .tip { color: var(--dc-muted); min-height: 16px; }
#dc-heat .tip b { color: var(--dc-ink); font-weight: 600; }
#dc-heat .key { display: inline-flex; gap: 3px; align-items: center; color: var(--dc-muted); font-size: 10.5px; margin-left: auto; }
#dc-heat .key i { width: 9px; height: 9px; border-radius: 22%; display: inline-block; background: var(--dc-well); }
#dc-heat .key .sp { width: 6px; }
#dc-heat .st { color: var(--dc-muted); display: flex; gap: 2px 14px; flex-wrap: wrap; }
#dc-heat .st b { color: var(--dc-ink); font-weight: 700; }
#dc-heat .ct { display: inline-flex; gap: 8px; align-items: center; margin-left: auto; }
__RESET__
#dc-heat button:focus-visible { outline: 2px solid var(--dc-accent) !important; outline-offset: 1px; }
#dc-heat .dt { display: inline-flex; align-items: center; gap: 6px; min-width: 0; }
#dc-heat .ar { padding: 0 7px; line-height: 16px; font-size: 13px; }
#dc-heat .ar[disabled] { opacity: .35; cursor: default; }
#dc-heat .cw { border: 0; padding: 0; font-size: 11px !important; font-weight: 600; background: none; }
#dc-heat .cw:hover { color: var(--dc-ink); }
#dc-heat .ar { font-size: 12px !important; }
#dc-heat .cw::after { content: "▾"; margin-left: 3px; font-size: 9px; display: inline-block; transition: transform .25s; }
#dc-heat .cw[aria-expanded="true"] { color: var(--dc-ink); }
#dc-heat .cw[aria-expanded="true"]::after { transform: rotate(180deg); }
#dc-heat .fold { display: grid; grid-template-rows: 0fr; transition: grid-template-rows .3s cubic-bezier(.2,.7,.2,1); }
#dc-heat .fold.on { grid-template-rows: 1fr; }
#dc-heat .fold > div { overflow: hidden; min-height: 0; }
#dc-heat .rb { display: grid; grid-template-columns: minmax(48px, 96px) minmax(0, 1fr); gap: 4px 10px; align-items: center; padding-top: 9px;
  margin-top: 8px; border-top: 1px solid var(--dc-line); }
#dc-heat .who { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
#dc-heat .who.me { color: var(--dc-accent); }
#dc-heat a.who { color: var(--dc-ink); text-decoration: none; }
#dc-heat a.who:hover { text-decoration: underline; }
#dc-heat .hm i:focus { outline: none; }
#dc-heat .hm i:focus-visible { box-shadow: inset 0 0 0 2px var(--dc-ink), 0 0 0 2px var(--dc-bg), 0 0 0 4px var(--dc-ink); position: relative; z-index: 1; }
#dc-heat .rib { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 1px; }
#dc-heat .rib i { display: block; height: 12px; border-radius: 2px; background: var(--dc-well); }
@media (prefers-reduced-motion: reduce) { #dc-heat .fold, #dc-heat .cw::after { transition: none; } }
"""

# one listener for the squares (a day's line on a hover, its cards on a click), a year back and on, the crew
_HEAT_JS = """
(function () {
  var el = document.getElementById('dc-heat'); if (!el) { return; }
  var pop = el.querySelector('.pop');
  function send(c) { pycmd('duecrew:' + c + '|' + (window.dcBK || '')); }
  var hm = el.querySelector('.hm');
  hm.addEventListener('mouseover', function (e) {
    var t = e.target, say = t.getAttribute && t.getAttribute('data-t');
    if (!say) { pop.hidden = true; return; }
    show(t, say);
  });
  hm.addEventListener('mouseleave', function () { pop.hidden = true; });
  function show(t, say) {
    pop.innerHTML = say; pop.hidden = false;
    var a = t.getBoundingClientRect(), b = el.getBoundingClientRect(), half = pop.offsetWidth / 2;
    pop.style.left = Math.max(half + 4, Math.min(b.width - half - 4, a.left + a.width / 2 - b.left)) + 'px';
    pop.style.top = (a.top - b.top - 5) + 'px';
  }
  // the keyboard: the map is one stop (today, or the day last on); the arrows walk days and weeks, Enter opens
  // the day, Page Up and Down change the view; the day in focus says what a pointed-at one does
  var days = [].slice.call(hm.children);
  function into(c) {
    if (!c) { return; }
    days.forEach(function (x) { if (x.tabIndex === 0) { x.tabIndex = -1; } });
    c.tabIndex = 0; c.focus();
  }
  var home = hm.querySelector('.now') || hm.querySelector('i[data-d]');
  if (home) { home.tabIndex = 0; }
  hm.setAttribute('role', 'grid');
  hm.addEventListener('focusin', function (e) {
    var t = e.target, say = t.getAttribute && t.getAttribute('data-t');
    if (!say) { return; }
    if (!t.getAttribute('aria-label')) { var d = document.createElement('div'); d.innerHTML = say; t.setAttribute('aria-label', d.textContent); t.setAttribute('role', 'gridcell'); }
    show(t, say);
  });
  hm.addEventListener('focusout', function () { pop.hidden = true; });
  hm.addEventListener('keydown', function (e) {
    var step = { ArrowLeft: -7, ArrowRight: 7, ArrowUp: -1, ArrowDown: 1 }[e.key], i = days.indexOf(e.target);
    if (e.key === 'Enter' || e.key === ' ') {
      var d = e.target.getAttribute('data-d'); if (d) { e.preventDefault(); send('hmday:' + d); }
      return;
    }
    if (e.key === 'PageUp' || e.key === 'PageDown') {
      var b = el.querySelector('.ar[data-b=' + (e.key === 'PageUp' ? 'older' : 'newer') + ']');
      if (b && !b.disabled) { e.preventDefault(); window.dcHeatKeys = 1; b.click(); }
      return;
    }
    if (!step || i < 0) { return; }
    e.preventDefault();
    for (var j = i + step; j >= 0 && j < days.length; j += step) {  // over a gap between months, and a month's ragged edge
      if (days[j].getAttribute('data-d')) { into(days[j]); return; }
    }
  });
  if (window.dcHeatKeys) { window.dcHeatKeys = 0; if (home) { home.focus(); } }  // a view changed from the keys: back in the map
  // the crew's strips: a name opens their card; a day they studied says who, when, and whether I did too
  var rb = el.querySelector('.rb'), meta = el.querySelector('.rbd');
  if (rb && meta) {
    var M = {}; try { M = JSON.parse(meta.textContent); } catch (x) { M = {}; }
    var mine = rb.querySelector('.rib');
    rb.addEventListener('mouseover', function (e) {
      var t = e.target, strip = t.parentNode;
      if (t.tagName !== 'I' || !strip || !strip.classList.contains('rib') || !strip.getAttribute('data-n') || !t.className) { pop.hidden = true; return; }
      var k = [].indexOf.call(strip.children, t), both = mine && mine.children[k] && mine.children[k].className;
      var name = document.createElement('b'); name.textContent = strip.getAttribute('data-n');
      show(t, name.outerHTML + ' &middot; ' + ((M.days || [])[k] || '') + ' &middot; ' + (both ? M.w.both : M.w.one));
    });
    rb.addEventListener('mouseleave', function () { pop.hidden = true; });
    rb.addEventListener('click', function (e) {
      var u = e.target.getAttribute && e.target.getAttribute('data-u');
      if (u) { e.preventDefault(); send('profile:' + u); }
    });
  }
  hm.addEventListener('click', function (e) { var d = e.target.getAttribute && e.target.getAttribute('data-d'); if (d) { pop.hidden = true; send('hmday:' + d); } });
  [].forEach.call(el.querySelectorAll('.ar'), function (b) { b.onclick = function () { send('hmback:' + b.getAttribute('data-b')); }; });
  var cw = el.querySelector('.cw');
  if (cw) { cw.onclick = function () {
    var on = cw.getAttribute('aria-expanded') !== 'true';
    cw.setAttribute('aria-expanded', on ? 'true' : 'false'); el.querySelector('.fold').classList.toggle('on', on);
    send('hmcrew:' + (on ? '1' : '0'));
  }; }
})();
"""


def heat_panel(v, cfg, keyed=True):
    """The panel, from heat.view's view; "" with none. A friend's name and a deck's are theirs: escaped here.
    keyed: on the Decks page its clicks carry the board's key; on a deck's Overview (where a deck's own
    description runs) they go bare, and only the panel's own harmless ones are taken there."""
    if not v:
        return ""
    e = _html.escape
    accent = (cfg or {}).get("accent", DEFAULT_ACCENT)
    tokens = _by_theme(cfg or {}, "#" + HEAT_ID, _token_block(palette("light", accent)), _token_block(palette("dark", accent)))
    # a month is a block of its weeks, a narrow gap between two: one grid for the squares, the same for the months' names
    tpl = " 0.45fr ".join(f'repeat({int(b["cols"])}, minmax(0, 1fr))' for b in v["blocks"])
    grid = f'style="grid-template-columns: {tpl};"'
    col, mo = 1, []
    for b in v["blocks"]:
        yy = str(b["year"])[2:]
        mo.append(f'<span style="grid-column: {col} / span {int(b["cols"])}">{e(_words.month(b["month"]))} &rsquo;{yy}</span>')
        col += int(b["cols"]) + 1
    mo = "".join(mo)
    cells = []
    for c in v["cells"]:
        if c is None or c == "gap":
            cells.append('<i class="x"></i>')
            continue
        day = e(_P.day_said(c["day"]))
        said = (_t("{n} due", n=f'{c["n"]:,}') if c["k"] == "due" else _tn("{n} review", "{n} reviews", c["n"]))
        if c["k"] != "due" and c.get("s"):
            said += " &middot; " + _fmt_time(int(c["s"]) * 1000)
        # 3.11.5: a shade that deepens with the amount (heat.shade), not four steps
        cls = ("gd" if c["k"] == "due" else "sd") if c.get("p") else ""
        tint = f' style="--p: {int(c["p"])}%"' if c.get("p") else ""
        cells.append(f'<i class="{cls}{" now" if c["k"] == "today" else ""}"{tint} data-d="{c["day"]}" '
                     f'data-t="{e(f"<b>{day}</b> &middot; {said}", quote=True)}"></i>')
    key = (f'<span class="key">{_t("less")} <i class="ramp"></i> {_t("more")}'
           f'<span class="sp"></span><i class="ramp due"></i> {_t("due")}</span>')
    num = lambda label, val: f'<span>{label} <b>{val}</b></span>'  # noqa: E731
    st = [num(_t("Daily average"), _fmt_time(int(v.get("avg_secs") or 0) * 1000) if v.get("by") == "time" else f'{int(v["avg"]):,}'), num(_t("Days learned"), f'{int(v["pct"])}%'),
          num(_t("Longest streak"), _tn("{n} day", "{n} days", int(v["best"]))),
          num(_t("Current streak"), _tn("{n} day", "{n} days", int(v["streak"])))]
    arrow = lambda way, on, sign, tip: (f'<button type="button" class="ar" data-b="{way}" title="{tip}" aria-label="{tip}"'  # noqa: E731
                                        f'{"" if on else " disabled"}>{sign}</button>')
    rest = e(_P.day_said(v["first"]) + " " + v["first"][:4] + " – " + _P.day_said(v["last"]) + " " + v["last"][:4])
    if v.get("deck"):
        rest = f'<b>{e(str(v["deck"]).split("::")[-1])}</b> &middot; ' + rest
    dt = f'<span class="tip">{rest}</span>'
    if v.get("arrows", True):
        dt = arrow("older", v.get("older"), "&lsaquo;", _t("A year back")) + dt + arrow("newer", v.get("newer"), "&rsaquo;", _t("A year on"))
    wd = "".join(f'<span>{e(_words.weekday(i)[:1])}</span>' for i in range(7))
    lines = []
    tw = v.get("with") or []
    if tw:  # 3.11.5: who else studied today (from the board)
        who = ", ".join(e(str(n)) for n in tw[:4]) + (f" +{len(tw) - 4}" if len(tw) > 4 else "")
        lines.append((_tn("{n} studied with you today: {names}", "{n} studied with you today: {names}", len(tw), names=who) if v.get("me_today")
                      else _tn("{n} studied today: {names}", "{n} studied today: {names}", len(tw), names=who)))
    du = v.get("duet") or {}
    if du.get("cur"):  # and my run of days in a row shared with one crewmate, now and at its best
        lines.append(_tn("{n} day in a row with {name}", "{n} days in a row with {name}", int(du["cur"][1]), name=e(str(du["cur"][0]))))
    if du.get("best") and du.get("best") != du.get("cur"):
        lines.append(_tn("best {n} day with {name}", "best {n} days with {name}", int(du["best"][1]), name=e(str(du["best"][0]))))
    co = f'<div class="co">{" &middot; ".join(lines)}</div>' if lines else ""
    crew = fold = ""
    if v.get("crew"):
        crew = (f'<button type="button" class="cw" aria-expanded="{"true" if v["open"] else "false"}">{_t("Crew")}</button>')
        # 3.11.5: a name opens their card (Cheer is on it); a day they studied says who and when, and whether I did too
        def who(r):
            if r["you"]:
                return f'<span class="who me">{_t("You")}</span>'
            uid = _re.sub(r"[^A-Za-z0-9_-]", "", str(r.get("uid") or ""))
            return (f'<a class="who" href="#" data-u="{uid}" title="{_t("Their card")}">{e(r["name"])}</a>' if uid
                    else f'<span class="who">{e(r["name"])}</span>')
        rows = "".join(
            who(r) + f'<span class="rib" data-n="{e("" if r["you"] else r["name"], quote=True)}">'
            + "".join(f"""<i class="l{n}"></i>""" if n else "<i></i>" for n in r["cells"]) + '</span>'
            for r in v["rows"])
        days = _json.dumps([_P.day_said(d) for d in v.get("row_days") or []])
        words = _json.dumps({"both": _t("you both studied"), "one": _t("studied")})
        rows += f'<script type="application/json" class="rbd">{{"days": {days}, "w": {words}}}</script>'
        fold = f'<div class="fold{" on" if v["open"] else ""}"><div><div class="rb">{rows}</div></div></div>'
    sheet = _HEAT_CSS.replace("__SHH__", CARD_SHADOW_HOVER).replace("__SH__", CARD_SHADOW).replace("__RESET__", button_reset(
        "#dc-heat button", "background: transparent; color: var(--dc-muted); border: 1px solid var(--dc-line); padding: 2px 9px; "
        "font: 700 11px/1.3 inherit; font-family: inherit; cursor: pointer; border-radius: 999px;"))
    js = _HEAT_JS if keyed else _HEAT_JS.replace("pycmd('duecrew:' + c + '|' + (window.dcBK || ''))", "pycmd('duecrew:' + c)")
    return (f'<style>{tokens}{sheet}</style><div id="{HEAT_ID}"><div class="gr"><div class="wd">{wd}</div><div class="hm" {grid}>{"".join(cells)}</div>'
            f'<span></span><div class="mo" {grid}>{mo}</div></div><div class="pop" hidden></div>'
            f'<div class="ft"><span class="dt">{dt}</span>{key}</div>'
            f'<div class="ft"><span class="st">{"".join(st)}</span>'
            f'<span class="ct">{crew}</span></div>{co}{fold}</div>'
            f'<script>{js}</script>')

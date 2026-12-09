"""3.11.5: the heat map's panel, under Anki's deck list (heat.py is its view). Drawn with the
Decks page, never by a swap, so it carries its own sheet, tokens and script, as Magic search's
field does. Its squares fit the panel's width: no sideways scroll, a year or the last 365 days."""
import html as _html

from .. import plans as _P
from .. import words as _words
from ..words import t as _t, tn as _tn
from .base import CARD_SHADOW, button_reset, DEFAULT_ACCENT, _by_theme, _token_block, palette

HEAT_ID = "dc-heat"

_HEAT_CSS = """
#dc-heat { box-sizing: border-box; width: var(--dc-bg-deckw, 640px); max-width: calc(100vw - 32px); margin: 14px auto 4px; padding: 12px 14px 10px;
  background: var(--dc-bg); color: var(--dc-ink); border: 1px solid var(--dc-line); border-radius: 12px; box-shadow: __SH__;
  font: 12px/1.35 Inter, -apple-system, "Segoe UI", sans-serif; text-align: left; font-variant-numeric: tabular-nums; }
#dc-heat .mo { display: grid; font-size: 10px; color: var(--dc-muted); height: 13px; }
#dc-heat .mo span { white-space: nowrap; overflow: visible; }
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
#dc-heat .hm i.now { outline: 2px solid var(--dc-ink); outline-offset: 0; }
#dc-heat .hm i:hover { outline: 2px solid var(--dc-accent); outline-offset: 0; }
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
#dc-heat .rib { display: grid; grid-auto-flow: column; grid-auto-columns: 1fr; gap: 1px; }
#dc-heat .rib i { display: block; height: 12px; border-radius: 2px; background: var(--dc-well); }
@media (prefers-reduced-motion: reduce) { #dc-heat .fold, #dc-heat .cw::after { transition: none; } }
"""

# one listener for the squares (a day's line on a hover, its cards on a click), a year back and on, the crew
_HEAT_JS = """
(function () {
  var el = document.getElementById('dc-heat'); if (!el) { return; }
  var tip = el.querySelector('.tip'), rest = tip.innerHTML;
  function send(c) { pycmd('duecrew:' + c + '|' + (window.dcBK || '')); }
  var hm = el.querySelector('.hm');
  hm.addEventListener('mouseover', function (e) { var t = e.target; if (t.getAttribute && t.getAttribute('data-t')) { tip.innerHTML = t.getAttribute('data-t'); } });
  hm.addEventListener('mouseleave', function () { tip.innerHTML = rest; });
  hm.addEventListener('click', function (e) { var d = e.target.getAttribute && e.target.getAttribute('data-d'); if (d) { send('hmday:' + d); } });
  [].forEach.call(el.querySelectorAll('.ar'), function (b) { b.onclick = function () { send('hmback:' + b.getAttribute('data-b')); }; });
  var cw = el.querySelector('.cw');
  if (cw) { cw.onclick = function () {
    var on = cw.getAttribute('aria-expanded') !== 'true';
    cw.setAttribute('aria-expanded', on ? 'true' : 'false'); el.querySelector('.fold').classList.toggle('on', on);
    send('hmcrew:' + (on ? '1' : '0'));
  }; }
})();
"""


def heat_panel(v, cfg):
    """The panel, from heat.view's view; "" with none. A friend's name is theirs: escaped here."""
    if not v:
        return ""
    e = _html.escape
    accent = (cfg or {}).get("accent", DEFAULT_ACCENT)
    tokens = _by_theme(cfg or {}, "#" + HEAT_ID, _token_block(palette("light", accent)), _token_block(palette("dark", accent)))
    cols = int(v["weeks"])
    grid = f'style="grid-template-columns: repeat({cols}, minmax(0, 1fr));"'
    mo = "".join(f'<span style="grid-column: {c + 1}">{e(_words.month(m))}</span>' for c, m in v["months"])
    cells = []
    for c in v["cells"]:
        if c is None:
            cells.append('<i class="x"></i>')
            continue
        day = e(_P.day_said(c["day"]))
        said = (_t("{n} due", n=f'{c["n"]:,}') if c["k"] == "due" else _tn("{n} review", "{n} reviews", c["n"]))
        cls = ("g" if c["k"] == "due" else "l") + str(c["l"]) if c["l"] else ""
        cells.append(f'<i class="{cls}{" now" if c["k"] == "today" else ""}" data-d="{c["day"]}" '
                     f'data-t="{e(f"<b>{day}</b> &middot; {said}", quote=True)}"></i>')
    key = (f'<span class="key">{_t("less")} <i></i><i class="l1"></i><i class="l2"></i><i class="l3"></i><i class="l4"></i> {_t("more")}'
           f'<span class="sp"></span><i class="g2"></i> {_t("due")}</span>')
    num = lambda label, val: f'<span>{label} <b>{val}</b></span>'  # noqa: E731
    st = [num(_t("Daily average"), f'{int(v["avg"]):,}'), num(_t("Days learned"), f'{int(v["pct"])}%'),
          num(_t("Longest streak"), _tn("{n} day", "{n} days", int(v["best"]))),
          num(_t("Current streak"), _tn("{n} day", "{n} days", int(v["streak"])))]
    arrow = lambda way, on, sign, tip: (f'<button type="button" class="ar" data-b="{way}" title="{tip}" aria-label="{tip}"'  # noqa: E731
                                        f'{"" if on else " disabled"}>{sign}</button>')
    rest = e(_P.day_said(v["first"]) + " " + v["first"][:4] + " – " + _P.day_said(v["last"]) + " " + v["last"][:4])
    crew = fold = ""
    if v.get("crew"):
        crew = (f'<button type="button" class="cw" aria-expanded="{"true" if v["open"] else "false"}">{_t("Crew")}</button>')
        rows = "".join(
            f'<span class="who{" me" if r["you"] else ""}">{_t("You") if r["you"] else e(r["name"])}</span>'
            f'<span class="rib">{"".join(f"""<i class="l{n}"></i>""" if n else "<i></i>" for n in r["cells"])}</span>'
            for r in v["rows"])
        fold = f'<div class="fold{" on" if v["open"] else ""}"><div><div class="rb">{rows}</div></div></div>'
    sheet = _HEAT_CSS.replace("__SH__", CARD_SHADOW).replace("__RESET__", button_reset(
        "#dc-heat button", "background: transparent; color: var(--dc-muted); border: 1px solid var(--dc-line); padding: 2px 9px; "
        "font: 700 11px/1.3 inherit; font-family: inherit; cursor: pointer; border-radius: 999px;"))
    return (f'<style>{tokens}{sheet}</style><div id="{HEAT_ID}"><div class="mo" {grid}>{mo}</div><div class="hm" {grid}>{"".join(cells)}</div>'
            f'<div class="ft"><span class="dt">{arrow("older", v.get("older"), "&lsaquo;", _t("A year back"))}<span class="tip">{rest}</span>'
            f'{arrow("newer", v.get("newer"), "&rsaquo;", _t("A year on"))}</span>{key}</div>'
            f'<div class="ft"><span class="st">{"".join(st)}</span>'
            f'<span class="ct">{crew}</span></div>{fold}</div>'
            f'<script>{_HEAT_JS}</script>')

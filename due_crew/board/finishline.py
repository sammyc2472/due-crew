"""3.12 (Labs), Finish line: when I finish the cards I choose, in Insights' place
(finish.py counts it, finish_flow.py reads my deck and keeps my choice).

A part of the board (due_crew/board/, 3.9.8): see its __init__. Its words are
English only while it's in Labs (docs/languages.md: not wrapped yet)."""

import datetime as _dt
import html as _html

from .. import views as _views
from ..words import month as _month, weekday as _weekday
from .base import _pycmd

FINISH_CSS = """
    #due-crew .dc-fl { display: grid; gap: 14px; text-align: left; font-size: 12px; color: var(--dc-ink); }
    #due-crew .dc-fl a { color: var(--dc-accent); font-weight: 700; text-decoration: none; }
    #due-crew .fl-hero { background: var(--dc-you-bg); border-radius: 10px; padding: 12px 14px; display: grid; gap: 6px; }
    #due-crew .fl-hero .k { font-size: 10.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--dc-accent); }
    #due-crew .fl-hero .d { font-size: 26px; font-weight: 700; line-height: 1.1; font-variant-numeric: tabular-nums; }
    #due-crew .fl-hero .s { color: var(--dc-muted); }
    #due-crew .fl-hero .s b { color: var(--dc-ink); }
    #due-crew .fl-bar { position: relative; height: 8px; border-radius: 4px; background: var(--dc-well); overflow: hidden; margin-top: 2px; }
    #due-crew .fl-bar i { position: absolute; left: 0; top: 0; bottom: 0; background: color-mix(in srgb, var(--dc-accent) 45%, var(--dc-well)); }
    #due-crew .fl-bar i.m { background: var(--dc-accent); }
    #due-crew .fl-pick { display: grid; grid-template-columns: max-content 1fr; gap: 7px 12px; align-items: center; }
    #due-crew .fl-pick > span { color: var(--dc-muted); }
    #due-crew .fl-chips { display: flex; flex-wrap: wrap; gap: 6px; }
    #due-crew .fl-chips a { border: 1px solid var(--dc-line); border-radius: 999px; padding: 3px 11px; color: var(--dc-ink); font-weight: 500; }
    #due-crew .fl-chips a.on { background: var(--dc-accent); border-color: var(--dc-accent); color: var(--dc-accent-ink); font-weight: 700; }
    #due-crew .fl-chips i { width: 1px; background: var(--dc-line); margin: 2px 3px; }
    #due-crew .fl-h { font-size: 10.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--dc-muted);
      display: flex; gap: 10px; align-items: baseline; flex-wrap: wrap; }
    #due-crew .fl-h a, #due-crew .fl-h span { text-transform: none; letter-spacing: 0; font-size: 11.5px; }
    #due-crew .fl-h span { font-weight: 500; }
    #due-crew .fl-sec { display: grid; gap: 6px; border-top: 1px solid var(--dc-line); padding-top: 11px; }
    #due-crew .fl-way { display: grid; grid-template-columns: 16px minmax(120px, 1.5fr) minmax(64px, .7fr) minmax(84px, 1fr) minmax(84px, .9fr);
      gap: 8px; align-items: center; padding: 7px 10px; border-radius: 8px; border: 1px solid var(--dc-line); color: var(--dc-ink) !important;
      font-weight: 500 !important; font-variant-numeric: tabular-nums; }
    #due-crew .fl-way.on { border-color: var(--dc-accent); box-shadow: inset 0 0 0 1px var(--dc-accent); }
    #due-crew .fl-way .o { width: 12px; height: 12px; border-radius: 50%; border: 2px solid var(--dc-faded); box-sizing: border-box; }
    #due-crew .fl-way.on .o { border: 4px solid var(--dc-accent); }
    #due-crew .fl-way b { font-weight: 700; }
    #due-crew .fl-way .m { color: var(--dc-muted); }
    #due-crew .fl-way.off { color: var(--dc-muted) !important; }
    #due-crew .fl-way .w { grid-column: 3 / -1; color: var(--dc-muted); }
    #due-crew .fl-way .w a { margin-left: 4px; }
    #due-crew .fl-sub { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; padding: 0 10px 2px 34px; color: var(--dc-muted); }
    #due-crew .fl-sub a { border: 1px solid var(--dc-line); border-radius: 6px; padding: 1px 8px; color: var(--dc-ink); font-weight: 500; }
    #due-crew .fl-sub a.on { border-color: var(--dc-accent); color: var(--dc-accent); font-weight: 700; }
    #due-crew .fl-sub b { min-width: 30px; text-align: center; font-variant-numeric: tabular-nums; color: var(--dc-ink); }
    #due-crew .fl-chart svg { width: 100%; height: auto; display: block; overflow: visible; }
    #due-crew .fl-chart .b { fill: color-mix(in srgb, var(--dc-accent) 40%, var(--dc-bg)); }
    #due-crew .fl-chart .b.n { fill: var(--dc-accent); }
    #due-crew .fl-chart .g { stroke: var(--dc-line); stroke-dasharray: 2 3; }
    #due-crew .fl-chart .c { stroke: var(--dc-ink); stroke-width: 1; stroke-dasharray: 4 3; }
    #due-crew .fl-chart .e { stroke: var(--dc-accent); stroke-width: 1.5; }
    #due-crew .fl-chart .x { stroke: var(--dc-muted); stroke-width: 1; stroke-dasharray: 1 3; }
    #due-crew .fl-chart text { fill: var(--dc-muted); font-size: 10px; }
    #due-crew .fl-chart text.t { fill: var(--dc-ink); font-weight: 700; }
    #due-crew .fl-chart .hit { fill: transparent; }
    #due-crew .fl-next { color: var(--dc-muted); }
    #due-crew .fl-next b { color: var(--dc-ink); }
    #due-crew .fl-go { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; }
    #due-crew .fl-go a.bt { background: var(--dc-accent); color: var(--dc-accent-ink); border-radius: 99px; padding: 4px 16px; }
    #due-crew .fl-facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(104px, 1fr)); gap: 8px; }
    #due-crew .fl-facts > div { background: var(--dc-well); border-radius: 10px; padding: 9px 11px; display: grid; gap: 2px; align-content: start; }
    #due-crew .fl-facts b { font-size: 18px; font-variant-numeric: tabular-nums; line-height: 1.15; }
    #due-crew .fl-facts span { color: var(--dc-muted); font-size: 11.5px; }
    #due-crew .fl-wk { display: flex; gap: 3px; align-items: flex-end; height: 26px; }
    #due-crew .fl-wk i { flex: 1; background: var(--dc-accent); border-radius: 2px 2px 0 0; min-height: 2px; }
    #due-crew .fl-wkl { display: flex; gap: 3px; color: var(--dc-muted); font-size: 9.5px; }
    #due-crew .fl-wkl i { flex: 1; text-align: center; font-style: normal; }
    #due-crew .fl-blk { display: grid; grid-template-columns: minmax(110px, 1.4fr) minmax(70px, 1.2fr) 70px 60px; gap: 10px; align-items: center;
      padding: 5px 8px; border-radius: 7px; color: var(--dc-ink) !important; font-weight: 500 !important; font-variant-numeric: tabular-nums; }
    #due-crew .fl-blk:hover { background: var(--dc-well); }
    #due-crew .fl-blk.on { background: var(--dc-you-bg); box-shadow: inset 3px 0 var(--dc-accent); }
    #due-crew .fl-blk .nm { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    #due-crew .fl-blk .r { text-align: right; }
    #due-crew .fl-blk .m { color: var(--dc-muted); text-align: right; }
    #due-crew .fl-g { color: var(--dc-muted); font-size: 11.5px; font-weight: 700; margin-top: 4px; padding-left: 8px; }
    @media (max-width: 520px) {
      #due-crew .fl-way { grid-template-columns: 16px 1fr max-content; }
      #due-crew .fl-way .p3, #due-crew .fl-way .p4 { grid-column: 2 / -1; }
      #due-crew .fl-way .w { grid-column: 2 / -1; }
      #due-crew .fl-blk { grid-template-columns: 1fr 60px 52px; }
      #due-crew .fl-blk .fl-bar { display: none; }
    }
"""

_GROUPS = (("now", "In now"), ("ahead", "Ahead"), ("done", "Been through"))


def _fl_hm(m):
    m = int(round(float(m or 0)))
    return (f"{m // 60}h" if m % 60 == 0 else f"{m // 60}h {m % 60:02d}m") if m >= 60 else f"{m} min"


def _fl_hours(h):
    h = float(h or 0)
    return f"{h:.0f} h" if h >= 10 else f"{h:.1f} h" if h >= 0.95 else f"{max(1, int(round(h * 60)))} min"


def _fl_day(iso, today="", wd=True):
    """"Fri 9 Jul", with its year when it isn't this one."""
    try:
        d = _dt.date.fromisoformat(str(iso))
    except ValueError:
        return ""
    out = f"{d.day} {_month(d.month)}"
    if wd:
        out = f"{_weekday(d.weekday())} {out}"
    return out if str(today)[:4] == str(iso)[:4] else f"{out} {d.year}"


def _fl_chart(v):
    """Minutes a day, a bar a week: the weeks new cards still start in full colour, the reviews after
    them lighter; the day it ends, my exam, and the daily limit when that's the pace."""
    weeks = [float(x) for x in v.get("weeks") or []]
    if len(weeks) < 2:
        return ""
    W, H, L, B, T = 640, 132, 34, 18, 14
    top = max(max(weeks), float(v.get("cap") or 0) if v.get("way") == "cap" else 0, 30.0)
    step = 30 if top <= 150 else 60
    top = step * (int(top // step) + 1)
    bw = (W - L) / float(len(weeks))

    def y(m):
        return T + (H - T - B) * (1 - m / top)
    out = ""
    for g in range(0, int(top) + 1, step):
        out += (f'<line class="g" x1="{L}" x2="{W}" y1="{y(g):.1f}" y2="{y(g):.1f}"/>'
                f'<text x="{L - 5}" y="{y(g) + 3:.1f}" text-anchor="end">{_fl_hm(g) if g else "0"}</text>')
    last_new = (int(v["days"]) - 1) // 7 if v.get("days") else -1
    for i, m in enumerate(weeks):
        x = L + i * bw
        out += (f'<rect class="b{" n" if i <= last_new else ""}" x="{x + 0.5:.1f}" y="{y(m):.1f}" width="{max(1.0, bw - 1):.1f}" '
                f'height="{max(0.0, H - B - y(m)):.1f}" rx="1"><title>Week {i + 1}: {_fl_hm(m)} a day</title></rect>')
    try:
        t0 = _dt.date.fromisoformat(str(v.get("today")))
    except ValueError:
        t0 = None
    if t0:  # a month's name under its first week, as many as fit
        every, seen = max(1, int(round(len(weeks) / 4.3 / 8))), 0
        for i in range(len(weeks)):
            d = t0 + _dt.timedelta(days=7 * i)
            if i == 0 or d.day <= 7:
                if seen % every == 0:
                    out += f'<text x="{L + i * bw:.1f}" y="{H - 5}">{_html.escape(_month(d.month))}{" " + str(d.year)[2:] if d.month == 1 else ""}</text>'
                seen += 1
    if v.get("way") == "cap" and v.get("cap"):
        out += (f'<line class="c" x1="{L}" x2="{W}" y1="{y(v["cap"]):.1f}" y2="{y(v["cap"]):.1f}"/>'
                f'<text class="t" x="{W}" y="{y(v["cap"]) - 3:.1f}" text-anchor="end">{_fl_hm(v["cap"])}</text>')
    for k, cls, lab in ((v.get("end"), "e", "Done"), (v.get("exam_in"), "x", "Exam")):
        if k is not None and 0 < int(k) < len(weeks) * 7:
            x = L + int(k) / 7.0 * bw
            left = x > W - 60
            out += (f'<line class="{cls}" x1="{x:.1f}" x2="{x:.1f}" y1="{T - 8}" y2="{H - B}"/>'
                    f'<text class="t" x="{x + (-4 if left else 4):.1f}" y="{T - 1 if cls == "e" else T + 10}" '
                    f'text-anchor="{"end" if left else "start"}">{lab}</text>')
    return (f'<div class="fl-chart"><svg viewBox="0 0 {W} {H}" role="img" aria-label="Minutes a day, week by week">{out}</svg></div>')


def _ins_finish(did, v, deck_name=""):
    """Insights › Finish line: the date, what it counts, the pace (mine, my exam's, a daily limit's, my
    own), each week's minutes, what's next, and the deck's blocks. v: finish_flow.view."""
    _views.seen("finish", v)
    e = _html.escape
    v = v if isinstance(v, dict) else {}

    def cmd(act, arg=""):
        return _pycmd(f"insfinish:{did}:{act}:{arg}")
    trail = (f'<div class="tmt"><a href="#" onclick="{cmd("shut", 0)}">Insights</a> &rsaquo; '
             f'<b>Finish line</b>{" &middot; " + e(str(deck_name)) if deck_name else ""}</div>')
    css = f"<style>{FINISH_CSS}</style>"
    if v.get("few") or not v:
        return f'{css}<div class="dc-fl">{trail}<div class="tq0">Finish line fills in after a few weeks of reviews in this deck.</div></div>'
    today = str(v.get("today") or "")
    goal, kind = v.get("goal"), v.get("kind")
    left, total, seen, mature = int(v.get("left") or 0), int(v.get("total") or 0), int(v.get("seen") or 0), int(v.get("mature") or 0)
    pace = int(v.get("pace") or 0)

    def chip(label, on, act, arg, tip=""):
        tip_ = f' title="{e(tip)}"' if tip else ""
        return (f'<a href="#" role="button" aria-pressed="{"true" if on else "false"}"{" class=on" if on else ""}'
                f'{tip_} onclick="{cmd(act, arg)}">{label}</a>')
    # the answer
    if kind == "done":
        big, k = "Done", ("Every card seen" if goal == "seen" else "Every card mature")
        sub = f"<b>{total:,}</b> cards"
    elif kind == "none":
        big, k = "More than 3 years", ("Seen once by" if goal == "seen" else "Mature by")
        sub = f"<b>{left:,}</b> new cards left at <b>{pace}</b> a day. Pick a faster pace or fewer cards."
    else:
        big, k = _fl_day(v.get("day"), today), ("Seen once by" if goal == "seen" else "Mature by")
        wk = int(round(int(v.get("end") or 0) / 7.0))
        sub = (f"<b>{left:,}</b> new cards left at <b>{pace}</b> a day &middot; {wk:,} weeks &middot; "
               f"busiest week <b>{_fl_hm(v.get('peak'))}</b> a day")
        if goal == "mature" and left:
            sub += f" &middot; the last one starts {int(v.get('lag') or 0)} days before"
        if goal == "mature" and not left:
            sub = f"All seen. The last ones mature about {int(v.get('lag') or 0)} days after you started them."
    pct = (lambda n: f"{100.0 * n / total:.1f}" if total else "0")
    hero = (f'<div class="fl-hero"><div class="k">{k}</div><div class="d">{big}</div><div class="s">{sub}</div>'
            f'<div class="fl-bar" role="img" aria-label="{seen:,} of {total:,} seen"><i style="width:{pct(seen)}%"></i>'
            f'<i class="m" style="width:{pct(mature)}%"></i></div>'
            f'<div class="s"><b>{seen:,}</b> of {total:,} seen &middot; <b>{mature:,}</b> mature</div></div>')
    # what counts
    cards = ""
    if v.get("has_susp"):
        cards += (chip("Whole deck", v.get("scope") == "all", "scope", "all", "Suspended cards too")
                  + chip("In my reviews", v.get("scope") == "open", "scope", "open", "Only cards that aren't suspended"))
    if v.get("has_hy"):
        cards += ("<i></i>" if cards else "") + chip("High yield only", bool(v.get("hy")), "hy", "0" if v.get("hy") else "1",
                                                     "Cards with a high yield tag")
    nb = int(v.get("n_blocks") or 0)
    if nb:
        cards += ("<i></i>" if cards else "") + chip(f"{nb} block{'s' if nb != 1 else ''} &times;", True, "blocks", "all", "Count every block again")
    pick = '<div class="fl-pick">'
    if cards:
        pick += f'<span>Cards</span><div class="fl-chips">{cards}</div>'
    pick += ('<span>Done when</span><div class="fl-chips">'
             + chip("Seen once", goal == "seen", "goal", "seen")
             + chip("Mature", goal == "mature", "goal", "mature", "Three weeks or more between its reviews") + "</div></div>")
    # the pace
    names = {"pace4": "Your last 4 weeks", "pace12": "Your last 12 weeks", "exam": "A week before your exam",
             "cap": f"Under {_fl_hm(v.get('cap'))} a day"}
    ways, way = "", v.get("way")
    for w in v.get("ways") or []:
        name = names.get(w.get("key"), "")
        if w.get("pace") is None:
            why = {"noexam": f'<a href="#" onclick="{_pycmd("exampick")}">Add exam date</a>',
                   "nopace": "Not at any pace: too close",
                   "over": "Your reviews alone are already over it"}.get(w.get("why"), "")
            ways += f'<div class="fl-way off"><span class="o"></span><span>{name}</span><span class="w">{why}</span></div>'
        else:
            ways += (f'<a class="fl-way{" on" if w.get("on") else ""}" href="#" role="button" aria-pressed="{"true" if w.get("on") else "false"}" '
                     f'onclick="{cmd("way", w["key"])}"><span class="o"></span><span>{name}</span><b>{int(w["pace"])} a day</b>'
                     f'<span class="p3">{_fl_day(w.get("day"), today) or "More than 3 years"}</span>'
                     f'<span class="m p4">up to {_fl_hm(w.get("peak"))}</span></a>')
        if w.get("key") == "cap":
            ways += ('<div class="fl-sub">Most a day'
                     + "".join(f'<a href="#"{" class=on" if int(v.get("cap") or 0) == c else ""} onclick="{cmd("cap", c)}">{_fl_hm(c)}</a>'
                               for c in (90, 120, 150, 180)) + "</div>")
    own = way == "own"
    ways += (f'<div class="fl-way{" on" if own else ""}"><span class="o"></span><span>Your own</span><b>{f"{pace} a day" if own else ""}</b>'
             f'<span class="p3">{(_fl_day(v.get("day"), today) or "More than 3 years") if own else ""}</span>'
             f'<span class="m p4">{("up to " + _fl_hm(v.get("peak"))) if own else ""}</span></div>'
             '<div class="fl-sub">New cards a day'
             + "".join(f'<a href="#" aria-label="{abs(d)} {"fewer" if d < 0 else "more"}" onclick="{cmd("pace", max(1, min(300, pace + d)))}">'
                       f'{"&minus;" if d < 0 else "+"}{abs(d)}</a>' for d in (-10, -1))
             + f"<b>{pace}</b>"
             + "".join(f'<a href="#" aria-label="{d} more" onclick="{cmd("pace", max(1, min(300, pace + d)))}">+{d}</a>' for d in (1, 10))
             + "</div>")
    pace_sec = f'<div class="fl-sec"><div class="fl-h">Pace</div>{ways}</div>' if left else ""
    # the weeks, and tomorrow
    nx = v.get("next") or {}
    nxt = (f'<div class="fl-next">Tomorrow: <b>{int(nx.get("new") or 0):,}</b> new and <b>{int(nx.get("reviews") or 0):,}</b> reviews, '
           f'about <b>{_fl_hm(nx.get("mins"))}</b>.</div>')
    usual = f'<span>You now: {_fl_hm(v.get("usual"))} a day</span>' if v.get("usual") else ""
    chart = f'<div class="fl-sec"><div class="fl-h">Minutes a day, by week{usual}</div>{_fl_chart(v)}{nxt}</div>'
    plan_tip = f'A plan that ends {_fl_day(v.get("day"), today)}: it opens each day&rsquo;s cards for you'
    study_n = int(v.get("study") or 0)
    go = '<div class="fl-go">'
    if left and v.get("day"):
        go += f'<a class="bt" href="#" title="{plan_tip}" onclick="{cmd("plan")}">Make it a plan</a>'
    if study_n:
        go += f'<a href="#" title="A filtered deck of the next {study_n} new cards" onclick="{cmd("study")}">Study the next {study_n:,}</a>'
    if left:
        go += f'<a href="#" onclick="{cmd("browse")}">Browse what&rsquo;s left</a>'
    go += "</div>"
    # what it's counted from
    f = v.get("facts") or {}
    wk = [float(x) for x in f.get("week") or []][:7]
    hi = max(wk) if wk and max(wk) > 0 else 1.0
    bars = ('<div class="fl-wk" role="img" aria-label="New cards by weekday">'
            + "".join(f'<i style="height:{max(6, int(100 * x / hi))}%" title="{_weekday(i)}: {x:.0f}"></i>' for i, x in enumerate(wk)) + "</div>"
            '<div class="fl-wkl">' + "".join(f"<i>{_html.escape('MTWTFSS'[i])}</i>" for i in range(len(wk))) + "</div>") if wk else ""
    facts = ('<div class="fl-sec"><div class="fl-h">Counted from your reviews</div><div class="fl-facts">'
             f'<div><b>{float(f.get("p4") or 0):.0f}</b><span>new cards a day, last 4 weeks ({float(f.get("p12") or 0):.0f} over 12)</span></div>'
             f'<div>{bars}<span>new cards by weekday</span></div>'
             f'<div><b>{_fl_hm(f.get("usual"))}</b><span>a day, last 4 weeks &middot; studied {int(f.get("studied") or 0)} of 28 days</span></div>'
             f'<div><b>{float(f.get("secs") or 0):.1f} s</b><span>an answer{"" if f.get("own_secs") else " (a usual figure, till you have more reviews)"}</span></div>'
             f'<div><b>{int(f.get("ivl_at") or 0)} days</b><span>between reviews of a card six weeks in &middot; mature after {int(f.get("lag") or 0)}</span></div>'
             "</div></div>")
    # the blocks
    blocks = v.get("blocks") or []
    blk = ""
    if blocks:
        blk = ('<div class="fl-sec"><div class="fl-h">Blocks<span>Tap one to count only it</span>'
               + (f'<a href="#" onclick="{cmd("blocks", "all")}">All blocks</a>' if nb else "") + "</div>")
        for key, label in _GROUPS:
            rows = [b for b in blocks if b.get("state") == key]
            if not rows:
                continue
            blk += f'<div class="fl-g">{label}</div>'
            for b in rows:
                t, s = int(b.get("total") or 0), int(b.get("seen") or 0)
                blk += (f'<a class="fl-blk{" on" if b.get("on") else ""}" href="#" role="button" aria-pressed="{"true" if b.get("on") else "false"}" '
                        f'onclick="{cmd("block", int(b.get("i") or 0))}"><span class="nm">{e(str(b.get("name") or ""))}</span>'
                        f'<span class="fl-bar"><i class="m" style="width:{(100.0 * s / t if t else 0):.1f}%"></i></span>'
                        f'<span class="r">{int(b.get("left") or 0):,} left</span>'
                        f'<span class="m">{_fl_hours(b.get("hours")) if b.get("left") else "done"}</span></a>')
        blk += "</div>"
    return f'{css}<div class="dc-fl">{trail}{hero}{pick}{pace_sec}{chart}{go}{facts}{blk}</div>'


def _finish_line(did, fl):
    """Insights' line: the last answer and the way in; before the first look, the question."""
    if not isinstance(fl, dict):
        return ""
    go = _pycmd(f"insfinish:{did}:open:0")
    day = _fl_day(fl.get("day"), str(_dt.date.today().year), wd=False) if fl.get("day") else ""
    if fl.get("kind") in ("seen", "mature") and day:
        said = (f'{"Seen once" if fl["kind"] == "seen" else "Mature"} by <b>{day}</b> at {int(fl.get("pace") or 0)} new a day')
    elif fl.get("kind") == "done":
        said = "Every card you chose is done"
    else:
        said = "When will you finish this deck?"
    return f'<div class="iline">{said} &middot; <a href="#" onclick="{go}">Finish line</a></div>'

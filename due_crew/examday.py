"""3.11.5 The exam target: know a share of my exam's cards by its day. Pure: what the cards are in, the
forecast, the days' plan and the window's script out. `examday_flow` is its glue.

The exam is Settings › You's own date. What's on it is a basket, kept as rules read again each time (so a
card that joins a topic next week joins the exam): the cards I started since my last exam (Insights' scope),
decks, topics (tags), and marks (note guids, the one list), less what I said isn't on it. Each started card
has a memory (FSRS's, read on this computer), so its chance on the day is arithmetic; the cards Anki won't
show me before the day that would be under my target are brought forward, one early review each, as late as
fits under a limit of cards a day (or none): the fragile nearest the day. They're studied in one filtered deck that
reschedules by my answers (Anki credits an early review by the real gap: checked on Anki's own engine), so an
unanswered card goes home as it was. Mine alone, never sent; kept per profile in plans.json's `exam`.
"""

import json as _json

from . import team as _T
from .words import t, tn

TARGET_MIN, TARGET_MAX, TARGET = 80, 97, 90
FLOOR = 0.75  # on average: no card is left under this on the day
CEILINGS = (25, 50, 100, 200, 0)  # cards a day brought forward (0: no limit). Cards, as Anki's own limits are: nothing estimated
CEILING = 50
SECS = 12.0  # a card's answer, till my own average is known
LEAD = 4  # a new card needs this many days before the day to count
NEW_AT = 0.85  # a card started in time, on the day (a guess, said as one)
MARKS_MAX = 2000
RULES_MAX = 40
FRAGILE, MIDDLING = 4.0, 15.0  # a memory's stability in days: under the first, fragile; under the second, middling
WINDOWS = (2, 5, 8)  # how far before the day each kind may be reviewed: fragile, middling, solid
TRUST_KEEP = 6
# FSRS's growth of a memory on a right answer (its default settings: the shape is right, a person's own differ a
# little; the record of what was said against what happened corrects the rest)
_W8, _W9, _W10 = 1.54575, 0.1192, 1.01925


def grow(s, d, r):
    """A memory's stability after a right answer given at recall r (difficulty d, 1-10)."""
    import math
    s, d = max(float(s), 0.1), min(10.0, max(1.0, float(d or 5.0)))
    return s * (1.0 + math.exp(_W8) * (11.0 - d) * s ** -_W9 * (math.exp(_W10 * (1.0 - r)) - 1.0))


def after(ago, s, d, at, k, decay=None, dr=0.9):
    """A card's chance on the day (k days off) if it's reviewed `at` days from now: right, its memory grows;
    wrong, it's relearned and comes back at about my everyday setting."""
    r = _T.recall(ago + at, s, decay)
    return r * _T.recall(k - at, grow(s, d, r), decay) + (1.0 - r) * dr


def clean(st):
    """plans.json's `exam` as it can be used: {target, every, ceiling, eve, basket: {since, decks, tags,
    marks, out, out_tags}, trust, said}."""
    st = st if isinstance(st, dict) else {}
    b = st.get("basket") if isinstance(st.get("basket"), dict) else {}
    ints = lambda xs: [int(x) for x in (xs if isinstance(xs, list) else []) if str(x).lstrip("-").isdigit()][:RULES_MAX]  # noqa: E731
    strs = lambda xs, n, cap: [str(x)[:n] for x in (xs if isinstance(xs, list) else []) if isinstance(x, str) and x][:cap]  # noqa: E731
    target = st.get("target")
    ceiling = st.get("ceiling")
    return {"target": min(TARGET_MAX, max(TARGET_MIN, target)) if isinstance(target, int) and not isinstance(target, bool) else TARGET,
            "every": bool(st.get("every")), "eve": bool(st.get("eve")),
            "ceiling": ceiling if ceiling in CEILINGS else CEILING,
            "basket": {"since": b.get("since") is not False, "decks": ints(b.get("decks")), "tags": strs(b.get("tags"), 200, RULES_MAX),
                       "marks": strs(b.get("marks"), 64, MARKS_MAX), "out": strs(b.get("out"), 64, MARKS_MAX),
                       "out_tags": strs(b.get("out_tags"), 200, RULES_MAX)},
            "share": bool(st.get("share")),
            "trust": [x for x in (st.get("trust") if isinstance(st.get("trust"), list) else []) if isinstance(x, dict)][-TRUST_KEEP:],
            "said": st.get("said") if isinstance(st.get("said"), dict) else None}


def lean(trust):
    """How far the forecast has run over what happened, in points (0 with no record): taken off what's said."""
    gaps = [float(x.get("said", 0)) - float(x.get("got", 0)) for x in trust or [] if int(x.get("n") or 0) >= 20]
    return max(-3.0, min(8.0, sum(gaps) / len(gaps))) if gaps else 0.0


def kind(s):
    return 0 if s < FRAGILE else 1 if s < MIDDLING else 2


def forecast(cards, k, st, secs=SECS, dr=0.9):
    """The day's forecast and the days' plan. cards: [{cid, state, s, d, ago, due, decay}], state "new" (not
    started), "off" (suspended, buried, a leech: counted out), "none" (started, no memory yet) or "ok"; ago:
    days since its last review; due: days until Anki shows it (under 0: overdue). k: days to the exam, the day
    itself not counted. Returns {n, now, reach, mix, picked, plan: [[cid] per day], unplaced, new_per_day, new_by,
    cap, minutes}: now, the average as things stand (overdue left, unseen unknown); reach, with today's part done
    each day (overdue cleared, the picked brought forward, new cards started in time)."""
    target = st["target"] / 100.0
    k = max(int(k), 0)
    mix = {"ontrack": 0, "coming": 0, "forward": 0, "overdue": 0, "new": 0, "off": 0, "none": 0}
    now, reach, cands, n = [], [], [], 0
    for c in cards:
        state = c.get("state")
        if state == "off":
            mix["off"] += 1
            continue
        n += 1
        if state == "new":
            mix["new"] += 1
            now.append(0.0)
            reach.append(NEW_AT if k > LEAD else 0.0)
            continue
        if state != "ok":
            mix["none"] += 1
            now.append(dr)
            reach.append(dr)
            continue
        s, d, ago, due, decay = c["s"], c.get("d") or 5.0, max(int(c.get("ago") or 0), 0), int(c.get("due") or 0), c.get("decay")
        alone = _T.recall(ago + k, s, decay)
        if due < 0:
            mix["overdue"] += 1
            now.append(alone)
            reach.append(after(ago, s, d, 0, k, decay, dr) if k else alone)
        elif due < k:
            mix["coming"] += 1
            r = after(ago, s, d, due, k, decay, dr)
            now.append(r)
            reach.append(r)
        else:
            now.append(alone)
            reach.append(alone)
            if alone < target or alone < FLOOR:
                cands.append((alone, len(reach) - 1, c))
            else:
                mix["ontrack"] += 1
    # which of them: every card under the target, or the weakest until the average is there (and none under the floor)
    cands.sort(key=lambda x: x[0])
    days = [i for i in range(k) if not (st.get("eve") and i == k - 1 and k > 1)]
    cap = int(st["ceiling"]) or 10 ** 9
    plan, load = [[] for _ in range(k)], [0] * k
    picked, unplaced = 0, 0
    total = sum(reach)
    for alone, at, c in cands:
        need = st.get("every") or alone < FLOOR or (n and total / n < target)
        if not need or not days:
            mix["ontrack"] += 1
            continue
        w = WINDOWS[kind(c["s"])]
        # as late as fits: the day in its window (from the last one back) with the least on it; then earlier
        win = [i for i in days if i >= k - w] or days[-1:]
        open_ = [i for i in win if load[i] < cap] or [i for i in reversed(days) if load[i] < cap][:1]
        mix["forward"] += 1
        if not open_:
            unplaced += 1
            continue
        day = min(open_, key=lambda i: (load[i], -i))
        plan[day].append(c["cid"])
        load[day] += 1
        picked += 1
        got = after(max(int(c.get("ago") or 0), 0), c["s"], c.get("d") or 5.0, day, k, c.get("decay"), dr)
        total += got - reach[at]
        reach[at] = got
    new_days = max(k - LEAD, 0)
    return {"n": n, "now": (sum(now) / n) if n else 0.0, "reach": (total / n) if n else 0.0, "mix": mix, "picked": picked,
            "plan": plan, "unplaced": unplaced, "cap": cap,
            "new_per_day": -(-mix["new"] // new_days) if mix["new"] and new_days else 0, "new_days": new_days,
            "minutes": [int(round(x * float(secs) / 60.0)) for x in load]}


def pct(x, lean_by=0.0):
    return int(round(max(0.0, min(1.0, x)) * 100 - lean_by))


def line_view(f, st, day, k, name="", fsrs=True, empty=False):
    """What Today's line and the window are told ({}: no exam ahead). f: forecast()'s."""
    if not day:
        return {}
    out = {"day": str(day), "in": int(k), "name": str(name or ""), "fsrs": bool(fsrs), "empty": bool(empty), "target": st["target"],
           "every": st["every"], "eve": st["eve"], "ceiling": st["ceiling"]}
    if not fsrs or empty or not f:
        return out
    by = lean(st.get("trust"))
    ahead = len(f["plan"][0]) if f["plan"] else 0
    out.update(n=f["n"], now=pct(f["now"], by), reach=pct(f["reach"], by), mix=dict(f["mix"]), ahead=ahead,
               ahead_min=max(1, f["minutes"][0]) if ahead else 0, per_day=[len(x) for x in f["plan"]], picked=f["picked"],
               unplaced=f["unplaced"], new_per_day=f["new_per_day"], new_days=f["new_days"], lean=round(by, 1),
               record=[{"said": int(x.get("said", 0)), "got": int(x.get("got", 0)), "n": int(x.get("n", 0))} for x in (st.get("trust") or [])[-1:]])
    out["there"] = out["now"] >= st["target"] and not f["mix"]["overdue"]
    return out


def said(v):
    """The line's one sentence."""
    if not v.get("fsrs"):
        return t("Your exam's forecast needs FSRS (Anki's Deck options).")
    if v.get("empty"):
        return t("Say what's on your exam, and see what you'd know on the day.")
    if v.get("there"):
        return t("On track: about {p}% on the day.", p=v["now"])
    return t("About {p}% on the day as things stand; {q}% with today's part each day.", p=v["now"], q=v["reach"])


def parts(v):
    """Today's part, as short phrases."""
    out = []
    m = v.get("mix") or {}
    if m.get("overdue"):
        out.append(tn("{n} overdue first", "{n} overdue first", m["overdue"], n=f'{m["overdue"]:,}'))
    if v.get("ahead"):
        out.append(t("{n} ahead, about {m} min", n=f'{v["ahead"]:,}', m=v["ahead_min"]))
    if v.get("new_per_day"):
        out.append(tn("{n} new a day for {d} days", "{n} new a day for {d} days", v["new_per_day"], n=v["new_per_day"], d=v["new_days"]))
    return out


def tag_match(tags, rules):
    """A note's tags (as Anki keeps them, space-separated) against topic rules: a rule is a tag or one above it."""
    have = [x.lower() for x in str(tags or "").split()]
    for r in rules:
        r = r.lower()
        if any(x == r or x.startswith(r + "::") for x in have):
            return True
    return False


# The exam's window (a dcPop on the Decks screen). Each click is one duecrew:aim… command; the glue answers by
# drawing the window again with what's true now.
EXAM_JS = r"""
(function (V) {
  var T = window.dcPop.theme(), tok = T.tok;
  var pop = window.dcPop.make({ id: 'dc-exam', label: V.title, z: 80, pad: '5vh 16px 16px' }), back = pop.back;
  var ink = tok('ink', '#1c1c1e', '#f2f2f7'), mute = tok('muted', '#6b6b70', '#a1a1a6'), card = tok('bg', '#ffffff', '#2c2c2e'),
      line = tok('line', 'rgba(0,0,0,.12)', 'rgba(255,255,255,.14)'), accent = tok('accent', '#2f9e5b', '#46c079'), aink = tok('accent-ink', '#fff', '#122912');
  var COL = { ontrack: accent, coming: T.night ? '#7fa8ee' : '#3f6fc4', forward: T.night ? '#e0a94a' : '#b36b00', overdue: T.night ? '#ff8f85' : '#b8322b', 'new': mute };
  var st = document.createElement('style');
  st.textContent = pop.css(
    '#dc-exam .ex{width:min(580px,100%);background:' + card + ';color:' + ink + ';border-radius:14px;padding:16px 18px 14px;text-align:left;font:13px/1.4 ' + T.font + ';box-shadow:0 12px 40px rgba(0,0,0,.28);}' +
    '#dc-exam h2{font-size:15px;font-weight:700;margin:0;}' +
    '#dc-exam h3{font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:' + mute + ';margin:14px 0 6px;}' +
    '#dc-exam .ex-sub{color:' + mute + ';font-size:12px;}' +
    '#dc-exam .ex-big{font-size:19px;font-weight:700;margin:10px 0 2px;line-height:1.25;}' +
    '#dc-exam .ex-big b{color:' + accent + ';}' +
    '#dc-exam .ex-mix{display:flex;height:16px;border-radius:5px;overflow:hidden;gap:2px;margin:10px 0 8px;}' +
    '#dc-exam .ex-mix i{display:block;min-width:2px;color-scheme:only light;}' +
    '#dc-exam .ex-key{display:grid;gap:4px;}' +
    '#dc-exam .ex-key div{display:grid;grid-template-columns:12px minmax(0,1fr);gap:8px;color:' + mute + ';}' +
    '#dc-exam .ex-key i{width:10px;height:10px;border-radius:3px;margin-top:4px;color-scheme:only light;}' +
    '#dc-exam .ex-key b{color:' + ink + ';}' +
    '#dc-exam .ex-do{border:1px solid ' + line + ';border-radius:9px;padding:9px 11px;margin-top:10px;display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap;}' +
    '#dc-exam .ex-box{border:1px solid ' + line + ';border-radius:9px;}' +
    '#dc-exam .ex-row{display:flex;align-items:center;justify-content:space-between;gap:6px 12px;padding:7px 11px;flex-wrap:wrap;}' +
    '#dc-exam .ex-row + .ex-row{border-top:1px solid ' + line + ';}' +
    '#dc-exam .ex-lab{display:grid;gap:1px;min-width:0;}' +
    '#dc-exam .ex-lab small{font-size:11.5px;color:' + mute + ';}' +
    '#dc-exam .ex-seg{display:inline-flex;flex:none;}' +
    '#dc-exam .ex-seg button{font:inherit;font-size:11.5px;font-weight:700;cursor:pointer;border:1px solid ' + line + ';background:transparent;color:' + mute + ';padding:2px 10px;border-radius:0;}' +
    '#dc-exam .ex-seg button:first-child{border-radius:99px 0 0 99px;}' +
    '#dc-exam .ex-seg button:last-child{border-radius:0 99px 99px 0;}' +
    '#dc-exam .ex-seg button + button{border-left:none;}' +
    '#dc-exam .ex-seg button.on{background:' + accent + ';border-color:' + accent + ';color:' + aink + ';}' +
    '#dc-exam .ex-sw{width:30px;height:17px;padding:0;box-sizing:border-box;border-radius:99px;border:0;background:' + line + ';position:relative;cursor:pointer;flex:none;}' +
    '#dc-exam .ex-sw::after{content:"";position:absolute;left:2px;top:2px;width:13px;height:13px;border-radius:50%;background:' + card + ';}' +
    '#dc-exam .ex-sw.on{background:' + accent + ';}' +
    '#dc-exam .ex-sw.on::after{left:15px;}' +
    '#dc-exam .ex-dial{width:170px;accent-color:' + accent + ';margin:0;}' +
    '#dc-exam .ex-btn{font:inherit;font-size:12px;font-weight:700;padding:5px 14px;border-radius:99px;cursor:pointer;border:1px solid ' + line + ';background:none;color:' + ink + ';}' +
    '#dc-exam .ex-btn.main{background:' + accent + ';border-color:' + accent + ';color:' + aink + ';}' +
    '#dc-exam .ex-x{border:0;background:none;color:' + mute + ';font:inherit;font-size:15px;line-height:1;cursor:pointer;padding:2px 6px;border-radius:6px;}' +
    '#dc-exam .ex-n{color:' + mute + ';font-variant-numeric:tabular-nums;}' +
    '#dc-exam .ex-foot{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:14px;flex-wrap:wrap;}' +
    '#dc-exam button:focus-visible,#dc-exam input:focus-visible{outline:2px solid ' + ink + ' !important;outline-offset:2px;}');
  back.appendChild(st);
  function send(cmd) { if (typeof pycmd !== 'undefined') { pycmd('duecrew:' + cmd + '|' + window.dcBK); } }
  function mk(tag, cls, text) { var e = document.createElement(tag); if (cls) { e.className = cls; } if (text != null) { e.textContent = text; } return e; }
  function btn(text, cmd, cls) { var b = mk('button', cls || 'ex-btn', text); b.type = 'button'; b.onclick = function () { send(cmd); }; return b; }
  var box = mk('div', 'ex'), cur = null;
  function boxed() { cur = mk('div', 'ex-box'); box.appendChild(cur); }
  function row(title, sub) { var r = mk('div', 'ex-row'), l = mk('span', 'ex-lab', title); if (sub) { l.appendChild(mk('small', '', sub)); } r.appendChild(l); cur.appendChild(r); return r; }
  box.appendChild(mk('h2', '', V.title));
  box.appendChild(mk('div', 'ex-sub', V.when));
  if (V.big) { box.appendChild(mk('div', 'ex-big', V.big)); }
  if (V.note) { box.appendChild(mk('div', 'ex-sub', V.note)); }
  if (V.mix) {
    var mix = mk('div', 'ex-mix'), key = mk('div', 'ex-key');
    mix.setAttribute('role', 'img'); mix.setAttribute('aria-label', V.mix_label);
    V.mix.forEach(function (m) {
      if (!m.n) { return; }
      var i = mk('i'); i.style.background = COL[m.k]; i.style.flex = m.n + ' 0 0'; mix.appendChild(i);
      var d = mk('div'), sw = mk('i'), s = mk('span'); sw.style.background = COL[m.k];
      s.appendChild(mk('b', '', m.head + ' ')); s.appendChild(document.createTextNode(m.text));
      d.appendChild(sw); d.appendChild(s); key.appendChild(d);
    });
    box.appendChild(mix); box.appendChild(key);
    if (V.left) { box.appendChild(mk('div', 'ex-sub', V.left)).style.marginTop = '6px'; }
  }
  if (V.today) {
    var d = mk('div', 'ex-do'), s = mk('span'); s.appendChild(mk('b', '', V.today.head + ' ')); s.appendChild(document.createTextNode(V.today.text));
    d.appendChild(s);
    if (V.today.study) { d.appendChild(btn(V.today.study, 'aimstudy', 'ex-btn main')); }
    box.appendChild(d);
  }
  if (V.dial) {
    box.appendChild(mk('h3', '', V.dial.head));
    boxed();
    var dial = mk('input', 'ex-dial'), dv = mk('span', 'ex-n', V.dial.at + '%'), wrap = mk('span');
    dial.type = 'range'; dial.min = V.dial.min; dial.max = V.dial.max; dial.step = 1; dial.value = V.dial.at; dial.setAttribute('aria-label', V.dial.title);
    dial.oninput = function () { dv.textContent = dial.value + '%'; };
    dial.onchange = function () { send('aimset:target:' + dial.value); };
    wrap.style.cssText = 'display:inline-flex;align-items:center;gap:8px'; wrap.appendChild(dial); wrap.appendChild(dv);
    row(V.dial.title).appendChild(wrap);
    [V.every, V.ceiling].forEach(function (S) {
      var g = mk('span', 'ex-seg'); g.setAttribute('role', 'group'); g.setAttribute('aria-label', S.title);
      S.items.forEach(function (it) { var b = btn(it[1], 'aimset:' + S.key + ':' + it[0], it[0] === S.at ? 'on' : ''); b.setAttribute('aria-pressed', it[0] === S.at ? 'true' : 'false'); g.appendChild(b); });
      row(S.title, S.sub).appendChild(g);
    });
    var sw = btn('', 'aimset:eve:' + (V.eve.on ? 0 : 1), 'ex-sw' + (V.eve.on ? ' on' : ''));
    sw.setAttribute('role', 'switch'); sw.setAttribute('aria-checked', V.eve.on ? 'true' : 'false'); sw.setAttribute('aria-label', V.eve.title);
    row(V.eve.title, V.eve.sub).appendChild(sw);
  }
  box.appendChild(mk('h3', '', V.basket.head));
  boxed();
  V.basket.rows.forEach(function (r) {
    var end = mk('span'); end.style.cssText = 'display:inline-flex;align-items:center;gap:6px';
    if (r.n != null) { end.appendChild(mk('span', 'ex-n', r.n)); }
    if (r.cmd) { var x = btn(r.x || '×', r.cmd, r.x ? 'ex-btn' : 'ex-x'); x.title = r.tip; x.setAttribute('aria-label', r.tip); end.appendChild(x); }
    row(r.title, r.sub).appendChild(end);
  });
  var add = mk('div', 'ex-row'); add.style.justifyContent = 'flex-start';
  V.basket.add.forEach(function (a) { add.appendChild(btn(a[1], a[0])); });
  cur.appendChild(add);
  if (V.basket.hint) { box.appendChild(mk('div', 'ex-sub', V.basket.hint)).style.marginTop = '6px'; }
  var foot = mk('div', 'ex-foot'), done = mk('button', 'ex-btn main', V.done);
  done.type = 'button'; done.onclick = function () { pop.close(); };
  foot.appendChild(mk('span', 'ex-sub', V.foot)); foot.appendChild(done);
  box.appendChild(foot);
  back.appendChild(box);
  pop.show(box);
  done.focus();
})(__VIEW__);
"""


def window_view(v, basket_rows, when):
    """The window's view. v: line_view's; basket_rows: [{title, sub, n, cmd, tip, x}] (the glue's, counted)."""
    out = {"title": v.get("name") or t("Your exam"), "when": when, "done": t("Done"),
           "foot": t("Yours alone, unless you share what's on it."),
           "basket": {"head": t("What's on it"), "rows": basket_rows,
                      "add": [["aimadd:deck", t("Add a deck…")], ["aimadd:tag", t("Add a topic…")], ["aimadd:out", t("Leave a topic out…")]],
                      "hint": t("While reviewing, right-click a card: On my exam.")}}
    if not v.get("fsrs"):
        out["note"] = said(v)
        return out
    if v.get("empty"):
        out["note"] = said(v)
        return out
    m = v["mix"]
    out["big"] = t("On the day: about {p}% of {n} cards", p=v["now"], n=f'{v["n"]:,}')
    out["mix_label"] = t("The exam's cards by what happens to them before the day")
    out["mix"] = [
        {"k": "ontrack", "n": m["ontrack"], "head": t("{n} on track.", n=f'{m["ontrack"]:,}'), "text": t("At your target on the day with no help.")},
        {"k": "coming", "n": m["coming"], "head": t("{n} coming anyway.", n=f'{m["coming"]:,}'), "text": t("Due before the day: your reviews cover them.")},
        {"k": "forward", "n": m["forward"], "head": t("{n} to bring forward.", n=f'{m["forward"]:,}'), "text": t("Due after it, so they'd be at their lowest. One early review each.")},
        {"k": "overdue", "n": m["overdue"], "head": t("{n} overdue.", n=f'{m["overdue"]:,}'), "text": t("The cheapest to win back. They go first.")},
        {"k": "new", "n": m["new"], "head": t("{n} not started.", n=f'{m["new"]:,}'),
         "text": (t("Unknown till you start them: {n} a day for {d} days.", n=v["new_per_day"], d=v["new_days"]) if v.get("new_per_day")
                  else t("Too close to the day to count."))}]
    left = []
    if m.get("off"):
        left.append(t("{n} suspended or buried, counted out", n=f'{m["off"]:,}'))
    if m.get("none"):
        left.append(t("{n} with no memory yet", n=f'{m["none"]:,}'))
    if v.get("record"):
        r = v["record"][0]
        left.append(t("Last time it said {a}%; you got {b}%", a=r["said"], b=r["got"]))
    out["left"] = " · ".join(left)
    todo = parts(v)
    first = next((i for i, n in enumerate(v.get("per_day") or []) if n), None)
    if v.get("picked") and not v.get("ahead") and first:
        todo.append(t("{n} ahead, starting in {d} days", n=f'{v["picked"]:,}', d=first))
    if v.get("there") and not todo:
        out["today"] = {"head": t("On track."), "text": t("Nothing to bring forward."), "study": ""}
    else:
        text = ", ".join(todo) if todo else t("Nothing today.")
        if v.get("unplaced"):
            text += " " + t("{n} don't fit under your limit.", n=f'{v["unplaced"]:,}')
        out["today"] = {"head": t("Today's part, for {q}%:", q=v["reach"]), "text": text,
                        "study": t("Study {n} ahead", n=f'{v["ahead"]:,}') if v.get("ahead") else ""}
    out["dial"] = {"head": t("The target"), "title": t("Know on the day"), "at": v["target"], "min": TARGET_MIN, "max": TARGET_MAX}
    out["every"] = {"key": "every", "title": t("Counted"), "at": "1" if v["every"] else "0",
                    "sub": t("On average, with no card under {p}%; or every card at the target.", p=int(FLOOR * 100)),
                    "items": [["0", t("On average")], ["1", t("Every card")]]}
    out["ceiling"] = {"key": "ceiling", "title": t("At most a day"), "at": str(v["ceiling"]), "sub": t("Cards brought forward, after your reviews."),
                      "items": [[str(c), f"{c:,}" if c else t("No limit")] for c in CEILINGS]}
    out["eve"] = {"title": t("A light last day"), "on": v["eve"], "sub": t("Nothing brought forward the day before.")}
    return out


def window_js(view):
    return EXAM_JS.replace("__VIEW__", _json.dumps(view))

"""3.2, who knows this one: the cards I have down and the ones I'm stuck
on (in the decks I share), the chip in the reviewer's bottom bar, Ask,
and tips that stay on their card. Main-thread rules as in __init__.

Nothing here adds a request on a normal day. The cards I know go out with
the sync as changes (known.json keeps what the server has); the cards I'm
stuck on go with each sync, and the answer (which mutual friends have each
down, and their tips) comes back in the same request and is kept in the
session. Cards are note guids; never their text. "This helped" is one
request, on a click.

A card is known when it's a review card at 21 days or more with no Again in
the last 30 days. I'm stuck on one I've lapsed on twice or more, or pressed
Again on today. The chip shows only on the answer side of a stuck card, and
only when someone knows it or left a tip; on every other card, nothing.
Nothing is drawn inside the card.

3.9.0: the day's first sync also sends the
cards due today in the decks I share (DUE_MAX of them, the most overdue
first), and the same reply says who knows each. That answer is kept for the
day, beside the stuck cards', so a card I miss for the first time shows the
chip the next time it comes up, without waiting for a sync; it still shows
only once I'm stuck on it (stuck_now).
"""

import json

from aqt import mw
from aqt.utils import tooltip

from . import app
from .app import _bg, _state, client
from .backend.shapes import TRICKY_MAX, clean_note, clean_tricky
from .words import later as _later, t as _t, tn as _tn

KNOWN_IVL = 21
CLEAN_DAYS = 30
STUCK_LAPSES = 2
STUCK_MAX = 300
DUE_MAX = 1000  # 3.9.0: the cards due today the day's first sync asks about
LOG_FULL = 120
LOG_RECENT = 8
LOG_BACK_STEP = 366  # 3.7.1: the history import, a year a sync
LOG_BACK_MAX = 15 * 366  # and no further back than the server keeps


def _tree(col, dids):
    out = set()
    for did in dids or []:
        try:
            if col.decks.get(int(did), default=False):
                out.update(int(d) for d in col.decks.deck_and_child_ids(int(did)))
        except Exception:
            continue
    return out


def known_and_stuck(col, dids, day_cutoff, with_known=True):
    """(known guids, stuck guids) in these decks and their subdecks. Two
    queries, each reading the review log's recent range once (not once a
    card); `day_cutoff` is Anki's next rollover, in seconds. with_known
    False (a light sync, which doesn't send them) skips the first."""
    tree = _tree(col, dids)
    if not tree:
        return set(), []
    ids = ",".join(str(d) for d in sorted(tree))
    in_tree = f"(c.did IN ({ids}) OR c.odid IN ({ids}))"
    clean_since = (day_cutoff - CLEAN_DAYS * 86400) * 1000
    today = (day_cutoff - 86400) * 1000
    known = set(col.db.list(
        f"SELECT DISTINCT n.guid FROM cards c JOIN notes n ON n.id = c.nid WHERE {in_tree} "
        f"AND c.type = 2 AND c.queue != -1 AND c.ivl >= {KNOWN_IVL} "  # buried today is still known
        "AND c.id NOT IN (SELECT cid FROM revlog WHERE id >= ? AND ease = 1)",
        clean_since)) if with_known else set()
    rows = col.db.all(
        f"SELECT n.guid, MAX(c.lapses) FROM cards c JOIN notes n ON n.id = c.nid WHERE {in_tree} "
        f"AND (c.lapses >= {STUCK_LAPSES} OR c.id IN (SELECT cid FROM revlog WHERE id >= ? AND ease = 1)) "
        "GROUP BY n.guid ORDER BY MAX(c.lapses) DESC, n.guid LIMIT ?",
        today, STUCK_MAX)
    stuck = [str(g) for g, _l in rows]
    return {str(g) for g in known} - set(stuck), stuck



def due_today(col, dids, skip=()):
    """3.9.0: the guids of the cards due today in these decks and their
    subdecks (reviews due today or before, learning cards), the most
    overdue first, DUE_MAX at most, none of `skip` (the stuck ones, which
    go anyway). One query. A card in a filtered deck counts by its home
    deck's due day."""
    tree = _tree(col, dids)
    if not tree:
        return []
    ids = ",".join(str(d) for d in sorted(tree))
    today = int(col.sched.today)
    home = "CASE WHEN c.odid THEN c.odue ELSE c.due END"
    rows = col.db.all(
        f"SELECT n.guid, MIN(CASE WHEN c.queue = 1 THEN {today} ELSE {home} END) AS d FROM cards c JOIN notes n ON n.id = c.nid "
        f"WHERE (c.did IN ({ids}) OR c.odid IN ({ids})) AND (c.queue = 1 OR (c.queue IN (2, 3) AND {home} <= {today})) "
        "GROUP BY n.guid ORDER BY d, n.guid LIMIT ?", DUE_MAX + len(skip))
    skip = set(skip)
    return [str(g) for g, _d in rows if str(g) not in skip][:DUE_MAX]


def stuck_now(col, card, day_cutoff):
    """3.9.0: am I stuck on this card right now (what the stuck list means:
    lapsed twice or more, or Again on it today)? One indexed look at the
    review log."""
    try:
        if int(card.lapses or 0) >= STUCK_LAPSES:
            return True
        return bool(col.db.scalar("SELECT 1 FROM revlog WHERE cid = ? AND id >= ? AND ease = 1 LIMIT 1",
                                  int(card.id), (int(day_cutoff) - 86400) * 1000))
    except Exception:
        return False

def log_today(col):
    from .stats.queries import StatsQueries
    return StatsQueries(col).day_label(0)


def _days_since(day, today):
    """Whole days from `day` to `today` (labels); 0 when unknown."""
    import datetime
    try:
        return max(0, (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(str(day))).days)
    except (TypeError, ValueError):
        return 0


def log_days(col, days, skip=0):
    """{day: [minutes, reviews, new, retention|None]} for the studied days
    among the last `days` (the `skip` newest left out): my log, which only
    I read (on the site)."""
    from .stats.queries import StatsQueries
    q = StatsQueries(col)
    totals = q.daily_totals(days, skip)
    fresh = q.new_cards_by_day(days, skip)
    out = {}
    for label, (n, time_ms, correct, graded) in totals.items():
        if not n:
            continue
        out[label] = [min(1440, int(round(time_ms / 60000))), int(n), int(fresh.get(label, 0)),
                      round(correct / graded * 100, 1) if graded else None]
    return out


def for_sync(c, light=False):
    """What a sync carries for 3.2, as push()'s keyword arguments: the cards
    I'm stuck on (every sync), and on a full sync the cards I know and my
    log (the first time 120 days, then the last 8). 3.9.0: the day's first
    sync, light or full, the cards due today as well. Main thread."""
    cl = client()
    if not mw.col or not cl.signed_in:
        return None
    out = {}
    dids = c.get("shared_decks") or []
    if dids:
        known, stuck = known_and_stuck(mw.col, dids, int(mw.col.sched.day_cutoff), with_known=not light)
        out["stuck"] = stuck
        if not light:
            out["known"] = known
        day = log_today(mw.col)
        if cl.session.get("due_day") != day:
            # 3.9.0: once a day, the cards due today too (who knows them comes back with the stuck ones')
            out["due"] = due_today(mw.col, dids, skip=stuck)
            out["due_day"] = day
    if not light:
        days = LOG_RECENT if cl.session.get("log_full") == cl.user_id else LOG_FULL
        today = log_today(mw.col)
        if days == LOG_RECENT:
            # every day since the log last went up (two weeks on a phone
            # leave no hole), never more than the first window
            days = max(LOG_RECENT, min(LOG_FULL, _days_since(cl.session.get("log_sent_day"), today) + 1))
        cl.session["log_try_day"] = today
        log = log_days(mw.col, days)
        if log:
            out["log"] = log
        if days == LOG_FULL:
            out["log_window"] = "full"  # however few days it held
        back = history_part(mw.col, cl)
        if back:
            out["log_back"] = back
    return out


def history_part(col, cl):
    """3.7.1, the history import: once the first 120 days have gone, each
    full sync carries one more year of my log, oldest last, until it
    reaches my first review (or LOG_BACK_MAX days). Years with nothing in
    them are passed over here. Returns (days, skip after) or None when
    there's nothing left to bring in. Main thread."""
    if cl.session.get("log_full") != cl.user_id:
        return None
    st = cl.session.get("log_back") if isinstance(cl.session.get("log_back"), dict) else {}
    if st.get("uid") != cl.user_id:
        st = {"uid": cl.user_id, "skip": LOG_FULL}
    if st.get("done"):
        return None
    try:
        first = col.db.scalar("SELECT MIN(id) FROM revlog WHERE ease > 0")
    except Exception:
        return None
    from .stats.queries import StatsQueries
    oldest = 0 if not first else max(0, (StatsQueries(col)._cutoff_s() - int(first) // 1000) // 86400 + 1)
    skip = int(st.get("skip") or LOG_FULL)
    for _ in range(4):  # an empty year costs one query; a few at most per sync
        if skip >= min(oldest, LOG_BACK_MAX):
            cl.session["log_back"] = dict(st, skip=skip, done=True)
            cl._save_session()
            return None
        days = log_days(col, LOG_BACK_STEP, skip)
        skip += LOG_BACK_STEP
        if days:
            return days, skip
        cl.session["log_back"] = dict(st, skip=skip)
    cl._save_session()
    return None


# ---- the reviewer ----

def names_by_uid():
    return {e["user_id"]: (str(e.get("name") or "?"), str(e.get("emoji") or ""))
            for e in _state["entries"] or [] if not e.get("you")}


CHIP_PIP = 24  # 3.8.22: a crewmate's Pip on the review screen's chip, its slot the chip's line
PEEK_PIP = 76  # 3.9.0: who knows it, peeking up from the bottom of the card
PEEK_MAX = 3  # 3.9.0: up to three who know it, side by side


def pips_by_uid(c=None, only=None):
    """3.8.22: each
    crewmate's Pip for the review screen's chip, where their emoji was:
    {uid: {svg, a: [light, dark]}}, in their colour and look (a mutual
    friend's, which only the crew brings); {} with Pip off. Our own markup:
    a name is only its label, escaped. only (3.9.1): just these uids (the
    ones a card's chip could name, chip_people), not the whole crew."""
    if only is not None and not only:
        return {}
    if not (app.cfg() if c is None else c).get("sev", True):
        return {}
    import html
    from . import sev
    from .board import accent_pair
    return {e["user_id"]: {"svg": sev.slot(sev.svg("idle", rest=True, look=e.get("look"),
                                                   label=html.escape(_t("{name}’s Pip", name=str(e.get("name") or "?")), quote=True)), CHIP_PIP),
                           "a": list(accent_pair(e.get("accent")))}
            for e in _state["entries"] or []
            if not e.get("you") and e.get("user_id") and (only is None or e["user_id"] in only)}


def chip_people(info, local_tips, names, asks=()):
    """3.9.1 (the efficiency run): everyone chip_view could draw as a Pip for
    one card: who asked, who tipped, the first who know it (PEEK_MAX). The
    rest of the crew isn't drawn at every answer."""
    out = {a[0] for a in asks}
    out.update(t.get("from") for t in (info or {}).get("tips") or [] if isinstance(t, dict))
    out.update(t.get("from") for t in local_tips or [] if isinstance(t, dict))
    out.update([u for u in (info or {}).get("knows") or [] if u in names][:PEEK_MAX])
    out.discard(None)
    out.discard("")
    return out


ME = "me"  # a peek of my own (my hook, the way to add one): my Pip, from the left


def my_peek_pip():
    """3.9.12: my own Pip waving as it peeks in (my look, my colour), or None with Pip off."""
    c = app.cfg()
    if not c.get("sev", True):
        return None
    from . import sev
    from .board import accent_pair, my_look
    return {"svg": sev.slot(sev.svg("peek", look=my_look(c), label=_t("Your Pip")), PEEK_PIP), "a": list(accent_pair(c.get("accent"))),
            # 3.9.12: the same Pip holding a note out, for my own tip once it's opened
            "held": sev.slot(sev.svg("again", look=my_look(c), label=_t("Your Pip")), PEEK_PIP)}


def peek_pip(uid, pose="peek"):
    """3.9.0: a crewmate's Pip waving as it peeks in (sev.py's own markup,
    their look; a name only in its label, escaped), or None. pose (3.9.12): "again" is the same Pip
    holding a note out, a tip's once it's opened."""
    import html
    from . import sev
    e = next((e for e in _state["entries"] or [] if e.get("user_id") == uid and not e.get("you")), None)
    if e is None:
        return None
    return sev.slot(sev.svg(pose, look=e.get("look"), label=html.escape(_t("{name}’s Pip", name=str(e.get("name") or "?")), quote=True)), PEEK_PIP)

def tip_list(info, local_tips, names, hidden=None):
    """The tips on one card, each person once: [{from, name, text, helped}].
    The server's first (on a card I'm stuck on, from crewmates I can name),
    then the ones kept here as they arrived (2.10 tuples or 3.5.0 dicts).
    hidden (3.9.11): uid -> whether I hid their hook on this card."""
    out, seen = [], set()
    hidden = hidden or (lambda u: False)
    for t in (info or {}).get("tips") or []:
        u = t.get("from")
        if u in names and u not in seen and not hidden(u):
            seen.add(u)
            out.append({"from": u, "name": names[u][0], "text": str(t.get("text") or ""),
                        "helped": bool(t.get("helped"))})
    for t in local_tips or []:
        if isinstance(t, (tuple, list)):
            t = {"name": t[0], "note": t[1]}
        u = t.get("from") or ""
        if u and (u in seen or hidden(u)):
            continue
        seen.add(u)
        out.append({"from": u, "name": str(t.get("name") or "?"), "text": str(t.get("note") or ""),
                    "helped": bool(t.get("helped"))})
    return out


def chip_view(info, local_tips, names, asks=(), mine=False, pips=None, hidden=None):
    """What the chip says for one card, or None. info: the session's entry
    for the card; local_tips: the tips kept here for it (together.local_tips);
    asks: [(uid, index[, line])] crewmates asking about this card (on their
    week); mine: I've asked about it myself and no tip has come yet.
    3.5.0, K1: a tip shows its own words in the bar, with This helped.
    `short` is what the bar says when the words don't fit beside Edit.
    pips (3.8.22, pips_by_uid): who asked, or knows it, leads with their Pip
    in place of their emoji. 3.9.0: who knows
    it also has `peek`, what the corner says: one knower's Pip speaks for them ("I know this
    one", Ask Dre), more say who ("Dre, Mo and Jo know this", "... and 2
    more"), Ask; `uids`, whose Pips (on_answer draws them). With Pip off the
    same bubble without them."""
    pips = pips or {}

    def who_of(uid):
        name, emoji = names[uid]
        return name.split(" ")[0] if uid in pips else f"{emoji + ' ' if emoji else ''}{name.split(' ')[0]}"

    def with_pip(view, uid):
        if uid in pips:
            from .sev import CSS
            view.update(pip=pips[uid], sevcss=CSS)
        return view
    asks = [a for a in asks if a[0] in names]
    if asks:
        who = who_of(asks[0][0])
        q = str(asks[0][2]) if len(asks[0]) > 2 and asks[0][2] else ""
        me = len(asks[0]) > 3 and bool(asks[0][3])  # 3.11.0: sent to me alone
        view = {"kind": "asked", "text": f"{who}: \u201c{q}\u201d" if q else (_t("{who} asked you about this", who=who) if me else _t("{who} asked about this", who=who)),
                "short": _t("{who} asked you", who=who) if me else _t("{who} asked", who=who), "ask": False,
                "cmd": f"knowsreply:{asks[0][0]}:{int(asks[0][1])}", "act": _t("Tip")}
        if q:
            view["title"] = q
            view["fold"] = _t("{who} asked you about this card", who=who) if me else _t("{who} asked about this card", who=who)  # the line can give the answer away
        return with_pip(view, asks[0][0])
    knows = [u for u in (info or {}).get("knows") or [] if u in names]
    tips = tip_list(info, local_tips, names, hidden)
    if tips:
        first = tips[0]
        who = first["name"].split(" ")[0]
        # 3.9.11: on the card a tip is a hook (the same line, now left without being asked)
        view = {"kind": "tip", "text": f"\U0001F4A1 {who}: {first['text']}", "short": "\U0001F4A1 " + _t("{who}'s tip", who=who),
                "title": first["text"], "cmd": "knowstip"}
        if len(tips) > 1:
            view["more"] = len(tips) - 1
        if first["from"]:
            view["act"] = _t("\u2713 Helped") if first["helped"] else _t("This helped")
            view["actcmd"] = f"knowshelped:{first['from']}"
        # 3.9.0: the tipper's Pip peeks in with it, as who knows it
        # does (the same bubble without it, Pip off); its words folded till Show
        own = first["from"] in pips
        view["fold"] = ("" if own else "\U0001F4A1 ") + _t("{who} left a tip", who=who)
        view["peek"] = {"uids": [first["from"]] if own else [], "head": f"{who}: {first['text']}" if own else view["text"],
                        "act": view.get("act")}
        return with_pip(view, first["from"]) if own else view
    if knows:
        who = who_of(knows[0])
        more = len(knows) - 1
        view = {"kind": "knows", "text": _t("{who} and {n} more know this", who=who, n=more) if more > 0 else _t("{who} knows this", who=who),
                "short": who + (f" +{more}" if more > 0 else ""), "ask": True,
                "cmd": "knowsask", "act": _t("Asked") if mine else _t("Ask")}
        # one knower's Pip speaks for them; more, or no Pip, the words say who (Ask still reaches everyone with the card)
        speaks = knows[0] in pips and more <= 0
        firsts = [names[u][0].split(" ")[0] for u in knows[:PEEK_MAX]]
        rest = len(knows) - len(firsts)
        # who knows it, said whole (3.10.0): one, a few by name, or the first few and how many more
        said = (_t("{who} knows this", who=firsts[0]) if len(knows) == 1
                else _t("{who} know this", who=", ".join(firsts[:-1]) + _t(" and ") + firsts[-1]) if not rest
                else _t("{who} and {n} more know this", who=", ".join(firsts), n=rest))
        view["peek"] = {"uids": [u for u in knows[:PEEK_MAX] if u in pips],
                        "head": _t("I know this one") if speaks else said,
                        "act": _t("Asked") if mine else (_t("Ask {who}", who=who) if speaks else _t("Ask"))}
        return with_pip(view, knows[0])
    return None


def remark_view(plans, guid, ord_):
    """3.8.1: what the chip says for an author's note on this card (guid and
    card number), in a plan I follow, or None. It rides the plan: no request.
    Drawn as text (textContent), never as markup; no click of its own."""
    from .plans import card_remarks
    got = card_remarks(plans, guid, ord_)
    if not got:
        return None
    name, text = got[0]
    return {"kind": "remark", "text": f"\U0001F4CC {name}: {text}", "short": f"\U0001F4CC {name}", "title": text,
            "fold": "\U0001F4CC " + _t("A note from {name}", name=name)}  # 3.9.0: folded till Show, as a tip is


# 3.8.22: who asked, or knows it, as their Pip (pips_by_uid): sev.py's own
# drawing, a name only in its label (escaped there), so it goes in as
# markup; its motion sheet comes along once
_PIP_JS = """function pip(into, D, night, css) {
    if (!D.pip || !D.pip.svg) { return; }
    if (D.sevcss && !document.getElementById('dc-sev-css-k')) {
      var st = document.createElement('style'); st.id = 'dc-sev-css-k'; st.textContent = D.sevcss;
      (document.head || document.body).appendChild(st);
    }
    var p = document.createElement('span'); p.innerHTML = D.pip.svg;
    p.style.cssText = 'display:inline-flex;flex:none;line-height:0;' + css + '--sv-a:' + D.pip.a[night ? 1 : 0] + ';' +
      (night ? '--sv-line:#3d403b;' : '');
    into.appendChild(p);
  }"""

_CHIP_JS = """(function () {
  var old = document.getElementById('dc-knows'); if (old) { old.remove(); }
  var D = __DATA__; if (!D) { return; }
  function W(s) { return (D.words && D.words[s]) || s; }  // 3.10.0: the script's own few words, in the language in use (chip_words)
  var night = /night/i.test(document.body.className) || document.documentElement.classList.contains('night-mode');
  if (Array.isArray(D.accent)) { D.accent = D.accent[night ? 1 : 0]; }
  var edit = document.querySelector('button[onclick*="edit"]');
  var cell = edit ? edit.parentNode : document.body;
  var s = document.createElement('span'); s.id = 'dc-knows';
  s.style.cssText = 'display:inline-flex;align-items:center;gap:6px;margin-left:10px;padding:' + (D.pip ? '3px 10px 3px 6px' : '2px 10px') +
    ';border-radius:99px;border:1px solid ' + D.accent + ';font:11.5px -apple-system,Segoe UI,sans-serif;white-space:nowrap;vertical-align:middle;cursor:pointer;';
  pip(s, D, night, 'margin:8px 2px 0 1px;');  // 3.8.22: who it is, as their Pip
  var t = document.createElement('span'); t.id = 'dc-knows-t'; s.appendChild(t);
  if (D.kind === 'tip') { t.setAttribute('data-tip', '1'); }
  t.style.cssText = 'display:inline-block;max-width:24vw;overflow:hidden;text-overflow:ellipsis;vertical-align:bottom;';
  // 3.9.0: folded as on the card, its words on a click
  var folded = !!(D.fold && !D.open);
  function said() {
    while (t.nextSibling) { s.removeChild(t.nextSibling); }
    t.textContent = folded ? D.fold : D.text;
    t.setAttribute('data-full', t.textContent); t.setAttribute('data-short', folded ? D.fold : (D.short || D.text));
    if (folded) { s.removeAttribute('title'); } else { s.title = D.title || D.text; }
    if (D.more && !folded) { var m = document.createElement('span'); m.textContent = W('+{n} more').replace('{n}', D.more); m.style.opacity = '0.7'; s.appendChild(m); }
    var act = folded ? 'Show' : D.act;
    if (act) {
      var a = document.createElement('b'); a.textContent = folded ? W(act) : act; a.style.cssText = 'flex:none;color:' + D.accent; s.appendChild(a);
      if (D.actcmd && !folded) { a.onclick = function (e) { e.stopPropagation(); try { pycmd('duecrew:' + D.actcmd); } catch (x) {} }; }
    }
    s.style.cursor = folded || D.cmd ? 'pointer' : 'default';
  }
  s.onclick = function () {
    if (folded) {
      folded = false; said(); if (window.dcBarBalance) { window.dcBarBalance(); }
      if (t.animate && !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches)) {
        [].forEach.call(s.children, function (x) { if (x.tagName !== 'svg' && !x.querySelector('svg')) { x.animate([{opacity: 0}, {opacity: getComputedStyle(x).opacity}], {duration: 220, easing: 'ease-out'}); } });
      }
      return;
    }
    if (D.cmd) { try { pycmd('duecrew:' + D.cmd); } catch (e) {} }
  };
  said();
  cell.appendChild(s);
  __PIP__
})();"""


# 3.10.0: the words the chip's own scripts say (the view's are said in Python, as it's made)
CHIP_WORDS = (_later("Show"), _later("Not now"), _later("Tip"), _later("+{n} more"), _later("Read it all"))


def chip_words():
    """The scripts' own words in the language in use, {English: theirs}; {} when it's English (the scripts
    say their own), so the English page is as it was."""
    said = {k: _t(k) for k in CHIP_WORDS}
    return {k: v for k, v in said.items() if v != k}


def chip_js(data):
    from .room_model import BAR_BALANCE
    if data is None:
        return CHIP_OFF
    return _CHIP_JS.replace("__PIP__", _PIP_JS).replace("__DATA__", json.dumps(data)) + BAR_BALANCE


# 3.9.1 (the efficiency run): taking the chip down is what its own script
# does with no data, alone (the bar's balance is already on that page:
# rooms.refresh_widgets puts it there), and the card's the same
CHIP_OFF = ("(function () { var o = document.getElementById('dc-knows');"
            " if (o) { o.remove(); if (window.dcBarBalance) { window.dcBarBalance(); } } })();")
FLOAT_OFF = ("(function () { var o = document.getElementById('dc-knows-card'), p = document.getElementById('dc-knows-pad');"
             " if (window.dcKnowsOff) { window.dcKnowsOff(true); window.dcKnowsOff = null; } else if (o) { o.remove(); }"
             " if (p) { p.remove(); } })();")


# The chip as a small card above the bar, bottom right of the review
# screen (mock "Ask chip", B). It shows only while the card's own text and
# pictures leave that corner free (looked at again as pictures load, and on
# scroll and resize); otherwise, or the moment it isn't, the chip goes back
# beside Edit (`knowsbar`). Its clicks come from the review screen, where a
# card's script runs too, so they're keyed (room_model.CARD_PAGE_CMDS) and
# This helped from here asks first.
_FLOAT_JS = """(function () {
  var D = __DATA__;
  var still = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  var old = document.getElementById('dc-knows-card'), oldPad = document.getElementById('dc-knows-pad');
  if (window.dcKnowsOff) { window.dcKnowsOff(!D); window.dcKnowsOff = null; } else if (old) { old.remove(); }
  if (oldPad) { oldPad.remove(); }
  if (!D) { return false; }
  var KEY = __KEY__, gone = false;
  function W(s) { return (D.words && D.words[s]) || s; }  // 3.10.0: the script's own few words, in the language in use (chip_words)
  function send(cmd) { try { pycmd('duecrew:' + cmd + '|' + KEY); } catch (e) {} }
  var night = /night/i.test(document.body.className) || document.documentElement.classList.contains('night-mode');
  var acc = night ? D.accent[1] : D.accent[0];
  var c = night ? {bg: '#2c2c2c', ink: '#e8e8e8', mut: '#9c9c9c', line: '#3d403b'} : {bg: '#ffffff', ink: '#222222', mut: '#777777', line: '#e2e2da'};
  function el(tag, css, text) { var e = document.createElement(tag); e.style.cssText = css; if (text != null) { e.textContent = text; } return e; }
  // 3.9.0: who knows it, their Pips peeking up from the bottom,
  // side by side (three at most), no light bulb drawn; with Pip off the same bubble in the same place, without them
  var peek = D.peek || null, withPip = !!(peek && peek.pips && peek.pips.length);
  var font = 'font:12.5px/1.35 -apple-system,Segoe UI,sans-serif;text-align:left;';
  var card = 'border:1px solid ' + c.line + ';background:' + c.bg + ';color:' + c.ink + ';box-shadow:var(--dc-quiet-shadow, 0 6px 18px rgba(0,0,0,.22));';
  // 3.9.12 (the maintainer: "add a tip come up with your pip on the bottom left like how the friends who know it pop up
  // on the right"): what's mine (my tip, the way to add one) peeks in from the left with my own Pip
  var left = !!(peek && peek.side === 'left');
  var box = peek ? el('div', 'position:fixed;' + (left ? 'left' : 'right') + ':16px;bottom:' + (withPip ? '0' : 'calc(14px + var(--dc-quiet-lift, 0px))') + ';display:flex;' +
      (left ? 'flex-direction:row-reverse;' : '') + 'align-items:flex-end;gap:8px;z-index:60;' + font)
    : el('div', 'position:fixed;right:12px;bottom:calc(12px + var(--dc-quiet-lift, 0px));max-width:260px;box-sizing:border-box;display:grid;gap:6px;padding:9px 12px;' +
      'border-radius:12px;' + card + font + 'z-index:60;');
  box.id = 'dc-knows-card';
  // 3.9.0: a tip's, an ask's or a plan note's words wait for Show, so
  // nothing gives away what a one-by-one card still hides; who knows it never folds (it names people)
  var folded = !!(D.fold && !D.open);
  var words = el('div', 'font-weight:600;display:-webkit-box;-webkit-line-clamp:6;-webkit-box-orient:vertical;overflow:hidden;', '');
  var head = words;
  words.onclick = function () { if (folded) { open(); } else if (D.cmd) { send(D.cmd); } };
  if (D.pip && !peek) {  // 3.8.22: who it is, as their Pip, before the words
    var hr = el('div', 'display:flex;gap:6px;align-items:center;');
    pip(hr, D, night, 'margin:-4px 0 -2px -2px;');
    hr.appendChild(words); head = hr;
  }
  var acts = el('div', 'display:flex;gap:12px;align-items:baseline;flex-wrap:wrap;');
  function link(text, color, bold, fn) {
    var a = el('span', 'cursor:pointer;color:' + color + ';' + (bold ? 'font-weight:700;' : ''), W(text));
    a.onclick = function (e) { e.stopPropagation(); fn(); }; acts.appendChild(a); return a;
  }
  function said() {
    words.textContent = folded ? D.fold : (peek ? peek.head : D.text);
    if (D.title && !folded) { words.title = D.title; } else { words.removeAttribute('title'); }  // no words on a hover either
    words.style.cursor = folded || D.cmd ? 'pointer' : 'default';
    acts.textContent = '';
    if (folded) { link('Show', acc, true, open); } else {
      if (D.act) { link(peek ? peek.act : D.act, acc, true, function () { send(D.actcmd || D.cmd); }); }
      if (D.more) { link(W('+{n} more').replace('{n}', D.more), c.mut, false, function () { send('knowstip'); }); }
    }
    link('Not now', c.mut, false, function () { off(true); });
    // 3.11.3: a tip may be a paragraph: past six lines the note says so, and the rest is a click away (the tips' pane)
    if (!folded && D.cmd === 'knowstip') {
      setTimeout(function () {
        if (gone || folded || words.scrollHeight <= words.clientHeight + 2 || acts.querySelector('[data-all]')) { return; }
        var last = acts.lastChild, all = link(W('Read it all'), acc, true, function () { send('knowstip'); });
        all.setAttribute('data-all', '1');
        acts.insertBefore(all, last);  // before Not now
      }, 0);
    }
  }
  function open() {  // Show: the words, and what to do with them; the room under the card grows to match
    var grow = bub || box, b0 = !still && grow.animate ? grow.getBoundingClientRect() : null;
    folded = false; said();
    if (b0) {
      // it grows into its words, which fade in once there's room for them: never the open words in the folded size
      var b1 = grow.getBoundingClientRect(), was = [grow.style.boxSizing, grow.style.overflow];
      grow.style.boxSizing = 'border-box'; grow.style.overflow = 'hidden';
      var g = grow.animate([{width: b0.width + 'px', height: b0.height + 'px'}, {width: b1.width + 'px', height: b1.height + 'px'}], {duration: 240, easing: 'ease-out'});
      g.onfinish = g.oncancel = function () { grow.style.boxSizing = was[0]; grow.style.overflow = was[1]; };
      [head, acts].forEach(function (x) { x.animate([{opacity: 0}, {opacity: 0, offset: 0.4}, {opacity: getComputedStyle(x).opacity}], {duration: 320}); });
    }
    if (fig && note && peek.pips[0].held) {  // the note's in their hand now (a note has one Pip: its writer's)
      fig.textContent = '';
      pip(fig, {pip: {svg: peek.pips[0].held, a: peek.pips[0].a}, sevcss: D.sevcss}, night, '');
    }
    if (pad) { pad.style.height = (box.offsetHeight + 12) + 'px'; } else { check(); }
    if (typeof seat === 'function') { seat(); }
  }
  // 3.9.12: a tip someone left is a note, a crewmate's or my own ("same for when you leave a tip for yourself")
  var note = !!peek && (D.kind === 'tip' || D.kind === 'hook');
  said();
  var fig = null, bub = null, lifted = null;
  if (peek) {
    // 3.9.0: a tip's bubble wears its tipper's colour
    // round its edge, their Pip's (mine with Pip off); who knows it keeps the plain line
    // 3.9.12: a crewmate's tip is a note, not a
    // speech bubble: a wash of their colour, a folded corner, a small Tip over its words; their Pip waves while it's
    // folded and holds the note out once it's opened (open(), above)
    var tint = note ? (withPip ? peek.pips[0].a[night ? 1 : 0] : acc) : '';
    // the corner is folded over, so it's cut off the note (the maintainer: "we shouldn't see the white rounded rectangle behind it
    // because it is folded"): the note is clipped to its shape and its shadow is its holder's, which follows the cut
    var edge = note ? 'position:relative;border:1px solid ' + tint + ';background:color-mix(in srgb, ' + tint + ' 13%, ' + c.bg + ');box-shadow:none;' +
      'clip-path:polygon(0 0, calc(100% - 14px) 0, 100% 14px, 100% 100%, 0 100%);' : '';
    var liftBy = 'max(26px, var(--dc-quiet-lift, 0px))';
    var lift = 'margin-bottom:' + (withPip ? liftBy : '0') + ';';
    bub = el('div', (note ? '' : lift) + 'max-width:220px;display:grid;gap:4px;padding:8px 11px;' +
      'border-radius:' + (note ? '4px' : withPip ? (left ? '12px 12px 12px 4px' : '12px 12px 4px 12px') : '12px') + ';transform-origin:' + (left ? '0' : '100%') + ' 100%;' + card + edge);
    if (note) {
      bub.setAttribute('data-note', '1');
      bub.appendChild(el('span', 'position:absolute;top:-1px;right:-1px;width:14px;height:14px;' +
        'background:linear-gradient(225deg, transparent 50%, ' + tint + ' 50%);', ''));
      bub.appendChild(el('span', 'justify-self:start;font-size:10px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:' + tint + ';', 'Tip'));
      bub.lastChild.textContent = W('Tip');
    }
    bub.appendChild(head); bub.appendChild(acts);
    if (note) {
      var hold = el('div', lift + 'rotate:-1.5deg;filter:drop-shadow(0 4px 9px rgba(0,0,0,.22));', '');
      hold.appendChild(bub); box.appendChild(hold); lifted = hold;
    } else { box.appendChild(bub); lifted = bub; }
  }
  if (withPip) {
    fig = el('span', 'position:relative;display:inline-flex;align-items:flex-end;gap:2px;line-height:0;');
    fig.setAttribute('data-fig', '1');
    for (var i = peek.pips.length - 1; i >= 0; i--) {  // the first who knows it nearest the corner
      var drawn = note && D.open && peek.pips[i].held ? {svg: peek.pips[i].held, a: peek.pips[i].a} : peek.pips[i];
      pip(fig, {pip: drawn, sevcss: D.sevcss}, night, '--sv-b:' + (+peek.pips[i].b || 4.6) + 's;--sv-d:' + (+peek.pips[i].d || 0) + 's;');
      if (peek.pips[i].u && fig.lastElementChild) {  // 3.11.1: a knower's Pip is the way to ask them
        (function (who, f) {
          f.style.cursor = 'pointer'; f.setAttribute('role', 'button'); f.tabIndex = 0;
          f.onclick = function (e) { e.stopPropagation(); send('knowsask:' + who); };
        })(String(peek.pips[i].u).replace(/[^0-9A-Za-z_-]/g, ''), fig.lastElementChild);
      }
    }
    box.appendChild(fig);
  } else if (!peek) {
    box.appendChild(head); box.appendChild(acts);
  }
  __PIP__
  document.body.appendChild(box);
  // 3.11.3, Quiet review: the answers float over the middle of the page's foot, a corner each side left free
  // (--dc-quiet-corner). A bubble that fits its corner stays by its Pip, as on any card; one that would
  // reach under the answers stands above them (liftBy)
  function seat() {
    if (!lifted || !withPip) { return; }
    var c = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--dc-quiet-corner')) || 0;
    if (!c) { return; }
    var b = box.getBoundingClientRect(), l = b.left + lifted.offsetLeft, r = l + lifted.offsetWidth;
    lifted.style.marginBottom = (left ? r + 8 <= c : l - 8 >= innerWidth - c) ? '26px' : liftBy;
  }
  seat();
  if (peek && !still && !D.open && bub.animate) {  // up they pop, then the bubble; nothing with Reduce motion (nor drawn again, opened)
    if (fig) { fig.animate([{transform: 'translateY(105%)'}, {transform: 'none'}], {duration: 700, easing: 'cubic-bezier(.2,.9,.3,1.25)'}); }
    bub.animate([{opacity: 0, transform: 'scale(.85)'}, {opacity: 1, transform: 'none'}], {duration: 350, delay: fig ? 550 : 0, easing: 'ease-out', fill: 'backwards'});
  }
  function hit(r, b) { return r.width > 0 && r.height > 0 && r.left < b.right + 8 && r.right > b.left - 8 && r.top < b.bottom + 8 && r.bottom > b.top - 8; }
  function free() {
    var b = box.getBoundingClientRect(), qa = document.getElementById('qa') || document.body;
    var w = document.createTreeWalker(qa, NodeFilter.SHOW_TEXT), n, g = document.createRange();
    while ((n = w.nextNode())) {
      if (!/\\S/.test(n.nodeValue) || box.contains(n)) { continue; }
      g.selectNodeContents(n);
      var rs = g.getClientRects();
      for (var i = 0; i < rs.length; i++) { if (hit(rs[i], b)) { return false; } }
    }
    var m = qa.querySelectorAll('img,table,canvas,svg,video,iframe,input,textarea,select,button');
    for (var j = 0; j < m.length; j++) { if (!box.contains(m[j]) && hit(m[j].getBoundingClientRect(), b)) { return false; } }
    return true;
  }
  var pad = null, ro = null, later = null;
  function off(duck) {
    if (gone) { return; }
    gone = true;
    if (pad) { pad.remove(); }
    window.removeEventListener('scroll', check, true); window.removeEventListener('resize', check);
    document.removeEventListener('load', check, true);
    if (ro) { ro.disconnect(); }
    clearTimeout(later);
    if (window.dcKnowsOff === off) { window.dcKnowsOff = null; }
    box.removeAttribute('id');
    if (duck && bub && !still && bub.animate) {  // it ducks back down (or the bubble fades): the next card, or Not now
      box.style.pointerEvents = 'none';
      var fade = bub.animate([{opacity: 1}, {opacity: 0}], {duration: fig ? 150 : 200, fill: 'forwards'});
      if (fig) { fig.animate([{transform: 'none'}, {transform: 'translateY(105%)'}], {duration: 260, easing: 'ease-in', fill: 'forwards'}).onfinish = function () { box.remove(); }; }
      else { fade.onfinish = function () { box.remove(); }; }
    } else { box.remove(); }
  }
  function check() { if (!gone && !free()) { off(); send(D.fold && !folded ? 'knowsbar:open' : 'knowsbar'); } }
  window.dcKnowsOff = off;
  if (peek) {
    // 3.9.0: the peek always shows, as in
    // the mock, never the bar's chip; room under the card so its last lines scroll clear of it
    pad = el('div', 'height:' + (box.offsetHeight + 12) + 'px;');
    pad.id = 'dc-knows-pad';
    document.body.appendChild(pad);
    return true;
  }
  window.addEventListener('scroll', check, true); window.addEventListener('resize', check);
  document.addEventListener('load', check, true);  // a picture that loads late
  // Anki puts the answer in a moment later (pictures preloaded, MathJax
  // typeset): look again when the card's area changes size, and once more
  var qa = document.getElementById('qa');
  later = setTimeout(check, 600);
  if (qa && window.ResizeObserver) { ro = new ResizeObserver(check); ro.observe(qa); }
  if (!free()) { off(); return false; }
  return true;
})();"""


def float_js(data):
    from .room_model import CMD_KEY
    if data is None:
        return FLOAT_OFF
    return (_FLOAT_JS.replace("__PIP__", _PIP_JS).replace("__KEY__", json.dumps(CMD_KEY))
            .replace("__DATA__", json.dumps(data)))


_LAST = {"n": 0, "view": None}
# 3.9.1: whether a chip may be up on the bar or the card's page (only then is
# one taken down), and on which page each last got Pip's motion sheet
# (app.pages: it stays on a page, so it goes once a page)
_UP = {"bar": False, "page": False}
_SHEET = {}


def _put(web, where, view, cb=None):
    """Draw (or, view None, take down) the chip on the bar or the card above
    it; nothing when there's none to take down."""
    if web is None or (view is None and not _UP[where]):
        if cb is not None:
            cb(False)
        return
    if view:  # 3.10.0: its scripts' own words, when the language in use isn't English
        said = chip_words()
        if said:
            view = dict(view, words=said)
    if view:  # 3.9.12: the chip's shape, checked as it crosses to the page; a slip is counted and drawn anyway
        from . import views
        if views.chip_wrong(view):
            from . import errs
            errs.count("view:chip")
    if view and "sevcss" in view:
        page = app.page_of(web)  # 3.9.8: this view's own page
        if _SHEET.get(where) == page:
            view = {k: v for k, v in view.items() if k != "sevcss"}
        else:
            _SHEET[where] = page
    js = (chip_js if where == "bar" else float_js)(view)
    _UP[where] = view is not None
    if cb is None:
        web.eval(js)
    else:
        web.evalWithCallback(js, cb)


def _review_web():
    rv = getattr(mw, "reviewer", None)
    return getattr(rv, "web", None) if mw.state == "review" else None


def _show(view):
    """The card above the bar when the corner's free, else the bar chip."""
    _LAST["n"] += 1
    n, _LAST["view"] = _LAST["n"], view
    bar, page = _bottom(), _review_web()

    def to_bar(shown):
        if n != _LAST["n"] or bar is None:
            return  # a newer card is up
        try:
            _put(bar, "bar", None if shown else view)
        except Exception:
            pass
    if view and page is not None and not view.get("bar"):  # (3.9.11: a quiet offer stays beside Edit)
        try:
            _put(page, "page", view, to_bar)
            return
        except Exception:
            pass
    if not view and page is not None:
        try:
            _put(page, "page", None)  # nothing to show now: the card above the bar goes too
        except Exception:
            pass
    to_bar(False)


def to_bar(opened=False):
    """knowsbar: the corner stopped being free (a picture loaded, a scroll);
    opened (3.9.0): its words were shown there, so the bar's are too."""
    bar = _bottom()
    if bar is not None and _LAST["view"]:
        try:
            _put(bar, "bar", dict(_LAST["view"], open=True) if opened else _LAST["view"])
        except Exception:
            pass


def _bottom():
    rv = getattr(mw, "reviewer", None)
    return getattr(getattr(rv, "bottom", None), "web", None) if mw.state == "review" else None


def _accent():
    """[light, dark]: the bar chip wears the first, the card picks by night mode."""
    try:
        from .rooms import _accent_pair
        return list(_accent_pair())
    except Exception:
        return ["#2e7d32", "#7cc47f"]


def card_info(card):
    """What my crew has on this card (who knows it, their tips), or None: the stuck cards' answer from the
    last sync, or, for one missed today for the first time, the morning's answer for the cards due today
    (3.9.0). One reading for the chip and the ask (3.11.3: the ask read the first alone, and listed nobody
    under Knows this card on a card whose Pips had just said who does)."""
    sess = client().session
    guid = card.note().guid
    info = (sess.get("cards") or {}).get(guid)
    if info is None and guid in (sess.get("cards_due") or {}) and sess.get("due_day") == log_today(mw.col) \
            and stuck_now(mw.col, card, mw.col.sched.day_cutoff):
        info = sess["cards_due"][guid]
    return info


def on_answer(card, opened=False):
    """reviewer_did_show_answer: the chip, when this card is one I'm stuck on
    and someone knows it or left a tip. 3.9.0: the stuck cards' answer from
    the last sync, or, for a card I'm stuck on since, the morning's answer
    for the cards due today. opened: drawn again after This helped, whose
    words were already shown (a folded one opens)."""
    web = _bottom()
    if web is None or not client().signed_in:
        return
    try:
        guid = card.note().guid
        from .together import local_tips
        asks = [(e["user_id"], i, t.get("q") or "", bool(t.get("mine"))) for e in _state["entries"] or [] if not e.get("you")
                for i, t in enumerate(e.get("tricky") or []) if t.get("guid") == guid and (t.get("q") or t.get("mine"))]
        asks.sort(key=lambda a: not a[3])  # 3.11.0: one sent to me first
        from .together import _today
        mine = any(f["guid"] == guid for f in clean_tricky(client().session.get("tricky"), _today()))
        info = card_info(card)
        names, tips = names_by_uid(), local_tips(guid)
        pips = pips_by_uid(only=chip_people(info, tips, names, asks))
        from . import hooks as _hooks
        view = chip_view(info, tips, names, asks, mine, pips, hidden=lambda u: _hooks.hidden(guid, u))
        if view and view.get("kind") == "knows" and not app.cfg().get("knows_show", True):
            view = None  # 3.10.1: who knows it is off in Settings (a tip or a question someone left still shows)
        if view is None or view.get("kind") == "knows":
            view = remark_view(client().session.get("plans"), guid, card.ord) or view  # 3.8.1
        view = _with_hook(view, card, guid)  # 3.9.11: my own hook, or the way to add one
        if view and view.get("peek"):
            _peek_pips(view, pips)
    except Exception:
        view = None
    if view:
        view["accent"] = _accent()
        if opened:
            view["open"] = True
    _show(view)


_USUAL = {}  # {"day": the Anki day, "ms": my usual answer}: asked of the revlog once a day


def _usual(col, day):
    """The average of my last 200 answers, in ms (None: not known)."""
    if _USUAL.get("day") != day:
        try:
            ms = col.db.scalar("SELECT avg(time) FROM (SELECT time FROM revlog WHERE time > 0 ORDER BY id DESC LIMIT 200)")
        except Exception:
            ms = None
        _USUAL.update(day=day, ms=ms)
    return _USUAL.get("ms")


def _taken(card):
    """How long the card up now has been up, in ms (0: this Anki doesn't say)."""
    took = getattr(card, "time_taken", None)
    try:
        return int(took()) if callable(took) else 0
    except Exception:
        return 0


def _leech(col, card):
    """(the deck's leech threshold, whether the note wears Anki's leech tag); (0, False) when it can't be read."""
    try:
        conf = col.decks.config_dict_for_deck_id(getattr(card, "odid", 0) or card.did)
        fails = int((conf.get("lapse") or {}).get("leechFails") or 0)
    except Exception:
        fails = 0
    try:
        tagged = bool(card.note().has_tag("leech"))
    except Exception:
        tagged = False
    return fails, tagged


def _with_hook(view, card, guid):
    """3.9.11, hooks (hooks.py): my own hook when I'm stuck on the card,
    folded till Show, in the place of nothing, of who knows it or of a
    plan's note (an ask or a crewmate's hook keeps the chip); with none, the
    quiet way to add one, or once a card "What made it click?" when one I
    kept missing has stuck. Never in the chip's way."""
    try:
        from . import hooks
        if not hooks.over(view):
            return view
        col = mw.col
        if col is None:
            return view
        hook = hooks.get(guid)
        stuck = stuck_now(col, card, col.sched.day_cutoff)
        # a card that has stuck (its last answers right) still has its lapses, so it's "stuck" by the list's rule:
        # looked at apart, to ask what made it click, and so a hook isn't read to me on a card I have down again
        has_turned = hooks.turned(card.lapses, col.db.list(
            "SELECT ease FROM revlog WHERE cid = ? ORDER BY id DESC LIMIT ?", int(card.id), hooks.TURNED_RIGHT))
        stuck = stuck and not has_turned
        has_turned = has_turned and not hook
        day = log_today(col)
        # 3.9.12: any card I pressed Again or Hard on today or yesterday,
        # learning ones too (it was two lapses as a review card first, which a card still being learned never
        # has); one that took well over my usual; a leech, or nearly one
        offer = not hook and (bool(col.db.scalar(
            "SELECT 1 FROM revlog WHERE cid = ? AND id >= ? AND ease IN (1, 2) LIMIT 1", int(card.id), (int(col.sched.day_cutoff) - 86400) * 1000))
            or hooks.slow(_taken(card), _usual(col, day)) or hooks.near_leech(card.lapses, *_leech(col, card)))
        offers = bool(app.cfg().get("tip_offer", True))  # 3.10.1: off in Settings, nothing asks; my own tip still shows
        got, asked = hooks.view(hook, stuck, offer and offers, has_turned, offers and has_turned and hooks.may_ask(guid, day))
        if asked:
            hooks.note_asked(guid, day)
        if got is None or (view is not None and got.get("kind") != "hook"):
            return view  # who knows it (or a plan's note) gives way to my hook alone, never to an offer
        # 3.9.12: mine peeks in from the bottom left with my own Pip, as who knows it does from the right
        got = dict(got)
        got.pop("bar", None)
        got["peek"] = {"uids": [ME], "head": got["text"], "act": got.get("act") or _t("Add a tip"), "side": "left"}
        got.setdefault("act", _t("Add a tip"))
        return got
    except Exception:
        from .errs import oops
        oops()
        return view


def hook_edit(card=None):
    """Add or change my hook on the card up now (the chip, the tips' pane, or the reviewer's More menu): a
    few lines, and whether my crew reads it; Take it off removes it. Kept here; shared, it goes to the
    server (flush_hooks). 3.11.3: asked in a pane inside Anki's window, so what it says comes back later."""
    card = card or _card()
    if card is None:
        return
    from . import hooks
    guid = card.note().guid
    have = hooks.get(guid)

    def then(words, shared):
        now = hooks.put(guid, words, log_today(mw.col), share=shared and client().signed_in, most=client().tip_max())
        tooltip((_t("Tip saved, for you and your crew.") if hooks.shared(guid) else _t("Tip saved.")) if now
                else (_t("Tip removed.") if have else _t("Nothing saved.")))
        flush_hooks()
        if _card() is card and getattr(mw.reviewer, "state", "") == "answer":
            on_answer(card, opened=True)

    _hook_pane(have, hooks.shared(guid), client().signed_in, then)


def _pane_at():
    """Where a pane opens: the chip's side of the top bar, or where I left the last one (this computer's)."""
    c = app.cfg()
    return {"side": "left" if c.get("room_chip_side", "right") == "left" else "right", "pos": c.get("ask_pos"), "moved": _ask_moved}


def _hook_pane(words, shared, signed_in, then):
    """The tip's pane (ui/panes.py): then(words, shared) on Save, then("", shared) on Take it off."""
    from .ui import panes
    panes.swap(panes.TipPane(mw, words, shared, signed_in, then, most=client().tip_max(), **_pane_at()))


def flush_hooks():
    """What my hooks still owe the server goes now (a hook just saved, or
    one a refresh finds waiting because an earlier send didn't get out): a
    PUT each, a few at most, in the background. Twice is once."""
    from . import hooks
    cl = client()
    if not cl.signed_in:
        return
    todo = hooks.waiting()
    if not todo:
        return
    gen = app.generation

    def send():
        return [(g, w, cl.put_hook(g, w)) for g, w in todo]

    def done(ok):
        if gen != app.generation:
            return
        for g, w, got in ok or []:
            if got is True:
                hooks.sent(g, w)
            elif got is None:
                hooks.refused(g, w)  # the server won't have it: it stays mine here, and isn't sent at every refresh

    _bg(send, done)


def hide_hook(guid, uid):
    """A crewmate's hook on the card up now, hidden here for good; the chip is drawn again without it."""
    from . import hooks
    hooks.hide(guid, uid)
    card = _card()
    if card is not None and card.note().guid == guid:
        on_answer(card)


def hook_thanks(thanks):
    """A refresh says who hooks of mine helped (each once): said in a
    tooltip, and kept in the scrapbook. The card is named by the deck part
    it's in here, never by its words. Main thread."""
    if not thanks:
        return
    try:
        from . import hooks, scrap_flow
        names = {u: n[0].split(" ")[0] for u, n in names_by_uid().items()}

        def part(guid):
            if not mw.col:
                return ""
            did = mw.col.db.scalar("SELECT c.did FROM cards c JOIN notes n ON n.id = c.nid WHERE n.guid = ? LIMIT 1", str(guid))
            return str(mw.col.decks.name(did) or "").split("::")[-1] if did else ""
        lines = hooks.thanks_lines(thanks, names, part)
        for line in lines:
            scrap_flow.moment("hook", line, "", "cheer")
        # 3.11.3: and each waits on the board, brought by the Pip of who it helped, till I've seen it
        first = {}
        for guid, uid in thanks:
            first.setdefault(str(guid), str(uid))
        from . import together
        together.thanked_add(list(zip(first.values(), lines)))
        if lines:
            import html
            tooltip("<br>".join(html.escape(x) for x in lines[:3]), period=6000)
    except Exception:
        from .errs import oops
        oops()


class _Arrive:
    """The asks a Pip has brought this session: (uid, guid), each once."""
    said = set()


def arrival_view(ask, who, has_pip):
    """3.11.3: someone asked me alone about a card, and I'm reviewing another: their Pip brings it, with
    Answer (the tip's pane, on my own copy of that card) and Not now. ask: together.asked_new()'s. Pure."""
    q = str(ask.get("q") or "")
    head = (_t("{who} asked you: {q}", who=who, q="\u201c" + q + "\u201d") if q else _t("{who} asked you about a card", who=who))
    return {"kind": "asked", "text": head, "short": _t("{who} asked you", who=who), "ask": False,
            "cmd": f"knowsanswer:{ask['uid']}:{int(ask['index'])}", "act": _t("Answer"),
            "peek": {"uids": [ask["uid"]] if has_pip else [], "head": head, "act": _t("Answer")}}


def _peek_pips(view, pips):
    """A view's peek, drawn: each Pip waving, in their look and colour, blinking on its own clock; none
    (Pip off): the bubble alone."""
    peek = dict(view["peek"])
    from .sev import blink
    uids = peek.pop("uids", None) or []
    drawn = [{"svg": peek_pip(u), "a": pips[u]["a"], **({"u": u} if view.get("kind") == "knows" else {})}
             for u in uids if u in pips]
    if view.get("kind") == "tip":  # 3.9.12: waving while the note is folded, the note in hand once it's opened
        for p, u in zip(drawn, [u for u in uids if u in pips]):
            p["held"] = peek_pip(u, "again")
    if uids == [ME]:  # 3.9.12: what's mine peeks in with my own Pip, in my colour and look
        drawn = [p for p in [my_peek_pip()] if p]
    peek["pips"] = [dict(p, b=blink(i)[0], d=blink(i)[1]) for i, p in enumerate(p for p in drawn if p["svg"])]
    view["peek"] = peek


def _arrive(card):
    """A new ask for me, brought to the card I'm on (once each; never the card it's about: that one says so
    itself). Only a card I have: the ask is answered on my own copy."""
    if not client().signed_in:
        return
    from . import together
    new = [a for a in together.asked_new() if (a["uid"], a["guid"]) not in _Arrive.said]
    if not new:
        return  # (nearly every card: nothing else is looked up)
    here = card.note().guid
    names = names_by_uid()
    new = [a for a in new if a["guid"] != here and a["uid"] in names]
    if not new:
        return
    ask = new[0]
    _Arrive.said.add((ask["uid"], ask["guid"]))
    if not mw.col.db.scalar("SELECT 1 FROM notes WHERE guid = ? LIMIT 1", ask["guid"]):
        return
    pips = pips_by_uid(only=[ask["uid"]])
    view = arrival_view(ask, names[ask["uid"]][0].split(" ")[0], ask["uid"] in pips)
    _peek_pips(view, pips)
    view["accent"] = _accent()
    _show(view)


ASKED_DOT = r"""(function (N, A, KEY, TITLE, SIDE) {
  var old = document.getElementById('dc-asked-dot'); if (old) { old.remove(); }
  if (!N) { return; }
  var night = /night/i.test(document.body.className) || document.documentElement.classList.contains('night-mode') ? 1 : 0;
  var host = document.getElementById('dc-room-chip') || document.getElementById('dc-room-start');
  var d = document.createElement('span');
  d.id = 'dc-asked-dot'; d.textContent = N > 9 ? '9+' : String(N); d.title = TITLE; d.setAttribute('role', 'button'); d.tabIndex = 0;
  d.style.cssText = 'min-width:17px;height:17px;border-radius:9px;box-sizing:border-box;padding:0 4px;display:inline-flex;align-items:center;'
    + 'justify-content:center;font:700 10.5px -apple-system,Segoe UI,sans-serif;line-height:1;cursor:pointer;z-index:100;'
    + 'background:' + A[night] + ';color:' + (night ? '#111' : '#fff') + ';border:2px solid var(--canvas, ' + (night ? '#2c2c2c' : '#fff') + ');'
    + (host ? 'position:absolute;left:17px;top:-8px;' : 'position:fixed;' + SIDE + ':10px;top:50%;transform:translateY(-50%);');
  function go(e) { e.stopPropagation(); e.preventDefault(); try { pycmd('duecrew:knowsasked|' + KEY); } catch (x) {} }
  d.onclick = go;
  d.onkeydown = function (e) { if (e.key === 'Enter' || e.key === ' ') { go(e); } };
  (host || document.body).appendChild(d);
})(__ARGS__);"""


def asked_dot_js(n, accent, side="right", title=""):
    """3.11.3, the top bar's count of asks waiting for me, on my Pip's chip (alone at the chip's end of the
    bar when there's no chip); none, and it's taken off. A click opens them (knowsasked). Our own markup."""
    import json
    from .room_model import CMD_KEY, chip_side
    args = [max(0, int(n or 0)), list(accent), CMD_KEY, str(title), chip_side(side)]
    return ASKED_DOT.replace("__ARGS__", ", ".join(json.dumps(a) for a in args))


class _Dot:
    key = None  # what the top bar's count was last drawn from


def asked_dot():
    """Draw the count where it stands now (after a refresh, an ask looked at, the bar redrawn)."""
    try:
        top = getattr(getattr(mw, "toolbar", None), "web", None)
        if top is None:
            return
        n = 0
        if client().signed_in:
            from . import together
            n = len(together.asked_new())
        # (drawn again only when it's new: this runs with every redraw of the bars. The chip it rides is
        # drawn again when the bar's page or the chip itself is, which rooms._draw knows: its count says so)
        from . import rooms
        key = (app.page_of(top), rooms.drawn_count(top), n, _accent(), app.cfg().get("room_chip_side"), _t("Answer"))
        if key == _Dot.key:
            return
        _Dot.key = key
        top.eval(asked_dot_js(n, _accent(), app.cfg().get("room_chip_side"),
                              _tn("{n} ask waiting for you", "{n} asks waiting for you", n) if n else ""))
    except Exception:
        from .errs import oops
        oops()


def asked_open():
    """The dot, clicked: the first ask waiting. Reviewing, its tip's pane (on my own copy of the card);
    anywhere else, the board's Asked of you."""
    from . import together
    new = together.asked_new()
    if not new:
        asked_dot()
        return
    if mw.state == "review":
        together.send_tip(new[0]["uid"], new[0]["index"])
        together.asked_seen(new[0]["uid"])
        return
    import sys
    together.asked_seen(new[0]["uid"])
    if mw.state != "deckBrowser":
        mw.moveToState("deckBrowser")
    sys.modules[__package__]._cmd_period(app.cfg(), ["duecrew", "period", "decks"])


def on_question(card):
    _LAST["n"] += 1
    _LAST["view"] = None
    for web, where in ((_bottom(), "bar"), (_review_web(), "page")):
        try:
            _put(web, where, None)
        except Exception:
            pass
    try:
        _arrive(card)  # 3.11.3: an ask for me that came since, brought by its asker's Pip
    except Exception:
        from .errs import oops
        oops()


def _card():
    return getattr(getattr(mw, "reviewer", None), "card", None) if mw.state == "review" else None


def ask(card=None, to=None):
    """3.5.0, K2: the one way to ask, from the chip or the reviewer's menu,
    on any card: a flag with my line (optional). It rides my week as the
    card's guid and the line; crewmates with the card read it from their
    own copy. The first tip takes it down."""
    card = card or _card()
    if card is None:
        return
    guid = card.note().guid
    names = names_by_uid()
    info = card_info(card) or {}
    who = [names[u][0].split(" ")[0] for u in info.get("knows") or [] if u in names]
    if who:
        lead = " " + (_t("{who} has it down.", who=who[0]) if len(who) == 1
                      else _t("{who} have it down.", who=", ".join(who[:-1]) + _t(" and ") + who[-1]) if len(who) <= 3
                      else _t("{who} and {n} more have it down.", who=", ".join(who[:3]), n=len(who) - 3))
    else:
        lead = ""
    from .together import _today
    asked = next((f for f in clean_tricky(client().session.get("tricky"), _today()) if f["guid"] == guid), None)
    # 3.11.0: to everyone in my crew with the card (as since 3.9.0), or to one person: those who have it
    # down first, then the rest of my crew. One person only once the server says it hands an ask to them alone
    knows = [u for u in info.get("knows") or [] if u in names]
    # 3.11.3: only those with the card: who has it down, then who shares its deck, A to Z
    have = with_deck(card)
    people = ([(u, names[u][0].split(" ")[0], True) for u in knows]
              + sorted(((u, n[0].split(" ")[0], False) for u, n in names.items() if u not in knows and u in have),
                       key=lambda p: p[1].lower())
              ) if client().session.get("ask_to") else []
    if not client().session.get("ask_to"):
        # everyone, as since 3.9.0 (a server that doesn't yet hand an ask to one person)
        from .ui import ask_text
        line, ok = ask_text(mw, _t("Ask your crew about this card"),
                            _t("Goes to everyone in your crew who has this card.") + lead + " "
                            + (_t("You've asked. Change your line, or leave it as it is.") if asked else _t("One line, optional.")),
                            (asked or {}).get("q") or "")
        if not ok:
            return
        flag(card, clean_note(line) or "")
        return
    # 3.11.3: or to one squad of mine: its members who are in my crew and have the card (none: it isn't offered)
    squads = ask_squads(set(knows) | have) if client().session.get("ask_sq") else []
    if to is None:  # as I asked before; a first ask on a card one person has down opens on them ("Ask Dre")
        was = ("sq:" + asked["sq"]) if (asked or {}).get("sq") else ((asked or {}).get("to") or "")
        to = was if asked else (knows[0] if len(knows) == 1 else "")
    _ask_one(people, to, (asked or {}).get("q") or "", lead, lambda line, who: flag(card, clean_note(line) or "", who), squads)


def ask_squads(with_card):
    """My squads an ask can go to: [(id, name, how many it reaches)], those with at least one member who is
    in my crew (the server's word, with the day's first refresh: session squad_crew) and has the card."""
    from .squads import _my_squads
    reach = client().session.get("squad_crew") or {}
    out = [(sq["id"], str(sq.get("name") or "squad"), len(set(reach.get(sq["id"]) or []) & set(with_card))) for sq in _my_squads()]
    return [s for s in out if s[2] > 0]


def _ask_one(people, to, q, lead, then, squads=()):
    """The ask, as a pane in Anki's own window (ui/panes.py; 3.11.1: a window of its own took a full-screen
    Anki out of its screen): then(my line, the uid it's for or "" for everyone) on Ask. Each person is
    their Pip and their name."""
    from .ui import panes
    pip = (lambda uid: _still(uid, "idle")) if app.cfg().get("sev", True) else None
    panes.swap(panes.AskPane(mw, people, to=to, q=q, lead=lead, then=then, pip=pip, squads=squads, **_pane_at()))


def _ask_moved(x, y):
    """The ask's pane, dragged: it opens there next time, on this computer."""
    c = app.cfg()
    c["ask_pos"] = [int(x), int(y)]
    app.save_cfg(c)


def same_deck(mine, theirs):
    """Whether a crewmate's shared deck is the one my card is in: the same name, or one inside the other
    ("Big Deck" and "Big Deck::Cardio"), whatever the case."""
    a = [s.strip().lower() for s in str(mine or "").split("::") if s.strip()]
    b = [s.strip().lower() for s in str(theirs or "").split("::") if s.strip()]
    return bool(a and b) and a[:len(b)] == b[:len(a)]


def with_deck(card):
    """Crewmates who share the deck this card is in (their uids): who an ask can go to besides those who
    have it down. From the board as it is: no request."""
    try:
        name = mw.col.decks.name(card.odid or card.did)
    except Exception:
        return set()
    return {e["user_id"] for e in _state["entries"] or []
            if not e.get("you") and any(same_deck(name, d.get("name")) for d in e.get("decks") or [])}


def _still(uid, pose):
    """A crewmate's Pip as a picture for a Qt pane: their accent, what they have on (sev.still: our own drawing)."""
    from . import sev
    from .board import accent_pair
    from .closet import clean
    e = next((x for x in _state["entries"] or [] if x.get("user_id") == uid), None) or {}
    return sev.still(pose, accent_pair(e.get("accent"))[0], look=clean(e.get("look")))


def panes_off(*_args):
    """Leaving the review: the ask's pane goes with it (never loads the panes to find out)."""
    import sys
    panes = sys.modules.get(__package__ + ".ui.panes")
    if panes is not None and mw.state != "review":
        panes.close()


def asks_max():
    """How many of my asks stay open: the server's word (3.11.0), or the three there were."""
    return int(client().session.get("ask_to") or 0) or TRICKY_MAX


def flag(card, q, to=""):
    from .together import _plain, _today
    cl = client()
    note = card.note()
    flags = [f for f in clean_tricky(cl.session.get("tricky"), _today()) if f["guid"] != note.guid]
    deck = mw.col.decks.name(card.odid or card.did).split("::")[-1]
    entry = {"guid": note.guid, "text": _plain(note.fields[0] if note.fields else ""),
             "deck": clean_note(deck, 40), "at": _today()}
    if q:
        entry["q"] = q
    squad = str(to)[3:] if str(to or "").startswith("sq:") else ""
    if squad:
        entry["sq"], to = squad, ""  # 3.11.3: for one squad of mine; the server hands it to its members in my crew
    elif to:
        entry["to"] = str(to)  # 3.11.0: for one person; the server hands it to them alone
    flags.append(entry)
    cl.session["tricky"] = flags[-asks_max():]
    cl._save_session()
    from .bingo_flow import bump
    bump("aq")  # 3.6
    app.sync(light=True, fetch=False)
    first = names_by_uid().get(str(to), ("",))[0].split(" ")[0] if to else ""
    if squad:
        from .squads import _my_squads
        first = next((str(sq.get("name") or "") for sq in _my_squads() if sq["id"] == squad), "")
    tooltip(_t("Asked {name}. Their tip shows here when the card comes up.", name=first) if first
            else _t("Asked. Tips show here when the card comes up."))


def _tips_here(guid):
    from .together import local_tips
    from . import hooks
    return tip_list((client().session.get("cards") or {}).get(guid), local_tips(guid), names_by_uid(),
                    hidden=lambda u: hooks.hidden(guid, u))


def show_tips():
    """The card's tips, all of them, in a pane inside Anki's window (3.11.3; it was a system menu): each
    with its writer's Pip, Helped and Hide, and the way to mine."""
    card = _card()
    if card is None:
        return
    guid = card.note().guid
    tips = _tips_here(guid)
    if not tips:
        return
    from . import hooks
    sev = app.cfg().get("sev", True)
    _tips_pane([dict(t, svg=_still(t["from"], "again") if sev and t["from"] else None) for t in tips],
               lambda uid, on: helped(guid, uid, on), lambda uid: hide_hook(guid, uid), bool(hooks.get(guid)),
               lambda: hook_edit(card))


def _tips_pane(tips, thank, hide, mine, add):
    from .ui import panes
    panes.swap(panes.TipsPane(mw, tips, thank, hide, mine, add, **_pane_at()))


def helped(guid, from_uid, on=True):
    cl = client()

    def done(ok):
        if not ok:
            tooltip(_t("Couldn't reach Due Crew. Check your connection."))
            return
        # remembered here too, so the bar says so at once and next time
        for t in ((cl.session.get("cards") or {}).get(guid) or {}).get("tips") or []:
            if t.get("from") == from_uid:
                t["helped"] = on
        from .together import mark_helped
        mark_helped(guid, from_uid, on)
        if on:
            tooltip(_t("Thanks. The tips that help most show first."))
        card = _card()
        if card is not None and card.note().guid == guid and getattr(mw.reviewer, "state", "") == "answer":
            on_answer(card, opened=True)
    _bg(lambda: cl.tip_helped(guid, from_uid, on), done)


def _tip_from(from_uid):
    card = _card()
    if card is None:
        return None
    return next((t for t in _tips_here(card.note().guid) if t["from"] == from_uid), None)


def helped_toggle(from_uid):
    """The bar's This helped (K1): on the tip it shows, for the card up now."""
    card = _card()
    if card is None:
        return
    guid = card.note().guid
    tip = next((t for t in _tips_here(guid) if t["from"] == from_uid), None)
    if tip is not None:
        helped(guid, from_uid, not tip["helped"])


def on_message(cmd, parts=(), from_card_page=False):
    if cmd == "knowsask":
        # 3.11.1: a knower's Pip, clicked, is an ask for them (their uid checked against my crew in ask())
        who = parts[2] if len(parts) > 2 else None
        ask(to=who if who in names_by_uid() and client().session.get("ask_to") else None)
    elif cmd == "knowsanswer" and len(parts) > 3:
        # 3.11.3: Answer on an ask a Pip brought: that person's ask for me, by its place in their week, checked
        entry = next((e for e in _state["entries"] or [] if e["user_id"] == parts[2] and not e.get("you")), None)
        asks = (entry or {}).get("tricky") or []
        if parts[3].isdigit() and int(parts[3]) < len(asks) and asks[int(parts[3])].get("mine"):
            from . import together
            _show(None)  # its bubble has done its work
            together.send_tip(parts[2], int(parts[3]))
            together.asked_seen(parts[2])
    elif cmd == "knowsasked":
        if not from_card_page:  # the top bar's dot: never a card's script
            asked_open()
    elif cmd == "knowstip":
        show_tips()
    elif cmd == "knowsbar":
        to_bar(len(parts) > 2 and parts[2] == "open")
    elif cmd == "hookadd":
        hook_edit()  # (opens a pane: nothing a card's script could do with it but ask)
    elif cmd == "knowshelped" and len(parts) > 2:
        if from_card_page:
            # the review screen runs the card's script too: a thanks is never sent from its page. 3.11.3: it
            # opens the tips' pane (ours, inside Anki's window), where Helped is mine to press; it was a window asking
            if _tip_from(parts[2]) is not None:
                show_tips()
            return True
        helped_toggle(parts[2])
    elif cmd == "knowsreply" and len(parts) > 3:
        # the ask on the card up now, found again by its guid: the index the
        # chip was drawn with moves once a tip takes a flag down
        card = _card()
        entry = next((e for e in _state["entries"] or [] if e["user_id"] == parts[2]), None)
        if card is None or entry is None:
            return True
        guid = card.note().guid
        idx = next((i for i, t in enumerate(entry.get("tricky") or []) if t.get("guid") == guid and (t.get("q") or t.get("mine"))), None)
        if idx is not None:
            from .together import send_tip
            send_tip(parts[2], idx)
    else:
        return False
    return True


# ---- the knower's side: asks on the board ----

_KNOW = {"key": None, "out": set()}


def i_know(col, guids):
    """The guids among these whose card I have down (as above)."""
    guids = sorted({str(g) for g in guids})
    if not guids:
        return set()
    cutoff = int(col.sched.day_cutoff)
    # no index on notes.guid: kept until the collection changes (a redraw
    # of the Decks tab asks again with nothing new)
    key = (id(col), getattr(col, "mod", None), cutoff, tuple(guids))
    if key[1] is not None and _KNOW["key"] == key:
        return set(_KNOW["out"])
    _KNOW["out"] = out = set(col.db.list(
        f"SELECT DISTINCT n.guid FROM cards c JOIN notes n ON n.id = c.nid WHERE n.guid IN ({','.join('?' * len(guids))}) "
        f"AND c.type = 2 AND c.ivl >= {KNOWN_IVL} AND c.id NOT IN (SELECT cid FROM revlog WHERE id >= ? AND ease = 1)",
        *guids, (cutoff - CLEAN_DAYS * 86400) * 1000))
    _KNOW["key"] = key
    return set(out)

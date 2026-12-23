"""The board drawn whole (render), the You bubble (you_html), its banners and menus, the signed-out and
loading cards.

A part of the board (due_crew/board/, 3.9.8): see its __init__."""

import html as _html
import time

from ..words import month as _month, t as _t, tn as _tn, weekday as _weekday
from ..icons import CHEER_IC
from ..logo import board_mark
from .. import sev as _sev

from .base import PARTY_TAB, PERIODS, YOU_MORE, _ago_secs, _by_theme, _fmt_time, _pycmd, hidden_tabs
from .style import _css
from .pip import HW_CSS, SEV_CSS, halloween_html, my_look, row_sev
from .crew import _crew_picker, _decks_html, _head, _table_html
from .insights import _you_insights, ahead_line
from .plancards import _offer_banners, _you_plans
from .aitab import AI_TAB, ai_html, ai_tab_label
from .party import party_html
from .due import DUE_CSS, _due_html
from .dance import dance_html
from .fridge import fridge_html
from .squads import _squads_html
from .closet import CLOSET_CSS, closet_line
from .outloud import outloud_line
from .scrapbook import scrapbook_line

# 3.9.10: the
# foot's two icons drawn, one size and one stroke (a font's ⚙ and ↻ came in whatever size and place the font had)
_IC = ('<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
       'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>')
_IC_REFRESH = _IC % '<path d="M21 4v6h-6"/><path d="M20.5 15a9 9 0 1 1-2.1-9.4L21 10"/>'
_IC_SHARE = _IC % '<path d="M12 15V3"/><path d="m7 8 5-5 5 5"/><path d="M5 12v8a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-8"/>'
_IC_GEAR = _IC % ('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06'
                  'a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33'
                  'l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09'
                  'A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9'
                  'a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06'
                  'a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09'
                  'a1.65 1.65 0 0 0-1.51 1z"/>')
from .lobby import room_html


def notice_html(notice):
    """3.2.1: the admin's notice, one line on top of the board: the text,
    More when it has a link, and a dismiss. Escaped; the link never goes in
    the page (Python opens it)."""
    nid = int(notice.get("id") or 0)
    more = (f'<a class="wc" href="#" title="{_t("Opens in your browser")}" onclick="{_pycmd("noticeopen")}">{_t("More")}</a>'
            if notice.get("link") else "")
    return (f'<div class="dc-wrap notice"><span>&#128227;</span>'
            f'<span>{_html.escape(str(notice.get("text") or ""))}</span>{more}'
            f'<a class="wx" href="#" title="{_t("Dismiss")}" onclick="{_pycmd(f"noticex:{nid}")}">&times;</a></div>')


def _clock(ts, now=None):
    """3.9.9: when a refresh last got through, as a person says it: "15:10"
    today, "Fri 15:10" this past week, "2 Nov" before that; "" for never."""
    if not ts:
        return ""
    import datetime as _dt
    t, n = time.localtime(ts), time.localtime(now if now is not None else time.time())
    hm = f"{t.tm_hour:02d}:{t.tm_min:02d}"
    day = _dt.date(t.tm_year, t.tm_mon, t.tm_mday)
    back = (_dt.date(n.tm_year, n.tm_mon, n.tm_mday) - day).days
    if back <= 0:
        return hm
    if back < 7:
        return f"{_weekday(day.weekday())} {hm}"
    return f"{day.day} {_month(day.month)}"


def offline_html(fetched_at, now=None):
    """3.9.9 (Off the Board, 11, the maintainer's pick): Due Crew couldn't be reached
    (no network, or the server away), said plainly on top of every tab where
    the foot's "Couldn't sync" was the only word. What I study still counts:
    the next sync reads it from Anki. Try now is Refresh."""
    when = _clock(fetched_at, now)
    last = " " + _t("Last refresh {when}.", when=when) if when else ""
    return (f'<div class="dc-wrap off" role="status"><span>&#9888;&#65039;</span>'
            f'<span>{_t("Can’t reach Due Crew. Your studying still counts and sends when it’s back.")}{last}</span>'
            f'<a class="wc" href="#" onclick="{_pycmd("refresh")}">{_t("Try now")}</a></div>')


def _review_banner(info):
    """Last month's review, above the board. Local numbers only."""
    r = info["review"]
    title = _t("Your {period}:", period=_html.escape(str(info["name"])))
    bits = [_t("{n} reviews", n=f'{int(r["reviews"]):,}'), _fmt_time(int(r["time_ms"] or 0)),
            _t("{n} of {of} days", n=int(r["days"]), of=int(r["span"]))]
    if r.get("best_day"):
        bits.append(_t("best day {n}", n=f'{int(r["best_day"][1]):,}'))
    return (f'<div class="dc-wrap"><span>&#128197;</span>'
            f'<span><b>{title}</b> {" &middot; ".join(bits)}</span>'
            f'<a class="wc" href="#" title="{_t("Copy for the chat")}" '
            f'onclick="{_pycmd("monthcopy")}">{_t("Copy")}</a>'
            f'<a class="wx" href="#" title="{_t("Dismiss")}" '
            f'onclick="{_pycmd("monthdismiss")}">&times;</a></div>')


def share_menu_items(show_up, squad_ok=False):
    """The footer's Share menu (3.7.1, H3), as [(label, command)], a label of
    None being a heading: as text first, then as a picture, the same on
    every tab. Today's numbers aren't offered in just-show-up mode."""
    items = [(None, _t("As text"))]
    if not show_up:
        items.append((_t("My day"), "sharetoday"))
    items.append((_t("Our week"), "sharecrewweek"))
    if squad_ok and not show_up:
        items.append((_t("The squad’s day"), "squadshare"))
    items.append((None, _t("As a picture")))
    if not show_up:
        items.append((_t("My day…"), "picturetoday"))
    items += [(_t("My week…"), "pictureweek"), (_t("My year…"), "pictureyear"),
              (_t("All time…"), "picturealltime")]
    return items


def _split_wraps(html):
    """The banners in a run of them, one string each."""
    out, i = [], 0
    while True:
        j = html.find('<div class="dc-wrap', i)
        if j < 0:
            return out
        k = html.find('<div class="dc-wrap', j + 1)
        out.append(html[j:k if k >= 0 else len(html)])
        if k < 0:
            return out
        i = k


def _one_at_a_time(bans):
    """3.4 review, H6: the first banner shows; "1 of N ›" steps to the next
    (in the page, no request). Dismissing one still goes through Python."""
    bans = [b for b in bans if b]
    if len(bans) < 2:
        return "".join(bans)
    out = []
    step = ("var w=this.closest('.dc-wrap'),n=w.nextElementSibling||w.parentNode.firstElementChild;"
            "w.hidden=true;n.hidden=false;return false;")
    for i, b in enumerate(bans):
        more = f'<a class="wn" href="#" title="{_t("The next one")}" onclick="{step}">{_t("{n} of {of}", n=i + 1, of=len(bans))} &rsaquo;</a>'
        cut = b.rfind('<a class="wx"')
        if cut < 0:
            cut = b.rfind("</div>")
        b = b[:cut] + more + b[cut:]
        if i:
            b = b.replace('<div class="dc-wrap', '<div hidden class="dc-wrap', 1)
        out.append(b)
    return f'<div class="dc-bans">{"".join(out)}</div>'


def _use_line(cfg):
    """3.9.9: what's counted now, said once in a line (errs_flow.NOTE): its
    way to the switch, and Got it. 3.11.8: on top of the board, there until
    it's answered (at the foot, most people never saw it)."""
    from .. import errs_flow
    if not errs_flow.note_due(cfg):
        return ""
    return (f'<div class="dc-calm top"><span>{_t(errs_flow.NOTE)}</span><span class="sp"></span>'
            f'<a href="#" onclick="{_pycmd("usesee")}">{_t("Privacy")}</a>'
            f'<a href="#" onclick="{_pycmd("usetold")}">{_t("Got it")}</a></div>')


def _share_line(cfg):
    """3.10.2: a plan already running just shared its deck with my crew (plan_share.py), said once in a line at
    the board's foot: the way to take it off, and Got it. Deck names are mine: escaped."""
    names = [str(n) for n in cfg.get("plan_share_note") or [] if n]
    if not names:
        return ""
    deck = _html.escape(_t(" and ").join(names[:3]))
    said = _tn("New: {deck} is shared with your crew, because you’re on a plan there. They see your progress on it and which cards you know; you see theirs.",
               "New: {deck} are shared with your crew, because you’re on plans there. They see your progress on them and which cards you know; you see theirs.",
               len(names), deck=f"<b>{deck}</b>")
    return (f'<div class="dc-calm"><span>{said}</span><span class="sp"></span>'
            f'<a href="#" onclick="{_pycmd("sharesee")}">{_t("Decks")}</a>'
            f'<a href="#" onclick="{_pycmd("sharetold")}">{_t("Got it")}</a></div>')


def _live_line(cfg):
    """3.9.10: the studying dot shows by itself now, said once in a line at
    the board's foot (after the line on what's counted, never beside it):
    its way to the switch, and Got it."""
    from .. import errs_flow, together
    if errs_flow.note_due(cfg) or not together.live_note_due(cfg):
        return ""
    return (f'<div class="dc-calm"><span>{_t(together.LIVE_NOTE)}</span><span class="sp"></span>'
            f'<a href="#" onclick="{_pycmd("livesee")}">{_t("Privacy")}</a>'
            f'<a href="#" onclick="{_pycmd("livetold")}">{_t("Got it")}</a></div>')


def _calm_line(cfg):
    """3.9.9, the calm board (calm.py): the part that just appeared, in one
    line with its way in and its way off; else, while parts are folded, Show all."""
    from .. import calm
    if not calm.on(cfg):
        return ""
    h = calm.hint(cfg)
    if h:
        part, bold, rest, go = h
        return (f'<div class="dc-calm"><span><b>{bold}</b> {rest}</span><span class="sp"></span>'
                f'<a href="#" onclick="{_pycmd(f"calmopen:{part}")}">{go}</a>'
                f'<a href="#" class="x" title="{_t("Put this away")}" aria-label="{_t("Put this away")}" onclick="{_pycmd("calmx")}">&times;</a></div>')
    if calm.held(cfg):
        return (f'<div class="dc-calm"><span>{_t("More when you’re ready")}</span><span class="sp"></span>'
                f'<a href="#" title="{_t("Every tab now; Settings › Board has the switch")}" onclick="{_pycmd("calmall")}">{_t("Show all")}</a></div>')
    return ""


def _start_card(start):
    """3.11.8, Start here (calm.start_view): a new person's three things to do, a row each in Settings' look, a
    tick on what's done and a way in on what isn't; × puts it away for good."""
    from .. import calm
    from .. import views as _views
    _views.seen("start", start)
    rows = {r.get("key"): r for r in (start or {}).get("rows") or [] if isinstance(r, dict)}
    out = ""
    for key, label, go, cmd in calm.START:
        r = rows.get(key)
        if r is None:
            continue
        done = bool(r.get("done"))
        out += (f'<div class="sh-row{" done" if done else ""}"><span><i class="sh-t{" on" if done else ""}"></i>{_t(label)}</span>'
                + ("" if done else f'<a href="#" onclick="{_pycmd(cmd)}">{_t(go)}</a>') + '</div>')
    if not out:
        return ""
    return (f'<div class="dc-start"><div class="sh-h"><span>{_t("Start here")}</span>'
            f'<a href="#" class="x" title="{_t("Put this away")}" aria-label="{_t("Put this away")}" onclick="{_pycmd("startx")}">&times;</a></div>'
            f'<div class="sh-box">{out}</div></div>')


def render(data, cfg, fetched_at, wrap=None, deltas=None, exam_eve=None,
           rules_stale=False, squad_view=None, knocks=None, reviews=None,
           sync_error=False, live=False, tricky=None, milestones=None, room=None, plans=None,
           notice=None, asks=None, due=None, you=None, sticking=None, sev=None, milestone_sev=None, closet=None,
           halloween=None, wrapped=None, fridge=None, fridge_gone=None, ahead=None, dance=None, offline=False, asked=None,
           again=None, thanked=None, helped=None, start=None, past=None, outloud=None):
    """3.8.0: two parts, apart. On top the You bubble (you_html): due,
    Due's view (due_flow.view, None when Due is off), and you, its Plans and
    Insights ({tab, folded, plans, insights}; None draws Due alone). Under it
    the board, your people: Crew (Today, Week, Decks) and Squads.
    sticking: {deck name: deck id} of my decks Insights has, for Decks' links.
    live: I'm studying now (the footer offers to stop). tricky: flagged
    cards I share with a crewmate (Crew › Decks). milestones: [(uid, name,
    days)] for a crewmate's 100- or 365-day streak, with a one-tap cheer.
    room (2.12): {"mine": lobby or None, "invites": [...], "done": ...};
    see room_html. plans (3.1): {cards, offers} from plan_flow.board_view
    (the cards are You › Plans'; a squad's offers show on Squads too).
    notice (3.2.1): the admin's {id, text, link}, on top of every tab.
    asks (3.5.0): my own asks about cards (together.my_asks_view), Crew › Decks.
    sev (3.8.1): Pip beside the logo for a moment, {svg, ago} (rooms.board_sev), or None.
    milestone_sev (3.8.1): {uid: Pip's markup} for a streak banner, Pip in its emoji's place.
    closet (3.8.2): {keys, first}: what just came for Pip, for its line (closet_line).
    halloween (3.8.22): Halloween week's line, its bats and cobweb (halloween_html), or None.
    wrapped (3.9.0): {year, so_far, look} for the line that your year is ready (1 Dec to 15 Jan), or None.
    fridge (3.9.1): the doodles my crew sent (fridge.clean's), pinned around the Decks screen (fridge_html);
    fridge_gone: the one just taken down, for its Undo (closet_flow.gone).
    ahead (3.9.2): {did, name, day, n, week} when reviews in my most reviewed deck climb (ahead_line).
    dance (3.9.6): song of the moment's dance floor (song_flow.floor_view), for the Decks screen's corner (dance_html).
    past (3.11.8): my row from back then, under mine (past.row), or None.
    offline (3.9.9): the last refresh couldn't reach Due Crew; a line on top of every tab (offline_html)."""
    period = cfg.get("period", "today")
    hidden = hidden_tabs(cfg)
    if period not in PERIODS or period in hidden:
        period = "today"  # a saved Plans (before 3.8.0) or a hidden view: Crew's Today
    show_up = bool(cfg.get("show_up"))
    pick = "" if period == "squads" else _crew_picker(period, show_up, hidden)
    body = (_decks_html(data, deltas, tricky, None, asks, sticking, pick, cfg, helped) if period == "decks"
            else _squads_html(squad_view or {"state": "none"}, cfg,
                              {e.get("user_id"): e for e in data.get("entries") or [] if not e.get("you")})
            if period == "squads"
            else _table_html(data, cfg, period, pick, past))
    # 3.4 review, H6: one banner at a time, the most time-bound first; the
    # rest wait behind "1 of N ›". The admin's notice and my own room stay.
    bans = []
    if exam_eve and exam_eve.get("people"):
        # 2.10: a line for their exam-morning card, rather than a cheer now
        links = [f'<a class="dc-pl" href="#" title="{_t("Add a line to their good-luck card")}" '
                 f'onclick="{_pycmd("luckline:" + str(u))}">'
                 f'<b>{_html.escape(str(n))}</b></a>'
                 for u, n in exam_eve["people"]]
        if len(links) == 1:
            uid = exam_eve["people"][0][0]
            line = _t("{who}’s exam is tomorrow.", who=links[0])
            act = (f'<a class="wc" href="#" title="{_t("They see it when they open Anki that morning")}" '
                   f'onclick="{_pycmd("luckline:" + str(uid))}">&#127808; {_t("Add a line to their card")}</a>')
        else:
            line = _t("{who} have exams tomorrow.", who=_t(" and ").join(links))
            act = ""
        bans.append(f'<div class="dc-wrap eve"><span>&#128214;</span>'
                    f'<span>{line}</span>{act}'
                    f'<a class="wx" href="#" title="{_t("Dismiss")}" '
                    f'onclick="{_pycmd("evedismiss")}">&times;</a></div>')
    for k in (knocks or [])[:3]:
        # someone in a squad added me: my add makes it mutual
        who = _html.escape(str(k.get("name", "?")))
        # a squadmate's add names the squad; an add by code (2.9) says so
        bold = f"<b>{who}</b>"
        said = (_t("{who} added you from {squad}", who=bold, squad=_html.escape(str(k["squad"]))) if k.get("squad")
                else _t("{who} added your code", who=bold) if k.get("via_code") else _t("{who} added you", who=bold))
        uid = str(k.get("uid", ""))
        bans.append(f'<div class="dc-wrap knock"><span>&#128075;</span>'
                    f'<span>{said}</span>'
                    f'<a class="wc" href="#" title="{_t("Add back")}" '
                    f'onclick="{_pycmd("addback:" + uid)}">{_t("Add back")}</a>'
                    f'<a class="wx" href="#" title="{_t("Not now")}" '
                    f'onclick="{_pycmd("knockmute:" + uid)}">&times;</a></div>')
    for uid, who, days in (milestones or [])[:2]:
        emoji = "&#128175;" if int(days) < 365 else "&#127881;"
        fig = (milestone_sev or {}).get(uid)  # 3.8.1: Pip hops in the emoji's place
        icon = f'<span class="dc-fig">{_sev.slot(fig, 40)}</span>' if fig else f"<span>{emoji}</span>"
        bans.append(f'<div class="dc-wrap">{icon}'
                    f'<span>{_t("{who} just reached a {n}-day streak.", who=f"<b>{_html.escape(str(who))}</b>", n=int(days))}</span>'
                    f'<a class="wc" href="#" title="{_t("Send {emoji}", emoji=emoji)}" '
                    f'onclick="{_pycmd("milestonecheer:" + str(uid))}">{CHEER_IC} {_t("Send")}</a>'
                    f'<a class="wx" href="#" title="{_t("Dismiss")}" '
                    f'onclick="{_pycmd("milestonex:" + str(uid))}">&times;</a></div>')
    if ahead and ahead.get("did"):
        bans.append(ahead_line(ahead))
    if wrapped and wrapped.get("year"):
        bans.append(scrapbook_line(wrapped["year"], wrapped.get("so_far"), wrapped.get("look") or [], cfg.get("sev", True)))
    if closet and closet.get("keys") and cfg.get("sev", True):
        line = closet_line(closet["keys"], my_look(cfg), bool(closet.get("first")))
        if line:
            bans.append(line)
    # 3.11.0: someone asked me, alone, about a card: one line a person however many cards, first in the run
    # (Answer goes to the Decks tab's Asked of you; × is Not now). Their name is theirs: escaped.
    for a in reversed(asked or []):
        said = _tn("{who} asked about a card", "{who} asked about {n} cards", int(a.get("n") or 1),
                   who=f'<b>{_html.escape(str(a.get("name") or "?"))}</b>')
        face = row_sev({"name": a.get("name"), "accent": a.get("accent"), "look": a.get("look")}, cfg, size=26)  # their Pip; off, a bubble
        bans.insert(0, f'<div class="dc-wrap"><span>{face or "&#128172;"}</span><span>{said}</span>'
                       f'<a class="wc" href="#" onclick="{_pycmd("askedsee:" + str(a.get("uid") or ""))}">{_t("Answer")}</a>'
                       f'<a class="wx" href="#" title="{_t("Not now")}" '
                       f'onclick="{_pycmd("askedx:" + str(a.get("uid") or ""))}">&times;</a></div>')
    # 3.11.3, a gentle second look: an ask for me that I put off on an earlier day and never answered, once more
    # (their Pip, still stuck); Answer goes where the first line's does, × is the end of it
    for a in reversed(again or []):
        who = f'<b>{_html.escape(str(a.get("name") or "?"))}</b>'
        deck = _html.escape(str(a.get("deck") or ""))
        said = (_t("{who} is still stuck on a {deck} card", who=who, deck=deck) if deck else _t("{who} is still stuck on a card", who=who))
        when = _t("asked yesterday") if int(a.get("days") or 1) <= 1 else _tn("asked {n} day ago", "asked {n} days ago", int(a["days"]))
        face = row_sev({"name": a.get("name"), "accent": a.get("accent"), "look": a.get("look")}, cfg, size=26)
        bans.insert(0, f'<div class="dc-wrap"><span>{face or "&#128172;"}</span><span>{said} <small class="dc-when">&middot; {when}</small></span>'
                       f'<a class="wc" href="#" onclick="{_pycmd("askedsee:" + str(a.get("uid") or ""))}">{_t("Answer")}</a>'
                       f'<a class="wx" href="#" title="{_t("Not now")}" '
                       f'onclick="{_pycmd("askedagainx:" + str(a.get("uid") or ""))}">&times;</a></div>')
    # 3.11.3: a tip of mine helped someone: their Pip says so, till I've seen it (it was a tooltip, six seconds long)
    for i, t in reversed(list(enumerate(thanked or []))):
        face = row_sev({"name": t.get("name"), "accent": t.get("accent"), "look": t.get("look")}, cfg, size=26) if t.get("name") else ""
        bans.insert(0, f'<div class="dc-wrap"><span>{face or "&#128161;"}</span><span>{_html.escape(str(t.get("line") or ""))}</span>'
                       f'<a class="wx" href="#" title="{_t("Got it")}" onclick="{_pycmd("thankx:" + str(i))}">&times;</a></div>')
    lobby = ""
    if room and period in ("today", "week"):
        bans += [b for b in _split_wraps(room_html({"done": room.get("done"), "invites": room.get("invites"),
                                                     "fifteen_done": room.get("fifteen_done")}))]
        lobby = room_html({"mine": room.get("mine")})
    if wrap and not show_up:  # the week's totals are numbers
        extra = ""
        if (wrap.get("full_days") or 0) >= 3:
            extra = " &middot; " + _t("everyone showed up {n} of 7 days", n=wrap["full_days"])
        if wrap.get("best_name"):
            extra += " &middot; " + _t("{who}’s best week yet", who=_html.escape(str(wrap["best_name"])))
        if 0 < int(wrap.get("days_known") or 7) < 7:
            extra += " &middot; " + _t("from {n} of its 7 days", n=int(wrap["days_known"]))
        if wrap.get("milestone"):
            extra += " &middot; " + _t("and the crew just passed {n} all-time", n=f'<b>{_html.escape(str(wrap["milestone"]))}</b>')
        bans.append(f'<div class="dc-wrap"><span>&#127881;</span>'
                    f'<span><b>{_t("Last week, together:")}</b> '
                    f'{_t("{n} reviews", n=format(wrap["reviews"], ","))} &middot; {_fmt_time(wrap["time_ms"])}{extra}</span>'
                    f'<a class="wc" href="#" title="{_t("Copy for the group chat")}" '
                    f'onclick="{_pycmd("wrapcopy")}">{_t("Copy")}</a>'
                    f'<a class="wx" href="#" title="{_t("Dismiss")}" '
                    f'onclick="{_pycmd("wrapdismiss")}">&times;</a></div>')
    if reviews and reviews.get("month"):
        bans.append(_review_banner(reviews["month"]))
    if period == "squads":
        bans += _split_wraps(_offer_banners((plans or {}).get("offers")))  # and on You's Plans
    body = ((offline_html(fetched_at) if offline else "") + (notice_html(notice) if notice else "")
            + _one_at_a_time(bans) + lobby + body)

    # 3.9.10: three words, each saying what it opens.
    # Friends is the Friends window (its list, my code, Copy invite: the Crew menu went, Shared decks to
    # Crew › Decks). 3.11.8: Closet took Share my stats' place (Pip's, so it goes with Pip), and Share's menu,
    # by what leaves, is an icon beside Refresh: people open the one ten times as often. I'm studying went (the dot shows by
    # itself) and Open a room is the top bar's (▶ Fifteen?'s arrow). Refresh and Settings stay quiet icons
    left = ""
    if rules_stale:
        left += (f'<span class="warn" title="{_t("The server is behind this version; some sharing is paused until it catches up.")}">'
                 f'&#9888; {_t("server catching up")}</span>')
    left += (f'<a href="#" title="{_t("Your crew, your code, Copy invite")}" onclick="{_pycmd("friends")}">{_t("Friends")}</a>'
             + (f'<a href="#" title="{_t("Pip’s closet")}" onclick="{_pycmd("closet")}">{_t("Closet")}</a>' if cfg.get("sev", True) else "")
             + f'<a href="#" title="{_t("What your crew sent you and what you did, by month")}" onclick="{_pycmd("scrapbook")}">{_t("Scrapbook")}</a>')
    n_pending = len(data.get("pending", []))
    if n_pending:
        left += (f'<a class="warn" href="#" title="{_t("You added them; you’re crew when they add you back")}" '
                 f'onclick="{_pycmd("friends")}">{_t("{n} waiting", n=n_pending)}</a>')

    ago, _tone = _ago_secs(max(0.0, time.time() - fetched_at)) if fetched_at else (_t("just now"), "")
    failed = (f'<span class="warn" title="{_t("The last sync didn’t reach Due Crew. Your numbers are safe; Refresh tries again.")}">'
              f'{_t("Couldn’t sync")}</span> &middot; ') if sync_error else ""
    foot = (_calm_line(cfg) + _share_line(cfg) + (_live_line(cfg) or outloud_line(outloud)) + f'<div class="dc-foot"><span class="fl">{left}</span><span class="sp"></span>'
            f'<span class="fr">{failed}<span class="upd">{_t("Updated {when}", when=ago)}</span>'
            f'<a class="ic" href="#" title="{_t("Share my stats")}" aria-label="{_t("Share my stats")}" onclick="{_pycmd("sharemenu")}">{_IC_SHARE}</a>'
            f'<a class="ic" href="#" title="{_t("Refresh")}" aria-label="{_t("Refresh")}" onclick="{_pycmd("refresh")}">{_IC_REFRESH}</a>'
            f'<a class="ic" href="#" title="{_t("Settings")}" aria-label="{_t("Settings")}" onclick="{_pycmd("settings")}">{_IC_GEAR}</a></span></div>')

    # 3.8.1: Pip's moments; a crew room's Pips each wear their person's accent, by day or by night as the board
    seat = _by_theme(cfg, "#due-crew .dc-room .seat", "--sv-a: var(--sa-l);", "--sv-a: var(--sa-d);")
    # 3.8.2: and each crew row's Pip wears its person's colour, as the seats do
    seat += _by_theme(cfg, "#due-crew .dc-rsev", "--sv-a: var(--rs-l);", "--sv-a: var(--rs-d);")
    # the name's cell clips what spills out of it: room above the line for a Pip's hat, the whole
    # row's (tr.sv) so the name and the numbers stay on one line
    seat += f"\n    #due-crew tr.sv > td {{ padding-top: {(3 if cfg.get('compact') else 6) + 6}px; }}"
    sheet = f'<style>{SEV_CSS}{CLOSET_CSS}{HW_CSS if halloween else ""}{seat}{_sev.CSS}</style>' if cfg.get("sev", True) else ""
    people = {x.get("user_id"): x for x in data.get("entries") or []}  # 3.8.22: a plan's squad line, mine too
    return (f'<div id="due-crew" class="dc-frame dc-split">{_css(cfg)}<style>{DUE_CSS}</style>{sheet}'
            f'{you_html(cfg, due, you, people)}<div class="dc-sheet">{_use_line(cfg)}'
            f'{_head(period, show_up, hidden, cfg.get("crew_view") or period, sev)}{halloween_html(halloween, cfg)}{_start_card(start) if start else ""}{body}{foot}</div>'
            f'{fridge_html(fridge, people, cfg, fridge_gone)}'  # 3.9.1: the doodles, pinned around the Decks screen
            f'{dance_html(dance, cfg)}</div>')  # 3.9.6: the dance floor, in its corner (dance_js puts it there)


def you_html(cfg, due=None, you=None, people=None):
    """3.8.0, the You bubble: Today, Upcoming and Later (Due's lists, when
    Due is on), then Plans and Insights unless hidden in Settings (3.11.8:
    Plans right after Today while I follow one). due:
    due.view or None; you: {tab, folded, plans, insights, opened}, from the glue
    (None: Due's lists alone, as before). "" when there's nothing to show.
    people (3.8.22): {uid: crew entry}, mine too, for a plan's squad line."""
    if you is None:
        return _due_html(due)
    hidden = hidden_tabs(cfg)
    more = tuple((k, _t(lb)) for k, lb in tuple(t for t in YOU_MORE if t[0] not in hidden))
    if you.get("party_on"):
        more += ((PARTY_TAB[0], _t(PARTY_TAB[1])),)
    if you.get("ai_on"):  # 3.11.6 (Labs): You › AI, after Party
        more += ((AI_TAB[0], ai_tab_label(you.get("ai_n"))),)
    keys = (["today", "upcoming", "later"] if due else []) + [k for k, _l in more]
    if not keys:
        return ""
    tab = you.get("tab") if you.get("tab") in keys else keys[0]
    body = (_you_plans(you.get("plans"), None if due else you.get("opened"), people, cfg) if tab == "plans"
            else _you_insights(you.get("insights")) if tab == "insights"
            else party_html(you.get("party")) if tab == "party"
            else ai_html(you.get("ai")) if tab == "ai" else "")
    return _due_html(due, more, tab if tab in dict(more) else None, body, folded=bool(you.get("folded")),
                     magic=cfg.get("magic_search", True) is not False,
                     second="plans" if (you.get("plans") or {}).get("cards") else "")


def _card(cfg, title, body_html, sheet=""):
    head = board_mark() if title == "Due Crew" else f"<b>{title}</b>"
    return (f'<div id="due-crew">{_css(cfg)}{sheet}<div class="dc-card">'
            f'{head}<span>{body_html}</span></div></div>')


def signed_out_card(cfg, expired=False, gone=False, sev=None):
    """gone (Q4): the account was deleted after 12 months without activity.
    sev: Pip's markup, waving beside the words until
    you start (rooms.signed_out_sev), or None."""
    if gone:
        start = f'<a href="#" onclick="{_pycmd("setup")}">{_t("Start again with your email")}</a>'
        return _card(cfg, _t("Welcome back"),
                     _t("Your Due Crew account was deleted after 12 months without activity, as the listing says. "
                        "Your Anki and its cards are untouched. {start}; your crew can add you with your new code.", start=start))
    if expired:
        return _card(cfg, "Due Crew",
                     f'{_t("Your sign-in expired.")} '
                     f'<a href="#" onclick="{_pycmd("setup")}">{_t("Sign in again")}</a>')
    # 3.4 review, C4: one way in; the emailed code knows if the address is new
    words = (f'{_t("Your friends’ studying next to yours. Nothing is shared until you start.")} '
             f'<a href="#" onclick="{_pycmd("setup")}">{_t("Start with your email")}</a>')
    if not sev:
        return _card(cfg, "Due Crew", words)
    return _card(cfg, "Due Crew", f'<span class="dc-so"><span class="dc-hi">{_sev.slot(sev, 44)}</span><span>{words}</span></span>',
                 f'<style>{SEV_CSS}{_sev.CSS}</style>')


def loading_card(cfg):
    return _card(cfg, "Due Crew", _t("Catching up with your crew…"))

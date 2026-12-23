"""Crew-only social surfaces: cheers (send, play, bookkeeping), the status
line, and the profile card. Squads have their own module; knocks live
there because they are a squad flow."""

import datetime
import html
import json

from aqt import mw
from aqt.utils import tooltip

from .songs import clean as songs_clean
from . import app, board, looks, native_emoji, shows
from .app import (CHEER_QUICK, HEATMAP_DAYS, _bg, _pending_cheers,
                  _profile_files, _state, cfg, client, save_cfg)
from .backend.shapes import TransportError, clean_doodle, clean_emoji, clean_note
from .stats import duet_runs, heatmap
from .stats.queries import StatsQueries
from .errs import oops
from .words import t as _t

def _fresh_cheers(cheers, seen, old_ts=""):
    """(fresh, seen') — which cheers to play, and the per-sender marks to
    keep. Seen is per sender: one friend's clock (or a forged far-future
    `at`) can never hide everyone else's cheers behind one high-water mark.
    `seen` None = first run after v2.4: the old global mark folds in."""
    if seen is None:
        seen = {ch["from"]: ch["at"] for ch in cheers if ch["at"] <= old_ts}
    fresh = [ch for ch in cheers if seen.get(ch["from"]) != ch["at"]]
    present = {ch["from"] for ch in cheers}
    kept = {u: at for u, at in seen.items() if u in present}
    kept.update({ch["from"]: ch["at"] for ch in fresh})
    return fresh, kept


def _play_cheers():
    if not _pending_cheers or mw.state != "deckBrowser":
        return
    cheers = list(_pending_cheers)
    _pending_cheers.clear()
    names = list(dict.fromkeys(ch["name"] for ch in cheers))  # 3.8.22: in the order they came, as their Pips toss them
    emojis = [ch["emoji"] for ch in cheers]
    if len(names) == 1:
        text = f"{emojis[0]} " + _t("{who} sent cheers", who=names[0])
    else:
        text = f"{' '.join(list(dict.fromkeys(emojis))[:3])} " + _t("{who} sent cheers", who=board.and_more(names))
    back = (cheers[0]["from"], cheers[0]["emoji"]) if len(cheers) == 1 else None
    # 3.11.3: a tip may be a paragraph: the banner says its start (the card has all of it, when it comes up)
    short = lambda n: n if len(n) <= 120 else n[:117].rstrip() + "\u2026"  # noqa: E731
    notes = [short(ch["note"]) if len(cheers) == 1 else f"{ch['name']}: {short(ch['note'])}"
             for ch in cheers if ch.get("note")]
    today = _state["labels"][0] if _state["labels"] else None
    try:
        season = board.season_emoji(datetime.date.fromisoformat(today)) if today else None
    except ValueError:
        season = None
    c = cfg()
    pips = board.cheer_pips(cheers, _state["entries"], c)  # 3.8.22: each sender's Pip tosses theirs
    # 3.9.1: a drawing or a sign came along: its sender's Pip holds it up, in the show's place
    drew = next((ch for ch in cheers if ch.get("doodle")), None)
    if drew is not None:  # its note goes under it, as its caption (ni: its line in the banner, which then goes)
        with_notes = [ch for ch in cheers if ch.get("note")]
        drew = dict(drew, ni=with_notes.index(drew) if drew in with_notes else -1)
    doodle = board.doodle_landing(drew, _state["entries"], c)
    show = None
    if pips and not (doodle and doodle.get("pip")):  # 3.9.0: a show over the whole Decks screen, a different one each time
        show, bag = shows.next_show(c.get(shows.BAG_KEY))
        save_cfg(dict(c, **{shows.BAG_KEY: bag}))
    # a look has a cheer arrive its own way first (looks.arrive_js); then it lands as ever
    lands = board.flurry_js(emojis, text, back=back, notes=notes, season=season, pips=pips, show=show, doodle=doodle)
    app.board_eval(looks.arrive_js(looks.at(c), board.and_more(names), pips[0] if pips else None, lands))


def cheer_choices():
    """(quick picks, any-emoji box?) for the picker."""
    return CHEER_QUICK, True


def cheer_allowed(emoji):
    """The one emoji to send, or ''. The same gate for the dialog and for
    a cheer-back click, whose emoji rides in from the page."""
    return clean_emoji(emoji)


def _cheer_menu(to_uid):
    """The Cheer window. 3.9.1: on the Decks screen in the board's own
    look (board.cheer_overlay_js), not a Qt window; its Send comes back as
    duecrew:cheersend (send_from_window)."""
    entry = next((e for e in (_state["entries"] or [])
                  if e["user_id"] == to_uid and not e.get("you")), None)
    if entry is None or mw.state != "deckBrowser":
        return
    c = cfg()
    quick, _any = cheer_choices()
    app.board_eval(board.cheer_overlay_js({
        "uid": to_uid, "name": entry["name"], "emojis": list(quick),
        "pip": board.card_sev(entry, c),  # their Pip, as on their card; None with Pip off
        "accent": entry.get("accent"),  # 3.11.5: and in their colour
        "pen": board.accent_pair(c.get("accent"))[0],
        "native": native_emoji.available()}))  # "other" opens the computer's own emoji picker


def send_from_window(raw):
    """3.9.1: the Cheer window's Send, a URI-encoded JSON {to, emoji, note,
    doodle}. Every field is checked again here, as from any page: a
    crewmate on the board, one emoji, one line, a doodle clean_doodle keeps.
    Anything else sends nothing."""
    from urllib.parse import unquote
    try:
        p = json.loads(unquote(str(raw or "")))
    except ValueError:
        return False
    if not isinstance(p, dict):
        return False
    uid = str(p.get("to") or "")
    entry = next((e for e in (_state["entries"] or []) if e["user_id"] == uid and not e.get("you")), None)
    emoji = cheer_allowed(p.get("emoji"))
    if entry is None or not emoji:
        return False
    _send_cheer(uid, entry["name"], emoji, clean_note(p.get("note")), doodle=clean_doodle(p.get("doodle")))
    return True


def _send_cheer(to_uid, to_name, emoji, note="", luck=False, guid=None, then=None, big=False, doodle=None):
    """luck: a line held for their exam morning; guid: a tip on one card
    (2.10). then(ok): on the main thread, after it went (or didn't). big
    (3.8.2): a cheer for a big streak, which the closet counts. doodle
    (3.9.1): a drawing or a sign from the Cheer window."""
    cl = client()

    def done(ok):
        plain = ok == "plain"  # an older server turned the drawing away; the cheer went
        ok = True if plain else ok
        if ok is True and not luck:
            from .bingo_flow import bump
            bump("tp" if guid else "ch")  # 3.6: the middle counts cheers and tips
        if ok is True and not luck and not guid:
            try:  # 3.8.2: Pip's closet counts the crewmates I cheer, and the days
                from . import closet_flow
                closet_flow.note_cheer(to_uid, _state["labels"][0] if _state["labels"] else "", big)
            except Exception:
                oops()
        if then is not None:
            then(ok is True)
        if ok is True and luck:
            tooltip(_t("Added to {name}’s card.", name=html.escape(to_name)))
        elif ok is True and guid:
            tooltip(_t("Tip sent."))
        elif ok == "offline":
            # 3.9.9 (Off the Board, 11): no answer; it waits, marked on their row, for the next refresh that gets through
            if hold_cheer(to_uid, to_name, emoji, note, luck, guid, doodle):
                tooltip(_t("No connection. Your {emoji} for {name} sends when Due Crew is back.", emoji=html.escape(emoji), name=html.escape(to_name)))
                if app.swap:
                    app.swap(cfg())
            else:
                tooltip(_t("Couldn’t send. Check your connection."))
        elif ok:
            with_it = "" if plain else (doodle or {}).get("k")
            sent = {"emoji": html.escape(emoji), "name": html.escape(to_name)}
            tooltip(_t("Sent {emoji} and a drawing to {name}.", **sent) if with_it == "draw"
                    else _t("Sent {emoji} and a sign to {name}.", **sent) if with_it == "sign" else _t("Sent {emoji} to {name}.", **sent))
            try:  # 3.8.0: a few of it float up from their row (motion.js)
                mw.web.eval("window.dcMotion&&dcMotion.cheer(%s,%s)" % (json.dumps(str(to_uid)), json.dumps(str(emoji))))
            except Exception:
                pass
        else:
            tooltip(_t("Couldn’t send. Check your connection."))

    def job():
        try:
            return cl.send_cheer(to_uid, emoji, note or None, luck=luck, guid=guid, doodle=doodle)
        except TransportError as e:
            # no answer at all, or the server away (5xx): worth holding. A refusal, a sign-in gone or a
            # ceiling (429) isn't: a held cheer would only be refused again
            status = getattr(e, "status", None)
            return "offline" if status is None or int(status) >= 500 else False

    _bg(job, done)


HELD_MAX = 20    # 3.9.9: cheers held while Due Crew can't be reached (one a crewmate; the server keeps one a pair too)
HELD_DAYS = 3    # older than this, a held cheer is let go unsent


def held_cheers():
    """[{to, name, emoji, note, luck, guid, doodle, day}] waiting to send, mine
    (this sign-in's), newest last. Kept in the session: they go when it goes."""
    cl = client()
    got = cl.session.get("cheers_held")
    if not isinstance(got, dict) or got.get("uid") != cl.user_id:
        return []
    return [h for h in got.get("list") or [] if isinstance(h, dict) and h.get("to") and h.get("emoji")]


def hold_cheer(to_uid, to_name, emoji, note="", luck=False, guid=None, doodle=None):
    """Main thread. A cheer that got no answer, kept to send with the next
    refresh that reaches Due Crew. One a crewmate, the newest (the server
    keeps one a pair: sending it twice replaces it with itself). True when
    it's held."""
    cl = client()
    if not cl.user_id:
        return False
    day = _state["labels"][0] if _state["labels"] else datetime.date.today().isoformat()
    keep = [h for h in held_cheers() if str(h.get("to")) != str(to_uid)]
    keep.append({"to": str(to_uid), "name": str(to_name), "emoji": emoji, "note": note or "", "luck": bool(luck),
                 "guid": guid or "", "doodle": doodle or None, "day": day})
    cl.session["cheers_held"] = {"uid": cl.user_id, "list": keep[-HELD_MAX:]}
    cl._save_session()
    return True


def held_uids():
    """The crewmates a held cheer is waiting for (their rows say so)."""
    return {str(h["to"]) for h in held_cheers()}


def send_held(today=""):
    """Main thread, after a refresh got through. Each held cheer goes, as it
    was sent; one that gets no answer again is held again; one older than
    HELD_DAYS goes unsent."""
    cl = client()
    held = held_cheers()
    if not held:
        return 0
    cl.session.pop("cheers_held", None)
    cl._save_session()
    try:
        cut = (datetime.date.fromisoformat(today) - datetime.timedelta(days=HELD_DAYS)).isoformat() if today else ""
    except ValueError:
        cut = ""
    n = 0
    for h in held:
        if cut and str(h.get("day") or "") < cut:
            continue
        n += 1
        _send_cheer(h["to"], h.get("name") or "", h["emoji"], h.get("note") or "", luck=bool(h.get("luck")),
                    guid=h.get("guid") or None, doodle=h.get("doodle"))
    return n


def _edit_status(then=None):
    """Own card → "Set a status" / "edit", and (2.9) Settings → You. One
    line, crew-only, pushed right away (it rides today's stats doc). Empty
    clears it. then(status) once it's changed. 3.9.1: a sheet on the board
    (sheets.ask_text), not a Qt box."""
    from . import sheets
    current = str(cfg().get("status") or "")

    def save(text):
        text = " ".join(str(text).split())[:80]
        c = cfg()
        if text == str(c.get("status") or ""):
            return
        c["status"] = text
        save_cfg(c)
        lb = _state["labels"][0] if _state["labels"] else None
        for e in _state["entries"] or []:  # show it now; the upload confirms it
            if e["you"] and lb and e["days"].get(lb):
                doc = dict(e["days"][lb])
                if text:
                    doc["status"] = text
                else:
                    doc.pop("status", None)
                e["days"][lb] = doc
        app.rerender()
        app.sync()
        tooltip(_t("Status set.") if text else _t("Status cleared."))
        if then is not None:
            then(text)

    sheets.ask_text(_t("Status"), _t("One line under your name, for your crew. Start with a number "
                                     "(\u201c200 cards, then bed\u201d) and it ticks itself off. Empty clears it."),
                    save, value=current, most=80, yes=_t("Set"))


def _edit_emoji(parent=None):
    """Own card → "Pick an emoji" / "Change emoji", and (2.9) Settings →
    You. One glyph, in front of your name everywhere your crew sees it.
    Since 2.9 it's the cheer picker with faces for a quick row (it was a
    bare text box); Remove clears it. Returns the new emoji ("" when
    removed), or None when nothing changed."""
    from .ui.cheer_dialog import EmojiDialog
    c = cfg()
    current = clean_emoji(c.get("emoji"))
    dlg = EmojiDialog(parent or mw, current)
    if not dlg.exec():
        return None
    emoji = clean_emoji(dlg.emoji)
    if emoji == current:
        return None
    c["emoji"] = emoji
    save_cfg(c)
    for e in _state["entries"] or []:  # show it now; the upload confirms it
        if e["you"]:
            e["emoji"] = emoji
    app.rerender()
    app.sync()
    tooltip(_t("Emoji set.") if emoji else _t("Emoji removed."))
    return emoji


def _open_profile(uid):
    entry = next((e for e in (_state["entries"] or [])
                  if e["user_id"] == uid), None)
    if entry is None or not mw.col:
        return
    you = bool(entry.get("you"))
    q = StatsQueries(mw.col)
    my_labels = [q.day_label(i) for i in range(HEATMAP_DAYS)]
    my_days = set() if you else set(heatmap(q, _profile_files(), HEATMAP_DAYS))
    tomorrow = _state["tomorrow"]
    labels = _state["labels"]
    days = entry["days"]
    doc = (days.get(tomorrow) or (days.get(labels[0]) if labels else None)
           or next((days.get(lb) for lb in labels[1:] if days.get(lb)), None))
    show_up = bool(cfg().get("show_up"))
    streak_val = None if show_up else (doc or {}).get("streak")
    groups, _extras = board.build_deck_groups(_state["entries"])
    decks_line = ", ".join(g["label"] for g in groups
                           if any(u == uid for _n, _m, _d, u in g["rows"]))
    exam = board._exam_text(entry.get("exam_date", ""),
                            labels[0] if labels else "")
    exam = exam[:1].upper() + exam[1:] if exam else ""
    status = (str(cfg().get("status") or "") if you
              else str((doc or {}).get("status") or ""))
    today_doc = days.get(tomorrow) or (days.get(labels[0]) if labels else None)
    away = (board._away_text(today_doc, labels[0])
            if labels and today_doc and today_doc.get("away") else "")
    away = away[:1].upper() + away[1:] if away else ""
    # 2.13: today's reviews and how many were new, when they share reviews
    today_nums = None
    if not show_up and today_doc and today_doc.get("reviews") is not None:
        today_nums = (today_doc.get("reviews"), today_doc.get("newCards"))
    cl = client()

    def show(counts):
        if mw.state == "deckBrowser":
            cells = same = duet = None
            if counts is not None:
                # show-up mode: the heatmap says which days, not how much
                cells = [(1 if counts.get(lb, 0) else 0) if show_up else counts.get(lb, 0)
                         for lb in reversed(my_labels)]
                if not you:
                    their_days = {lb for lb, n in counts.items() if n}
                    same = len(my_days & their_days)
                    run, best = duet_runs(my_days, their_days, my_labels[0])
                    mine_week = [lb in my_days for lb in reversed(labels)]
                    theirs_week = [
                        board._showed((days.get(tomorrow) or days.get(lb))
                                      if lb == labels[0] else days.get(lb))
                        for lb in reversed(labels)]
                    duet = {"run": run, "best": best,
                            "mine_week": mine_week, "theirs_week": theirs_week}
            app.board_eval(board.profile_overlay_js({
                "name": entry["name"], "streak": streak_val,
                "last_active": entry["last_updated"], "cells": cells,
                "same_days": same, "decks_line": decks_line, "uid": uid,
                "you": you, "paused": bool(entry.get("paused")), "exam": exam,
                "duet": duet, "status": status, "away": away,
                "emoji": entry.get("emoji") or "",
                "sev": board.card_sev(entry, cfg()),  # 3.8.2: their Pip in the emoji's place
                # 3.9.6: their song of the moment (mine is my account's)
                "song": songs_clean(cfg().get("song")) if you else songs_clean(entry.get("song")),
                "today": today_nums,
                "start": my_labels[-1],  # the heatmap's first day, for its weekday rows
            }))

    # your own card fetches your own heatmap doc: the honest, as-uploaded
    # state, not a local recomputation
    _bg(lambda: cl.fetch_heatmap(uid), show)


# ---- mute and report (3.0.1) ----
#
# Mute is silent: they're never told, and we stay friends. Their cheers
# (tips and good-luck lines too) and knocks are dropped when they arrive.
# The list is an account setting (`muted`), so it follows me.

def muted_uids(c):
    return {u for u in (c.get("muted") or []) if isinstance(u, str)}


def drop_muted(cheers, knocks, muted):
    """(cheers, knocks) without what came from someone I muted. Knocks are
    (sender_uid, name, squad) tuples, cheers dicts with `from`."""
    if not muted:
        return list(cheers or []), list(knocks or [])
    return ([ch for ch in cheers or [] if ch.get("from") not in muted],
            [k for k in knocks or [] if k[0] not in muted])


def set_muted(uid, on):
    """Mute or unmute, saved to the account. Main thread."""
    c = cfg()
    muted = [u for u in (c.get("muted") or []) if isinstance(u, str) and u != uid]
    if on:
        muted.append(uid)
    c["muted"] = muted
    save_cfg(c)
    if on:
        _pending_cheers[:] = [ch for ch in _pending_cheers if ch.get("from") != uid]
        _state["knocks"] = [k for k in _state["knocks"] if k[0] != uid]
        app.swap(c)  # a knock banner of theirs goes now


def row_menu(uid):
    """Right-click on a crewmate's name: Mute cheers / Unmute cheers, and
    Report…. Never on my own row."""
    entry = next((e for e in _state["entries"] or [] if e["user_id"] == uid), None)
    if entry is None or entry.get("you"):
        return
    from aqt.qt import QCursor, QMenu
    muted = uid in muted_uids(cfg())
    menu = QMenu(mw)
    mute = menu.addAction(_t("Unmute cheers") if muted else _t("Mute cheers"))
    mute.triggered.connect(lambda: _toggle_mute(uid, entry["name"], not muted))
    report = menu.addAction(_t("Report…"))
    report.triggered.connect(lambda: _report(uid, entry["name"]))
    menu.exec(QCursor.pos())


def _toggle_mute(uid, name, on):
    set_muted(uid, on)
    tooltip(_t("Muted {name}.", name=html.escape(name)) if on else _t("Unmuted {name}.", name=html.escape(name)))


def _report(uid, name):
    from .ui.report_dialog import ReportDialog
    dlg = ReportDialog(mw, name)
    if not dlg.exec() or not dlg.reason:
        return
    set_muted(uid, True)  # reporting also mutes
    cl = client()
    reason, note = dlg.reason, dlg.note

    def done(ok):
        tooltip(_t("Reported. {name} is muted.", name=html.escape(name)) if ok
                else _t("Couldn’t send the report. {name} is muted.", name=html.escape(name)))

    _bg(lambda: cl.report(uid, reason, note), done)


def streak_hits(old, now, marks, said=()):
    """The streak marks a crewmate reached with this refresh: [mark]. old: their streak as I last saw it
    this session (None: not seen yet), now: as it is. A mark is reached on the day the streak IS it, seen
    from below, once (said: the marks already announced for them this session). 3.11.3: it was any mark
    between old and now, and a streak sent low for a moment (their phone's reviews not on their computer
    yet, a new computer) then right again was every mark below it, reached all over again."""
    if not isinstance(old, int) or not isinstance(now, int) or isinstance(old, bool) or isinstance(now, bool):
        return []
    return [t for t in marks if old < t and now == t and t not in said]

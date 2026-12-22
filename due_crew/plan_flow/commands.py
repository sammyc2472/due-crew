"""Plans, the glue: the board's plan commands."""

import datetime
import html
import re

from aqt import mw
from aqt.utils import tooltip

from .. import app
from .. import plans as P
from ..words import t as _t
from ..app import _bg
from ..app import _state
from ..app import cfg
from ..app import client
from ..app import save_cfg
from ..errs import oops

from .lessons import _lesson_prune, _undo_ok, browse_opened, raise_limit, refresh_progress
from .state import _pcfg, _psave, _today, followed
from .morning import _state_cfg, post_seen, study_date, study_day, study_quiz, update_later, update_open
from .cards import aside, line_off, line_study, put_off
from .joys import joy_share, joy_x


# ---- board commands ----

def exam_answer(pid, mine):
    """3.9.9: the card's question about a plan's exam,
    answered. Make it mine sets my exam to it (Settings' own setexam: the
    one before is kept as my last, as ever) and remembers which plan it came
    from, so a move asks again; Not now only remembers it was asked. Either
    way it isn't asked again about that day. Main thread."""
    c = cfg()
    today = _state["labels"][0] if _state["labels"] else ""
    ask = P.exam_offer(followed(), c.get("exam_date"), today, c.get("exam_asked"), c.get("exam_from"))
    if not ask or ask["pid"] != str(pid):
        return  # answered already, or the plan moved on
    c = dict(c)
    c["exam_asked"] = dict(P.clean_exam_asked(c.get("exam_asked")), **{ask["pid"]: ask["day"]})
    if mine:
        from ..settings_model import change
        try:
            changed = change(["setexam", ask["day"]], c, today=datetime.date.fromisoformat(today) if today else None)
        except ValueError:
            changed = None
        c.update(changed or {})
        c["exam_from"] = {"pid": ask["pid"], "day": ask["day"]}
    save_cfg(c)
    if mine:
        tooltip(_t("Your exam: {day}.", day=P.day_said(ask["day"])))
    if app.swap:
        app.swap(c)


def _board():
    from .. import plan_board
    return plan_board


def _sync_now():
    try:
        mw.on_sync_button_clicked()  # Anki's own Sync, as its top bar's button
    except Exception:
        oops()


def _topic(run, arg, parts):
    """A topic of a date's (its sets' ids joined by -, its place in the list, -1 for none)."""
    run(arg, _ids(parts[3]), int(parts[4]) if parts[4].isdigit() else -1)


def _ids(text):
    return [x for x in text.split("-") if x]


def _catch_up(pid):
    """Due's Catch up…: Behind's sheet, as You › Plans has it; the old menu only where that has nothing."""
    if _board().view(pid) is not None:
        _board().behind(pid)
    else:
        catch_menu(pid)


def _jump(pid, day):
    if any(p.get("id") == pid for p in followed()):
        jump_to(pid, day)


def _turn_week(pid, step):
    """3.5.0: the Plans tab's week, back and on (0: this week again); not saved."""
    weeks = _state.setdefault("plan_week", {})
    _state.pop("plan_focus", None)  # moving on lets go of a jumped-to day
    weeks[pid] = 0 if step == "0" else max(-26, min(26, int(weeks.get(pid, 0)) + (1 if step == "next" else -1)))
    app.swap(cfg())


def _pick_plan(pid):
    """Round five, pick 3: the plan You › Plans shows, with two or more (this computer's)."""
    c = cfg()
    c["plan_pick"] = pid
    _state.pop("plan_focus", None)  # another plan lets go of a jumped-to day
    save_cfg(c)
    app.swap(c)


def _resume_plan(pid):
    p = next((x for x in followed() if x["id"] == pid), None)
    if p:
        back(pid) if p.get("since") else set_paused(pid, False)


def _look_at_offer(pid):
    offer = next((o for o in client().session.get("plan_offers") or [] if o.get("id") == pid), None)
    if offer:
        open_follow(code=offer.get("code") or "")


def _keep_answer(change):
    """A line answered, kept in plans.json and drawn."""
    pc = _pcfg()
    change(pc)
    _psave(pc)
    app.swap(cfg())


def _aside_seen(pid):
    st = _state_cfg().get(pid)
    p = next((x for x in followed() if x.get("id") == pid), None)
    if st and p:
        _keep_answer(lambda pc: pc.setdefault("aside_ok", {}).update({pid: aside(p, st)[:2]}))


def _offer_away(pid):
    _keep_answer(lambda pc: pc.update(plan_offers_dismissed=(list(pc.get("plan_offers_dismissed") or []) + [pid])[-50:]))


_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_YES_NO = ("yes", "no")

# a command: (how many values it needs after its name, the first never empty; a check on (its first value, parts)
# or None; what it does with them). As glue/table.py's BOARD_CMDS. A name here goes in uses.py's table too.
PLAN_CMDS = {
    # the morning, and what it opened
    "planundo": (0, None, lambda a, p: undo_morning()),
    "plannottoday": (0, None, lambda a, p: undo_morning(put_off_too=True)),
    "plansync": (0, None, lambda a, p: _sync_now()),
    "planopened": (2, None, lambda a, p: browse_opened(a, p[3])),  # 3.8.1: a date on the morning's line
    "planputback": (1, None, lambda a, p: open_put_off(a)),
    # a date's cards
    "plannow": (2, None, lambda a, p: open_date(a, p[3])),
    "planbrowse": (2, None, lambda a, p: browse_date(a, p[3])),
    "planleft": (1, None, lambda a, p: browse_left(a, _ids(p[3] if len(p) > 3 else ""))),
    "plantopic": (3, None, lambda a, p: _topic(browse_topic, a, p)),
    "plantopicstudy": (3, None, lambda a, p: _topic(study_topic, a, p)),  # 3.9.5: a topic on Today, as a deck of its own
    "planleech": (2, None, lambda a, p: browse_leeches(a, p[3])),  # 3.8.1: a date's leeches, which stay shut
    "plantags": (1, None, lambda a, p: browse_tags(a)),  # 3.8.0: the plan's tags, in Browse
    # studying
    "planstudy": (1, None, lambda a, p: study(a)),
    "planstudyday": (2, None, lambda a, p: study_day(a, p[3])),  # 3.9.6: a day's Study in You › Plans' week
    "planstudydate": (2, None, lambda a, p: study_date(a, p[3])),
    "planquiz": (2, None, lambda a, p: study_quiz(a, p[3])),  # 3.8.1: Study for a quiz
    "planlimit": (1, None, lambda a, p: raise_limit(a)),
    # my days: a date moved or skipped, all of them pushed back
    "planmove": (2, None, lambda a, p: move_menu(a, p[3])),
    "planmoveback": (2, None, lambda a, p: move_date(a, p[3], 0)),
    "planmoveto": (3, lambda a, p: p[4].isdigit(), lambda a, p: load_move(a, p[3], int(p[4]))),  # 3.9.9: the load view's Move
    "planreset": (1, None, lambda a, p: reset_days(a)),
    "planskip": (2, None, lambda a, p: set_skip(a, p[3], True)),
    "planunskip": (2, None, lambda a, p: set_skip(a, p[3], False)),
    "planshift": (1, None, lambda a, p: set_shift(a)),
    "planpush": (1, None, lambda a, p: push_back(a)),
    "planresume": (1, None, lambda a, p: _resume_plan(a)),
    # behind, and catching up (3.9.10: a row's Study, and the line off)
    "plancatch": (1, None, lambda a, p: _catch_up(a)),
    "planbehind": (1, None, lambda a, p: _board().behind(a)),  # You › Plans' Behind…, the sheet
    "planunslide": (1, None, lambda a, p: _board().unslide(a)),  # the card's Undo after Slide, the same day
    "plancatchstop": (1, None, lambda a, p: stop_catch(a)),
    "planspread": (1, None, lambda a, p: set_catch(a, "spread")),
    "planleave": (1, None, lambda a, p: set_catch(a, "leave")),
    "planlinestudy": (2, None, lambda a, p: line_study(a, p[3])),
    "planlineoff": (1, None, lambda a, p: line_off(a)),
    # at my own pace (3.8.0): Open, Open and study, Undo, Put back
    "planown": (1, None, lambda a, p: set_own(a, p[3] if len(p) > 3 and p[3] in ("ready", "next") else "")),
    "planby": (1, None, lambda a, p: set_by(a, p[3] if len(p) > 3 else "")),
    # 3.8.1: with a date after "Then", that one, opened ahead of the rest
    "planpaceopen": (1, None, lambda a, p: open_next(a, uid=p[3]) if len(p) > 3 and p[3] else open_next(a)),
    "planpacestudy": (1, None, lambda a, p: open_next(a, study=True, uid=(p[3] if len(p) > 3 and p[3] else None))),
    "planpaceundo": (1, None, lambda a, p: own_undo(a)),
    "planpaceback": (1, None, lambda a, p: put_back_own(a)),
    # You › Plans: where it's turned to, which plan
    "planjump": (2, lambda a, p: _DAY.fullmatch(p[3]), lambda a, p: _jump(a, p[3])),  # 3.9.6: a set's segment on the path
    "planweek": (2, None, lambda a, p: _turn_week(a, p[3])),
    "planpick": (1, lambda a, p: _ID.fullmatch(a), lambda a, p: _pick_plan(a)),
    "planmenu": (1, None, lambda a, p: plan_menu(a)),
    "plansched": (1, None, lambda a, p: open_schedule(a)),
    "plandeck": (1, None, lambda a, p: change_deck(a)),
    # following one, making one
    "planfollowcode": (0, None, lambda a, p: _board().follow(a)),  # the empty tab's box: a plan's code or its link
    "planlook": (1, None, lambda a, p: _look_at_offer(a)),
    "planinvite": (2, lambda a, p: p[3] in _YES_NO, lambda a, p: answer_invite(a, p[3] == "yes")),  # 3.8.1: co-write it, or keep it
    "planopennew": (0, None, lambda a, p: _board().open_new(a)),  # Make a plan; Plan the way there, finishing by my exam's day
    "planmake": (0, None, lambda a, p: _planner_flow().open_new()),  # round five: one New plan
    "planstart": (0, None, lambda a, p: _planner_flow().open_new()),
    "plannew": (0, None, lambda a, p: new_plan_menu()),  # 3.9.3: You › Plans' New plan ▾
    "planyours": (0, None, lambda a, p: open_yours(a if _ID.fullmatch(a) else None)),  # 3.9.3: on a plan when the click names one
    "planlibrary": (0, None, lambda a, p: open_site("/library")),
    "plansite": (1, lambda a, p: _ID.fullmatch(a), lambda a, p: open_site(f"/plans/{a}")),  # an id, nothing else: the link carries a sign-in token
    # what a card says once, and its answers
    "planexam": (2, lambda a, p: a in _YES_NO, lambda a, p: exam_answer(p[3], a == "yes")),  # 3.9.9: a plan's exam, mine or not now
    "planjoyx": (2, None, lambda a, p: joy_x(a, p[3])),  # 3.9.6: × on a milestone's line
    "planjoyshare": (2, None, lambda a, p: joy_share(a, p[3])),  # 3.9.6: Share on a joy's line, or the finish's banner
    "plantagsok": (1, None, lambda a, p: tags_seen(a)),
    "planok": (1, None, lambda a, p: seen_change(a)),
    "planupdopen": (1, None, lambda a, p: update_open(a)),  # 3.7.3: an update's Open, and its Not today
    "planupdlater": (1, None, lambda a, p: update_later(a)),
    "planpostok": (1, None, lambda a, p: post_seen(a)),  # 3.7.3: the authors' post, read
    "planasideok": (1, None, lambda a, p: _aside_seen(a)),
    "planidsok": (1, None, lambda a, p: _keep_answer(lambda pc: pc.setdefault("fallback_ok", {}).update({a: True}))),
    "planofferx": (1, None, lambda a, p: _offer_away(a)),
}


def on_message(cmd, parts):
    """duecrew:plan* from the board. True when handled."""
    if cmd.startswith("planteam"):
        from .. import team_flow  # 3.7.3: the plan's squad
        return team_flow.on_message(cmd, parts)
    need, ok, run = PLAN_CMDS.get(cmd, (0, None, None))
    arg = parts[2] if len(parts) > 2 else ""
    if run is None or (need and not arg) or len(parts) < 2 + need or (ok and not ok(arg, parts)):
        return False
    run(arg, parts)
    return True


def answer_invite(pid, yes):
    """3.8.1: Yes or No to an invite on the board (to co-write a plan, or to
    keep one its owner hands me): one request, on the click. A yes makes me
    one of its authors: Browse's items at once, its tags on my notes when the
    plan next arrives (the refresh's stamp moved with the answer)."""
    cl = client()
    inv = next((x for x in cl.session.get("plan_invites") or [] if x.get("id") == pid), None)
    if inv is None or not cl.signed_in:
        return
    gen = app.generation

    def done(res):
        if gen != app.generation:
            return  # another profile or account since
        _got, status = res if res else (None, 0)
        name = html.escape(inv.get("name") or _t("the plan"))
        if status == 404:
            tooltip(_t("That invite to {name} was taken back.", name=name))
        elif status != 200:
            tooltip(_t("Couldn’t reach Due Crew. Check your connection.") if not status else _t("That didn’t go through. Try again later."))
        elif yes:
            tooltip(_t("{name} is yours now.", name=name) if inv.get("kind") == "owner" else _t("You co-write {name} now.", name=name))
        app.swap(cfg())

    _bg(lambda: cl.answer_plan_invite(pid, yes), done)


def undo_morning(put_off_too=False):
    """The board's Undo: Anki's own undo, only while the step is its latest.
    The card and the numbers follow once the undo has happened, and only
    if it did. G2, Not today (put_off_too): the dates it opened open again
    on tomorrow's morning."""
    opened = _pcfg().get("plans_opened") or {}
    if not _undo_ok(opened.get("label")):
        tooltip(_t("Anki has done something since. Use Edit › Undo."))
        app.swap(cfg())
        return

    def done(_out=None):
        # Undo: the units stay marked as applied, the next morning won't open them again;
        # Not today: they open on tomorrow's. A date opened in slices (an even
        # date, a 3.2 schedule) has no "won't open again": its next morning
        # opens what its schedule says is due, so plain Undo leaves it to that
        # (3.7.2; before, a window's last day stayed applied and its cards shut)
        pc = _pcfg()
        state = _state_cfg(pc)
        if put_off_too:
            for pid, uids in (opened.get("units") or {}).items():
                if pid in state:
                    # 3.8.1: at my own pace, each date back as it was (`was`)
                    put_off(state[pid], uids, _today(), was=(opened.get("was") or {}).get(pid))
        else:
            for pid, uids in (opened.get("spread") or {}).items():
                for uid in uids if pid in state else ():
                    (state[pid].get("applied") or {}).pop(uid, None)
                    (state[pid].get("src") or {}).pop(uid, None)
        if mw.col:
            _lesson_prune(mw.col, state)  # Today's lesson, B: the undo took the decks it built
        pc["plans"] = state
        pc["plans_opened"] = {}
        _psave(pc)
        try:
            mw.update_undo_actions()
        except Exception:
            pass
        refresh_progress()
        app.swap(cfg())

    try:
        from aqt.operations import CollectionOp
    except ImportError:
        CollectionOp = None
    if CollectionOp is not None:
        CollectionOp(mw, lambda col: col.undo()).success(done).run_in_background()
        return
    try:
        mw.undo()  # an Anki without CollectionOp: undo runs here, now
    except Exception:
        oops()
        return
    done()


# Names of the parts after this one. The package sets them as each of those parts loads
# (an import here would load a later part before the ones between).
_LATER = ("_planner_flow", "back", "browse_date", "browse_leeches", "browse_left", "browse_tags",
          "browse_topic", "catch_menu", "change_deck", "jump_to", "load_move", "move_date", "move_menu",
          "new_plan_menu", "open_date", "open_follow", "open_next", "open_put_off", "open_schedule",
          "open_site", "open_yours", "own_undo", "plan_menu", "push_back", "put_back_own", "reset_days",
          "seen_change", "set_catch", "set_paused", "set_shift", "set_skip", "stop_catch", "study",
          "study_topic", "tags_seen", "set_own", "set_by")
set_own = set_by = None
_planner_flow = back = browse_date = browse_leeches = browse_left = browse_tags = None
browse_topic = catch_menu = change_deck = jump_to = load_move = move_date = None
move_menu = new_plan_menu = open_date = open_follow = open_next = open_put_off = None
open_schedule = open_site = open_yours = own_undo = plan_menu = push_back = None
put_back_own = reset_days = seen_change = set_catch = set_paused = set_shift = None
set_skip = stop_catch = study = study_topic = tags_seen = None

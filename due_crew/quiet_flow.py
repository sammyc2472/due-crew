"""3.11.3, Quiet review: the glue for quiet.py, and the session rail beside it.

On only when its switch is (`quiet`, off by default) and I'm reviewing; everything it does is undone as
the review ends or the switch goes off: the top bar shown again, the bottom bar's look taken off, the
line off the card's page, the rail gone and the window's margin back. Main thread throughout; nothing
here makes a request."""

import sys

from aqt import mw

from . import quiet
from .app import _state, cfg
from .backend.shapes import live_now
from .errs import oops


class _Run:
    """What this review holds."""
    on = False          # the quiet look is up
    done = 0            # cards answered since I sat down
    rail = None         # ui.rail.Rail, while it's up
    margins = None      # the window's own margins, to put back
    ground = None       # the card's ground, as the bottom bar last took it


def wanted():
    return bool(cfg().get("quiet", False))


def active():
    """Whether the review screen is quiet now (rooms.py asks: with the top bar away, its chip goes below)."""
    return wanted() and mw.state == "review"


def rail_on():
    return active() and bool(cfg().get("quiet_rail", False))


def _accent():
    from .board import accent_pair
    return accent_pair(cfg().get("accent"))


def _counts():
    """What's left in this sitting as Anki's own counts say: (which of the three the card up now is,
    (new, learning, reviews)); None when it doesn't say."""
    try:
        idx, counts = mw.reviewer._v3.counts()
        return int(idx), tuple(int(n) for n in counts[:3])
    except Exception:
        return None


def _left():
    got = _counts()
    return sum(got[1]) if got else None


def _shown():
    """Whether Anki shows the remaining counts at all (its own preference): off, the rail has none either."""
    try:
        return bool(mw.col.conf.get("dueCounts", True))
    except Exception:
        return True


def _top():
    return getattr(getattr(mw, "toolbar", None), "web", None)


def _bottom():
    return getattr(getattr(mw.reviewer, "bottom", None), "web", None) if getattr(mw, "reviewer", None) else None


def _patch():
    """Anki puts its top bar away while reviewing when its own setting says so, and brings it back as the
    pointer leaves the card (main.py's eventFilter, toolbar.py's hide_if_allowed). Quiet review asks the
    same of it: while it's on, the profile says "hide the top bar, always". Once a profile; an Anki with
    no such setting (before 23.10) keeps its bar."""
    pm = mw.pm
    if getattr(pm, "_dc_quiet", False) or not (hasattr(pm, "hide_top_bar") and hasattr(pm, "top_bar_hide_mode")):
        return
    try:
        from aqt.toolbar import HideMode
    except Exception:
        return
    hide, mode = pm.hide_top_bar, pm.top_bar_hide_mode
    pm.hide_top_bar = lambda: True if active() else hide()
    pm.top_bar_hide_mode = lambda: HideMode.ALWAYS if active() else mode()
    pm._dc_quiet = True


def _hide_top():
    top = getattr(mw, "toolbarWeb", None)
    if top is not None and hasattr(top, "hide_if_allowed") and getattr(mw.pm, "_dc_quiet", False):
        top.hide_if_allowed()


def _draw():
    """The quiet look, as things stand (run at every question and answer: each part is put once)."""
    bottom, web = _bottom(), getattr(mw.reviewer, "web", None)
    _patch()
    if not _Run.on:
        _Run.on = True
        _hide_top()  # switched on mid-review: now, not at the pointer's next move
    if bottom is not None:
        bottom.eval(quiet.bar_js(True, _accent()))
    if web is not None and bottom is not None:
        # the card's own ground under the answers (asked of its page; set only when it changes)
        def ground(colour, bar=bottom):
            if colour != _Run.ground and _Run.on:
                _Run.ground = colour
                try:
                    bar.eval(quiet.ground_js(colour))
                except Exception:
                    pass
        web.evalWithCallback("getComputedStyle(document.body).backgroundColor", ground)
    left = _left()
    if web is not None:
        web.eval(quiet.card_js(quiet.progress(_Run.done, left) if left is not None else 0.0, _accent()))
    _rail(left)


def _rail(left=None):
    """The session rail: up while Quiet review and its own switch are on, gone otherwise."""
    if not rail_on():
        _rail_off()
        return
    from . import rooms, room_model
    try:
        if _Run.rail is None:
            from .ui.rail import WIDTH, Rail
            lay = mw.centralWidget().layout()
            m = lay.contentsMargins()
            _Run.margins = (m.left(), m.top(), m.right(), m.bottom())
            side = "right" if cfg().get("room_chip_side", "right") == "left" else "left"  # the chip's panes open at the other end
            lay.setContentsMargins(m.left() + (WIDTH if side == "left" else 0), m.top(), m.right() + (WIDTH if side == "right" else 0), m.bottom())
            _Run.rail = Rail(mw.centralWidget(), side, lambda: rooms.on_message("roomcard" if rooms.my_room() else "room15", ["duecrew", "room"]))
            _Run.rail.open()
        room = rooms.my_room()
        ph = room_model.phase(room) if room else None
        _Run.rail.show_state(clock=({"left": ph["left"], "total": ph.get("total") or 0, "state": ph["state"]} if ph and ph["state"] != "done" else None),
                             counts=(_counts() or (None, None))[1] if _shown() else None, at=(_counts() or (None, None))[0],
                             crew=_studying())
    except Exception:
        oops()


def _studying():
    """Crewmates studying now: [(first name, their Pip's SVG or None)], three at most."""
    out = []
    sev_on = cfg().get("sev", True)
    for e in _state["entries"] or []:
        if e.get("you") or e.get("paused") or not live_now(e.get("live_until")):
            continue
        svg = None
        if sev_on:
            from .cards import _still
            svg = _still(e["user_id"], "focus")
        out.append((str(e.get("name") or "?").split(" ")[0], svg))
    return out[:3]


def _rail_off():
    rail, _Run.rail = _Run.rail, None
    if rail is not None:
        try:
            rail.close()
        except Exception:
            pass
    if _Run.margins is not None:
        try:
            mw.centralWidget().layout().setContentsMargins(*_Run.margins)
        except Exception:
            pass
        _Run.margins = None


def _undo():
    """Everything put back as Anki had it."""
    was, _Run.on, _Run.ground = _Run.on, False, None
    _rail_off()
    if not was:
        return
    try:
        top, bottom = _top(), _bottom()
        if top is not None and mw.state == "review":
            top.show()  # the switch went off mid-review; leaving the review, Anki shows it itself
        if bottom is not None:
            bottom.eval(quiet.bar_js(False))
        web = getattr(getattr(mw, "reviewer", None), "web", None)
        if web is not None and mw.state == "review":
            web.eval(quiet.card_js(None))
    except Exception:
        oops()


def apply(*_args):
    """A card shown (question or answer), the switch flipped, or the screen changed: as it should be now."""
    try:
        if active():
            _draw()
        else:
            _undo()
    except Exception:
        oops()


def on_state(new, old):
    if new == "review" and old != "review":
        _Run.done = 0
    apply()


def on_answered(*_args):
    _Run.done += 1


def switched():
    """Settings: Quiet review or its rail went on or off. The Fifteen's chip moves with the top bar."""
    apply()
    rooms = sys.modules.get(__package__ + ".rooms")
    if rooms is not None and mw.state == "review":
        try:
            rooms.refresh_widgets()
        except Exception:
            oops()


def reset():
    """The profile closing: nothing of this review is left."""
    _undo()
    _Run.done = 0

"""3.11.3, Quiet review: the glue for quiet.py.

On only when its switch is (`quiet`, off by default) and I'm reviewing; everything it does is undone as
the review ends or the switch goes off: the top bar shown again, the bottom bar's look taken off, the
line and the pill off the card's page. Main thread throughout; nothing
here makes a request."""

import sys

from aqt import mw

from . import quiet
from .app import cfg
from .errs import oops


class _Run:
    """What this review holds."""
    on = False          # the quiet look is up
    done = 0            # cards answered since I sat down
    ground = None       # the card's ground, as the bottom bar last took it


def wanted():
    return bool(cfg().get("quiet", False))


def active():
    """Whether the review screen is quiet now (rooms.py asks: with the top bar away, its chip goes below)."""
    return wanted() and mw.state == "review"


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


def _clock():
    """A Fifteen (or a room) in a round or a break: the line is its clock. None otherwise."""
    try:
        import time
        from . import rooms, room_model
        from .words import t as _t
        room = rooms.my_room()
        ph = room_model.phase(room) if room else None
        if not ph or ph["state"] not in ("round", "break"):
            return None
        return {"end": int(time.time() * 1000 + float(ph["left"]) * 1000), "total": float(ph.get("total") or 0),
                "brk": ph["state"] == "break", "say": _t("{n} min left")}
    except Exception:
        return None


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
    got = _counts() if _shown() else None
    left = _left()
    if web is not None:
        from .words import t as _t
        web.eval(quiet.card_js(quiet.progress(_Run.done, left) if left is not None else 0.0, _accent(),
                               counts=got[1] if got else None, at=got[0] if got else None,
                               mode=quiet.counts_mode(cfg().get("quiet_counts")), names=[_t(n) for n in quiet.COUNT_NAMES],
                               clock=_clock()))


def _undo():
    """Everything put back as Anki had it."""
    was, _Run.on, _Run.ground = _Run.on, False, None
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
    """Settings: Quiet review went on or off, or its counts moved. The Fifteen's chip moves with the top bar."""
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

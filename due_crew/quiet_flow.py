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
    done = 0            # answers given today in this deck (what the line's left end is)
    ground = None       # the card's ground, as the bottom bar last took it
    low = None          # set while the bottom bar floats (out of Anki's layout)
    pill = None         # where the answers' capsule stands in the bar's page: (left, top, width, height), widget px
    watch = None        # the filter that keeps the floating bars in place
    placing = False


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


def _done_today():
    """Answers given today (my Anki day) on this deck's cards: the line starts where I left off, however
    many times I sit down."""
    try:
        from anki.utils import ids2str
        col = mw.col
        dids = ids2str(col.decks.deck_and_child_ids(col.decks.get_current_id()))
        since = (int(col.sched.day_cutoff) - 86400) * 1000
        return int(col.db.scalar("select count() from revlog r join cards c on c.id = r.cid where r.id > ? and r.ease > 0 "
                                 "and (c.did in %s or c.odid in %s)" % (dids, dids), since) or 0)
    except Exception:
        return 0


# While the review is quiet the card's page is the whole window but for the answers: Anki's top bar, put
# away, gives up its room (and takes it back while it's out: it never lies over the card), and the bottom
# bar, drawn as one capsule, floats over the foot of the page, as wide as the capsule and cut to its
# shape, so a Pip comes up from the window's foot beside it. Both are Anki's own widgets; the bottom one
# is taken out of Anki's layout and put back last, where Anki has it.
def _bars():
    return getattr(mw, "toolbarWeb", None), getattr(mw, "bottomWeb", None)


def _host():
    return getattr(getattr(mw, "form", None), "centralwidget", None)


def _top_patch(top):
    """Anki's hide and show of the top bar, with the widget's room given up and taken back with it."""
    if getattr(top, "_dc_quiet", False):
        return
    from aqt.qt import QWidget
    kind = type(top)

    def hide():
        kind.hide(top)
        if _Run.on:
            QWidget.setVisible(top, False)

    def show():
        if _Run.on and _Run.low is not None and mw.state == "review" and _on_answers():
            return  # the pointer went to the answers, not for the bar: it stays away
        kind.show(top)
        QWidget.setVisible(top, True)
    top.hide, top.show, top._dc_quiet = hide, show, True


def _on_answers():
    """Whether the pointer is over the floating answers."""
    try:
        from aqt.qt import QCursor
        bottom = _bars()[1]
        return bottom.rect().contains(bottom.mapFromGlobal(QCursor.pos()))
    except Exception:
        return False


def _watch():
    if _Run.watch is None:
        from aqt.qt import QEvent, QObject

        class Watch(QObject):
            def eventFilter(self, obj, evt):
                if evt.type() == QEvent.Type.Resize and _Run.low is not None:
                    _place()
                return False
        _Run.watch = Watch(mw)
        for w in (_host(), _bars()[1]):
            if w is not None:
                w.installEventFilter(_Run.watch)


def _low_wanted():
    host = _host()
    try:
        if mw.pm.hide_bottom_bar():
            return False  # Anki folds its bottom bar away itself: left to it
    except Exception:
        pass
    return host is not None and _Run.pill is not None and quiet.floats(host.width(), _Run.pill[2])


def _float():
    """The bottom bar out of Anki's layout (once) or back in it, as the window has room; and where it stands."""
    top, bottom = _bars()
    host, lay = _host(), getattr(mw, "mainLayout", None)
    if host is None or lay is None or top is None or bottom is None:
        return
    _watch()
    _top_patch(top)
    if getattr(top, "hidden", False) and top.isVisible():
        top.hide()
    want = _low_wanted()
    if want and _Run.low is None and lay.indexOf(bottom) >= 0:
        _Run.low = True
        lay.removeWidget(bottom)
    elif not want and _Run.low is not None:
        _Run.low = None
        bottom.clearMask()
        _back(lay, bottom, last=True)
    _place()


def _place():
    if _Run.placing or _Run.low is None or _Run.pill is None:
        return
    _Run.placing = True
    try:
        from aqt.qt import QPainterPath, QRect, QRectF, QRegion
        bottom, host = _bars()[1], _host()
        left, up, wide, tall = _Run.pill
        w, h = int(wide) + quiet.PILL_ROOM, bottom.height()
        # the capsule's foot stands where the counts' pill does, a little off the window's edge
        at = QRect((host.width() - w) // 2, host.height() - int(up + tall) - quiet.PILL_FOOT, w, h)
        if bottom.geometry() != at:
            bottom.setGeometry(at)
        # cut to the capsule (a hair wider, so its own smooth edge is whole): nothing square lies over the card
        shape = QPainterPath()
        shape.addRoundedRect(QRectF((w - wide) / 2.0 - 1, up - 1, wide + 2, tall + 2), tall / 2.0 + 1, tall / 2.0 + 1)
        bottom.setMask(QRegion(shape.toFillPolygon().toPolygon()))
        bottom.raise_()
    except Exception:
        oops()
    finally:
        _Run.placing = False


def _measure(bottom):
    """Ask the bar's page where its capsule stands; the widget takes its width and shape. The capsule keeps
    the widest it has been this review (its four answers), so it doesn't jump between question and answer."""
    def got(box, bar=bottom):
        try:
            if not _Run.on or not box or len(box) < 4:
                return
            zoom = float(bar.zoomFactor() or 1)
            left, up, wide, tall = (float(n) * zoom for n in box[:4])
            was = _Run.pill
            wide = max(wide, was[2] if was else 0)
            _Run.pill = (left, up, wide, tall)
            if was is None or abs(was[2] - wide) > 0.5 or abs(was[3] - tall) > 0.5 or abs(was[1] - up) > 0.5:
                bar.eval(quiet.bar_js(True, _accent(), wide=wide / zoom))
                _float()
                _redraw_card()
        except Exception:
            oops()
    bottom.evalWithCallback(quiet.PILL_JS, got)


def _back(lay, bar, last):
    """A bar into Anki's layout where Anki has it: the top one first, the bottom one last, whatever else
    stands there (never by a remembered place: another add-on may have moved things since). Once."""
    if lay.indexOf(bar) >= 0:
        lay.removeWidget(bar)
    lay.insertWidget(lay.count() if last else 0, bar)


def _land():
    """The bars as Anki has them: the bottom one last in its layout and whole, the top one there to see."""
    top, bottom = _bars()
    lay = getattr(mw, "mainLayout", None)
    _Run.low, _Run.pill = None, None
    if lay is None:
        return
    if bottom is not None:
        bottom.clearMask()
        if lay.indexOf(bottom) != lay.count() - 1:
            _back(lay, bottom, last=True)
    if top is not None:
        from aqt.qt import QWidget
        if lay.indexOf(top) != 0:
            _back(lay, top, last=False)
        if not top.isVisible():
            QWidget.setVisible(top, True)
            type(top).show(top)  # Anki's own show: nothing of "put away" is left on its page


def _pad():
    """How much of the card's foot the floating answers cover."""
    bottom = _bars()[1]
    if _Run.low is None or _Run.pill is None or bottom is None:
        return 0
    return int(_Run.pill[3]) + 2 * quiet.PILL_FOOT


def _draw():
    """The quiet look, as things stand (run at every question and answer: each part is put once)."""
    bottom, web = _bottom(), getattr(mw.reviewer, "web", None)
    _patch()
    if not _Run.on:
        _Run.on = True
        _hide_top()  # switched on mid-review: now, not at the pointer's next move
    _float()
    if bottom is not None:
        bottom.eval(quiet.bar_js(True, _accent(), wide=(_Run.pill[2] / float(bottom.zoomFactor() or 1)) if _Run.pill else 0))
        _measure(bottom)
    if web is not None and bottom is not None:
        # the card's own ground under the answers (asked of its page)
        # (said again at every card: Anki loads the bar's page afresh after an edit or an undo, and it must
        # never stand on Anki's own ground once it floats over the card)
        def ground(colour, bar=bottom):
            if _Run.on:
                _Run.ground = colour
                try:
                    bar.eval(quiet.ground_js(colour))
                except Exception:
                    pass
        web.evalWithCallback("getComputedStyle(document.body).backgroundColor", ground)
    _redraw_card()


def _redraw_card():
    """The card's page: the line, what's left, and the room it leaves the floating answers."""
    web = getattr(mw.reviewer, "web", None)
    got = _counts() if _shown() else None
    left = _left()
    if web is not None:
        from .words import t as _t
        web.eval(quiet.card_js(quiet.progress(_Run.done, left) if left is not None else 0.0, _accent(),
                               counts=got[1] if got else None, at=got[0] if got else None,
                               mode=quiet.counts_mode(cfg().get("quiet_counts")), names=[_t(n) for n in quiet.COUNT_NAMES],
                               clock=_clock(), pad=_pad()))


def _undo():
    """Everything put back as Anki had it."""
    was, _Run.on, _Run.ground = _Run.on, False, None
    try:
        if was or _Run.low is not None:
            _land()
    except Exception:
        oops()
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
        _Run.done = _done_today()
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

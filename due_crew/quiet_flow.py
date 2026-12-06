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
    inset = None        # how much of the floating bottom bar's left is room (its page was last told)
    high = None         # set while the top bar floats: it slides over the page, the card's words stepping down
    tall = None         # how tall the floating bar was when the card's page last drew its strip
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


# While the review is quiet the card's page is the whole window, and both of Anki's bars float over it,
# out of Anki's layout (put back as Anki has them: top first, bottom last). The top bar, put away, is
# gone; when it comes out it slides down over the page and the card's own words step down from under it
# at the same pace (nothing is resized as it goes), and back up as it leaves. The bottom bar stands over
# the middle of the page's foot, the card's colour, a corner each side left free; the page draws the rest
# of its strip itself (quiet.card_js, pad), so it reads as one whole bar and a Pip comes up from the
# window's foot in front of it.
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
            _slide(top, False)

    def show():
        if _Run.on and _Run.low is not None and mw.state == "review" and _on_answers():
            return  # the pointer went to the answers, not for the bar: it stays away
        kind.show(top)
        if _Run.on:
            _slide(top, True)
        else:
            _settle(top)
            QWidget.setVisible(top, True)
    top.hide, top.show, top._dc_quiet = hide, show, True


SLIDE_MS = 260


def _tall(top):
    """The top bar's own height (Anki measures its page), kept from when it was last whole."""
    h = int(getattr(top, "web_height", 0) or 0)
    if h <= 0 and top.isVisible():
        h = top.height()
    if h > 0:
        top._dc_tall = h
    return int(getattr(top, "_dc_tall", 0) or 0)


def _still():
    try:
        return bool(mw.pm.reduce_motion())
    except Exception:
        return False


def _settle(top):
    """Any slide stopped, the bar its whole height again."""
    anim, top._dc_anim = getattr(top, "_dc_anim", None), None
    if anim is not None:
        try:
            anim.stop()
        except Exception:
            pass
    h = _tall(top)
    if h > 0:
        top.setFixedHeight(h)


def _page_top(px):
    """The card's words step down from under the bar (px of the window; 0: back up), at the bar's own pace."""
    web = getattr(getattr(mw, "reviewer", None), "web", None)
    if web is not None and mw.state == "review":
        web.eval(quiet.top_js(px / float(web.zoomFactor() or 1), SLIDE_MS, _still()))


def _slide(top, out):
    """The top bar comes down over the card's page, or goes back up, sliding (at once with Reduce motion),
    and the card's words step down or up with it (_page_top). The bar is only moved and the page only told:
    neither is resized as it goes, which is what stuttered when the bar's room was taken and given frame by
    frame."""
    from aqt.qt import QByteArray, QEasingCurve, QPoint, QPropertyAnimation, QWidget
    h, host = _tall(top), _host()
    old, top._dc_anim = getattr(top, "_dc_anim", None), None
    if old is not None:
        old.stop()
    if h <= 0 or host is None or _Run.high is None:
        QWidget.setVisible(top, out)  # (in Anki's layout still: its room goes and comes with it)
        return
    top.setFixedHeight(h)
    if out:
        if not top.isVisible():
            top.setGeometry(0, -h, host.width(), h)
            QWidget.setVisible(top, True)
        top.raise_()
    elif not top.isVisible():
        _page_top(0)
        return
    end = QPoint(0, 0 if out else -h)
    _page_top(h if out else 0)

    def done():
        if not out:
            QWidget.setVisible(top, False)
    if _still():
        top.move(end)
        done()
        return
    anim = QPropertyAnimation(top, QByteArray(b"pos"), top)
    anim.setDuration(SLIDE_MS)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.setStartValue(top.pos())
    anim.setEndValue(end)

    def finished():
        if getattr(top, "_dc_anim", None) is anim:
            top._dc_anim = None
            done()
    anim.finished.connect(finished)
    top._dc_anim = anim
    anim.start()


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
                if evt.type() == QEvent.Type.Resize and (_Run.low is not None or _Run.high is not None):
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
    return host is not None and quiet.bar_width(host.width()) is not None


def _float():
    """The bars out of Anki's layout (each once), the bottom one only while the window has room; and where
    they stand."""
    top, bottom = _bars()
    host, lay = _host(), getattr(mw, "mainLayout", None)
    if host is None or lay is None or top is None or bottom is None:
        return
    _watch()
    _top_patch(top)
    if _Run.high is None and lay.indexOf(top) >= 0:
        _tall(top)
        _Run.high = True
        lay.removeWidget(top)
        if getattr(top, "hidden", False):
            from aqt.qt import QWidget
            QWidget.setVisible(top, False)
            _page_top(0)
        else:
            top.setGeometry(0, 0, host.width(), top.height())  # out as the review begins: over the page, its words below
            top.raise_()
            _page_top(top.height())
    elif getattr(top, "hidden", False) and top.isVisible() and getattr(top, "_dc_anim", None) is None:
        top.hide()
    want = _low_wanted()
    if want and _Run.low is None and lay.indexOf(bottom) >= 0:
        _Run.low = True
        lay.removeWidget(bottom)
    elif not want and _Run.low is not None:
        _Run.low, _Run.inset = None, None
        bottom.eval("document.body.style.removeProperty('--dc-quiet-inset');if(window.dcQuietFit){window.dcQuietFit();}")
        _back(lay, bottom, last=True)
    _place()


def _place():
    if _Run.placing:
        return
    _Run.placing = True
    try:
        from aqt.qt import QRect
        top, bottom = _bars()
        host = _host()
        if _Run.high is not None and top.isVisible() and top.width() != host.width():
            top.resize(host.width(), top.height())
        if _Run.low is not None:
            x, w, inset = quiet.bar_box(host.width()) or (0, host.width(), 0)
            h = bottom.height()
            at = QRect(x, host.height() - h, w, h)
            if bottom.geometry() != at or inset != _Run.inset:
                bottom.setGeometry(at)
                _Run.inset = inset  # the bar's words stay centred in the window: its page is told how much of it is room
                bottom.eval("document.body.style.setProperty('--dc-quiet-inset', '%gpx');if(window.dcQuietFit){window.dcQuietFit();}"
                            % (inset / float(bottom.zoomFactor() or 1)))
                if _Run.on and h != _Run.tall:
                    _Run.tall = h
                    _redraw_card()  # the strip under it is as tall as it is
                _ask_ground()  # and a picture behind it is set by where it stands
            bottom.raise_()
        if _Run.high is not None and top.isVisible():
            top.raise_()
    except Exception:
        oops()
    finally:
        _Run.placing = False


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
    _Run.low, _Run.tall, _Run.high, _Run.inset = None, None, None, None
    if lay is None:
        return
    if bottom is not None and lay.indexOf(bottom) != lay.count() - 1:
        _back(lay, bottom, last=True)
    if top is not None:
        from aqt.qt import QWidget
        if lay.indexOf(top) != 0:
            _back(lay, top, last=False)
        _settle(top)
        if not top.isVisible():
            QWidget.setVisible(top, True)
            type(top).show(top)  # Anki's own show: nothing of "put away" is left on its page


def _pad():
    """How much of the card's foot the floating answers cover."""
    bottom = _bars()[1]
    return int(bottom.height()) if _Run.low is not None and bottom is not None else 0


def _ask_ground():
    """The card's own ground (its colour, and its picture if one stays put behind it), asked of its page
    and handed to the bar. Said again at every card: Anki loads the bar's page afresh after an edit or an
    undo, and it must never stand on Anki's own ground once it floats over the card."""
    try:
        if not _Run.on or mw.state != "review":
            return
        bar, page = _bottom(), getattr(mw.reviewer, "web", None)
        if bar is None or page is None:
            return

        def ground(said):
            if _Run.on:
                try:
                    colour, picture = quiet.found(said)
                    _Run.ground = colour
                    at = None
                    if picture and _Run.low is not None:  # floating over the page: its picture runs through
                        zb = float(bar.zoomFactor() or 1)
                        at = (bar.x() / zb, bar.y() / zb, float(page.zoomFactor() or 1) / zb)
                    bar.eval(quiet.ground_js(colour, picture, at))
                except Exception:
                    pass
        page.evalWithCallback(quiet.GROUND_FIND, ground)
    except Exception:
        oops()


def _draw():
    """The quiet look, as things stand (run at every question and answer: each part is put once)."""
    bottom = _bottom()
    _patch()
    if not _Run.on:
        _Run.on = True
        _hide_top()  # switched on mid-review: now, not at the pointer's next move
    _float()
    if bottom is not None:
        bottom.eval(quiet.bar_js(True, _accent()))
    _ask_ground()
    # and again once the card has settled: Anki puts the card's class on its page a moment after the
    # question is asked for, and the first card's colour isn't there to read till then
    for ms in (250, 900):
        mw.progress.single_shot(ms, _ask_ground, False)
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
                               names=[_t(n) for n in quiet.COUNT_NAMES],
                               clock=_clock(), pad=_pad()))


def _undo():
    """Everything put back as Anki had it."""
    was, _Run.on, _Run.ground = _Run.on, False, None
    try:
        if was or _Run.low is not None or _Run.high is not None:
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

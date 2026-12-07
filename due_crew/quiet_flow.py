"""3.11.3, Quiet review: the glue for quiet.py.

On only when its switch is (`quiet`, off by default) and I'm reviewing; everything it does is undone as
the review ends or the switch goes off: the top bar shown again, the bottom bar's look taken off, the
line and the pill off the card's page. Main thread throughout; nothing
here makes a request."""

import sys

from aqt import mw

from . import quiet
from .app import cfg
from .app import page_of as app_page
from .errs import oops


class _Run:
    """What this review holds."""
    on = False          # the quiet look is up
    done = 0            # answers given today in this deck (what the line's left end is)
    ground = None       # the card's ground, as the bottom bar last took it
    low = None          # set while the bottom bar floats (out of Anki's layout)
    zone = None         # 3.11.4: the strip at the window's foot that brings hidden answers out
    peek = False        # hidden answers are out now (the pointer is at the foot)
    bar_key = None      # (the bar's page, my colour, how its answers are shown) its look was last put on
    card_page = None    # the card's page that has its drawing (quiet.card_def)
    card_sent = None    # what it was last told to draw (quiet.card_args): the same again isn't sent
    ground_sent = None  # (the bar's page, colour, picture, place) it was last told
    ground_page = None  # the card's page whose colour has been read once it settled
    ground_card = None  # the card whose colour has been asked
    picture = False     # the card's page has a picture that runs through the bar
    slide = 0           # which slide of the top bar is the latest (an earlier one's timers stand down)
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
        # (to the second: the same end is the same text, and a draw with nothing new isn't sent)
        return {"end": int(round(time.time() + float(ph["left"]))) * 1000, "total": float(ph.get("total") or 0),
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
        if _Run.on:
            _slide(top, False)
        else:
            kind.hide(top)

    def show():
        if _Run.on and _Run.low is not None and mw.state == "review" and _on_answers():
            return  # the pointer went to the answers, not for the bar: it stays away
        if _Run.on:
            _slide(top, True)
        else:
            kind.show(top)
            _settle(top)
            QWidget.setVisible(top, True)
    top.hide, top.show, top._dc_quiet = hide, show, True


SLIDE_MS = 220   # the card's words stepping down or up
BAR_AT = 0.6     # how far through that the bar appears: its strip is clear of the card's words by then
BAR_OUT_MS = 200  # Anki's own putting away of the bar's things, before its strip goes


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
    """Any slide over, the bar its whole height again."""
    _Run.slide += 1
    h = _tall(top)
    if h > 0:
        top.setFixedHeight(h)


def _page_top(px):
    """The card's words step down from under the bar (px of the window; 0: back up)."""
    web = getattr(getattr(mw, "reviewer", None), "web", None)
    if web is not None and mw.state == "review":
        web.eval(quiet.top_js(px / float(web.zoomFactor() or 1), SLIDE_MS, _still()))


def _slide(top, out):
    """The top bar comes out over the card's page, or goes. Nothing is moved or resized as it does (a
    widget moved frame by frame, and a page laid out again at each, both stuttered): out, the card's
    words step down by a transform (_page_top), and once they're clear the bar is simply there, its
    things sliding in by Anki's own page; going, Anki's page puts its things away, then the bar is gone
    and the words step back up. At once with Reduce motion. A later call takes over from an earlier one."""
    from aqt.qt import QTimer, QWidget
    kind = type(top)
    h, host = _tall(top), _host()
    _Run.slide += 1
    n = _Run.slide
    if h <= 0 or host is None or _Run.high is None:
        (kind.show if out else kind.hide)(top)
        QWidget.setVisible(top, out)  # (in Anki's layout still: its room goes and comes with it)
        return
    top.setFixedHeight(h)

    def reveal():
        if n != _Run.slide:
            return
        top.setGeometry(0, 0, host.width(), h)
        QWidget.setVisible(top, True)
        top.raise_()
        kind.show(top)  # Anki's own: its things slide in

    def gone():
        if n != _Run.slide:
            return
        QWidget.setVisible(top, False)
        _page_top(0)
    if out:
        top.hidden = False  # (Anki's own word for it, at once: its timers read it)
        _page_top(h)
        if _still() or top.isVisible():
            reveal()
        else:
            QTimer.singleShot(int(SLIDE_MS * BAR_AT), reveal)
    else:
        kind.hide(top)  # Anki's own: its things slide away (and its word for it is set)
        if _still() or not top.isVisible():
            gone()
        else:
            QTimer.singleShot(BAR_OUT_MS, gone)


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
                elif evt.type() == QEvent.Type.Leave and obj is _bars()[1] and _Run.peek:
                    _peek(False)  # 3.11.4: the pointer left hidden answers: they go again
                return False
        _Run.watch = Watch(mw)
        for w in (_host(), _bars()[1]):
            if w is not None:
                w.installEventFilter(_Run.watch)


def _answers():
    return quiet.answers_mode(cfg().get("quiet_answers"))


def _tucked():
    """3.11.4: the answers are away till the pointer is at the window's foot (Settings › Study › Answers:
    Hidden), and the bar floats to be so."""
    return _Run.low is not None and _answers() == "hidden"


def _low_wanted():
    host = _host()
    try:
        if mw.pm.hide_bottom_bar():
            return False  # Anki folds its bottom bar away itself: left to it
    except Exception:
        pass
    if host is not None and _answers() == "hidden":
        return True  # away, it leaves no corners to keep: it floats in a window of any width
    return host is not None and quiet.bar_width(host.width()) is not None


ZONE = 44        # how near the window's foot the pointer brings hidden answers out, in px
TUCK_MS = 350    # how long after the pointer leaves them they go again


def _zone():
    """The strip at the window's foot that brings hidden answers out: a widget that draws nothing (the card
    shows through it), as wide as the bar, so the corners' Pips keep their clicks."""
    if _Run.zone is None:
        from aqt.qt import QWidget, Qt

        class Zone(QWidget):
            def enterEvent(self, ev):
                _peek(True)
        z = Zone(_host())
        z.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        z.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        _Run.zone = z
    return _Run.zone


def _put_away(bottom):
    """The answers' bar goes out of sight (Hidden). The key goes to the card first: a hidden bar that holds
    it (an answer was last given by a click) would take every key after and answer none."""
    from aqt.qt import QApplication, QWidget
    try:
        f = QApplication.focusWidget()
        if f is not None and (f is bottom or bottom.isAncestorOf(f)):
            mw.web.setFocus()
    except Exception:
        oops()
    QWidget.setVisible(bottom, False)
    try:
        if QApplication.focusWidget() is None and mw.isActiveWindow():
            mw.web.setFocus()  # nothing was left holding the key: the card takes it (Anki's keys answer through it)
    except Exception:
        oops()


def _peek(out):
    """Hidden answers come out (the pointer reached the foot) or go (it left them)."""
    from aqt.qt import QCursor, QTimer, QWidget
    bottom = _bars()[1]
    if bottom is None or not _tucked():
        return
    if out:
        _Run.peek = True
        if not bottom.isVisible():
            QWidget.setVisible(bottom, True)
        bottom.raise_()
        return

    def check():
        if not _tucked() or not _Run.peek:
            return
        zone = _Run.zone
        at = QCursor.pos()
        over = bottom.rect().contains(bottom.mapFromGlobal(at)) or (zone is not None and zone.rect().contains(zone.mapFromGlobal(at)))
        if over:
            QTimer.singleShot(TUCK_MS, check)  # still there: looked at again
            return
        _Run.peek = False
        _put_away(bottom)
    QTimer.singleShot(TUCK_MS, check)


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
    elif getattr(top, "hidden", False) and top.isVisible():
        top.hide()
    want = _low_wanted()
    if want and _Run.low is None and lay.indexOf(bottom) >= 0:
        _Run.low = True
        lay.removeWidget(bottom)
    elif not want and _Run.low is not None:
        _Run.low, _Run.peek = None, False
        if _Run.zone is not None:
            _Run.zone.hide()
        _back(lay, bottom, last=True)
        if not bottom.isVisible():
            from aqt.qt import QWidget
            QWidget.setVisible(bottom, True)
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
            w, h = quiet.bar_width(host.width()) or host.width(), bottom.height()
            at = QRect((host.width() - w) // 2, host.height() - h, w, h)
            if bottom.geometry() != at:
                bottom.setGeometry(at)
                if _Run.on and h != _Run.tall:
                    _Run.tall = h
                    _redraw_card()  # the strip under it is as tall as it is
                if _Run.picture:
                    _ask_ground()  # a picture behind it is set by where the bar stands (a colour isn't)
            # 3.11.4, Hidden: the bar is away but for when the pointer is at the foot (its zone, where the bar stands)
            from aqt.qt import QWidget
            if _tucked():
                zone = _zone()
                zone.setGeometry(at.x(), host.height() - ZONE, at.width(), ZONE)
                zone.show()
                zone.raise_()
                if _Run.peek:
                    bottom.raise_()
                elif bottom.isVisible():
                    _put_away(bottom)
            else:
                if _Run.zone is not None:
                    _Run.zone.hide()
                _Run.peek = False
                if not bottom.isVisible():
                    QWidget.setVisible(bottom, True)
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
    _Run.low, _Run.tall, _Run.high, _Run.peek = None, None, None, False
    if _Run.zone is not None:
        _Run.zone.hide()
    if lay is None:
        return
    if bottom is not None:
        from aqt.qt import QWidget as _QW
        if lay.indexOf(bottom) != lay.count() - 1:
            _back(lay, bottom, last=True)
        if not bottom.isVisible():
            _QW.setVisible(bottom, True)  # (hidden answers: there again)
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
    if _tucked():
        return 0  # hidden answers cover nothing: the card runs to the window's foot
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
                    _Run.picture = bool(picture)
                    key = (app_page(bar), colour, str(picture), at)
                    if key != _Run.ground_sent:  # told only what's new (it's the same from card to card)
                        _Run.ground_sent = key
                        bar.eval(quiet.ground_js(colour, picture, at))
                except Exception:
                    pass
        page.evalWithCallback(quiet.GROUND_FIND, ground)
    except Exception:
        oops()


def _loaded(which):
    """One of the two pages was loaded afresh (Anki does it after an edit, an undo, a Fifteen's start): what
    it kept of ours is gone, so it's all sent again. (Asked of the page's own signal: a count read at the
    time of a draw can be a moment behind the load that's just begun.)"""
    if which == "card":
        _Run.card_page = _Run.card_sent = _Run.ground_page = None
        _Run.ground_card = None
    else:
        _Run.bar_key = _Run.ground_sent = None
        _Run.ground_card = None
    if _Run.on:
        apply()


def _hear_loads():
    for web, which in ((getattr(getattr(mw, "reviewer", None), "web", None), "card"), (_bottom(), "bar")):
        if web is not None and not getattr(web, "_dc_quiet_load", False):
            try:
                web.loadFinished.connect(lambda _ok=True, w=which: _loaded(w))
                web._dc_quiet_load = True
            except Exception:
                pass


def _corner():
    """How wide the foot is beside the floating answers, each side (0: they stand under the card)."""
    bottom, host = _bars()[1], _host()
    if _Run.low is None or bottom is None or host is None or _tucked():
        return 0
    return max(0, (host.width() - bottom.width()) // 2)


def _draw():
    """The quiet look, as things stand (run at every question and answer: each part is put once)."""
    bottom = _bottom()
    _patch()
    if not _Run.on:
        _Run.on = True
        _hide_top()  # switched on mid-review: now, not at the pointer's next move
    _float()
    _hear_loads()
    # 3.11.3, the efficiency pass: each part is sent when it's new, not at every question and answer. The
    # bar's look once a page of its (Anki loads it afresh after an edit or an undo) and colour of mine
    if bottom is not None:
        key = (app_page(bottom), _accent(), _answers())
        if key != _Run.bar_key:
            _Run.bar_key = key
            bottom.eval(quiet.bar_js(True, _accent(), _answers()))
    # the card's ground: asked at each question (a card of another note type may have another), not again
    # at its answer; and asked again once the card has settled only on a page's first card (Anki puts the
    # card's class on its page a moment after the question is asked for) or while there's no colour yet
    web = getattr(mw.reviewer, "web", None)
    card = getattr(getattr(mw.reviewer, "card", None), "id", None)
    if card != _Run.ground_card or _Run.ground is None:
        _Run.ground_card = card
        _ask_ground()
        page = app_page(web) if web is not None else None
        if page != _Run.ground_page or not _Run.ground:
            _Run.ground_page = page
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
        args = quiet.card_args(quiet.progress(_Run.done, left) if left is not None else 0.0, _accent(),
                               counts=got[1] if got else None, at=got[0] if got else None,
                               names=[_t(n) for n in quiet.COUNT_NAMES], clock=_clock(), pad=_pad(), corner=_corner())
        page = app_page(web)
        if page != _Run.card_page:  # a new page: its drawing, once, and the first draw
            _Run.card_page, _Run.card_sent = page, args
            web.eval(quiet.card_def() + quiet.card_call(args))
        elif args != _Run.card_sent:  # only what changed (an answer side's is its question's: nothing)
            _Run.card_sent = args
            web.eval(quiet.card_call(args))


def _undo():
    """Everything put back as Anki had it."""
    was, _Run.on, _Run.ground = _Run.on, False, None
    _Run.bar_key = _Run.card_page = _Run.card_sent = _Run.ground_sent = _Run.ground_page = None
    _Run.ground_card, _Run.picture = None, False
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

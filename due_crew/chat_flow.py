"""3.11.0, messages while two people study: the glue for chat.py.

Efficient by being narrow: no socket unless I'm studying (a card answered, or a message sent, in the last
five minutes: chat.WINDOW_S), one socket in the top bar's page while I am, and nothing held when I stop:
the socket closes and my copy of every conversation clears. Who is studying is asked on a click (one
request); a message is one request; nothing polls.

Main thread throughout; the requests run off it (app._bg) and commit only in the same session
(app.generation)."""

import time

from aqt import mw
from aqt.utils import tooltip

from . import app, chat
from .app import _bg, _state, cfg, client
from .backend.shapes import live_now
from .errs import oops
from .words import t as _t, tn as _tn


class _Run:
    """What this session holds: when I last did something, the socket's state, the conversations."""
    last = None          # time.monotonic() of my last answered card or sent message
    up = False           # the socket is open
    asking = False       # a ticket is on its way
    tries = 0            # reconnects since the socket last opened
    side = "q"           # the review screen's side: a message's words wait for "a"
    timer = None
    threads = chat.Threads()
    windows = {}         # uid -> ChatDialog


def on():
    """Whether messages are on here: signed in, the switch on, and a server that passes them."""
    return bool(client().signed_in and cfg().get("chat", True) and client().session.get("chat_ok"))


def _names():
    return {e["user_id"]: str(e.get("name") or "?").split(" ")[0] for e in _state["entries"] or [] if not e.get("you")}


def _studying():
    """Crewmates whose board row says studying (an hour's reach: who is really there is asked on a click)."""
    return [e["user_id"] for e in _state["entries"] or []
            if not e.get("you") and not e.get("paused") and live_now(e.get("live_until"))]


def _top():
    return getattr(getattr(mw, "toolbar", None), "web", None)


def _eval(js):
    try:
        web = _top()
        if web is not None:
            web.eval(js)
    except Exception:
        oops()


# ---- the window: connected only while I study ----

def touch(*_args):
    """A card answered (reviewer_did_answer_card) or a message sent: I'm studying. Opens the socket if
    there's none."""
    if not on():
        return
    _Run.last = time.monotonic()
    if not _Run.up and not _Run.asking:
        _connect()
    _tick_on()


def _connect():
    _Run.asking = True
    gen = app.generation

    def got(url):
        _Run.asking = False
        if gen != app.generation or not on() or not chat.within(_Run.last, time.monotonic()):
            return
        if url:
            _eval(chat.open_js(url))

    _bg(lambda: client().chat_ticket(), got)


def _tick_on():
    if _Run.timer is None:
        from aqt.qt import QTimer
        _Run.timer = QTimer(mw)
        _Run.timer.setInterval(30000)
        _Run.timer.timeout.connect(_tick)
    if not _Run.timer.isActive():
        _Run.timer.start()


def _tick():
    if not chat.within(_Run.last, time.monotonic()) or not on():
        stop()


def stop(*_args):
    """I stopped studying (five minutes with nothing, the switch off, the profile closing): the socket
    closes and my copy of every conversation goes."""
    if _Run.timer is not None:
        _Run.timer.stop()
    _Run.last, _Run.up, _Run.asking, _Run.tries = None, False, False, 0
    _eval(chat.CLOSE_JS)
    for dlg in list(_Run.windows.values()):
        try:
            dlg.close()
        except Exception:
            pass
    _Run.windows = {}
    _Run.threads.clear()
    draw()


def on_toolbar(*_args):
    """The top bar drew itself again: its page, and the socket in it, are new."""
    if _Run.up or _Run.asking:
        _Run.up = False
        if chat.within(_Run.last, time.monotonic()) and on() and not _Run.asking:
            _connect()
    draw()


# ---- the pill ----

def on_question(*_args):
    _Run.side = "q"
    draw()


def on_answer(*_args):
    _Run.side = "a"
    draw()


def draw():
    """The top bar's pill, as things stand: gone when I'm not connected."""
    try:
        view = None
        if _Run.up and on() and mw.state == "review":
            names = _names()
            new = _Run.threads.last_new()
            last = (new[0], names.get(new[0], "?"), new[1]) if new and new[0] in names else None
            n = len(_studying())
            view = chat.pill(n, _Run.threads.unread(), last, _Run.side == "a")
            if view is not None:
                from .board import accent_pair, palette
                light, dark = (palette(th, cfg().get("accent") or "green") for th in ("light", "dark"))
                if "text" not in view:
                    view["text"] = _tn("{n} studying", "{n} studying", view.pop("n"))
                view.update(side="left" if cfg().get("room_chip_side", "right") != "left" else "right",
                            ink=list(accent_pair(cfg().get("accent"))), line=[light["line"], dark["line"]],
                            bg=[light["bg"], dark["bg"]],
                            title=_t("Crewmates studying now. Click to say something."))
        _eval(chat.pill_js(view))
    except Exception:
        oops()


# ---- who, and the windows ----

def open_list():
    """The pill, clicked: who I can say something to now (asked of the server, once), those with something
    new for me first. One request."""
    names = _names()
    ask = [u for u in _studying() if u in names][:chat.WHO_MAX]
    gen = app.generation

    def got(reach):
        if gen != app.generation:
            return
        new = [u for u, _n in _Run.threads.unread() if u in names]
        people = new + [u for u in (reach or []) if u in names and u not in new]
        if not people:
            tooltip(_t("Nobody else is studying right now."))
            return
        from aqt.qt import QCursor, QMenu
        menu = QMenu(mw)
        for uid in people:
            n = dict(_Run.threads.unread()).get(uid, 0)
            label = names[uid] + (" · " + _tn("{n} new", "{n} new", n) if n else "")
            menu.addAction(label).triggered.connect(lambda _=False, u=uid: open_thread(u))
        menu.exec(QCursor.pos())

    if not ask:
        got([])
    else:
        _bg(lambda: client().chat_who(ask), got)


def open_thread(uid):
    names = _names()
    if uid not in names or not on():
        return
    dlg = _Run.windows.get(uid)
    if dlg is None:
        from .ui.chat_dialog import ChatDialog
        dlg = _Run.windows[uid] = ChatDialog(mw, names[uid], lambda text, u=uid: send(u, text), lambda text, u=uid: _keep(u, text))
        dlg.finished.connect(lambda *_a, u=uid: _Run.windows.pop(u, None))
    _Run.threads.read(uid)
    _show(uid)
    dlg.show()
    dlg.raise_()
    draw()


def _show(uid):
    dlg = _Run.windows.get(uid)
    if dlg is not None:
        dlg.show_rows(_Run.threads.of(uid), card=bool(_Run.threads.card(uid)))


def send(uid, text, guid=""):
    """My message: on my side at once, then passed on. Away: said in the conversation, and the box shuts."""
    text = chat.clean(text)
    if not text or not on():
        return
    _Run.threads.add(uid, text, me=True, guid=guid)
    _show(uid)
    touch()
    gen = app.generation

    def done(how):
        if gen != app.generation:
            return
        if how == "ok":
            return
        name = _names().get(uid, "?")
        _Run.threads.add(uid, _t("{name} stopped studying. Ask on a card to reach them.", name=name) if how in ("away", "no")
                         else _t("That didn't send. Try again in a moment."), note=True)
        _show(uid)
        dlg = _Run.windows.get(uid)
        if dlg is not None and how in ("away", "no"):
            dlg.away()

    _bg(lambda: client().chat_send(uid, text, guid or None), done)


def ask_live(uid, guid, q):
    """An ask for one person (cards.flag), while we're both studying: it reaches them now as a message
    about that card. Not studying, it waits on their board as asks do; nothing is said here either way."""
    if not on() or not _Run.up or uid not in _names():
        return
    text = chat.clean(q) or _t("I asked you about a card.")
    gen = app.generation

    def done(how):
        if gen == app.generation and how == "ok":
            _Run.threads.add(uid, text, me=True, guid=guid)
            _show(uid)

    _bg(lambda: client().chat_send(uid, text, guid), done)


def _keep(uid, text):
    """Their message, kept as my tip on the card the conversation is about: the one thing that outlasts it."""
    guid = _Run.threads.card(uid)
    if not guid or not mw.col:
        return
    try:
        from . import hooks
        from .cards import flush_hooks, log_today
        from .backend.shapes import clean_note
        if hooks.put(guid, clean_note(text), log_today(mw.col), share=False):
            flush_hooks()
            tooltip(_t("Tip saved."))
    except Exception:
        oops()


# ---- what the top bar's page says ----

def on_message(cmd, parts, raw=""):
    """duecrew:chat* (the top bar's page, and the pill). True when handled."""
    if cmd == "chatup":
        _Run.up, _Run.tries = True, 0
        draw()
    elif cmd == "chatdown":
        was = _Run.up
        _Run.up = False
        draw()
        # it dropped while I'm still studying: once more, then at my next card
        if was and _Run.tries < 2 and on() and chat.within(_Run.last, time.monotonic()):
            _Run.tries += 1
            _connect()
    elif cmd == "chatin":
        from urllib.parse import unquote
        msg = chat.incoming(unquote(raw), list(_names()), cfg().get("muted") or [])
        if msg is None or not on():
            return True
        _Run.threads.add(msg["from"], msg["text"], guid=msg["guid"])
        if msg["from"] in _Run.windows:
            _Run.threads.read(msg["from"])
            _show(msg["from"])
        draw()
    elif cmd == "chatlist":
        open_list()
    elif cmd == "chatopen" and len(parts) > 2:
        open_thread(parts[2])
    else:
        return False
    return True

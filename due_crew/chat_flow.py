"""3.11.0, messages while two people study: the glue for chat.py.

Efficient by being narrow: no socket unless I'm studying (a card answered, or a message sent, in the last
five minutes: chat.WINDOW_S), one socket in the top bar's page while I am, and nothing held when I stop:
the socket closes and my copy of every conversation clears. Who is studying is asked on a click (one
request); a message is one request; nothing polls.

Main thread throughout; the requests run off it (app._bg) and commit only in the same session
(app.generation)."""

import sys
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


def _pip(uid, pose, night=False):
    """A crewmate's Pip as a picture: their accent, what they have on (sev.still: our own drawing)."""
    from . import sev
    from .board import accent_pair
    from .closet import clean
    e = next((x for x in _state["entries"] or [] if x.get("user_id") == uid), None) or {}
    return sev.still(pose, accent_pair(e.get("accent"))[1 if night else 0], look=clean(e.get("look")))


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
    """The chip's crew part in the top bar, as things stand: gone when I'm not connected."""
    try:
        view = None
        panes = sys.modules.get(__package__ + ".ui.panes")
        if panes is not None and mw.state != "review":
            panes.close()  # a pane is the review screen's
        if _Run.up and on() and mw.state == "review":
            names = _names()
            new = _Run.threads.last_new()
            view = chat.pill([u for u in _studying() if u in names], _Run.threads.unread(),
                             new if new and new[0] in names else None, _Run.side == "a")
            if view is not None:
                from . import sev
                from .board import accent_pair, palette
                light, dark = (palette(th, cfg().get("accent") or "green") for th in ("light", "dark"))
                pose = "hello" if view["dot"] else "focus"
                view.update(pips=[[_pip(u, pose), _pip(u, pose, True)] for u in view.pop("who")] if cfg().get("sev", True) else [],
                            size=19, slot=list(sev.SLOT),  # the Fifteen chip's own Pip is this size
                            side="left" if cfg().get("room_chip_side", "right") == "left" else "right",
                            ink=list(accent_pair(cfg().get("accent"))), line=[light["line"], dark["line"]],
                            bg=[light["bg"], dark["bg"]],
                            label=(names.get(view["uid"]) or "?") if view["uid"] else _tn("{n} studying", "{n} studying", view["n"]))
                if not view["pips"] and not view["text"] and not view["n"]:
                    view["text"] = view["label"]  # Pip off: a name where their Pip would be
        _eval(chat.pill_js(view))
    except Exception:
        oops()


# ---- who, and the windows ----

def _side():
    return "left" if cfg().get("room_chip_side", "right") == "left" else "right"


def open_list():
    """The chip's crew part, clicked: who is studying now (asked of the server, once), those with something
    new for me first, each with their Pip, in a pane under the chip. One request. A second click shuts it."""
    from .ui import panes
    if getattr(panes.current(), "dc_who", False):
        panes.close()
        return
    names = _names()
    ask = [u for u in _studying() if u in names][:chat.WHO_MAX]
    gen = app.generation

    def got(reach):
        if gen != app.generation or mw.state != "review":
            return
        new = dict(_Run.threads.unread())
        people = [u for u in new if u in names] + [u for u in (reach or []) if u in names and u not in new]
        if not people:
            tooltip(_t("Nobody else is studying right now."))
            return
        sev_on = cfg().get("sev", True)
        pane = panes.WhoPane(mw, [(u, names[u], new.get(u, 0), _pip(u, "hello" if new.get(u) else "focus") if sev_on else None)
                                  for u in people], pick, _side())
        pane.dc_who = True
        panes.swap(pane)

    if not ask:
        got([])
    else:
        _bg(lambda: client().chat_who(ask), got)


def pick(uid):
    """Someone studying, picked: the conversation if there is one; else an ask about the card up now, for
    them alone (it reaches them at once: cards.flag, ask_live)."""
    if _Run.threads.of(uid):
        open_thread(uid)
        return
    from . import cards
    if cards._card() is not None and client().session.get("ask_to"):
        cards.ask(to=uid)
    else:
        open_thread(uid)


def open_thread(uid):
    names = _names()
    if uid not in names or not on():
        return
    from .ui import panes
    dlg = _Run.windows.get(uid)
    if dlg is None:
        from .ui.chat_dialog import ChatDialog
        dlg = ChatDialog(mw, names[uid], lambda text, u=uid: send(u, text),
                         (lambda pose, u=uid: _pip(u, pose)) if cfg().get("sev", True) else None, _side())
        _Run.windows = {uid: dlg}  # one pane at a time: the one before goes as this opens
        dlg.finished.connect(lambda u=uid, d=dlg: _Run.windows.pop(u, None) if _Run.windows.get(u) is d else None)
        _Run.threads.read(uid)
        _show(uid)
        panes.swap(dlg)
    else:
        _Run.threads.read(uid)
        _show(uid)
    draw()


def _show(uid):
    dlg = _Run.windows.get(uid)
    if dlg is not None:
        dlg.show_rows(_Run.threads.of(uid))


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
        dlg = _Run.windows.get(uid)
        if how in ("away", "no"):
            _Run.threads.add(uid, _t("{name} stopped studying", name=name), note=True)
            if dlg is not None:
                dlg.away()
        else:
            tooltip(_t("That didn't send. Try again in a moment."))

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
            if mw.state == "review":
                open_thread(uid)  # it went live: the conversation, where their answer will land

    _bg(lambda: client().chat_send(uid, text, guid), done)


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

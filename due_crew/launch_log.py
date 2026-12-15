"""3.11.6 (Labs), what a launch costs on this computer: from the moment Anki loads Due Crew, a minute of where
Anki's main thread was (a look every 10 ms from a thread of its own: in Due Crew and in which function, in
another add-on by its folder, in Anki itself, or at rest), each stretch the window didn't answer, and when the
profile opened, the deck list drew and the board drew. Tools › Due Crew: copy timing puts it on the
clipboard, to paste to the maintainer; it's kept in user_files/launch.json too.

Tools › Due Crew: time what I do next watches again from that moment, ten minutes or till it's copied, for a
review, a window or a sync; the report says who asked for each build of the Decks screen and which of Anki's
screens I moved to.

Only with this computer's "labs": true (read once, as Anki loads the add-on): otherwise nothing here runs.
Function names, folders, counts and times: never a deck's or a card's name or text, nothing sent."""

import collections
import json
import os
import sys
import threading
import time

EVERY = 0.010     # seconds between looks
SECS = 60.0       # how long a launch is watched
LONG = 600.0      # ...and what I do next, when I ask (Tools › Due Crew: time what I do next), unless I copy it sooner
STALL = 0.10      # the window not answering: a turn of Anki's loop longer than this
_L = {"on": False}


def _where(frame):
    """(whose, entry, inner, under) for the main thread's stack: whose is "due_crew", another add-on's folder,
    "anki" or "" (at rest in Anki's loop); under is what Due Crew's innermost function was in at that moment:
    "" (itself), another add-on's folder it called into, or Anki's own function (file:name)."""
    top, ours, other, under = frame, [], "", ""
    f = frame
    while f is not None:
        fn = f.f_code.co_filename
        if "addons21" in fn:
            rest = fn.split("addons21", 1)[1].lstrip("\\/")
            folder = rest.replace("\\", "/").split("/", 1)[0]
            if folder == _L["folder"]:
                ours.append(rest.replace("\\", "/").split("/", 1)[-1].replace(".py", "") + ":" + f.f_code.co_name)
            else:
                other = folder
                if not ours:
                    under = "add-on " + folder
        f = f.f_back
    if top is not None and top.f_code.co_name in ("_run", "run", "exec") and os.sep + "aqt" + os.sep in top.f_code.co_filename:
        return "", "", "", ""
    if ours and "launch_log" not in ours[0]:
        if not under and "addons21" not in top.f_code.co_filename:
            under = "/".join(top.f_code.co_filename.replace("\\", "/").split("/")[-2:]).replace(".py", "") + ":" + top.f_code.co_name
        return "due_crew", ours[-1], ours[0], under
    return (other or "anki"), "", "", ""


def _watch():
    main = threading.main_thread().ident
    t0 = _L["t0"]
    while _L["on"] and _L.get("t0") == t0 and time.perf_counter() - t0 < _L["secs"]:
        time.sleep(EVERY)
        try:
            whose, entry, inner, under = _where(sys._current_frames().get(main))
        except Exception:
            continue
        if not whose:
            continue
        sec = int(time.perf_counter() - t0)
        _L["who"][whose] += 1
        _L["sec"][sec][whose if whose in ("due_crew", "anki") else "other"] += 1
        _L["recent"] = entry or whose
        if whose == "due_crew":
            _L["entry"][entry] += 1
            _L["inner"][inner] += 1
            if under:
                _L["under"][inner + " > " + under] += 1
    if _L.get("t0") == t0:
        _L["on"] = False


def _asked(frame):
    """Who asked for a build of the Decks screen: Due Crew's function nearest the ask, another add-on's folder,
    or Anki's own callers (file:name, nearest first)."""
    anki, f = [], frame
    while f is not None:
        fn = f.f_code.co_filename.replace("\\", "/")
        if "addons21" in fn:
            rest = fn.split("addons21", 1)[1].lstrip("/")
            folder = rest.split("/", 1)[0]
            if folder != _L["folder"]:
                return "add-on " + folder
            if "launch_log" not in rest:
                return rest.split("/", 1)[-1].replace(".py", "") + ":" + f.f_code.co_name
        elif "deckbrowser" not in fn and len(anki) < 3 and f.f_code.co_name not in ("<lambda>", "wrapped_done", "_on_op_finished"):
            anki.append(fn.split("/")[-1].replace(".py", "") + ":" + f.f_code.co_name)
        f = f.f_back
    return "anki " + " < ".join(anki) if anki else "anki"


def _watch_builds():
    """Each build of the Decks screen, with who asked for it and when (the first 12)."""
    from aqt.deckbrowser import DeckBrowser
    was = DeckBrowser._renderPage
    if getattr(was, "_dc_launch", False):
        return

    def build(self, *a, **k):
        try:
            if _L.get("on") and len(_L["asked"]) < 12:
                _L["asked"].append(f"{time.perf_counter() - _L['t0']:.2f}s: {_asked(sys._getframe(1))}")
        except Exception:
            pass
        return was(self, *a, **k)
    build._dc_launch = True
    DeckBrowser._renderPage = build


def mark(name):
    """A moment of the launch, in seconds since Anki loaded Due Crew (the first time it's said)."""
    if _L.get("t0") is not None and name not in _L["at"]:
        _L["at"][name] = round(time.perf_counter() - _L["t0"], 3)


def _fresh():
    """A minute's counts, from now."""
    _L.update(on=True, t0=time.perf_counter(), wall=time.time(), at={}, recent="",
              who=collections.Counter(), entry=collections.Counter(), inner=collections.Counter(), under=collections.Counter(), draws=0, asked=[], screens=[],
              sec=collections.defaultdict(collections.Counter), stalls=[], beat=None)


def start(package):
    """As Anki loads the add-on, before anything else of it."""
    try:
        from aqt import gui_hooks, mw
        c = mw.addonManager.getConfig(package) or {}
        if c.get("labs") is not True:
            return
        _L.update(folder=package.split(".")[0], kind="launch", secs=SECS)
        _fresh()
        threading.Thread(target=_watch, daemon=True, name="due-crew-launch-log").start()
        gui_hooks.main_window_did_init.append(_window)
        gui_hooks.profile_did_open.append(_profile)
        gui_hooks.state_did_change.append(_screen)
        try:
            _watch_builds()     # the first build comes before the profile's hook
        except Exception:
            pass
        gui_hooks.deck_browser_did_render.append(lambda *_a: (mark("deck_list"), _L.__setitem__("draws", _L["draws"] + 1)))
    except Exception:
        _L["on"] = False


def _screen(new, _old):
    """Which of Anki's screens I moved to, and when (a name of Anki's: deckBrowser, overview, review)."""
    try:
        if _L.get("on") and len(_L["screens"]) < 80:
            _L["screens"].append(f"{time.perf_counter() - _L['t0']:.2f}s: {new}")
    except Exception:
        pass


def _profile():
    mark("profile_open")
    try:
        _watch_builds()
    except Exception:
        pass


def _window():
    from aqt import mw
    from aqt.qt import QAction
    mark("window")
    for words, fn in (("Due Crew: time what I do next", again), ("Due Crew: copy timing", copy)):
        try:
            act = QAction(words, mw)
            act.triggered.connect(lambda _=False, fn=fn: fn())
            mw.form.menuTools.addAction(act)
            _L.setdefault("actions", []).append(act)
        except Exception:
            pass
    _beats()


def _beats():
    """Anki's loop, felt every 20 ms till the minute is over: a turn longer than STALL is a freeze."""
    from aqt.qt import QTimer
    t0 = _L["t0"]

    def beat():
        if _L.get("t0") != t0:
            return          # another minute began
        now = time.perf_counter()
        last = _L.get("beat")
        if last is not None and now - last > STALL and len(_L["stalls"]) < 200:
            _L["stalls"].append([round(last - t0, 2), round((now - last) * 1000), _L.get("recent") or "anki"])
        _L["beat"], _L["recent"] = now, ""
        try:
            from . import app
            if "board" not in _L["at"] and _L.get("kind") == "launch" and app._state.get("board_shown") and app.board_up():
                mark("board")
        except Exception:
            pass
        if _L["on"] and now - t0 < _L["secs"]:
            QTimer.singleShot(20, beat)
        else:
            _keep()
    QTimer.singleShot(20, beat)


def again():
    """Tools › Due Crew: time what I do next: the same watch, from now, LONG seconds or till it's copied."""
    from aqt.utils import tooltip
    if _L.get("t0") is None:
        return
    if _L.get("kind") == "launch" and time.perf_counter() - _L["t0"] < SECS + 0.5:
        tooltip("Still timing the launch. Try again in a minute.")
        return
    _L.update(kind="asked", secs=LONG)
    _fresh()
    threading.Thread(target=_watch, daemon=True, name="due-crew-launch-log").start()
    _beats()
    tooltip("Timing what you do next, for 10 minutes or until you copy it (Tools › Due Crew: copy timing).")


def report():
    """The launch as text (JSON), or "" when it wasn't watched."""
    if _L.get("t0") is None:
        return ""
    ms = lambda n: int(round(n * EVERY * 1000))  # noqa: E731
    out = {"due_crew": "", "watch": _L.get("kind") or "launch", "watched_s": round(min(_L["secs"], time.perf_counter() - _L["t0"]), 1), "platform": sys.platform,
           "python": sys.version.split()[0], "at_s": dict(_L["at"]),
           "main_thread_ms": {k: ms(v) for k, v in _L["who"].most_common(12)},
           "by_second_ms": {str(s): {k: ms(v) for k, v in c.items()} for s, c in sorted(_L["sec"].items()) if sum(c.values()) >= 5},
           "window_froze": [f"{a:g}s: {b} ms in {c}" for a, b, c in _L["stalls"]],
           "due_crew_by_entry_ms": {k: ms(v) for k, v in _L["entry"].most_common(16)},
           "due_crew_by_function_ms": {k: ms(v) for k, v in _L["inner"].most_common(24)},
           "due_crew_inside_ms": {k: ms(v) for k, v in _L["under"].most_common(24)},
           "decks_screen_draws": _L.get("draws", 0),
           "decks_screen_asked_by": list(_L.get("asked") or []),
           "screens": list(_L.get("screens") or [])}
    try:
        from aqt import mw
        from anki.buildinfo import version
        from . import app
        out["due_crew"], out["anki"] = app.ADDON_VERSION, version
        out["addons"] = len([a for a in mw.addonManager.allAddons() if mw.addonManager.isEnabled(a)])
        if mw.col:
            out["cards"], out["answers"], out["decks"] = (int(mw.col.db.scalar("SELECT count() FROM cards") or 0),
                                                         int(mw.col.db.scalar("SELECT count() FROM revlog") or 0),
                                                         len(mw.col.decks.all_names_and_ids()))
    except Exception:
        pass
    return json.dumps(out, indent=1)


def _keep():
    try:
        from . import store
        text = report()
        if text:
            store.write_text(os.path.join(os.path.dirname(__file__), "user_files", "launch.json"), text)
    except Exception:
        pass


def copy():
    from aqt import mw
    from aqt.utils import tooltip
    if _L.get("t0") is None:
        return
    left = _L["secs"] - (time.perf_counter() - _L["t0"])
    if _L.get("kind") == "asked" and _L.get("on") and left > 0:
        _L.update(on=False, secs=time.perf_counter() - _L["t0"])     # copying it ends it
        left = 0
        _keep()
    text = report()
    if text:
        mw.app.clipboard().setText(text)
        tooltip("Timing copied." if left <= 0 else f"Copied so far. The launch's full minute is {int(left) + 1} s away.")

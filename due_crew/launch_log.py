"""3.12 (Labs), what a launch costs on this computer: from the moment Anki loads Due Crew, a minute of where
Anki's main thread was (a look every 10 ms from a thread of its own: in Due Crew and in which function, in
another add-on by its folder, in Anki itself, or at rest), each stretch the window didn't answer, and when the
profile opened, the deck list drew and the board drew. Tools › Due Crew: copy launch timing puts it on the
clipboard, to paste to the maintainer; it's kept in user_files/launch.json too.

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
    while _L["on"] and time.perf_counter() - t0 < SECS:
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
    _L["on"] = False


def mark(name):
    """A moment of the launch, in seconds since Anki loaded Due Crew (the first time it's said)."""
    if _L.get("t0") is not None and name not in _L["at"]:
        _L["at"][name] = round(time.perf_counter() - _L["t0"], 3)


def start(package):
    """As Anki loads the add-on, before anything else of it."""
    try:
        from aqt import gui_hooks, mw
        c = mw.addonManager.getConfig(package) or {}
        if c.get("labs") is not True:
            return
        _L.update(on=True, t0=time.perf_counter(), wall=time.time(), folder=package.split(".")[0], at={}, recent="",
                  who=collections.Counter(), entry=collections.Counter(), inner=collections.Counter(), under=collections.Counter(), draws=0,
                  sec=collections.defaultdict(collections.Counter), stalls=[], beat=None)
        threading.Thread(target=_watch, daemon=True, name="due-crew-launch-log").start()
        gui_hooks.main_window_did_init.append(_window)
        gui_hooks.profile_did_open.append(lambda: mark("profile_open"))
        gui_hooks.deck_browser_did_render.append(lambda *_a: (mark("deck_list"), _L.__setitem__("draws", _L["draws"] + 1)))
    except Exception:
        _L["on"] = False


def _window():
    from aqt import mw
    from aqt.qt import QAction, QTimer
    mark("window")
    try:
        act = QAction("Due Crew: copy launch timing", mw)
        act.triggered.connect(lambda _=False: copy())
        mw.form.menuTools.addAction(act)
        _L["action"] = act
    except Exception:
        pass

    def beat():
        now = time.perf_counter()
        last = _L.get("beat")
        if last is not None and now - last > STALL and len(_L["stalls"]) < 80:
            _L["stalls"].append([round(last - _L["t0"], 2), round((now - last) * 1000), _L.get("recent") or "anki"])
        _L["beat"], _L["recent"] = now, ""
        try:
            from . import app
            if "board" not in _L["at"] and app._state.get("board_shown") and app.board_up():
                mark("board")
        except Exception:
            pass
        if now - _L["t0"] < SECS:
            QTimer.singleShot(20, beat)
        else:
            _keep()
    QTimer.singleShot(20, beat)


def report():
    """The launch as text (JSON), or "" when it wasn't watched."""
    if _L.get("t0") is None:
        return ""
    ms = lambda n: int(round(n * EVERY * 1000))  # noqa: E731
    out = {"due_crew": "", "watched_s": round(min(SECS, time.perf_counter() - _L["t0"]), 1), "platform": sys.platform,
           "python": sys.version.split()[0], "at_s": dict(_L["at"]),
           "main_thread_ms": {k: ms(v) for k, v in _L["who"].most_common(12)},
           "by_second_ms": {str(s): {k: ms(v) for k, v in c.items()} for s, c in sorted(_L["sec"].items()) if sum(c.values()) >= 5},
           "window_froze": [f"{a:g}s: {b} ms in {c}" for a, b, c in _L["stalls"]],
           "due_crew_by_entry_ms": {k: ms(v) for k, v in _L["entry"].most_common(16)},
           "due_crew_by_function_ms": {k: ms(v) for k, v in _L["inner"].most_common(24)},
           "due_crew_inside_ms": {k: ms(v) for k, v in _L["under"].most_common(24)},
           "decks_screen_draws": _L.get("draws", 0)}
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
    text = report()
    if text:
        mw.app.clipboard().setText(text)
        left = SECS - (time.perf_counter() - _L["t0"])
        tooltip("Launch timing copied." if left <= 0 else f"Copied so far. The full minute is {int(left) + 1} s away.")

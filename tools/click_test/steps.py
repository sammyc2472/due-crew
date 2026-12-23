"""The scenario: what the robot does, in order, and what it writes down.

    boot     the Decks screen, the board, signed in with a crew; Magic search's
             how-to, which comes over the board once
    plans    Tools › Due Crew › Plans › Your plans…: New plan › Start empty,
             Start it, a set (saved at once); a crewmate follows; another set,
             Review and send › Send; the fake server has both
    due      two things added in the You box (one for later, one tomorrow)
    windows  the board's windows (dcPop): the Cheer window (Esc, Send, the grey
             top bar), a crewmate's card, a sheet (Esc, then its yes)
    views    each view and tab, and in each every control that sends a
             duecrew: command, pressed (the sweep); Magic search's window
    bars     the top bar's widget (▶ Fifteen? and the chip it becomes)
    study    a deck, Study Now, the first card timed, five answered, then the
             board's clicks after a review
    energy   back on the Decks screen, CPU at rest for a minute

Each part records its own failures and the next one goes on; the report
(report.py) says what failed and the exit code follows."""

import json
import os
import time

from . import pagejs
from .probe import clean
from .robot import BLOCKED, Robot, Timeout

FIRST_CARD_MAX_S = 3.0
HOWTO_MAX_S = 45.0  # Magic search's how-to at launch: behind the waiting cheer's show and its banner
LAUNCH_PUSH_S = 9.5  # the launch's push (glue.profile: 8 s after the profile opens) has gone by then
BOARD_MAX_S = 4.0  # the Decks screen to the board with its crew, on the fake server (a warning: not measured before 3.9.9)
# CPU at rest, % of one core, from REST_FROM_S after the last input: the page rests at 12 s (sev.REST_JS) and
# its loops play their round out by about 20. Measured on the code of 8 Nov 2026 (3.9.8, a 4-core container):
# 0.1-0.2% from 20 s on (about 30% awake, about 10% from 15 to 20 s); a page that never rests stays near 30%.
# Five leaves room for a slower machine, not for a loop.
CPU_REST_MAX = 5.0
# 3.11.5, beside plain Anki (tools/plain_anki.py: the same collection, no add-on, timed the same way; --plain its
# file): how much longer than Anki's own each of these may take with Due Crew in, as (times, plus ms), so a slow
# machine's slower Anki moves the line with it. The board is a page of its own drawn after Anki's list, so the
# Decks screen has the most room (130 ms beside Anki's 70 when this was written; the list itself is there as soon);
# an answer has next to none (5 ms beside 4).
PLAIN_ROOM = {"decks_redraw_ms": (2.5, 20), "decks_redraw_all_ms": (3.0, 20), "deck_to_overview_ms": (1.6, 20),
              "first_card_ms": (1.4, 40), "answer_ms": (2.0, 4)}
PAGE_MAX_KB = 420  # what one draw of the Decks screen sends its page (the page and what's run in it after): 333 at 3.11.5
REST_FROM_S = 20.0
REST_STATE = ("JSON.stringify({hidden: document.hidden, focus: document.hasFocus(), "
              "rest: !!(window.dcRest && dcRest.resting())})")
PRESS_SECS = 12.0

# controls the sweep never presses, and why (a press would leave Anki, need
# the real network, or end the run's account): by a command's name, or the whole command
SKIP = {
    "party:host": "hosts a table: the TV window plays duecrew.com/t/CODE, which needs the network for real",
    "privacypage": "opens duecrew.com's privacy page in the browser: leaves Anki",
    "noticeopen": "opens the admin notice's link in the browser: leaves Anki",
    "duelink": "opens a to-do's link in the browser: leaves Anki",
    "songlisten": "Listen opens a music app or its site: leaves Anki",
    "songapple": "opens the song on its music service's site: leaves Anki",
    "plansync": "Anki's own sync with AnkiWeb: needs the network for real",
    "setsignout": "signs out: the rest of the run needs the account",
    "setdelete": "deletes the account: the rest of the run needs it",
}

# a command repeated once per row (a crewmate, a deck, a thing in the closet):
# its first few are pressed, the rest are the same wiring
REPEATS = {"profile": 2, "cheerpick": 2, "rowmenu": 2, "heatday": 2, "ecard": 2, "closetwear": 3,
           "duetick": 2, "dueitem": 2, "duedo": 2, "duex": 2, "squadkick": 1, "squadblock": 1,
           "squadfounder": 1, "knock": 1, "addback": 1, "cheerback": 2, "insdeck": 2, "insmap": 2,
           "insmapup": 2, "insmapby": 2, "insstudy": 2, "insbrowse": 2, "plantopic": 2, "plantopicstudy": 2,
           "planbrowse": 2, "plannow": 2, "closettab": 4}

# the views, each reached from the board by pressing these in turn
VIEWS = (
    ("Crew · Today", ("period:today",)),
    ("Crew · Week", ("period:week",)),
    ("Crew · Decks", ("period:decks",)),
    ("Squads", ("period:squads",)),
    ("You · Today", ("duetab:today",)),
    ("You · Upcoming", ("duetab:upcoming",)),
    ("You · Later", ("duetab:later",)),
    ("You · Plans", ("duetab:plans",)),
    ("You · Insights", ("duetab:insights",)),
    ("Pip Party", ("duetab:party",)),
    ("Settings · You", ("settings",)),
    ("Settings · Board", ("settings", "settab:board")),
    ("Settings · Study", ("settings", "settab:study")),
    ("Settings · Privacy", ("settings", "settab:privacy")),
    ("Pip's closet", ("closet",)),
    ("Scrapbook", ("scrapbook",)),
)

NAV = {cmd for _name, path in VIEWS for cmd in path}  # pressed on the way to each view, not in the sweep
VIEW_CFG = ("period", "crew_view", "due_tab", "due_fold", "show_leaderboard", "hidden_tabs")
VIEW_STATE = ("settings_tab", "closet_open", "wrapped_open", "bingo_open", "team_bingo_open")


def _name(cmd):
    return cmd.split(":")[0]


class Run:
    def __init__(self, probe, world, out, args, built):
        self.probe, self.world, self.out, self.args, self.built = probe, world, out, args, built
        self.parts = {}        # part -> {ok, secs, notes}
        self.presses = []      # every press of the sweep (and the views' tabs)
        self.skipped = {}      # key -> reason
        self.views = []        # {name, ok, shot, controls}
        self.windows = []      # the dcPop checks
        self.checks = []       # {name, ok, detail}: the scripted checks (plans, windows, study)
        self.timings = {}
        self.cpu = {}
        self.shots = []
        self.pressed = set()
        self.per_name = {}
        self.pointer = None    # where the robot's pointer last rested over the board (CSS px)
        self.only = set(x for x in (args.only or "").split(",") if x)

    # ---- the driver ----
    def start(self, finished):
        from aqt.qt import QTimer
        import aqt
        self.mw = aqt.mw
        self.finished = finished
        self.r = Robot(lambda ms, fn: QTimer.singleShot(ms, fn), lambda: finished({"done": True}),
                       lambda text: finished({"crash": text}))
        self.r.run(self.scenario())

    def scenario(self):
        yield from self.part("boot", self.boot)
        for name, fn in (("plans", self.plans), ("due", self.due_items), ("windows", self.dc_windows),
                         ("views", self.sweep_views), ("bars", self.top_bar), ("study", self.study), ("own", self.own), ("pace", self.pace), ("quiet", self.quiet),
                         ("backdrop", self.backdrop), ("detail", self.detail), ("heat", self.heat), ("past", self.past), ("energy", self.energy)):
            if not self.only or name in self.only:
                yield from self.part(name, fn)

    def part(self, name, fn):
        t = time.perf_counter()
        self.probe.step = name
        rec = self.parts[name] = {"ok": True, "secs": None, "notes": []}
        try:
            yield from fn()
        except Timeout as e:
            rec["ok"] = False
            rec["notes"].append(f"timed out: {e}")
            self.shot(f"fail-{name}")
        except Exception as e:  # the robot's own slip: noted, and the run goes on
            import traceback
            rec["ok"] = False
            rec["notes"].append(f"robot error: {type(e).__name__}: {e}\n{traceback.format_exc()[-2000:]}")
            self.shot(f"fail-{name}")
        rec["secs"] = round(time.perf_counter() - t, 1)
        # whatever a part left open goes before the next
        try:
            yield from self.tidy()
        except Exception:
            pass

    def check(self, name, ok, detail="", warn=False):
        """A scripted check. warn: reported, never the exit code (the exit is for a
        control that reaches no handler, anything raised, the first card, CPU at rest)."""
        self.checks.append({"name": name, "ok": bool(ok), "detail": str(detail)[:600], "step": self.probe.step,
                            "warn": warn})
        return ok

    def shot(self, name, web=None):
        """A picture of a web view (the main one unless given)."""
        try:
            path = os.path.join(self.out, "shots", "".join(c if c.isalnum() or c in "-_." else "-" for c in name) + ".png")
            (web or self.mw).grab().save(path)  # the main window: its bars with the board
            self.shots.append(os.path.relpath(path, self.out))
            return os.path.relpath(path, self.out)
        except Exception:
            return None

    def snap(self, name, web=None):
        """A picture once the page has painted what's on it (a web view's
        picture is its last frame: taken at once it can be the screen before)."""
        if web is None or _open(web):
            try:
                yield from self.painted(web)
                yield self.r.pause(60)
            except Timeout:
                pass
        return self.shot(name, web)

    # ---- small helpers ----
    @property
    def dc(self):
        import due_crew
        return due_crew

    def js(self, code, web=None, secs=10.0):
        return self.r.js(web or self.mw.web, code, secs)

    def helper(self, web=None):
        """The page's helper, installed (again, after a reload)."""
        got = yield self.js(pagejs.HELPER, web)
        return got

    def anki_idle(self):
        """Anki's three main web views have their pages and nothing waiting to run."""
        mw = self.mw
        for web in (mw.web, getattr(mw.toolbar, "web", None), getattr(mw, "bottomWeb", None)):
            if web is not None and (not getattr(web, "_domDone", True) or getattr(web, "_pendingActions", None)):
                return False
        return self.probe.settled(mw)

    def board_up(self):
        dc = self.dc
        return (self.mw.state == "deckBrowser" and dc.app.board_up() and dc._state.get("board_shown")
                and self.probe.settled(self.mw))

    def wait_board(self, what="the board"):
        yield self.r.until(self.board_up, 30, what)
        yield from self.helper()
        yield self.r.until(lambda: self.probe.settled(self.mw), 15, "the add-on to settle")
        yield from self.painted()

    def painted(self, web=None):
        """The page has painted twice since now (any page: no helper needed)."""
        yield self.js(pagejs.PAINT, web)
        for _ in range(50):
            got = yield self.js("window.__ctPainted === true", web)
            if got:
                return
            yield self.r.pause(20)

    def qt_open(self):
        """What Qt has open over Anki: a modal window, a popup menu, a window of its own."""
        from aqt.qt import QApplication
        out = []
        m = QApplication.activeModalWidget()
        if m is not None:
            out.append(("modal", m))
        p = QApplication.activePopupWidget()
        if p is not None:
            out.append(("popup", p))
        for w in QApplication.topLevelWidgets():
            if (w.isVisible() and w is not self.mw and id(w) not in self.baseline and w is not m and w is not p
                    and not type(w).__name__.startswith("QTip") and type(w).__name__ != "CustomLabel"):  # tooltips
                out.append(("window", w))
        return out

    def tidy_qt(self, keep=()):
        """Close what Qt has open, as a person would (Esc on a modal one, the
        window's close on the rest); return what it was. keep: class names left open."""
        seen, asked = [], {}
        for _ in range(8):
            found = [(k, w) for k, w in self.qt_open() if type(w).__name__ not in keep]
            if not found:
                break
            for kind, w in found:
                if id(w) in asked:
                    if asked[id(w)] < 2:  # still closing (Anki's Browser saves its note first)
                        asked[id(w)] += 1
                        continue
                    if hasattr(w, "_closeWindow"):
                        w._closeWindow()  # its editor never loaded offscreen: closed without the save
                    continue
                asked[id(w)] = 0
                desc = {"kind": kind, "cls": type(w).__name__, "title": _title(w)}
                if kind == "popup" and hasattr(w, "actions"):
                    desc["items"] = [a.text() for a in w.actions() if a.text()][:20]
                seen.append(desc)
                self.probe.note("windows", **desc)
                try:
                    w._may_close = True  # the plan window: closing with changes waiting asks first
                    if kind == "modal" and hasattr(w, "reject"):
                        w.reject()
                    else:
                        w.close()
                except RuntimeError:
                    pass
            yield self.r.until(lambda: self.probe.settled(self.mw), 10, "the add-on to settle after a window closed")
            yield self.r.pause(30)
        return seen

    def tidy_page(self):
        """Close what's open over the board (dcPop): Esc, as a person would."""
        closed = []
        if self.mw.state != "deckBrowser":
            return closed
        for _ in range(4):
            pop = yield self.js(pagejs.call("pop"))
            if not pop:
                break
            closed.append(pop)
            yield self.js(pagejs.call("esc"))
            yield self.r.until(lambda: self.probe.settled(self.mw), 10, "the add-on to settle after Esc")
        return closed

    def tidy(self):
        yield from self.tidy_qt()
        yield from self.tidy_page()

    # ---- boot ----
    def boot(self):
        mw = self.mw
        yield self.r.until(lambda: getattr(mw, "col", None) is not None and mw.state == "deckBrowser", 60,
                           "the Decks screen")
        dc = self.dc
        t_decks = time.perf_counter()  # 3.9.9: the Decks screen is up; from here to the board with its crew on it
        yield self.r.until(lambda: dc._state.get("entries") is not None, 30, "the board's first refresh")
        from aqt.qt import QApplication
        self.baseline = {id(w) for w in QApplication.topLevelWidgets() if w.isVisible()}
        yield from self.wait_board()
        first = time.perf_counter() - t_decks
        self.timings["board_first_draw_ms"] = round(first * 1000)
        self.check(f"boot: the board is drawn within {BOARD_MAX_S:g} s of the Decks screen", first <= BOARD_MAX_S,
                   f"{first:.1f} s", warn=True)
        # Magic search's how-to comes over the Decks screen once a person, a moment after it's drawn
        mf = __import__("due_crew.magic_flow", fromlist=["board_howto"])
        pop, t = "", time.perf_counter()
        # (3.11.6: the cheer that waits for me plays its show at launch now, where a second build of the Decks
        # screen used to throw it away; the how-to waits behind it, a show's twenty seconds at most, then its banner)
        while mf.board_howto() is not None and time.perf_counter() - t < HOWTO_MAX_S:
            pop = yield self.js(pagejs.call("pop"))
            if pop:
                break
            yield self.r.pause(50)
        self.check("boot: Magic search's how-to comes over the board once", pop == "dc-magic", repr(pop), warn=True)
        rows = yield self.js("document.querySelectorAll('#due-crew [onclick*=\"duecrew:profile:\"]').length")
        self.check("boot: the board shows the crew", (rows or 0) >= 4, f"{rows} profile links")
        yield from self.snap("00-board")
        if pop:
            yield from self.snap("00-howto")
            yield from self.esc_check(pop, None, "Magic search's how-to (shown by itself)")
        # 3.11.6: the launch's own push goes 8 s after the profile opens and redraws my row when it lands: the parts
        # after this one start once it has, so none of them opens a window in the turn the board is drawn under it
        # (how long the how-to waited for the show decided which did)
        yield self.r.until(lambda: time.perf_counter() - t_decks > LAUNCH_PUSH_S and not __import__("sys").modules["due_crew.glue.refresh"]._run.fetching,
                           LAUNCH_PUSH_S + 15, "the launch's push")
        yield self.r.pause(300)
        self.base_cfg = json.loads(json.dumps(dc.cfg()))
        self.base_state = {k: dc._state.get(k) for k in VIEW_STATE}

    # ---- the board's windows (dcPop) ----
    def real_key(self, web, key):
        """A key pressed in a web view, as Qt delivers a person's."""
        from aqt.qt import QApplication, QEvent, QKeyEvent, Qt
        web.setFocus()
        target = web.focusProxy() or web
        for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
            QApplication.sendEvent(target, QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier))

    def esc_check(self, pop, opener, label):
        """Esc closes the window over the board, and the key goes back to what opened it."""
        from aqt.qt import Qt
        self.probe.step = f"windows: {label}: Esc"
        self.real_key(self.mw.web, Qt.Key.Key_Escape)
        how = "a real Esc"
        gone = False
        for _ in range(40):
            now = yield self.js(pagejs.call("pop"))
            if now != pop:
                gone = True
                break
            yield self.r.pause(25)
        if not gone:
            how = "Esc in the page (Qt's key didn't reach it)"
            now = yield self.js(pagejs.call("esc"))
            gone = now != pop
        yield self.r.until(lambda: self.probe.settled(self.mw), 10, "settle")
        for _ in range(50):  # its fade (160 ms): the window leaves the page, then the key is wherever it went
            there = yield self.js("!!document.querySelector('[data-pop=\"%s\"]')" % pop)
            if not there:
                break
            yield self.r.pause(20)
        focus = yield self.js(pagejs.call("focusDesc"))
        rec = {"window": label, "id": pop, "esc_closes": gone, "how": how, "focus_after": focus, "opener": opener,
               "focus_back": (opener is None) or focus == opener}
        self.windows.append(rec)
        self.check(f"windows: Esc closes {label}", gone, how)
        if opener is not None:
            # 3.9.9: a failure, not a warning, once the Cheer window's key came back (its 🎉 pill hides
            # while the window's up; board/windows.py's close finds it again)
            self.check(f"windows: the key goes back to what opened {label}", rec["focus_back"],
                       f"focus on {focus!r}, opened by {opener!r}")

    def open_pop(self, cmd, want, label):
        """Press a board control that opens a window over the board; returns its id."""
        res = yield from self.press_cmd(cmd, view="windows", keep_open=True)
        if not res:
            self.check(f"windows: {label} opens", False, f"no control sends {cmd}")
            return ""
        pop = ""
        for _ in range(100):
            pop = yield self.js(pagejs.call("pop"))
            if pop:
                break
            yield self.r.pause(25)
        self.check(f"windows: {label} opens", pop == want, f"open: {pop!r}")
        if pop and self.pointer is not None:
            # the pointer is still where it pressed: what's under it now is the window's shade (Chromium
            # moves the hover there itself a moment after; offscreen it may not, so the robot says so)
            self.pointer_over(self.mw.web, *self.pointer)
            yield self.r.pause(40)
        if pop:
            yield from self.snap(f"10-{want}")
        return pop

    def dc_windows(self):
        yield from self.to_base()
        st = self.world.store
        # the Cheer window: Esc, then again and Send
        pop = yield from self.open_pop("cheerpick:dre", "dc-cheer", "the Cheer window")
        if pop:
            yield from self.esc_check(pop, "click cheerpick:dre", "the Cheer window")
        pop = yield from self.open_pop("cheerpick:dre", "dc-cheer", "the Cheer window (again)")
        if pop:
            self.probe.step = "windows: the Cheer window: Send"
            res = json.loads((yield self.js(pagejs.press_text("#dc-cheer button", "\U0001F389 Send"))))
            self.check("windows: the Cheer window's Send sends", res.get("found") and any(
                s.startswith("duecrew:cheersend:") for s in res.get("sent", [])), res)
            yield self.r.until(lambda: ("dre", "me") in st.cheers and self.probe.settled(self.mw), 10,
                               "the cheer to reach the server")
            self.check("windows: the cheer reached Dre (the fake server has it)", ("dre", "me") in st.cheers)
        # the bars grey with the window over the board; a click on the grey top bar closes it (app.veil)
        pop = yield from self.open_pop("cheerpick:dre", "dc-cheer", "the Cheer window (the bars' shade)")
        if pop:
            self.probe.step = "windows: the Cheer window: a click on the grey top bar"
            bar = self.mw.toolbar.web
            veiled = False
            for _ in range(100):
                veiled = yield self.js("(function(){var v=document.getElementById('dc-veil');"
                                       "return !!v && getComputedStyle(v).opacity !== '0'"
                                       " && v.style.pointerEvents === 'auto';})()", bar)
                if veiled:
                    break
                yield self.r.pause(20)
            self.check("windows: the top bar greys with the Cheer window", veiled)
            if veiled:
                n0 = len(self.probe.messages)
                yield self.js("document.getElementById('dc-veil').click()", bar)
                gone = False
                for _ in range(100):
                    gone = not (yield self.js(pagejs.call("pop")))
                    if gone:
                        break
                    yield self.r.pause(20)
                taps = [m for m in self.probe.messages[n0:] if m["msg"].startswith("duecrew:veiltap")]
                self.check("windows: a click on the grey top bar closes the Cheer window",
                           gone and taps and taps[0]["handled"], {"closed": gone, "sent": [m["msg"] for m in taps]})
                yield self.r.until(lambda: self.probe.settled(self.mw), 10, "settle")
                clear = yield self.js("(function(){var v=document.getElementById('dc-veil');"
                                      "return !v || v.style.pointerEvents === 'none';})()", bar)
                self.check("windows: the top bar clears with it", clear)
        # a crewmate's card
        pop = yield from self.open_pop("profile:max", "dc-profile", "a crewmate's card")
        if pop:
            yield from self.esc_check(pop, "click profile:max", "a crewmate's card")
        # 3.9.9: the board redrawn under it (a refresh landing while it's up, as it did now and then here):
        # the name that opened it is a new copy, and that copy gets the key back
        pop = yield from self.open_pop("profile:max", "dc-profile", "a crewmate's card, redrawn under it")
        if pop:
            self.probe.step = "windows: a crewmate's card: the board redrawn under it"
            yield self.js("[].forEach.call(document.querySelectorAll('#due-crew a'), function (a) {"
                          " if ((a.getAttribute('onclick') || '').indexOf('duecrew:profile:max|') >= 0)"
                          " { a.setAttribute('data-robot-old', '1'); } })")
            self.dc._swap(self.dc.cfg())
            yield self.r.until(lambda: self.probe.settled(self.mw), 10, "settle")
            fresh = yield self.js("!document.querySelector('[data-robot-old]') && !!document.querySelector('[data-pop=\"dc-profile\"]')")
            self.check("windows: a redraw under a crewmate's card puts new rows under it, the card still up", fresh)
            yield from self.esc_check(pop, "click profile:max", "a crewmate's card, redrawn under it")
        # a sheet: Settings › You › the name's change; Esc, then its yes
        yield from self.press_cmd("settings", view="windows")
        yield from self.wait_board("Settings")
        pop = yield from self.open_pop("setname", "dc-sheet", "a sheet (Display name)")
        if pop:
            yield from self.esc_check(pop, "click setname", "a sheet")
        pop = yield from self.open_pop("setname", "dc-sheet", "a sheet (again)")
        if pop:
            self.probe.step = "windows: a sheet: its yes"
            yield self.js(pagejs.type_into("#dc-sheet input", "Robin Robot"))
            n0 = len(self.probe.messages)
            res = json.loads((yield self.js(pagejs.press_text("#dc-sheet .foot button.go", ""))) or "{}")
            yield self.r.until(lambda: st.users["me"]["name"] == "Robin Robot" and self.probe.settled(self.mw), 10,
                               "the new name to reach the server")
            got = [m for m in self.probe.messages[n0:] if m["msg"].startswith("duecrew:sheet:")]
            self.check("windows: a sheet's yes reaches its handler and the server",
                       got and got[0]["handled"] and st.users["me"]["name"] == "Robin Robot", res)
        yield from self.to_base()

    # ---- presses ----
    def press_cmd(self, cmd, view, keep_open=False, ev="click", keep=()):
        """Press the first control on the board that sends cmd."""
        items = yield from self.controls()
        it = next((x for x in items if x["cmd"] == cmd and x["ev"] == ev), None)
        if it is None:
            return None
        rec = yield from self.press(view, it, keep_open=keep_open, keep=keep)
        return rec

    def controls(self):
        got = yield self.js(pagejs.call("list", None))
        if got is None:
            yield from self.helper()
            got = yield self.js(pagejs.call("list", None))
        return json.loads(got or "[]")

    def blocking(self):
        """A modal window or a popup menu is up (a click's handler waits in it)."""
        return any(k in ("modal", "popup") for k, _w in self.qt_open())

    def press(self, view, it, keep_open=False, keep=()):
        """One press, as a person's: the control, then what Anki and the add-on
        did. keep_open: a window it opens over the board stays (the windows'
        checks); keep: the class names of Qt windows it opens that stay."""
        probe, mw = self.probe, self.mw
        key = f"{it['ev']} {it['cmd']}"
        self.pressed.add(key)
        self.per_name[_name(it["cmd"])] = self.per_name.get(_name(it["cmd"]), 0) + 1
        probe.step = f"{view}: {it['cmd']}"
        marks = {k: len(getattr(probe, k)) for k in ("messages", "errors", "js_errors", "windows", "links", "tooltips",
                                                       "network")}
        t = time.perf_counter()
        rec = {"view": view, "cmd": it["cmd"], "ev": it["ev"], "text": it.get("text", ""), "tag": it.get("tag"),
               "shown": it.get("shown"), "verdict": "ok", "why": ""}
        windows, pops = [], []
        try:
            if not it.get("shown"):
                # it shows on hover (a crewmate's Cheer pill): the pointer goes over its row first
                spot = yield self.js(pagejs.call("spot", it["ev"], it["cmd"], it["n"]))
                if spot:
                    xy = json.loads(spot)
                    self.pointer_over(mw.web, xy["x"], xy["y"])
                    yield self.r.pause(40)
                rec["hovered"] = bool((yield self.js(pagejs.call("shown", it["ev"], it["cmd"], it["n"]))))
            res = yield from self._press_js(it, False, windows)
            if not res.get("found"):
                rec.update(verdict="gone", why="the control left the page before its turn")
                self.presses.append(rec)
                return rec
            sent = res.get("sent") or []
            if not sent and it.get("reads"):
                res = yield from self._press_js(it, True, windows)
                sent = res.get("sent") or []
                rec["filled"] = True
            rec.update(did=res.get("did"), over=res.get("over") or "", sent=[clean(s) for s in sent])
            ours = [s for s in sent if s.startswith("duecrew:")]
            if ours:
                def arrived():
                    got = probe.messages[marks["messages"]:]
                    return (len(got) >= len(ours) and not probe.handling() and probe.settled(mw)) or self.blocking()
                yield self.r.until(arrived, PRESS_SECS, f"the add-on to handle {it['cmd']}")
                windows += (yield from self.tidy_qt(keep))
                yield self.r.until(lambda: not probe.handling() and probe.settled(mw), PRESS_SECS,
                                   f"the add-on to settle after {it['cmd']}")
            # what came over the board, closed as a person would
            if mw.state == "deckBrowser":
                if keep_open:
                    pop = yield self.js(pagejs.call("pop"))
                    pops = [pop] if pop else []
                else:
                    pops = yield from self.tidy_page()
            windows += (yield from self.tidy_qt(keep))
            if mw.state == "deckBrowser":
                yield self.js("1")  # what the handler drew on the board has run
        except Timeout as e:
            rec.update(verdict="stuck", why=str(e))
            try:
                windows += (yield from self.tidy_qt())
            except Timeout:
                pass
        got = probe.messages[marks["messages"]:]
        rec["secs"] = round(time.perf_counter() - t, 3)
        rec["windows"] = [w["cls"] + (": " + w["title"] if w.get("title") else "") for w in windows] + [
            "board window " + p for p in pops] + [f"{k} (kept open)" for k in keep]
        rec["links"] = [x["url"] for x in probe.links[marks["links"]:]]
        rec["tooltips"] = [x["text"] for x in probe.tooltips[marks["tooltips"]:]]
        rec["network"] = [x["host"] for x in probe.network[marks["network"]:]]
        rec["errors"] = [x["text"][-1500:] for x in probe.errors[marks["errors"]:]]
        rec["js_errors"] = [f"{x['src']}:{x['line']} {x['text']}" for x in probe.js_errors[marks["js_errors"]:]]
        # the verdict
        if rec["verdict"] == "ok":
            pending = list(got)
            handlers = []
            ours = [s for s in rec.get("sent", []) if s.startswith("duecrew:")]
            for c in ours:
                m = next((x for x in pending if x["msg"] == c), None)
                if m is None:
                    rec.update(verdict="lost", why=f"the page sent {c} and Anki never got it")
                    break
                pending.remove(m)
                handlers.append(m["handler"])
                if m.get("raised"):
                    rec.update(verdict="raised", why=m["raised"][-600:])
                elif not m["handled"] and rec["verdict"] == "ok":
                    rec.update(verdict="no handler", why=f"{c} reached Anki and nothing of the add-on's ran for it")
            rec["handlers"] = handlers
            if not ours and rec["verdict"] == "ok":
                rec.update(verdict="dead", why="pressed, and the page sent nothing")
        if rec["errors"] and rec["verdict"] in ("ok", "stuck"):
            rec.update(verdict="raised", why=rec["errors"][0][-600:])
        if rec["verdict"] not in ("ok", "gone"):
            rec["shot"] = self.shot(f"fail-{len(self.presses):03d}-{it['cmd'][:30]}")
        self.presses.append(rec)
        return rec

    def _press_js(self, it, fill, windows):
        """The press in the page; when a modal window holds the page's answer
        back, the window is closed first and what the page sent read after."""
        code = pagejs.call("press", it["ev"], it["cmd"], it["n"], fill)
        res = yield self.r.js(self.mw.web, code, 10.0, unless=self.blocking)
        if res is BLOCKED:
            yield self.r.until(lambda: self.probe.handling() or self.blocking(), 2, "the handler")
            windows += (yield from self.tidy_qt())
            res = yield self.js("JSON.stringify({found: true, blocked: true, sent: window.__ct ? window.__ct.sent : []})")
        return json.loads(res or "{}")

    # ---- views ----
    def sig(self):
        dc = self.dc
        c, st = dc.cfg(), dc._state
        return json.dumps([self.mw.state, [c.get(k) for k in VIEW_CFG],
                           [st.get(k) if k != "closet_open" else (st.get(k) or {}).get("tab") for k in VIEW_STATE]],
                          default=str, sort_keys=True)

    def snapshot(self):
        dc = self.dc
        return {"cfg": {k: json.loads(json.dumps(dc.cfg().get(k))) for k in VIEW_CFG if k in dc.cfg()},
                "state": {k: _copy(dc._state.get(k)) for k in VIEW_STATE}}

    def restore(self, snap, full_cfg=None):
        """Back to a view: its keys as they were, and the board drawn again."""
        dc, mw = self.dc, self.mw
        c = json.loads(json.dumps(full_cfg)) if full_cfg is not None else dc.cfg()
        for k in VIEW_CFG:
            if k in snap["cfg"]:
                c[k] = _copy(snap["cfg"][k])
            else:
                c.pop(k, None)
        dc.save_cfg(c)
        for k, v in snap["state"].items():
            dc._state[k] = _copy(v)
        if mw.state != "deckBrowser":
            yield self.r.do(lambda: mw.moveToState("deckBrowser"))
            yield self.r.until(lambda: mw.state == "deckBrowser", 15, "the Decks screen")
        else:
            yield self.r.do(dc._rerender)
        yield from self.wait_board()

    def rebase(self):
        """What a part set up (a plan, the You box's list) stays for the rest:
        the base config is now's, but for the view's own keys."""
        c = json.loads(json.dumps(self.dc.cfg()))
        for k in VIEW_CFG:
            if k in self.base_cfg:
                c[k] = self.base_cfg[k]
            else:
                c.pop(k, None)
        self.base_cfg = c

    def to_base(self):
        yield from self.tidy()
        yield from self.restore({"cfg": {k: self.base_cfg.get(k) for k in VIEW_CFG if k in self.base_cfg},
                                 "state": dict(self.base_state)}, full_cfg=self.base_cfg)

    def sweep_views(self):
        quick = self.args.quick
        pick = [w.strip().lower() for w in (self.args.views or "").split(",") if w.strip()]
        for name, path in VIEWS:
            if pick and not any(w in name.lower() for w in pick):
                continue
            yield from self.to_base()
            ok = True
            for cmd in path:
                self.probe.step = f"{name}: to it"
                rec = yield from self.press_cmd(cmd, view=name)
                if rec is None or rec["verdict"] != "ok":
                    ok = False
                    self.check(f"views: {name} is reached by {cmd}", False,
                               "no control sends it" if rec is None else rec["why"])
                    break
                if self.mw.state == "deckBrowser":
                    yield from self.wait_board(name)
            if not ok:
                self.views.append({"name": name, "ok": False})
                continue
            snap, sig = self.snapshot(), self.sig()
            shot = yield from self.snap("20-" + name)
            items = yield from self.controls()
            view = {"name": name, "ok": True, "shot": shot, "controls": len(items), "pressed": 0,
                    "commands": sorted({f"{it['ev']} {it['cmd']}" for it in items})}
            self.views.append(view)
            self.check(f"views: {name} shows", True, f"{len(items)} controls")
            for _ in range(8 if quick else 150):
                items = yield from self.controls()
                todo = [it for it in items if self.wanted(it)]
                if not todo:
                    break
                yield from self.press(name, todo[0])
                view["pressed"] += 1
                if self.sig() != sig or self.mw.state != "deckBrowser":
                    yield from self.tidy()
                    yield from self.restore(snap)
                else:
                    yield from self.helper()
        yield from self.to_base()
        yield from self.magic_window()

    def wanted(self, it):
        key = f"{it['ev']} {it['cmd']}"
        if key in self.pressed or it["cmd"] in NAV:
            return False
        name = _name(it["cmd"])
        why = SKIP.get(it["cmd"]) or SKIP.get(name)
        if why:
            self.skipped.setdefault(it["cmd"], why)
            return False
        if it.get("off"):
            self.skipped.setdefault(it["cmd"], "disabled where it was")
            return False
        if name in REPEATS and self.per_name.get(name, 0) >= REPEATS[name]:
            self.skipped.setdefault(name + ":…", f"the same wiring as the first {REPEATS[name]}")
            return False
        return True

    def magic_window(self):
        """Magic search's window: open from the board, a search typed, closed."""
        from aqt.qt import QApplication
        self.probe.step = "Magic search: open"
        rec = yield from self.press_cmd("magic", view="Magic search", keep=("MagicWindow",))
        win = yield self.r.until(lambda: next((w for w in QApplication.topLevelWidgets()
                                               if type(w).__name__ == "MagicWindow" and w.isVisible()), None),
                                 10, "Magic search's window")
        yield self.r.until(lambda: self.probe.settled(self.mw), 10, "settle")
        ready = False
        for _ in range(100):
            ready = yield self.js("!!(window.dcMagic && document.querySelector('input, textarea'))", win.web)
            if ready:
                break
            yield self.r.pause(30)
        self.check("Magic search: its window opens from the board", rec is not None and rec["verdict"] == "ok" and ready,
                   rec and rec.get("windows"))
        yield self.js(pagejs.type_into("input, textarea", "Cardio"), win.web)
        try:
            yield self.r.until(lambda: str(win.face.text).strip() == "Cardio" and not win.face.busy
                               and self.probe.settled(self.mw), 10, "Magic search to read what was typed")
            self.check("Magic search: what's typed reaches it", True)
        except Timeout:
            self.check("Magic search: what's typed reaches it", False, repr(win.face.text))
        # the window is as tall as what's in it
        fits = None
        for _ in range(60):
            need = yield self.js("Math.ceil(document.querySelector('.dcm').getBoundingClientRect().height)", win.web)
            fits = (need, win.height())
            if need and abs(win.height() - need) <= 4:
                break
            yield self.r.pause(50)
        self.check("Magic search: its window is as tall as what it found", bool(fits and fits[0]) and abs(fits[1] - fits[0]) <= 4,
                   "the page %s, the window %s" % (fits or (None, None)))
        # two asks in a row and the first one's word coming late (a Mac's window manager): still not a drag;
        # a height nobody asked for is one, and the window keeps it
        from aqt.qt import QResizeEvent, QSize
        w0, h0 = win.width(), win.height()
        win.fit_to(h0 + 40)
        win.fit_to(h0 + 90)
        win.resizeEvent(QResizeEvent(QSize(w0, h0 + 40), QSize(w0, h0)))
        late = win._mine
        win.fit_to(h0)
        self.check("Magic search: a late word about a size it asked for isn't taken for a drag", late is False and win.height() == h0,
                   (late, win.height(), h0))
        yield from self.snap("30-magic-search", win.web)
        win.resizeEvent(QResizeEvent(QSize(w0, h0 + 333), QSize(w0, h0)))
        self.check("Magic search: dragged to a size, it keeps it", win._mine is True)
        self.probe.step = "Magic search: close"
        win.close()
        yield self.r.until(lambda: not any(type(w).__name__ == "MagicWindow" and w.isVisible()
                                           for w in QApplication.topLevelWidgets()), 10, "the window to close")
        self.check("Magic search: its window closes", True)
        # opened on a search already typed (the Decks field's Enter): the page says its height before Anki's
        # bridge is up; the window must still get it
        self.probe.step = "Magic search: open on what's typed"
        from due_crew import magic_flow
        from due_crew.ui.magic_window import START_H
        win = magic_flow.open_search("Cardio")
        fits = None
        for _ in range(120):
            need = yield self.js("window.dcMagic ? Math.ceil(document.querySelector('.dcm').getBoundingClientRect().height) : 0", win.web)
            fits = (need, win.height())
            if need and abs(win.height() - need) <= 4:
                break
            yield self.r.pause(50)
        self.check("Magic search: opened on a search already typed, its window is as tall as what it found",
                   bool(fits and fits[0] > START_H + 40) and abs(fits[1] - fits[0]) <= 4, "the page %s, the window %s" % (fits or (None, None)))
        yield from self.snap("31-magic-search-typed", win.web)
        win.close()
        yield self.r.until(lambda: not any(type(w).__name__ == "MagicWindow" and w.isVisible()
                                           for w in QApplication.topLevelWidgets()), 10, "the window to close")

    # ---- the top bar's widget (a script's own buttons: the Fifteen's chip, the room's) ----
    def top_bar(self):
        """Every button the top bar's Due Crew widget has, pressed in turn as
        it changes (▶ Fifteen? starts one; its chip then has its own). A
        script's button that sends nothing may be the page's own (a fold):
        noted, not failed; one that sends a command no handler takes fails."""
        mw, probe = self.mw, self.probe
        yield from self.to_base()
        web = mw.toolbar.web
        yield from self.helper(web)
        sel = '[id^="dc-room-"]'
        done = set()
        for _ in range(4 if self.args.quick else 12):
            items = json.loads((yield self.js(pagejs.call("scripted", sel), web)) or "[]")
            todo = [x for x in items if x["key"] not in done]
            if not todo:
                break
            it = todo[0]
            done.add(it["key"])
            probe.step = f"top bar: {it['key']}"
            m0, e0 = len(probe.messages), len(probe.errors)
            res = yield self.r.js(web, pagejs.call("pressScripted", sel, it["i"]), 10.0, unless=self.blocking)
            windows = []
            if res is BLOCKED:
                windows += (yield from self.tidy_qt())
                res = yield self.js("JSON.stringify({found: true, sent: window.__ct ? window.__ct.sent : []})", web)
            res = json.loads(res or "{}")
            ours = [clean(x) for x in res.get("sent", []) if x.startswith("duecrew:")]
            try:
                yield self.r.until(lambda: (len(probe.messages) - m0 >= len(ours) and not probe.handling()
                                            and probe.settled(mw)) or self.blocking(), PRESS_SECS, "the handler")
                windows += (yield from self.tidy_qt())
            except Timeout as e:
                self.check(f"top bar: {it['key']} settles", False, e)
            if mw.state != "deckBrowser":
                yield from self.restore(self.snapshot())
            pops = yield from self.tidy_page()
            got = probe.messages[m0:]
            verdict, why, handlers = "ok", "", []
            for c in ours:
                m = next((x for x in got if x["msg"] == c), None)
                if m is None:
                    verdict, why = "lost", f"the page sent {c} and Anki never got it"
                    break
                handlers.append(m["handler"])
                if not m["handled"]:
                    verdict, why = "no handler", f"{c} reached Anki and nothing of the add-on's ran for it"
            errs = [x["text"][-1500:] for x in probe.errors[e0:]]
            if errs and verdict == "ok":
                verdict, why = "raised", errs[0][-600:]
            self.presses.append({"view": "Top bar", "cmd": ",".join(c.split("|")[0][8:] for c in ours) or "(none)",
                                 "ev": "click", "text": it["key"],
                                 "verdict": verdict if ours or verdict != "ok" else "page only",
                                 "why": why or ("" if ours else "a script's own button: it sent nothing to Anki"),
                                 "sent": ours, "handlers": handlers, "errors": errs,
                                 "windows": [w["cls"] for w in windows] + ["board window " + p for p in pops]})
            yield from self.helper(web)
        yield from self.snap("35-top-bar")
        # a Fifteen it started stops, from the board, as a person stops it (the rest runs without one)
        rooms = __import__("due_crew.rooms", fromlist=["my_room"])
        if rooms.room_model.is_fifteen(rooms.my_room()):
            yield from self.to_base()
            rec = yield from self.press_cmd("room15stop", view="Top bar")
            self.check("top bar: the Fifteen it started stops from the board", rec is not None and rec["verdict"] == "ok"
                       and not rooms.room_model.is_fifteen(rooms.my_room()), rec and rec["why"])

    # ---- the You box: two things to do ----
    def due_items(self):
        """Two things to do, typed into the You box's add line and Enter pressed:
        one for tomorrow (Upcoming), one for Later (its tab shows once it holds one)."""
        yield from self.to_base()
        for text in ("Robot notes later", "Robot quiz tomorrow"):
            self.probe.step = f"due: add {text!r}"
            n0 = len(self.probe.messages)
            ok = yield self.js(pagejs.type_into("#du-in", text))
            self.check(f"due: the You box takes {text!r}", ok)
            if not ok:
                return
            yield self.js("(function(){var i=document.getElementById('du-in');i.dispatchEvent(new KeyboardEvent("
                          "'keydown',{key:'Enter',bubbles:true,cancelable:true}));})()")
            adds = lambda: [m for m in self.probe.messages[n0:] if m["msg"].startswith("duecrew:dueadd:")]  # noqa: E731
            yield self.r.until(lambda: adds() and self.probe.settled(self.mw), 10, "the add to be handled")
            self.check(f"due: {text!r} is added", adds()[0]["handled"], adds()[0])
            yield from self.wait_board()
        items = (self.dc.cfg().get("due_items") or [])
        self.check("due: both are in my list", sum(1 for x in items if "Robot" in json.dumps(x)) >= 2,
                   f"{len(items)} items")
        self.rebase()

    # ---- plans ----
    def plan_window(self):
        """Tools › Due Crew › Plans › Your plans…, as a person picks it; the window once its page is up."""
        from aqt.qt import QApplication
        mw, probe = self.mw, self.probe
        probe.step = "plans: Tools › Due Crew › Plans › Your plans…"
        act = _menu_action(mw.form.menuTools, ("Due Crew", "Plans", "Your plans…"))
        self.check("plans: Tools › Due Crew › Plans › Your plans… is there", act is not None)
        if act is None:
            return None
        yield self.r.do(act.trigger)
        win = yield self.r.until(lambda: next((w for w in QApplication.topLevelWidgets()
                                               if type(w).__name__ == "PlanWeb" and w.isVisible()), None),
                                 20, "the plan window")
        yield self.r.until(lambda: probe.settled(mw) and not win.busy, 15, "the plan window to load")
        for _ in range(200):
            ready = yield self.js("!!(window.dcPlan && document.querySelector('#dcp .top'))", win.web)
            if ready:
                break
            yield self.r.pause(25)
        yield from self.helper(win.web)
        return win

    def plan_press(self, win, words, sel="button", nth=0, what=None, sends=True):
        """A button in the plan window by its words, as a pointer presses it.
        sends: it must send the window a command, and a handler must take it."""
        probe, mw, web = self.probe, self.mw, win.web
        probe.step = f"plans: {what or words}"
        n0 = len(probe.plan_messages)
        res = yield self.r.js(web, pagejs.press_text(sel, words, nth), 10.0, unless=lambda: not _open(win))
        if res is BLOCKED or res is None:
            # the window closed with the press (Close): its page's answer went with it; Anki's side says what came
            got = probe.plan_messages[n0:]
            res = json.dumps({"found": bool(got), "sent": [m["msg"] for m in got], "closed": True})
        res = json.loads(res or "{}")
        there = bool(res.get("found") and not res.get("off"))
        if not sends:  # a menu's button: the page opens the menu, nothing goes to Anki
            self.check(f"plans: {what or words} is there", there, res)
            return there
        sent = [x for x in res.get("sent", []) if x.startswith("dcplan:")]
        self.check(f"plans: {what or words} sends its command", there and sent,
                   res if not there else ("pressed, and the page sent nothing" if not sent else sent))
        if not (there and sent):
            self.shot(f"fail-plans-{(what or words)[:24]}", web)
            return False
        yield self.r.until(lambda: len(probe.plan_messages) >= n0 + len(sent) and probe.settled(mw)
                           and not (_open(win) and win.busy), 15, f"the plan window to handle {words}")
        got = probe.plan_messages[n0:]
        ok = got and all(m["handled"] for m in got)
        self.check(f"plans: {what or words} reaches its handler", ok, [(m["name"], m["handled"]) for m in got])
        if _open(win):
            yield self.r.js(web, "1", 10.0, unless=lambda: not _open(win))
        return ok

    def add_set(self, win, name):
        """Add › A set…, its name typed, Put it on."""
        web = win.web
        if not (yield from self.plan_press(win, "Add", "button.b.pri", what="Add", sends=False)):
            return False
        if not (yield from self.plan_press(win, "A set", ".menu .mi", what="Add › A set…")):
            return False
        yield self.js(pagejs.type_into(".veil .sheet input.in", name), web)
        return (yield from self.plan_press(win, "Put it on", ".veil .sheet .acts button", what="the set's Put it on"))

    def plans(self):
        yield from self.to_base()
        mw, probe, st = self.mw, self.probe, self.world.store
        # New plan › Start empty: a name, the deck, Start it
        win = yield from self.plan_window()
        if win is None:
            return
        web = win.web
        self.check("plans: no plans yet, so it opens on New plan", win.new is not None)
        yield from self.snap("40-plan-new", web)
        if not (yield from self.plan_press(win, "Start empty")):
            return
        yield self.r.until(lambda: (win.new or {}).get("step") == "empty", 10, "Start empty's screen")
        yield self.js(pagejs.type_into(".newp input.in", "Robot plan"), web)
        course = self.built["decks"]["Course"]
        yield self.js("(function(){var s=document.querySelector('.newp select.in');s.value=%s;"
                      "s.dispatchEvent(new Event('change',{bubbles:true}));})()" % json.dumps(str(course)), web)
        yield self.r.until(lambda: (win.new or {}).get("deck") == course and probe.settled(mw), 10,
                           "the deck to be picked")
        yield from self.snap("41-plan-empty", web)
        if not (yield from self.plan_press(win, "Start it", ".nfoot button")):
            return
        if not (yield from self.plan_press(win, "Start it", ".veil .sheet .acts button", what="the sheet's Start it")):
            return
        yield self.r.until(lambda: win.new is None and win.pid and win.doc is not None and not win.busy
                           and probe.settled(mw), 30, "the new plan to load")
        pid = win.pid
        self.check("plans: the server has the new plan", pid in st.plans, pid)
        yield from self.tidy_plan_sheet(web)
        yield from self.snap("42-plan-made", web)
        # a set, saved at once: nobody else follows it yet
        saves = len(st.plan_log)
        if not (yield from self.add_set(win, "Robot set 1")):
            return
        yield self.r.until(lambda: len(st.plan_log) > saves and probe.settled(mw) and not win.busy, 15,
                           "the set to be saved")
        self.check("plans: with nobody else following, a set saves at once",
                   "Robot set 1" in _unit_names(self.world, pid))
        yield from self.plan_press(win, "Close", ".foot button", what="Close")
        yield self.r.until(lambda: not _open(win), 10, "the plan window to close")
        # Dre follows it: a change now waits under the plan till Review and send
        code = st.plans[pid].get("code")
        status, _ = self.world.call("dre", "POST", "/plans/follow", {"code": code})
        self.check("plans: Dre follows the plan (on his own computer)", status == 200, status)
        win = yield from self.plan_window()
        if win is None:
            return
        web = win.web
        yield self.r.until(lambda: win.pid == pid and win.doc is not None and probe.settled(mw), 15, "the plan")
        self.check("plans: the window counts Dre as following", win.followers() >= 1, win.followers())
        if not (yield from self.add_set(win, "Robot set 2")):
            return
        yield self.r.until(lambda: win.draft is not None and len(win.draft) >= 1 and probe.settled(mw), 10,
                           "the set to wait under the plan")
        yield from self.snap("43-plan-waiting", web)
        saves = len(st.plan_log)
        if not (yield from self.plan_press(win, "Review and send")):
            return
        ready = yield self.js("!!document.querySelector('.veil .sheet.wide')", web)
        self.check("plans: Review and send shows the changes", ready)
        yield from self.snap("44-plan-review", web)
        yes = yield self.js("(function(){var b=document.querySelector('.veil .sheet .acts button.pri');"
                            "return b?b.textContent:''})()", web)
        yield from self.plan_press(win, yes or "Send", ".veil .sheet .acts button",
                                   what="Review and send › " + (yes or "Send"))
        try:
            yield self.r.until(lambda: len(st.plan_log) > saves and probe.settled(mw) and not win.busy, 15,
                               "the send to reach the server")
        except Timeout:
            pass
        names = _unit_names(self.world, pid)
        self.check("plans: the fake server got the send (Robot set 2 is on the plan)",
                   len(st.plan_log) > saves and "Robot set 2" in names,
                   {"saves": len(st.plan_log) - saves, "sets": names})
        yield from self.snap("45-plan-sent", web)
        self.rebase()
        yield from self.plan_press(win, "Close", ".foot button", what="Close")
        try:
            yield self.r.until(lambda: not _open(win), 10, "the plan window to close")
            self.check("plans: the window closes", True)
        except Timeout:
            self.check("plans: the window closes", False, "still open (changes waiting?)")
            win._may_close = True
            win.close()

    def tidy_plan_sheet(self, web):
        """A first look at a new plan may come with a sheet (what it covers): closed, as Esc does."""
        open_ = yield self.js("!!document.querySelector('.veil')", web)
        if open_:
            yield from self.snap("42-plan-first-sheet", web)
            yield self.js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))", web)

    # ---- study ----
    def study(self):
        mw, probe = self.mw, self.probe
        yield from self.to_base()
        probe.step = "study: the deck"
        yield self.r.until(self.anki_idle, 10, "Anki's pages to load")
        res = json.loads((yield self.js(
            "(function(){var a=[].slice.call(document.querySelectorAll('a.deck')).filter(function(x){"
            "return x.textContent.trim()==='Course'})[0];if(!a)return '{}';a.click();return JSON.stringify({ok:1});})()"))
            or "{}")
        self.check("study: the deck is on the Decks screen", res.get("ok"))
        if not res.get("ok"):
            return
        t = time.perf_counter()
        yield self.r.until(lambda: mw.state == "overview", 10, "the deck's overview")
        for _ in range(200):
            ok = yield self.js("!!document.getElementById('study')")
            if ok:
                break
            yield self.r.pause(15)
        self.timings["deck_to_overview_ms"] = round((time.perf_counter() - t) * 1000)
        yield from self.snap("50-overview")
        probe.step = "study: Study Now"
        yield self.r.until(self.anki_idle, 10, "the overview's pages to load")
        yield self.js("document.getElementById('study').click()")
        t = time.perf_counter()
        n = 0
        while True:
            got = yield self.js("(function(){var q=document.getElementById('qa');return q?q.innerHTML.length:0;})()")
            n += 1
            if got and mw.state == "review":
                break
            if time.perf_counter() - t > 20:
                raise Timeout("no card 20 s after Study Now")
            yield self.r.pause(10)
        first = time.perf_counter() - t
        self.timings["first_card_ms"] = round(first * 1000)
        self.check(f"study: the first card shows within {FIRST_CARD_MAX_S:g} s of Study Now", first <= FIRST_CARD_MAX_S,
                   f"{first * 1000:.0f} ms")
        yield from self.snap("51-first-card")
        answers, shown, quick = [], [], []
        from aqt import gui_hooks as _gh
        stamp = lambda card: shown.append(time.perf_counter())  # noqa: E731
        _gh.reviewer_did_show_question.append(stamp)  # after the add-on's own: its work at a new card is in the time
        for i in range(5):
            probe.step = f"study: card {i + 1}"
            cid = mw.reviewer.card.id if mw.reviewer.card else None
            yield self.r.until(lambda: mw.reviewer.state == "question" and self.anki_idle(), 10, "the question")
            yield self.r.until(lambda: True, 1, "")
            t = time.perf_counter()
            yield self.js("(function(){var b=document.getElementById('ansbut');if(b){b.click();return 1}return 0})()",
                          mw.reviewer.bottom.web)
            try:
                yield self.r.until(lambda: mw.reviewer.state == "answer" and self.anki_idle(), 10, "the answer")
            except Timeout:
                bottom = yield self.js("document.body ? document.body.innerHTML.slice(0, 400) : ''",
                                       mw.reviewer.bottom.web)
                self.check("study: Show Answer shows the answer", False,
                           {"state": mw.state, "reviewer": mw.reviewer.state, "bottom bar": bottom,
                            "screens": self.probe.states[-8:]})
                raise
            if i == 0:
                yield from self.snap("52-answer")
                yield from self.panes()
            good = time.perf_counter()
            yield self.js("(function(){var b=document.querySelector('button[data-ease=\"3\"]');"
                          "if(b){b.click();return 1}return 0})()", mw.reviewer.bottom.web)
            yield self.r.until(lambda: mw.state != "review" or (mw.reviewer.card and mw.reviewer.card.id != cid
                                                                 and mw.reviewer.state == "question"),
                               10, "the next card")
            answers.append(round((time.perf_counter() - t) * 1000))
            if shown and shown[-1] > good:  # Good to the next question as Anki says it, not as the robot's poll finds it
                quick.append(round((shown[-1] - good) * 1000, 1))
            if mw.state != "review":
                break
        _gh.reviewer_did_show_question.remove(stamp)
        self.timings["answers_ms"] = answers
        self.timings["answers_shown_ms"] = quick
        self.check("study: five cards answered (Show Answer, Good)", len(answers) == 5, answers)
        probe.step = "study: back to Decks"
        if mw.state == "review":  # 3.11.3: a pane open as the review ends goes with it
            from due_crew import cards as _cards
            from due_crew.ui import panes as _panes
            yield self.r.do(lambda: _cards.hook_edit())
            yield self.r.until(lambda: _panes.current() is not None, 5, "a pane before leaving")
            yield self.r.do(lambda: mw.moveToState("deckBrowser"))
            yield self.r.until(lambda: mw.state == "deckBrowser", 10, "the Decks screen")
            self.check("panes: a pane open as the review ends goes with it", _panes.current() is None)
        yield self.r.do(lambda: mw.moveToState("deckBrowser"))
        yield from self.wait_board("the board after studying")
        yield from self.snap("53-board-after")
        yield from self.asked_board()
        # the board's clicks after a review (3.9.1's release blocker: the Decks page's key): each still lands
        for cmd in ("period:week", "profile:dre", "refresh", "settings", "setclose", "duetab:upcoming", "duetick:"):
            items = yield from self.controls()
            it = next((x for x in items if x["ev"] == "click" and (x["cmd"] == cmd or
                                                                  (cmd.endswith(":") and x["cmd"].startswith(cmd)))), None)
            if it is None:
                self.check(f"study: after a review, {cmd} is on the board", False)
                continue
            rec = yield from self.press("After a review", it)
            self.check(f"study: after a review, {it['cmd']} still reaches its handler", rec["verdict"] == "ok", rec["why"])
            if mw.state != "deckBrowser":
                yield from self.to_base()

    # ---- the review screen's panes (3.11.3): the ask, my tip, the tips on a card ----
    def panes(self):
        """On a card's answer side, as a person would: each opens inside Anki's window (never a window of its
        own: that took a full-screen Mac out of the review), typing in one never answers the card, what it
        says is kept, it drags and comes back where it was left, and it goes when the review does."""
        import due_crew.words
        from aqt.qt import QApplication, QPoint, Qt
        from PyQt6.QtTest import QTest
        from due_crew import app, cards, hooks
        from due_crew.ui import panes
        mw, probe = self.mw, self.probe
        probe.step = "panes: the ask"
        card = mw.reviewer.card
        guid = card.note().guid
        # the windows a person would see (a tooltip is Anki's own passing word, not a window)
        tops = lambda: sorted(type(w).__name__ for w in QApplication.topLevelWidgets()  # noqa: E731
                              if w.isVisible() and w.windowType() != Qt.WindowType.ToolTip)
        before = tops()
        same = lambda: mw.state == "review" and mw.reviewer.card is not None and mw.reviewer.card.id == card.id \
            and mw.reviewer.state == "answer"  # noqa: E731
        app.client().session["ask_to"] = app.client().session.get("ask_to") or 12
        yield self.r.do(lambda: cards.ask())
        yield self.r.until(lambda: panes.current() is not None, 5, "the ask's pane")
        pane = panes.current()
        self.check("panes: the ask opens inside Anki's window, not as a window of its own",
                   not pane.isWindow() and pane.window() is mw and tops() == before and mw.rect().contains(pane.geometry()),
                   {"windows": tops(), "before": before, "at": str(pane.geometry())})
        yield from self.snap("52a-ask")
        QTest.keyClicks(pane.text, "why 1 2 3 4")
        QTest.keyClick(pane.text, Qt.Key.Key_Space)
        yield self.r.pause(200)
        self.check("panes: typing in the ask (1-4, Space) never answers the card", same() and pane.text.text() == "why 1 2 3 4 ",
                   {"state": mw.state, "typed": pane.text.text()})
        home = QPoint(pane.pos())
        QTest.mousePress(pane.grip, Qt.MouseButton.LeftButton, pos=QPoint(60, 10))
        QTest.mouseMove(pane.grip, QPoint(60 - 180, 10 + 90))
        QTest.mouseRelease(pane.grip, Qt.MouseButton.LeftButton, pos=QPoint(60, 10))
        yield self.r.pause(100)
        left = QPoint(pane.pos())
        self.check("panes: dragged by its top bar, it moves and stays inside the window",
                   left != home and mw.rect().contains(pane.geometry()) and app.cfg().get("ask_pos") == [left.x(), left.y()],
                   {"from": str(home), "to": str(left), "kept": app.cfg().get("ask_pos")})
        QTest.keyClick(pane.text, Qt.Key.Key_Return)
        yield self.r.until(lambda: panes.current() is None, 5, "the ask to go")
        yield self.r.until(self.anki_idle, 10, "the ask's sync")
        flags = [f for f in app.client().session.get("tricky") or [] if f.get("guid") == guid]
        self.check("panes: Enter asks: the card is flagged with my line, the pane is gone and the card is still up",
                   len(flags) == 1 and flags[0].get("q") == "why 1 2 3 4" and same(), {"flags": flags, "state": mw.state})
        probe.step = "panes: my tip"
        yield self.r.do(lambda: cards.hook_edit())
        yield self.r.until(lambda: panes.current() is not None, 5, "the tip's pane")
        pane = panes.current()
        self.check("panes: the tip opens inside Anki's window, where the ask was left",
                   not pane.isWindow() and tops() == before and (pane.x(), pane.y()) == (left.x(), left.y()),
                   {"windows": tops(), "at": str(pane.pos()), "left": str(left)})
        words = ("Loop diuretics block the pump in the thick ascending limb, so calcium that would have followed the positive "
                 "lumen leaves in the urine: loops lose calcium. Thiazides do the opposite in the distal tubule.")
        QTest.keyClicks(pane.text, words + " 1 2")
        yield self.r.pause(200)
        yield from self.snap("52b-tip")
        self.check("panes: typing a tip never answers the card either", same())
        QTest.keyClick(pane.text, Qt.Key.Key_Return)
        yield self.r.until(lambda: panes.current() is None, 5, "the tip to go")
        yield self.r.until(self.anki_idle, 10, "the tip's send")
        self.check("panes: a tip of a paragraph is kept whole", hooks.get(guid) == words + " 1 2" and same(),
                   {"kept": hooks.get(guid)})
        probe.step = "panes: the tips on a card"
        crew = next((e["user_id"] for e in app._state["entries"] or [] if not e.get("you")), None)
        if crew:
            cl = app.client()
            cl.session.setdefault("cards", {})[guid] = {"knows": [], "tips": [{"from": crew, "text": words, "helped": False}]}
            yield self.r.do(lambda: cards.show_tips())
            yield self.r.until(lambda: panes.current() is not None, 5, "the tips' pane")
            pane = panes.current()
            row = pane.rows.get(crew)
            self.check("panes: the tips open inside Anki's window, each tip whole, with Helped and Hide and the way to mine",
                       not pane.isWindow() and tops() == before and row is not None and row["words"].text() == words
                       and row["helped"] is not None and pane.add_btn.text() == due_crew.words.t("Your tip"),
                       {"windows": tops(), "rows": list(pane.rows), "add": pane.add_btn.text(),
                        "words": row["words"].text()[:60] if row else None, "window": pane.isWindow()})
            yield from self.snap("52c-tips")
            QTest.keyClick(pane, Qt.Key.Key_Escape)
            yield self.r.until(lambda: panes.current() is None, 5, "Esc to close the tips")
            self.check("panes: Esc closes a pane and the card is as it was", same())
            cl.session["cards"].pop(guid, None)
        yield self.r.do(lambda: cards.hook_edit())
        yield self.r.until(lambda: panes.current() is not None, 5, "the tip's pane again")
        pane = panes.current()
        self.check("panes: my tip comes back as I wrote it, with Take it off", pane.text.words() == words + " 1 2" and not pane.remove_btn.isHidden())
        pane.remove_btn.click()
        yield self.r.until(lambda: panes.current() is None, 5, "the tip to go")
        yield self.r.until(self.anki_idle, 10, "the tip's taking down")
        self.check("panes: Take it off takes it off", hooks.get(guid) == "" and same())
        app.client().session["tricky"] = [f for f in app.client().session.get("tricky") or [] if f.get("guid") != guid]
        c = app.cfg()
        c.pop("ask_pos", None)
        app.save_cfg(c)
        yield from self.asked_lands(card, same)
        del due_crew

    def asked_lands(self, card, same):
        """3.11.3: a crewmate asks me alone about another card of mine while I review: the top bar counts it,
        their Pip brings it to the card I'm on, Answer opens the tip's pane on my own copy (inside Anki's
        window), and looked at, the count goes. The dot, clicked, does the same."""
        from aqt.qt import Qt
        from PyQt6.QtTest import QTest
        from due_crew import cards, room_model, rooms, together
        from due_crew.app import _state
        from due_crew.ui import panes
        from due_crew.words import t as _w  # (an earlier part may have left another language on)
        mw, probe = self.mw, self.probe
        probe.step = "asked: a crewmate's ask arrives"
        who = next((e for e in _state["entries"] or [] if not e.get("you")), None)
        other = mw.col.db.scalar("SELECT guid FROM notes WHERE guid != ? LIMIT 1", card.note().guid)
        if who is None or not other:
            self.check("asked: a crewmate and another card to ask about", False)
            return
        w = together._wrap_data()
        was_seen, was_tricky = w.get("asked_seen"), list(who.get("tricky") or [])
        w.pop("asked_seen", None)
        who["tricky"] = was_tricky + [{"guid": other, "mine": True, "q": "why this one?", "deck": "Course", "at": "2020-01-01"}]
        idx = len(who["tricky"]) - 1
        cards._Arrive.said.clear()
        top = mw.toolbar.web
        dot_js = "(function(){var d=document.getElementById('dc-asked-dot');return d?d.textContent+'|'+(d.parentElement.id||'body'):''})()"
        try:
            yield self.r.do(rooms.refresh_widgets)
            yield self.r.pause(200)
            dot = yield self.js(dot_js, top)
            self.check("asked: the top bar counts what's waiting for me, on my Pip's chip", str(dot).startswith("1|"), dot)
            yield from self.snap("52d-asked-dot")
            yield self.r.do(lambda: cards._arrive(mw.reviewer.card))
            said_js = "(function(){var c=document.getElementById('dc-knows-card');return c?c.textContent:''})()"
            yield self.r.until(lambda: True, 1, "")
            yield self.r.pause(400)
            said = yield self.js(said_js, mw.reviewer.web)
            first = str(who.get("name") or "").split(" ")[0]
            self.check("asked: their Pip brings it to the card I'm on: who asked, what, Answer and Not now",
                       first in str(said) and "why this one?" in str(said) and _w("Answer") in str(said) and _w("Not now") in str(said)
                       and (who["user_id"], other) in cards._Arrive.said, said)
            yield from self.snap("52e-asked-arrives")
            yield self.js("pycmd('duecrew:knowsanswer:%s:%d|%s');1" % (who["user_id"], idx, room_model.CMD_KEY), mw.reviewer.web)
            yield self.r.until(lambda: panes.current() is not None, 5, "the tip's pane for the ask")
            pane = panes.current()
            words = " ".join(x.text() for x in pane.findChildren(type(pane.findChildren(__import__("aqt").qt.QLabel)[0])))
            self.check("asked: Answer opens the tip's pane inside Anki's window, saying whose ask and which card (my own copy's words)",
                       not pane.isWindow() and "why this one?" in words and words.count("\u201c") >= 2 and same(), words)
            yield self.r.pause(150)
            dot = yield self.js(dot_js, top)
            self.check("asked: looked at, the count goes", dot == "", dot)
            yield from self.snap("52f-asked-answer")
            QTest.keyClick(pane, Qt.Key.Key_Escape)
            yield self.r.until(lambda: panes.current() is None, 5, "Esc to close the answer")
            probe.step = "asked: the dot, clicked"
            w.pop("asked_seen", None)
            yield self.r.do(cards.asked_dot)
            yield self.r.pause(150)
            yield self.js("(function(){var d=document.getElementById('dc-asked-dot');if(d){d.click();return 1}return 0})()", top)
            yield self.r.until(lambda: panes.current() is not None, 5, "the dot's pane")
            self.check("asked: the dot, clicked while reviewing, opens the same pane; the card stays", panes.current() is not None and same())
            QTest.keyClick(panes.current(), Qt.Key.Key_Escape)
            yield self.r.until(lambda: panes.current() is None, 5, "Esc to close it")
        finally:
            who["tricky"] = was_tricky
            if was_seen is None:
                w.pop("asked_seen", None)
            else:
                w["asked_seen"] = was_seen
            yield self.r.do(cards.asked_dot)

    def asked_board(self):
        """3.11.3, on the board: a tip of mine that helped is said by the Pip of who it helped till I've seen
        it, and an ask I put off on an earlier day comes back once; each has its way off."""
        from due_crew import app, together
        from due_crew.app import _state
        from due_crew.words import t as _w
        probe = self.probe
        probe.step = "asked: the board's lines"
        who = next((e for e in _state["entries"] or [] if not e.get("you")), None)
        if who is None:
            return
        w = together._wrap_data()
        kept = {k: w.get(k) for k in ("asked_seen", "asked_nudged", "thanked", "helped")}
        was = list(who.get("tricky") or [])
        try:
            for k in kept:
                w.pop(k, None)
            who["tricky"] = was + [{"guid": "robot-guid-1", "mine": True, "deck": "Course", "at": "2020-01-01"}]
            w["asked_seen"] = {who["user_id"]: ["robot-guid-1"]}
            together.thanked_add([(who["user_id"], "Your tip on a Course card helped a robot.")])
            c = app.cfg()
            if c.get("period") == "decks":
                c["period"] = "today"
            yield self.r.do(lambda: app.swap(app.cfg()))
            yield from self.wait_board("the board with its lines")
            text = yield self.js("document.getElementById('due-crew').textContent")
            self.check("asked: the board says a tip of mine helped, and brings back an ask I put off",
                       "helped a robot" in str(text)
                       and _w("{who} is still stuck on a {deck} card", who=str(who.get("name") or "").split(" ")[0], deck="Course") in str(text),
                       str(text)[:300])
            yield from self.snap("53a-asked-board")
            for cmd in ("thankx:0", "askedagainx:" + who["user_id"]):
                yield self.js("(function(){var a=[].filter.call(document.querySelectorAll('#due-crew a'),function(x){"
                              "return (x.getAttribute('onclick')||'').indexOf(%s)>=0})[0];if(a){a.click();return 1}return 0})()" % json.dumps(cmd))
                yield self.r.pause(300)
                yield from self.wait_board("the board after " + cmd)
            text = yield self.js("document.getElementById('due-crew').textContent")
            self.check("asked: × takes each line off, and they stay off",
                       "helped a robot" not in str(text) and together.thanked() == []
                       and together.asked_again() == [], str(text)[:300])
        finally:
            who["tricky"] = was
            for k, v in kept.items():
                if v is None:
                    w.pop(k, None)
                else:
                    w[k] = v
            yield self.r.do(lambda: app.swap(app.cfg()))
            yield from self.wait_board("the board as it was")

    # ---- Quiet review, its rail, and Hold for a card's actions (3.11.3) ----
    def quiet(self):
        """Each behind its switch, off till asked for. On: Anki's top bar is put away and its own answer
        buttons still answer; the line (what's left, cut into it) and the held key's window
        are there; a Fifteen makes the line its clock; and as the review ends, or the switch goes off,
        everything is as Anki had it."""
        from aqt.qt import QApplication
        from due_crew import app, quiet_flow
        mw, probe = self.mw, self.probe
        yield from self.to_base()
        away = lambda: bool(getattr(mw.toolbarWeb, "hidden", False))  # noqa: E731  (Anki folds its bar away; the widget stays)
        probe.step = "quiet: off, nothing changes"

        def grey():  # a card with a ground of its own, as a big shared deck's has: the answers must stand on it
            for m in mw.col.models.all():
                if "#D1CFCE" not in m["css"]:
                    m["css"] += "\n.card { background-color: #D1CFCE; }\n"
                    mw.col.models.update_dict(m)
        yield self.r.do(grey)

        def enter():
            did = mw.col.decks.id_for_name("Course")
            mw.col.decks.select(did)
            mw.moveToState("review")
        yield self.r.do(enter)
        yield self.r.until(lambda: mw.state == "review" and mw.reviewer.card is not None and self.anki_idle(), 15, "a card")
        bottom = mw.reviewer.bottom.web
        has = lambda web, code: self.js(code, web)  # noqa: E731
        plain = yield has(bottom, "document.body.classList.contains('dc-quiet')")
        self.check("quiet: off by default, the review screen is Anki's own",
                   not plain and not away())
        probe.step = "quiet: on"
        c = app.cfg()
        c.update(quiet=True)
        app.save_cfg(c)
        yield self.r.do(quiet_flow.switched)
        yield self.r.until(lambda: away() and quiet_flow._Run.on, 5, "the quiet screen")
        yield self.r.until(self.anki_idle, 10, "its pages")
        on = yield has(bottom, "document.body.classList.contains('dc-quiet') && !!document.getElementById('dc-quiet-css')")
        line = yield has(mw.reviewer.web, "!!document.getElementById('dc-quiet-line')")
        self.check("quiet: the top bar is away, the bottom bar wears the quiet look, the line is on the card's page",
                   on and line and away(), {"bar": on, "line": line})
        web = mw.reviewer.web
        cut_js = ("(function(){var l=document.getElementById('dc-quiet-line');return JSON.stringify({bits:l?l.children.length:0,"
                  "pill:!!document.getElementById('dc-quiet-pill'),nums:(document.getElementById('dc-quiet-nums')||{}).textContent||'',"
                  "shown:(document.getElementById('dc-quiet-nums')||{style:{}}).style.display,"
                  "top:l?Math.round(l.getBoundingClientRect().top):-1})})()")
        anki = lambda: [str(n) for n in mw.reviewer._v3.counts()[1]]  # noqa: E731
        cut = json.loads((yield has(web, cut_js)) or "{}")
        kinds = 1 + sum(1 for n in mw.reviewer._v3.counts()[1] if n > 0)
        self.check("quiet: what's left is the line itself, at the page's very top, cut in what's done and what's left of each; "
                   "no pill, and the numbers (Anki's own) only on a hover",
                   cut.get("bits") == kinds and not cut.get("pill") and cut.get("nums") == "".join(anki()) and cut.get("shown") == "none"
                   and cut.get("top") == 0, cut)
        host, low = mw.form.centralwidget, mw.bottomWeb
        yield self.r.until(lambda: quiet_flow._Run.low is not None, 5, "the answers to float")
        yield self.r.pause(200)
        foot = yield has(mw.reviewer.web, "(function(){var f=document.getElementById('dc-quiet-foot');if(!f){return ''}var s=getComputedStyle(f),"
                                          "r=f.getBoundingClientRect();return [s.backgroundColor,Math.round(r.width)==innerWidth,Math.round(r.height),"
                                          "Math.round(r.bottom)==innerHeight,s.zIndex].join('|')})()")
        lift = yield has(mw.reviewer.web, "getComputedStyle(document.documentElement).getPropertyValue('--dc-quiet-lift').trim()"
                                          " + '|' + (document.getElementById('dc-quiet-pad') || {offsetHeight: 0}).offsetHeight")
        self.check("quiet: the card's page is the whole window (the top bar put away gives up its room); the answers float over the "
                   "middle of its foot, a corner each side left free; the page draws the bar's strip edge to edge in the card's colour, "
                   "under where a Pip stands, and leaves the answers room",
                   mw.web.geometry() == host.rect() and mw.mainLayout.indexOf(low) < 0 and mw.mainLayout.indexOf(mw.toolbarWeb) < 0
                   and low.x() == (host.width() - 600) // 2 and low.width() == 600 and low.geometry().bottom() == host.rect().bottom() and not mw.toolbarWeb.isVisible()
                   and lift == "%dpx|%d" % (low.height() + 14, low.height())
                   and foot == "rgb(209, 207, 206)|true|%d|true|50" % low.height(),
                   {"web": mw.web.geometry(), "low": low.geometry(), "lift": lift, "foot": foot})
        air = yield has(mw.reviewer.web, "(function(){var a=document.getElementById('dc-quiet-air'),q=document.getElementById('qa');"
                                         "return a&&q?(document.body.firstElementChild===a)+'|'+a.offsetHeight+'|'+"
                                         "Math.round(q.getBoundingClientRect().top-a.getBoundingClientRect().top):''})()")
        self.check("quiet: a little air: the card starts 12 px lower, by a spacer of ours before its holder", air == "true|12|12", air)
        yield from self.snap("54-quiet-question")
        probe.step = "quiet: a bubble by its Pip"
        from due_crew import cards as _cards
        seat_js = ("(function(){var c=document.getElementById('dc-knows-card');if(!c){return ''}var f=c.querySelector('[data-fig]'),"
                   "b=[].filter.call(c.children,function(x){return x!==f})[0];if(!b||!f){return ''}var r=b.getBoundingClientRect(),"
                   "p=f.getBoundingClientRect();return JSON.stringify({mb:getComputedStyle(b).marginBottom,right:Math.round(r.right),"
                   "left:Math.round(r.left),gap:Math.round(p.top-r.bottom),w:innerWidth})})()")

        def offer(words, side):
            view = {"kind": "hook", "text": words, "short": words, "ask": False, "cmd": "hookadd", "act": "Add a tip",
                    "peek": {"side": side, "uids": [_cards.ME], "head": words, "act": "Add a tip"}, "accent": list(_cards._accent())}
            _cards._peek_pips(view, {})
            _cards._show(view)
        yield self.r.do(lambda: offer("Add a tip for next time", "left"))
        yield self.r.pause(1200)
        small = json.loads((yield has(mw.reviewer.web, seat_js)) or "{}")
        small["bar"] = low.x()
        yield from self.snap("54a-quiet-bubble")
        yield self.r.do(lambda: mw.resize(900, mw.height()))  # a narrower window: the same bubble no longer fits its corner
        yield self.r.do(quiet_flow.apply)
        yield self.r.pause(300)
        yield self.r.do(lambda: offer("Add a tip for next time", "left"))
        yield self.r.pause(1200)
        wide = json.loads((yield has(mw.reviewer.web, seat_js)) or "{}")
        wide["bar"], wide["lift"] = low.x(), low.height() + 14
        yield self.r.do(lambda: _cards._show(None))
        yield self.r.do(lambda: mw.resize(1280, mw.height()))
        yield self.r.do(quiet_flow.apply)
        yield self.r.pause(300)
        self.check("quiet: a bubble that fits its corner sits by its Pip, as on any card; one that would reach under the answers "
                   "stands above them",
                   small.get("mb") == "26px" and small.get("right", 999) <= small["bar"] - 8
                   and wide.get("mb") == "%dpx" % wide["lift"] and wide.get("right", 0) > wide["bar"] - 8, {"small": small, "wide": wide})
        probe.step = "quiet: the pointer goes when it's still"
        yield self.js("document.dispatchEvent(new MouseEvent('mousemove', {bubbles: true}));1", mw.reviewer.web)
        yield self.r.pause(300)
        shown = yield has(mw.reviewer.web, "document.documentElement.classList.contains('dc-quiet-still')")
        yield self.r.pause(3100)
        gone = yield has(mw.reviewer.web, "document.documentElement.classList.contains('dc-quiet-still') && "
                                          "getComputedStyle(document.body).cursor")
        yield self.js("document.dispatchEvent(new MouseEvent('mousemove', {bubbles: true}));1", mw.reviewer.web)
        yield self.r.pause(150)
        again = yield has(mw.reviewer.web, "document.documentElement.classList.contains('dc-quiet-still')")
        self.check("quiet: the pointer is hidden after three seconds still over the card, and back at the first move",
                   not shown and gone == "none" and not again, {"at once": shown, "still": gone, "moved": again})
        probe.step = "quiet: its switch on the Fifteen's arrow"
        from due_crew import rooms as _rm
        yield self.r.do(lambda: _rm.set_quiet(False))
        yield self.r.until(lambda: not quiet_flow._Run.on and not app.cfg().get("quiet"), 5, "Quiet review off from the arrow")
        was_off = mw.mainLayout.indexOf(mw.bottomWeb) >= 0 and mw.toolbarWeb.isVisible()
        yield self.r.do(lambda: _rm.set_quiet(True))
        yield self.r.until(lambda: quiet_flow._Run.on and away() and quiet_flow._Run.low is not None, 5, "Quiet review on from the arrow")
        yield self.r.until(self.anki_idle, 10, "its pages")
        self.check("quiet: the arrow beside Fifteen? switches Quiet review off and on, mid-review, the bars as each says", was_off)
        probe.step = "quiet: a card at rest"
        from . import cpu
        # the card's settled (its colour asked again, the bar's slide done) and a Pip on it has gone to rest
        # (sev.REST_JS, 12 s after the last input), as on the board
        yield self.r.pause(14000)
        c0 = cpu.sample()
        yield self.r.pause(12000)
        used = cpu.percent(c0, cpu.sample())
        self.check(f"quiet: a card left alone on the quiet screen uses at most {CPU_REST_MAX:g}% of one core "
                   "(nothing of ours runs on a clock there)", used["total"] <= CPU_REST_MAX, used)
        probe.step = "quiet: Anki's own buttons still answer"
        cid = mw.reviewer.card.id
        yield self.js("(function(){var b=document.getElementById('ansbut');if(b){b.click();return 1}return 0})()", bottom)
        yield self.r.until(lambda: mw.reviewer.state == "answer" and self.anki_idle(), 10, "the answer")
        yield self.r.pause(600)  # (past the bar's own balance, which runs again 400 ms on)
        mid = yield has(bottom, "(function(){var t=document.querySelector('#middle table').getBoundingClientRect();"
                                "return Math.round(t.left+t.width/2-innerWidth/2)})()")
        self.check("quiet: the answers' row stands in the middle of the bar", abs(int(mid if mid is not None else 99)) <= 1, mid)
        look = yield has(bottom, "(function(){var b=document.querySelector('#middle button[data-ease=\"3\"]');if(!b){return ''}"
                                 "var s=getComputedStyle(b);return [s.borderTopWidth,s.backgroundColor,b.id].join('|')})()")
        self.check("quiet: the answers are plain words, Anki's own buttons underneath", str(look).startswith("0px|rgba(0, 0, 0, 0)"), look)
        grounds = yield has(bottom, "getComputedStyle(document.body).backgroundColor")
        card_bg = yield has(mw.reviewer.web, "getComputedStyle(document.body).backgroundColor")
        self.check("quiet: the answers stand on the card's own ground", grounds == card_bg, {"bar": grounds, "card": card_bg})
        yield from self.snap("55-quiet-answer")
        probe.step = "quiet: a picture behind the card"
        yield self.js("document.body.style.background='linear-gradient(90deg, rgb(200, 60, 60), rgb(60, 60, 200)) fixed';1", web)
        quiet_flow._Run.ground_card = None  # (a picture comes with the page; changed under a card here, it's asked as for a new one)
        yield self.r.do(quiet_flow.apply)
        yield self.r.pause(400)
        pic = json.loads((yield has(bottom, "(function(){var d=document.getElementById('dc-quiet-bg');if(!d){return '{}'}var r=d.getBoundingClientRect(),"
                                            "s=getComputedStyle(d);return JSON.stringify({x:Math.round(r.left),y:Math.round(r.top),w:Math.round(r.width),"
                                            "h:Math.round(r.height),img:s.backgroundImage.indexOf('linear-gradient')===0,att:s.backgroundAttachment,"
                                            "outer:getComputedStyle(document.getElementById('outer')).backgroundColor})})()")) or "{}")
        strip = yield has(web, "(function(){var s=getComputedStyle(document.getElementById('dc-quiet-foot'));"
                               "return (s.backgroundImage.indexOf('linear-gradient')===0)+'|'+s.backgroundAttachment})()")
        self.check("quiet: a picture that stays put behind the card runs through the bar: the page's strip shows it, and the bar's own copy "
                   "is a box the page's size set where the page stands behind it",
                   pic.get("img") and pic.get("att") == "scroll" and (pic.get("x"), pic.get("y")) == (-low.x(), -low.y())
                   and (pic.get("w"), pic.get("h")) == (mw.web.width(), mw.web.height()) and pic.get("outer") == "rgba(0, 0, 0, 0)"
                   and strip == "true|fixed", {"bar": pic, "strip": strip, "low": low.geometry()})
        yield from self.snap("55a-quiet-picture")
        yield self.js("document.body.style.removeProperty('background');1", web)
        quiet_flow._Run.ground_card = None
        yield self.r.do(quiet_flow.apply)
        yield self.r.pause(400)
        solid = yield has(bottom, "!document.getElementById('dc-quiet-bg')")
        strip = yield has(web, "getComputedStyle(document.getElementById('dc-quiet-foot')).backgroundImage")
        self.check("quiet: the picture gone, the bar and its strip are the card's solid colour again", solid and strip == "none", {"strip": strip})
        # how much script Quiet review sends for a card, once the page has what it keeps (the efficiency pass)
        yield self.r.pause(1100)  # (nothing of an earlier step's still on its way)
        sent = {"card": 0, "bar": 0, "n": 0}
        from due_crew import quiet as _quiet
        ours = (_quiet.GROUND_FIND[:40], "if(window.dcQuietCard", "window.dcQuietCard =", "(function(T){var n=",
                "document.body.style.setProperty('--dc-quiet-bg'", "(function(PX,MS")  # (the add-on's own, not this test's looks)
        real = {}

        def count(view, key):
            real[key] = (view, view.eval, view.evalWithCallback)

            def ev(js, _r=view.eval):
                if js.startswith(ours):
                    sent[key] += len(js)
                    sent["n"] += 1
                    sent.setdefault("what", []).append((key, len(js), js[:46]))
                return _r(js)

            def evc(js, cb, _r=view.evalWithCallback):
                if js.startswith(ours):
                    sent[key] += len(js)
                    sent["n"] += 1
                    sent.setdefault("what", []).append((key, len(js), js[:46]))
                return _r(js, cb)
            view.eval, view.evalWithCallback = ev, evc
        count(mw.reviewer.web, "card")
        count(bottom, "bar")
        left0 = sum(int(n) for n in anki())
        yield self.js("(function(){var b=document.querySelector('button[data-ease=\"3\"]');if(b){b.click();return 1}return 0})()", bottom)
        yield self.r.until(lambda: mw.state != "review" or (mw.reviewer.card and mw.reviewer.card.id != cid and mw.reviewer.state == "question"),
                           10, "the next card")
        yield self.r.until(self.anki_idle, 10, "the next card's page")
        wide = yield has(mw.reviewer.web, "(function(){var l=document.getElementById('dc-quiet-line');return l?parseFloat(l.firstChild.style.width):-1})()")
        cut = json.loads((yield has(web, cut_js)) or "{}")
        self.check("quiet: Good answers the card; the line moves on and its numbers count down with Anki",
                   mw.state == "review" and float(wide or 0) > 0 and sum(int(n) for n in anki()) <= left0 and cut.get("nums") == "".join(anki()) and away(),
                   {"line": wide, "left": (left0, cut.get("nums"))})
        yield self.js("(function(){var b=document.getElementById('ansbut');if(b){b.click();return 1}return 0})()", bottom)
        yield self.r.until(lambda: mw.reviewer.state == "answer" and self.anki_idle(), 10, "the next card's answer")
        yield self.r.pause(1100)  # (past the colour's second look, were there one)
        for view, ev, evc in real.values():
            view.eval, view.evalWithCallback = ev, evc
        self.check("quiet: a card (its question and its answer) costs little once the page has its drawing: under 1.5 KB of script to "
                   "the card's page, nothing to the bar (it was 25 KB a card)", sent["card"] <= 1500 and sent["bar"] == 0, sent)
        kinds = 1 + sum(1 for n in mw.reviewer._v3.counts()[1] if n > 0)
        yield from self.snap("55b-quiet-line")
        probe.step = "quiet: a Fifteen"
        from due_crew import rooms as _rooms
        yield self.r.do(lambda: _rooms.on_message("room15", ["duecrew", "room15"]))
        yield self.r.until(lambda: _rooms.my_room() is not None, 5, "a Fifteen")
        yield self.r.until(self.anki_idle, 10, "the Fifteen's pages")
        yield self.r.pause(300)
        clock = json.loads((yield has(web, "(function(){var l=document.getElementById('dc-quiet-line'),n=document.getElementById('dc-quiet-nums');"
                                           "return JSON.stringify({bits:l?l.children.length:0,say:n?n.textContent:'',tick:!!window.dcQuietTick,"
                                           "chip:!!document.getElementById('dc-room-bottom')||!!document.getElementById('dc-room-gutter')})})()")) or "{}")
        self.check("quiet: a Fifteen makes the line its clock, with the minutes left at its end, and no second clock on the card",
                   clock.get("bits") == 1 and clock.get("say", "").startswith("15") and clock.get("tick") and not clock.get("chip"), clock)
        yield from self.snap("55c-quiet-fifteen")
        from due_crew.app import client as _client
        _client().session.pop("room", None)
        yield self.r.do(_rooms.refresh_widgets)
        yield self.r.pause(300)
        back = yield has(web, "!window.dcQuietTick && document.getElementById('dc-quiet-line').children.length")
        self.check("quiet: the Fifteen over, the line is the sitting's again", back == kinds, {"bits": back})
        probe.step = "quiet: the answers, plain and hidden"
        from aqt.qt import QEvent as _QE, Qt as _Qt
        from PyQt6.QtTest import QTest as _QTest
        ink = lambda: has(bottom, "(function(){var b=document.querySelector('#middle button[data-ease=\"1\"]')||document.getElementById('ansbut');"  # noqa: E731
                                  "return b?getComputedStyle(b).color+'|'+b.id:''})()")
        if mw.reviewer.state != "answer":
            yield self.js("(function(){var b=document.getElementById('ansbut');if(b){b.click();return 1}return 0})()", bottom)
            yield self.r.until(lambda: mw.reviewer.state == "answer" and self.anki_idle(), 10, "an answer")
        red = yield ink()
        c = app.cfg()
        c["quiet_answers"] = "plain"
        app.save_cfg(c)
        yield self.r.do(quiet_flow.switched)
        yield self.r.pause(300)
        grey = yield ink()
        self.check("quiet: Plain takes the answers' colours off (one ink)", red != grey and "220, 38, 38" in str(red) and "220, 38, 38" not in str(grey),
                   {"colour": red, "plain": grey})
        yield self.r.do(lambda: mw.bottomWeb.setFocus())  # as after an answer given by a click: the bar holds the key
        c = app.cfg()
        c["quiet_answers"] = "hidden"
        app.save_cfg(c)
        yield self.r.do(quiet_flow.switched)
        yield self.r.pause(400)
        hid = yield has(mw.reviewer.web, "(document.getElementById('dc-quiet-pad')?1:0) + '|' + (document.getElementById('dc-quiet-foot')?1:0)")
        zone = quiet_flow._Run.zone
        self.check("quiet: Hidden: the bar is away, the card runs to the window's foot, and a strip that draws nothing waits there, "
                   "as wide as the bar",
                   not low.isVisible() and mw.mainLayout.indexOf(low) < 0 and hid == "0|0" and zone is not None and zone.isVisible()
                   and zone.geometry().bottom() == host.rect().bottom() and zone.height() == quiet_flow.ZONE
                   and zone.x() == low.x() and zone.width() == low.width(), {"low": low.isVisible(), "page": hid})
        yield from self.snap("55e-quiet-hidden")
        self.check("quiet: Hidden: the key is never left with the bar that went (an answer by a click, then hidden, still answers by key)",
                   not (QApplication.focusWidget() is not None and (QApplication.focusWidget() is low or low.isAncestorOf(QApplication.focusWidget()))))
        cid = mw.reviewer.card.id
        # (a moment first: in the whole run, a key sent the instant the bar went was lost about every time, and never
        # with a breath before it; a person is never that quick after a switch made on another screen)
        yield self.r.pause(600)
        if mw.reviewer.state != "answer":
            # the card may be on either side here (which, turned on how long the part before took); a key answers
            # from the answer side only, as in Anki: the answer first, by key, as a person would
            _QTest.keyClick(mw, _Qt.Key.Key_Space)
            yield self.r.until(lambda: mw.reviewer.state == "answer", 10, "the answer, by key (before the first answer)")
        if QApplication.focusWidget() is None:
            # the robot's window isn't always the active one by here (no window system under it; a person's is, or
            # there would be no key): made so, as a click on it would, and the card takes the key
            yield self.r.do(lambda: (mw.activateWindow(), mw.raise_(), mw.web.setFocus()))
            yield self.r.pause(400)
        print("quiet: Hidden, before the key:", mw.state, mw.reviewer.state, type(QApplication.focusWidget()).__name__, type(QApplication.activeWindow()).__name__)
        _QTest.keyClick(mw, _Qt.Key.Key_3)
        yield self.r.until(lambda: mw.reviewer.card is not None and mw.reviewer.card.id != cid and mw.reviewer.state == "question", 10,
                           "the next card, by key")
        _QTest.keyClick(mw, _Qt.Key.Key_Space)
        yield self.r.until(lambda: mw.reviewer.state == "answer", 10, "the answer, by key")
        self.check("quiet: hidden, the keys answer as ever (3, then Space), and the bar stays away", not low.isVisible() and mw.state == "review")
        QApplication.sendEvent(zone, _QE(_QE.Type.Enter))
        yield self.r.pause(150)
        out = low.isVisible()
        yield from self.snap("55f-quiet-hidden-out")
        QApplication.sendEvent(low, _QE(_QE.Type.Leave))
        yield self.r.until(lambda: not low.isVisible(), 3, "the answers to go again")
        self.check("quiet: the pointer at the foot brings the answers out, and leaving them puts them away", out and not low.isVisible())
        c = app.cfg()
        c.pop("quiet_answers", None)
        app.save_cfg(c)
        yield self.r.do(quiet_flow.switched)
        yield self.r.pause(400)
        self.check("quiet: back to Colour, the bar is there again with its strip under it",
                   low.isVisible() and quiet_flow._Run.zone is not None and not quiet_flow._Run.zone.isVisible())
        probe.step = "quiet: the bar comes back"
        from aqt.qt import QEvent as _QEvent
        from aqt.qt import QWidget as _QWidget
        inner = [mw.web] + mw.web.findChildren(_QWidget)  # the page's own widget is where Anki listens
        for w in inner:
            QApplication.sendEvent(w, _QEvent(_QEvent.Type.Leave))  # the pointer leaves the card for the window's edge
        yield self.r.pause(200)
        yield self.r.pause(500)  # the words' step down, and the bar after them
        down = yield has(mw.reviewer.web, "document.documentElement.classList.contains('dc-quiet-out') + '|' + "
                                          "Math.round(document.getElementById('qa').getBoundingClientRect().top - "
                                          "document.body.getBoundingClientRect().top - parseFloat(getComputedStyle(document.body).marginTop || 0)) + '|' + "
                                          "getComputedStyle(document.documentElement).getPropertyValue('--dc-quiet-top').trim() + '|' + "
                                          "document.documentElement.classList.contains('dc-quiet-anim')")
        tall = mw.toolbarWeb.height()
        back = not away() and mw.toolbarWeb.isVisible() and mw.toolbarWeb.pos().y() == 0 \
            and mw.web.geometry() == mw.form.centralwidget.rect() \
            and str(down).startswith("true|") and str(down).endswith("|%dpx|false" % tall)
        yield from self.snap("55d-quiet-top-bar-out")
        for w in inner:
            QApplication.sendEvent(w, _QEvent(_QEvent.Type.Enter))
        yield self.r.until(lambda: away(), 6, "the top bar to go again")
        self.check("quiet: the pointer leaving the card brings Anki's bar out over the page, the card's words stepped down from under it "
                   "by a transform (the page never resized or laid out again); coming back puts it away (Anki's own way)", back, down)
        yield self.r.until(lambda: not mw.toolbarWeb.isVisible(), 3, "the top bar's slide away")
        up = yield has(mw.reviewer.web, "document.documentElement.classList.contains('dc-quiet-out')")
        self.check("quiet: put away, the top bar slides off and the card's words are back at the top",
                   not mw.toolbarWeb.isVisible() and mw.web.geometry() == mw.form.centralwidget.rect() and not up)
        probe.step = "quiet: leaving"
        yield self.r.do(lambda: mw.moveToState("deckBrowser"))
        yield from self.wait_board("the board after a quiet review")
        gone = yield self.js("!document.getElementById('dc-quiet-line') && !document.getElementById('dc-quiet-foot')")
        self.check("quiet: as the review ends, the top bar is back and nothing of the quiet screen is left on the page", not away() and gone)
        self.check("quiet: and both bars stand in Anki's layout as they did, top, page, bottom",
                   [mw.mainLayout.indexOf(w) for w in (mw.toolbarWeb, mw.web, mw.bottomWeb)] == [0, 1, 2] and mw.toolbarWeb.isVisible(),
                   [mw.mainLayout.indexOf(w) for w in (mw.toolbarWeb, mw.web, mw.bottomWeb)])
        probe.step = "quiet: a second review, a narrow window, and out again"
        order = lambda: [mw.mainLayout.indexOf(w) for w in (mw.toolbarWeb, mw.web, mw.bottomWeb)]  # noqa: E731
        yield self.r.do(enter)
        yield self.r.until(lambda: mw.state == "review" and mw.reviewer.card is not None and self.anki_idle() and quiet_flow._Run.low, 15, "a card")
        size = mw.size()
        yield self.r.do(lambda: mw.resize(700, size.height()))
        yield self.r.do(quiet_flow.apply)
        narrow = order()
        yield self.r.do(lambda: mw.resize(size))
        yield self.r.do(quiet_flow.apply)
        wide = order()
        yield self.r.do(lambda: mw.moveToState("overview"))
        yield self.r.pause(300)
        mid = order()
        yield self.r.do(lambda: mw.moveToState("deckBrowser"))
        yield from self.wait_board("the board after a second quiet review")
        self.check("quiet: in a narrow window the answers stand under the card; wide again they float; and after any of it "
                   "the bars are where Anki has them (Overview, Decks)",
                   narrow == [-1, 0, 1] and wide == [-1, 0, -1] and mid == [0, 1, 2] and order() == [0, 1, 2]
                   and mw.toolbarWeb.isVisible() and mw.bottomWeb.isVisible(),
                   {"narrow": narrow, "wide": wide, "overview": mid, "decks": order()})
        c = app.cfg()
        for k in ("quiet",):
            c.pop(k, None)
        app.save_cfg(c)
        yield self.r.do(quiet_flow.switched)

    # ---- backgrounds ----
    def backdrop(self):
        """3.11.4: off, no page has a picture; on, the three pages draw one box each, the window's size, moved by
        where the page sits; the Look button opens its window from the Decks bar, a click there is drawn at
        once; a card sits on a sheet (its width a share of it when it varies) or its words on the picture, in
        the usual review and the quiet one; a moving scene rests; off again, nothing is left."""
        from due_crew import app, backdrop, backdrop_flow, quiet_flow
        mw, probe = self.mw, self.probe
        yield from self.to_base()
        webs = lambda: (mw.toolbar.web, mw.web, mw.bottomWeb)  # noqa: E731
        HAS = "!!document.getElementById('dc-bg')"
        BOX = "(function(){var b=document.getElementById('dc-bg');if(!b){return null;}var r=b.getBoundingClientRect();return [r.left,r.top,r.width,r.height];})()"

        def put(**kv):
            c = app.cfg()
            for k, v in kv.items():
                c["backdrop" + ("_" + k if k != "bg" else "")] = v
            app.save_cfg(c)
            backdrop_flow.apply()
        probe.step = "backdrop: a deck opened in the list"
        sub = {}

        def nest():
            sub["id"] = mw.col.decks.id("Course::Part one")
            sub["top"] = mw.col.decks.id_for_name("Course")
            mw.deckBrowser.refresh()
        yield self.r.do(nest)
        yield from self.wait_board()
        yield self.r.pause(400)
        rows = lambda: self.js("document.querySelectorAll('tr.deck').length")  # noqa: E731
        was, page = (yield rows()), app.page_of(mw.web)
        yield self.js("pycmd('collapse:%d')" % sub["top"])
        yield self.r.pause(500)
        now, page2 = (yield rows()), app.page_of(mw.web)
        self.check("fold: a deck opened or closed changes Anki's list", was is not None and now is not None and abs(now - was) == 1, str((was, now)))
        self.check("fold: and the page is not built again for it", page == page2 and self.board_up(), str((page, page2)))
        drag = yield self.js("!!(window.jQuery && jQuery('tr.deck').first().data('ui-draggable'))")
        self.check("fold: its rows can still be dragged", drag is True, str(drag), warn=True)
        yield self.js("pycmd('collapse:%d')" % sub["top"])
        yield self.r.pause(400)
        back = yield rows()
        self.check("fold: and again puts it back", back == was, str((was, back)))

        def unnest():
            mw.col.decks.remove([sub["id"]])
            mw.deckBrowser.refresh()
        yield self.r.do(unnest)
        yield from self.wait_board()
        probe.step = "backdrop: off"
        got = []
        for w in webs():
            got.append((yield self.js(HAS, w)))
        self.check("backdrop: off, no page has a picture", got == [False, False, False], str(got))
        look = yield self.js("!!document.getElementById('dc-look')", mw.bottomWeb)
        self.check("backdrop: the Look button is in the Decks bar", look is True)
        line = yield self.js("(function(){var l=document.getElementById('dc-look').getBoundingClientRect(),b=document.querySelector('#outer button:not(.dc-chip)').getBoundingClientRect();"
                             "return [Math.round(l.top+l.height/2), Math.round(b.top+b.height/2)];})()", mw.bottomWeb)
        self.check("backdrop: Look is on the line of Anki's own buttons", bool(line) and abs(line[0] - line[1]) <= 1, str(line))
        song = yield self.js("(function(){var s=document.getElementById('dc-song'),b=document.querySelector('#outer button:not(.dc-chip)').getBoundingClientRect();"
                             "if(!s){return null;}var r=s.getBoundingClientRect();return [Math.round(r.top+r.height/2), Math.round(b.top+b.height/2)];})()", mw.bottomWeb)
        folded = yield self.js("!!document.querySelector('#dc-dance.fold')")
        self.check("backdrop: the folded dance floor's chip is on that line too (when it's folded)",
                   (song is None and not folded) or (bool(song) and abs(song[0] - song[1]) <= 1), str((song, folded)))
        probe.step = "backdrop: the Look window"
        yield self.js("document.getElementById('dc-look').click()", mw.bottomWeb)
        yield self.r.until(lambda: True, 2, "a moment")
        yield self.r.pause(600)
        up = yield self.js("!!document.getElementById('dc-look-pop')")
        self.check("backdrop: the Look button opens its window", up is True)
        self.shot("70-look-window")
        yield self.js("[].slice.call(document.querySelectorAll('#dc-look-pop .lk-grid .lk-t'))[1].click()")
        yield self.r.pause(500)
        self.check("backdrop: a scene clicked is the setting", app.cfg().get("backdrop") == "day", str(app.cfg().get("backdrop")))
        got = []
        for w in webs():
            got.append((yield self.js(HAS, w)))
        self.check("backdrop: and every page draws it at once", got == [True, True, True], str(got))
        veil = yield self.js("(function(){var v=document.getElementById('dc-veil');return !!v&&v.style.opacity==='1';})()", mw.bottomWeb)
        self.check("backdrop: the bars are shaded with the window up", veil is True, str(veil))
        ways = yield self.js("document.querySelectorAll('#dc-look-pop .lk-way').length")
        self.check("backdrop: the two ways a card sits are pictures", ways == 2, str(ways))
        self.shot("71-look-window-sky")
        yield self.js("(function(){var p=document.getElementById('dc-look-pop');p.scrollTop=p.scrollHeight;})()")
        yield self.r.pause(200)
        self.shot("71b-look-window-foot")
        yield self.js("document.querySelector('#dc-look-pop .lk-foot button.go').click()")
        yield self.r.pause(400)
        same = yield self.js("(function(){var t=document.querySelector('center > table[cellpadding=\"3\"]'),b=document.getElementById('due-crew');"
                             "var f=b.querySelector('.dc-frame, .du, .dc-sheet')||b;return [getComputedStyle(t).backgroundColor, getComputedStyle(b).getPropertyValue('--dc-bg').trim()];})()")
        self.check("backdrop: the deck list's ground is the board's own", bool(same) and same[0] in ("rgb(255, 255, 255)",) or bool(same) and same[1] not in ("#ffffff", "#fff"), str(same))
        # as Anki measures its top bar (toolbar.adjustHeightToFit): the body's own min-height off, the page's height read
        tall = yield self.js("(function(){var b=document.body,was=b.style.minHeight;b.style.minHeight='0px';var h=document.documentElement.offsetHeight;"
                             "var v=getComputedStyle(document.querySelector('.header')).height;b.style.minHeight=was;return [h, v];})()", mw.toolbar.web)
        self.check("backdrop: the top bar's page is as tall as its tabs need, whatever the bar's height (Anki sizes the bar by it)",
                   bool(tall) and tall[0] < 60, str(tall))
        self.shot("72-decks-sky")
        probe.step = "backdrop: dark mode"
        from aqt.theme import theme_manager
        BG = "(function(){var b=document.getElementById('dc-bg');return b?getComputedStyle(b).backgroundImage.length+'|'+getComputedStyle(b).backgroundImage.slice(0,400):null;})()"
        day = yield self.js(BG)
        yield self.r.do(lambda: backdrop_flow.on_look(["duecrew", "look", "theme", "dark"]))
        yield self.r.pause(1500)
        yield from self.wait_board()
        yield self.r.pause(600)
        night = yield self.js(BG)
        pill = yield self.js("(function(){var t=document.querySelector('.toolbar'),h=document.querySelector('.hitem');return [getComputedStyle(t).backgroundColor, getComputedStyle(h).color];})()", mw.toolbar.web)
        brd = yield self.js("(function(){var b=document.getElementById('due-crew');return getComputedStyle(b).getPropertyValue('--dc-bg').trim();})()")
        self.check("dark: Look's Theme is Anki's own, and the Decks screen is drawn again for it (the night picture, the board dark)",
                   theme_manager.night_mode is True and day != night and night is not None and brd not in ("#ffffff", "#fff", ""), str((theme_manager.night_mode, brd)))
        self.check("dark: the top bar's pill is dark with light words", bool(pill) and pill[0] == "rgb(44, 44, 46)" and pill[1] != "rgb(2, 2, 2)", str(pill))
        up = yield self.js("!!document.getElementById('dc-look-pop')")
        self.check("dark: the Look window is open again, in its new colours", up is True)
        self.shot("72b-decks-dark-look")
        yield self.js("(function(){var d=document.querySelector('#dc-look-pop .lk-foot button.go');if(d){d.click();}})()")
        yield self.r.pause(400)
        self.shot("72c-decks-dark")
        ink2 = yield self.js("(function(){var c=document.querySelector('center > table[cellpadding=\"3\"] .review-count');return c?getComputedStyle(c).color:null;})()")
        pic = yield self.js("(function(){var b=document.getElementById('dc-bg');return /^url\\(\"data:image\\/jpeg/.test(b.style.backgroundImage);})()")
        self.check("dark: the night picture is shown as a bitmap (forced dark repaints a drawn one: white land, a full moon)", pic is True, str(pic))
        print("dark: a due count's ink in the deck list:", ink2)
        yield self.r.do(lambda: backdrop_flow.on_look(["duecrew", "look", "theme", "light"]))
        yield self.r.pause(1500)
        yield from self.wait_board()
        yield self.js("(function(){var d=document.querySelector('#dc-look-pop .lk-foot button.go');if(d){d.click();}})()")
        yield self.r.pause(400)
        self.check("dark: and back to light", theme_manager.night_mode is False)
        probe.step = "backdrop: one picture"
        ok, said = True, []
        for w in webs():
            b = yield self.js(BOX, w)
            z = w.zoomFactor() or 1.0
            from aqt.qt import QPoint
            at = w.mapTo(mw, QPoint(0, 0))
            said.append((b, at.x(), at.y()))
            ok = ok and b is not None and abs(b[0] * z + at.x()) < 2 and abs(b[1] * z + at.y()) < 2 \
                and abs(b[2] * z - mw.width()) < 2 and abs(b[3] * z - mw.height()) < 2
        self.check("backdrop: each page's box is the window's, moved by where the page sits", ok, str(said))

        def over():
            mw.col.decks.select(mw.col.decks.id_for_name("Course"))
            mw.moveToState("overview")
        yield self.r.do(over)
        yield self.r.until(lambda: mw.state == "overview" and self.anki_idle(), 10, "Overview")
        yield self.r.pause(500)
        got = []
        for w in webs():
            got.append((yield self.js(HAS, w)))
        self.check("backdrop: Overview has it too, and its bar the Look button",
                   got == [True, True, True] and (yield self.js("!!document.getElementById('dc-look')", mw.bottomWeb)) is True, str(got))
        self.shot("73-overview-sky")
        probe.step = "backdrop: the review screen"
        yield self.r.do(lambda: mw.moveToState("review"))
        yield self.r.until(lambda: mw.state == "review" and mw.reviewer.card is not None and self.anki_idle(), 15, "a card")
        yield self.r.pause(700)
        plain = yield self.js("document.documentElement.classList.contains('dc-bg-plain')")
        self.check("backdrop: nothing picked, a card's words are on the picture (3.11.5)", plain is True, str(plain))
        yield self.r.do(lambda: put(card="sheet"))
        yield self.r.pause(500)
        sheet = yield self.js("(function(){var q=document.getElementById('qa'),c=getComputedStyle(q);return [document.documentElement.classList.contains('dc-bg-sheet'),"
                              "c.backgroundColor,q.getBoundingClientRect().width];})()")
        self.check("backdrop: a card is on a sheet in its own colour",
                   bool(sheet) and sheet[0] is True and sheet[1] not in ("rgba(0, 0, 0, 0)", "transparent"), str(sheet))
        self.shot("74-review-sheet")
        # a session's look: drawn as a review begins, the same for every card of it, another the next time
        yield self.r.do(lambda: put(vary=["width", "place", "align", "size"]))
        import random as _random
        geo = "(function(){var q=document.getElementById('qa'),r=q.getBoundingClientRect(),c=getComputedStyle(q);return [Math.round(r.width),Math.round(r.left),Math.round(r.top),c.textAlign,c.zoom].join('|');})()"
        looks, steady, pairs = set(), True, []
        for n in range(4):
            _random.seed(n * 7 + 1)
            yield self.r.do(lambda: mw.moveToState("overview"))
            # Overview draws itself from a background task: left before it's done, Anki draws it over the card
            yield self.r.until(lambda: mw.state == "overview" and self.anki_idle(), 10, "Overview")
            yield self.r.pause(450)
            yield self.r.do(lambda: mw.moveToState("review"))
            yield self.r.until(lambda: mw.state == "review" and mw.reviewer.card is not None and self.anki_idle(), 15, "a card")
            yield self.r.pause(500)
            q = yield self.js(geo)
            yield self.r.do(lambda: mw.reviewer._showAnswer())
            yield self.r.pause(250)
            yield self.r.do(lambda: mw.reviewer._answerCard(3))
            yield self.r.until(lambda: mw.state != "review" or (mw.reviewer.card is not None and self.anki_idle()), 10, "the next card")
            yield self.r.pause(400)
            if mw.state != "review" or q is None:
                break
            q2 = yield self.js(geo)
            if q2 is None:
                break
            steady = steady and q is not None and q.split("|")[0] == q2.split("|")[0] and q.split("|")[1] == q2.split("|")[1] and q.split("|")[3:] == q2.split("|")[3:]
            looks.add(q)
            pairs.append((q, q2))
        self.check("backdrop: with Vary on, a session keeps one look from card to card", steady, str(pairs))
        self.check("backdrop: and another session draws another", len(looks) >= 2, str(sorted(looks)))
        self.shot("74b-review-session-look")
        yield self.r.do(lambda: (put(vary=[], card="plain"), backdrop_flow.new_session(), mw.web.eval(backdrop.session_js({}))))
        yield self.r.pause(400)
        plain = yield self.js("[document.documentElement.classList.contains('dc-bg-plain'), getComputedStyle(document.getElementById('qa')).textShadow !== 'none']")
        self.check("backdrop: or its words straight on the picture, with a halo", plain == [True, True], str(plain))
        yield self.r.do(lambda: backdrop_flow.on_look(["duecrew", "look", "text", "large"]))
        yield self.r.do(lambda: backdrop_flow.on_look(["duecrew", "look", "font", "serif"]))
        yield self.r.pause(300)
        txt = yield self.js("(function(){var c=getComputedStyle(document.getElementById('qa'));return [c.zoom, /Georgia|Charter|Iowan/.test(c.fontFamily)];})()")
        self.check("backdrop: card text a step larger and in another face", bool(txt) and str(txt[0]) == "1.15" and txt[1] is True, str(txt))
        yield self.r.do(lambda: backdrop_flow.on_look(["duecrew", "look", "text", "normal"]))
        yield self.r.do(lambda: backdrop_flow.on_look(["duecrew", "look", "font", "card"]))
        yield self.r.do(lambda: put(dim=40))
        yield self.r.pause(300)
        veil2 = yield self.js("!!document.querySelector('#dc-bg .dc-bg-soft')")
        self.check("backdrop: Dim lays a veil over the picture", veil2 is True)
        self.shot("75b-review-dim")
        yield self.r.do(lambda: put(dim=0))
        hid = yield self.js("(function(){var q=document.getElementById('qa'),bg=getComputedStyle(document.body).backgroundColor;"
                            "q.insertAdjacentHTML('beforeend','<span class=\"timer\" id=\"s2\" style=\"color:'+bg+'\">0:08</span><span class=\"timer\" id=\"ct-seen\" style=\"color:#c00\">0:08</span>');"
                            "dcBackdrop.hush();return [getComputedStyle(document.getElementById('s2')).visibility, getComputedStyle(document.getElementById('ct-seen')).visibility];})()")
        self.check("backdrop: a timer the card colours into its own ground stays unseen on the picture; one that's read stays",
                   hid == ["hidden", "visible"], str(hid))
        yield self.js("(function(){var q=document.getElementById('qa'),bg=getComputedStyle(document.body).backgroundColor;"
                      "q.insertAdjacentHTML('beforeend','<div><span id=\"ct-late\" style=\"color:'+bg+'\">0:02</span></div><span id=\"ct-clear\" class=\"x-timer\" style=\"color:transparent\">0:05</span>');})()")
        yield self.r.pause(400)
        late = yield self.js("[getComputedStyle(document.getElementById('ct-late')).visibility, getComputedStyle(document.getElementById('ct-clear')).visibility]")
        self.check("backdrop: one drawn later, under any name, or in see-through ink, the same", late == ["hidden", "hidden"], str(late))
        self.shot("75-review-plain")
        probe.step = "backdrop: quiet review"

        def quiet(on):
            c = app.cfg()
            c["quiet"] = on
            app.save_cfg(c)
            quiet_flow.switched()
        yield self.r.do(lambda: (put(bg="aurora", card="sheet"), quiet(True)))
        yield self.r.pause(1500)
        foot = yield self.js("(function(){var f=document.getElementById('dc-quiet-foot');return f?getComputedStyle(f).backgroundColor:null;})()")
        self.check("backdrop: in Quiet review the card's foot strip is clear", foot in ("rgba(0, 0, 0, 0)", "transparent"), str(foot))
        b = yield self.js(BOX, mw.bottomWeb)
        from aqt.qt import QPoint
        at = mw.bottomWeb.mapTo(mw, QPoint(0, 0))
        z = mw.bottomWeb.zoomFactor() or 1.0
        self.check("backdrop: and the floating bar's picture is where the window's is",
                   b is not None and abs(b[0] * z + at.x()) < 2 and abs(b[1] * z + at.y()) < 2, str((b, at.x(), at.y())))
        self.shot("76-quiet-aurora")
        run = yield self.js("(function(){var n=0;[].forEach.call(document.querySelectorAll('#dc-bg .dc-bg-l'),function(l){l.getAnimations().forEach(function(a){if(a.playState==='running'){n++;}});});return n;})()")
        self.check("backdrop: a moving scene moves after a card", (run or 0) > 0, str(run), warn=True)
        yield self.r.do(backdrop_flow.rest)
        yield self.r.pause(400)
        run = yield self.js("(function(){var n=0;[].forEach.call(document.querySelectorAll('#dc-bg .dc-bg-l'),function(l){l.getAnimations().forEach(function(a){if(a.playState==='running'){n++;}});});return n;})()")
        self.check("backdrop: and rests when Anki isn't the app in front", run == 0, str(run))
        yield self.r.do(lambda: (quiet(False), put(bg="", card="sheet")))
        yield self.r.pause(600)
        got = []
        for w in webs():
            got.append((yield self.js("[!!document.getElementById('dc-bg'), document.documentElement.classList.contains('dc-bg-on')]", w)))
        self.check("backdrop: off again, nothing is left on any page", all(g == [False, False] for g in got), str(got))
        yield self.r.do(lambda: mw.moveToState("deckBrowser"))
        yield from self.wait_board()
        probe.step = "backdrop: looks"
        from due_crew import looks
        HEAD = "(function(){var r=document.documentElement;return [r.classList.contains('dc-lk'),!!document.getElementById('dc-bg')];})()"
        WHERE = "(function(){var l=document.getElementById('studiedToday');return l?!!l.closest('tr.dc-st'):null;})()"
        FACE = "getComputedStyle(document.querySelector('#due-crew')).fontFamily"
        plain_face, faces = (yield self.js(FACE)), []
        yield self.js("document.getElementById('dc-look').click()", mw.bottomWeb)
        yield self.r.pause(700)
        TILE = "document.querySelectorAll('#dc-look-pop .lk-looks .lk-t')[%d].click()"
        for n, look in enumerate(looks.IDS):
            yield self.js(TILE % n)
            yield self.r.pause(700)
            got = []
            for w in webs():
                got.append((yield self.js(HEAD, w)))
            self.check("looks: %s clicked is drawn on every page" % look, app.cfg().get("backdrop") == look and got == [[True, True]] * 3, str(got))
            faces.append((yield self.js(FACE)))
            wide = yield self.js("document.documentElement.scrollWidth - innerWidth")
            self.check("looks: %s keeps to the window's width" % look, wide is not None and wide <= 0, str(wide))
            self.shot("77-look-%s" % look)
        self.check("looks: each brings its face (Stickers and Mixtape read in the same one)", len(set(faces)) == 4 and plain_face not in faces, str(faces))
        self.check("looks: the Studied line is in the deck list with one on", (yield self.js(WHERE)) is True)
        yield self.js("document.querySelectorAll('#dc-look-pop .lk-hue')[3].click()")
        yield self.r.pause(400)
        self.check("looks: a colour clicked is that look's", app.cfg().get("backdrop_hue", {}).get("tape") == "plum", str(app.cfg().get("backdrop_hue")))
        yield self.js(TILE % (len(looks.IDS) - 1))
        yield self.r.pause(500)
        got = []
        for w in webs():
            got.append((yield self.js(HEAD, w)))
        self.check("looks: the one that's on, clicked again, is off everywhere, the Studied line back under the list",
                   got == [[False, False]] * 3 and (yield self.js(WHERE)) is False and (yield self.js(FACE)) == plain_face, str(got))
        yield self.js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));")
        yield self.r.pause(400)
        c = app.cfg()
        for k in ("backdrop", "backdrop_hue", "backdrop_card", "backdrop_dim", "backdrop_vary", "card_text", "card_font", "quiet"):
            c.pop(k, None)
        app.save_cfg(c)

    # ---- Past you ----
    def past(self):
        """3.11.8 (past.py): none among friends till asked for; picked in Settings, a row right under mine with that
        day's numbers from this log, inside the table; × puts it away."""
        import due_crew
        from due_crew import app, past
        from due_crew.words import t  # the languages before this may leave another one on
        from due_crew.stats import StatsQueries
        mw = self.mw
        yield from self.to_base()
        yield self.js("pycmd('duecrew:period:today|'+window.dcBK)")
        yield self.r.pause(400)
        ROW = "document.querySelector('#due-crew tr.past')"
        self.check("past: with friends on the board, no row till it's asked for", (yield self.js(f"!!{ROW}")) is False)
        yield self.js("pycmd('duecrew:settings:board|'+window.dcBK)")
        yield self.r.pause(500)
        times = yield self.js("[...document.querySelectorAll('[data-f^=\"set:past_you:\"]')].map(b=>b.dataset.f.split(':')[2])")
        self.check("past: Settings offers off and the times this log reaches", bool(times) and times[0] == "off" and "month" in times, str(times))
        self.shot("98-past-settings")
        yield self.js("document.querySelector('[data-f=\"set:past_you:month\"]').click()")
        yield self.r.pause(300)
        yield self.js("pycmd('duecrew:setclose|'+window.dcBK)")
        yield self.r.pause(600)
        want = past.row(StatsQueries(mw.col), app.cfg(), "today", False)
        got = yield self.js(f"(function(){{var r={ROW};if(!r){{return null;}}var b=r.getBoundingClientRect(),t=r.closest('table').getBoundingClientRect();"
                            "return [r.previousElementSibling.className,r.querySelector('td.n').textContent,r.textContent,b.right<=t.right+1,"
                            "document.documentElement.scrollWidth<=innerWidth+1];})()")
        said = f"{want['reviews']:,}" if want and want["reviews"] else ""
        self.check("past: the row is right under mine, with that day's count from this log, inside the table",
                   bool(got) and "you" in got[0].split() and got[1] == said and t(past.NAMES["month"]) in got[2] and got[3] and got[4], str((got, want)))
        t0 = time.perf_counter()
        for _ in range(20):
            due_crew._past_view(app.cfg())
        ms = (time.perf_counter() - t0) * 50
        self.check("past: reading it takes under 5 ms a draw", ms < 5, f"{ms:.2f} ms")
        self.shot("99-past-row")
        yield self.js(f"{ROW}.querySelector('a.px').click()")
        yield self.r.pause(500)
        self.check("past: × puts it away", (yield self.js(f"!!{ROW}")) is False and app.cfg().get("past_you") == "off")

    # ---- the heat map ----
    def heat(self):
        """3.11.5 (heat.py): off, no panel; on (Look's switch), a panel under the deck list that fits its width;
        the year and the last 365 days, a year back and on; the crew pulled down; a day behind and a day ahead
        open their cards in Browse; off again, gone."""
        import aqt
        from due_crew import app
        mw, probe = self.mw, self.probe
        yield from self.to_base()
        HAS = "!!document.getElementById('dc-heat')"
        self.check("heat: off, no panel", (yield self.js(HAS)) is False)
        probe.step = "heat: on"

        def on():
            cl = app.client()
            names = [e for e in (app._state.get("entries") or []) if not e.get("you")]
            import datetime
            from due_crew.stats import StatsQueries
            today = datetime.date.fromisoformat(StatsQueries(mw.col).day_label(0))
            # the crew's days, as a refresh would have brought them
            cl.session["crew_heat"] = {str(e.get("user_id")): {(today - datetime.timedelta(days=i)).isoformat(): 1 + (i + k) % 4
                                                               for i in range(0, 90, 1 + k)} for k, e in enumerate(names[:3])}
            c = app.cfg()
            c["heat_map"] = True
            app.save_cfg(c)
            mw.deckBrowser.refresh()
        yield self.r.do(on)
        yield from self.wait_board()
        yield self.r.pause(600)
        box = yield self.js("(function(){var e=document.getElementById('dc-heat');if(!e){return null;}var h=e.querySelector('.hm');"
                            "return [e.scrollWidth<=e.clientWidth+1,h.querySelectorAll('i[data-d]').length,h.getBoundingClientRect().width,"
                            "e.getBoundingClientRect().width,document.documentElement.scrollWidth<=innerWidth+1,!!e.querySelector('.cw'),"
                            "getComputedStyle(e).boxShadow!=='none',e.getBoundingClientRect().height];})()")
        self.check("heat: on, the panel is under the deck list, its squares fit its width (nothing scrolls sideways), a card's shadow",
                   bool(box) and box[0] and box[1] > 240 and box[2] <= box[3] and box[4] and box[6], str(box))
        self.check("heat: closed, it's short (the crew is pulled down, not there)", bool(box) and box[7] < 230, str(box))
        yield self.js("(function(){var c=document.querySelector('#dc-heat .hm i.now');c.dispatchEvent(new MouseEvent('mouseover',{bubbles:true}));})()")
        yield self.r.pause(200)
        tipped = yield self.js("(function(){var p=document.querySelector('#dc-heat .pop');return [p.hidden,p.textContent];})()")
        self.check("heat: pointing at a day says its date and how many, at the square", bool(tipped) and tipped[0] is False and len(tipped[1]) > 6, str(tipped))
        self.shot("95-heat-now")
        probe.step = "heat: from the keyboard"
        keys = yield self.js("(function(){var hm=document.querySelector('#dc-heat .hm'),n=hm.querySelector('.now');"
                             "var stops=hm.querySelectorAll('i[tabindex=\"0\"]').length;n.focus();"
                             "var k=function(key){document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:key,bubbles:true,cancelable:true}));};"
                             "var d0=document.activeElement.getAttribute('data-d');k('ArrowUp');var d1=document.activeElement.getAttribute('data-d');"
                             "k('ArrowLeft');var d2=document.activeElement.getAttribute('data-d');"
                             "for(var i=0;i<8;i++){k('ArrowLeft');}var d3=document.activeElement.getAttribute('data-d');"
                             "var p=document.querySelector('#dc-heat .pop');return [stops,d0,d1,d2,d3,p.hidden,document.activeElement.getAttribute('aria-label'),"
                             "hm.querySelectorAll('i[tabindex=\"0\"]').length];})()")
        import datetime as _dtm
        dd = lambda a, b: (_dtm.date.fromisoformat(a) - _dtm.date.fromisoformat(b)).days  # noqa: E731
        self.check("heat: the map is one Tab stop; up is the day before, left the week before, and on across a month's gap; the day in focus is said",
                   bool(keys) and keys[0] == 1 and dd(keys[1], keys[2]) == 1 and dd(keys[2], keys[3]) == 7 and dd(keys[3], keys[4]) == 56
                   and keys[5] is False and bool(keys[6]) and keys[7] == 1, str(keys))
        probe.step = "heat: its place, and back"
        place = yield self.js("(function(){var s=document.getElementById('studiedToday'),h=document.getElementById('dc-heat'),b=document.getElementById('due-crew');"
                              "return [s?s.getBoundingClientRect().top:null,h.getBoundingClientRect().top,b?b.getBoundingClientRect().top:null];})()")
        self.check("heat: under Anki's Studied line, over the board", bool(place) and place[0] is not None and place[0] < place[1]
                   and (place[2] is None or place[1] < place[2]), str(place))
        yield self.js("window.dcSamePage=1")
        older = yield self.js("(function(){var b=document.querySelector('#dc-heat .ar[data-b=older]');if(b.disabled){return false;}b.click();return true;})()")
        if older:
            yield self.r.pause(700)
            self.check("heat: a year back is drawn in place: the page isn't built again", (yield self.js("window.dcSamePage===1")) is True)
            self.check("heat: a year back, and the way on is there", (yield self.js("document.querySelector('#dc-heat .ar[data-b=newer]').disabled")) is False)
            yield self.js("document.querySelector('#dc-heat .ar[data-b=newer]').click()")
            yield self.r.pause(700)
        probe.step = "heat: the crew"
        if box and box[5]:
            yield self.js("document.querySelector('#dc-heat .cw').click()")
            yield self.r.pause(600)
            rb = yield self.js("(function(){var e=document.getElementById('dc-heat');var r=e.querySelectorAll('.rib');"
                               "return [r.length,r[0].children.length,e.querySelector('.fold').getBoundingClientRect().height,e.scrollWidth<=e.clientWidth+1];})()")
            self.check("heat: the crew pulled down: a strip each, a hundred days, inside the panel; kept",
                       bool(rb) and rb[0] >= 2 and rb[1] == 100 and rb[2] > 20 and rb[3] and app.cfg().get("heat_crew") is True, str(rb))
            lab = yield self.js("(function(){var r=document.querySelectorAll('#dc-heat .rib')[1],c=r.querySelector('i[class]');"
                                "c.dispatchEvent(new MouseEvent('mouseover',{bubbles:true}));var p=document.querySelector('#dc-heat .pop');"
                                "return [p.hidden,p.textContent,!!document.querySelector('#dc-heat a.who[data-u]')];})()")
            self.check("heat: a day on a friend's strip says who and when; their name is a way to their card",
                       bool(lab) and lab[0] is False and lab[1].count(" · ") == 2 and lab[2] is True, str(lab))
            self.shot("97-heat-crew")
        probe.step = "heat: a deck's own"
        did = mw.col.decks.id_for_name("Course")

        def over():
            mw.col.decks.select(did)
            mw.moveToState("overview")
        yield self.r.do(over)
        yield self.r.until(lambda: mw.state == "overview", 10, "the deck's screen")
        yield self.r.pause(900)
        ov = yield self.js("(function(){var e=document.getElementById('dc-heat');if(!e){return null;}return [e.querySelectorAll('.hm i[data-d]').length,"
                           "!e.querySelector('.ar'),!e.querySelector('.cw'),e.querySelector('.tip').textContent,typeof window.dcBK,e.scrollWidth<=e.clientWidth+1];})()")
        self.check("heat: a deck's screen has its own map: named, no arrows, no crew, nothing keyed on that page, fits",
                   bool(ov) and ov[0] > 240 and ov[1] and ov[2] and "Course" in ov[3] and ov[4] == "undefined" and ov[5], str(ov))
        self.shot("98-heat-deck")
        yield self.js("document.querySelector('#dc-heat .hm i.now').click()")
        yield self.r.until(lambda: aqt.dialogs._dialogs["Browser"][1] is not None, 10, "Browse, from the deck's map")
        br0 = aqt.dialogs._dialogs["Browser"][1]
        self.check("heat: a day on a deck's map opens that day's cards of the deck", "prop:rated=0" in br0.form.searchEdit.lineEdit().text()
                   and "deck:Course" in br0.form.searchEdit.lineEdit().text(), br0.form.searchEdit.lineEdit().text())
        yield self.r.do(br0.close)
        yield self.r.pause(300)
        yield from self.to_base()
        yield self.r.until(lambda: aqt.dialogs._dialogs["Browser"][1] is None, 10, "Browse, closed")
        yield self.r.do(on)  # the base is as it began: on again
        yield from self.wait_board()
        yield self.r.pause(700)
        probe.step = "heat: a day's cards"
        yield self.js("(function(){var c=document.querySelectorAll('#dc-heat .hm i.now');c[0].click();})()")
        yield self.r.until(lambda: aqt.dialogs._dialogs["Browser"][1] is not None, 10, "Browse, on today")
        br = aqt.dialogs._dialogs["Browser"][1]
        self.check("heat: today's square opens the cards answered today in Browse", "prop:rated=0" in br.form.searchEdit.lineEdit().text(),
                   br.form.searchEdit.lineEdit().text())
        yield self.js("(function(){var c=document.querySelectorAll('#dc-heat .hm i.now')[0].nextElementSibling;while(c&&!c.getAttribute('data-d')){c=c.nextElementSibling;}c.click();})()")
        yield self.r.pause(900)
        self.check("heat: tomorrow's opens the cards due then", "prop:due=1" in br.form.searchEdit.lineEdit().text(), br.form.searchEdit.lineEdit().text())
        yield self.r.do(br.close)
        yield self.r.pause(400)
        probe.step = "heat: off"

        def off():
            c = app.cfg()
            c["heat_map"], c["heat_crew"] = False, False
            app.save_cfg(c)
            mw.deckBrowser.refresh()
        yield self.r.do(off)
        yield from self.wait_board()
        self.check("heat: off again, gone", (yield self.js(HAS)) is False)

    # ---- the deck list's Detail ----
    def detail(self):
        """3.11.5 (deck_detail.py): the pill is in the deck list's heading; on, every deck has its bars and its
        numbers add up to the collection's; a deck's bars open its panel, again shuts it; a fold keeps the bars;
        off, Anki's list is as it was. With a background on, the same in the board's card."""
        from due_crew import app, backdrop_flow
        mw, probe = self.mw, self.probe
        yield from self.to_base()
        T = "center > table[cellpadding=\"3\"]"
        probe.step = "detail: the pill"
        got = yield self.js("(function(){var b=document.getElementById('dc-dd-pill');return b?[b.getAttribute('aria-pressed'),document.querySelectorAll('td.dc-dd').length]:null;})()")
        self.check("detail: the pill is in the list's heading, off, and no deck has bars", got == ["false", 0], str(got))
        yield self.js("document.getElementById('dc-dd-pill').click()")
        yield self.r.pause(900)
        rows = yield self.js("(function(){return [].map.call(document.querySelectorAll('%s tr.deck'),function(r){var d=r.querySelector('td.dc-dd');"
                             "return [r.id,d?d.getAttribute('data-d'):null,d?d.querySelector('.dc-dd-w').getBoundingClientRect().width:0];});})()" % T)
        self.check("detail: on, kept on this computer, and every deck has its bars, slid in", bool(app.cfg().get("deck_detail")) and bool(rows)
                   and all(r[1] and r[2] > 80 for r in rows), str(rows)[:300])
        col = mw.col
        tops = [int(r[0]) for r in rows if "::" not in col.decks.name(int(r[0]))]
        by = {int(r[0]): [int(x) for x in r[1].split(",")] for r in rows}
        self.check("detail: the top decks' cards add up to the collection's", sum(by[d][8] for d in tops) == col.card_count(),
                   str((sum(by[d][8] for d in tops), col.card_count())))
        self.shot("90-decks-detail")
        sh = yield self.js("getComputedStyle(document.querySelector('%s')).boxShadow" % T)
        self.check("detail: the deck list keeps its card's shadow with the bars in", bool(sh) and sh != "none", str(sh))
        probe.step = "detail: a deck's panel"
        yield self.js("document.querySelector('%s tr.deck td.dc-dd').click()" % T)
        yield self.r.pause(600)
        pan = yield self.js("(function(){var p=document.querySelector('tr.dc-dd-row .dc-dd-p');return p?[p.querySelectorAll('.dc-dd-k').length,p.getBoundingClientRect().height]:null;})()")
        self.check("detail: its bars open its numbers under it, eleven of them in three groups", bool(pan) and pan[1] > 60 and pan[0] == 11, str(pan)[:200])
        self.shot("91-decks-detail-panel")
        yield self.js("document.querySelector('%s tr.deck td.dc-dd').click()" % T)
        yield self.r.pause(700)
        self.check("detail: again shuts it", (yield self.js("!document.querySelector('tr.dc-dd-row')")) is True)
        fold = yield self.js("(function(){var a=document.querySelector('%s a.collapse');if(!a){return null;}a.click();return true;})()" % T)
        if fold:
            yield self.r.pause(700)
            self.check("detail: a deck folded, the list drawn again keeps the pill and the bars",
                       (yield self.js("!!document.getElementById('dc-dd-pill')&&document.querySelectorAll('td.dc-dd').length>0")) is True)
            yield self.js("document.querySelector('%s a.collapse').click()" % T)
            yield self.r.pause(700)
        probe.step = "detail: in the board's card (a background on)"

        def bg(on):
            c = app.cfg()
            c["backdrop"] = "paper" if on else ""
            app.save_cfg(c)
            backdrop_flow.apply()
            mw.deckBrowser.refresh()
        yield self.r.do(lambda: bg(True))
        yield from self.wait_board()
        yield self.r.pause(700)
        w = yield self.js("(function(){var t=document.querySelector('%s');return [t.getBoundingClientRect().width,innerWidth,document.querySelectorAll('td.dc-dd').length];})()" % T)
        self.check("detail: with a background, the card widens for the bars and stays in the window", bool(w) and w[2] > 0 and 640 < w[0] <= w[1], str(w))
        yield self.js("document.querySelector('%s tr.deck td.dc-dd').click()" % T)
        yield self.r.pause(600)
        # a doodle pinned where the widened list now is steps out of its way (board/fridge.py's place)
        hit = yield self.js("(function(){var old=document.getElementById('dc-fridge');if(old){old.remove();}"
                            "var t=document.querySelector('%s').getBoundingClientRect(),b=document.getElementById('due-crew').getBoundingClientRect();"
                            "var f=document.createElement('div');f.id='dc-fridge';f.style.cssText='position:fixed;left:0;top:0;right:0;bottom:0;pointer-events:none;z-index:5';"
                            "var n=document.createElement('div');n.className='fz';n.style.cssText='position:fixed;width:120px;height:120px;background:#eee';"
                            "n.dataset.s='l';n.dataset.x=String(t.left-b.left+10);n.dataset.y=String(Math.round(t.top+10));f.appendChild(n);document.body.appendChild(f);"
                            "window.dcFridge();var r=n.getBoundingClientRect();"
                            "var over=r.left<t.right&&r.right>t.left&&r.top<t.bottom&&r.bottom>t.top;f.remove();return [over,Math.round(r.left),Math.round(r.top),Math.round(t.left),Math.round(t.bottom)];})()" % T)
        self.check("detail: a doodle pinned where the wide list is steps out of its way", bool(hit) and hit[0] is False, str(hit))
        self.shot("92-decks-detail-card")
        sh = yield self.js("getComputedStyle(document.querySelector('%s')).boxShadow" % T)
        self.check("detail: and over a background, a deck open", bool(sh) and sh != "none", str(sh))
        yield self.r.do(lambda: bg(False))
        yield from self.wait_board()
        probe.step = "detail: off"
        yield self.js("document.getElementById('dc-dd-pill').click()")
        yield self.r.pause(1100)
        got = yield self.js("(function(){var b=document.getElementById('dc-dd-pill');return b?[b.getAttribute('aria-pressed'),document.querySelectorAll('td.dc-dd').length]:null;})()")
        self.check("detail: off again, the list as Anki draws it", got == ["false", 0] and not app.cfg().get("deck_detail"), str(got))

    # ---- pace ----
    def _redraws(self, n=5):
        """The Decks screen drawn again n times, each from the call to its list there and nothing waiting: the median."""
        import statistics
        mw, out = self.mw, []
        for _ in range(n):
            t = time.perf_counter()
            yield self.r.do(lambda: mw.deckBrowser.refresh())
            for _i in range(400):
                ok = yield self.js("!!document.querySelector('a.deck')")
                if ok and self.anki_idle():
                    break
                yield self.r.pause(5)
            out.append(round((time.perf_counter() - t) * 1000))
            yield self.r.pause(150)
        return statistics.median(out)

    def own(self):
        """3.11.6: a plan at my own pace, on real cards: a set's Filtered deck (unsuspend, a deck of just these, Anki's
        Study screen on it) and, once started, its Study; with Today's set in decks of their own too."""
        import datetime
        from due_crew import app, plan_flow
        from due_crew import plans as P
        yield from self.to_base()
        mw, probe, st = self.mw, self.probe, self.world.store
        tags = ["#Course::01_Cardio::01_Basics", "#Course::01_Cardio::02_Signs", "#Course::01_Cardio::03_Drugs",
                "#Course::01_Cardio::04_Cases", "#Course::02_Renal::01_Basics"]
        day = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()  # noqa: E731
        status, made = self.world.call("dre", "POST", "/plans", {"name": "Own pace plan", "deck": "Course"})
        pid = (made or {}).get("id")
        doc = {"deck": "Course", "units": [{"id": f"o{i}", "name": f"Own set {i}", "opens": day(i * 3), "tags": [t], "decks": []}
                                           for i, t in enumerate(tags, 1)]}
        s2, got = self.world.call("dre", "PUT", f"/plans/{pid}", {"doc": doc, "version": (made or {}).get("version", 1)})
        self.check("own: Dre's plan, five sets of the course's tags", status in (200, 201) and s2 == 200, (status, made, s2, got))
        code = st.plans[pid].get("code")
        for t in tags:  # as a big shared deck's cards are: suspended till their set opens
            mw.col.sched.suspend_cards(mw.col.find_cards(f'tag:"{t}"'))
        cl = app.client()
        box = {}
        plan_flow._bg(lambda: cl.follow_plan(code, own="ready"), lambda res: box.update(res=res))
        yield self.r.until(lambda: "res" in box, 15, "the follow")
        plan = box.get("res")
        plan = plan[0] if isinstance(plan, tuple) else plan
        self.check("own: followed at my own pace", isinstance(plan, dict) and P.own_pace(plan), str(plan)[:300])
        if not isinstance(plan, dict):
            return
        for lesson in (False, True):
            uid = "o2" if lesson else "o1"
            plan_flow.on_followed(plan, self.built["decks"]["Course"], None, "open", lesson=lesson)
            yield self.r.until(lambda: probe.settled(mw), 15, "the follow to settle")
            mw.moveToState("deckBrowser")
            yield self.r.pause(400)
            how = "a deck each" if lesson else "the plan's deck"
            self.probe.step = f"own: Filtered deck on a set not started ({how})"
            yield self.r.do(lambda: plan_flow.open_next(pid, study=True, uid=uid))
            yield self.r.pause(800)
            cur = mw.col.decks.current()
            n = mw.col.db.scalar("SELECT count() FROM cards WHERE did = ?", int(cur["id"]))
            new = mw.col.db.scalar("SELECT count() FROM cards WHERE did = ? AND type = 0 AND queue = 0", int(cur["id"]))
            self.check(f"own: Filtered deck on a set not started lands on Anki's Study screen, on a filtered deck of its new cards ({how})",
                       mw.state == "overview" and bool(cur.get("dyn")) and n == new > 0, (mw.state, cur.get("name"), cur.get("dyn"), n, new))
            mw.moveToState("deckBrowser")
            yield self.r.pause(400)
            self.probe.step = f"own: Study on a set I started ({how})"
            yield self.r.do(lambda: plan_flow.study_date(pid, uid))
            yield self.r.pause(800)
            cur = mw.col.decks.current()
            n = mw.col.db.scalar("SELECT count() FROM cards WHERE did = ?", int(cur["id"]))
            self.check(f"own: Study on a started set lands there too ({how})",
                       mw.state == "overview" and bool(cur.get("dyn")) and n >= new > 0, (mw.state, cur.get("name"), cur.get("dyn"), n, new))
            mw.moveToState("deckBrowser")
            yield self.r.pause(400)
        # a set whose cards I've all seen already (a deck studied before the plan): due today, none new
        plan_flow.on_followed(plan, self.built["decks"]["Course"], None, "open", lesson=False)
        cids = list(mw.col.find_cards(f'tag:"{tags[2]}"'))
        mw.col.sched.unsuspend_cards(cids)
        mw.col.sched.set_due_date(cids, "0")
        yield self.r.until(lambda: probe.settled(mw), 15, "the follow to settle")
        self.probe.step = "own: Filtered deck on a set with nothing new"
        yield self.r.do(lambda: plan_flow.open_next(pid, study=True, uid="o3"))
        yield self.r.pause(800)
        cur = mw.col.decks.current()
        n = mw.col.db.scalar("SELECT count() FROM cards WHERE did = ?", int(cur["id"]))
        self.check("own: Filtered deck on a set with nothing new is a deck of its cards due today, not nothing at all",
                   mw.state == "overview" and bool(cur.get("dyn")) and n == len(cids), (mw.state, cur.get("name"), cur.get("dyn"), n))
        mw.moveToState("deckBrowser")
        yield self.r.pause(400)
        # Study on a set nothing has opened (at my own pace nothing does but me): it opens, then its deck
        for lesson, uid in ((False, "o4"), (True, "o5")):
            plan_flow.on_followed(plan, self.built["decks"]["Course"], None, "open", lesson=lesson)
            yield self.r.until(lambda: probe.settled(mw), 15, "the follow to settle")
            how = "a deck each" if lesson else "the plan's deck"
            self.probe.step = f"own: Study on a set still shut ({how})"
            shut = mw.col.db.scalar("SELECT count() FROM cards WHERE queue = -1")
            yield self.r.do(lambda: plan_flow.study_date(pid, uid))
            yield self.r.pause(800)
            cur = mw.col.decks.current()
            n = mw.col.db.scalar("SELECT count() FROM cards WHERE did = ?", int(cur["id"]))
            opened = shut - mw.col.db.scalar("SELECT count() FROM cards WHERE queue = -1")
            self.check(f"own: Study on a set still shut unsuspends it and lands on a filtered deck of its new cards ({how})",
                       mw.state == "overview" and bool(cur.get("dyn")) and n > 0 and opened == 12,
                       (mw.state, cur.get("name"), cur.get("dyn"), n, opened))
            mw.moveToState("deckBrowser")
            yield self.r.pause(400)
        yield from self.to_base()

    def pace(self):
        """3.11.5: the Decks screen drawn again, as it comes and with the heat map and deck progress on; with
        --plain (tools/plain_anki.py's file), each time this run took held to plain Anki's by PLAIN_ROOM."""
        import statistics
        from due_crew import app
        yield from self.to_base()
        self.probe.step = "pace: the Decks screen again"
        mw, sent = self.mw, [0]
        std, ev = mw.web.stdHtml, mw.web.eval
        mw.web.stdHtml = lambda body, *a, **k: (sent.__setitem__(0, sent[0] + len(body)), std(body, *a, **k))[1]
        mw.web.eval = lambda js: (sent.__setitem__(0, sent[0] + len(js)), ev(js))[1]
        try:
            self.timings["decks_redraw_ms"] = yield from self._redraws()
        finally:
            del mw.web.stdHtml, mw.web.eval
        kb = round(sent[0] / 5 / 1024)
        self.timings["decks_page_kb"] = kb
        self.check(f"pace: a draw of the Decks screen sends its page at most {PAGE_MAX_KB} KB", kb <= PAGE_MAX_KB, f"{kb} KB")
        c = app.cfg()
        c["heat_map"] = c["deck_detail"] = True
        app.save_cfg(c)
        yield self.r.do(lambda: self.mw.deckBrowser.refresh())
        yield self.r.pause(1500)  # the first draw with them on reads what it keeps; the ones after are the everyday ones
        self.probe.step = "pace: again, heat map and deck progress on"
        self.timings["decks_redraw_all_ms"] = yield from self._redraws()
        yield from self.to_base()
        plain = getattr(self.args, "plain", None)
        if not plain:
            return
        with open(plain) as f:
            base = json.load(f)
        mine = dict(self.timings)
        if mine.get("answers_shown_ms"):
            mine["answer_ms"] = statistics.median(mine["answers_shown_ms"])
        base["answer_ms"] = statistics.median(base["answers_shown_ms"])
        base["decks_redraw_all_ms"] = base["decks_redraw_ms"]
        self.timings["plain"] = base
        for k, (times, more) in PLAIN_ROOM.items():
            if k in mine and k in base:
                top = base[k] * times + more
                self.check(f"pace: {k} at most {times:g} times plain Anki's and {more} ms", mine[k] <= top,
                           f"{mine[k]:g} ms, plain Anki {base[k]:g} ms, the line {top:.0f} ms")

    # ---- energy ----
    def energy(self):
        """A minute on the Decks screen with no input, after a person's last
        move over the board: CPU in 5 s slices. The page rests 12 s after the
        last input (sev.REST_JS); from REST_FROM_S on is "at rest", and that
        is what's held to CPU_REST_MAX. The whole minute is reported too."""
        from . import cpu
        mw = self.mw
        secs = self.args.rest if self.args.rest is not None else (30.0 if self.args.quick else 60.0)
        yield from self.to_base()
        self.probe.step = "energy: at rest"
        self.pointer_over(mw.web)  # the last input, then hands off
        state0 = yield self.js(REST_STATE)
        slices, step = [], 5.0
        a = cpu.sample()
        t0 = a["at"]
        while a["at"] - t0 < secs - 0.5:
            yield self.r.pause(int(step * 1000))
            b = cpu.sample()
            s = cpu.percent(a, b)
            s["from"] = round(a["at"] - t0, 1)
            slices.append(s)
            a = b
        wall = a["at"] - t0
        state1 = yield self.js(REST_STATE)

        def mean(xs):
            return round(sum(x["total"] * x["secs"] for x in xs) / max(0.001, sum(x["secs"] for x in xs)), 1)
        rest = [x for x in slices if x["from"] >= REST_FROM_S]
        self.cpu = {"secs": round(wall, 1), "whole": mean(slices), "at_rest": mean(rest) if rest else None,
                    "rest_from_s": REST_FROM_S, "max_at_rest": CPU_REST_MAX, "slices": slices,
                    "page_before": json.loads(state0 or "{}"), "page_after": json.loads(state1 or "{}"),
                    "how": cpu.HOW, "cores": os.cpu_count()}
        if rest:
            self.check(f"energy: the board at rest (from {REST_FROM_S:g} s after the last input) uses at most "
                       f"{CPU_REST_MAX:g}% of one core", self.cpu["at_rest"] <= CPU_REST_MAX,
                       f"{self.cpu['at_rest']}% at rest, {self.cpu['whole']}% over the whole {wall:.0f} s")
        self.check("energy: the page says it's resting by the end", self.cpu["page_after"].get("rest"),
                   self.cpu["page_after"], warn=True)
        yield from self.snap("60-at-rest")

    def pointer_over(self, web, x=None, y=None):
        """A pointer moved over the web view, as a person's: to (x, y) in the page's CSS px, else its middle."""
        from aqt.qt import QApplication, QEvent, QMouseEvent, QPointF, Qt
        self.pointer = (x, y) if x is not None else None
        target = web.focusProxy() or web
        z = web.zoomFactor() or 1.0
        p = QPointF(web.width() / 2, web.height() / 3) if x is None else QPointF(x * z, y * z)
        ev = QMouseEvent(QEvent.Type.MouseMove, p, web.mapToGlobal(p), Qt.MouseButton.NoButton,
                         Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(target, ev)


def _open(w):
    """A window that's still there and showing (a closed one may be gone already)."""
    try:
        return w.isVisible()
    except RuntimeError:
        return False


def _title(w):
    try:
        return str(w.windowTitle() or "")[:80]
    except Exception:
        return ""


def _copy(v):
    if isinstance(v, set):
        return set(v)
    try:
        return json.loads(json.dumps(v))
    except (TypeError, ValueError):
        return v


def _unit_names(world, pid):
    doc = world.plan_docs().get(pid) or {}
    return [u.get("name") for u in (doc.get("units") or [])]


def _menu_action(menu, path):
    """An action in a menu, by the words of each level."""
    want, rest = path[0], path[1:]
    for a in menu.actions():
        if a.text().replace("&", "") != want:
            continue
        if not rest:
            return a
        sub = a.menu()
        return _menu_action(sub, rest) if sub is not None else None
    return None

#!/usr/bin/env python3
"""What a launch costs (3.11.6): real Anki, headless, on the speed budget's big collection (30,000 notes, a
million answers), with Due Crew from a repo or without it, timed from Anki's start to the Decks screen at
rest. It says when the deck list drew, when the board drew, how long the main thread was Due Crew's (a
sample every 5 ms, by function: cProfile misreads the generators), the longest stretch it held it, and the
memory Anki and its pages hold once it's quiet.

    QT_QPA_PLATFORM=offscreen QTWEBENGINE_DISABLE_SANDBOX=1 \\
    QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu" \\
        <python with aqt> tools/launch_time.py --col big.anki2 [--repo .] [--plain] [--mcp] [--out launch.json]

--base DIR keeps the Anki folder, so a second run is a second launch (what the first one kept is there).
Nothing reaches the network: the add-on's requests go to the suite's fake."""

import argparse
import collections
import json
import os
import shutil
import sys
import tempfile
import threading
import time

PROFILE = "User 1"
EVERY = 0.005


def rss_mb():
    """This process and its children (the web pages are processes of their own), in MB: (python, pages)."""
    def one(pid):
        try:
            with open(f"/proc/{pid}/status") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        return int(line.split()[1]) / 1024
        except OSError:
            pass
        return 0.0

    def kids(pid):
        out = []
        try:
            for t in os.listdir(f"/proc/{pid}/task"):
                with open(f"/proc/{pid}/task/{t}/children") as f:
                    for k in f.read().split():
                        out += [int(k)] + kids(int(k))
        except OSError:
            pass
        return out
    me = os.getpid()
    return round(one(me)), round(sum(one(k) for k in set(kids(me))))


class Sampler(threading.Thread):
    """Where the main thread is, every 5 ms: in Due Crew or not, and in which of its functions."""

    def __init__(self, t0):
        super().__init__(daemon=True)
        self.main = threading.main_thread().ident
        self.t0, self.on = t0, True
        self.inner, self.outer = collections.Counter(), collections.Counter()
        self.ours = self.busy = 0
        self.run_ours = 0     # the stretch going on now
        self.longest = (0, "")
        self.recent = ""      # Due Crew's entry seen since the main loop last turned
        self.grew = collections.Counter()  # memory taken while the main thread was in each (pages of RSS)
        self.last = self.pages()

    @staticmethod
    def pages():
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1])

    def run(self):
        while self.on:
            time.sleep(EVERY)
            f = sys._current_frames().get(self.main)
            names, top = [], f
            while f is not None:
                fn = f.f_code.co_filename
                if "due_crew" in fn and "addons21" in fn:
                    names.append(fn.split("addons21" + os.sep, 1)[1].replace(".py", "") + ":" + f.f_code.co_name)
                f = f.f_back
            idle = top is not None and top.f_code.co_name in ("_run", "exec", "run") and "aqt" in top.f_code.co_filename
            now = self.pages()
            if now > self.last:
                self.grew[(names[-1] + " > " + names[0]) if names and not idle else "(not Due Crew's)"] += now - self.last
            self.last = now
            if not idle:
                self.busy += 1
            if names and not idle:
                self.ours += 1
                self.recent = names[-1]
                self.inner[names[0]] += 1
                self.outer[names[-1]] += 1
                self.run_ours += 1
                if self.run_ours > self.longest[0]:
                    self.longest = (self.run_ours, names[-1])
            else:
                self.run_ours = 0

    def ms(self, n):
        return round(n * EVERY * 1000)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--col", required=True, help="the collection to open (tools/speed/make_big.py makes one)")
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ap.add_argument("--plain", action="store_true", help="Anki alone, no add-on")
    ap.add_argument("--mcp", action="store_true", help="Your AI app's server on")
    ap.add_argument("--cfg", default="", help="config for the launch, as JSON")
    ap.add_argument("--plan", type=int, default=0, help="a plan of mine on the big deck with this many sets, half of them past")
    ap.add_argument("--searches", action="store_true", help="with --plan: each set has two text searches too")
    ap.add_argument("--lag", type=float, default=0.0, help="seconds each request to the stand-in server takes")
    ap.add_argument("--base", help="the Anki folder (kept); default a new one, removed")
    ap.add_argument("--rest", type=float, default=25.0, help="seconds watched from Anki's start")
    ap.add_argument("--mem", action="store_true", help="what Python holds and its peak, by the line that asked (slower: no times)")
    ap.add_argument("--out", default="")
    ap.add_argument("--label", default="")
    args = ap.parse_args()
    repo = os.path.abspath(args.repo)
    base = os.path.abspath(args.base) if args.base else tempfile.mkdtemp(prefix="dc-launch-")
    prof = os.path.join(base, PROFILE)
    first = not os.path.exists(os.path.join(prof, "collection.anki2"))
    if first:
        os.makedirs(prof, exist_ok=True)
        shutil.copy(args.col, os.path.join(prof, "collection.anki2"))
        if not args.plain:
            shutil.copytree(os.path.join(repo, "due_crew"), os.path.join(base, "addons21", "due_crew"),
                            ignore=shutil.ignore_patterns("user_files", "__pycache__", "*.pyc", ".DS_Store"))
    world = probe = None
    if not args.plain:
        sys.path.insert(0, os.path.join(repo, "tools"))
        from click_test.probe import Probe
        from click_test.world import World, anki_days
        probe = Probe()
        probe.guard_network()
        world = World(repo)
    import aqt
    import aqt.addons
    import aqt.profiles
    from aqt import gui_hooks
    from aqt.qt import QTimer
    if probe:
        probe.patch_anki()
    aqt.profiles.ProfileManager.setDefaultLang = lambda pm, idx: pm.setLang("en_US")
    at = {}
    t0 = time.perf_counter()
    mark = lambda k: at.setdefault(k, round(time.perf_counter() - t0, 3))  # noqa: E731
    sam = Sampler(t0)

    load = aqt.addons.AddonManager.loadAddons

    def timed_load(self):
        t = time.perf_counter()
        load(self)
        at["addon_import_ms"] = round((time.perf_counter() - t) * 1000)
    aqt.addons.AddonManager.loadAddons = timed_load

    asked = at.setdefault("decks_asked_by", [])

    def watch_draws():
        import aqt.deckbrowser
        import traceback
        whole = aqt.deckbrowser.DeckBrowser.refresh

        def refresh(self):
            """Who asked Anki to build the Decks screen: the nearest of Due Crew's functions, or Anki's own."""
            st = traceback.extract_stack()[:-1]
            ours = [f"{os.path.basename(f.filename)}:{f.name}" for f in st if "due_crew" in f.filename and "addons21" in f.filename]
            asked.append((" < ".join(reversed(ours[-3:])) if ours else f"anki {st[-1].name}") + f" at {time.perf_counter() - t0:.2f}s")
            return whole(self)
        aqt.deckbrowser.DeckBrowser.refresh = refresh

    def on_profile():
        mark("profile_open")
        if not asked and "draws_watched" not in at:
            at["draws_watched"] = True
            watch_draws()
        if world:
            import due_crew
            world.sign_in(due_crew)
            world.songs_offline(due_crew)
            if args.mcp:
                c = due_crew.app.cfg()
                c["mcp"] = dict(c.get("mcp") or {}, on=True, token="launch-test-token", port=0)
                due_crew.app.save_cfg(c)
            if args.cfg:
                c = due_crew.app.cfg()
                c.update(json.loads(args.cfg))
                due_crew.app.save_cfg(c)
            if first:
                world.seed(anki_days(aqt.mw.col))
            if args.plan:
                make_plan(world, due_crew, args.plan)  # each launch: the stand-in server starts empty every time
            if args.lag:
                # the server as far away as a real one: each of the add-on's requests (its own threads) waits
                handle = world.store.handle
                world.store.handle = lambda *a_, **k_: (time.sleep(args.lag), handle(*a_, **k_))[1]

    def make_plan(world, due_crew, n):
        """A plan I wrote on the big deck: n sets a day apart, each a lecture's tag, half already past."""
        import datetime
        from click_test.world import ME
        systems = ["Cardio", "Renal", "Pulm", "Neuro", "GI", "Heme", "Endo", "Repro", "MSK", "Derm", "Psych", "Immuno"]
        tags = [f"#Big_Step1_v12::#Lectures::{s}::{k:02d}_Section_{k}::{j:02d}_Lecture_Name_{j}"
                for s in systems for k in range(1, 8) for j in range(1, 16)]
        day0 = datetime.date.today() - datetime.timedelta(days=n // 2)
        units = [{"id": f"u{i}", "name": f"Lecture {i + 1}", "opens": (day0 + datetime.timedelta(days=i)).isoformat(),
                  "tags": tags[i * 3 % len(tags):][:3],
                  **({"search": [f'"front {i}7*"', f'back:"back {i}3*"']} if args.searches else {})} for i in range(n)]
        st, made = world.call(ME, "POST", "/plans", {"name": "Big Step 1", "deck": "Big Step 1"})
        st, saved = world.call(ME, "PUT", f"/plans/{made['id']}", {"version": made["version"], "doc": {"deck": "Big Step 1", "units": units}})
        assert st == 200, saved
        at["plan_sets"] = n
        # ...and it runs here, on the big deck: its dates already opened are this computer's (plans.json)
        from due_crew import plan_flow
        st, got = world.call(ME, "POST", "/plans/follow", {"code": saved.get("code")})
        at["plan_follow"] = st
        did = aqt.mw.col.decks.id_for_name("Big Step 1")
        pc = plan_flow._pcfg()
        from due_crew import plans as P
        doc = {"deck": "Big Step 1", "units": units}
        at["plan_known"] = made["id"] in (pc.get("plans") or {})
        if not at["plan_known"]:
            pc.setdefault("plans", {})[made["id"]] = {"deck_id": int(did), "swap": None, "applied": {}, "src": {},
                                                      "seen_version": saved.get("version") or 0, "snapshot": P.snapshot(doc)}
            plan_flow._psave(pc)

    def on_init():
        mark("window")
        if probe:
            import due_crew
            probe.watch_addon(due_crew)
        aqt.mw.resize(1280, 900)
        watch()

    marks = []
    stalls, beat = [], [None]   # the window not answering: gaps between turns of Anki's own loop, over 50 ms

    def watch():
        mw = aqt.mw
        now = time.perf_counter()
        if beat[0] is not None and now - beat[0] > 0.06:
            f = sam.recent or "Anki"
            stalls.append((round(beat[0] - t0, 2), round((now - beat[0]) * 1000), f))
        beat[0] = now
        sam.recent = ""
        if args.mem and len(marks) < (time.perf_counter() - t0):
            marks.append(rss_mb()[0])
        if "decks" in at and "board" not in at and not args.plain:
            import due_crew
            if due_crew.app.board_up() and due_crew._state.get("board_shown"):
                mark("board")
        if "settled" not in at and ("board" in at or (args.plain and "decks" in at)):
            if probe is None or probe.settled(mw):
                mark("settled")
        if time.perf_counter() - t0 >= args.rest:
            return done()
        QTimer.singleShot(10, watch)

    def done():
        sam.on = False
        py, pages = rss_mb()
        out = {"label": args.label or ("plain" if args.plain else os.path.basename(repo)), "first_launch": first,
               "at_s": at, "python_mb": py, "pages_mb": pages, "threads": threading.active_count(),
               "main_thread_busy_ms": sam.ms(sam.busy), "due_crew_main_ms": sam.ms(sam.ours),
               "longest_hold_ms": sam.ms(sam.longest[0]), "longest_hold_in": sam.longest[1],
               "froze_ms_total": sum(x[1] for x in stalls), "froze_longest_ms": max([x[1] for x in stalls] or [0]),
               "froze": [f"{a:g}s: {b} ms in {c}" for a, b, c in stalls],
               "memory_taken_mb": {k: round(v * 4096 / 1e6, 1) for k, v in sam.grew.most_common(12)},
               "by_entry_ms": {k: sam.ms(v) for k, v in sam.outer.most_common(14)},
               "by_function_ms": {k: sam.ms(v) for k, v in sam.inner.most_common(22)}}
        if args.mem:
            import tracemalloc
            now, peak = tracemalloc.get_traced_memory()
            snap = tracemalloc.take_snapshot()
            out["python_heap_mb"], out["python_heap_peak_mb"] = round(now / 1e6, 1), round(peak / 1e6, 1)
            out["held_by_line_mb"] = {f"{s.traceback[0].filename.split('addons21' + os.sep)[-1][-60:]}:{s.traceback[0].lineno}":
                                      round(s.size / 1e6, 2) for s in snap.statistics("lineno")[:18]}
            out["rss_marks_mb"] = marks
        if not args.plain:
            import due_crew
            out["version"] = due_crew.app.ADDON_VERSION
            out["modules"] = len([m for m in sys.modules if m.startswith("due_crew")])
        text = json.dumps(out, indent=1)
        print(text, flush=True)
        if args.out:
            with open(args.out, "w") as f:
                f.write(text)
        threading.Thread(target=lambda: (time.sleep(20), os._exit(0)), daemon=True).start()
        aqt.mw.unloadProfileAndExit()

    gui_hooks.profile_did_open.append(on_profile)
    gui_hooks.main_window_did_init.append(on_init)
    gui_hooks.deck_browser_did_render.append(lambda *_a: (mark("decks"), at.__setitem__("decks_draws", at.get("decks_draws", 0) + 1)))
    sys.argv = ["anki", "-b", base, "-p", PROFILE]
    if args.mem:
        import tracemalloc
        tracemalloc.start()
    else:
        sam.start()
    try:
        aqt.run()
    finally:
        sys.stdout.flush()
        if not args.base:
            shutil.rmtree(base, ignore_errors=True)
        os._exit(0)


if __name__ == "__main__":
    main()

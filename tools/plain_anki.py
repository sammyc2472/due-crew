#!/usr/bin/env python3
"""Plain Anki's own times, for the click test to hold Due Crew to (3.11.5): the same collection
the click test builds, no add-on, and the same four things timed the same way: the Decks screen
drawn again, a deck to its Overview, the first card, an answer (Good to the next question).

    QT_QPA_PLATFORM=offscreen python tools/plain_anki.py --out plain.json

tools/click_test.py --plain plain.json then checks its own times against these (PLAIN_ROOM
in click_test/steps.py). Nothing reaches the network."""

import argparse
import json
import os
import statistics
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
PROFILE = "User 1"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default="plain.json")
    ap.add_argument("--limit", type=float, default=120)
    args = ap.parse_args()
    from click_test import collection
    base = tempfile.mkdtemp(prefix="dc-plain-")
    os.makedirs(os.path.join(base, PROFILE), exist_ok=True)
    collection.build(os.path.join(base, PROFILE, "collection.anki2"))
    import aqt
    import aqt.profiles
    from aqt import gui_hooks
    from aqt.qt import QTimer
    aqt.profiles.ProfileManager.setDefaultLang = lambda pm, idx: pm.setLang("en_US")
    times = {}

    def give_up():
        time.sleep(args.limit)
        print("plain Anki: gave up", flush=True)
        os._exit(2)
    threading.Thread(target=give_up, daemon=True).start()

    def run(gen):
        """A generator of waits: a number (ms to wait) or a callable (wait till it's true)."""
        def step(sent=None):
            try:
                want = gen.send(sent)
            except StopIteration:
                return
            if callable(want):
                def poll():
                    if want():
                        step()
                    else:
                        QTimer.singleShot(5, poll)
                poll()
            else:
                QTimer.singleShot(int(want), step)
        step()

    def js(web, code):
        box = {}
        web.evalWithCallback(code, lambda v: box.update(v=v, done=True))
        return box

    def steps():
        mw = aqt.mw
        idle = lambda: all(getattr(w, "_domDone", True) and not getattr(w, "_pendingActions", None)  # noqa: E731
                           for w in (mw.web, mw.toolbar.web, mw.bottomWeb))
        yield lambda: getattr(mw, "col", None) is not None and mw.state == "deckBrowser" and idle()
        yield 800
        again = []
        for _ in range(5):
            t = time.perf_counter()
            mw.deckBrowser.refresh()
            while True:
                b = js(mw.web, "!!document.querySelector('a.deck')")
                yield lambda: b.get("done")
                if b["v"] and idle():
                    break
                yield 5
            again.append(round((time.perf_counter() - t) * 1000))
            yield 150
        times["decks_redraw_ms"] = statistics.median(again)
        b = js(mw.web, "(function(){var a=[].slice.call(document.querySelectorAll('a.deck')).filter(function(x){"
                       "return x.textContent.trim()==='Course'})[0];a.click();return 1;})()")
        t = time.perf_counter()
        yield lambda: mw.state == "overview"
        while True:
            b = js(mw.web, "!!document.getElementById('study')")
            yield lambda: b.get("done")
            if b["v"]:
                break
            yield 15
        times["deck_to_overview_ms"] = round((time.perf_counter() - t) * 1000)
        yield idle
        js(mw.web, "document.getElementById('study').click()")
        t = time.perf_counter()
        while True:
            b = js(mw.web, "(function(){var q=document.getElementById('qa');return q?q.innerHTML.length:0;})()")
            yield lambda: b.get("done")
            if b["v"] and mw.state == "review":
                break
            yield 10
        times["first_card_ms"] = round((time.perf_counter() - t) * 1000)
        answers, shown, quick = [], [], []
        gui_hooks.reviewer_did_show_question.append(lambda card: shown.append(time.perf_counter()))
        for _ in range(5):
            cid = mw.reviewer.card.id
            yield lambda: mw.reviewer.state == "question" and idle()
            yield 30
            t = time.perf_counter()
            js(mw.reviewer.bottom.web, "document.getElementById('ansbut').click()")
            yield lambda: mw.reviewer.state == "answer" and idle()
            good = time.perf_counter()
            js(mw.reviewer.bottom.web, "[].slice.call(document.querySelectorAll('button[data-ease]')).filter(function(b){"
                                       "return b.getAttribute('data-ease')==='3';})[0].click()")
            yield lambda: mw.state != "review" or (mw.reviewer.card and mw.reviewer.card.id != cid and mw.reviewer.state == "question")
            answers.append(round((time.perf_counter() - t) * 1000))
            if shown and shown[-1] > good:
                quick.append(round((shown[-1] - good) * 1000, 1))
        times["answers_ms"] = answers
        times["answers_shown_ms"] = quick
        with open(args.out, "w") as f:
            json.dump(times, f)
        print("plain Anki:", json.dumps(times), flush=True)
        mw.moveToState("deckBrowser")
        yield 300
        mw.unloadProfileAndExit()

    gui_hooks.main_window_did_init.append(lambda: (aqt.mw.resize(1280, 900), QTimer.singleShot(0, lambda: run(steps()))))
    sys.argv = ["anki", "-b", base, "-p", PROFILE]
    aqt.run()


if __name__ == "__main__":
    main()

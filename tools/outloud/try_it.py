#!/usr/bin/env python3
"""Out loud in real Anki: the add-on, its helper and both models, with files for a microphone.

    QT_QPA_PLATFORM=offscreen QTWEBENGINE_DISABLE_SANDBOX=1 QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu" \\
        <python with aqt> tools/outloud/try_it.py --voice <folder> --mic <folder of 0.wav, 1.wav, ...> --out <folder>

`--voice` is a folder as `voice_setup.py` makes it: python/ (with the libraries), models/, and the ready mark.
The recordings are `SAID` below, in order: one for each time it listens."""
import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CARDS = [
    ("Cloze", "A midshaft humerus fracture can injure the {{c1::radial}} nerve.",
     "It runs in the spiral groove, right against the bone. <img src='arm.png'>"),
    ("Cloze", "Before starting amiodarone, check the {{c1::lungs, liver and thyroid}}."),
    ("Cloze", "ACE inhibitors cause a cough by raising {{c1::bradykinin}}."),
    ("Basic", "What reverses heparin?", "Protamine"),
    ("Basic", "Why do ACE inhibitors cause a cough?",
     "ACE also breaks down bradykinin, so blocking it lets bradykinin build up in the lungs."),
    ("Cloze", "The drug of choice for absence seizures is {{c1::ethosuximide}}."),
    ("Basic", "Name the bone. <img src='wrist.png'>", "Scaphoid"),
    ("Cloze", "In DKA, total body potassium is {{c1::decreased}}."),
    ("Cloze", "Extra."),
]
SAID = [
    "Radial.", "Wait, why?", "Thyroid, and liver.", "Oh, lungs.", "The ulnar nerve.",
    "Make that hard.", "Protamine.", "Bradykinin builds up in the lungs.", "Good.",
    "Skip.", "Scaphoid.", "Yes.", "Stop.",
]
# --hands: keys and buttons in the middle of it. Said, by turn; then what to do, each once its test is true.
HANDS_SAID = {1: "Undo.", 2: "Radial.", 4: "Stop."}
HANDS = [
    ("they turn the first card over while Pip reads", lambda s, r: s.face.title == "Pip’s talking", lambda s, r: r._showAnswer()),
    ("and press 3", lambda s, r: s.turn == 0 and r.state == "answer", lambda s, r: r._answerCard(3)),
    ("Pause on the second, once the first was undone and answered again",
     lambda s, r: s.turn == 3 and r.state == "question", lambda s, r: s.toggle_pause()),
    ("turn it by hand, Pip quiet", lambda s, r: s.paused, lambda s, r: r._showAnswer()),
    ("press 1", lambda s, r: r.state == "answer" and s.flow is None, lambda s, r: r._answerCard(1)),
    ("Carry on", lambda s, r: r.state == "question" and s.flow is None and r.card.id == s.card[0], lambda s, r: s.toggle_pause()),
]
HANDS_WANT = {0: 3, 1: 1}
# --pause: stopped by voice, by the button, and with no card up. The button always has a way on.
PAUSE_SAID = {0: "Hang on.", 2: "Radial.", 4: "Skip.", 5: "Stop."}


def _way_on(s, *_):
    """The little window's button is there, and it's play."""
    return s.face.paused and s.face.pause.isVisibleTo(s.face) and s.face.pause.toolTip() == "Carry on"


PAUSE = [
    ("play, once they said to hang on", lambda s, r: s.turn == 1 and _way_on(s), lambda s, r: s.face.pause.click()),
    ("pause on the second card", lambda s, r: s.turn == 3 and r.state == "question" and not s.face.paused, lambda s, r: s.face.pause.click()),
    ("off to the decks", lambda s, r: s.paused and _way_on(s), lambda s, r: r.mw.moveToState("deckBrowser")),
    ("play there", lambda s, r: r.mw.state == "deckBrowser" and _way_on(s), lambda s, r: s.face.pause.click()),
    ("and back to the deck", lambda s, r: not s.paused, lambda s, r: r.mw.moveToState("review")),
]
PAUSE_WANT = {0: 3, 1: 1}
# --next: a mix-up put side by side, a word said with its weight in the wrong place, a slow answer, and Pip getting one wrong.
NEXT_CARDS = [
    ("Basic", "Which nerve is damaged in claw hand?", "Ulnar"),
    ("Cloze", "A cardioselective beta blocker for heart failure is {{c1::metoprolol}}."),
    ("Cloze", "The drug of choice for absence seizures is {{c1::ethosuximide}}."),
    ("Cloze", "Heparin is reversed by {{c1::protamine}}."),
    ("Basic", "Which nerve is damaged in wrist drop?", "Radial nerve"),       # studied before, and not due
    ("Cloze", "The {{c1::radial}} artery is felt at the wrist."),
]
NEXT_SAID = [
    "The radial nerve.", "Yes.", "Radial.", "The ulnar nerve.", "/mˌɛTəpɹˈOlˌɔl/", "Metoprolol.", ("Is it ethosuximide?", 9), "Yes.",
    "No, that's warfarin. Heparin is protamine.", "Stop.",
]
NEXT_WANT = {0: 1, 1: 3, 2: 2, 3: 3}
# (card, its last grade): what the reviews log should hold at the end, in the order of the cards
WANT = {0: 3, 1: 2, 2: 2, 3: 3, 4: 3, 5: 1, 6: 3}


def main():
    ap = argparse.ArgumentParser()
    for name in ("voice", "mic", "out"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--hands", action="store_true")
    ap.add_argument("--pause", action="store_true", help="stopped and started, by voice and by the button")
    ap.add_argument("--hide", action="store_true", help="the cards covered")
    ap.add_argument("--see", action="store_true", help="they read the cards themselves, and Pip only listens")
    ap.add_argument("--over", action="store_true", help="headphones: they answer while Pip is still talking")
    ap.add_argument("--night", action="store_true")
    ap.add_argument("--slow", action="store_true", help="Pip takes as long as it really does, a picture every 0.4 s")
    ap.add_argument("--next", action="store_true", help="mix-ups, a stumble, a slow answer, Pip's own mistake")
    ap.add_argument("--two", action="store_true", help="two buttons: Again and Good are all there is")
    ap.add_argument("--one", action="store_true", help="a deck of one card: how it says the deck is done")
    ap.add_argument("--log", action="store_true", help="the log kept, and saved to --out at the end")
    ap.add_argument("--limit", type=float, default=100)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    base = tempfile.mkdtemp(prefix="out-loud-")
    os.makedirs(os.path.join(base, "User 1"))
    dest = os.path.join(base, "addons21", "due_crew")
    shutil.copytree(os.path.join(HERE, "..", "..", "due_crew"), dest, ignore=shutil.ignore_patterns("user_files", "__pycache__"))
    shutil.copy(os.path.join(HERE, "fake_sound.py"), os.path.join(dest, "outloud"))
    with open(os.path.join(dest, "meta.json"), "w") as f:       # a Pip of their own, and nobody signed in
        json.dump({"config": {"accent": "blue", "sev_closet": {"bowtie": "2026-01-01"}, "sev_look": ["bowtie"], "two_buttons": args.two}}, f)
    os.environ.update(OUT_LOUD_HOME=args.voice, OUT_LOUD_TEST=os.path.abspath(args.mic))

    from anki.collection import Collection
    col = Collection(os.path.join(base, "User 1", "collection.anki2"))
    ids = []
    if args.one:       # no learning steps, so Good is the end of it
        conf = col.decks.config_dict_for_deck_id(1)
        conf["new"]["delays"] = []
        col.decks.update_config(conf)
    for kind, *fields in NEXT_CARDS if args.next else CARDS[:1 if args.one else -1]:
        note = col.new_note(col.models.by_name(kind))
        note.fields[:len(fields)] = fields
        col.add_note(note, 1)
        ids.append(note.cards()[0].id)
    if args.next:
        col.sched.set_due_date(ids[4:], "9")
        guids = [col.get_card(i).note().guid for i in ids]
        was = os.path.join(base, "addons21", "due_crew_out_loud", "user_files")
        os.makedirs(was)
        with open(os.path.join(was, "mixups.json"), "w") as f:       # as the test add-on had them, days ago
            json.dump([dict(day=-5, key=guids[0] + ":0", card="ulnar", said="radial")] +
                      [dict(day=-d, key=guids[3] + ":0", card="protamine", said="vitamin k", real=True, name="vitamin K") for d in (3, 9)], f)
    col.close()

    import aqt
    import aqt.main
    import aqt.profiles
    import aqt.theme
    from aqt import gui_hooks
    from aqt.qt import QTimer
    aqt.profiles.ProfileManager.setDefaultLang = lambda pm, idx: pm.setLang("en_US")
    aqt.main.AnkiQt.setup_auto_update = lambda *_a: None
    errors, seen, began = [], [], time.time()
    turns = os.path.join(args.mic, "turn.txt")       # which listen the helper is on
    if os.path.exists(turns):
        os.remove(turns)
    sys.excepthook = lambda t, v, tb: (errors.append(f"{t.__name__}: {v}"), sys.__excepthook__(t, v, tb))
    held, result, todo, want = [0], {}, list(HANDS if args.hands else PAUSE if args.pause else []), HANDS_WANT if args.hands else PAUSE_WANT if args.pause else {0: 3} if args.one else NEXT_WANT if args.next else WANT
    if args.two:
        want = {i: 1 if e == 1 else 3 for i, e in want.items()}
        if args.next:
            want[3] = 1       # nobody asked "Hard?", so that "Yes" agrees with Pip's wrong one

    def shot(name):
        if aqt.mw:
            aqt.mw.grab().save(os.path.join(args.out, name + ".png"))

    def finish():
        rows = aqt.mw.col.db.all("select cid, ease from revlog where ease > 0 order by id")
        last = {ids.index(c): e for c, e in rows}
        result["ok"] = last == want and not errors and not todo
        print("grades", last, "wanted", want, "errors", errors, "left to do", [t[0] for t in todo])
        shot("end")
        if args.log:
            app, log = sys.modules["due_crew.app"], sys.modules["due_crew.outloud.log"]
            print("log:", log.save(app._profile_files(), args.out))
        threading.Thread(target=lambda: (time.sleep(12), os._exit(1)), daemon=True).start()
        aqt.mw.unloadProfileAndExit()

    def watch():
        menu = sys.modules["due_crew.outloud.offer"]
        s = menu._now["session"]
        if s and (args.hands or args.pause):
            try:
                with open(turns) as f:
                    s.turn = int(f.read() or -1)
            except OSError:
                s.turn = -1
            held[0] = held[0] + 1 if s.up and todo and (args.pause or aqt.mw.reviewer.card) and todo[0][1](s, aqt.mw.reviewer) else 0
            if held[0] > 8:      # half a second, as a hand would take
                held[0] = 0
                what, _when, act = todo.pop(0)
                print("  by hand:", what, flush=True)
                act(s, aqt.mw.reviewer)
        if s:
            now = (s.face.title, s.face.main.text(), s.face.small.text(), aqt.mw.reviewer.state, aqt.mw.reviewer.card and ids.index(aqt.mw.reviewer.card.id))
            if not seen or seen[-1] != now:
                seen.append(now)
                print(f"{time.time() - began:6.1f}", *now, sep=" | ", flush=True)
                if len(seen) < 45:
                    QTimer.singleShot(150, lambda n=len(seen): shot(f"{n:02d}"))
        if (seen and not s) or (args.one and "deck for now" in str(seen[-3:])) or time.time() - began > args.limit:
            finish()
        else:
            QTimer.singleShot(60, watch)

    def film(n=0):
        shot(f"film-{n:03d}")
        QTimer.singleShot(400, lambda: film(n + 1))

    def poke(n=0):
        """--next: the little window's own buttons, and what it looks like over another app."""
        s = sys.modules["due_crew.outloud.offer"]._now["session"]
        if not s:
            QTimer.singleShot(100, lambda: poke(n))
            return
        w, card = s.face, aqt.mw.reviewer.card and ids.index(aqt.mw.reviewer.card.id)
        if n == 0 and s.up and card == 1:
            w.more.click()
            shot("options")
            up, w.raise_ = w.raise_, lambda: errors.append("raised over another app")   # on a Mac that pulls Anki to the front
            w.float(True)
            w.raise_ = up
            QTimer.singleShot(200, lambda: (w.grab().save(os.path.join(args.out, "floating.png")), w.float(False), w.more.click(), shot("back")))
            n = 1
        elif n == 1 and card == 2:
            w.card.group.button(1).click()       # Hide
            n = 2
        QTimer.singleShot(100, lambda: poke(n))

    def later():
        s = sys.modules["due_crew.outloud.offer"]._now["session"]
        if s:
            s.since = 99 if aqt.mw.reviewer.card and ids.index(aqt.mw.reviewer.card.id) == 2 else 0
        QTimer.singleShot(100, later)

    def go():
        if args.next:
            later()
            poke()
        aqt.mw.resize(900, 640)
        aqt.mw.col.decks.select(1)
        aqt.mw.moveToState("overview")
        menu = sys.modules["due_crew.outloud.offer"]
        menu.keep(way="hear" if args.hide else "see" if args.see else "both", log=args.log)
        if args.night:
            aqt.mw.set_theme(aqt.theme.Theme.DARK)
        if args.over:
            os.environ["OUT_LOUD_OVER"] = os.environ["OUT_LOUD_SLOW"] = "1"
        if args.slow:
            os.environ["OUT_LOUD_SLOW"] = "1"
            film()
        menu.toggle()
        watch()

    gui_hooks.main_window_did_init.append(lambda: QTimer.singleShot(1200, go))
    sys.argv = ["anki", "-b", base, "-p", "User 1"]
    aqt.run()
    sys.exit(0 if result.get("ok") else 1)


if __name__ == "__main__":
    main()

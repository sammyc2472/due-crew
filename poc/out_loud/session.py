"""Out loud, on Anki's review screen. Main thread only.

Anki's hooks say which card is up; `flow.py` says what happens on it; this carries that out. Whatever the person does by
hand wins: a key or a click drops the conversation and follows them.
"""
import json
import os

from aqt import gui_hooks, mw
from aqt.operations import CollectionOp, QueryOp
from aqt.qt import QTimer
from aqt.sound import av_player
from aqt.theme import theme_manager

from . import flow, judge, mixups, pip_art, speech, teach
from .engine import Engine
from .strip import Strip

HERE = os.path.dirname(os.path.abspath(__file__))
KEPT = os.path.join(HERE, "user_files")
NAMES = flow.NAMES
GUESS_EVERY = 12       # cards, at least, between Pip's own wrong answers


class Session:
    def __init__(self, voice, speed, you_grade, hide, pace, on_end, on_hide, on_pace):
        """`hide`: cover the card till it's answered, so it has to be listened to. `on_hide(on)`: the strip changed it.
        `pace`: seconds of quiet that make an answer a slow one. `on_pace(pace)`: they said it wasn't."""
        os.makedirs(KEPT, exist_ok=True)
        self.voice, self.speed, self.you_grade, self.on_end = voice, speed, you_grade, on_end
        self.hide, self.on_hide = hide, on_hide
        self.pace, self.on_pace = pace, on_pace
        self.up = self.paused = False
        self.spoken = None        # speech.Spoken for the card that is up
        self.before = None        # and for the one before it
        self.flow = None
        self.waiting = None       # the id of the reply the flow is waiting for
        self.count = 0
        self.card = None          # (card id, its key in learned.json)
        self.said = ""
        self.last = None          # the last review: {card, key, grade, said, step}
        self.force = None         # (card id, grade): answer it so as soon as it's up
        self.grade = None         # the grade on its way in from the flow
        self.tally = {}           # card id to its grade: what was answered out loud since the last deck was done
        self.learned = _load("learned.json", {})
        self.mixed = _load("mixups.json", [])
        self.offered = set()      # pairs put side by side since the start, so once is enough
        self.since = GUESS_EVERY // 2       # cards since Pip last got one wrong
        self.told = set()         # words whose sound has been put right today
        self.strip = Strip(mw, self.toggle_pause, self.end, self.toggle_hide)
        self.strip.hiding(hide)
        mw.mainLayout.insertWidget(mw.mainLayout.count() - 1, self.strip)
        self.strip.show_state("ask", "Getting Pip ready", "")
        self.engine = Engine(mw.taskman.run_on_main, self.message, os.path.join(KEPT, "voice.log"))
        self.hooks = (
            (gui_hooks.reviewer_did_show_question, self.question),
            (gui_hooks.reviewer_did_show_answer, self.answer),
            (gui_hooks.reviewer_did_answer_card, self.answered),
            (gui_hooks.state_did_change, self.moved),
            (gui_hooks.theme_did_change, self.strip.dress),
        )
        for hook, act in self.hooks:
            hook.append(act)
        self.engine.start()

    def end(self):
        if not self.hooks:
            return
        for hook, act in self.hooks:
            hook.remove(act)
        self.hooks = ()
        self.drop()
        self._cover(False)
        self.engine.stop()
        mw.mainLayout.removeWidget(self.strip)
        self.strip.deleteLater()
        self.on_end()

    # ---- the helper

    def message(self, msg):
        if not self.hooks:
            return
        if msg.get("up"):
            self.up = True
            self.engine.send(do="said", words=teach.load())
            self.sound()
            self.strip.setToolTip(f"Listening on {msg['mic']}, speaking on {msg['speaker']}")
            self.begin()
        elif "status" in msg:
            self.strip.show_state("ask", "Getting Pip ready", msg["status"])
        elif "error" in msg:
            self.strip.show_state("ask", "Something went wrong", msg["error"])
            if msg.get("fatal"):
                self.up = False
                self.drop()
                self.strip.pause.hide()
        elif "words" in msg:
            if msg["words"] == self.waiting and self.lit:
                _page(f"outLoud.at({json.dumps(msg['at'])})")
        elif "hearing" in msg:
            if msg["hearing"] == self.waiting:
                self.strip.show_state("listen", "Listening", f"“{msg['text']}…”")
                _page(f"window.outLoud && outLoud.heard({json.dumps(msg['text'])})")
        elif "turn" in msg:
            if msg["turn"] == self.waiting:
                self._listening()
        elif "id" in msg and msg["id"] == self.waiting:
            said = msg.get("heard", msg.get("thought"))
            if isinstance(said, str) and "heard" in msg:
                said = flow.Heard(said)
                said.after = msg.get("after") or 0
                word = self._word(self.spoken)
                if msg.get("off") and word not in self.told:
                    self.told.add(word)
                    self.trying = word
                if msg.get("off") and word == self.trying:
                    said.off = msg["off"]
            self.step(said)

    def sound(self, voice=None, speed=None):
        self.voice, self.speed = voice or self.voice, speed or self.speed
        self.engine.send(do="voice", name=self.voice, speed=self.speed)

    # ---- teaching a word: the card waits meanwhile

    def hold(self):
        self.held = self.up and not self.paused
        if self.held:
            self.toggle_pause()

    def let_go(self):
        if self.hooks and self.held and self.paused:
            self.toggle_pause()

    def try_word(self, words, word):
        self.engine.send(do="hush")
        self.engine.send(do="said", words=words)
        self.engine.send(do="say", id=0, text=word + ".")

    def teach(self, words):
        self.engine.send(do="said", words=words)

    def begin(self):
        if mw.state == "overview":
            mw.moveToState("review")
        elif mw.state == "review" and mw.reviewer.card:
            (self.answer if mw.reviewer.state == "answer" else self.question)(mw.reviewer.card)
        else:
            self.strip.show_state("ask", "Pip’s ready", "Open a deck and it starts.")

    # ---- what Anki says

    def question(self, card):
        self.drop()
        if not self.up:
            return
        s = self.spoken = spoken(card)
        self._cover(self.hide and not s.picture and not self.paused)
        self.card = (card.id, f"{card.note().guid}:{card.ord}")
        if self.force:
            wanted, grade = self.force
            self.force = None
            if wanted == card.id:
                QTimer.singleShot(0, lambda: self._answer_as(card.id, grade))
                return
        if self.paused:
            return
        av_player.stop_and_clear_queue()
        known = self.learned.get(self.card[1], {})
        self.extra, self.trying = known.get("yes", []), ""
        guess = self._mistake(s)
        self.flow = flow.card(s, self.you_grade, self.extra, known.get("no", []), self.before, self.pace, guess)
        self.step()
        self._ahead(card.id)
        if self._word(s) and self._word(s) not in self.told:
            self.engine.send(do="ready", word=self._word(s))

    def answer(self, card):
        """The answer is showing. When it wasn't the flow that turned it, they did it by hand and grade it themselves."""
        self._cover(False)
        if not self.up or self.flipping or self.paused or self.grade:
            return
        self.drop()
        av_player.stop_and_clear_queue()
        self.spoken = spoken(card)
        self.flow = flow.shown(self.spoken)
        self.said = ""
        self.step()

    flipping = lit = held = False
    trying = ""

    def answered(self, _reviewer, card, ease):
        self.last = dict(card=card.id, key=self.card[1] if self.card and self.card[0] == card.id else None, grade=ease, said=self.said,
                         step=mw.col.undo_status().last_step)
        if self.up and not self.paused:
            self.tally[card.id] = ease
        self.before = self.spoken
        self.grade = None
        self.drop()
        self._cover(self.hide and self.up and not self.paused)      # before the next one shows, or it would flash

    def moved(self, new, old):
        if new == "review" or not self.up:
            return
        self.drop()
        self.engine.send(do="rest")
        if old == "review" and new == "overview":
            self._sum_up()
        elif new != "resetRequired":
            self.strip.show_state("ask", "Pip’s ready", "Open a deck and it starts.")

    def _sum_up(self):
        """How it went, once there is nothing left in the deck. For the person alone, and kept nowhere."""
        if any(mw.col.sched.counts()):
            self.strip.show_state("ask", "Pip’s ready", "Carry on when you like.")
            return
        n, had = len(self.tally), sum(g > 1 for g in self.tally.values())
        self.tally = {}
        line = f"{n} card{'s' * (n != 1)} out loud, and you had {'all of them' if had == n > 1 else had if n > 1 else 'it' if had else 'a go'}." if n else ""
        self.strip.show_state("cheer", "That’s this deck for now", line or "Open another and Pip carries on.")
        if n:
            self.engine.send(do="say", id=0, text="That's this deck for now. " + line)

    # ---- the conversation

    def drop(self):
        """Whatever Pip was saying or waiting to hear is over."""
        busy, self.flow, self.waiting = self.waiting is not None, None, None
        if busy:
            # Only then: it would cut a grade's sound short.
            self.engine.send(do="hush")
            _page("window.outLoud && (outLoud.quiet(), outLoud.pair([]))")

    def step(self, heard=None):
        """Sends the flow what was heard, and does what it asks till it has to wait."""
        first = self.waiting is None
        self.waiting = None
        while self.flow:
            try:
                do, *more = next(self.flow) if first else self.flow.send(heard)
            except StopIteration:
                self.flow = None
                return
            first, heard = False, None
            if do == "say":
                self._talking(more[0])
                self._ask(do="say", text=more[0], lean=more[1] if len(more) > 1 else [],
                          names=(more[2] if len(more) > 2 else self.spoken).names)
                return
            if do in ("listen", "ask"):
                first_say = {"first": more.pop(0)} if do == "ask" else {}
                if first_say:
                    self._talking(first_say["first"])
                else:
                    self._listening()
                answers, hints, limit, *other = more
                about = other[0] if other else self.spoken
                self._ask(do="listen", answers=answers, hints=hints, limit=limit, extra=self.extra if answers and not other else [],
                          asked=about.read, names=about.names, word="" if other or not answers else self._word(about), **first_say)
                return
            if do in ("same", "how_much"):
                s = self.spoken
                self._ask(do=do, question=s.read, answer=" and ".join(s.answers) or s.full, said=more[0])
                return
            if do == "mixed":
                if self._mixed(more[0]):
                    return
                continue
            if do == "pair":
                cards = [[s.read, " and ".join(s.answers) if done else ""] for s, done in more[0]]
                now = next((i for i, c in enumerate(cards) if not c[1]), -1)
                _page(f"outLoud.pair({json.dumps(cards)}, {now})")
            elif do == "slower":
                self.pace = min(60, self.pace + 2)
                self.on_pace(self.pace)
            elif do == "status":
                self.strip.show_state("ask", self.strip.title.text(), more[0])
            elif do == "tone":
                self.engine.send(do="tone", grade=more[0])
                self.strip.show_state("ask" if more[0] == 1 else "cheer", NAMES[more[0]])
            elif do == "flip":
                self.flipping = True
                try:
                    if mw.reviewer.state == "question":
                        mw.reviewer._showAnswer()
                finally:
                    self.flipping = False
            elif do == "look":
                self._cover(False)
            elif do == "note":
                self.said = more[0]
                if more[1]:
                    self._learn(self.card[1], "yes", self.said)
            elif do == "answer":
                self.flow = None
                self.grade = more[0]
                # Long enough to see it on the card, and for the sound.
                here = self.card[0]
                QTimer.singleShot(450, lambda: self._give(here))
            elif do in ("regrade", "undo"):
                self.flow = None
                self._take_back(more[0] if more else None)
            elif do == "stop":
                self.flow = None
                QTimer.singleShot(0, self.end)

    def _talking(self, text):
        self.strip.show_state("talk", "Pip’s talking")
        s = self.spoken
        self.lit = any(t and text.startswith(t) for t in (s.read, s.full, s.said_back, s.why if mw.reviewer.state == "answer" else ""))
        if self.lit:
            _page(f"outLoud.read({json.dumps(text)})")

    def _listening(self):
        self.strip.show_state("listen", "Listening")
        _page("window.outLoud && outLoud.quiet()")

    def _ask(self, **msg):
        self.count += 1
        self.waiting = self.count
        self.engine.send(**{"id": self.count, "names": self.spoken.names if self.spoken else {}, **msg})

    def _give(self, card_id):
        r = mw.reviewer
        if self.hooks and self.grade and mw.state == "review" and r.card and r.card.id == card_id and r.state == "answer":
            r._answerCard(self.grade)
        else:
            self.grade = None

    def _answer_as(self, card_id, grade):
        r = mw.reviewer
        if mw.state == "review" and r.card and r.card.id == card_id:
            self.grade = grade
            r._showAnswer()
            r._answerCard(grade)

    def _take_back(self, grade):
        """"Make that hard", "I had it", "undo": Anki's own undo, then the card is answered again. Only when that review
        is still the last thing done, so it can never undo anything else."""
        last = self.last
        status = mw.col.undo_status()
        if not last or not status.undo or status.last_step != last["step"]:
            self.flow = self._nothing()
            self.step()
            return
        if grade == last["grade"]:
            self.engine.send(do="tone", grade=grade)
            self.question(mw.reviewer.card)
            return
        if grade and last["key"]:
            if grade > 1 and last["grade"] == 1:
                self._learn(last["key"], "yes", last["said"])
                self.mixed = mixups.drop(self.mixed, last["key"])
                _save("mixups.json", self.mixed)
            elif grade == 1 and last["grade"] > 1:
                self._learn(last["key"], "no", last["said"])
        self.said = last["said"]
        self.last = None
        self.tally.pop(last["card"], None)
        if grade:
            self.force = (last["card"], grade)
            self.engine.send(do="tone", grade=grade)
            self.strip.show_state("cheer", f"Changed to {NAMES[grade]}")
        CollectionOp(mw, lambda col: col.undo()).success(lambda _out: QTimer.singleShot(0, _refresh)).failure(
            lambda _e: setattr(self, "force", None)).run_in_background()

    def _nothing(self):
        yield ("say", "There's nothing to change yet.")
        QTimer.singleShot(0, lambda: self.question(mw.reviewer.card) if mw.reviewer.card else None)

    def toggle_pause(self):
        self.paused = not self.paused
        self.strip.pause.setText("Carry on" if self.paused else "Pause")
        self.drop()
        if self.paused:
            self.engine.send(do="rest")
            self.strip.show_state("ask", "Paused", "Pip isn’t listening.")
        elif self.up:
            self.begin()

    def toggle_hide(self):
        self.hide = not self.hide
        self.strip.hiding(self.hide)
        self.on_hide(self.hide)
        r = mw.reviewer
        self._cover(self.hide and self.up and not self.paused and mw.state == "review" and r.state == "question"
                    and self.spoken and not self.spoken.picture)

    def _cover(self, on):
        if on:
            _page(f"outLoud.cover(true, {json.dumps(pip_art.art('listen', theme_manager.night_mode))}, 'Listen, then answer', 'Show this card')")
        elif mw.state == "review":
            _page("window.outLoud && outLoud.cover(false)")

    # ---- what is kept: how this person says an answer, on this computer only

    def _learn(self, key, side, said):
        if not key or not said or judge.thinking(said) or len(said.split()) > 10:
            return
        kept = self.learned.setdefault(key, {})
        other = "no" if side == "yes" else "yes"
        kept[other] = [x for x in kept.get(other, []) if judge.words(x) != judge.words(said)]
        kept[side] = [x for x in kept.get(side, []) if judge.words(x) != judge.words(said)][-7:] + [said]
        _save("learned.json", self.learned)

    def _word(self, s):
        """The answer, when it's one long word worth hearing how it was said."""
        a = s.answers[0].strip(" .") if s and s.judged and len(s.answers) == 1 else ""
        return a if a.isalpha() and len(a) > 6 and not a.isupper() else ""

    # ---- the two they mix up

    def _mixed(self, said):
        """A miss is remembered. When it's one they've made before, a card whose answer is what they said is looked for; the
        flow waits for that, and this is True."""
        s, key, day = self.spoken, self.card[1], mw.col.sched.today
        kept = mixups.add(self.mixed, day, key, s.answers[0], said)
        new = kept is not self.mixed
        if new:
            self.mixed = kept
            _save("mixups.json", kept)
        name = mixups.short(said)
        times = mixups.count(kept, s.answers[0], said) if name else 0
        pair = frozenset((name, mixups.short(s.answers[0])))
        if not new or times < mixups.TWICE or pair in self.offered:
            return False
        self.count += 1
        ident = self.waiting = self.count

        def found(other):
            if other:
                self.offered.add(pair)
                self.mixed = mixups.real(self.mixed, s.answers[0], said)
                _save("mixups.json", self.mixed)
            if self.hooks and self.waiting == ident:
                self.step(dict(times=times, name=other.answers[0].strip(" ."), other=other) if other else None)
        QueryOp(parent=mw, op=lambda col: _other(col, name, s, key), success=found).failure(lambda _e: found(None)).run_in_background()
        return True

    def _mistake(self, s):
        """What Pip says wrongly this time, or "". Only a mix-up of theirs, only now and then."""
        self.since += 1
        if self.since <= GUESS_EVERY or self.you_grade or not s.judged or len(s.answers) != 1 or s.picture:
            return ""
        guess = mixups.usual(self.mixed, s.answers[0]) or ""
        if guess:
            self.since = 0
        return guess

    def _ahead(self, card_id):
        """The next card's reading is made while this one is answered."""
        try:
            for q in mw.col.sched.get_queued_cards(fetch_limit=2).cards:
                if q.card.id != card_id:
                    text = spoken(mw.col.get_card(q.card.id))
                    if text.read:
                        self.engine.send(do="ready", text=text.read, names=text.names)
        except Exception as e:   # noqa: BLE001 - only a head start
            print("out loud: next card:", type(e).__name__)


def _refresh():
    """Anki waits to be the window in front before it shows what changed. Out loud, it often isn't."""
    if mw.state == "review":
        mw.reviewer.refresh_if_needed()


def _page(js):
    """Runs on the review screen's page, which Anki loads afresh at times, so the script goes along each time (it keeps to
    the first)."""
    if mw.reviewer and mw.reviewer.web:
        with open(os.path.join(HERE, "page.js"), encoding="utf-8") as f:
            mw.reviewer.web.eval(f.read() + js if js.startswith("outLoud") else js)


def spoken(card):
    note, kind, template = card.note(), card.note_type(), card.template()
    return speech.spoken(dict(note.items()), template["qfmt"], template["afmt"], card.ord, kind["type"] == 1, " ".join(note.tags))


def _other(col, name, here, key):
    """A card they've studied whose answer is `name`, the nearest to this one there is. Off the main thread."""
    found = {}
    for cid in list(col.find_cards('"re:%s" -is:new -is:suspended' % mixups.search(name)))[:80]:
        card = col.get_card(cid)
        s = spoken(card)
        if s.judged and len(s.answers) == 1 and not s.picture and mixups.is_it(s.answers[0], name) and f"{card.note().guid}:{card.ord}" != key:
            found[cid] = s
    return found.get(mixups.likest(here, found))


def _load(name, empty):
    try:
        with open(os.path.join(KEPT, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return empty


def _save(name, what):
    path = os.path.join(KEPT, name)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(what, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)

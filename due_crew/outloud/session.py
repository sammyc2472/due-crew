"""Out loud, on Anki's review screen. Main thread only.

Anki's hooks say which card is up; `flow.py` says what happens on it; this carries that out. Whatever the person does by
hand wins: a key or a click drops the conversation and follows them.
"""
import json
import os
import re

from aqt import gui_hooks, mw
from aqt.operations import CollectionOp, QueryOp
from aqt.qt import QTimer
from aqt.sound import av_player

from .. import app, two_buttons
from . import flow, judge, kept, mixups, speech, voice_setup
from .engine import Engine
from .window import Window

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = flow.NAMES
GUESS_EVERY = 12       # cards, at least, between Pip's own wrong answers


class Session:
    def __init__(self, conf, keep, on_end, on_teach):
        """`conf`: voice, speed, you_grade ("I'll grade myself"), way ("both", "hear": the card is covered,
        "see": the card isn't read, and its answer is once the next one is up), pace (seconds of
        quiet that make an answer a slow one), at (where the little window is). `keep(name=value)`: remembers one of them."""
        self.voice, self.speed, self.you_grade = conf.get("voice") or "af_heart", conf.get("speed") or 1.0, bool(conf.get("you_grade"))
        self.way, self.pace, self.keep, self.on_end = way(conf), conf.get("pace") or flow.PACE, keep, on_end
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
        self.learned, self.mixed = kept.get("learned"), kept.get("mixed")
        self.offered = set()      # pairs put side by side since the start, so once is enough
        self.since = GUESS_EVERY // 2       # cards since Pip last got one wrong
        self.told = set()         # words whose sound has been put right today
        self.face = Window({**conf, "way": self.way}, {
            "pause": self.toggle_pause, "stop": lambda: QTimer.singleShot(0, self.end), "teach": on_teach, "way": self.set_way,
            "voice": lambda name: self.sound(voice=name), "speed": lambda speed: self.sound(speed=speed), "you_grade": self.set_you_grade,
            "reply": self.reply, "grade": self.by_button, "at": lambda at: keep(at=at)})
        self.face.say("ask", "Getting Pip ready", "")
        self.engine = Engine(mw.taskman.run_on_main, self.message, os.path.join(voice_setup.home(), "voice.log"))
        self.hooks = (
            (gui_hooks.reviewer_did_show_question, self.question),
            (gui_hooks.reviewer_did_show_answer, self.answer),
            (gui_hooks.reviewer_did_answer_card, self.answered),
            (gui_hooks.state_did_change, self.moved),
            (gui_hooks.theme_did_change, self.face.dress),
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
        self.face.end()
        self.on_end()

    # ---- the helper

    def message(self, msg):
        if not self.hooks:
            return
        if msg.get("up"):
            self.up = True
            self.engine.send(do="said", words=kept.get("words"))
            self.engine.send(do="voice", name=self.voice, speed=self.speed)
            self.face.setToolTip(f"Listening on {msg['mic']}, speaking on {msg['speaker']}")
            self.begin()
        elif "status" in msg:
            self.face.say("ask", "Getting Pip ready", msg["status"])
        elif "error" in msg:
            self.face.say("ask", "Something went wrong", msg["error"])
            if msg.get("fatal"):
                self.up = False
                self.drop()
        elif "words" in msg:
            if msg["words"] == self.waiting and (self.lit or self.dark):
                _page(f"outLoud.at({json.dumps(msg['at'])})")
        elif "hearing" in msg:
            if msg["hearing"] == self.waiting:
                self.face.say("listen", "Listening", msg["text"], asked=self.asked)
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

    def sound(self, **new):
        """Another voice or speed: the card is read again in it, so it's heard at once."""
        self.voice, self.speed = new.get("voice", self.voice), new.get("speed", self.speed)
        self.keep(**new)
        self.engine.send(do="voice", name=self.voice, speed=self.speed)
        if self.up and not self.paused and mw.state == "review" and mw.reviewer.state == "question" and mw.reviewer.card:
            self.question(mw.reviewer.card)

    def set_you_grade(self, on):
        self.you_grade = on
        self.keep(you_grade=on)

    def reply(self, words):
        """Yes or No pressed, not said."""
        if self.flow and self.asked:
            self.engine.send(do="hush")
            self.waiting = -1
            self.step(flow.Heard(words))

    def by_button(self, grade):
        """A grade pressed on the little window, over another app."""
        r = mw.reviewer
        if mw.state == "review" and r.card and r.state == "answer":
            r._answerCard(grade)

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
            self.face.say("ask", "Pip’s ready", "Open a deck and it starts.")

    # ---- what Anki says

    def question(self, card):
        self.drop()
        if not self.up:
            return
        s = self.spoken = spoken(card)
        self.told_it = False
        self._cover(self.way == "hear" and not s.picture and not self.paused)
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
        self.two = two_buttons.on(app.cfg())
        self.flow = flow.card(s, self.you_grade, self.extra, known.get("no", []), self.before, self.pace, guess, self.two, self.way == "see", self.carry)
        self.reading, self.carry = self.carry, ""
        self.step()
        self._ahead(card.id)
        if self._word(s) and self._word(s) not in self.told:
            self.engine.send(do="ready", word=self._word(s))

    def answer(self, card):
        """The answer is showing. When it wasn't the flow that turned it, they did it by hand and grade it themselves."""
        if not self.flipping or "<img" in card.answer():
            self._cover(False)
        if not self.up or self.flipping or self.paused or self.grade:
            return
        self.drop()
        av_player.stop_and_clear_queue()
        self.spoken = spoken(card)
        self.flow = flow.shown(self.spoken)
        self.said = ""
        self.step()

    told_it = False           # Pip has said this card's answer already
    flipping = lit = held = dark = two = False
    asked = heard = ""
    trying = ""
    carry = reading = ""      # the last card's answer: to be read over the next one, and being read

    def answered(self, _reviewer, card, ease):
        self.last = dict(card=card.id, key=self.card[1] if self.card and self.card[0] == card.id else None, grade=ease, said=self.said,
                         step=mw.col.undo_status().last_step)
        if self.up and not self.paused:
            self.tally[card.id] = ease
        self.carry = flow.short(self.spoken) if self.way == "see" and self.grade and self.spoken and not self.told_it else ""
        self.before = self.spoken
        self.grade = None
        self.drop()
        self._cover(self.way == "hear" and self.up and not self.paused)      # before the next one shows, or it would flash

    def moved(self, new, old):
        if new == "review" or not self.up:
            return
        self.drop()
        self.engine.send(do="rest")
        if old == "review" and new == "overview":
            self._sum_up()
        elif new != "resetRequired":
            self.face.say("ask", "Pip’s ready", "Open a deck and it starts.")
        self.carry = ""

    def _sum_up(self):
        """How it went, once there is nothing left in the deck. For the person alone, and kept nowhere."""
        if any(mw.col.sched.counts()):
            self.face.say("ask", "Pip’s ready", "Carry on when you like.")
            return
        n, had = len(self.tally), sum(g > 1 for g in self.tally.values())
        self.tally = {}
        line = f"{n} card{'s' * (n != 1)} out loud, and you had {'all of them' if had == n > 1 else had if n > 1 else 'it' if had else 'a go'}." if n else ""
        self.face.say("cheer", "That’s this deck for now", line or "Open another and Pip carries on.")
        if n:
            self.engine.send(do="say", id=0, text=" ".join(filter(None, (self.carry, "That's this deck for now.", line))))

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
                self.asked = re.split(r"(?<=[.!?]) ", more[0])[-1] if more[0].endswith("?") else ""
                self._ask(do="say", text=more[0], lean=more[1] if len(more) > 1 else [],
                          names=(more[2] if len(more) > 2 else self.spoken).names)
                return
            if do in ("listen", "ask"):
                first_say = {"first": more.pop(0)} if do == "ask" else {}
                answers, hints, limit, *other = more
                if hints[:2] != ["yes", "no"]:
                    self.asked = ""
                if first_say:
                    self._talking(first_say["first"], bool(other))
                else:
                    self._listening()
                about = other[0] if other else self.spoken
                self._ask(do="listen", answers=answers, hints=hints, limit=limit, extra=self.extra if answers and not other else [],
                          asked=about.read, names=self.before.names if first_say.get("first") == self.reading != "" and self.before else about.names, once=self.way == "see", word="" if other or not answers else self._word(about), **first_say)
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
                self.keep(pace=self.pace)
            elif do == "status":
                self.heard = more[0]
                self.face.say("ask", self.face.title, more[0])
            elif do == "tone":
                more[0] = self._grade(more[0])
                self.engine.send(do="tone", grade=more[0])
                self.face.say("ask" if more[0] == 1 else "cheer", NAMES[more[0]], self.heard, grade=more[0])
                if self.dark:
                    _page(f"outLoud.mood({'2' if more[0] == 1 else '1'}, {json.dumps(' and '.join(self.spoken.answers))})")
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
                self.grade = self._grade(more[0])
                # Long enough to see it on the card, and for the sound.
                here = self.card[0]
                QTimer.singleShot(1200 if self.grade == 1 and self.way == "see" else 450, lambda: self._give(here))      # a miss needs a look
            elif do in ("regrade", "undo"):
                self.flow = None
                self._take_back(self._grade(more[0]) if more and more[0] else None)
            elif do == "stop":
                self.flow = None
                QTimer.singleShot(0, self.end)

    def _grade(self, grade):
        """With two buttons, 2, 3 and 4 are all Good."""
        return two_buttons.ease((True, grade), self.two)[1] if self.two else grade

    def _talking(self, text, shown=False):
        """`shown`: it's on the screen some other way, so the little window needn't say it."""
        s, up = self.spoken, mw.reviewer.state == "answer"
        self.told_it = self.told_it or up and bool(flow.short(s)) and text.startswith(flow.short(s))
        self.lit = any(t and text.startswith(t) for t in (s.read, s.full, s.said_back, s.why if up else ""))
        self.face.on_card = re.sub(r"\bblank\b", "[...]", s.read)
        self.face.say("talk", "Pip’s talking", line=f"Last one: {text}" if text == self.reading and not up else "" if self.lit or shown or s.picture and not up else text)
        if self.lit or self.dark:
            _page(f"outLoud.read({json.dumps(text)})")

    def _listening(self):
        self.face.say("listen", "Listening", "", line=self.heard if self.trying else "", asked=self.asked)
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
            self.grade, self.told_it = grade, True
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
                kept.put("mixed", self.mixed)
            elif grade == 1 and last["grade"] > 1:
                self._learn(last["key"], "no", last["said"])
        self.said = last["said"]
        self.last = None
        self.tally.pop(last["card"], None)
        if grade:
            self.force = (last["card"], grade)
            self.engine.send(do="tone", grade=grade)
            self.face.say("cheer", f"Changed to {NAMES[grade]}")
        CollectionOp(mw, lambda col: col.undo()).success(lambda _out: QTimer.singleShot(0, _refresh)).failure(
            lambda _e: setattr(self, "force", None)).run_in_background()

    def _nothing(self):
        yield ("say", "There's nothing to change yet.")
        QTimer.singleShot(0, lambda: self.question(mw.reviewer.card) if mw.reviewer.card else None)

    def toggle_pause(self):
        self.paused = not self.paused
        self.face.paused = self.paused
        self.drop()
        if self.paused:
            self.engine.send(do="rest")
            self.face.say("ask", "Paused", "")
        elif self.up:
            self.begin()

    def set_way(self, new):
        """Hear and see the card, only hear it, or only see it. The one that's up starts over in it."""
        self.way = new
        self.keep(way=new)
        self._cover(new == "hear" and self.up and not self.paused and mw.state == "review" and self.spoken and not self.spoken.picture)
        if self.flow and mw.state == "review" and mw.reviewer.state == "question" and mw.reviewer.card:
            self.question(mw.reviewer.card)

    def _cover(self, on):
        """The lights down: the card is covered, and each word is there once Pip has said it."""
        self.dark = self.face.dark = bool(on)
        if on:
            _page("outLoud.lights(true, 'Show this card')")
        elif mw.state == "review":
            _page("window.outLoud && outLoud.lights(false)")

    # ---- what is kept: how this person says an answer, on this computer only

    def _learn(self, key, side, said):
        if not key or not said or judge.thinking(said) or len(said.split()) > 10:
            return
        mine = self.learned.setdefault(key, {})
        other = "no" if side == "yes" else "yes"
        mine[other] = [x for x in mine.get(other, []) if judge.words(x) != judge.words(said)]
        mine[side] = [x for x in mine.get(side, []) if judge.words(x) != judge.words(said)][-7:] + [said]
        kept.put("learned", self.learned)

    def _word(self, s):
        """The answer, when it's one long word worth hearing how it was said."""
        a = s.answers[0].strip(" .") if s and s.judged and len(s.answers) == 1 else ""
        return a if a.isalpha() and len(a) > 6 and not a.isupper() else ""

    # ---- the two they mix up

    def _mixed(self, said):
        """A miss is remembered. When it's one they've made before, a card whose answer is what they said is looked for; the
        flow waits for that, and this is True."""
        s, key, day = self.spoken, self.card[1], mw.col.sched.today
        all_of = mixups.add(self.mixed, day, key, s.answers[0], said)
        new = all_of is not self.mixed
        if new:
            self.mixed = all_of
            kept.put("mixed", all_of)
        name = mixups.short(said)
        times = mixups.count(all_of, s.answers[0], said) if name else 0
        pair = frozenset((name, mixups.short(s.answers[0])))
        if not new or times < mixups.TWICE or pair in self.offered:
            return False
        self.count += 1
        ident = self.waiting = self.count

        def found(other):
            if other:
                self.offered.add(pair)
                self.mixed = mixups.real(self.mixed, s.answers[0], said, other.answers[0].strip(" ."))
                kept.put("mixed", self.mixed)
            if self.hooks and self.waiting == ident:
                self.step(dict(times=times, name=other.answers[0].strip(" ."), other=other) if other else None)
        QueryOp(parent=mw, op=lambda col: _other(col, name, s, key), success=found).failure(lambda _e: found(None)).run_in_background()
        return True

    def _mistake(self, s):
        """What Pip says wrongly this time, or "". Only a mix-up of theirs, only now and then."""
        self.since += 1
        if self.since <= GUESS_EVERY or self.you_grade or self.way == "see" or not s.judged or len(s.answers) != 1 or s.picture:
            return ""
        guess = mixups.usual(self.mixed, s.answers[0]) or ""
        if guess:
            self.since = 0
        return guess

    def _ahead(self, card_id):
        """The next card's reading is made while this one is answered: with "see", that is this one's answer."""
        if self.way == "see":
            if flow.short(self.spoken):
                self.engine.send(do="ready", text=flow.short(self.spoken), names=self.spoken.names)
            return
        try:
            for q in mw.col.sched.get_queued_cards(fetch_limit=2).cards:
                if q.card.id != card_id:
                    text = spoken(mw.col.get_card(q.card.id))
                    if text.read:
                        self.engine.send(do="ready", text=text.read, names=text.names)
        except Exception as e:   # noqa: BLE001 - only a head start
            print("out loud: next card:", type(e).__name__)


def way(conf):
    """`hide` was the switch it had in its first days."""
    return conf.get("way") if conf.get("way") in ("both", "hear", "see") else "hear" if conf.get("hide") else "both"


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

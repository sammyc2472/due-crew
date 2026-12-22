"""One card's conversation, as a generator. Pure: it yields what should happen and is sent what was heard.

  ("say", text)                         Pip speaks; sent None when done
  ("listen", answers, hints, seconds)   sent what was heard, or None if nothing was
  ("flip",)                             show the answer
  ("tone", 1 to 4)
  ("answer", 1 to 4)                    grade this card; the flow ends there
  ("regrade", 1 to 4)                   change the last card's grade; the flow ends there, the card comes back after
  ("undo",)                             the same way, with no new grade
  ("status", text)                      the line on screen
  ("note", said, counted)               remember that this was (or wasn't) this card's answer
  ("look",)                             uncover the card, when it's hidden
  ("stop",)
"""
from . import judge

NAMES = {1: "Again", 2: "Hard", 3: "Good", 4: "Easy"}


def card(s, you_grade=False, extra=(), blocked=()):
    """`s`: speech.Spoken. `extra` and `blocked`: ways of saying it that a person has counted, or taken back."""
    hints = [f for a in s.answers for f in _hints(a)] if s.judged else []
    reading = s.read or "This one's a picture. Have a look."
    yield ("status", "")
    yield ("say", reading)
    said, helped, asked, quiet = "", False, False, 0
    while True:
        heard = yield ("listen", s.answers if s.judged else [], hints, 12 if not quiet else 25)
        if heard is None:
            quiet += 1
            if quiet == 1:
                yield ("say", "Take your time. Say skip if you want the answer.")
            else:
                yield ("say", "I'll wait. Say go when you're ready.")
                yield from _wait()
                yield ("say", reading)
                quiet = 0
            continue
        cmd = judge.command(heard)
        # An answer can also be a command's word ("low" never is, "stop codon" might start one): the card comes first.
        if cmd and not (s.judged and judge.verdict(heard, s.answers) == "right"):
            if isinstance(cmd, tuple) or cmd == "undo":
                yield cmd if isinstance(cmd, tuple) else ("undo",)
                return
            if cmd == "stop":
                yield ("stop",)
                return
            if cmd == "pause":
                yield ("say", "Paused. Say go when you're ready.")
                yield from _wait()
                yield ("say", reading)
                continue
            if cmd in ("repeat", "go"):
                yield ("say", reading)
                continue
            if cmd == "look":
                yield ("look",)
                continue
            if cmd == "skip":
                yield from _missed(s, "", you_grade)
                return
            continue
        if judge.thinking(heard):
            continue
        said = (said + " " + heard).strip()
        yield ("status", f"I heard “{said}”")
        if not s.judged or you_grade:
            yield from _yours(s, you_grade)
            return
        v = "wrong" if judge.words(said) in [judge.words(b) for b in blocked] else judge.verdict(said, s.answers, extra)
        if v == "right":
            g = 2 if helped else 3
            yield ("flip",)
            yield ("tone", g)
            if helped:
                yield ("say", "Hard, because I helped.")
            yield ("note", said, None)
            yield ("answer", g)
            return
        if v == "sounds" and not asked:
            asked = True
            yield ("say", "Did you say " + " and ".join(s.answers) + "?")
            reply = yield ("listen", [], ["yes", "no"], 10)
            if judge.command(reply or "") in ("yes", ("regrade", 3)):
                yield ("flip",)
                yield ("tone", 2 if helped else 3)
                yield ("note", said, True)
                yield ("answer", 2 if helped else 3)
                return
            yield from _missed(s, said, you_grade)
            return
        if v == "part" and not helped:
            helped = True
            yield ("say", "Not all of it. What else?")
            continue
        yield from _missed(s, said, you_grade)
        return


def shown(s):
    """The person turned the card over themselves: all that's left is a grade."""
    while True:
        heard = yield ("listen", [], ["again", "hard", "good", "easy"], 60)
        if heard is None:
            continue
        g = judge.grade(heard)
        cmd = judge.command(heard)
        if g:
            yield ("tone", g)
            yield ("answer", g)
            return
        if cmd == "stop":
            yield ("stop",)
            return
        if cmd == "repeat":
            yield ("say", s.full or s.read)


def _hints(answer):
    """What the recognizer is told to expect: the answer as written, and each other way of saying it."""
    bare = " ".join(answer.split())
    if judge.words(bare) in (["increased"], ["decreased"]):
        # Told only one, it would lean that way.
        return ["high", "low", "increased", "decreased"]
    return [bare] + [" ".join(f) for f in judge.forms(answer)[1:]]


def _missed(s, said, you_grade):
    yield ("flip",)
    if you_grade:
        yield from _yours(s, True, flipped=True)
        return
    yield ("tone", 1)
    yield ("say", _answer(s))
    yield ("note", said, None)
    yield ("answer", 1)


def _answer(s):
    """The answer in the card's own words: a short gap card's whole sentence, or the back."""
    if s.full and len(s.full.split()) <= 45:
        return s.full
    return ". ".join(s.answers) or "Have a look at the answer."


def _yours(s, you_grade, flipped=False):
    if not flipped:
        yield ("flip",)
    yield ("say", _answer(s) + (" How was it?" if you_grade else " Did you have it?"))
    yield from shown(s)


def _wait():
    while True:
        heard = yield ("listen", [], ["go", "okay", "carry on"], 600)
        if judge.command(heard or "") in ("go", "yes"):
            return

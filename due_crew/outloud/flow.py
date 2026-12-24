"""One card's conversation, as a generator. Pure: it yields what should happen and is sent what was heard.

  ("say", text[, words[, card]])        Pip speaks, leaning on `words`; sent None when done. `card`: whose words, when not this one's
  ("listen", answers, hints, seconds)   sent what was heard, or None if nothing was
  ("ask", text, answers, hints, seconds[, card])  the two together, so an answer can come before Pip has finished
  ("same", said)                        does the Mac's model think it means the answer? sent "yes", "no" or None
  ("how_much", said)                    how much of a long answer it was: sent ["all"], ["part", what's missing], ["none"] or None
  ("flip",)                             show the answer
  ("tone", 1 to 4)
  ("answer", 1 to 4)                    grade this card; the flow ends there
  ("regrade", 1 to 4)                   change the last card's grade; the flow ends there, the card comes back after
  ("undo",)                             the same way, with no new grade
  ("mixed", said)                       a miss, remembered. Sent None, or {"times", "name", "other": Spoken}: they mix these two up
  ("pair", [[Spoken, shown], ...])      the two side by side, each with its answer once `shown`; [] takes them away
  ("slower",)                           they said that wasn't slow: wait longer before asking again
  ("status", text)                      the line on screen
  ("note", said, counted)               remember that this was (or wasn't) this card's answer
  ("look",)                             uncover the card, when it's hidden
  ("flag",)                             "flag that": mark this place in the log
  ("stop",)
"""
import re

from . import judge
from .back import back as one_sentence

READS = 3.5    # words a second, reading to yourself
GO = ["go", "okay", "carry on"]       # what it waits for once it has stopped
PACE = 8       # seconds of quiet before an answer that make it a slow one


class Heard(str):
    """What was heard, with how long it took them to start, and how the word goes if they stumbled on it."""
    after = 0.0
    off = ""


NAMES = {1: "Again", 2: "Hard", 3: "Good", 4: "Easy"}


def card(s, you_grade=False, extra=(), blocked=(), before=None, pace=PACE, guess="", two=False, quick=False):
    """`s`: speech.Spoken. `extra` and `blocked`: ways of saying it that a person has counted, or taken back.
    `before`: the last card's Spoken, since "why?" comes once Pip has moved on.
    `two`: Again and Good are the only grades. `pace`: seconds before an answer that make it slow. `guess`: Pip answers this one, wrongly, and is to be set straight.
    `quick`: they read the card themselves. Pip only listens, and says the answer, and only that, when it was missed."""
    hints = [f for a in s.answers for f in _hints(a)] if s.judged else _long_words(s.full)
    reading = s.read or "This one's a picture. Have a look."
    if guess:
        reading = "My turn. " + _guessed(s, guess)
    yield ("status", "")
    said, helped, asked, quiet, read, waited = "", False, False, 0, not quick, 0
    reads = len(s.read.split()) / READS + 4 * s.picture if quick else 0       # their own reading isn't a long think
    while True:
        what = (s.answers if s.judged else [], hints, 12 + round(reads) if not quiet else 25)
        heard = yield ("ask", reading, *what) if read else ("listen", *what)
        read = False
        if heard is None:
            quiet += 1
            waited += what[2]
            if quiet == 1:
                yield ("say", "Take your time. Say skip if you want the answer.")
            else:
                yield ("say", "I'll wait. Say go when you're ready.")
                yield from _wait()
                quiet, read, waited = 0, not quick, 0
            continue
        waited += getattr(heard, "after", 0)
        order = judge.command(heard)
        if order in ("yes", "no") and not guess and s.judged and judge.polar(s.answers):
            order = None         # that is the answer, right or wrong
        if guess and order in ("no", "yes"):
            if order == "yes":
                yield ("say", "It fooled me too.")
                yield from _missed(s, "", you_grade, quick=quick)
                return
            yield ("say", "What is it, then?")
            read = False
            continue
        # An answer can also be a command's word ("low" never is, "stop codon" might start one): the card comes first.
        if order and not (s.judged and judge.verdict(heard, s.answers, asked=s.read) == "right"):
            if isinstance(order, tuple) or order == "undo":
                yield order if isinstance(order, tuple) else ("undo",)
                return
            if order == "stop":
                yield ("stop",)
                return
            if order == "pause":
                yield ("say", "Paused. Say go when you're ready.")
                yield from _wait()
                read, waited = not quick, 0
                continue
            if order in ("repeat", "go"):
                read, waited = order == "repeat" or not quick, 0
                continue
            if order == "why":
                yield _why(before)
                read = not quick
                continue
            if order == "look":
                yield ("look",)
                continue
            if order == "flag":
                yield ("flag",)
                continue
            if order == "skip":
                yield from _missed(s, "", you_grade, quick=quick)
                return
            continue
        if judge.thinking(heard) or quick and not said and _not_yet(heard, s, before):
            continue
        said = (said + " " + heard).strip()
        yield ("status", said)
        if not s.judged or you_grade:
            yield from _yours(s, you_grade, said=said, quick=quick)
            return
        v = "wrong" if judge.words(said) in [judge.words(b) for b in blocked] else judge.verdict(said, s.answers, extra, s.read)
        if guess and v != "right" and judge.put_right(said, s.answers, s.read):
            v = "right"
        if v == "right":
            g = 2 if helped and not two else 3
            yield ("flip",)
            slow = waited >= pace + 6 * s.picture or waited >= pace / 2 and judge.unsure(said)
            if slow and not two and not helped and not guess and not quick:
                g = yield from _slow()
                if not g:
                    return
            yield ("tone", g)
            if quick and helped:
                pass
            elif helped and not two:
                yield ("say", "Hard, because I helped.")
            elif guess:
                yield ("say", s.answers[0][:1].upper() + s.answers[0][1:].rstrip(".") + ". Of course. Thanks.", s.lean)
            elif g == 3 and getattr(heard, "off", ""):
                yield from _stumbled(s, heard.off)
            yield ("note", said, None)
            yield ("answer", g)
            return
        if v == "wrong" and not blocked and (yield ("same", said)) == "yes":
            v = "sounds"
        if v == "sounds" and not asked:
            asked = True
            yield ("say", "Did you mean " + " and ".join(s.answers) + "?")
            reply = yield ("listen", [], ["yes", "no"], 10)
            if judge.command(reply or "") in ("yes", ("regrade", 3)):
                yield ("flip",)
                yield ("tone", 2 if helped else 3)
                yield ("note", said, True)
                yield ("answer", 2 if helped else 3)
                return
            yield from _missed(s, said, you_grade, quick=quick)
            return
        if v == "part" and not helped:
            helped = True
            yield ("say", "Not all of it. What else?")
            continue
        yield from _missed(s, said, you_grade, v == "wrong", quick)
        return


def shown(s, yes=3, no=1):
    """The person turned the card over themselves: all that's left is a grade. `yes`, `no`: what those stand for."""
    while True:
        heard = yield ("listen", [], ["again", "hard", "good", "easy"], 60)
        if heard is None:
            continue
        order = judge.command(heard)
        g = {"yes": yes, "no": no}.get(order) or judge.grade(heard)
        if g:
            yield ("tone", g)
            yield ("answer", g)
            return
        if order == "stop":
            yield ("stop",)
            return
        if order == "pause":
            yield ("say", "Paused. Say go when you're ready.")
            yield from _wait()
        if order == "repeat":
            yield ("say", _answer(s), s.lean)
        if order == "why":
            yield _why(s)
        if order == "flag":
            yield ("flag",)


def _why(s):
    """The card's own Extra. Pip adds nothing of its own."""
    if not s:
        return ("say", "Answer this one first.")
    return ("say", s.why, [], s) if s.why else ("say", "That card doesn't say.")


def _hints(answer):
    """What the recognizer is told to expect: the answer as written, and each other way of saying it."""
    bare = " ".join(answer.split())
    if judge.words(bare) in (["increased"], ["decreased"]):
        # Told only one, it would lean that way.
        return ["high", "low", "increased", "decreased"]
    return [bare] + [" ".join(f) for f in judge.forms(answer)[1:]]


def _long_words(text):
    """For an answer that is explained, the words the recognizer is likeliest to mangle. The person judges those, not Pip."""
    return sorted({w for w in re.findall(r"[A-Za-z]{8,}", text)}, key=len, reverse=True)[:12]


def _missed(s, said, you_grade, mixed=False, quick=False):
    yield ("flip",)
    if you_grade:
        yield from _yours(s, True, flipped=True, quick=quick)
        return
    yield ("tone", 1)
    pair = (yield ("mixed", said)) if mixed and said and len(s.answers) == 1 else None
    if pair:
        often = {2: "twice now", 3: "three times now"}.get(pair["times"], f"{pair['times']} times now")
        yield ("say", f"{_answer(s, quick)} You've mixed that up with {pair['name']} {often}. Want the two side by side?", s.lean)
        if judge.command((yield ("listen", [], ["yes", "no"], 8)) or "") in ("yes", "go"):
            if (yield from _side_by_side(pair["other"], s)) == "stop":
                yield ("stop",)
                return
    else:
        yield ("say", _answer(s, quick), [] if quick else s.lean)
    yield ("note", said, None)
    yield ("answer", 1)


def _side_by_side(a, b):
    """The two they mix up, asked one after the other. Only practice: neither is graded for it."""
    had, up = 0, [[a, False], [b, False]]
    for one in up:
        yield ("pair", [list(x) for x in up])
        s = one[0]
        heard = yield ("ask", s.read, s.answers, [f for x in s.answers for f in _hints(x)], 12, s)
        order = judge.command(heard or "")
        if order == "stop":
            yield ("pair", [])
            return "stop"
        right = judge.verdict(heard or "", s.answers, asked=s.read) == "right"
        had += right
        one[1] = True
        yield ("pair", [list(x) for x in up])
        yield ("tone", 3 if right else 1)
        if not right:
            yield ("say", _answer(s), s.lean, s)
    yield ("say", "That's them untangled." if had == 2 else "We'll come back to those.")
    yield ("pair", [])


def _slow():
    """Right, but it took a while. The person has the last word; quiet is a yes. None: they want to stop."""
    yield ("say", "Right. That took a while. Hard?")
    reply = yield ("listen", [], ["yes", "no", "good", "hard"], 5)
    order = judge.command(reply or "")
    if order == "stop":
        yield ("stop",)
        return None
    g = order[1] if isinstance(order, tuple) else {"yes": 2, "no": 3}.get(order) or judge.grade(reply or "") or 2
    if g > 2:
        yield ("slower",)
    return g


def _stumbled(s, how):
    """The right word, with its weight in the wrong place. Said once, then theirs to try. It changes no grade."""
    word = s.answers[0].strip(" .")
    yield ("status", how)
    yield ("say", f"Right. It's said {word}. Your turn.", [word])
    again = yield ("listen", s.answers, [word], 6)
    if again and judge.verdict(again, s.answers, asked=s.read) == "right":
        yield ("say", f"Nearly. {word}." if getattr(again, "off", "") else "There it is.", [word])


def _guessed(s, guess):
    """The card's sentence with the wrong thing in it, as a question."""
    if re.search(r"\bblank\b", s.read):
        return re.sub(r"\bblank\b(?: \([^)]*\))?", lambda _m: guess, s.read, count=1).rstrip(" .?") + "?"
    made = one_sentence(s.read, guess)
    return made[0].rstrip(".") + "?" if made else f"{s.read} {guess[:1].upper() + guess[1:]}?"


def short(s):
    """The answer and nothing round it."""
    return " and ".join(a.strip(" .") for a in s.answers) + "." if s.judged else ""


def _not_yet(heard, s, before):
    """Reading the card themselves, some do it aloud, and some say the last answer over once they've heard it: neither is an answer to this one."""
    if judge.verdict(heard, s.answers, asked=s.read) != "wrong" if s.judged else False:
        return False
    said = judge.words(heard)
    if len(said) > 2 and " ".join(said) in " ".join(judge.words(s.read)):
        return True
    return bool(before and before.judged and getattr(heard, "after", 0) < 3 and judge.verdict(heard, before.answers, asked=before.read) == "right")


def _answer(s, quick=False):
    """The answer in the card's own words: question and answer as one sentence, a short gap card's sentence, or the back.
    `quick`: only the answer."""
    if quick and short(s):
        return short(s)
    if s.said_back:
        return s.said_back
    if s.full and len(s.full.split()) <= 45:
        return s.full
    return ". ".join(s.answers) or "Have a look at the answer."


def _yours(s, you_grade, flipped=False, said="", quick=False):
    back = "" if quick else _answer(s)       # quick: it's in front of them
    if not flipped:
        yield ("flip",)
    if said and s.full and not you_grade:
        got = yield ("how_much", said)
        if got:
            much, left = got[0], got[1] if len(got) > 1 else ""
            line, yes, no = {"all": (" I'd call that good. Yes?", 3, 1), "part": (f" You left out: {left}. Hard?", 2, 1),
                             "none": (" I didn't hear that. Again?", 1, 3)}[much]
            yield ("say", (back + line).strip(), s.lean)
            yield from shown(s, yes, no)
            return
    if not (quick and you_grade):
        yield ("say", (back + (" How was it?" if you_grade else " Did you have it?")).strip(), s.lean)
    yield from shown(s)


def _wait():
    while True:
        heard = yield ("listen", [], GO, 600)
        if judge.command(heard or "") in ("go", "yes"):
            return

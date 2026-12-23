"""The answers this person gives instead: "radial" where the card says ulnar. Pure, and kept on this computer only
(`user_files/mixups.json`: one line for each miss, {"day", "key", "card", "said"}, and "real" once a card of theirs has what was said for an
answer: till then it may only be a word misheard).

A mix-up is a pair, whichever way round: saying radial for ulnar and ulnar for radial are the same tangle.
"""
import re

from . import judge, same

KEEP_DAYS = 90
MOST = 600
TWICE = 2           # on so many different days or cards: once is a slip
_LEAD = judge.FILLERS | judge.SMALL | {"it", "is", "its", "was", "i", "think", "maybe", "that", "thats", "probably", "guess", "wait", "no", "like"}
_NOT = judge.UP | judge.DOWN | {"yes", "no", "true", "false", "both", "neither", "none", "all", "nothing", "idea", "normal"}      # these answer half the deck


def short(text):
    """The name in what was said: "um, the radial nerve?" is radial. "" when there's none, or it was a sentence."""
    ws = [w for w in judge.words(text) if w not in _LEAD]
    bare = [w for w in ws if w not in judge.GENERIC] or ws
    return " ".join(bare) if 0 < len(bare) <= 4 and not _NOT & set(bare) and any(len(w) > 2 for w in bare) else ""


def is_it(a, b):
    """One name, or two for the same thing."""
    a, b = short(a), short(b)
    return bool(a) and (a == b or judge.words(a) in same.ways(judge.words(b), judge.words) or
                        judge.closeness(a.split(), b.split()) >= 0.9 and judge.closeness(b.split(), a.split()) >= 0.9)


def add(kept, day, key, card, said):
    """`kept` with this miss: once a day for one card. Told by whether a name was said at all."""
    said, card = short(said), short(card)
    if not said or not card or is_it(said, card) or any(x["day"] == day and x["key"] == key and is_it(x["said"], said) for x in kept):
        return kept
    return [x for x in kept if day - x["day"] < KEEP_DAYS][-MOST + 1:] + [dict(day=day, key=key, card=card, said=said)]


def drop(kept, key):
    """The person says they had it: the last miss on that card wasn't one."""
    for i in range(len(kept) - 1, -1, -1):
        if kept[i]["key"] == key:
            return kept[:i] + kept[i + 1:]
    return kept


def count(kept, card, said):
    """How many times these two were mixed up, either way round."""
    return sum(is_it(x["card"], card) and is_it(x["said"], said) or is_it(x["card"], said) and is_it(x["said"], card) for x in kept)


def real(kept, card, said, name=""):
    """The same, now that a card has been found whose answer is what was said: `name`, as it's written there."""
    pair = [x for x in kept if count([x], card, said)]
    return [dict(x, real=True, **{"name" if is_it(x["said"], said) else "of": name or said}) if x in pair else x for x in kept]


def usual(kept, card):
    """What this person tends to say when the answer is `card`, or None."""
    tally, names = {}, {}
    for x in kept:
        if not x.get("real"):
            continue
        # Either way round.
        said = x["said"] if is_it(x["card"], card) else x["card"] if is_it(x["said"], card) else None
        if said:
            tally[said] = tally.get(said, 0) + 1
            names[said] = x.get("name" if said == x["said"] else "of") or names.get(said) or said
    if not tally:
        return None
    said, n = max(tally.items(), key=lambda t: t[1])
    return names[said] if n >= TWICE else None


def search(name):
    """Finds cards whose answer is `name`: a gap that holds it, or a field that is it."""
    ws = r"[\s-]+".join(re.escape(w) for w in name.split())
    tail = r"(?:\s+(?:" + "|".join(sorted(judge.GENERIC)) + r"))?"
    tag = r"(?:\s|&nbsp;|<[^>]*>)*"
    return (r"(?i)\{\{c\d+::" + tag + "(?:the )?" + ws + tail + tag + r"(?:::[^}]*)?\}\}|(?:^|\x1f)" + tag + "(?:the )?" + ws + tail + r"[.*]?" + tag + r"(?:$|\x1f)")


def likest(here, others):
    """Of `others` ({anything: speech.Spoken}), the one whose question is most like `here`'s: that's the pair worth hearing side by side."""
    mine = {w for w in judge.words(here.read) if w not in judge.SMALL}

    def like(s):
        ws = {w for w in judge.words(s.read) if w not in judge.SMALL}
        return len(mine & ws) / (len(mine | ws) or 1) - len(ws) / 200
    return max(others, key=lambda k: like(others[k]), default=None)

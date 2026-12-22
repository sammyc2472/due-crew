"""Is what was said the card's answer? Pure: no Anki, no audio, standard library only.

The add-on and the voice helper (`worker.py`, in its own Python) both import this one.
"""
import re

GRADES = {"again": 1, "hard": 2, "good": 3, "easy": 4}
FILLERS = {"um", "umm", "uh", "uhh", "er", "erm", "ah", "oh", "hmm", "hm", "mm", "mhm", "like", "so", "well", "the", "a", "an",
           "is", "it", "its", "it's", "i", "think", "maybe", "be", "would"}
SMALL = {"the", "a", "an", "of", "and", "or", "in", "to", "is", "by", "with", "for", "on", "at", "from"}
NUMBERS = {w: str(n) for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen twenty".split())}
NUMBERS.update(thirty="30", forty="40", fifty="50", sixty="60", seventy="70", eighty="80", ninety="90", hundred="100")
UP = {"increased", "increases", "increase", "increasing", "elevated", "elevates", "elevation", "high", "higher", "raised", "up"}
DOWN = {"decreased", "decreases", "decrease", "decreasing", "reduced", "reduces", "low", "lower", "lowered", "down", "diminished"}
GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "Δ": "delta", "κ": "kappa", "λ": "lambda", "μ": "mu", "µ": "mu"}
OPPOSITES = (("hyper", "hypo"), ("intra", "extra"), ("nephrotic", "nephritic"), ("acute", "chronic"), ("macro", "micro"),
             ("systolic", "diastolic"), ("afferent", "efferent"), ("abduct", "adduct"), ("proximal", "distal"))


def words(text):
    """Lower-case words, numbers as digits, arrows and Greek letters spelled out, "high" and "elevated" as one word."""
    t = str(text)
    for a, b in GREEK.items():
        t = t.replace(a, " " + b + " ")
    t = t.replace("↑", " increased ").replace("↓", " decreased ").replace("%", " percent ").replace("’", "'").lower()
    t = re.sub(r"'s\b", "", t).replace("'", "")
    t = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", t)
    out = []
    for w in re.findall(r"[a-z0-9]+", t):
        out.append("increased" if w in UP else "decreased" if w in DOWN else NUMBERS.get(w, w))
    return out


def thinking(text):
    """All that was said is "um" and the like."""
    return all(w in FILLERS for w in re.findall(r"[a-z']+|\d+", str(text).lower().replace("’", "'")))


# ---- what a person can say that isn't an answer

_SAY = {
    "pause": ("hang on", "hold on", "one sec", "one second", "wait", "wait a second", "wait a minute", "pause"),
    "repeat": ("say that again", "say it again", "repeat", "repeat that", "read it again", "read that again", "what was that",
               "come again"),
    "look": ("show me", "show me the card", "show the card", "let me see", "let me see it"),
    "skip": ("skip", "skip it", "i dont know", "dont know", "no idea", "not sure", "im not sure", "pass", "tell me",
             "show answer", "show me", "show the answer", "flip"),
    "stop": ("stop", "stop listening", "im done", "that's it", "thats it", "stop reviewing"),
    "undo": ("undo", "undo that", "go back"),
    "yes": ("yes", "yep", "yeah", "yup", "yes i did", "i did", "correct"),
    "no": ("no", "nope", "nah", "no i didnt", "i didnt", "wrong"),
    "go": ("go", "go on", "ready", "carry on", "next", "continue", "im ready", "go ahead", "okay", "ok"),
}
_ASK = re.compile(r"\b(?:make|mark|call|grade|count) (?:that|it|this)(?: one)?(?: as)?(?: an?)? (again|hard|good|easy|wrong|right)\b"
                  r"|\bthat was (again|hard|good|easy|wrong|right)\b")


def command(text):
    """"pause", "repeat", … or ("regrade", 1 to 4), or None when it isn't one."""
    t = re.sub(r"[^a-z ]+", "", str(text).lower().replace("’", "'").replace("'", "")).split()
    line = " ".join(w for w in t if w not in ("um", "umm", "uh", "uhh", "oh", "please", "pip", "actually"))
    if not line or len(line) > 48:
        return None
    m = _ASK.search(line)
    if m:
        return ("regrade", dict(GRADES, wrong=1, right=3)[m.group(1) or m.group(2)])
    if any(s in line for s in ("i had it", "i had that", "i got it", "i got that", "i said that", "i was right", "i knew it")):
        return ("regrade", 3)
    core = re.sub(r"^(okay|ok) (?=.)|(?<=.) (okay|ok)$", "", line)
    for name, lines in _SAY.items():
        if line in lines or core in lines:
            return name
    return None


def grade(text):
    """A bare grade, for when the answer is showing."""
    said = re.findall(r"[a-z]+", str(text).lower())
    if len(said) > 5:
        return None
    for w in said:
        if w in GRADES:
            return GRADES[w]
    return {"yes": 3, "no": 1}.get(command(text))


# ---- the answer

def forms(answer):
    """The ways one blank may be said: as written, without its brackets, what is in them, and either side of a slash
    or an "or" ("Streptococcus pneumoniae (pneumococcus)")."""
    raw = str(answer)
    bare = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", raw)
    texts = [raw, bare] + re.findall(r"\(([^)]+)\)", raw)
    texts += [p for p in re.split(r"\s*/\s*|\s+or\s+|\s*;\s*|\s+aka\s+", bare) if len(p.strip()) > 1]
    out = []
    for t in texts:
        w = words(t)
        w = [x for x in w if x not in SMALL] or w
        if w and w not in out:
            out.append(w)
    return out


def verdict(text, answers, extra=()):
    """"right", "sounds" (close enough to ask), "part" (some of the blanks) or "wrong". `extra`: ways of saying it the
    person has had counted before."""
    said = words(text)
    if not said:
        return "wrong"
    if any(said == words(x) for x in extra):
        return "right"
    right = near = 0
    items = [i for a in answers for i in _items(a)]
    for a in items:
        best = max((closeness(said, f) for f in forms(a)), default=0)
        right += best >= 0.9
        near += 0.68 <= best < 0.9
    if right == len(items):
        # Every word was there; "high PTH, low calcium" and the other way round have the same ones. So does "high, no, low".
        ways = _directions(words(" ".join(answers)))
        return "sounds" if ways and _directions(said) != ways else "right"
    if right + near == len(items):
        return "sounds"
    return "part" if right + near else "wrong"


def _items(answer):
    """A blank that holds a list is so many blanks ("lungs, liver and thyroid"), so half of it is half right."""
    parts = [p for p in re.split(r",\s*(?:and\s+)?|\s+and\s+", re.sub(r"\([^)]*\)", " ", answer)) if words(p)]
    return parts if len(parts) > 1 else [answer]


def _directions(ws):
    return [w for w in ws if w in ("increased", "decreased")]


def closeness(said, form):
    """How well a form was said, 0 to 1: as well as its worst word, so "aortic stenosis" is no match for "pyloric
    stenosis". A long answer may miss one word and is then only close."""
    each = [_best(said, w) for w in form]
    got = sorted(each)
    # "Protamine" for "protamine sulfate": the word that names it, so worth asking.
    if len(each) > 1 and each[0] >= 0.9 and got[0] < 0.68 and 2 * sum(x >= 0.9 for x in each) >= len(each):
        return 0.7
    if len(got) >= 4 and got[0] < 0.68:
        return min(0.8, got[1])
    return got[0] if got else 0


def _best(said, target):
    """The best match of one word anywhere in what was said. Up to five heard words are joined before comparing: a long
    drug name comes back split, and letters come one by one."""
    best = 0.0
    for i in range(len(said)):
        if i and said[i - 1] == "not":
            continue
        for n in range(1, 6):
            part = said[i:i + n]
            if len(part) < n or "not" in part:
                break
            heard = "".join(part)
            if heard == target:
                return 1.0
            # Short words are too alike to guess at: "low" and "slow", "QT" and "PT".
            if len(target) <= 5 or len(heard) <= 3 or len(heard) > 2 * len(target) or _opposite(heard, target):
                continue
            spelled, sounded = _like(heard, target), _like(_sound(heard), _sound(target))
            if sounded > 0.95 and spelled > 0.55:
                best = max(best, 0.95)
            best = max(best, (spelled + sounded) / 2)
    return best


def _opposite(a, b):
    """Pairs that sound alike and mean the reverse are never close."""
    if {a, b} == {"increased", "decreased"}:
        return True
    return any((x in a and y in b and y not in a) or (y in a and x in b and x not in a) for x, y in OPPOSITES)


def _like(a, b):
    if not a or not b:
        return 0.0
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        corner, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            corner, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, corner + (x != y))
    return 1 - row[-1] / max(len(a), len(b))


def _sound(w):
    """A rough spelling of how a word sounds, so "bradie kynan" sits next to "bradykinin"."""
    if len(w) > 4 and w.endswith("e"):
        w = w[:-1]
    for a, b in (("ph", "f"), ("th", "t"), ("ch", "k"), ("ck", "k"), ("qu", "kw"), ("x", "ks"), ("ce", "se"), ("ci", "si"),
                 ("cy", "si"), ("c", "k"), ("q", "k"), ("z", "s"), ("j", "g"), ("y", "i"), ("d", "t"), ("b", "p"), ("v", "f"),
                 ("g", "k"), ("m", "n"), ("h", "")):
        w = w.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiou]", "a", w))

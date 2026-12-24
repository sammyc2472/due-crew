"""Is what was said the card's answer? Pure: no Anki, no audio, standard library only.

The add-on and the voice helper (`worker.py`, in its own Python) both import this one.
"""
import re

try:
    from . import same, sense
except ImportError:      # in the helper, where these files stand alone
    import same
    import sense

GRADES = {"again": 1, "hard": 2, "good": 3, "easy": 4}
FILLERS = {"um", "umm", "uh", "uhh", "er", "erm", "ah", "oh", "hmm", "hm", "mm", "mhm", "like", "so", "well", "the", "a", "an",
           "is", "it", "its", "it's", "i", "think", "maybe", "be", "would"}
SMALL = {"the", "a", "an", "of", "and", "or", "in", "to", "is", "by", "with", "for", "on", "at", "from"}
NUMBERS = {w: str(n) for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen twenty".split())}
NUMBERS.update(first="1", second="2", third="3", fourth="4", fifth="5", sixth="6", seventh="7", eighth="8", ninth="9", tenth="10", eleventh="11", twelfth="12")
NUMBERS.update(thirty="30", forty="40", fifty="50", sixty="60", seventy="70", eighty="80", ninety="90", hundred="100")
UP = {"increased", "increases", "increase", "increasing", "elevated", "elevates", "elevation", "high", "higher", "raised", "up", "raises", "raise", "raising", "elevate", "elevations", "elevating", "rise", "rises", "rising", "greater", "more", "boosts", "upregulates", "upregulated"}
DOWN = {"decreased", "decreases", "decrease", "decreasing", "reduced", "reduces", "low", "lower", "lowered", "down", "diminished", "less", "fewer", "drop", "drops", "dropping", "dropped", "fall", "falls", "falling", "lowers", "lowering", "downregulates",
        "downregulated"}
GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "Δ": "delta", "κ": "kappa", "λ": "lambda", "μ": "mu", "µ": "mu"}
OPPOSITES = (("hyper", "hypo"), ("intra", "extra"), ("nephrotic", "nephritic"), ("acute", "chronic"), ("macro", "micro"),
             ("systolic", "diastolic"), ("afferent", "efferent"), ("abduct", "adduct"), ("proximal", "distal"))


# Alike by ear, and not each other: told to expect one, the recognizer hears it in the other (worker.Ears._which)
TWINS = (*OPPOSITES, ("glucagon", "glycogen"), ("ureter", "urethra"), ("ureteral", "urethral"), ("dysphagia", "dysphasia"), ("supra", "infra"),
         ("inter", "intra"))
# Said the same: nobody can hear which, so either counts
SAID_ALIKE = {"ileum": "ilium", "illium": "ilium", "mucous": "mucus", "peroneal": "perineal"}


ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12, "XIII": 13}
_ROMAN = re.compile(r"\b(II|III|VI|VII|VIII|IX|XI|XII|XIII)\b|(?<=\b(?:CN|HR|LA|DR) )([IVX]+)\b|(?i:(?<=type )|(?<=stage )|(?<=grade )|(?<=class )|(?<=nerve )"
                    r"|(?<=factor )|(?<=phase )|(?<=lead )|(?<=bipolar )|(?<=angiotensin )|(?<=antithrombin )|(?<=collagen ))([IVX]+)\b")


# A capital A that names one of a kind, and isn't the little word: "vitamin A", "hepatitis A", "group A strep".
_LETTER_A = re.compile(r"(?i:(?<=\bvitamin )|(?<=\bhepatitis )|(?<=\bgroup )|(?<=\btype )|(?<=\bprotein )|(?<=\bhemophilia )|(?<=\binfluenza ))[Aa]\b|(?<=[A-Za-z] )A\b(?! [a-z])")
_SHARES = ((r"\b(?:one |a )half (?:a |an |of a |of an )?(?=\w)|\bhalf (?:a|an|of a|of an) ", "0.5 "), (r"\b(?:one|a) half\b|\bhalf\b", "1 2"), (r"\b(?:one|a) third\b", "1 3"), (r"\btwo thirds\b", "2 3"),
           (r"\b(?:one|a) (?:quarter|fourth)\b", "1 4"), (r"\bthree (?:quarters|fourths)\b", "3 4"))
_UNITS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine".split())}
_TENS = {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}


def _counted(ws):
    """Numbers said in words, as one: "a hundred and twenty" is 120, "twenty one" is 21, "one point five" is 1.5."""
    out, i = [], 0
    while i < len(ws):
        w, after = ws[i], ws[i + 1] if i + 1 < len(ws) else ""
        if w in _TENS:
            more = _UNITS.get(after, 0)
            out.append(str(_TENS[w] + more))
            i += 2 if more else 1
        elif w in _UNITS and w != "zero" and after in _TENS:        # "one thirty five"
            more = _UNITS.get(ws[i + 2], 0) if i + 2 < len(ws) else 0
            out.append(str(100 * _UNITS[w] + _TENS[after] + more))
            i += 3 if more else 2
        elif after in ("hundred", "thousand") and (w == "a" or w in NUMBERS or w.isdigit()):
            n = (1 if w == "a" else int(NUMBERS.get(w, w))) * (100 if after == "hundred" else 1000)
            i += 2
            rest = i + (ws[i:i + 1] == ["and"])
            if after == "hundred" and rest < len(ws) and (ws[rest] in _TENS or ws[rest] in NUMBERS and int(NUMBERS[ws[rest]]) < 100 or ws[rest].isdigit() and int(ws[rest]) < 100):
                got = _counted(ws[rest:rest + 2])
                n += int(float(got[0]))
                i = rest + (2 if len(got) == 1 and rest + 1 < len(ws) else 1)
            out.append(str(n))
        elif after == "point" and i + 2 < len(ws) and (w in _UNITS or w.isdigit()) and (ws[i + 2] in _UNITS or ws[i + 2].isdigit()):
            out.append(f"{_UNITS.get(w, w)}.{_UNITS.get(ws[i + 2], ws[i + 2])}")
            i += 3
        else:
            out.append(w)
            i += 1
    return out


def words(text):
    """Lower-case words, numbers as digits, arrows and Greek letters spelled out, "high" and "elevated" as one word."""
    t = _LETTER_A.sub("lettera", _ROMAN.sub(lambda m: str(ROMAN.get(m[0], m[0])), str(text)))
    for a, b in GREEK.items():
        t = t.replace(a, " " + b + " ")
    t = t.replace("↑", " increased ").replace("↓", " decreased ").replace("%", " percent ").replace("’", "'").lower()
    t = re.sub(r"\bdown'?s? syndrome\b|\bdown's\b|\bdowns\b", "trisomy 21", t)
    t = re.sub(r"'s\b", "", t).replace("'", "")
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", t))
    for a, b in _SHARES:
        t = re.sub(a, b, t)
    t = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", re.sub(r"(?<![\d.])\.(?=\d)", "0.", t))
    out = []
    for w in _counted(re.findall(r"\d+\.\d+|[a-z0-9]+", t)):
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
    "why": ("why", "wait why", "but why", "why is that", "why though", "how come", "tell me why", "tell me more", "explain", "explain that",
            "explain it", "wait why is that", "whats the extra", "read the extra"),
    "skip": ("skip", "skip it", "i dont know", "dont know", "no idea", "not sure", "im not sure", "pass", "tell me",
             "show answer", "show me", "show the answer", "flip"),
    "stop": ("stop", "stop listening", "im done", "that's it", "thats it", "stop reviewing"),
    "undo": ("undo", "undo that", "go back"),
    "flag": ("flag", "flag it", "flag that", "flag this", "flag this one", "flag that one", "mark this one", "mark that one", "flag this card", "flag that card"),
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


HEDGES = re.compile(r"\b(?:is it|maybe|i think|i guess|i want to say|possibly|probably|not sure|u[hm]+|er+m?|hm+)\b|\?\s*$", re.I)


def unsure(text):
    """It was said as a question, or as a guess."""
    return bool(HEDGES.search(str(text)))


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

def texts(answer):
    """`forms`, as they're written."""
    bare = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", str(answer))
    out = [bare if len(re.sub(r"\W", "", bare)) > 2 else str(answer)] + re.findall(r"\(([^)]{3,})\)", str(answer))
    out += [p for p in re.split(r"\s*/\s*|\s+or\s+|\s*;\s*|\s+aka\s+", bare) if len(p.strip()) > 1]
    return [t for i, t in enumerate(out) if words(t) and t not in out[:i]] or [str(answer)]


def forms(answer):
    """The ways one blank may be said: as written, without its brackets, what is in them, and either side of a slash
    or an "or" ("Streptococcus pneumoniae (pneumococcus)")."""
    raw = str(answer)
    bare = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", raw)
    texts = [raw] + ([bare] if len(re.sub(r"\W", "", bare)) > 2 else []) + re.findall(r"\(([^)]{3,})\)", raw)
    texts += [p for p in re.split(r"\s*/\s*|\s+or\s+|\s*;\s*|\s+aka\s+", bare) if len(p.strip()) > 1]
    out = []
    for t in texts:
        w = words(t)
        w = [x for x in w if x not in SMALL] or w
        if w and w not in out:
            out.append(w)
    return out


def twins(text):
    """`text` with a word turned into what it's mistaken for: "hyperkalemia" gives ["hypokalemia"]."""
    out = []
    for pair in TWINS:
        for a, b in (pair, pair[::-1]):
            other = re.sub(rf"\b{a}", b, text, flags=re.I)
            if other != text and other not in out:
                out.append(other)
    return out


def other_one(text, answers):
    """They said what an answer is mistaken for ("nephrotic" for nephritic), and not the answer: no second hearing, spelled by ear, changes that."""
    said = set(words(text))
    for a in answers:
        mine = set(words(a))
        if any(new and new <= said and not (mine - set(words(t))) & said for t in twins(a) for new in [set(words(t)) - mine]):
            return True
    return False


GENERIC = {"nerve", "artery", "vein", "muscle", "ligament", "bone", "gland", "lobe", "nucleus", "valve", "cell", "cells", "syndrome", "disease", "virus",
           "enzyme", "hormone", "gene", "receptor", "receptors", "fracture", "infection", "therapy", "treatment", "test", "drug", "type"}


_OVER = {"over", "plus", "minus"}
_ABOUT = {"about", "approximately", "around", "roughly", "approx"}
_MORE = re.compile(r"(?i)[>≥]|\b(?:greater|more|higher|older) than(?: or equal to)?|\bat least|\babove|\bover(?= ?\d)")
_LESS = re.compile(r"(?i)[<≤]|\b(?:less|fewer|lower|younger) than(?: or equal to)?|\bat most|\bunder|\bbelow")


def formula(answer):
    """The answer is arithmetic, where the order matters: "odds over 1 plus odds"."""
    ws = words(answer)
    return any(w in _OVER or w == "times" and not ws[i].isdigit() for i, w in enumerate(ws[1:-1]))


def _sum(text):
    """A formula in a shape that can be compared: "A plus B" is "B plus A", "A over B" isn't "B over A"."""
    t = str(text).lower()
    for a, b in (("divided by", "over"), ("multiplied by", "times"), ("all over", "over"), ("the sum of", ""), ("the quantity", ""), ("/", " over "),
                 ("÷", " over "), ("+", " plus "), ("×", " times "), ("*", " times "), (" - ", " minus "), ("−", " minus ")):
        t = t.replace(a, b)
    t = re.sub(r"(?<=\d)-(?=[a-z])", " minus ", t)
    ws = [w for w in words(re.split(r"=|\bequals\b|\bis\b", t)[-1]) if w not in FILLERS - {"a", "i"}]
    ws = [w[:-1] if len(w) > 3 and w.endswith("s") and w not in ("plus", "minus", "times") else w for w in same.one_name(ws, words)]

    def split(xs, by):
        out = [[]]
        for x in xs:
            out.append([]) if x == by else out[-1].append(x)
        return out
    return [sorted(sorted(split(term, "times")) for term in split(side, "plus")) for side in split(ws, "over")]


def _formula_verdict(text, answer):
    got, want = _sum(text), _sum(answer)
    if got == want:
        return 1
    # The same shape with a word or two misheard.
    flat = lambda x: [w for side in x for term in side for part in term for w in part]      # noqa: E731
    a, b = flat(got), flat(want)
    if [[len(t) for t in side] for side in got] == [[len(t) for t in side] for side in want] and len(a) == len(b):
        if all(x == y or (min(len(x), len(y)) > 2 and not _opposite(x, y) and _like(x, y) >= 0.6) for x, y in zip(a, b)):
            return 0.8
    return 0


def _compared(text):
    """"> 65", "over 65" and "more than 65" as one, and "about" gone."""
    t = _LESS.sub(" lessthan ", _MORE.sub(" morethan ", str(text)))
    return " ".join(w for w in t.split() if w.lower() not in _ABOUT)


YES = {"yes", "yep", "yeah", "yup", "true", "correct", "right", "does", "do", "is", "are", "can", "will"}
NO = {"no", "nope", "nah", "false", "incorrect", "wrong", "doesnt", "dont", "isnt", "arent", "cant", "cannot", "wont", "not"}


def polar(answers):
    """The answer is a yes or a no: "yes", "no", or "" when it's something else."""
    ws = words(answers[0]) if len(answers) == 1 else []
    return "yes" if ws in (["yes"], ["true"]) else "no" if ws in (["no"], ["false"]) else ""


def _amount(text):
    """(from, to, unit) when `text` is only a number and what it counts: time in hours, a percent as a share. Else None."""
    text = re.sub(r"(?i)\b(?<!half )an? (?=(?:day|week|month|year|hour|minute|second)$)", "1 ", str(text).strip(" ."))
    ws = [w for w in words(_compared(text)) if w not in _OVERS | FILLERS | _ABOUT | {"of", "to", "and", "or", "between", "morethan", "lessthan", "every", "after", "within", "old"}]
    if not ws or not re.match(r"[\d.]+$", ws[0]):
        return None
    ns = []
    while ws and re.match(r"[\d.]+$", ws[0]):
        ns.append(float(ws.pop(0)))
    if len(ws) > 1 and "per" not in ws or len(ws) > 3 or len(ns) > 2:
        return None
    unit = " ".join(ws).rstrip("s")
    if len(ns) == 2 and not unit and ns[0] < ns[1] <= 4 and re.search(r"/|half|third|quarter|fourth", str(text), re.I):
        ns, unit = [ns[0] / ns[1]], "share"
    if unit == "percent":
        ns, unit = [n / 100 for n in ns], "share"
    unit = {"mg": "milligram", "mcg": "microgram", "ug": "microgram", "g": "gram", "kg": "kilogram", "ml": "milliliter", "l": "liter", "cm": "centimeter", "mm": "millimeter"}.get(unit, unit)
    long = {"second": 1 / 3600, "sec": 1 / 3600, "minute": 1 / 60, "min": 1 / 60, "hour": 1, "hr": 1, "day": 24, "week": 168, "wk": 168, "month": 730, "year": 8760, "yr": 8760}.get(unit)
    if long:
        ns, unit = [n * long for n in ns], "time"
    return ns[0], ns[-1], unit


_OVERS = {"over", "above", "under", "below", "older", "younger", "than", "past", "least", "most", "at", "age", "aged"}


def _side(text):
    """"over" and "under" an amount: 1, -1, or 0 when it doesn't say."""
    t = str(text)
    return -1 if _LESS.search(t) or "lessthan" in t or "younger" in t.lower() else 1 if _MORE.search(t) or "morethan" in t or re.search(r"(?i)\b(?:over|past|older)\b", t) else 0


def _measured(said, answer):
    """For an answer that's an amount: 1, 0.75 (near enough to ask), -1 (another amount), or None when it's not one."""
    a, b = _amount(answer), _amount(said)
    if not a or not b:
        return None
    if _side(answer) * _side(said) < 0:
        return -1
    if b[2] != a[2]:
        # "Fifty" for 50%, "sixty five" for 65 years: the unit goes without saying, and another one doesn't.
        bare = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", " ".join(words(answer)))]
        return 1 if bare and not b[2] and [b[0], b[1]] == [bare[0], bare[-1]] else -1 if b[2] or not a[2] else None
    if all(abs(x - y) <= 0.001 * max(x, y) for x, y in zip(a[:2], b[:2])):
        return 1
    if all(abs(x - y) <= 0.09 * max(x, y) for x, y in zip(a[:2], b[:2])) and a[2] == "time" or a[0] <= b[0] and b[1] <= a[1]:
        return 0.75
    return -1


# "Warfarin, no wait, heparin": what comes after is the answer.
_NO_WAIT = re.compile(r"(?i)(?:\b(?:no,? wait|wait,? no|actually|i mean|i meant|sorry|scratch that)\b|(?<=[a-z][,.;]) no\b)[,. ]*")


def verdict(text, answers, extra=(), asked=""):
    """As `_verdict`, for someone who may correct themselves or name two."""
    parts = _NO_WAIT.split(str(text))
    if len(parts) > 1 and words(parts[-1]) and not thinking(parts[-1]):
        got = _verdict(parts[-1], answers, extra, asked)
        if got == "right":
            return got
        whole = _verdict(text, answers, extra, asked)
        return "sounds" if whole == "right" else whole
    got = _verdict(text, answers, extra, asked)
    if got == "right" and " or " in f" {text} ".lower() and not any(" or " in f" {a} ".lower() for a in answers):
        # "Heparin or warfarin" is one too many.
        each = [_verdict(p, answers, extra, asked) for p in re.split(r"(?i)\bor\b", str(text)) if words(p)]
        if "right" in each and "wrong" in each:
            return "sounds"
    return got


def _verdict(text, answers, extra=(), asked=""):
    """"right", "sounds" (close enough to ask), "part" (some of the blanks) or "wrong". `extra`: ways of saying it the
    person has had counted before. `asked`: the question, whose own words needn't be said again ("Which nerve?" "Radial")."""
    said = words(text)
    if not said:
        return "wrong"
    if any(said == words(x) for x in extra):
        return "right"
    run = "".join(words(answers[0])) if len(answers) == 1 else ""
    if run.isdigit() and run == "".join(said):
        return "right"       # "nine twenty two" for 9;22
    if len(answers) == 1 and formula(answers[0]):
        got = _formula_verdict(text, answers[0])
        return "right" if got == 1 else "sounds" if got else "wrong"
    which = polar(answers)
    if which:
        there = said[:2] if len(said) > 4 else said
        yes, no = YES & set(there) - (set() if set(said) <= YES | FILLERS else {"right"}), NO & set(there)
        return "wrong" if bool(yes) == bool(no) and not no else "right" if (which == "no") == bool(no) else "wrong"
    answers = [_compared(a) for a in answers]
    said = words(_compared(text))
    way = {"morethan", "lessthan"}
    if not way & set(said):
        answers = [" ".join(w for w in a.split() if w not in way) for a in answers]
    right = close = half = 0
    given = GENERIC & set(words(asked))
    items = [i for a in answers for i in _items(a)]
    near_to = {}

    def near(w):
        if w not in near_to:
            near_to[w] = _best(said, w)
        return near_to[w]
    for a in items:
        best = max((closeness(said, f) for f in ways(a, given)), default=0)
        if best < 1 or len(said) > 1:
            meant = amount = _measured(text, a) if len(items) == 1 else None
            if meant is None:
                each = [sense.score(text, t, words, near, asked, [x for x in items if x != a]) for t in texts(a)]
                meant = max(each)
                # The other way round, and nothing heard fits better.
                meant = -1 if meant <= 0 and each[0] == -1 else meant
                if best >= 0.9 and each[0] != 0.75:
                    meant = 1
            ours, theirs = ({w for w in x if w[0].isdigit()} for x in (words(a), said))
            if amount is None and meant < 1 and ours and theirs and not ours & theirs:
                meant = -1        # T10 is no T4
            half += meant == 0.5 and best < 0.68
            best = 0 if meant == -1 else 1 if meant == 1 else meant if best >= 0.9 else max(best, meant)
        right += best >= 0.9
        close += 0.68 <= best < 0.9
    if right == len(items):
        # Every word was there; "high PTH, low calcium" and the other way round have the same ones. So does "high, no, low".
        ups = _directions(words(" ".join(answers)))
        mine = _directions(said)
        return "sounds" if ups and mine and mine != ups else "right"
    if right + close == len(items):
        return "sounds"
    return "part" if right + close + half else "wrong"


def put_right(text, answers, asked=""):
    """Did they set someone else straight? "No, that's warfarin. Heparin is protamine": it only has to be in one of the parts."""
    parts = [text, *re.split(r"[.,;!?]\s*|\b(?:it's|its|it is|is|not|but)\b", str(text))]
    return any(p and verdict(p, answers, asked=asked) == "right" for p in parts)


def ways(answer, given=()):
    """`forms`, each also by its other names, and without the words the question gave away."""
    out = forms(answer)
    for f in list(out):
        out += [w for w in same.ways(f, words) if w not in out]
        bare = [w for w in f if w not in given]
        if bare and bare not in out:
            out.append(bare)
    return out


def _items(answer):
    """A blank that holds a list is so many blanks ("lungs, liver and thyroid"), so half of it is half right."""
    parts = [p for p in re.split(r",\s*(?:and\s+)?|\s+and\s+", re.sub(r"\([^)]*\)", " ", answer)) if words(p)]
    return parts if len(parts) > 1 else [answer]


def _directions(ws):
    return [w for w in ws if w in ("increased", "decreased")]


def closeness(said, form):
    """How well a form was said, 0 to 1: as well as its worst word, so "aortic stenosis" is no match for "pyloric
    stenosis". A long answer may miss one word and is then only close."""
    said, form = ([SAID_ALIKE.get(w, w) for w in x] for x in (said, form))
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
            if n > 1 and part[0] in ("the", "of", "and"):
                break         # "the immune" isn't thiamine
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
    return any((x in a and y in b and y not in a) or (y in a and x in b and x not in a) for x, y in TWINS)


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

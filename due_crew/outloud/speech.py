"""A card, made ready to say. Pure: takes field text and template text, returns what Pip reads.

The card's own words, always. Two things change: the gap is said as "blank", and symbols a voice can't read are said in
full. Nothing is added, dropped or reordered.
"""
import html
import re
from dataclasses import dataclass, field

from . import formula, judge, short
from .back import back as one_sentence

BLANK = "blank"
# Said in full, since a voice skips them or reads them by name.
SYMBOLS = (("+/-", " plus or minus "), ("+/−", " plus or minus "), ("(+)", " positive "), ("(-)", " negative "), ("(−)", " negative "), ("↑↑", " markedly increased "), ("↓↓", " markedly decreased "), ("↑", " increased "), ("↓", " decreased "),
           ("⟶", " leads to "), ("→", " leads to "), ("->", " leads to "), ("≥", " at least "), ("≤", " at most "), ("±", " plus or minus "),
           ("≈", " about "), ("~", " about "), ("&", " and "), ("α", " alpha "), ("β", " beta "), ("γ", " gamma "),
           ("δ", " delta "), ("Δ", " delta "), ("κ", " kappa "), ("λ", " lambda "), ("μ", " mu "), ("µ", " mu "), ("°", " degrees "),
           ("•", ". "), ("…", ". "), ("×", " times "), ("=", " equals "))
_BY_KEYBOARD = ((r">/=|=>(?= ?\d)|>=", "≥"), (r"</=|=<|<=(?!=)", "≤"), (r"=/=|!=|≠", " isn’t "), (r"<-+>|↔|⟷|⇌|⇄", " goes both ways with "), (r"-{2,}>|=+>|⇒|—>|–>|➔|➜|➡", "→"),
                # "5' → 3'" is a direction; 1° and 2° are primary and secondary, but for a burn or a temperature
                (r"(?<=[35]['’′]) ?(?:→|->) ?(?=[35]['’′])", " to "), (r"\b([123])(?:°|º)(?= ?[a-z/])(?! ?(?:burn|C\b|F\b))", lambda m: {"1": "primary", "2": "secondary", "3": "tertiary"}[m[1]]),
                (r"(?i)(\b(?:convert|change|turn|go(?:es)?\b|from\b)[^→.?!:;]{1,40}?) ?→", r"\1 to "),
                (r"([αβγδΔκλμ])(?=-)", lambda m: {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "Δ": "delta", "κ": "kappa", "λ": "lambda", "μ": "mu"}[m[1]]))
MAX_WORDS = 6       # an answer longer than this is the person's to judge
MAX_BLANKS = 4
WHY_WORDS = 70      # of the card's Extra, to the end of a sentence
_WHY = re.compile(r"extra|expla|why|reason|rationale|note|detail|context", re.I)


@dataclass
class Spoken:
    read: str = ""                                # the question
    full: str = ""                                # the card's sentence with the gap filled in
    said_back: str = ""                           # question and answer as one sentence, when they make one
    lean: list = field(default_factory=list)      # the words to lean on when the answer is read
    answers: list = field(default_factory=list)   # one for each blank
    why: str = ""                                 # what else its back says: the Extra
    names: dict = field(default_factory=dict)     # this card's shorthand, in full: said so, never shown so
    judged: bool = False                          # short enough for Pip to check
    picture: bool = False                         # there is something to look at


def plain(text):
    """Field HTML as text to say."""
    t = re.sub(r"(?is)<(style|script)\b.*?</\1>", " ", str(text))
    t = re.sub(r"\[sound:[^\]]*\]|\[anki:[^\]]*\]", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</?(div|p|li|ul|ol|tr|table|h\d)\b[^>]*>", "\n", t)
    # "10<sup>3</sup>" isn't 103. A charge ("Na<sup>+</sup>") stays as it is.
    t = re.sub(r"(?<=\b10)<sup>\s*(-?\d+)\s*</sup>", r" to the \1", t)
    t = re.sub(r"(?i)(?<=[\da-z])<sup>\s*(-?\d+)\s*</sup>", lambda m: {"2": " squared", "3": " cubed"}.get(m[1]) or f" to the {m[1]}", t)
    t = html.unescape(re.sub(r"<[^>]*>", "", t)).replace("\xa0", " ")
    t = formula.in_words(t)
    # A gap someone drew by hand, and what's typed for a sign that isn't on the keyboard.
    t = re.sub(r"_{2,}|\[\s*(?:\.{2,}|…|\?+)\s*\]", f" {BLANK} ", t)
    for find, put in _BY_KEYBOARD:
        t = re.sub(find, put, t)
    t = re.sub(r"(?<=[A-Z\d)]) [x×*] (?=[A-Z\d(])", " times ", t)
    t = re.sub(r"(?<![\w.])(100%?|1) [-–−] (?=[A-Za-z])", r"\1 minus ", t)
    for a, b in SYMBOLS:
        t = t.replace(a, b)
    t = re.sub(r"(?<=(?:al|ar|ic|an|id|or|us) )([navm])\.(?=[\s,;)]|$)", lambda m: {"n": "nerve", "a": "artery", "v": "vein", "m": "muscle"}[m[1]], t)
    lines = [re.sub(r"\s+", " ", ln).strip(" -–—*") for ln in t.split("\n")]
    out = ""
    for ln in filter(None, lines):
        out += ln if not out else (" " if out[-1] in ".!?:;," else ". ") + ln
    return re.sub(r"\s+([.,;:!?])", r"\1", out).strip()


def cloze(text, number):
    """(with this card's gaps as "blank", filled in, the answers) for {{c<number>::…}}. Nested gaps are followed."""
    out = [["", ""]]         # [question, answer] at each depth
    opened, answers = [], []
    pos = 0
    for m in re.finditer(r"\{\{c([\d,]+)::|\}\}", text):
        chunk = text[pos:m.start()]
        out[-1][0] += chunk
        out[-1][1] += chunk
        pos = m.end()
        if m.group(1):
            opened.append(str(number) in m.group(1).split(","))
            out.append(["", ""])
        elif opened:
            mine = opened.pop()
            q, a = out.pop()
            a, _, hint = a.partition("::")
            q = q.partition("::")[0]
            if mine:
                if not any(opened):
                    answers.append(f"\\({a}\\)" if formula.inside(text[:m.start()]) else a)
                hint = plain(hint)
                q = " " + BLANK + (f" ({hint})" if hint else "") + " "
            out[-1][0] += q
            out[-1][1] += a
        else:
            out[-1][0] += "}}"
            out[-1][1] += "}}"
    q, a = out[0][0] + text[pos:], out[0][1] + text[pos:]
    return q, a, answers


def shows(template):
    """The fields a template shows, in order, without its conditions and helpers."""
    out = []
    for m in re.finditer(r"\{\{([^}]+)\}\}", template or ""):
        t = m.group(1).strip()
        if t[:1] in "#/^!":
            continue
        name = t.split(":")[-1].strip()
        if name not in out and name not in ("FrontSide", "Tags", "Deck", "Subdeck", "Card", "Type", "CardFlag"):
            out.append(name)
    return out


def spoken(fields, qfmt, afmt, ord_, is_cloze, tags=""):
    """`fields`: name to HTML. The Spoken for one card."""
    s = _spoken(fields, qfmt, afmt, ord_, is_cloze)
    s.why = _why(fields, afmt, s)
    note = " ".join(plain(re.sub(r"\{\{c[\d,]+::|\}\}|::", " ", v)) for v in fields.values())
    s.names = short.names(s.read + " " + s.full + " " + s.said_back + " " + s.why, note + " " + re.sub(r"[:_#-]+", " ", tags))
    return s


def _why(fields, afmt, s):
    """The rest of the back, as the card has it: its Extra first, else the first other field with words in it."""
    rest = [(n, plain(re.sub(r"\{\{c[\d,]+::(.*?)(?:::.*?)?\}\}", r"\1", fields.get(n, "")))) for n in shows(afmt)]
    rest = [(n, t) for n, t in rest if len(t.split()) > 2 and "http" not in t and t not in (s.read, s.full, *s.answers) and "{{" not in fields.get(n, "")]
    text = next((t for n, t in rest if _WHY.search(n)), rest[0][1] if rest else "")
    if len(text.split()) <= WHY_WORDS:
        return text
    out = ""
    for part in re.split(r"(?<=[.!?;]) ", text):
        if out and len((out + part).split()) > WHY_WORDS:
            break
        out += part + " "
    return " ".join(out.split()[:WHY_WORDS + 30])


def _spoken(fields, qfmt, afmt, ord_, is_cloze):
    s = Spoken()
    if is_cloze:
        raw = ""
        for m in re.finditer(r"\{\{(?:[^}:]*:)*cloze:([^}]+)\}\}", qfmt or ""):
            t = fields.get(m.group(1).strip(), "")
            if re.search(r"\{\{c(?:\d+,)*%d(?:,\d+)*::" % (ord_ + 1), t):
                raw = t
                break
        s.picture = "<img" in raw.lower() or "image-occlusion:" in raw
        if not raw or "image-occlusion:" in raw:
            s.picture = True
            return s
        q, a, answers = cloze(raw, ord_ + 1)
    else:
        front = next((n for n in shows(qfmt) if plain(fields.get(n, "")) or "<img" in fields.get(n, "").lower()), None)
        back = next((n for n in shows(afmt) if n not in shows(qfmt) and plain(fields.get(n, ""))), None)
        q = fields.get(front, "") if front else ""
        a = fields.get(back, "") if back else ""
        answers = [a] if plain(a) else []
        s.picture = "<img" in q.lower()
    s.read, s.full = plain(q), plain(a)
    seen = []
    for x in map(plain, answers):
        if x and x.lower() not in [y.lower() for y in seen]:
            seen.append(x)
    s.answers = seen
    s.lean = list(seen)
    # A question with its answer as the gap under it: nobody needs to hear "blank" for that.
    alone = re.match(r"(.+\?)[\s.]*" + BLANK + r"[\s.]*$", s.read) if is_cloze else None
    if alone:
        s.read, s.full = alone[1], ". ".join(seen)
    if len(seen) == 1 and (alone or not is_cloze):
        made = one_sentence(s.read, seen[0])
        if made:
            s.said_back, s.lean = made[0], [made[1]]
    s.judged = bool(seen) and len(seen) <= MAX_BLANKS and all(len(x.split()) <= (12 if judge.formula(x) else MAX_WORDS) and re.search(r"\w", x) for x in seen)
    return s

"""A card, made ready to say. Pure: takes field text and template text, returns what Pip reads.

The card's own words, always. Two things change: the gap is said as "blank", and symbols a voice can't read are said in
full. Nothing is added, dropped or reordered.
"""
import html
import re
from dataclasses import dataclass, field

BLANK = "blank"
# Said in full, since a voice skips them or reads them by name.
SYMBOLS = (("↑↑", " markedly increased "), ("↓↓", " markedly decreased "), ("↑", " increased "), ("↓", " decreased "),
           ("⟶", " leads to "), ("→", " leads to "), ("->", " leads to "), ("≥", " at least "), ("≤", " at most "), ("±", " plus or minus "),
           ("≈", " about "), ("~", " about "), ("&", " and "), ("α", " alpha "), ("β", " beta "), ("γ", " gamma "),
           ("δ", " delta "), ("Δ", " delta "), ("κ", " kappa "), ("λ", " lambda "), ("μ", " mu "), ("µ", " mu "), ("°", " degrees "),
           ("•", ". "), ("…", ". "), ("×", " times "), ("=", " equals "), (" < ", " less than "), (" > ", " greater than "))
MAX_WORDS = 6       # an answer longer than this is the person's to judge
MAX_BLANKS = 4


@dataclass
class Spoken:
    read: str = ""                                # the question
    full: str = ""                                # the card's sentence with the gap filled in
    answers: list = field(default_factory=list)   # one for each blank
    judged: bool = False                          # short enough for Pip to check
    picture: bool = False                         # there is something to look at


def plain(text):
    """Field HTML as text to say."""
    t = re.sub(r"(?is)<(style|script)\b.*?</\1>", " ", str(text))
    t = re.sub(r"\[sound:[^\]]*\]|\[anki:[^\]]*\]", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</?(div|p|li|ul|ol|tr|table|h\d)\b[^>]*>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]*>", "", t)).replace("\xa0", " ")
    t = re.sub(r"\\[()\[\]]", " ", t)
    for a, b in SYMBOLS:
        t = t.replace(a, b)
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
                    answers.append(a)
                hint = plain(hint)
                q = " " + BLANK + (f" ({hint})" if hint else "") + " "
            out[-1][0] += q
            out[-1][1] += a
        else:
            out[-1][0] += "}}"
            out[-1][1] += "}}"
    q, a = out[0][0] + text[pos:], out[0][1] + text[pos:]
    return q, a, answers


def _names(template):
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


def spoken(fields, qfmt, afmt, ord_, is_cloze):
    """`fields`: name to HTML. The Spoken for one card."""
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
        front = next((n for n in _names(qfmt) if plain(fields.get(n, "")) or "<img" in fields.get(n, "").lower()), None)
        back = next((n for n in _names(afmt) if n not in _names(qfmt) and plain(fields.get(n, ""))), None)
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
    s.judged = bool(seen) and len(seen) <= MAX_BLANKS and all(len(x.split()) <= MAX_WORDS and re.search(r"\w", x) for x in seen)
    return s

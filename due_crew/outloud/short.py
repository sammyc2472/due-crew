"""What a card's shorthand stands for: "CN" is a cranial nerve, unless the card is about cyanide. Pure.

`said/short_for.txt` lists the ones nobody says as letters, each with the words that point to one meaning or another. The whole note
is read for them, tags too, since the back of a card or its tag often says what the front leaves out.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
_known = {}


def _load():
    with open(os.path.join(HERE, "said", "short_for.txt"), encoding="utf-8") as f:
        for line in f:
            if line[0] == "#" or "=" not in line:
                continue
            short, _, rest = line.partition("=")
            _known[short.strip()] = [(name.strip(), set(words.split())) for name, _, words in (m.partition(":") for m in rest.split("|"))]


def known():
    """{abbreviation: every meaning it can have}"""
    if not _known:
        _load()
    return {k: [name for name, _ in v if name != "-"] for k, v in _known.items()}


def names(text, note):
    """{abbreviation: in full} for each in `text`. `note`: everything on the note, as plain text, with its tags."""
    known()
    out, low = {}, note.lower()
    there = set(re.findall(r"[a-z][a-z0-9-]*", low))
    for short, ways in _known.items():
        if short not in text or not re.search(rf"(?<![\w-]){re.escape(short)}(?![\w-])", text):
            continue
        spelled = [name for name, _ in ways if name != "-" and name in low]
        # "Cranial nerve (CN) III": once is enough to hear it, so the letters can stay after it.
        best = spelled[0] if spelled else max(ways, key=lambda w: len(w[1] & there))[0]
        if best != "-" and not re.search(rf"{re.escape(best)}s?\s*\({re.escape(short)}\)", low, re.I):
            out[short] = best
    return out

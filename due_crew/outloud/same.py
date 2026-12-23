"""Other ways to say an answer: `said/same.txt`, one line a meaning. Pure."""
import os

try:
    from . import short
except ImportError:      # in the helper, where these files stand alone
    import short

HERE = os.path.dirname(os.path.abspath(__file__))
_by_first, _shorthand = {}, set()


def _load(words):
    for abbr, names in short.known().items():
        for name in names:
            a, b = tuple(words(abbr)), tuple(words(name))
            _shorthand.add(a)
            _by_first.setdefault(a[0], []).append((a, [b]))
            _by_first.setdefault(b[0], []).append((b, [a]))
    with open(os.path.join(HERE, "said", "same.txt"), encoding="utf-8") as f:
        for line in f:
            if line[0] == "#" or not line.strip():
                continue
            group = [tuple(words(p)) for p in line.split("=")]
            for p in group:
                _by_first.setdefault(p[0], []).append((p, [q for q in group if q != p]))


def one_name(ws, words):
    """`ws` with everything that has several names under one of them, so two sayings can be compared."""
    if not _by_first:
        _load(words)
    out, i = [], 0
    while i < len(ws):
        here = [(p, qs) for p, qs in _by_first.get(ws[i], ()) if tuple(ws[i:i + len(p)]) == p]
        if here:
            p, qs = max(here, key=lambda x: len(x[0]))
            out += min([p, *qs])
            i += len(p)
        else:
            out.append(ws[i])
            i += 1
    return out


def ways(form, words, most=16):
    """`form` (a list of words) with each part that has another name said that way. `words`: the judge's own reader."""
    if not _by_first:
        _load(words)
    # The longest name at each place: "iron deficiency anemia" is one thing, not an anemia.
    out, i = [], 0
    while i < len(form):
        here = [(p, qs) for p, qs in _by_first.get(form[i], ()) if tuple(form[i:i + len(p)]) == p]
        if here:
            p, _ = max(here, key=lambda x: len(x[0]))
            # A part of a longer name keeps to its name when it's short for something ("no", "all", "co").
            for q in (q for x, qs in here if x == p for q in qs):
                if len(form) > len(p) and p not in _shorthand and (len(q) == 1 and len(q[0]) < 4 or len("".join(p)) < 4):
                    continue
                out.append(form[:i] + list(q) + form[i + len(p):])
            i += len(p)
        else:
            i += 1
    return out[:most]

"""What Out loud keeps, on this computer only and never sent: `out_loud.json` beside wrap.json, this Anki profile's.

    learned   {card: {"yes": [ways they said it that count], "no": [...]}}
    mixed     what was said for what (mixups.py)
    words     {word: how it sounds}, from Teach Pip a word"""
import json
import os

from .. import app, store

SHAPES = {"learned": dict, "mixed": list, "words": dict}
TEST = {"learned": "learned.json", "mixed": "mixups.json", "words": "said.json"}      # the test add-on's files (due_crew_out_loud)
_STORE = {"path": None, "data": None, "disk": None}


def _data():
    path = os.path.join(app._profile_files(), "out_loud.json")
    d = store.load(_STORE, path, empty=lambda: {} if store.held(path) else _from_test())
    for name, shape in SHAPES.items():
        if not isinstance(d.get(name), shape):
            d[name] = shape()
    return d


def _from_test():
    """Once: what the test add-on had learned, when it's on this computer."""
    out = {}
    folder = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "due_crew_out_loud", "user_files")
    for name, file in TEST.items():
        try:
            with open(os.path.join(folder, file), encoding="utf-8") as f:
                got = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(got, SHAPES[name]):
            out[name] = got
    return out


def get(name):
    return _data()[name]


def put(name, what):
    _data()[name] = what
    store.save(_STORE)

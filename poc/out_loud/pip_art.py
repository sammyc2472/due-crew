"""Pip, as the person has it: their color and what it's wearing, when Due Crew is here too. Otherwise Pip as it comes."""
import importlib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
POSES = {"ask": "ready", "listen": "peek", "talk": "hello", "cheer": "cheer"}
DUE_CREW = ("2035408484", "due_crew")       # its folder from AnkiWeb, and from a file


def art(name, night=False):
    """The drawing for "ask", "listen", "talk" or "cheer"."""
    return _theirs(name, night) or _ours(name)


def _ours(name):
    with open(os.path.join(HERE, "pip", name + ".svg"), encoding="utf-8") as f:
        return f.read()


def _theirs(name, night):
    """Read from Due Crew as it runs, never changed. Anything unexpected there: None."""
    here = next((n for n in DUE_CREW if n in sys.modules), None)
    if not here:
        return None
    try:
        app, board, closet, sev = (importlib.import_module(f"{here}.{part}") for part in ("app", "board", "closet", "sev"))
        conf = app.cfg()
        look = board.my_look(conf)
        # Headphones for the job, unless something is on its head already.
        if not closet.costume(look) and not any(closet.places(k) & closet.places("headphones") for k in look):
            look = closet.wear(look, "headphones")
        drawn = sev.still(POSES[name], accent=board.accent_pair(conf.get("accent"))[bool(night)], look=look)
        return re.sub(r'width="80" height="80" viewBox="[^"]*"', 'viewBox="8 0 64 76"', drawn, count=1)
    except Exception as e:   # noqa: BLE001 - another version of Due Crew: the plain Pip does
        print("out loud: your Pip:", type(e).__name__, e)
        return None

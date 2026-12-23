"""Out loud: verbal reviews on Anki's own review screen. A test add-on beside Due Crew, meant to move into it.

Pip reads the card, the person answers out loud, and it is graded there and then. The voice and the listening are a helper
program on this computer (`worker.py`); nothing said and nothing on a card leaves it.
"""
import os

if not os.environ.get("OUT_LOUD_PURE"):       # the tests read the pure modules without Anki
    from . import menu

    menu.set_up()

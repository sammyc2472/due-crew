"""3.11.3, Hold for a card's actions: what the window lists. Pure.

Anki's card actions live in the More menu and behind shortcuts few people know. While reviewing, holding
Ctrl (Command on a Mac) for a moment shows them, each with a plain name and the key Anki already uses
for it, so the window teaches the key instead of replacing it. Pressing a tile does the action; letting
go closes the window. Nothing here is Due Crew's own but the last two.

Written to stand alone (`hold_keys.py`, `hold_flow.py`, `ui/hold_pane.py`): it reads nothing of a crew,
so it can be lifted into an add-on of its own."""

from .words import later as _later

# (id, what it's called, Anki's own key for it or "", where the action lives: "mw.<name>", "reviewer.<name>",
# "flag:<n>" or "dc.<name>")
ACTIONS = (
    ("edit", _later("Edit"), "E", "mw.onEditCurrent"),
    ("undo", _later("Undo"), "Ctrl+Z", "mw.undo"),
    ("replay", _later("Replay audio"), "R", "reviewer.replayAudio"),
    ("info", _later("Card info"), "I", "reviewer.on_card_info"),
    ("bury", _later("Bury card"), "-", "reviewer.bury_current_card"),
    ("suspend", _later("Suspend card"), "@", "reviewer.suspend_current_card"),
    ("flag", _later("Flag"), "Ctrl+1", "flag:1"),
    ("mark", _later("Mark note"), "*", "reviewer.toggle_mark_on_current_note"),
    ("due", _later("Set due date"), "Ctrl+Shift+D", "reviewer.on_set_due"),
    ("options", _later("Deck options"), "O", "reviewer.onOptions"),
    ("fifteen", _later("Start a Fifteen"), "", "dc.fifteen"),
    ("ask", _later("Ask your crew"), "", "dc.ask"),
    ("tip", _later("Add a tip"), "", "dc.tip"),
)

HOLD_MS = 450  # how long the key is held before the window shows: longer than any shortcut's press


def key_words(key, mac=False):
    """A key as it's printed on the keyboard in front of me: Ctrl is the Command sign on a Mac."""
    if not key:
        return ""
    parts = str(key).split("+")
    if mac:
        parts = [{"Ctrl": "⌘", "Shift": "⇧", "Alt": "⌥"}.get(p, p) for p in parts]
        return "".join(parts)
    return "+".join(parts)


FIFTEEN_ON = _later("Your fifteen")  # the Fifteen's tile while one is running: its card (the break, stopping it)


def tiles(mac=False, crew=True, fifteen="start"):
    """The window's tiles: [{id, name (a phrase for words.t), key, run}]. crew False: signed out, there's no
    one to ask. fifteen: "start" (none running), "on" (one is: the tile opens its card), or None (Fifteens
    are switched off: no tile)."""
    out = []
    for aid, name, key, run in ACTIONS:
        if aid == "ask" and not crew:
            continue
        if aid == "fifteen":
            if not fifteen:
                continue
            name = FIFTEEN_ON if fifteen == "on" else name
        out.append({"id": aid, "name": name, "key": key_words(key, mac), "run": run})
    return out

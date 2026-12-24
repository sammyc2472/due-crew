"""The log of a session, off till the person turns it on: for each card, what it says, what Pip said, a recording of what the
person said, what Pip heard in it, what Pip made of that, and what happened. For working out where Pip gets it wrong.

It stays on this computer, in `out_loud_log` beside out_loud.json, one folder a session. The one way out is the person's own: Save
the log makes a zip of it, to send to whoever they like. Due Crew sends none of it.

`log.jsonl`, one thing a line: {"t": seconds since the session began, "event": what, ...}. The recordings are `<n>.ogg`, written by the
helper (worker.py) once it has answered, so nothing waits for them."""
import json
import os
import re
import shutil
import time
import zipfile

NAME = "out_loud_log"
KEEP = 30           # sessions; older ones go
LONGEST = 2500      # of a field


class Log:
    def __init__(self, root, **about):
        """`root`: this profile's files."""
        folder = os.path.join(root, NAME)
        for old in sessions(root)[:-KEEP + 1]:
            shutil.rmtree(os.path.join(folder, old), ignore_errors=True)
        at = time.strftime("%Y-%m-%d_%H%M%S")
        self.folder, self.began = os.path.join(folder, at), time.monotonic()
        os.makedirs(self.folder, exist_ok=True)
        self.add("start", at=at, **about)

    def add(self, event, /, **what):
        line = {"t": round(time.monotonic() - self.began, 2), "event": event, **{k: v for k, v in what.items() if v not in (None, "", [], {})}}
        try:
            with open(os.path.join(self.folder, "log.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
        except (OSError, ValueError) as e:       # a full disk never stops a card
            print("out loud: log:", type(e).__name__)

    def clip(self, n):
        """Where the helper puts the recording of listen `n`."""
        return os.path.join(self.folder, f"{n}.ogg")

    def card(self, card, s, fields, front, back):
        """The card as it's written, since that is where a wrong reading starts, and as Pip took it."""
        shown = {n: re.sub(r'(?i)(src=")data:[^"]*', r"\1data:", v)[:LONGEST] for n, v in fields.items() if n in front + back and v.strip()}
        self.add("card", id=card.id, ord=card.ord, fields=shown, front=front, back=back, read=s.read, full=s.full, back_as_said=s.said_back, answers=s.answers,
                 judged=s.judged, picture=s.picture, names=s.names)


def sessions(root):
    try:
        return sorted(n for n in os.listdir(os.path.join(root, NAME)) if os.path.isdir(os.path.join(root, NAME, n)))
    except OSError:
        return []


def save(root, folder):
    """Every session in one zip in `folder`: its path. Off the main thread."""
    path = os.path.join(folder, time.strftime("Out loud log %Y-%m-%d %H.%M.zip"))
    top = os.path.join(root, NAME)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for at, _dirs, names in os.walk(top):
            for n in names:
                z.write(os.path.join(at, n), os.path.relpath(os.path.join(at, n), top))
    return path


def forget(root):
    shutil.rmtree(os.path.join(root, NAME), ignore_errors=True)

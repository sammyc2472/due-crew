"""3.9.12, one way to keep a file (the foundations round: ten modules each
wrote their own JSON file, each a little differently). Standard library
only, no Anki: anything may import it.

A file is written whole to `<path>.tmp`, then swapped in: a crash mid-write
leaves the old file, never half of one (half a file loads as nothing, and
took wrap.json's all-time totals with it once). A write that fails takes
its .tmp with it and says so (False): the caller decides what that means.

`load`/`save` are for a file kept in memory between reads: the caller owns
a cache ({"path", "data", "disk"}); a new path (another profile) reads
again, and a save writes only when the text differs from what's on disk.

What a person can't get back (their scrapbook, tips, totals, plans) is read
by `read_mine`, which `load` uses. A file that won't read is never taken for
an empty one: until this, it was, and the next save wrote over it.
- Can't be opened just now (another program holds it): asked again for a
  moment, then `held`. Nothing is written over it, and each read asks again.
- Opens, but isn't what we wrote: moved aside as `<file>.bad` (bad2, ...),
  and a new one starts.
"""

import json
import os
import time

TRIES = 4          # a file another program holds: asked this often, the first time
TRY_EVERY = 0.03   # seconds between
_HELD = set()      # paths that are there and couldn't be read: write_text leaves them be


def held(path):
    """Whether this file is there but couldn't be read: its cache should ask again, and nothing is saved over it."""
    return str(path) in _HELD


def let_go(path):
    """Write over it after all (a new sign-in replaces a session that couldn't be read)."""
    _HELD.discard(str(path))


def set_aside(path):
    """A file that isn't what we wrote, moved to <path>.bad (never over an older one). Its new path, or None when
    it couldn't be moved: then it's held, so it isn't written over either."""
    path = str(path)
    bad, n = path + ".bad", 2
    while os.path.lexists(bad):
        bad, n = f"{path}.bad{n}", n + 1
    try:
        os.replace(path, bad)
    except OSError:
        _HELD.add(path)
        return None
    _HELD.discard(path)
    return bad


def _count(what, path):
    """For the field's sheet: file:<what>:<its name>, never where it is."""
    try:
        from . import errs
        errs.count(f"file:{what}:{os.path.basename(str(path)).split('.')[0]}")
    except ImportError:
        pass


def read_mine(path, ok=None, aside=set_aside):
    """(what the file holds, its text) for a file a person can't get back; (None, None) when there's none to use:
    it isn't there, it's `held`, or it was damaged (or ok(data) is false) and is aside now."""
    path = str(path)
    tries = 1 if path in _HELD else TRIES
    for n in range(tries):
        try:
            with open(path, "rb") as f:
                raw = f.read()
            break
        except FileNotFoundError:
            _HELD.discard(path)
            return None, None
        except OSError:
            if n + 1 < tries:
                time.sleep(TRY_EVERY)
    else:
        if path not in _HELD:
            _HELD.add(path)
            _count("held", path)
        return None, None
    try:
        text = raw.decode("utf-8")
        got = json.loads(text)
        good = isinstance(got, dict) and (ok is None or bool(ok(got)))
    except ValueError:
        good = False
    if not good:
        _count("bad", path)
        aside(path)
        return None, None
    _HELD.discard(path)
    return got, text


def write_text(path, text, private=False):
    """Text to a file, whole then swapped in. private: mine alone from the
    first byte (0600: a session token's file). True when it's there. A
    file that's `held` is left as it is (False)."""
    if held(path):
        return False
    tmp = str(path) + ".tmp"
    try:
        if private:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            f = os.fdopen(fd, "w", encoding="utf-8")
        else:
            f = open(tmp, "w", encoding="utf-8")
        with f:
            f.write(text)
        if private:
            os.chmod(tmp, 0o600)  # an older .tmp kept its own mode
        os.replace(tmp, path)
        return True
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def copy_in(src, path):
    """3.11.4: a file a person picked (a background photo), copied whole then swapped in. True when it's there."""
    import shutil
    tmp = str(path) + ".tmp"
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, path)
        return True
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False


def write_json(path, data, private=False, **dumps):
    """`data` as JSON, whole then swapped in. True when it's there."""
    return write_text(path, json.dumps(data, **dumps), private=private)


def read_json(path, default=None):
    """(what the file holds, its text). A file that's missing, unreadable or
    not a JSON object gives (default, None): a dict is the only shape kept."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        got = json.loads(text)
    except (OSError, ValueError):
        return default, None
    return (got, text) if isinstance(got, dict) else (default, None)


def load(cache, path, ok=None, empty=dict):
    """The file's data, kept in `cache` till the path changes. ok(data):
    whether what was read is the right shape (else empty()). The dict
    returned is the cache's own: change it, then save()."""
    path = str(path)
    if cache.get("path") != path or cache.get("data") is None or held(path):
        got, text = read_mine(path, ok)
        if got is not None or cache.get("path") != path or cache.get("data") is None:  # held still: what I have here stays
            cache.update(path=path, data=empty() if got is None else got, disk=text)
    return cache["data"]


def save(cache):
    """Write the cache's data when it says something the file doesn't.
    True when the file holds it (written now, or already)."""
    if cache.get("path") is None or cache.get("data") is None:
        return False
    text = json.dumps(cache["data"])
    if cache.get("disk") == text:
        return True
    if write_text(cache["path"], text):
        cache["disk"] = text
        return True
    return False

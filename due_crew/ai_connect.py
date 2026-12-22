"""3.11.6, connecting an AI app in one press: which AI apps this computer has, and Due Crew's own entry put into (and
taken out of) the settings file of the ones that read one.

Two apps read a file: Gemini's command line app (~/.gemini/settings.json, JSON: mcpServers.<name>.httpUrl and
headers) and Codex, which ChatGPT's desktop app shares (~/.codex/config.toml: [mcp_servers.<name>] url and
http_headers). Claude takes a bundle it installs itself and ChatGPT's chat a form: neither is written here.

The file is another app's. So: only ever our own entry (by name) is added, replaced or removed, the rest of the
file is kept as it was, byte for byte in TOML and key for key in JSON; a file that doesn't read as its format is
refused, never rewritten; the file as it was before our first entry is kept beside it (`.before-due-crew`); the
write is whole, to a .tmp swapped in. The entry holds the key: nothing here prints or returns it.

The text functions are pure. Standard library only; nothing here imports Anki."""
import json
import os
import re

BACKUP = ".before-due-crew"
FILES = {"gemini": (".gemini", "settings.json"), "codex": (".codex", "config.toml")}


class Refused(Exception):
    """Why a settings file wasn't touched, in words a person reads."""


def path_of(kind, home=None):
    folder, name = FILES[kind]
    return os.path.join(home or os.path.expanduser("~"), folder, name)


def found(home=None, platform=None, env=None):
    """{app: True} for the AI apps this computer seems to have, by the folders they keep. A guess that only
    orders the rows: an app it misses can still be connected."""
    import sys
    home = home or os.path.expanduser("~")
    platform = platform or sys.platform
    env = os.environ if env is None else env
    have = lambda *parts: os.path.exists(os.path.join(*parts))  # noqa: E731
    out = {"gemini": have(home, ".gemini"), "codex": have(home, ".codex")}
    if platform == "darwin":
        out["claude"] = have("/Applications/Claude.app") or have(home, "Library", "Application Support", "Claude")
        out["chatgpt"] = have("/Applications/ChatGPT.app") or have(home, "Library", "Application Support", "com.openai.chat")
    elif platform.startswith("win"):
        roaming, local = env.get("APPDATA") or "", env.get("LOCALAPPDATA") or ""
        out["claude"] = bool(roaming) and have(roaming, "Claude")
        out["chatgpt"] = bool(local) and have(local, "Programs", "ChatGPT")
    else:
        out["claude"] = have(home, ".config", "Claude")
        out["chatgpt"] = False
    return {k: bool(v) for k, v in out.items()}


# ---- Gemini: JSON ----

def _gemini_doc(text):
    if not str(text or "").strip():
        return {}
    try:
        doc = json.loads(text)
    except ValueError:
        raise Refused("Gemini’s settings file doesn’t read as JSON, so Due Crew left it alone.") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("mcpServers", {}), dict):
        raise Refused("Gemini’s settings file isn’t laid out as expected, so Due Crew left it alone.")
    return doc


def gemini_has(text, name):
    try:
        return name in (_gemini_doc(text).get("mcpServers") or {})
    except Refused:
        return False


def gemini_add(text, name, url, auth):
    doc = _gemini_doc(text)
    doc.setdefault("mcpServers", {})[name] = {"httpUrl": url, "headers": {"Authorization": auth}}
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def gemini_remove(text, name):
    doc = _gemini_doc(text)
    servers = doc.get("mcpServers") or {}
    if name not in servers:
        return text
    del servers[name]
    if not servers:
        del doc["mcpServers"]
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


# ---- Codex: TOML, edited as text so every other line stays as written ----

_HEAD = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(#.*)?$")


def _codex_split(text, name):
    """(lines before our table, our table's lines, lines after): ours is [mcp_servers.<name>] and any table under it."""
    want = f"mcp_servers.{name}"
    lines = str(text or "").splitlines(keepends=True)
    start = end = None
    for i, ln in enumerate(lines):
        m = _HEAD.match(ln)
        if not m:
            continue
        key = m.group(1).replace('"', "").replace("'", "").replace(" ", "")
        mine = key == want or key.startswith(want + ".")
        if mine and start is None:
            start = i
        elif not mine and start is not None and end is None:
            end = i
    if start is None:
        return lines, [], []
    return lines[:start], lines[start:end], lines[end:] if end is not None else []


def _codex_check(text):
    try:
        import tomllib
    except ImportError:  # an older Python: the edit is by line and stands without the check
        return
    try:
        tomllib.loads(text)
    except Exception:
        raise Refused("Codex’s settings file doesn’t read as TOML, so Due Crew left it alone.") from None


def codex_has(text, name):
    return bool(_codex_split(text, name)[1])


def _q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def codex_add(text, name, url, auth):
    _codex_check(str(text or ""))
    before, _mine, after = _codex_split(text, name)
    body = "".join(before + after)
    if body and not body.endswith("\n"):
        body += "\n"
    out = (body + ("\n" if body.strip() and not body.endswith("\n\n") else "")
           + f"[mcp_servers.{name}]\nurl = {_q(url)}\nhttp_headers = {{ Authorization = {_q(auth)} }}\n")
    _codex_check(out)
    return out


def codex_remove(text, name):
    before, mine, after = _codex_split(text, name)
    if not mine:
        return text
    out = "".join(before).rstrip("\n") + ("\n" if "".join(before).strip() else "") + ("\n" if before and after else "") + "".join(after)
    _codex_check(out)
    return out


_ADD = {"gemini": gemini_add, "codex": codex_add}
_REMOVE = {"gemini": gemini_remove, "codex": codex_remove}
_HAS = {"gemini": gemini_has, "codex": codex_has}


# ---- the file ----

def _read(path):
    try:
        with open(path, encoding="utf-8", newline="") as f:  # its line ends as they are
            return f.read()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError):
        raise Refused("Due Crew couldn’t read that app’s settings file.") from None


def _write(path, text):
    path = os.path.realpath(path)  # a settings file kept elsewhere and linked here stays a link
    tmp = path + ".dc-tmp"
    try:
        mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o600  # it holds a key: mine alone when new
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise Refused("Due Crew couldn’t write that app’s settings file.") from None


def connected(kind, name, home=None):
    try:
        text = _read(path_of(kind, home))
    except Refused:
        return False
    return text is not None and _HAS[kind](text, name)


def connect(kind, name, url, auth, home=None):
    """Our entry in (or replaced, a new key). The app's folder must be there: Due Crew doesn't make one for an app
    that isn't installed. The file as it was before our first entry is kept beside it."""
    path = path_of(kind, home)
    if not os.path.isdir(os.path.dirname(path)):
        raise Refused("That app’s settings folder isn’t on this computer.")
    old = _read(path)
    new = _ADD[kind](old or "", name, url, auth)
    if old is not None and not _HAS[kind](old, name):
        _write(path + BACKUP, old)
    _write(path, new)
    return path


def disconnect(kind, name, home=None):
    """Our entry out; the rest as it was. True when there was one."""
    path = path_of(kind, home)
    old = _read(path)
    if old is None or not _HAS[kind](old, name):
        return False
    _write(path, _REMOVE[kind](old, name))
    return True

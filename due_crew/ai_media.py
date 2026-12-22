"""Pictures and sound an AI app hands over for a card (3.11.7): pure, no Anki.

An app names a file on this computer (or one this Anki's media already has, by its bare name). It is taken for
what is in it, never for its name: a picture or a sound of a kind a card can carry, no bigger than a card should
sync. `check` says what a file is when a change is proposed and keeps its hash, so the yes copies that same file
or nothing; `markup` is how a card names it. Nothing is copied here.
"""

import hashlib
import html
import os
import re

FILE_BYTES = 5000000   # one file
FILES_MAX = 20         # a change's files
WIDE = 1600            # a picture wider than this is made smaller at the yes
BOXES_MAX = 20         # an image occlusion's boxes
EXT = {"png": ("image", "png"), "jpeg": ("image", "jpg"), "gif": ("image", "gif"), "webp": ("image", "webp"),
       "mp3": ("audio", "mp3"), "wav": ("audio", "wav"), "ogg": ("audio", "ogg"), "m4a": ("audio", "m4a")}
KINDS_SAID = "PNG, JPEG, GIF or WebP for a picture; MP3, WAV, OGG or M4A for a sound"


class Refused(ValueError):
    """Why a file isn't taken, in words for the app that named it."""


def sniff(head, name=""):
    """What a file is by its first bytes: one of EXT's keys, or None."""
    b = bytes(head or b"")
    if b.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if b.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    if b[:4] == b"RIFF" and b[8:12] == b"WAVE":
        return "wav"
    if b[:4] == b"OggS":
        return "ogg"
    if b[:3] == b"ID3" or (len(b) > 1 and b[0] == 0xFF and b[1] & 0xE0 == 0xE0 and b[1] & 0x06 != 0):
        return "mp3"
    # an MPEG-4 file may be a film: only one named as sound is taken as sound
    if b[4:8] == b"ftyp" and str(name).lower().endswith((".m4a", ".m4b")):
        return "m4a"
    return None


def clean_name(path, ext):
    """The name a copy gets in Anki's media: the file's own, plain characters only, with the ending its content says."""
    stem = os.path.splitext(os.path.basename(str(path)))[0]
    stem = re.sub(r"[^\w.\- ]+", "_", stem, flags=re.UNICODE).strip(" ._")[:60] or "from-ai"
    return f"{stem}.{ext}"


def check(file, media_dir):
    """One file an app named, as {src, name, kind, bytes, sha, have}. src: its real path. have: it is this Anki's
    media already (named by its bare name), so nothing is copied. Raises Refused with why."""
    said = str(file or "").strip()
    if not said or "\x00" in said:
        raise Refused("file is a path on this computer, or the name of a file this Anki's media has.")
    if said.replace("\\", "/").startswith("//"):
        # a share's path (\\\\server\\...): only looking at it signs this computer in to that server
        raise Refused("A card's picture or sound is a file on this computer, not on another. Save it here first, then name the file.")
    folder = os.path.realpath(media_dir) if media_dir else ""
    bare = os.path.basename(said) == said
    inside = os.path.realpath(os.path.join(folder, said)) if folder and bare else ""
    have = bool(inside and os.path.dirname(inside) == folder and os.path.isfile(inside))
    if said.startswith(("http:", "https:", "data:", "file:")):
        raise Refused("A card's picture or sound is a file on this computer, not an address. Save it to a file first, then name the file.")
    path = inside if have else os.path.realpath(os.path.expanduser(said))
    short = os.path.basename(said)[:80]
    if not have and not os.path.isabs(os.path.expanduser(said)):
        raise Refused(f"{short}: give the file's whole path (it isn't in this Anki's media by that name).")
    if not os.path.isfile(path):
        raise Refused(f"{short}: no file is there. Give the whole path of a file on this computer.")
    size = os.path.getsize(path)
    if size > FILE_BYTES:
        raise Refused(f"{short} is {size / 1e6:.1f} MB: a card's file is {FILE_BYTES // 1000000} MB at most. Make it smaller first.")
    if not size:
        raise Refused(f"{short} is empty.")
    with open(path, "rb") as f:
        data = f.read()
    what = sniff(data[:16], path)
    if not what:
        raise Refused(f"{short} isn't a picture or sound a card can carry ({KINDS_SAID}). It's taken for what's in it, not its name.")
    kind, ext = EXT[what]
    return {"src": path, "name": os.path.basename(path) if have else clean_name(path, ext), "kind": kind, "bytes": size,
            "sha": hashlib.sha256(data).hexdigest(), "have": have}


def same(m):
    """The file's bytes if it is still the one that was checked, else None."""
    try:
        with open(str(m.get("src") or ""), "rb") as f:
            data = f.read(FILE_BYTES + 1)
    except OSError:
        return None
    return data if hashlib.sha256(data).hexdigest() == m.get("sha") else None


def markup(name, kind):
    """How a field names a file of Anki's media."""
    if kind == "audio":
        return "[sound:" + str(name).replace("]", "") + "]"
    return '<img src="' + html.escape(str(name), quote=True) + '">'


def add_to(text, bits):
    """A field with pictures and sound put at its end."""
    text = str(text or "")
    return text + ("<br>" if text.strip() and bits else "") + "".join(bits)


def size_said(n):
    n = int(n or 0)
    return f"{n / 1e6:.1f} MB" if n >= 950000 else f"{max(1, round(n / 1000))} KB"


def box(b):
    """One occlusion box as fractions of the picture {left, top, width, height, label}, or None if it isn't one."""
    if not isinstance(b, dict):
        return None
    try:
        left, top, w, h = (float(b.get(k)) for k in ("left", "top", "width", "height"))
    except (TypeError, ValueError):
        return None
    if not (0 <= left < 1 and 0 <= top < 1 and 0.005 <= w <= 1 and 0.005 <= h <= 1 and left + w <= 1.001 and top + h <= 1.001):
        return None
    return {"left": round(left, 4), "top": round(top, 4), "width": round(min(w, 1 - left), 4), "height": round(min(h, 1 - top), 4),
            "label": " ".join(str(b.get("label") or "").split())[:80]}


def _num(x):
    s = f"{float(x):.4f}".rstrip("0").rstrip(".")
    return s[1:] if s.startswith("0.") else s


def occlusion(boxes):
    """Anki's own image occlusion field for these boxes: a card a box, the others hidden while one is asked."""
    return "".join("{{c%d::image-occlusion:rect:left=%s:top=%s:width=%s:height=%s:oi=1}}<br>"
                   % (i, _num(b["left"]), _num(b["top"]), _num(b["width"]), _num(b["height"])) for i, b in enumerate(boxes, 1))

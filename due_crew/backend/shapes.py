"""Shapes and the small pure helpers the add-on shares: what a day, a week,
a deck row or a squad row looks like on the way out and on the way back,
codes as people type them, notes and emoji. No network here (api.py has
that), and no Qt.
"""

import datetime
import hashlib
import json
import re
import unicodedata

from ..room_model import clean_room, is_fifteen, is_over

TIMEOUT = 10
LIVE_MINUTES = 60   # 2.10: "studying now" lasts this long unless stopped
TRICKY_MAX = 3      # 2.10: cards flagged "this one's getting me", newest kept
TRICKY_DAYS = 7     # ...for this long
GUID_MAX = 40
WEEK_WINDOW = 8     # the week doc: my last eight days (the week, and one before)
# 3.0.1: POST /reports: (the Worker's value, what the dialog says)
REPORT_REASONS = (("cheers", "Unwanted cheers or knocks"),
                  ("name", "A name or emoji that shouldn't be here"),
                  ("other", "Something else"))
REPORT_NOTE_MAX = 500


class AuthError(Exception):
    """A sign-in step the server refused. `code` is the server's word for
    it: bad_email, wrong_code, expired, locked, slow_down."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class TransportError(Exception):
    """Request failed (network, 5xx, 429, auth) — the data may still exist.
    `status` is the HTTP status when there was a response, else None.
    `landed` (3.9.9): no answer came in time, so the request may have reached
    the server all the same."""

    def __init__(self, message, status=None, landed=False):
        super().__init__(message)
        self.status = status
        self.landed = landed


def _exam_value(iso, today_label):
    """The exam date to publish: a valid ISO date not yet passed, else None."""
    try:
        d = datetime.date.fromisoformat(str(iso))
        t = datetime.date.fromisoformat(str(today_label))
    except (TypeError, ValueError):
        return None
    return str(iso) if d >= t else None


NOTE_MAX = 80
TIP_MAX = 400  # 3.11.3: a tip on a card: a paragraph, one run of words (validate.ts TIP_MAX)


def printable(ch):
    """ch.isprintable(), or an emoji newer than this Python's Unicode: Anki
    builds on Python 3.9 (Unicode 13) take 🫡 or 🫠 for unassigned, and
    isprintable() turned them away, so the emoji drawer offered faces that
    couldn't be sent and a note lost them (3.9.7; the 3.9.6 release run on a
    Mac). A code point unassigned here in the emoji planes (U+1F000-1FAFF)
    is one a newer Unicode gave an emoji, so it's kept."""
    return ch.isprintable() or (0x1F000 <= ord(ch) <= 0x1FAFF and unicodedata.category(ch) == "Cn")


def clean_note(text, limit=NOTE_MAX):
    """One printable line, at most `limit` chars; '' for anything else.
    Used for cheer notes and statuses in both directions."""
    if not isinstance(text, str):
        return ""
    one_line = " ".join(text.split())
    return "".join(ch for ch in one_line if printable(ch))[:limit]


EMOJI_MAX = 16  # UTF-16 units: one emoji, with its modifiers and joiners


def clean_emoji(text):
    """One emoji (a single grapheme, joiners and modifiers included) or ''.
    Letters, digits, and punctuation never pass — this is a face, not a
    second name field."""
    if not isinstance(text, str):
        return ""
    text = text.strip()
    if not text:
        return ""
    out = _first_grapheme(text)
    return out if out and emoji_fits(out) else ""


# 3.9.2: the emoji below U+2190 a picker gives: © ® ‼ ⁉ ™ ℹ (keycaps start with a digit,
# which the Worker refuses); board.py's oneEmoji and native_emoji.first_emoji take the same
EMOJI_LOW = (0xA9, 0xAE, 0x203C, 0x2049, 0x2122, 0x2139)


def _first_grapheme(text):
    """The first emoji cluster of `text` (joiners, variation selectors, skin
    tones, flag pairs), or '' when it doesn't start with one."""
    text = str(text or "").strip()
    if not text or (ord(text[0]) < 0x2190 and ord(text[0]) not in EMOJI_LOW) or not printable(text[0]):
        return ""
    if text[0].isalnum() and ord(text[0]) not in EMOJI_LOW:
        return ""  # 3.9.2's QoL pass: a letter or digit of any script (あ, 中, ①) isn't an emoji
    out = ""
    for i, ch in enumerate(text[:32]):
        code = ord(ch)
        # tag characters (U+E0020-E007F) finish England's, Scotland's and Wales's flags (3.9.2's QoL pass)
        joiner = (code in (0x200D, 0xFE0F) or 0x1F3FB <= code <= 0x1F3FF or 0x1F1E6 <= code <= 0x1F1FF
                  or 0xE0020 <= code <= 0xE007F)
        if i > 0 and not joiner and ord(text[i - 1]) != 0x200D:
            break
        out += ch
    return out


def clean_accent(name):
    """3.8.1: a crewmate's accent from GET /board, if it's one of the add-on's
    (board.ACCENTS), else '': their Pip in a study room wears it, and only a
    name from that table, as that table's colours, ever reaches a page."""
    from ..board import ACCENTS  # board is pure; asked here, the shapes load without it
    return name if isinstance(name, str) and name in ACCENTS else ""


EXAM_SET_TAGS, EXAM_SET_DECKS, EXAM_SET_TAG, EXAM_SET_DECK = 20, 10, 120, 80


def clean_exam_set(v):
    """3.11.5: what's on a crewmate's exam, as they chose to share it: topics (the deck's own tag names) and deck
    names, never a card or its text. {tags, decks}, or None. The Worker holds to the same limits (validate.ts)."""
    if not isinstance(v, dict):
        return None
    one = lambda xs, cap, n: [" ".join(str(x).split())[:n] for x in (xs if isinstance(xs, list) else []) if isinstance(x, str) and x.strip()][:cap]  # noqa: E731
    out = {"tags": one(v.get("tags"), EXAM_SET_TAGS, EXAM_SET_TAG), "decks": one(v.get("decks"), EXAM_SET_DECKS, EXAM_SET_DECK)}
    return out if out["tags"] or out["decks"] else None


def clean_look(v):
    """3.8.2: a crewmate's look from GET /board (what their Pip has on): only
    things the closet knows, as it would wear them (closet.clean); names,
    never markup, ever reach a page."""
    from ..closet import clean  # pure; asked here, the shapes load without it
    return clean(v)


def emoji_fits(emoji):
    """The server caps an emoji at 16 UTF-16 units (what the Worker's .length
    counts). Too long is refused whole: never truncated into a broken glyph,
    never sent to be rejected."""
    return len(emoji.encode("utf-16-le")) // 2 <= EMOJI_MAX


def emoji_too_long(text):
    """True when `text` starts with a real emoji that just doesn't fit."""
    g = _first_grapheme(text)
    return bool(g) and not emoji_fits(g)


# 3.9.1, doodle cheers: the pad, and a doodle's ceilings (validate.ts doodle)
DOODLE_W, DOODLE_H = 300, 170
DOODLE_POINTS = 2000
DOODLE_STROKES = 200
SIGN_MAX = 24  # UTF-16 units, as the Worker counts
# A stroke's pen: bit 0 thick; pen >> 1 its colour: 0 the sender's accent, 1
# black, 2 on these accents in this order. Stored doodles name them by place: only ever add at the end.
DOODLE_INKS = ("green", "blue", "purple", "teal", "amber", "rose")
DOODLE_PEN_MAX = 2 * (len(DOODLE_INKS) + 1) + 1  # 15, validate.ts DOODLE_PEN_MAX


def clean_doodle(v):
    """3.9.1: a cheer's doodle, both ways: {"k": "draw", "s": [[pen, x, y,
    ...], ...]} (pen 0-DOODLE_PEN_MAX: bit 0 thick, the rest its colour;
    whole points on the 300 x 170 pad) or {"k": "sign", "t": "..."}, the
    words their Pip holds up. Anything the Worker's validate.doodle would
    turn away is None: numbers and one line of text, never markup or a
    colour of its own."""
    if not isinstance(v, dict):
        return None
    if v.get("k") == "sign" and set(v) == {"k", "t"}:
        text, n = "", 0
        for ch in clean_note(v["t"], 96):
            n += len(ch.encode("utf-16-le")) // 2
            if n > SIGN_MAX:
                break
            text += ch
        return {"k": "sign", "t": text} if text.strip() else None
    s = v.get("s")
    if v.get("k") != "draw" or set(v) != {"k", "s"} or not isinstance(s, list) or not 0 < len(s) <= DOODLE_STROKES:
        return None
    out, points = [], 0

    def whole(x, hi):
        return isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= hi

    for st in s:
        if (not isinstance(st, list) or len(st) < 3 or len(st) % 2 != 1 or not whole(st[0], DOODLE_PEN_MAX)
                or not all(whole(x, DOODLE_W) for x in st[1::2]) or not all(whole(y, DOODLE_H) for y in st[2::2])):
            return None
        points += (len(st) - 1) // 2
        out.append(list(st))
    return {"k": "draw", "s": out} if points <= DOODLE_POINTS else None


def away_range(cfg):
    """(from, to) dates of a configured away spell, or None."""
    try:
        a = datetime.date.fromisoformat(str(cfg.get("away_from") or ""))
        b = datetime.date.fromisoformat(str(cfg.get("away_to") or ""))
    except ValueError:
        return None
    return (a, b) if a <= b else (b, a)


def away_on(label, cfg):
    """The spell's last day (ISO) when `label` falls inside it, else None."""
    rng = away_range(cfg)
    if not rng:
        return None
    try:
        d = datetime.date.fromisoformat(str(label))
    except ValueError:
        return None
    return rng[1].isoformat() if rng[0] <= d <= rng[1] else None


def _as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _as_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _clean_day(doc):
    """Coerce one day of a week doc to trusted types; None stays None."""
    if doc is None:
        return None
    out = {}
    for key, conv in (("reviews", _as_int), ("studyTimeMs", _as_int),
                      ("accuracy", _as_float), ("streak", _as_int), ("newCards", _as_int)):
        if key in doc:
            v = conv(doc[key])
            if v is not None:
                out[key] = v
    if isinstance(doc.get("studied"), bool):
        out["studied"] = doc["studied"]
    status = clean_note(doc.get("status"))
    if status:
        out["status"] = status
    if doc.get("away") is True:
        out["away"] = True
        try:
            out["awayTo"] = datetime.date.fromisoformat(str(doc.get("awayTo"))).isoformat()
        except ValueError:
            pass
    return out


def _week_days(doc, labels):
    """A week doc -> {label: day} for `labels`, the form everything
    downstream reads. The away spell rides the doc as a range; each day
    inside it is flagged here."""
    days = doc.get("days") if isinstance(doc.get("days"), dict) else {}
    lo, hi = str(doc.get("awayFrom") or ""), str(doc.get("awayTo") or "")
    out = {}
    for lb in labels:
        d = days.get(lb)
        d = dict(d) if isinstance(d, dict) else None
        if lo and hi and lo <= lb <= hi:
            d = dict(d or {}, away=True, awayTo=hi)
        out[lb] = d
    return out


# the number fields and the Privacy switch each one answers to
METRICS = (("reviews", "share_reviews"), ("studyTimeMs", "share_time"),
           ("accuracy", "share_retention"), ("streak", "share_streak"),
           # 2.13: of the reviews, cards answered for the first time; it goes
           # out under the Reviews switch, never on its own
           ("newCards", "share_reviews"))


def shared_numbers(values, cfg):
    """The numbers the Privacy switches let out of `values` (keyed by the
    fields in METRICS). One gate for my week and my squad rows. Just show
    up (2.8) lets none out; the switches keep their settings under it."""
    if cfg.get("show_up"):
        return {}
    return {field: values[field] for field, key in METRICS
            if cfg.get(key, True) and values.get(field) is not None}


def day_doc(values, cfg, status=None):
    """One day of my week as it goes out: `studied` (the numbers-free floor
    the Days view stands on), the numbers my switches let out, and the
    status bubble when it's today's."""
    doc = {"studied": bool(values.get("reviews"))}
    doc.update(shared_numbers(values, cfg))
    status = clean_note(status)
    if status:
        doc["status"] = status
    return doc


ASKS_MAX = 12       # 3.11.0: how many stay open once the server says an ask may name who it's for (validate.ts)


def clean_tricky(value, today_label=None, most=None):
    """Flagged cards (2.10), coerced: [{guid, deck, at}] and, for my own
    flags kept locally, `text`. At most TRICKY_MAX, none older than
    TRICKY_DAYS when a day is given. Since 3.0 a flag leaves this computer
    without its text; crewmates read the text from their own copy of the
    note."""
    out = []
    if not isinstance(value, list):
        return out
    oldest = ""
    if today_label:
        try:
            oldest = (datetime.date.fromisoformat(today_label)
                      - datetime.timedelta(days=TRICKY_DAYS)).isoformat()
        except ValueError:
            oldest = ""
    for t in value:
        if not isinstance(t, dict):
            continue
        guid = str(t.get("guid") or "")[:GUID_MAX]
        at = str(t.get("at") or "")[:10]
        if not guid or (oldest and at < oldest):
            continue
        flag = {"guid": guid, "deck": clean_note(t.get("deck"), 40), "at": at}
        text = clean_note(t.get("text"), 60)
        if text:
            flag["text"] = text
        q = clean_note(t.get("q"))
        if q:
            flag["q"] = q  # 3.2: an ask, one line to whoever has the card down
        to = str(t.get("to") or "")[:40]
        if to:
            flag["to"] = to  # 3.11.0: my ask to one person (kept here; sent only to a server that hands it to them alone)
        sq = str(t.get("sq") or "")[:40]
        if sq and not to:
            flag["sq"] = sq  # 3.11.3: my ask to one squad (sent only to a server that hands it to its members)
        if t.get("mine") is True:
            flag["mine"] = True  # 3.11.0: a crewmate's ask, sent to me
        out.append(flag)
    return out[-(most or max(TRICKY_MAX, ASKS_MAX)):]


def clean_recap(value, today_label=None):
    """3.2: a crewmate's last plan week done, {name, n, day}; None when
    unusable or older than a week."""
    if not isinstance(value, dict) or not _ISO.fullmatch(str(value.get("day") or "")):
        return None
    n = value.get("n")
    name = clean_note(value.get("name"), 60)
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 200 or not name:
        return None
    if today_label:
        try:
            if (datetime.date.fromisoformat(today_label) - datetime.date.fromisoformat(value["day"])).days > 6:
                return None
        except ValueError:
            return None
    return {"name": name, "n": n, "day": value["day"]}


def clean_notice(value):
    """3.2.1: the admin's notice, {id, text, link}; None if unusable. The
    link only when it's https."""
    if not isinstance(value, dict) or not isinstance(value.get("id"), int) or isinstance(value.get("id"), bool):
        return None
    text = clean_note(value.get("text"), 200)
    if not text:
        return None
    link = value.get("link")
    link = link if isinstance(link, str) and link.startswith("https://") and len(link) <= 300 and not any(c in link for c in "\"'<> ") else ""
    return {"id": value["id"], "text": text, "link": link}


def clean_cards(value):
    """3.2: what a sync says about the cards I'm stuck on: {guid: {knows:
    [uid], tips: [{from, text, at, helped}]}}. 3.9.0: and the cards due
    today (300 stuck and 1,000 due at most)."""
    out = {}
    if not isinstance(value, dict):
        return out
    for guid, v in list(value.items())[:1300]:
        if not isinstance(guid, str) or not guid or len(guid) > GUID_MAX or not isinstance(v, dict):
            continue
        knows = [str(u)[:128] for u in v.get("knows") or [] if isinstance(u, str) and u][:5]
        tips = []
        for t in v.get("tips") or []:
            if isinstance(t, dict) and isinstance(t.get("from"), str) and clean_note(t.get("text")):
                tips.append({"from": t["from"][:128], "text": clean_note(t.get("text")),
                             "helped": t.get("helped") is True})
        if knows or tips:
            out[guid] = {"knows": knows, "tips": tips[:3]}
    return out


def _live_room(value):
    room = clean_room(value)
    # 3.8.1: a fifteen is mine alone, never a room on a row (it's "studying now")
    return None if is_over(room) or is_fifteen(room) else room


def live_now(until, now_utc=None):
    """Whether a "studying now" time (ISO, UTC) is still ahead."""
    try:
        t = datetime.datetime.fromisoformat(str(until).replace("Z", "+00:00"))
    except ValueError:
        return False
    now_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    return t > now_utc


def _clean_decks(value):
    """Validate a friend's shared-decks payload down to a known shape."""
    if not isinstance(value, list):
        return []
    out = []
    for d in value:
        if not isinstance(d, dict):
            continue
        sig = d.get("sig")
        total = _as_int(d.get("total"))
        if not isinstance(sig, list) or not total:
            continue
        seen = min(max(_as_int(d.get("seen")) or 0, 0), total)
        entry = {
            "name": str(d.get("name", "?")),
            "sig": [str(s) for s in sig if isinstance(s, str)],
            "total": total,
            "seen": seen,
            "mature": min(max(_as_int(d.get("mature")) or 0, 0), seen),
        }
        # v2.6 extras, each optional
        opened = _as_int(d.get("open"))
        if opened is not None:
            entry["open"] = min(max(opened, seen), total)
        today = _as_int(d.get("today"))
        day = str(d.get("day") or "")
        if today is not None and today >= 0 and len(day) == 10:
            entry["today"], entry["day"] = today, day
        ret = _as_float(d.get("ret"))
        if ret is not None and 0 <= ret <= 100:
            entry["ret"] = ret
        out.append(entry)
    return out


SQUAD_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I
SQUAD_CODE_LEN = 8
SQUAD_NAME_MAX = 24


def normalize_code(code):
    """What a person typed -> the code: uppercase, alphabet only."""
    return "".join(ch for ch in str(code or "").upper() if ch in SQUAD_ALPHABET)


FRIEND_CODE_LEN = 6


def _code_after_word(text, length):
    """The last `length`-character code that follows the word "code" in a
    pasted invite, or ''. Last, because a squad may be named "code club"."""
    found = re.findall(r"CODE:?\s*([A-Z0-9]{%d})(?![A-Z0-9])" % length, str(text or "").upper())
    return found[-1] if found else ""


INVITE_LEN = 10


def _code_in_link(text, length):
    """3.5.0: the code in an invite's link (duecrew.com/i/CODE), or ''."""
    found = re.findall(r"/I/([A-Z0-9]{%d})(?![A-Z0-9])" % length, str(text or "").upper())
    return found[-1] if found else ""


def invite_code_from(text):
    """3.5.0: a one-time invite's code (10): from its link, or typed. ''
    when none."""
    code = _code_in_link(text, INVITE_LEN)
    if code:
        return code
    bare = re.sub(r"[^A-Z0-9]", "", str(text or "").upper())
    return bare if len(bare) == INVITE_LEN else ""


def friend_code_from(text):
    """A friend code from whatever was typed or pasted: the code itself, a
    whole invite, or its link."""
    code = _code_in_link(text, FRIEND_CODE_LEN) or _code_after_word(text, FRIEND_CODE_LEN)
    if code:
        return code
    bare = re.sub(r"[^A-Z0-9]", "", str(text or "").upper())
    return bare if len(bare) == FRIEND_CODE_LEN else ""


def squad_code_from(text):
    """A squad code from a typed code or a pasted squad invite, normalized.
    The caller checks the length."""
    return normalize_code(_code_after_word(text, SQUAD_CODE_LEN) or text)


def long_code_from(text):
    """3.5.0: a plan's or a squad's 8-character code from whatever was typed
    or pasted: the code, spaced as the site shows it ("N4AP ULM2"), or a
    whole invite (the code after the word "code"). '' when none."""
    up = str(text or "").upper()
    found = re.findall(r"CODE:?\s*([A-Z0-9]{4})[ -]?([A-Z0-9]{4})(?![A-Z0-9])", up)
    if found:
        return normalize_code("".join(found[-1]))
    bare = normalize_code(up)
    return bare if len(bare) == SQUAD_CODE_LEN else ""


def squad_id(code):
    """The squad's id derives from its invite code (the Worker computes the
    same): knowing the code is knowing the id, and there's no directory."""
    return hashlib.sha1(f"due-crew-squad:{normalize_code(code)}".encode()).hexdigest()[:24]


def clean_squad_name(name):
    one_line = " ".join(str(name or "").split())
    return "".join(ch for ch in one_line if printable(ch))[:SQUAD_NAME_MAX]


def _clean_member(row):
    """A squad member row from the server, coerced; None if unusable."""
    if not isinstance(row, dict) or not isinstance(row.get("uid"), str):
        return None
    day = str(row.get("day") or "")
    try:
        datetime.date.fromisoformat(day)
    except ValueError:
        day = ""
    acc = _as_float(row.get("accuracy"))
    week = _as_int(row.get("week"))
    return {"user_id": row["uid"],
            "name": str(row.get("name") or "?"),
            "emoji": clean_emoji(row.get("emoji")),
            "day": day,
            "reviews": _as_int(row.get("reviews")),
            "new_cards": _as_int(row.get("newCards")),
            "time_ms": _as_int(row.get("studyTimeMs")),
            "retention": acc if acc is not None and 0 <= acc <= 100 else None,
            "streak": _as_int(row.get("streak")),
            "week": week if week is not None and 0 <= week <= 7 else None,
            # 3.6: bingo: when they joined, and their week's facts (short ids, whole numbers)
            "joined": _iso_or_empty(row.get("joined")),
            "play": _clean_play(row.get("play"))}


def _iso_or_empty(v):
    try:
        return datetime.date.fromisoformat(str(v)).isoformat()
    except ValueError:
        return ""


def _clean_play(v):
    if not isinstance(v, dict):
        return None
    out = {k: x for k, x in list(v.items())[:24]
           if isinstance(k, str) and re.fullmatch(r"[a-z0-9]{1,8}", k)
           and isinstance(x, int) and not isinstance(x, bool) and 0 <= x < 2 ** 31}
    return out if "wk" in out else None


# ---- 3.1: plans ----

_UNIT_ID = re.compile(r"[a-z0-9]{1,12}")
_PLAN_ID = re.compile(r"[a-z0-9]{1,32}")
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


def _clean_unit(u):
    if not isinstance(u, dict) or not _UNIT_ID.fullmatch(str(u.get("id") or "")):
        return None
    if not _ISO.fullmatch(str(u.get("opens") or "")):
        return None
    out = {"id": u["id"], "name": clean_note(u.get("name"), 60) or "?", "opens": u["opens"],
           "tags": [t for t in u.get("tags") or [] if isinstance(t, str) and t][:50],
           "decks": [d for d in u.get("decks") or [] if isinstance(d, str) and d][:50],
           "cards": [[c[0], c[1]] for c in u.get("cards") or []
                     if isinstance(c, list) and len(c) == 2 and isinstance(c[0], str)
                     and isinstance(c[1], int) and not isinstance(c[1], bool)]}
    if _ISO.fullmatch(str(u.get("due") or "")):
        out["due"] = u["due"]
    if _ISO.fullmatch(str(u.get("check") or "")):
        out["check"] = u["check"]  # 3.2: a checkpoint's morning
    if u.get("even") is True and out.get("due", "") > out["opens"]:
        out["even"] = True  # 3.3: split evenly over its days
    search = [q for q in u.get("search") or [] if isinstance(q, str) and q.strip()][:10]
    if search:
        out["search"] = search  # 3.3, C3: Anki searches, run here
    cut = _cuts(u.get("cut"), search)
    if cut:
        out["cut"] = cut  # 3.8.1: a tag kept to one of the plan's own tags' cards
    ids = [g for g in u.get("ids") or [] if isinstance(g, str) and g][:50000]
    if ids:
        out["ids"] = ids  # 3.3, C5: the note ids behind its tags, from the author's Anki
    for k in ("nids", "cids"):  # E1: note or card ids pasted onto the date
        got = [x for x in u.get(k) or [] if isinstance(x, int) and not isinstance(x, bool) and x > 0][:5000]
        if got:
            out[k] = got
    notes = [g for g in u.get("notes") or [] if isinstance(g, str) and g][:5000]
    if notes:
        out["notes"] = notes  # 3.6.5: notes by guid, every card of each
    idr = [[c[0], c[1]] for c in u.get("idr") or []
           if isinstance(c, list) and len(c) == 2 and isinstance(c[0], str)
           and isinstance(c[1], int) and not isinstance(c[1], bool)][:20000]
    if idr:
        out["idr"] = idr  # 3.6.5: the pasted ids' cards as guid + card number, from the author's Anki
    if isinstance(u.get("n"), int) and not isinstance(u.get("n"), bool) and u["n"] >= 0:
        out["n"] = u["n"]
    if isinstance(u.get("for"), str) and u["for"]:
        out["for"] = u["for"][:12]  # F1: the event it preps for
    todo = _todo_lines(u.get("todo"))  # Due: the author's lines to tick by hand
    if todo:
        out["todo"] = todo[:8]
    return out


def _cuts(cut, search):
    """3.8.1: a date's cuts, [{tag, in, q}]: a tag kept to the cards of the plan
    tag `in`; q is the same as an Anki search, one of the date's searches (an
    add-on before 3.8.1 opens it), which this one leaves to the cut."""
    out, seen = [], set()
    for c in cut if isinstance(cut, list) else []:
        if (isinstance(c, dict) and isinstance(c.get("tag"), str) and c["tag"] and _UNIT_ID.fullmatch(str(c.get("in") or ""))
                and c.get("q") in (search or []) and (c["tag"], c["in"]) not in seen):
            seen.add((c["tag"], c["in"]))
            out.append({"tag": c["tag"], "in": c["in"], "q": c["q"]})
    return out[:10]


def _todo_text(t):
    """A line's words kept as the server keeps them (plans.ts todoLine: 1 to
    140 long in JavaScript's count, no control characters), so its tick key
    is the same here as on duecrew.com (due.line_keys, dueLineKeys); drawn
    escaped. '' for anything else."""
    if not isinstance(t, str) or not t.strip() or len(t.encode("utf-16-le")) // 2 > 140 or re.search(r"[\x00-\x1f]", t):
        return ""
    return t


def _todo_lines(lines, every=False):
    """Due: lines to tick by hand, {k, t, url?}; with every (3.8.0, a plan's
    weekly ones) each keeps its weekdays `r` (Monday "0") or is dropped."""
    out = []
    for x in lines if isinstance(lines, list) else []:
        if isinstance(x, dict) and x.get("k") in ("watch", "read", "do") and _todo_text(x.get("t")):
            one = {"k": x["k"], "t": x["t"]}
            if isinstance(x.get("url"), str) and re.fullmatch(r"https://[^\s\"'<>]{1,500}", x["url"]):
                one["url"] = x["url"]
            if every:
                if not isinstance(x.get("r"), str) or not re.fullmatch(r"[0-6]{1,7}", x["r"]):
                    continue
                one["r"] = "".join(sorted(set(x["r"])))
            out.append(one)
    return out


def clean_sched(s):
    """3.2: my schedule for a plan, {days: [7 of 0-2], minutes, start?}; None if unusable."""
    if not isinstance(s, dict):
        return None
    days = s.get("days")
    if (not isinstance(days, list) or len(days) != 7
            or not all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 2 for x in days)
            or not any(days)):
        return None
    minutes = s.get("minutes")
    if not isinstance(minutes, int) or isinstance(minutes, bool) or not 10 <= minutes <= 600:
        return None
    out = {"days": list(days), "minutes": minutes}
    if _ISO.fullmatch(str(s.get("start") or "")):
        out["start"] = s["start"]
    return out


def _clean_plan_tag(t):
    """3.8.0: one of a plan's tags, {id, name, notes?, cards?, tags?, decks?, search?, n?}:
    names and note guids, never card text. None if it holds nothing."""
    if not isinstance(t, dict) or not _UNIT_ID.fullmatch(str(t.get("id") or "")):
        return None
    name = clean_note(t.get("name"), 40)
    if not name:
        return None
    out = {"id": t["id"], "name": name}
    for k, cap in (("tags", 50), ("decks", 50), ("search", 10)):
        got = [x for x in t.get(k) or [] if isinstance(x, str) and x.strip()][:cap]
        if got:
            out[k] = got
    notes = [g for g in t.get("notes") or [] if isinstance(g, str) and g][:5000]
    if notes:
        out["notes"] = notes
    cards = [[c[0], c[1]] for c in t.get("cards") or []  # 3.8.1: single cards, guid + card number
             if isinstance(c, list) and len(c) == 2 and isinstance(c[0], str) and c[0]
             and isinstance(c[1], int) and not isinstance(c[1], bool) and 0 <= c[1] <= 1000][:5000]
    if cards:
        out["cards"] = cards
    if isinstance(t.get("n"), int) and not isinstance(t.get("n"), bool) and t["n"] >= 0:
        out["n"] = t["n"]
    return out if any(k in out for k in ("tags", "decks", "search", "notes", "cards")) else None


def _plan_tag_refs(doc):
    """3.8.1: a date that uses the plan's own tags (a cut, or the tag itself)
    carries `ptv`, what those tags hold, so it reads as changed (and its new
    cards open, as any update's do) when they change; a cut carries its tag's
    name for the page. A cut whose tag is gone is left to its search."""
    from ..plans import tag_part  # here: plans reads this module as it loads
    by_id = {t["id"]: t for t in doc.get("tags") or []}
    root = doc.get("tagroot")
    base = f"duecrew::{root}::".lower() if root else None
    by_part = {f"{base}{tag_part(t['name']).lower()}": t for t in by_id.values()} if base else {}
    for u in doc.get("units") or []:
        cut = [c for c in u.get("cut") or [] if c["in"] in by_id]
        if u.get("cut"):
            if cut:
                u["cut"] = [dict(c, nm=by_id[c["in"]]["name"]) for c in cut]
            else:
                del u["cut"]
        used = {c["in"] for c in cut} | {by_part[t.lower()]["id"] for t in u.get("tags") or [] if t.lower() in by_part}
        if used:
            blob = json.dumps([[k, {x: by_id[k].get(x) for x in ("notes", "cards", "tags", "decks", "search")}]
                               for k in sorted(used)], sort_keys=True)
            u["ptv"] = hashlib.sha1(blob.encode()).hexdigest()[:10]


def _own_tags(doc):
    """3.8.0: {tagroot, tags}: a plan's own tags and the part of the tag they live under."""
    tags = [t for t in map(_clean_plan_tag, doc.get("tags") or []) if t][:100]
    root = doc.get("tagroot")
    if not (isinstance(root, str) and 0 < len(root) <= 60 and not re.search(r'[\s"*\\%:]', root)
            and not re.match(r"[_-]|.*[_-]$", root)):
        return {}
    return {"tagroot": root, **({"tags": tags} if tags else {})}


_DECK_URL = re.compile(r"https://[\x21\x23-\x26\x28-\x2e\x30-\x3b\x3d\x3f-\x7e][\x21\x23-\x26\x28-\x3b\x3d\x3f-\x7e]{0,291}")  # the Worker's rule (plans.ts DECK_URL)


def _clean_remarks(v):
    """3.8.1: the authors' notes on a tag or a card, [{id, tag | card, text}]:
    exactly one of tag (a deck tag's path, or a plan tag's DueCrew:: path)
    or card ([guid, card number from 0]); one line of 1 to 280. Drawn escaped."""
    out, seen = [], set()
    for r in v if isinstance(v, list) else []:
        if not isinstance(r, dict) or not _UNIT_ID.fullmatch(str(r.get("id") or "")) or r["id"] in seen:
            continue
        text = clean_note(r.get("text"), 280)
        tag, card = r.get("tag"), r.get("card")
        one = {"id": r["id"], "text": text}
        if isinstance(tag, str) and tag.strip() and len(tag) <= 200 and card is None:
            one["tag"] = tag
        elif (tag is None and isinstance(card, list) and len(card) == 2 and isinstance(card[0], str) and 0 < len(card[0]) <= 40
              and isinstance(card[1], int) and not isinstance(card[1], bool) and 0 <= card[1] <= 1000):
            one["card"] = [card[0], card[1]]
        else:
            continue
        if text:
            seen.add(r["id"])
            out.append(one)
    return out[:300]


def clean_plan_doc(doc):
    """{deck, units}: units sorted by when they open, as plans.py reads them."""
    doc = doc if isinstance(doc, dict) else {}
    units = [u for u in map(_clean_unit, doc.get("units") or []) if u][:200]
    units.sort(key=lambda u: u["opens"])
    out = {"deck": str(doc.get("deck") or ""), "units": units}
    if isinstance(doc.get("deckUrl"), str) and _DECK_URL.fullmatch(doc["deckUrl"]):
        out["deckUrl"] = doc["deckUrl"]  # 3.8.1: where to get the deck, opened in the browser
    remarks = _clean_remarks(doc.get("remarks"))
    if remarks:
        out["remarks"] = remarks  # 3.8.1: the authors' notes on a tag or a card
    if _ISO.fullmatch(str(doc.get("end") or "")):
        out["end"] = doc["end"]
    ids = {u["id"] for u in units}
    reviews = [{"day": r["day"], "from": r["from"], "to": r["to"]} for r in doc.get("reviews") or []
               if isinstance(r, dict) and _ISO.fullmatch(str(r.get("day") or "")) and r.get("from") in ids and r.get("to") in ids]
    if reviews:
        out["reviews"] = reviews[:60]  # 3.3, C4: review days
    events = [{"id": str(e["id"])[:12], "day": e["day"], "name": clean_note(e.get("name"), 60) or "?"}
              for e in doc.get("events") or []
              if isinstance(e, dict) and e.get("id") and _ISO.fullmatch(str(e.get("day") or ""))][:200]
    if events:
        out["events"] = sorted(events, key=lambda e: e["day"])  # F1: named days the dates prep for
    every = _todo_lines(doc.get("every"), every=True)
    if every:
        out["every"] = every[:6]  # 3.8.0: lines every week, on their weekdays
    out.update(_own_tags(doc))  # 3.8.0: the plan's own tags
    _plan_tag_refs(out)
    days = (doc.get("pace") or {}).get("days") if isinstance(doc.get("pace"), dict) else None
    if isinstance(days, list) and len(days) == 7 and all(x in (0, 1) for x in days) and any(days):
        out["pace"] = {"days": [int(x) for x in days]}  # 3.3: what an even split spreads over
    cover = (doc.get("pace") or {}).get("cover") if isinstance(doc.get("pace"), dict) else None
    if isinstance(cover, list):  # 3.6.5, P3: what the builder ticked, for Export cards for my AI
        cover = [k for k in cover if isinstance(k, str) and k.startswith(("tag:", "deck:")) and len(k) <= 300][:500]
        if cover:
            out.setdefault("pace", {})["cover"] = cover
    ph = doc.get("phases") if isinstance(doc.get("phases"), dict) else {}
    catchup, taper = ph.get("catchup"), ph.get("taper")
    ok = lambda v, hi: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi
    if (ok(catchup, 8) and catchup != 1) or ok(taper, 60):
        out["phases"] = {"catchup": catchup if ok(catchup, 8) and catchup != 1 else 0,
                         "taper": taper if ok(taper, 60) and out.get("end") else 0}
    return out


def _early(v):
    """3.3, C2: days early, 0 to 7."""
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 7 else 0


def clean_authored(a):
    """3.3, C5: a plan I write, lean: {id, version, doc: {deck, units: [{id, tags, decks, ids: n}]}}."""
    if not isinstance(a, dict) or not _PLAN_ID.fullmatch(str(a.get("id") or "")) or not isinstance(a.get("doc"), dict):
        return None
    d = a["doc"]
    units = [{"id": str(u["id"]), "tags": [t for t in u.get("tags") or [] if isinstance(t, str)],
              "decks": [x for x in u.get("decks") or [] if isinstance(x, str)],
              "search": [q for q in u.get("search") or [] if isinstance(q, str) and q][:10],  # 3.4, D1
              **{k: [x for x in u.get(k) or [] if isinstance(x, int) and not isinstance(x, bool) and x > 0][:5000]
                 for k in ("nids", "cids") if u.get(k)},  # E1
              **({"notes": [g for g in u["notes"] if isinstance(g, str) and g][:5000]}
                 if isinstance(u.get("notes"), list) else {}),  # 3.6.5
              **({"opens": u["opens"]} if isinstance(u.get("opens"), str) and len(u["opens"]) == 10 else {}),  # P1
              **({"cut": _cuts(u.get("cut"), u.get("search"))} if u.get("cut") else {}),  # 3.8.1
              # 3.8.1: single cards, when the board carries them: what send_ids' #lbl names
              **({"cards": [[c[0], c[1]] for c in u["cards"] if isinstance(c, list) and len(c) == 2 and isinstance(c[0], str)
                            and isinstance(c[1], int) and not isinstance(c[1], bool)][:50000]}
                 if isinstance(u.get("cards"), list) and u["cards"] else {})}
             for u in d.get("units") or [] if isinstance(u, dict) and u.get("id")]
    return {"id": a["id"], "version": int(a.get("version") or 0), "name": clean_note(a.get("name"), 60) or "Plan",
            "doc": {"deck": str(d.get("deck") or ""), "units": units, **_own_tags(d)}}  # 3.8.0: and its own tags


def clean_plan(p):
    """A plan from GET /board or /plans/*, coerced; None if unusable. The
    board's rows carry share/paused; the others carry `following`."""
    if not isinstance(p, dict) or not _PLAN_ID.fullmatch(str(p.get("id") or "")):
        return None
    following = p.get("following") if isinstance(p.get("following"), dict) else {}
    crew = p.get("crewDone") if isinstance(p.get("crewDone"), dict) else None  # 3.9.5: only from three counted
    return {"id": p["id"], "name": clean_note(p.get("name"), 60) or "Plan",
            "owner": str(p.get("owner") or ""), "ownerName": clean_note(p.get("ownerName"), 60) or "?",
            "role": p.get("role") if p.get("role") in ("owner", "editor", "follower", "reader") else "",
            "version": _as_int(p.get("version")) or 0, "doc": clean_plan_doc(p.get("doc")),
            "share": bool(p.get("share", following.get("share", False))),  # 3.7.6: on its team
            "teamAsk": p.get("teamAsk", following.get("teamAsk")) is True,  # asked once to join (shared before 3.7.6)
            "paused": bool(p.get("paused", following.get("paused", False))),
            "followers": _as_int(p.get("followers")) or 0,
            "crewDone": {str(k): _as_int(v) for k, v in crew.items() if _as_int(v) is not None} if crew is not None else None,
            "code": normalize_code(p.get("code")) if p.get("code") else "",
            "library": p.get("library") is True,  # in the library: a follower's Make my own copy
            "following": bool(following) or "share" in p,
            "sched": clean_sched(p.get("sched", following.get("sched"))),
            "early": _early(p.get("early", following.get("early"))),
            "posts": clean_posts(p.get("posts")),  # 3.7.3: the authors' newest posts
            **clean_days(p if "shift" in p or "skipped" in p or "moved" in p else following)}


def clean_posts(v):
    """3.7.3: a plan's newest posts to its followers, as the board carries them."""
    out = []
    for x in v if isinstance(v, list) else []:
        if isinstance(x, dict) and _as_int(x.get("id")) and clean_note(x.get("text"), 200):
            out.append({"id": _as_int(x["id"]), "name": clean_note(x.get("name"), 60) or "?",
                        "text": clean_note(x.get("text"), 200), "withSave": x.get("withSave") is True,
                        "at": _as_int(x.get("at")) or 0})
    return sorted(out, key=lambda x: -x["id"])[:3]


def clean_days(v):
    """G3, G4: my follow's own days: how many days my dates run later than
    the plan's, a pause's first and last day, the dates I skip."""
    v = v if isinstance(v, dict) else {}
    shift = v.get("shift")
    return {"shift": shift if isinstance(shift, int) and not isinstance(shift, bool) and 0 <= shift <= 365 else 0,
            "until": v["until"] if _ISO.fullmatch(str(v.get("until") or "")) else None,
            "since": v["since"] if _ISO.fullmatch(str(v.get("since") or "")) else None,
            "skipped": [u for u in v.get("skipped") or [] if isinstance(u, str) and u][:200],
            # 3.7.6: one date moved later, {unit id: days}
            "moved": {str(k): n for k, n in (v.get("moved") or {}).items()
                      if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 365}
            if isinstance(v.get("moved"), dict) else {},
            "own": v["own"] if v.get("own") in ("ready", "next") else ""}  # 3.8.0: at my own pace


def clean_plan_invites(v):
    """3.8.1: my pending invites, from the day's first board: [{id, name, kind
    ("coauthor": to co-write it; "owner": to keep it), by: {name, emoji}}], 10 at most."""
    out = []
    for x in v if isinstance(v, list) else []:
        if (isinstance(x, dict) and _PLAN_ID.fullmatch(str(x.get("id") or "")) and x.get("kind") in ("coauthor", "owner")
                and x["id"] not in {o["id"] for o in out}):
            by = x.get("by") if isinstance(x.get("by"), dict) else {}
            out.append({"id": x["id"], "name": clean_note(x.get("name"), 60) or "Plan", "kind": x["kind"],
                        "by": {"name": clean_note(by.get("name"), 60) or "?", "emoji": clean_emoji(by.get("emoji"))}})
    return out[:10]


def clean_offer(o):
    """A plan offered to one of my squads, from the board."""
    if not isinstance(o, dict) or not _PLAN_ID.fullmatch(str(o.get("id") or "")):
        return None
    return {"id": o["id"], "name": clean_note(o.get("name"), 60) or "Plan",
            "code": normalize_code(o.get("code")), "squad": str(o.get("squad") or ""),
            "ownerName": clean_note(o.get("ownerName"), 60) or "?"}


# ---- 3.7.3: a plan's team ----

_UID = re.compile(r"[A-Za-z0-9_-]{1,128}")
TEAM_TEXT_MAX = 280


def _nat(v, hi=10 ** 9):
    n = v if isinstance(v, int) and not isinstance(v, bool) else None
    return n if n is not None and 0 <= n <= hi else 0


def _when(v):
    """A Unix time in seconds (today's is past 10**9, so not `_nat`'s cap)."""
    return _nat(v, 2 ** 32)


def clean_teams(v):
    """The board's counts for the teams I'm on: {plan id: {shown, of,
    streak, faces, act, last}}; 3.8.22: who, the faces' uids, one for one
    ("" where it isn't one)."""
    out = {}
    for pid, t in (v.items() if isinstance(v, dict) else []):
        if not _PLAN_ID.fullmatch(str(pid)) or not isinstance(t, dict):
            continue
        last = t.get("last") if isinstance(t.get("last"), dict) else None
        out[pid] = {"shown": _nat(t.get("shown")), "of": _nat(t.get("of")),
                    "faces": [clean_emoji(e) for e in (t.get("faces") or [])[:4] if isinstance(e, str)],
                    "who": [u if isinstance(u, str) and _UID.fullmatch(u) else "" for u in (t.get("who") or [])[:4]],
                    "act": sorted((_when(a) for a in (t.get("act") or [])[:20]), reverse=True),
                    "last": {"name": clean_note(last.get("name"), 60) or "?",
                             "text": clean_note(last.get("text"), TEAM_TEXT_MAX)} if last else None}
        if len(out) >= 20:
            break
    return out


def _clean_ask(a, reply=False):
    if not isinstance(a, dict) or not _nat(a.get("id")) or not clean_note(a.get("text"), TEAM_TEXT_MAX):
        return None
    uid = str(a.get("uid") or "")
    out = {"id": _nat(a["id"]), "uid": uid if _UID.fullmatch(uid) else "", "name": clean_note(a.get("name"), 60) or "?",
           "emoji": clean_emoji(a.get("emoji")), "text": clean_note(a.get("text"), TEAM_TEXT_MAX), "at": _when(a.get("at")),
           "author": a.get("author") is True, "mine": a.get("mine") is True, "remove": a.get("remove") is True}
    if reply:
        out["helped"] = a.get("helped") is True
        return out
    guid = a.get("guid")
    out.update({"act": _when(a.get("act")), "topic": clean_note(a.get("topic"), 80),
                "guid": guid[:GUID_MAX] if isinstance(guid, str) and guid else "", "ord": _nat(a.get("ord"), 500),
                "replies": [r for r in (_clean_ask(x, True) for x in (a.get("replies") or [])[:50]) if r]})
    return out


def clean_team_view(v):
    """GET /plans/{id}/team: the team as its tab shows it."""
    if not isinstance(v, dict) or v.get("on") is not True:
        return {"on": False, "count": _nat((v or {}).get("count") if isinstance(v, dict) else 0)}
    faces = []
    for f in (v.get("faces") or [])[:24]:
        if isinstance(f, dict):
            uid = str(f.get("uid") or "")
            faces.append({"uid": uid if _UID.fullmatch(uid) else "", "name": clean_note(f.get("name"), 60) or "?",
                          "emoji": clean_emoji(f.get("emoji")), "shown": f.get("shown") is True})
    out = {"on": True, "count": _nat(v.get("count")), "shown": _nat(v.get("shown")), "streak": _nat(v.get("streak"), 366),
           "faces": faces, "more": _nat(v.get("more")),
           "asks": [a for a in (_clean_ask(x) for x in (v.get("asks") or [])[:30]) if a]}
    b = v.get("bingo") if isinstance(v.get("bingo"), dict) else None
    ev = b.get("ev") if b and isinstance(b.get("ev"), dict) else None
    from .. import bingo as _bingo
    card = _bingo.clean_card(b.get("card")) if b else None
    if card and ev and isinstance(ev.get("squares"), list) and len(ev["squares"]) == 8 and isinstance(ev.get("middle"), dict):
        mid = ev["middle"]
        out["bingo"] = {"card": card, "ev": {
            "squares": [{"n": _nat(q.get("n")) if isinstance(q, dict) else 0, "need": max(1, _nat(q.get("need"))) if isinstance(q, dict) else 1,
                         "done": isinstance(q, dict) and q.get("done") is True, "who": []} for q in ev["squares"]],
            "middle": {"have": _nat(mid.get("have")), "goal": max(1, _nat(mid.get("goal"))), "done": mid.get("done") is True},
            "lines": _nat(ev.get("lines"), 8), "older": _nat(ev.get("older"))}}
    return out

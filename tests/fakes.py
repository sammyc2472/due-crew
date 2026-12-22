"""Test doubles for Due Crew: a fake anki collection, and a fake of the
3.0 Worker API (worker/) in memory, so the client suite runs on the
standard library alone. The fake restates the Worker's consent and shape
rules; worker/test proves the real thing in workerd with D1.
"""

import os
import datetime
import hashlib
import json
import time
import re
import sys
import threading
import types


# ---------------------------------------------------------------- fake anki

class FakeDB:
    """Backed by a real sqlite3 database with a revlog table."""

    def __init__(self, conn):
        self.conn = conn

    def scalar(self, sql, *args):
        row = self.conn.execute(sql, args).fetchone()
        return row[0] if row else None

    def first(self, sql, *args):
        return self.conn.execute(sql, args).fetchone()

    def all(self, sql, *args):
        return self.conn.execute(sql, args).fetchall()

    def list(self, sql, *args):
        return [r[0] for r in self.conn.execute(sql, args).fetchall()]


class FakeSched:
    def __init__(self, day_cutoff, db=None):
        self.day_cutoff = day_cutoff
        self.today = 1000  # Anki's day number: a review card's due is on this scale
        self.db = db
        self.col = None
        self.due = {}  # 3.6: {deck id: (reviews + learning due, new)} for deck_due_tree

    def deck_due_tree(self):
        """Anki's tree, flat under a root: each deck with what's due in it."""
        node = lambda did, rl, new, kids=(): types.SimpleNamespace(
            deck_id=did, review_count=rl, learn_count=0, new_count=new, children=list(kids))
        return node(0, 0, 0, [node(did, rl, new) for did, (rl, new) in self.due.items()])

    def unsuspend_cards(self, ids):
        """Anki's: a suspended card goes back to the queue its type says
        (new 0, learning 1, review 2, relearning 1). An undoable op."""
        ids = [int(i) for i in ids]
        for cid in ids:
            self.db.conn.execute("UPDATE cards SET queue = CASE type WHEN 0 THEN 0 WHEN 2 THEN 2 ELSE 1 END "
                                 "WHERE id = ? AND queue = -1", (cid,))
        if self.col is not None:
            self.col.undo_steps.append(("Unsuspend", ids))

    def schedule_cards_as_new(self, ids, restore_position=False, reset_counts=False):
        """Anki's Forget: new again (type and queue 0), lapses and reps reset when asked."""
        ids = [int(i) for i in ids]
        for cid in ids:
            self.db.conn.execute("UPDATE cards SET type = 0, queue = 0, ivl = 0"
                                 + (", lapses = 0" if reset_counts else "") + " WHERE id = ?", (cid,))
        if self.col is not None:
            self.col.undo_steps.append(("Forget", ids))

    def reposition_new_cards(self, card_ids, starting_from=0, step_size=1, randomize=False, shift_existing=False):
        """Anki's Reposition: these new cards at starting_from, step_size apart, in
        the order given; with shift_existing, the other new cards from there move
        along to make room. An undoable op."""
        ids = [int(i) for i in card_ids]
        if shift_existing:
            self.db.conn.execute(f"UPDATE cards SET due = due + ? WHERE type = 0 AND due >= ? AND id NOT IN "
                                 f"({','.join('?' * len(ids))})", (len(ids) * step_size, starting_from, *ids))
        for k, cid in enumerate(ids):
            self.db.conn.execute("UPDATE cards SET due = ? WHERE id = ? AND type = 0", (starting_from + k * step_size, cid))
        if self.col is not None:
            self.col.undo_steps.append(("Reposition", ids))

    def set_due_date(self, card_ids, days, config_key=None):
        """Anki's Set due date: "0-2" (a range, in days from today) or "3";
        each card due on a day of it, in turn, its interval kept (no "!").
        A card that isn't suspended goes to the review queue. An undoable op."""
        lo, _, hi = str(days).partition("-")
        lo, hi = int(lo), int(hi or lo)
        ids = [int(i) for i in card_ids]
        for k, cid in enumerate(ids):
            self.db.conn.execute("UPDATE cards SET due = ?, type = 2, queue = CASE WHEN queue = -1 THEN -1 ELSE 2 END "
                                 "WHERE id = ?", (self.today + lo + k % (hi - lo + 1), cid))
        if self.col is not None:
            self.col.undo_steps.append(("Set Due Date", ids))

    def suspend_cards(self, ids):
        """Anki's: queue -1, whatever it was. An undoable op."""
        ids = [int(i) for i in ids]
        for cid in ids:
            self.db.conn.execute("UPDATE cards SET queue = -1 WHERE id = ?", (cid,))
        if self.col is not None:
            self.col.undo_steps.append(("Suspend", ids))


class FakeTags:
    def __init__(self, db):
        self.db = db

    def bulk_remove(self, nids, tags):
        """Anki's: those tags off those notes (any case)."""
        for nid in nids:
            row = self.db.conn.execute("SELECT tags FROM notes WHERE id = ?", (int(nid),)).fetchone()
            if row:
                kept = [t for t in str(row[0]).split() if t.lower() not in str(tags).lower().split()]
                self.db.conn.execute("UPDATE notes SET tags = ? WHERE id = ?", (" " + " ".join(kept) + " ", int(nid)))

    def _put(self, nid, tags):
        self.db.conn.execute("UPDATE notes SET tags = ? WHERE id = ?", (" " + " ".join(tags) + " " if tags else "", int(nid)))

    def bulk_add(self, nids, tags):
        """Anki's: those tags on those notes, once each (any case)."""
        for nid in nids:
            row = self.db.conn.execute("SELECT tags FROM notes WHERE id = ?", (int(nid),)).fetchone()
            if row:
                have = str(row[0]).split()
                self._put(nid, have + [t for t in str(tags).split() if t.lower() not in {x.lower() for x in have}])

    def _every(self, f):
        for nid, tags in self.db.conn.execute("SELECT id, tags FROM notes").fetchall():
            old = str(tags or "").split()
            new = f(old)
            if new != old:
                self._put(nid, new)

    def rename(self, old, new):
        """Anki's: a tag and its children, renamed on every note."""
        low = str(old).lower()
        self._every(lambda ts: [new + t[len(old):] if t.lower() == low or t.lower().startswith(low + "::") else t for t in ts])

    def remove(self, tags):
        """Anki's: tags and their children off every note."""
        lows = str(tags).lower().split()
        self._every(lambda ts: [t for t in ts if not any(t.lower() == x or t.lower().startswith(x + "::") for x in lows)])


class FakeCol:
    """A collection over a real sqlite database. The undo queue is a list
    of (name, card ids) steps, as far as the add-on uses it: a custom step,
    ops after it, and a merge that folds them into it."""

    def __init__(self, conn, day_cutoff):
        self.db = FakeDB(conn)
        self.sched = FakeSched(day_cutoff, self.db)
        self.sched.col = self
        self.undo_steps = []
        self.tags = FakeTags(self.db)
        self.conf = {}  # col.get_config: "fsrs" for 3.7.9's Insights

    def get_config(self, key, default=None):
        return self.conf.get(key, default)

    def add_custom_undo_entry(self, name):
        self.undo_steps.append((name, []))
        return len(self.undo_steps) - 1

    def merge_undo_entries(self, pos):
        name, ids = self.undo_steps[pos]
        for _n, more in self.undo_steps[pos + 1:]:
            ids = ids + list(more)
        self.undo_steps[pos:] = [(name, ids)]
        return types.SimpleNamespace(card=True)

    def undo_status(self):
        return types.SimpleNamespace(undo=self.undo_steps[-1][0] if self.undo_steps else "")

    def undo(self):
        """The latest step, undone: its cards go back to suspended."""
        _name, ids = self.undo_steps.pop()
        for cid in ids:
            self.db.conn.execute("UPDATE cards SET queue = -1 WHERE id = ?", (cid,))


def make_collection(conn):
    """The slices of Anki's schema the add-on queries: revlog (with cid, so
    reviews can be credited to a deck), cards, and notes."""
    conn.execute("CREATE TABLE revlog (id INTEGER PRIMARY KEY, ease INTEGER, "
                 "time INTEGER, type INTEGER, cid INTEGER DEFAULT 0, lastIvl INTEGER DEFAULT 0, ivl INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE cards (id INTEGER PRIMARY KEY, nid INTEGER, did INTEGER, "
                 "odid INTEGER DEFAULT 0, type INTEGER DEFAULT 0, "
                 "queue INTEGER DEFAULT 0, ivl INTEGER DEFAULT 0, ord INTEGER DEFAULT 0, "
                 "due INTEGER DEFAULT 0, lapses INTEGER DEFAULT 0, data TEXT DEFAULT '', odue INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE tags (tag TEXT PRIMARY KEY, usn INTEGER DEFAULT 0, collapsed INTEGER DEFAULT 0, config BLOB)")  # Anki's tag list
    conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, guid TEXT, mid INTEGER DEFAULT 0, flds TEXT DEFAULT '', "
                 "tags TEXT DEFAULT '', mod INTEGER DEFAULT 0, sfld TEXT DEFAULT '')")  # sfld: 3.9.2's leeches show it
    # Anki bumps a note's mod on every edit; the plan index keeps tags by it
    conn.execute("CREATE TRIGGER notes_mod AFTER UPDATE OF tags, guid, flds ON notes "
                 "BEGIN UPDATE notes SET mod = mod + 1 WHERE id = NEW.id; END")
    return conn


def add_review(conn, ts_ms, ease=3, time_ms=6000, rtype=1, cid=0, last_ivl=0, ivl=0):
    # revlog ids are epoch-ms and must be unique; ivl as Anki logs it (days
    # ahead, or a learning step's seconds, negative)
    while conn.execute("SELECT 1 FROM revlog WHERE id=?", (ts_ms,)).fetchone():
        ts_ms += 1
    conn.execute("INSERT INTO revlog (id, ease, time, type, cid, lastIvl, ivl) VALUES (?,?,?,?,?,?,?)",
                 (ts_ms, ease, time_ms, rtype, cid, last_ivl, ivl))
    return ts_ms


def add_card(conn, cid, did, ctype=0, queue=0, ivl=0, odid=0, tags="", nid=None, ord_=0, due=0, lapses=0):
    """ctype 0 new / 2 review; queue -1 suspended; ivl >= 21 is mature.
    nid: a sibling of that note's other cards (a cloze's c2 is ord 1);
    tags: Anki's own " a b " spacing is not needed, space-separated is."""
    nid = cid if nid is None else nid
    if not conn.execute("SELECT 1 FROM notes WHERE id = ?", (nid,)).fetchone():
        conn.execute("INSERT INTO notes (id, guid, tags) VALUES (?, ?, ?)", (nid, f"guid{nid:06d}", f" {tags} "))
    conn.execute("INSERT INTO cards (id, nid, did, odid, type, queue, ivl, ord, due, lapses) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (cid, nid, did, odid, ctype, queue, ivl, ord_, due, lapses))


class FakeDecks:
    """{did: name}, children by the "Parent::Child" naming Anki uses."""
    def __init__(self, names):
        self.names = dict(names)

    def get(self, did, default=True):
        return {"id": did, "name": self.names[did], "dyn": 0} if did in self.names else False

    def name(self, did):
        return self.names.get(did, "?")

    def id_for_name(self, name):
        return next((d for d, n in self.names.items() if n == name), None)

    def deck_and_child_ids(self, did):
        root = self.names.get(did, "\0")
        return [d for d, n in self.names.items() if d == did or n.startswith(root + "::")]

    def all_names_and_ids(self, skip_empty_default=False, include_filtered=True):
        return [types.SimpleNamespace(id=d, name=n) for d, n in self.names.items()]  # none filtered

    @classmethod
    def find_deck_in_tree(cls, node, deck_id):
        """Anki's: the deck's node in a deck tree (what deck_due_tree(did) returns), else None."""
        if node.deck_id == deck_id:
            return node
        for child in node.children:
            match = cls.find_deck_in_tree(child, deck_id)
            if match:
                return match
        return None


# ------------------------------------------------------------ fake worker

class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.content = json.dumps(self._payload).encode()

    def json(self):
        return self._payload


class RequestException(Exception):
    pass


class Timeout(RequestException):
    """requests.exceptions.Timeout: no answer in time."""


class ConnectTimeout(Timeout):
    """requests.exceptions.ConnectTimeout: the request never got out."""


class ReadTimeout(Timeout):
    """requests.exceptions.ReadTimeout: it went, and no answer came in time."""


DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
EMOJI_RE = re.compile(r"[^A-Za-z0-9 ]+")
SQUAD_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ACCENTS = ("green", "blue", "purple", "teal", "amber", "rose")  # auth.ts ACCENTS


def _u16(s):
    return len(s.encode("utf-16-le")) // 2


def _is_emoji(v):
    return isinstance(v, str) and 1 <= _u16(v) <= 16 and bool(EMOJI_RE.fullmatch(v))


def _is_int(v, lo=0, hi=None):
    return isinstance(v, int) and not isinstance(v, bool) and v >= lo and (hi is None or v <= hi)


# JavaScript's String.trim() set and .length (UTF-16 units), so the fake
# measures a plan's lines as plans.ts does
_JS_SPACE = "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"


def _js_len(t):
    return len(t.encode("utf-16-le")) // 2


def _over(limit, have, cap):
    """plans.ts over (3.9.9): a save past a ceiling, bad_plan with which and the numbers."""
    return Bad(400, "plan", {"limit": limit, "have": have, "max": cap})


def _todo_line(x, every=False):
    """plans.ts todoLine: a line to tick by hand {k, t, url?}; `every` adds r,
    its weekdays (Monday "0"), kept sorted."""
    keys = {"k", "t", "url", "r"} if every else {"k", "t", "url"}
    if (not isinstance(x, dict) or not set(x) <= keys or x.get("k") not in ("watch", "read", "do")
            or not isinstance(x.get("t"), str) or not 0 < _js_len(x["t"]) <= 140 or re.search(r"[\x00-\x1f]", x["t"])):
        raise Bad(400, "plan")
    one = {"k": x["k"], "t": x["t"].strip(_JS_SPACE)}
    if x.get("url") not in (None, ""):
        if not isinstance(x["url"], str) or _js_len(x["url"]) > 500 or not re.fullmatch(r"https://[^\s\"'<>]+", x["url"]):
            raise Bad(400, "plan")
        one["url"] = x["url"]
    if not one["t"]:
        raise Bad(400, "plan")
    if every:
        if not isinstance(x.get("r"), str) or not re.fullmatch(r"[0-6]{1,7}", x["r"]):
            raise Bad(400, "plan")
        one["r"] = "".join(sorted(set(x["r"])))
    return one


def _one_line(v, n):
    """validate.ts oneLine: one printable line, at most n."""
    t = " ".join(re.split(r"[" + re.escape(_JS_SPACE) + r"]+", v)).strip(_JS_SPACE)
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", "", t)[:n]


def _doodle(v):
    """validate.ts doodle (3.9.1): a drawing's strokes on the 300 x 170 pad,
    [pen 0-15 (bit 0 thick, the rest its colour), x, y, ...] in whole
    points, 200 strokes and 2,000 points at
    most; or a sign of 24 at most. The canonical dict, or Bad."""
    if not isinstance(v, dict):
        raise Bad(400, "bad_doodle")
    if v.get("k") == "sign":
        if set(v) != {"k", "t"} or not isinstance(v["t"], str) or _js_len(v["t"]) > 96:
            raise Bad(400, "bad_doodle")
        text = _one_line(v["t"], 24)
        if not text:
            raise Bad(400, "bad_doodle")
        return {"k": "sign", "t": text}
    s = v.get("s")
    if v.get("k") != "draw" or set(v) != {"k", "s"} or not isinstance(s, list) or not 0 < len(s) <= 200:
        raise Bad(400, "bad_doodle")
    points = 0
    for st in s:
        if (not isinstance(st, list) or len(st) < 3 or len(st) % 2 != 1 or not _is_int(st[0], 0, 15)
                or not all(_is_int(x, 0, 300) for x in st[1::2]) or not all(_is_int(y, 0, 170) for y in st[2::2])):
            raise Bad(400, "bad_doodle")
        points += (len(st) - 1) // 2
    if points > 2000:
        raise Bad(400, "bad_doodle")
    return {"k": "draw", "s": [list(st) for st in s]}


def _path(v):
    """plans.ts path: a tag's or subdeck's path, 1-200, no control characters."""
    return isinstance(v, str) and 0 < _js_len(v) <= 200 and not re.search(r"[\x00-\x1f]", v)


def _card_ref(v):
    """plans.ts cardRef: [guid, card number]."""
    return (isinstance(v, (list, tuple)) and len(v) == 2 and isinstance(v[0], str) and 0 < _js_len(v[0]) <= 40
            and _is_int(v[1], 0, 1000))


# 3.8.1 (plans.ts): where to get the deck, the authors' notes (remarks), a date's picks named (pl)
DECK_URL_RE = re.compile(r"https://[\x21\x23-\x26\x28-\x2e\x30-\x3b\x3d\x3f-\x7e][\x21\x23-\x26\x28-\x3b\x3d\x3f-\x7e]*")  # plans.ts DECK_URL: printable ASCII, no space, quotes or <>
UNIT_ID_RE = re.compile(r"[a-z0-9]{1,12}")


def _remark(r):
    """plans.ts remark: {id, tag | card, text}, exactly one of tag or card, one line of 1-280."""
    if not isinstance(r, dict) or not set(r) <= {"id", "tag", "card", "text"}:
        raise Bad(400, "plan")
    if not isinstance(r.get("id"), str) or not UNIT_ID_RE.fullmatch(r["id"]):
        raise Bad(400, "plan")
    tag, card = r.get("tag") is not None, r.get("card") is not None
    if tag == card or (tag and not _path(r["tag"])) or (card and not _card_ref(r["card"])):
        raise Bad(400, "plan")
    text = r.get("text")
    if not isinstance(text, str) or not 0 < _js_len(text) <= 280 or not _one_line(text, 280):
        raise Bad(400, "plan")
    return dict({"id": r["id"]}, **({"tag": r["tag"]} if tag else {"card": [r["card"][0], r["card"][1]]}), text=_one_line(text, 280))


def _labels(v):
    """plans.ts labels: [[tag path, n]], at most 3; None when it isn't that."""
    if not isinstance(v, list) or len(v) > 3 or not all(
            isinstance(x, list) and len(x) == 2 and _path(x[0]) and _is_int(x[1], 0, 1_000_000) for x in v):
        return None
    return [[t, n] for t, n in v]


def _picks(u):
    """A date's picked cards: single cards, notes, pasted ids."""
    return [u.get("cards") or [], u.get("notes") or [], u.get("nids") or [], u.get("cids") or []]


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Bad(Exception):
    def __init__(self, status, code, extra=None):
        super().__init__(code)
        self.status, self.code, self.extra = status, code, extra or {}  # extra: as the Worker's HttpError


class FakeWorker:
    """The Worker's API in memory: worker/src restated in Python, so the
    client suite needs nothing but the standard library. It's a model of
    the Worker; worker/test is
    what proves the real one (in workerd, with D1).

    Every request is logged as (method, path, status): the request budget
    tests count them. `writes` counts rows the server wrote."""

    def __init__(self):
        self.users = {}      # uid -> {email, name, emoji, code, client_version, tz, rollover}
        self.tokens = {}     # token -> uid
        self.friends = set()  # (owner, friend)
        self.weeks = {}      # uid -> (json text, updatedAt)
        self.decks = {}      # uid -> list
        self.heat = {}       # uid -> {"counts": {...}}
        self.heat_from = ""  # a whole reply's first day (board.ts HEAT_DAYS back from now; a test sets it)
        self.cheers = {}     # (to, from) -> {emoji, note, luck, guid, at}
        self.knocks = {}     # (to, from) -> {squad, at}
        self.squads = {}     # id -> {name, founder, open}
        self.members = {}    # (sid, uid) -> row
        self.bans = set()    # (sid, uid)
        self.bingo_cards = {}  # 3.6: wk -> the card the Worker drew and kept (tests put them in)
        self.settings = {}   # uid -> {v, at, settings}
        self.codes = {}      # code -> uid
        self.invites = {}    # 3.5.0: code -> {uid, used_by} (the Worker keeps only a hash)
        self.new_codes = {}  # uid -> POST /codes today (20 a day)
        self.reports = []    # what POST /reports kept (3.8.1: the Worker keeps them for the admin too)
        self.feedback = []   # 3.6.5, P6: [{uid, text, ver}] for the admin's page
        self.admins = set()  # notices.ts isAdmin: wrangler.toml's ADMINS (and the ADMIN_UIDS secret)
        self.plan_log = []   # plans.ts logSave: (plan, version, uid, summary, at), a save's history line
        self.plan_prev = {}  # plans.ts plan_log.prev: a plan's doc before its latest save, for undo
        self.plan_saves = {}  # plans.ts limitOrThrow planput: (uid, day) -> saves, PLAN_SAVES_A_DAY a day
        self.otp = {}        # email -> code
        # 3.1: plans (worker/src/plans.ts)
        self.plans = {}      # id -> {code, owner, name, line, audience, squad, doc, version,
        #                      editors: {uid} (said yes), invited: {uid: n} (3.8.1, waiting), handover: uid or None}
        self.plan_posts = {} # 3.7.3: plan id -> [{id, name, text, withSave, at}]
        self.plan_notes = [] # plans.ts plan_notes: [{id, plan, uid, day, text, at}], a note on a day
        self.team = {}       # 3.7.3: (plan, uid) -> {joined, days: [label], play}
        self.team_asks = []  # 3.7.3: [{id, plan, uid, parent, text, guid, ord, topic, helped, at, act}]
        self.plan_trees = {}  # (uid, deck) -> {tags, decks}
        self.follows = {}    # (plan, uid) -> {share, paused, progress (json text or None)}
        self.links = {}      # one-time site sign-in tokens -> uid
        # 3.2 (worker/src/cards.ts)
        self.knows = set()   # (uid, guid)
        self.tips = {}       # (guid, uid) -> {text, at}
        self.helped = set()  # (guid, tip_uid, by_uid)
        self.told = set()    # 3.9.11: the helped ones their hook's author has been told of (tip_helped.told)
        self.logs = {}       # uid -> {date: row}
        self.log_cut = {}    # 3.7.1: uid -> the oldest day taken again after Delete my log
        self.notices = []    # 3.2.1: [{id, text, link, below}], newest last (live ones only)
        # 3.9.9 (field.ts): what went wrong in add-ons, added up: (day, version, code) -> [n, people]; no uid
        self.field = {}
        self.takes_errs = True  # False: a Worker from before 3.9.9 (no /board errs, a sync's errs refused whole)
        self.log = []        # (method, path, status)
        self.bodies = []     # (method, path, json body)
        self.writes = 0      # rows written, all tables
        self.wrote = {}      # table -> rows written
        self.min_client = "3.0.0"
        self.down = False    # no network at all
        self.lose_replies = 0  # 3.9.9: the next N requests land, and their answers never come (a ReadTimeout)
        self.fail_status = None  # every request answers this (a 5xx, say)
        self.lock = threading.RLock()
        self._seq = 0

    # -- setup helpers ---------------------------------------------------
    def add_user(self, uid, name, email=None, code=None):
        self.users[uid] = {"email": email or f"{uid}@example.com", "name": name, "emoji": None,
                           "code": code, "client_version": None, "tz": None, "rollover": None}
        if code:
            self.codes[code] = uid
        return self.session_for(uid)

    def session_for(self, uid):
        """A fresh session token for an existing user."""
        token = f"tok-{uid}-{len(self.tokens)}".ljust(43, "x")[:43]
        self.tokens[token] = uid
        return token

    def _count(self, table, n=1):
        self.writes += n
        self.wrote[table] = self.wrote.get(table, 0) + n

    def befriend(self, a, b):
        self.friends.add((a, b))

    def mutual(self, a, b):
        return (a, b) in self.friends and (b, a) in self.friends

    def requests(self, method=None, prefix=""):
        return [(m, p, s) for m, p, s in self.log
                if (method is None or m == method) and p.startswith(prefix)]

    # -- transport ---------------------------------------------------------
    def handle(self, method, url, headers=None, json_body=None):
        if self.down:
            self.tries = getattr(self, "tries", 0) + 1
            raise (ConnectTimeout if self.down == "connect" else RequestException)("offline")
        if self.fail_status:
            self.log.append((method, url.split("?")[0], self.fail_status))
            return FakeResponse(self.fail_status, {"error": "server"})
        path = url.split("://", 1)[-1]
        path = "/" + path.split("/", 1)[1] if "/" in path else "/"
        route, _, query = path.partition("?")
        auth = (headers or {}).get("Authorization", "")
        try:
            self.bodies.append((method, route, json_body))
            size = len(json.dumps(json_body).encode()) if json_body is not None else 0  # requests' content-length
            if size > self.BODY_MAX:  # index.ts: before anything else; a plan's save as its size (plans.ts sizeOver)
                raise Bad(413, "too_big", {"limit": "size", "have": size, "max": self.PLAN_CEILINGS["size"]}
                          if method == "PUT" and re.fullmatch(r"/plans/(?!trees$)[A-Za-z0-9_-]{1,128}", route) else {})
            self.last_query = dict(p.split("=", 1) for p in query.split("&") if "=" in p)  # what the last request asked, for a test
            status, body = self._route(method, route, self.last_query, auth, json_body)
        except Bad as e:
            status, body = e.status, {"error": e.code, **e.extra}
        self.log.append((method, route, status))
        if self.lose_replies:
            self.lose_replies -= 1
            raise ReadTimeout("the answer never came")
        return FakeResponse(status, body)

    def _me(self, auth):
        token = auth[7:] if auth.startswith("Bearer ") else ""
        uid = self.tokens.get(token)
        if not uid or uid not in self.users:
            raise Bad(401, "auth")
        return uid

    def _route(self, method, path, query, auth, body):
        parts = [p for p in path.split("/") if p]
        m = (method, parts[0] if parts else "")
        if path == "/auth/gone" and method == "GET":
            # Q4: a deleted-for-quiet uid, signed out
            return 200, {"gone": query.get("uid") in getattr(self, "gone", set())}
        if path == "/version" and method == "GET":
            return 200, {"api": 1, "minClient": self.min_client}
        if parts[:1] == ["auth"]:
            return self._auth(method, parts[1:], auth, body or {})
        me = self._me(auth)
        if m == ("GET", "board"):
            return 200, self._board(me, query.get("decks") == "1", query.get("wk"), query.get("got"), query.get("pv"),
                                    keep=query.get("keep") == "1", same=query.get("same") == "1", heat=query.get("heat") or "")
        if m == ("POST", "sync"):
            return self._sync(me, body or {})
        if m == ("GET", "decks"):
            return 200, {"decks": self._decks_for(me)}
        if m == ("GET", "heatmap") and len(parts) == 2:
            uid = parts[1]
            if uid != me and not self.mutual(me, uid):
                raise Bad(403, "not_friends")
            return 200, {"counts": (self.heat.get(uid) or {}).get("counts")}
        if m == ("GET", "settings"):
            if me not in self.settings:
                raise Bad(404, "no_settings")
            return 200, dict(self.settings[me])
        if m == ("PUT", "settings"):
            return self._put_settings(me, body, conditional=True)
        if m == ("GET", "users") and len(parts) == 2:
            u = self.users.get(parts[1])
            if not u or not self._connected(me, parts[1]):  # 3.7.1, D5
                raise Bad(404, "no_user")
            return 200, {"uid": parts[1], "name": u["name"] or "?", "emoji": u["emoji"] or ""}
        if parts[:1] == ["friends"]:
            return self._friends(method, me, parts[1:], body)
        if parts[:1] == ["codes"]:
            return self._codes(method, me, parts[1:], body)
        if parts[:1] == ["invites"]:
            return self._invites(method, me, parts[1:])
        if m == ("POST", "cheers") and len(parts) == 2:
            return self._cheer(me, parts[1], body or {})
        if m == ("GET", "log") and len(parts) == 1 and query.get("cheers") == "1":
            return 200, {"cheers": dict(getattr(self, "cheer_counts", {}).get(me) or {})}  # 3.8.0
        if parts[:1] == ["knocks"]:
            return self._knock(method, me, parts[1:], body or {})
        if m == ("POST", "reports") and len(parts) == 1:
            return self._report(me, body)
        if m == ("POST", "feedback") and len(parts) == 1:  # 3.6.5, P6
            b = body or {}
            text = str(b.get("text") or "").strip() if isinstance(b.get("text"), str) else ""
            if not set(b) <= {"text", "ver"} or not text or len(text) > 2000:
                raise Bad(400, "bad_feedback")
            mine = [f for f in self.feedback if f["uid"] == me]
            if len(mine) >= 5:
                raise Bad(429, "too_many")
            self.feedback.append({"uid": me, "text": text, "ver": " ".join(str(b.get("ver") or "").split())[:120]})
            return 201, {"ok": True}
        if parts[:1] == ["squads"]:
            return self._squad(method, me, parts[1:], query, body or {})
        if parts[:1] == ["plans"] and len(parts) >= 3 and parts[2] in ("team", "asks"):
            return self._team_route(method, me, parts[1], parts[2:], query, body or {})
        if parts[:1] == ["plans"]:
            return self._plans(method, me, parts[1:], query, body or {})
        if m == ("PUT", "hooks") and len(parts) == 1:  # 3.9.11 (cards.ts putHook): my own hook on a card
            b = body or {}
            g, text = b.get("guid"), b.get("text")
            if not set(b) <= {"guid", "text"} or not isinstance(g, str) or not g or len(g) > 64 \
                    or not isinstance(text, str) or len(text) > self.TIP_MAX:
                raise Bad(400, "bad_hook")
            text = " ".join(text.split())[:self.TIP_MAX]
            if not text:
                self.tips.pop((g, me), None)
                self.helped = {k for k in self.helped if not (k[0] == g and k[1] == me)}
                self.told = {k for k in self.told if not (k[0] == g and k[1] == me)}
                return 200, {"ok": True, "kept": False}
            if (g, me) not in self.tips and sum(1 for k in self.tips if k[1] == me) >= 5000:
                raise Bad(409, "hooks_full")
            self.tips[(g, me)] = {"text": text, "at": len(self.tips) + 1}
            return 200, {"ok": True, "kept": True}
        if m == ("POST", "tips") and parts[1:] == ["helped"]:
            b = body or {}
            if not set(b) <= {"guid", "from", "helped"}:
                raise Bad(400, "bad_helped")
            g, frm = b.get("guid"), b.get("from")
            if (g, frm) not in self.tips or not self.mutual(me, frm):
                raise Bad(404, "no_tip")
            if b.get("helped") is False:
                self.helped.discard((g, frm, me))
                self.told.discard((g, frm, me))
            else:
                self.helped.add((g, frm, me))
            return 200, {"ok": True}
        if m == ("DELETE", "log"):  # 3.7.1, D2 (cards.ts deleteLog)
            self.logs[me] = {}
            self.log_cut[me] = (datetime.date.today() - datetime.timedelta(days=8)).isoformat()
            return 200, {"ok": True}
        if method == "DELETE" and parts == ["account", "todos"]:
            doc = self.settings.get(me)
            if doc:
                doc["settings"] = dict(doc["settings"], due_items=[], due_ticks={})
                doc["at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
                doc["rev"] = doc.get("rev", 0) + 1  # 3.8.1
            return 200, {"ok": True}
        if m == ("GET", "log"):
            return 200, {"days": dict(self.logs.get(me) or {})}
        if method == "GET" and parts == ["admin", "field"]:  # 3.9.9
            return self._admin_field(me, query)
        if m == ("DELETE", "account"):
            self._delete_account(me)
            return 200, {"ok": True}
        raise Bad(404, "not_found")

    # -- auth --------------------------------------------------------------
    def _auth(self, method, rest, auth, body):
        what = rest[0] if rest else ""
        if what == "code" and method == "POST":
            email = str(body.get("email") or "").strip().lower()
            if "@" not in email:
                raise Bad(400, "bad_email")
            self.otp[email] = "%06d" % ((len(self.otp) + 1) * 7919 % 1000000)
            return 200, {"ok": True}
        if what == "verify" and method == "POST":
            email = str(body.get("email") or "").strip().lower()
            if self.otp.get(email) is None:
                raise Bad(400, "expired")
            if str(body.get("code")) != self.otp[email]:
                raise Bad(400, "wrong_code")
            del self.otp[email]
            uid = next((u for u, d in self.users.items() if d["email"] == email), None)
            new = uid is None
            if new:
                self._seq += 1
                uid = f"U{self._seq:025d}"
                self.users[uid] = {"email": email, "name": None, "emoji": None, "code": None,
                                   "client_version": None, "tz": None, "rollover": None}
            token = f"tok-{uid}-{len(self.tokens)}".ljust(43, "x")[:43]
            self.tokens[token] = uid
            return 200, {"token": token, "uid": uid, "new": new, "name": self.users[uid]["name"]}
        me = self._me(auth)
        if what == "me" and method == "GET":
            u = self.users[me]
            out = {"uid": me, "email": u["email"], "name": u["name"], "emoji": u["emoji"]}
            return 200, dict(out, admin=True) if me in self.admins else out  # 3.2.1: the site shows Admin
        if what == "link" and method == "POST" and len(rest) == 1:
            token = f"link-{me}-{len(self.links)}".ljust(43, "x")[:43]
            self.links[token] = me
            return 200, {"token": token, "expiresIn": 300}
        if what == "signout" and method == "POST":
            self.tokens = {t: u for t, u in self.tokens.items() if t != auth[7:]}
            return 200, {"ok": True}
        raise Bad(404, "not_found")

    # -- board and sync ------------------------------------------------------
    def _next_cheer(self):
        # the Worker's cheer `at` is in seconds; the fake counts, so two in a second differ
        self._cheer_n = getattr(self, "_cheer_n", 0) + 1
        return self._cheer_n

    def _week_of(self, uid):
        w = self.weeks.get(uid)
        return (json.loads(w[0]), w[1]) if w else (None, "")

    def _plan_stamp(self, me):
        """3.7.3, as planStamp: my follows I can see as they stand, their
        versions and newest posts; and (3.8.1's review) the plans I write or
        co-author, and the plans offered to my squads, by version."""
        rows = [[pid, self.plans[pid]["version"], json.dumps({k: v for k, v in f.items() if k != "progress"}, sort_keys=True),
                 max([x["id"] for x in self.plan_posts.get(pid, [])], default=0)]
                for (pid, uid), f in sorted(self.follows.items()) if uid == me and pid in self.plans and self._sees(self.plans[pid], me)]
        authored = [[pid, p["version"]] for pid, p in sorted(self.plans.items()) if self._writes(p, me)]
        offers = [[pid, p["version"], p["squad"]] for pid, p in sorted(self.plans.items()) if self._offered(pid, p, me)]
        invites = self._plan_invites(me)  # 3.8.1: with none, the stamp is as before
        return hashlib.sha1(json.dumps([rows, authored, offers] + ([invites] if invites else [])).encode()).hexdigest()[:16]

    def _plan_invites(self, me):
        """3.8.1, plans.ts planInvites: plans offered to me (I co-write them),
        then invites to co-write, newest first; at most 10. Who asked: the
        plan's owner, by name and emoji only."""
        def by(p):
            u = self.users.get(p["owner"]) or {}
            return {"name": u.get("name") or "?", "emoji": u.get("emoji") or ""}
        offers = [(pid, q) for pid, q in sorted(self.plans.items())
                  if q.get("handover") == me and q["owner"] and me in (q.get("editors") or ())]
        asked = sorted(((q["invited"][me], pid, q) for pid, q in self.plans.items() if me in (q.get("invited") or {}) and q["owner"]),
                       key=lambda x: (-x[0], x[1]))
        return ([{"id": pid, "name": q["name"], "kind": "owner", "by": by(q)} for pid, q in offers]
                + [{"id": pid, "name": q["name"], "kind": "coauthor", "by": by(q)} for _at, pid, q in asked])[:10]

    def _post_with_save(self, pid, me, body, version):
        """plans.ts postWithSave: a save's line to followers (round five's
        send), {posted: {id, text}}; past five a day {posted: {error}}, the
        save kept all the same. {} with none."""
        if "post" not in body:
            return {}
        text = _one_line(body["post"], 200)
        now = int(time.time())
        if sum(1 for x in self.plan_posts.get(pid, []) if x["at"] > now - 86400) >= 5:
            return {"posted": {"error": "too_many_posts"}}
        self.add_post(pid, me, text)
        self.plan_posts[pid][-1]["withSave"] = True
        self.plan_posts[pid] = sorted(self.plan_posts[pid], key=lambda x: -x["id"])[:50]
        return {"posted": {"id": self._post_n, "text": text}}

    def add_post(self, pid, uid, text):
        """3.7.3, setup helper: an author's post to followers."""
        self._post_n = getattr(self, "_post_n", 0) + 1
        self.plan_posts.setdefault(pid, []).append({"id": self._post_n, "name": (self.users.get(uid) or {}).get("name") or "?",
                                                    "text": text, "withSave": False, "at": int(time.time()), "_uid": uid})

    def _look_of(self, uid):
        """3.8.2: what someone's Pip has on, from their settings, as board.ts
        lookOf takes it: a handful of short names, else None."""
        look = ((self.settings.get(uid) or {}).get("settings") or {}).get("sev_look")
        if (isinstance(look, list) and 0 < len(look) <= 8
                and all(isinstance(x, str) and re.fullmatch(r"[a-z0-9]{2,16}", x) for x in look)):
            return list(look)
        return None

    def _song_of(self, uid):
        """3.9.6: someone's song of the moment, from their settings, as board.ts
        songOf takes it (its own restatement, not songs.clean): title and
        artist, an id, an Apple Music link; the rest when it holds. Else None."""
        v = ((self.settings.get(uid) or {}).get("settings") or {}).get("song")
        if not isinstance(v, dict):
            return None

        def text(x):
            if not isinstance(x, str):
                return None
            x = x.strip()
            return x if x and len(x) <= 120 and not re.search(r"[\x00-\x1f\x7f]", x) else None

        def link(x, host):
            if not isinstance(x, str) or not x or len(x) > 400 or re.search(r"[\x00-\x1f\x7f ]", x):
                return None
            m = re.match(r"^https://([^/?#:@]+)(:443)?([/?#]|$)", x)
            return x if m and re.fullmatch(host, m.group(1).lower()) else None

        hosts = {"url": r"(music|itunes|geo\.music)\.apple\.com", "art": r"([a-z0-9-]+\.)*mzstatic\.com"}
        t, a, url, i = text(v.get("t")), text(v.get("a")), link(v.get("url"), hosts["url"]), v.get("id")
        if not (t and a and url) or isinstance(i, bool) or not isinstance(i, int) or not 0 < i < 2 ** 53:
            return None
        out = {"t": t, "a": a, "id": i, "url": url}
        if text(v.get("al")):
            out["al"] = text(v.get("al"))
        if isinstance(v.get("y"), int) and not isinstance(v.get("y"), bool) and 1900 <= v["y"] <= 2100:
            out["y"] = v["y"]
        if link(v.get("art"), hosts["art"]):
            out["art"] = v["art"]
        if isinstance(v.get("at"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v["at"]):
            out["at"] = v["at"]
        return out

    def _heat_for(self, me, since=""):
        """board.ts heatFor: {uid: {day: level}} for my mutual friends who share a heat map; a day as its
        shade (HEAT_LEVELS), never a count, and only the days they studied."""
        out = {}
        for owner, fid in sorted(self.friends):
            counts = (self.heat.get(fid) or {}).get("counts")
            if owner != me or not self.mutual(me, fid) or not isinstance(counts, dict):
                continue
            days = {}
            for day, n in counts.items():
                lvl = 0
                for start, level in ((1, 1), (10, 2), (50, 3), (150, 4)):
                    if isinstance(n, int) and n >= start:
                        lvl = level
                if lvl and day >= (since or self.heat_from):
                    days[day] = lvl
            out[fid] = days
        return out

    def _board(self, me, with_decks, wk=None, got=None, pv=None, keep=False, same=False, heat=False):
        u = self.users[me]
        if got is not None and int(got or 0) > 0:  # 3.7.2: the last reply's cheers arrived
            for key in [k for k, c in self.cheers.items() if k[0] == me and c["n"] <= int(got)]:
                del self.cheers[key]
        week, at = self._week_of(me)
        friends = []
        for owner, fid in sorted(self.friends):
            if owner != me or fid not in self.users:
                continue
            f = self.users[fid]
            if self.mutual(me, fid):
                fw, fat = self._week_of(fid)
                row = {"uid": fid, "name": f["name"] or "?", "emoji": f["emoji"] or "",
                       "mutual": True, "week": self._week_for(fw, me, {s for (s, u) in self.members if u == me}), "updatedAt": fat}
                # 3.8.1: and their accent, from their settings, when it's one of ours (board.ts)
                accent = ((self.settings.get(fid) or {}).get("settings") or {}).get("accent")
                if isinstance(accent, str) and accent in ACCENTS:
                    row["accent"] = accent
                # 3.8.2: what their Pip has on, as names (board.ts lookOf)
                look = self._look_of(fid)
                if look:
                    row["look"] = look
                song = self._song_of(fid)  # 3.9.6: their song of the moment (board.ts songOf)
                if song:
                    row["song"] = song
                friends.append(row)
            else:
                friends.append({"uid": fid, "name": f["name"] or "?", "emoji": f["emoji"] or "",
                                "mutual": False})
        cheers = []
        for (to, frm), c in sorted(self.cheers.items()):
            if to != me:
                continue
            if self.mutual(me, frm) and not self._muted_by(me, frm):  # 3.8.1: muted, dropped as read
                cheers.append({"from": frm, "name": self.users[frm]["name"] or "?", "emoji": c["emoji"],
                               "note": c.get("note") or "", "luck": bool(c.get("luck")),
                               "guid": c.get("guid") or "", "at": c["at"],
                               **({"doodle": json.loads(json.dumps(c["doodle"]))} if c.get("doodle") else {})})
        mine = [c["n"] for (to, _f), c in self.cheers.items() if to == me]
        if got is None:  # an older add-on: they go as they're read
            for key in [k for k in self.cheers if k[0] == me]:
                del self.cheers[key]
        out = {"cheersAt": max(mine, default=0),"me": {"uid": me, "name": u["name"] or "", "emoji": u["emoji"] or "", "code": u["code"] or "",
                      "week": week, "updatedAt": at},
               "friends": friends, "cheers": cheers, "knocks": self._knocks_of(me),
               "notice": self._notice_for(u.get("client_version")),
               "settingsAt": (self.settings.get(me) or {}).get("at") or ""}
        if self.takes_errs:
            out["errs"] = True  # 3.9.9: a sync may carry error counts
        if getattr(self, "takes_tip_max", True):
            out["tipMax"] = self.TIP_MAX  # 3.11.3: a tip may be a paragraph
        if getattr(self, "takes_ask_sq", True):
            out["askSq"] = True  # 3.11.3: an ask may name one squad of mine
        if getattr(self, "takes_ask_to", True):
            out["askTo"] = self.TRICKY_MAX  # 3.11.0: an ask may name who it's for
        if not keep:  # 3.9.11 (cards.ts thanksFor): who a hook of mine helped, each once
            new = sorted(k for k in self.helped if k[1] == me and k not in self.told)[:50]
            if new:
                self.told.update(new)
                out["thanks"] = [{"guid": g, "by": by} for g, _me, by in new]
        if self._look_of(me):  # 3.8.2: my own look, as my crew sees it (the site's rows draw it)
            out["me"]["look"] = self._look_of(me)
        if self._song_of(me):  # 3.9.6: my song, as my crew sees it
            out["me"]["song"] = self._song_of(me)
        stamp = None
        if pv is not None:  # 3.7.3: the plans again, when their stamp moved
            stamp = self._plan_stamp(me)
            if not with_decks and pv != stamp:
                out.update(self._plans_for_board(me))
            out["pv"] = stamp
        teams = self._teams_for_board(me)  # 3.7.3
        if teams:
            out["teams"] = teams
        if keep:  # 3.8.1: the site's home lists my invites
            out["planInvites"] = self._plan_invites(me)
        if with_decks and (heat == "1" or re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(heat or ""))):
            out["heat"] = self._heat_for(me, "" if heat == "1" else heat)  # 3.11.5: the crew's heat maps as levels (board.ts heatFor)
        if with_decks:
            out["decks"] = self._decks_for(me)
            # 3.1; 3.8.1: same=1 and an unmoved stamp: each plan without its doc
            out.update(self._plans_for_board(me, same and stamp is not None and pv == stamp))
            # 3.6: the week's bingo card, to anyone in a squad (3.7.3: or on a plan's team)
            if wk in self.bingo_cards and (any(u == me for (_s, u) in self.members) or any(u == me for (_p, u) in self.team)):
                out["bingo"] = self.bingo_cards[wk]
            if not keep:  # 3.6: the squads I'm in; 3.11.3: and of each, the members who are my mutual friends
                out["squads"] = [{"id": s, "name": self.squads[s]["name"], "founder": self.squads[s]["founder"],
                                  "crew": sorted(u for (s2, u) in self.members if s2 == s and u != me and self.mutual(me, u))}
                                 for (s, u0) in self.members if u0 == me and s in self.squads]
        return out

    def _notice_for(self, version):
        """3.2.1 (worker/src/notices.ts): the newest notice for this version."""
        ver = lambda v: [int(x) for x in str(v).split(".")]
        for n in reversed(self.notices):
            if not n.get("below") or (version and ver(version) < ver(n["below"])):
                return {"id": n["id"], "text": n["text"], "link": n.get("link")}
        return None

    def _decks_for(self, me):
        return {u: d for u, d in self.decks.items() if u == me or self.mutual(me, u)}

    def _muted_by(self, owner, other):
        """social.ts mutedBy (3.8.1): `other` is in `owner`'s settings' `muted`."""
        muted = ((self.settings.get(owner) or {}).get("settings") or {}).get("muted")
        return isinstance(muted, list) and other in muted

    def _knocks_of(self, me):
        return [{"from": frm, "name": self.users[frm]["name"] or "?", "emoji": self.users[frm]["emoji"] or "",
                 "squad": k.get("squad") or ""}
                for (to, frm), k in sorted(self.knocks.items())
                if to == me and frm in self.users and not self._muted_by(me, frm)]

    TRICKY_MAX = 12  # validate.ts (3.11.0; it was 3)
    TIP_MAX = 400    # validate.ts (3.11.3): a tip on a card

    @staticmethod
    def _week_for(week, reader, squads=()):
        """board.ts's weekFor: an ask sent to one person is handed to that person alone; one sent to a
        squad, to its members (3.11.3)."""
        tricky = (week or {}).get("tricky")
        if not isinstance(tricky, list) or not any(t.get("to") or t.get("sq") for t in tricky):
            return week
        left = [t if not (t.get("to") or t.get("sq")) else dict({k: v for k, v in t.items() if k not in ("to", "sq")}, mine=True)
                for t in tricky if not (t.get("to") or t.get("sq")) or t.get("to") == reader or (t.get("sq") and t["sq"] in squads)]
        out = dict(week)
        if left:
            out["tricky"] = left
        else:
            out.pop("tricky", None)
        return out

    WEEK_KEYS = {"v", "days", "paused", "examDate", "awayFrom", "awayTo", "liveUntil", "tricky", "room", "recap"}
    DAY_KEYS = {"studied", "reviews", "studyTimeMs", "streak", "newCards", "accuracy", "status"}

    def _clean_week(self, w):
        if not isinstance(w, dict) or not set(w) <= self.WEEK_KEYS:
            raise Bad(400, "bad_week")
        days = w.get("days") or {}
        if not isinstance(days, dict) or len(days) > 9:
            raise Bad(400, "bad_week")
        for lb, d in days.items():
            if not DATE_RE.fullmatch(lb) or not isinstance(d, dict) or not set(d) <= self.DAY_KEYS:
                raise Bad(400, "bad_week")
            for k in ("reviews", "studyTimeMs", "streak", "newCards"):
                if k in d and not _is_int(d[k]):
                    raise Bad(400, "bad_week")
            if "accuracy" in d and not (isinstance(d["accuracy"], (int, float)) and 0 <= d["accuracy"] <= 100):
                raise Bad(400, "bad_week")
            if "status" in d and (not isinstance(d["status"], str) or len(d["status"]) > 80):
                raise Bad(400, "bad_week")
        out = dict(w, v=1, days=days, paused=bool(w.get("paused")))
        if "tricky" in w:
            if not isinstance(w["tricky"], list) or len(w["tricky"]) > self.TRICKY_MAX:
                raise Bad(400, "bad_week")
            for t in w["tricky"]:  # 3.11.0: an ask may name who it's for
                if "to" in t and not (isinstance(t["to"], str) and re.fullmatch(r"[0-9A-Za-z_-]{1,40}", t["to"])):
                    raise Bad(400, "bad_week")
                if "sq" in t and (not (isinstance(t["sq"], str) and re.fullmatch(r"[0-9A-Za-z_-]{1,40}", t["sq"])) or "to" in t):
                    raise Bad(400, "bad_week")  # 3.11.3: or one squad, never both
            out["tricky"] = [dict({"guid": t["guid"], "deck": t.get("deck") or "", "at": t["at"]},
                                  **({"q": " ".join(t["q"].split())[:80]} if isinstance(t.get("q"), str) and t["q"].strip() else {}),
                                  **({"to": t["to"]} if "to" in t else {}), **({"sq": t["sq"]} if "sq" in t else {}))
                             for t in w["tricky"]]
        if "recap" in w:
            r = w["recap"]
            if (not isinstance(r, dict) or not isinstance(r.get("name"), str) or not r["name"]
                    or not _is_int(r.get("n"), 1, 200) or not DATE_RE.fullmatch(str(r.get("day")))):
                raise Bad(400, "bad_week")
            out["recap"] = {"name": r["name"][:60], "n": r["n"], "day": r["day"]}
        return out

    ROW_KEYS = {"name", "day", "reviews", "studyTimeMs", "accuracy", "streak", "week", "emoji", "newCards", "play"}

    @staticmethod
    def _clean_play(v):
        """3.6 (validate.ts: play): short ids, whole numbers, wk as yyyyww."""
        if v is None:
            return None
        if not isinstance(v, dict) or len(v) > 24:
            raise Bad(400, "bad_play")
        for k, x in v.items():
            if not re.fullmatch(r"[a-z0-9]{1,8}", k) or not _is_int(x, 0, 2 ** 31 - 1):
                raise Bad(400, "bad_play")
        if not _is_int(v.get("wk"), 200001, 299953):
            raise Bad(400, "bad_play")
        return dict(v)

    def _clean_row(self, r):
        if not isinstance(r, dict) or not set(r) <= self.ROW_KEYS:
            raise Bad(400, "bad_row")
        for k in ("reviews", "studyTimeMs", "streak", "newCards"):
            if r.get(k) is not None and not _is_int(r[k]):
                raise Bad(400, "bad_row")
        if r.get("week") is not None and not _is_int(r["week"], 0, 7):
            raise Bad(400, "bad_row")
        if r.get("accuracy") is not None and not (isinstance(r["accuracy"], (int, float)) and 0 <= r["accuracy"] <= 100):
            raise Bad(400, "bad_row")
        if r.get("day") is not None and not DATE_RE.fullmatch(str(r["day"])):
            raise Bad(400, "bad_row")
        if r.get("emoji") is not None and (not isinstance(r["emoji"], str) or _u16(r["emoji"]) > 16):
            raise Bad(400, "bad_row")
        out = {k: r.get(k) for k in self.ROW_KEYS - {"name"}}
        out["play"] = self._clean_play(r.get("play"))
        return out, r.get("name")

    # ---- 3.9.9: a sync's error counts (worker/src/field.ts) ----
    FIELD_DAYS, FIELD_CODES, FIELD_COUNT, FIELD_KEEP = 7, 50, 9999, 30
    FIELD_CODE = re.compile(r"[a-z0-9_.:-]{1,80}")
    FIELD_VERSION = re.compile(r"\d{1,4}(\.\d{1,4}){0,3}")

    def _errs_part(self, v):
        """field.ts errsPart: every part checked, else bad_errs."""
        def real(d):
            try:
                return DATE_RE.fullmatch(d) and datetime.date.fromisoformat(d)
            except ValueError:
                return False
        if (not isinstance(v, dict) or not set(v) <= {"v", "days"} or not isinstance(v.get("v"), str)
                or not 1 <= len(v["v"]) <= 20 or not self.FIELD_VERSION.fullmatch(v["v"])
                or not isinstance(v.get("days"), dict) or len(v["days"]) > self.FIELD_DAYS):
            raise Bad(400, "bad_errs")
        for day, codes in v["days"].items():
            if (not real(day) or not isinstance(codes, dict) or not 1 <= len(codes) <= self.FIELD_CODES
                    or not all(isinstance(c, str) and self.FIELD_CODE.fullmatch(c) and _is_int(n, 1, self.FIELD_COUNT)
                               for c, n in codes.items())):
                raise Bad(400, "bad_errs")
        return v

    def _anki_today(self, me):
        """util.ts ankiDay for this person's clock (store.today, when a test sets it)."""
        if getattr(self, "today", None):
            return self.today
        u = self.users[me]
        shift = (u.get("tz") or 0) * 60 - (u.get("rollover") or 0) * 3600
        return datetime.datetime.fromtimestamp(time.time() + shift, datetime.timezone.utc).date().isoformat()

    def _field_writes(self, me, e):
        """field.ts errsWrites: n added and one more person a code a day, the days in my last 7."""
        today = datetime.date.fromisoformat(self._anki_today(me))
        lo = (today - datetime.timedelta(days=self.FIELD_DAYS)).isoformat()
        wrote = False
        for day, codes in e["days"].items():
            if not lo <= day <= today.isoformat():
                continue
            for code, n in codes.items():
                row = self.field.setdefault((day, e["v"], code), [0, 0])
                row[0] += n
                row[1] += 1
                self._count("field_errs")
                wrote = True
        return wrote

    def keep_field(self, today=None):
        """Housekeeping's part: what's older than 30 days goes."""
        today = datetime.date.fromisoformat(today or datetime.datetime.now(datetime.timezone.utc).date().isoformat())
        lo = (today - datetime.timedelta(days=self.FIELD_KEEP)).isoformat()
        self.field = {k: v for k, v in self.field.items() if k[0] >= lo}

    def _admin_field(self, me, query):
        """field.ts field: GET /admin/field[?day=], admins only."""
        if me not in self.admins:
            raise Bad(404, "not_found")
        day = query.get("day") or ""
        try:
            real = bool(DATE_RE.fullmatch(day)) and bool(datetime.date.fromisoformat(day))
        except ValueError:
            real = False
        if not real:
            day = (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=1)).isoformat()
        before = (datetime.date.fromisoformat(day) - datetime.timedelta(days=1)).isoformat()
        rows = {}
        wrong = lambda c: not c.startswith(("did:", "use:"))  # noqa: E731 (what gets used isn't what went wrong: /admin/use)
        for (d, v, code), (n, people) in self.field.items():
            if d == day and wrong(code):
                r = rows.setdefault(code, {"code": code, "n": 0, "people": 0, "versions": set()})
                r["n"] += n
                r["people"] += people
                r["versions"].add(v)
        key = lambda v: [int(x) for x in v.split(".")]
        out = sorted(rows.values(), key=lambda r: (-r["n"], r["code"]))[:500]
        for r in out:
            r["versions"] = sorted(r["versions"], key=key, reverse=True)
        had = {code for (d, _v, code) in self.field if d == before and wrong(code)}
        return 200, {"day": day, "before": before, "beforeCodes": len(had), "rows": out,
                     "new": [r["code"] for r in out if r["code"] not in had]}

    def _sync(self, me, body):
        if not set(body) <= {"profile", "week", "decks", "heatmap", "squads", "settings", "plans", "knows", "stuck", "log", "team",
                             "due"} | ({"errs"} if self.takes_errs else set()):
            raise Bad(400, "bad_sync")
        errs = self._errs_part(body["errs"]) if "errs" in body else None
        prof = body.get("profile")
        if prof is not None:
            if "name" in prof and (not isinstance(prof["name"], str) or not prof["name"].strip() or len(prof["name"]) > 60):
                raise Bad(400, "bad_name")
            if prof.get("emoji") not in (None, "") and not _is_emoji(prof["emoji"]):
                raise Bad(400, "bad_emoji")
        week = self._clean_week(body["week"]) if "week" in body else None
        if week is not None:
            # 3.0.1: a flag whose tip is still waiting for me stays down
            # (Dec 2026: an ask for one person or one squad, only for a tip from someone it was handed to)
            tippers = {}
            for (to, frm), c in self.cheers.items():
                if to == me and c.get("guid") and (frm, me) in self.friends:
                    tippers.setdefault(c["guid"], []).append(frm)
            week = self._without_flags(week, set(tippers), lambda t: any(
                self._handed_to(t, by, {sq for (sq, u) in self.members if u == by}) for by in tippers.get(t.get("guid"), ())))
        progress = self._progress_part(body["plans"]) if "plans" in body else None
        knows = self._guids(body["knows"], {"reset", "add", "del"}) if "knows" in body else None
        stuck = body.get("stuck")
        if stuck is not None and (not isinstance(stuck, list) or len(stuck) > 300
                                  or not all(isinstance(g, str) and 0 < len(g) <= 40 for g in stuck)):
            raise Bad(400, "bad_stuck")
        due = body.get("due")  # 3.9.0: the cards due today, asked about once a day
        if due is not None and (not isinstance(due, list) or len(due) > 1000
                                or not all(isinstance(g, str) and 0 < len(g) <= 40 for g in due)):
            raise Bad(400, "bad_due")
        log = body.get("log")
        if log is not None:
            days = log.get("days") if isinstance(log, dict) else None
            if (not isinstance(days, dict) or set(log) != {"days"} or len(days) > 400
                    or not all(DATE_RE.fullmatch(k) and isinstance(v, list) and len(v) == 4
                               and _is_int(v[0], 0, 1440) and _is_int(v[1]) and _is_int(v[2])
                               and (v[3] is None or (isinstance(v[3], (int, float)) and 0 <= v[3] <= 100))
                               for k, v in days.items())):
                raise Bad(400, "bad_log")
        row = names = None
        if "squads" in body:
            row, names = self._clean_row(body["squads"].get("row"))
        wrote = {}
        u = self.users[me]
        if prof is not None:
            changed = False
            for k, key in (("name", "name"), ("emoji", "emoji"), ("clientVersion", "client_version"),
                           ("tz", "tz"), ("rollover", "rollover")):
                if k in prof and u[key] != (prof[k] or None):
                    u[key] = prof[k] or None
                    changed = True
            wrote["profile"] = changed
            self._count("users", changed)
        if week is not None:
            text = json.dumps(week, sort_keys=True)
            wrote["week"] = self.weeks.get(me, ("",))[0] != text
            if wrote["week"]:
                self.weeks[me] = (text, _now())
                self._count("weeks")
        if "decks" in body:
            wrote["decks"] = self.decks.get(me) != body["decks"]
            self.decks[me] = body["decks"]
            self._count("decks", wrote["decks"])
        if "heatmap" in body:
            want = body["heatmap"]
            wrote["heatmap"] = self.heat.get(me) != want
            if want is None:
                self.heat.pop(me, None)
            else:
                self.heat[me] = want
            self._count("heatmaps", wrote["heatmap"])
        if "settings" in body:
            self._put_settings(me, body["settings"])
        if progress is not None:
            # 3.7.6: for plans I follow, sharing or not (kept for my own views), only where it changed
            wrote["plans"] = False
            for pid, units in progress.items():
                f = self.follows.get((pid, me))
                text = json.dumps(units, sort_keys=True)
                # 3.9.5 (the audit's S2): only a plan I may still see
                if f and f["progress"] != text and pid in self.plans and self._sees(self.plans[pid], me):
                    f["progress"] = text
                    wrote["plans"] = True
                    self._count("plan_follows")
        if "team" in body:
            # 3.7.3 (team.ts teamWrites): only rows I hold, only what changed
            t = body["team"]
            if not isinstance(t, dict) or len(t) > 20:
                raise Bad(400, "bad_team")
            wrote["team"] = False
            for pid, x in t.items():
                days_in = x.get("days") or [] if isinstance(x, dict) else None
                if not isinstance(x, dict) or not set(x) <= {"days", "play"} or not isinstance(days_in, list) or len(days_in) > 9 \
                        or not all(DATE_RE.fullmatch(str(d)) for d in days_in):
                    raise Bad(400, "bad_team")
                row = self.team.get((pid, me))
                if row is None:
                    continue
                play = self._clean_play(x.get("play")) if x.get("play") is not None else row["play"]
                days = sorted(set(row["days"]) | set(days_in))[-60:]
                if days != row["days"] or play != row["play"]:
                    row["days"], row["play"] = days, play
                    wrote["team"] = True
                    self._count("plan_team")
        if knows is not None:
            before = set(self.knows)
            if knows.get("reset"):
                self.knows = {k for k in self.knows if k[0] != me}
            self.knows -= {(me, g) for g in knows["del"]}
            self.knows |= {(me, g) for g in knows["add"]}
            wrote["knows"] = bool(knows.get("reset") or knows["del"] or knows["add"])
            self._count("knows", len(self.knows ^ before))
        if log is not None:
            have = dict(self.logs.get(me) or {})
            new = dict(have, **{k: [v[0], v[1], v[2], None if v[3] is None else round(v[3], 1)]
                                for k, v in log["days"].items() if k >= self.log_cut.get(me, "")})
            new = dict(sorted(new.items())[-(15 * 366):])  # 3.7.1: the whole log (cards.ts LOG_KEEP)
            wrote["log"] = new != have
            if wrote["log"]:
                self.logs[me] = new
                self._count("logs")
        if errs is not None:
            wrote["errs"] = self._field_writes(me, errs)  # 3.9.9
        gone = []
        if "squads" in body:
            wrote["squads"] = False
            for sid in body["squads"].get("ids") or []:
                key = (sid, me)
                if key not in self.members:
                    gone.append(sid)  # an update, never an insert
                    continue
                new = dict(self.members[key], **row, name=names or self.members[key]["name"])
                if new != self.members[key]:
                    self.members[key] = new
                    wrote["squads"] = True
                    self._count("members")
        out = {"ok": True, "gone": gone, "wrote": wrote, "logAll": True}
        if me in self.log_cut:
            out["logCut"] = True
        if stuck is not None or due is not None:
            out["cards"] = self._for_stuck(me, list(dict.fromkeys((stuck or []) + (due or []))))
        return 200, out

    def _guids(self, v, keys):
        if not isinstance(v, dict) or not set(v) <= keys:
            raise Bad(400, "bad_knows")
        out = {"reset": v.get("reset") is True}
        for k in ("add", "del"):
            xs = v.get(k) or []
            if not isinstance(xs, list) or len(xs) > 2000 or not all(isinstance(g, str) and 0 < len(g) <= 40 for g in xs):
                raise Bad(400, "bad_knows")
            out[k] = list(dict.fromkeys(xs))
        return out

    def _for_stuck(self, me, stuck):
        """Who among my mutual friends knows each card, and their tips (most helpful first)."""
        out = {}
        for g in stuck:
            knows = sorted(u for (u, gg) in self.knows if gg == g and self.mutual(me, u))[:5]
            tips = [(sum(1 for (hg, tu, _b) in self.helped if hg == g and tu == u), t["at"], u, t)
                    for (gg, u), t in self.tips.items() if gg == g and self.mutual(me, u)]
            tips.sort(key=lambda x: (-x[0], -x[1], x[2]))
            tips = [{"from": u, "text": t["text"], "at": t["at"], "helped": (g, u, me) in self.helped}
                    for _n, _a, u, t in tips[:3]]
            if knows or tips:
                out[g] = {"knows": knows, "tips": tips}
        return out

    def _put_settings(self, me, doc, conditional=False):
        """board.ts putSettings. 3.8.1 (the audit, #2): each save that writes moves
        `rev`; a PUT naming the rev it started from (`base`) is turned away with
        the current doc (409 conflict) when someone saved since. A sync's
        settings, and a PUT without base, win as before."""
        keys = {"v", "at", "settings"} | ({"base"} if conditional else set())
        if not isinstance(doc, dict) or not {"v", "at", "settings"} <= set(doc) <= keys or not isinstance(doc["settings"], dict):
            raise Bad(400, "bad_settings")
        base = doc.get("base")
        if "base" in doc and (not isinstance(base, int) or isinstance(base, bool) or base < 0):
            raise Bad(400, "bad_settings")
        have = self.settings.get(me)
        same = have and (have["v"], have["at"], have["settings"]) == (doc["v"], doc["at"], doc["settings"])
        if have and not same and base is not None and have.get("rev", 0) != base:
            raise Bad(409, "conflict", {**json.loads(json.dumps(have)), "rev": have.get("rev", 0)})
        if not same:
            rev = (have or {}).get("rev", 0) + 1
            self.settings[me] = {"v": doc["v"], "at": doc["at"], "settings": doc["settings"], "rev": rev}
            self._count("settings")
        return 200, {"ok": True, "rev": self.settings[me].get("rev", 0)}

    # -- people ------------------------------------------------------------
    def _friends(self, method, me, rest, body):
        if method == "GET" and not rest:
            return 200, {"code": self.users[me]["code"] or "",
                         "friends": [{"uid": f, "name": self.users[f]["name"] or "?",
                                      "emoji": self.users[f]["emoji"] or "", "mutual": self.mutual(me, f)}
                                     for o, f in sorted(self.friends) if o == me and f in self.users],
                         "knocks": self._knocks_of(me)}
        fid = rest[0] if rest else ""
        if not fid:
            raise Bad(405, "method")  # 3.8.0: PUT /friends {ids}, the 2.x restore, is gone (the path is GET's)
        if method == "PUT":
            if fid == me:
                raise Bad(400, "self")
            if fid not in self.users or not self._connected(me, fid):
                raise Bad(404, "no_user")  # a stranger by uid: as no such account (D5)
            self.friends.add((me, fid))
            self.knocks.pop((me, fid), None)
            f = self.users[fid]
            return 200, {"uid": fid, "name": f["name"] or "?", "emoji": f["emoji"] or "", "mutual": self.mutual(me, fid)}
        if method == "DELETE":
            self.friends.discard((me, fid))
            return 200, {"ok": True}
        raise Bad(405, "method")

    def _codes(self, method, me, rest, body):
        if method == "POST" and not rest:
            # a new code, always drawn (3.8.0: the body is ignored; the 2.x restore once asked for its old one)
            self.new_codes[me] = self.new_codes.get(me, 0) + 1
            if self.new_codes[me] > 20:  # social.ts NEW_CODES_PER_DAY: a click, four rows written
                raise Bad(429, "slow_down")
            n = 0
            code = None
            while code is None:
                n += 1
                cand = f"C{abs(hash((me, n, len(self.codes)))) % 10**5:05d}"
                code = cand if cand not in self.codes else None
            self.codes = {c: u for c, u in self.codes.items() if u != me}
            self.invites = {c: i for c, i in self.invites.items() if i["uid"] != me}
            self.codes[code] = me
            self.users[me]["code"] = code
            return 200, {"code": code}
        if method == "POST" and len(rest) == 2 and rest[1] == "add":
            code = rest[0].upper()
            owner = self.codes.get(code)
            if not owner:
                raise Bad(404, "no_match")
            if owner == me:
                raise Bad(400, "own_code")
            if (me, owner) in self.friends:
                raise Bad(409, "already")
            self.friends.add((me, owner))
            mutual = self.mutual(me, owner)
            if not mutual and not self._muted_by(owner, me):
                self.knocks[(owner, me)] = {"squad": "", "at": _now()}
            o = self.users[owner]
            return 200, {"uid": owner, "name": o["name"] or "?", "emoji": o["emoji"] or "",
                         "mutual": mutual, "knocked": not mutual}
        raise Bad(405, "method")

    def _invites(self, method, me, rest):
        """3.5.0 (worker/src/invites.ts): a one-time invite makes us crew at
        once, both edges; one use."""
        if method == "POST" and not rest:
            code = f"I{len(self.invites):09d}"
            self.invites[code] = {"uid": me, "used_by": None}
            return 200, {"code": code}
        if method == "POST" and len(rest) == 2 and rest[1] == "redeem":
            inv = self.invites.get(rest[0].upper())
            if not inv:
                raise Bad(404, "no_match")
            owner = inv["uid"]
            if owner == me:
                raise Bad(400, "own_code")
            o = self.users[owner]
            info = {"uid": owner, "name": o["name"] or "?", "emoji": o["emoji"] or ""}
            if inv["used_by"] == me:
                return 200, {**info, "mutual": self.mutual(me, owner), "knocked": False}
            if not inv["used_by"]:
                inv["used_by"] = me
                self.friends |= {(me, owner), (owner, me)}
                self.knocks.pop((owner, me), None)
                self.knocks.pop((me, owner), None)
                return 200, {**info, "mutual": True, "knocked": False}
            # used: as their friend code (add, then their Add back)
            self.friends.add((me, owner))
            mutual = self.mutual(me, owner)
            if not mutual and not self._muted_by(owner, me):
                self.knocks[(owner, me)] = {"squad": "", "at": _now()}
            return 200, {**info, "mutual": mutual, "knocked": not mutual}
        raise Bad(405, "method")

    def _cheer(self, me, to, body):
        if not set(body) <= {"emoji", "note", "luck", "guid", "doodle"} or not _is_emoji(body.get("emoji")):
            raise Bad(400, "bad_cheer")
        most = self.TIP_MAX if body.get("guid") else 80  # 3.11.3: a tip on a card may be a paragraph
        if body.get("note") is not None and (not isinstance(body["note"], str) or len(body["note"]) > most):
            raise Bad(400, "bad_note")
        if "luck" in body and not isinstance(body["luck"], bool):
            raise Bad(400, "bad_luck")
        if body.get("guid") is not None and (not isinstance(body["guid"], str) or len(body["guid"]) > 40):
            raise Bad(400, "bad_guid")
        doodle = _doodle(body["doodle"]) if body.get("doodle") is not None else None
        if doodle and (body.get("luck") is True or body.get("guid")):
            raise Bad(400, "bad_doodle")  # 3.9.1: a tip and a good-luck line are words
        if (to, me) not in self.friends:
            raise Bad(403, "not_friends")
        if self._muted_by(to, me):  # 3.8.1: it goes nowhere, and reads as sent
            return 200, {"ok": True}
        if not body.get("guid"):  # 3.7.1: a cheer received counts on my year card, a sender once a day
            day = datetime.date.today().isoformat()
            seen = self.__dict__.setdefault("cheer_days", set())
            if (me, to, day) not in seen:
                seen.add((me, to, day))
                by = self.__dict__.setdefault("cheer_counts", {}).setdefault(to, {})
                by[day[:4]] = by.get(day[:4], 0) + 1
        self.cheers[(to, me)] = {"emoji": body["emoji"], "note": body.get("note"), "luck": body.get("luck") is True,
                                 "guid": body.get("guid"), "doodle": doodle, "at": _now(), "n": self._next_cheer()}
        if body.get("guid") and body.get("note"):  # 3.2: a tip with words stays on its card
            self.tips[(body["guid"], me)] = {"text": " ".join(body["note"].split())[:self.TIP_MAX], "at": len(self.tips) + 1}
            self._count("tips")
        # 3.0.1: a tip from someone the flag was shown to takes it down
        if body.get("guid") and (me, to) in self.friends and to in self.weeks:
            text, at = self.weeks[to]
            mine = {sq for (sq, u) in self.members if u == me}  # an ask for one person or squad: only whom it was handed to
            new = json.dumps(self._without_flags(json.loads(text), {body["guid"]}, lambda t: self._handed_to(t, me, mine)),
                             sort_keys=True)
            if new != text:
                self.weeks[to] = (new, at)  # a tip isn't the owner being active
                self._count("weeks")
        return 200, {"ok": True}

    @staticmethod
    def _handed_to(t, reader, squads):
        """social.ts's handedTo: an ask for everyone, for them, or for a squad they're in."""
        return not (t.get("to") or t.get("sq")) or t.get("to") == reader or bool(t.get("sq") and t["sq"] in squads)

    @staticmethod
    def _without_flags(week, guids, only=None):
        flags = week.get("tricky")
        goes = lambda t: t.get("guid") in guids and (only is None or only(t))  # noqa: E731
        if not isinstance(flags, list) or not any(goes(t) for t in flags):
            return week
        out = dict(week)
        left = [t for t in flags if not goes(t)]
        if left:
            out["tricky"] = left
        else:
            out.pop("tricky")
        return out

    def _report(self, me, body):
        if not isinstance(body, dict) or not set(body) <= {"uid", "reason", "note"}:
            raise Bad(400, "bad_report")
        uid = body.get("uid")
        if not isinstance(uid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", uid):
            raise Bad(404, "no_user")
        if body.get("reason") not in ("cheers", "name", "other"):
            raise Bad(400, "bad_reason")
        note = body.get("note")
        if note is not None and (not isinstance(note, str) or len(note) > 500):
            raise Bad(400, "bad_note")
        if uid == me:
            raise Bad(400, "self")
        if uid not in self.users:
            raise Bad(404, "no_user")
        if sum(1 for r in self.reports if r["reporter"] == me) >= 10:
            raise Bad(429, "slow_down")
        # the Worker keeps it for the admin (3.8.1) and mails it when REPORT_TO is set
        u = self.users[uid]
        c = self.cheers.get((me, uid))
        self.reports.append({"reporter": me, "uid": uid, "name": u["name"] or "?", "emoji": u["emoji"] or "",
                             "reason": body["reason"], "note": " ".join(str(note or "").split()),
                             "cheer": dict(c) if c else None})
        return 200, {"ok": True}

    def _knock(self, method, me, rest, body):
        if method == "GET" and not rest:
            return 200, {"knocks": self._knocks_of(me)}
        to = rest[0] if rest else ""
        if method == "DELETE":
            self.knocks.pop((me, to), None)
            return 200, {"ok": True}
        if method == "POST":
            if set(body) != {"squad"}:
                raise Bad(400, "bad_knock")
            sid = body["squad"]
            if to == me or (sid, me) not in self.members or (sid, to) not in self.members:
                raise Bad(403, "no_squad_in_common")
            # 3.8.1: 60 an hour a sender; never from someone muted; one a day a pair
            sent = self.__dict__.setdefault("knocks_sent", {})
            sent[me] = sent.get(me, 0) + 1
            if sent[me] > 60:
                raise Bad(429, "slow_down")
            if self._muted_by(to, me):
                return 200, {"ok": True}
            pairs = self.__dict__.setdefault("knock_pairs", set())
            if (me, to, datetime.date.today().isoformat()) in pairs:
                return 200, {"ok": True}
            pairs.add((me, to, datetime.date.today().isoformat()))
            self.knocks[(to, me)] = {"squad": sid, "at": _now()}
            return 200, {"ok": True}
        raise Bad(405, "method")

    # -- squads ------------------------------------------------------------
    @staticmethod
    def squad_id(code):
        import hashlib
        code = "".join(ch for ch in code.upper() if ch in SQUAD_ALPHABET)
        return hashlib.sha1(f"due-crew-squad:{code}".encode()).hexdigest()[:24]

    def _join(self, sid, me):
        self.members[(sid, me)] = {"name": self.users[me]["name"] or "?", "joined": len(self.members),
                                   "day": None, "reviews": None, "studyTimeMs": None, "accuracy": None,
                                   "streak": None, "week": None, "emoji": None, "newCards": None, "play": None,
                                   "joined_day": datetime.date.today().isoformat()}

    def _connected(self, a, b):
        """social.ts connected: an edge or a knock either way, a squad or a
        plan in common."""
        if a == b or (a, b) in self.friends or (b, a) in self.friends:
            return True
        if (a, b) in self.knocks or (b, a) in self.knocks:
            return True
        sq = {s for s, u in self.members if u == a}
        if any(s in sq for s, u in self.members if u == b):
            return True

        def plans(uid):
            return ({p for p, v in self.plans.items() if v.get("owner") == uid}
                    | {p for p, u in self.follows if u == uid}
                    | {p for p, v in self.plans.items() if uid in (v.get("editors") or ())})
        return bool(plans(a) & plans(b))

    def _info(self, sid, code=None):
        sq = self.squads[sid]
        out = {"id": sid, "name": sq["name"], "founder": sq["founder"], "open": sq["open"]}
        if code:
            out["code"] = code
        return out

    SQUADS_MAX = 20  # squads.ts SQUADS_MAX (3.9.5, the audit's A2): the squads one person is in
    JOINS_PER_HOUR = 30  # squads.ts JOINS_PER_HOUR: join tries a person, right code or not (the fake keeps no clock)

    def _squads_full(self, me):
        return sum(1 for (_s, u) in self.members if u == me) >= self.SQUADS_MAX

    def _squad(self, method, me, rest, query, body):
        if method == "POST" and len(rest) == 1:
            raise Bad(405, "method")  # the path is GET's and PATCH's (3.8.0: POST /squads/restore is gone)
        if method == "POST" and not rest:
            if set(body) != {"name"} or not str(body["name"]).strip() or len(body["name"].strip()) > 24:
                raise Bad(400, "bad_name")
            if self._squads_full(me):
                raise Bad(409, "too_many_squads")
            n = len(self.squads)
            while True:
                code = "".join(SQUAD_ALPHABET[(n * 7 + i * 13) % 32] for i in range(8))
                sid = self.squad_id(code)
                if sid not in self.squads:
                    break
                n += 1
            self.squads[sid] = {"name": " ".join(body["name"].split()), "founder": me, "open": True}
            self._join(sid, me)
            return 200, self._info(sid, code)
        if method == "GET" and rest == ["peek"]:
            code = "".join(ch for ch in str(query.get("code", "")).upper() if ch in SQUAD_ALPHABET)
            sid = self.squad_id(code)
            if len(code) != 8 or sid not in self.squads:
                raise Bad(404, "no_squad")
            fu = self.users.get(self.squads[sid]["founder"]) or {}
            return 200, dict(self._info(sid, code), founderName=fu.get("name") or "")
        sid = rest[0] if rest else ""
        if sid not in self.squads:
            raise Bad(404, "no_squad")
        sq = self.squads[sid]
        if method == "POST" and rest[1:] == ["join"]:
            tries = self.__dict__.setdefault("join_tries", {})  # 3.9.5 (A2): before the code is looked at
            tries[me] = tries.get(me, 0) + 1
            if tries[me] > self.JOINS_PER_HOUR:
                raise Bad(429, "slow_down")
            # 3.6.2: the code is required and must be this squad's (an id alone isn't a join)
            if not isinstance(body, dict) or not isinstance(body.get("code"), str) or self.squad_id(body["code"]) != sid:
                raise Bad(403, "wrong_code")
            if (sid, me) in self.members:
                return 200, self._info(sid)
            if (sid, me) in self.bans:
                raise Bad(403, "blocked")
            if not sq["open"]:
                raise Bad(403, "locked")
            if self._squads_full(me):
                raise Bad(409, "too_many_squads")
            self._join(sid, me)
            return 200, self._info(sid)
        if method == "GET" and len(rest) == 1:
            if (sid, me) not in self.members:
                raise Bad(403, "not_member")
            rows = sorted(((u, r) for (s2, u), r in self.members.items() if s2 == sid), key=lambda x: x[1]["joined"])
            out = dict(self._info(sid), banned=sorted(u for s2, u in self.bans if s2 == sid) if sq["founder"] == me else [],
                       rows=[dict({k: v for k, v in r.items() if k not in ("joined", "joined_day")}, uid=u, joined=r["joined_day"])
                             for u, r in rows])
            if query.get("wk") in self.bingo_cards:  # 3.6: the week's card with ?wk=
                out["bingo"] = self.bingo_cards[query["wk"]]
            return 200, out
        if method == "PUT" and rest[1:] == ["row"]:
            row, name = self._clean_row(body)
            if (sid, me) not in self.members:
                raise Bad(403, "not_member")
            self.members[(sid, me)].update(row, name=name or self.members[(sid, me)]["name"])
            return 200, {"ok": True}
        if method == "DELETE" and rest[1:2] == ["members"]:
            who = rest[2]
            if who != me and sq["founder"] != me:
                raise Bad(403, "not_founder")
            self.members.pop((sid, who), None)
            return 200, {"ok": True}
        if method == "POST" and rest[1:2] == ["block"]:
            if sq["founder"] != me:
                raise Bad(403, "not_founder")
            self.bans.add((sid, rest[2]))
            self.members.pop((sid, rest[2]), None)
            return 200, {"ok": True}
        if method == "PATCH" and len(rest) == 1:
            if sq["founder"] != me:
                raise Bad(403, "not_founder")
            if "founder" in body:
                if (sid, body["founder"]) not in self.members:
                    raise Bad(403, "not_member")
                sq["founder"] = body["founder"]
            if "open" in body:
                sq["open"] = bool(body["open"])
            return 200, self._info(sid)
        raise Bad(405, "method")

    # -- plans (3.1): worker/src/plans.ts --------------------------------------
    # plans.ts: a plan save's ceilings, by the name a refusal gives each (3.9.9: over, sizeOver,
    # roomFor's plans_full); the suite checks them against plans.ts, as remote.py's and builder.js's
    PLAN_CEILINGS = {"sets": 200, "events": 200, "reviews": 60, "tags": 100, "cards": 50_000, "ids": 50_000,
                     "size": 1536 * 1024, "total": 24 * 1024 * 1024}
    PLAN_SAVES_A_DAY = 500  # planput
    BODY_MAX = 1600 * 1024  # index.ts ANY_BODY_MAX: what the API reads of a body at all
    UNIT_KEYS = {"id", "name", "opens", "due", "lead", "check", "tags", "decks", "cards", "n", "even", "search", "sn", "ids", "nids", "cids", "idn", "for", "notes", "idr", "pn", "todo", "cut", "pl"}
    UNIT_ID = re.compile(r"[a-z0-9]{1,12}")
    FOLLOWS_MAX = 20

    def add_plan(self, owner, name, deck, units, audience="code", squad=None, code=None):
        """Setup helper: a plan as the builder saved it. (id, code)."""
        n = len(self.plans)
        while f"p{n:015d}" in self.plans:  # one taken down leaves a gap
            n += 1
        pid = f"p{n:015d}"
        code = code or "".join(SQUAD_ALPHABET[(len(self.plans) * 5 + i * 7 + 3) % 32] for i in range(8))
        self.plans[pid] = {"code": code, "owner": owner, "name": name, "line": "", "audience": audience,
                           "squad": squad, "doc": self._plan_doc({"deck": deck, "units": units}), "version": 1}
        return pid, code

    def edit_plan(self, pid, units):
        """The author saves new dates on the site: version + 1 (plans.ts put, keepIdr)."""
        p = self.plans[pid]
        p["doc"] = self._keep_idr(self._plan_doc(dict(p["doc"], units=units)), p["doc"])
        p["version"] += 1

    @staticmethod
    def _keep_idr(doc, was):
        """plans.ts keepIdr: what only the author's Anki sends (a date's idr,
        pn, ids, pl) is the stored doc's, never a save's, while what it was
        worked out from is unchanged."""
        old = {u["id"]: u for u in (was or {}).get("units") or []}
        for u in doc["units"]:  # 3.6.5: idr only from the author's Anki, kept while the ids are
            o = old.get(u["id"]) or {}
            u.pop("idr", None)
            u.pop("pn", None)
            u.pop("ids", None)
            if o.get("idr") and o.get("nids") == u.get("nids") and o.get("cids") == u.get("cids"):
                u["idr"] = o["idr"]
            picks = lambda x: [x.get(k) or ([] if k != "opens" else None) for k in ("opens", "tags", "decks", "search", "nids", "cids", "notes")]
            if o.get("pn") and picks(o) == picks(u):
                u["pn"] = o["pn"]
            # 3.3, C5: a date's note ids, as stored, while its tags, subdecks and cuts are what they came from
            came = lambda x: [x.get("tags") or [], x.get("decks") or [], [[c["tag"], c["in"]] for c in x.get("cut") or []]]
            if o.get("ids") and came(o) == came(u):
                u["ids"] = o["ids"]
            u.pop("pl", None)  # 3.8.1: what its picks are, while they're the same picks
            if o.get("pl") and _picks(o) == _picks(u):
                u["pl"] = o["pl"]
        return doc

    # 3.8.1's review: who sees which plan, as plans.ts SEES, authorOnly and forBoard's offers
    def _sees(self, p, me):
        """A plan I follow that I can see: any but a squad's, my own, or one of a squad I'm in."""
        return p["audience"] != "squad" or p["owner"] == me or (p["squad"], me) in self.members

    def _writes(self, p, me):
        """Its owner or a co-author."""
        return p["owner"] == me or me in (p.get("editors") or ())

    def _offered(self, pid, p, me):
        """Offered to a squad I'm in, not mine, not followed yet."""
        return bool(p["squad"]) and (p["squad"], me) in self.members and p["owner"] != me and (pid, me) not in self.follows

    COUNTS_MIN = 3  # plans.ts COUNTS_MIN: a date's counts from three people counted (3.9.5)
    BESIDES_MIN = 2  # plans.ts BESIDES_MIN: and from two besides whoever reads them

    def _still_in(self, pid, uid):
        """plans.ts STILL_IN: on a plan's team and may still see it (an author, a
        co-author who said yes, or a follower of a squad's plan while in the squad)."""
        p = self.plans.get(pid)
        if not p:
            return False
        return (p["owner"] == uid or uid in (p.get("editors") or ())
                or ((pid, uid) in self.follows and (p["audience"] != "squad" or (p["squad"], uid) in self.members)))

    def _counted(self, pid):
        """plans.ts COUNTED (3.9.5, the audit's S1/S2): the follows whose progress
        makes a plan's counts: sharing, on its team, and still in it. {uid: follow}."""
        return {u: g for (pl, u), g in self.follows.items()
                if pl == pid and g.get("share") and g.get("progress") and (pid, u) in self.team and self._still_in(pid, u)}

    def _in_squad(self, pid):
        """plans.ts IN_SQUAD: who's in a plan's squad toward the three, once
        each: a follower whose progress counts, and an author or co-author on
        the team."""
        p = self.plans.get(pid) or {}
        counted = set(self._counted(pid))
        authors = {u for (pl, u) in self.team if pl == pid and (u == p.get("owner") or u in (p.get("editors") or ()))}
        return len(counted | authors)

    def _totals(self, pid, sharing=False):
        """A plan's totals, as plans.ts totals: how many follow, and per date how
        many counted have it done, from COUNTS_MIN in the squad and BESIDES_MIN
        counted besides the reader (sharing: their own is taken as in them;
        3.9.5, plans.ts crewShown; else None). The
        Worker keeps them on the plan's row and counts again at most hourly (and
        at once when someone leaves the counts); the fake counts them live every
        time (what a client sees is the same, only fresher)."""
        rows = [g for (pl, _u), g in self.follows.items() if pl == pid]
        counted = self._counted(pid)
        if self._in_squad(pid) < self.COUNTS_MIN or len(counted) - (1 if sharing else 0) < self.BESIDES_MIN:
            return len(rows), None
        done = {}
        for g in counted.values():
            for unit, (_o, seen, total) in json.loads(g["progress"]).items():
                if total > 0 and seen >= total:
                    done[unit] = done.get(unit, 0) + 1
        return len(rows), done

    @staticmethod
    def _tag_part(name):
        """plans.ts tagPart."""
        s = re.sub(r"\s+", "_", str(name))
        s = re.sub(r'["*\\%]', "", s).replace(":", "-")
        s = re.sub(r"^[_-]+|[_-]+$", "", re.sub(r"_+", "_", s))
        return s or "tag"

    @classmethod
    def _tag_root(cls, name):
        """plans.ts tagRoot."""
        s = re.sub(r"\s+", "_", str(name))
        s = re.sub(r'["*\\%]', "", s).replace(":", "-")
        s = re.sub(r"^[_-]+|[_-]+$", "", re.sub(r"_+", "_", s))
        return re.sub(r"[_-]+$", "", s[:60]) or "plan"

    @staticmethod
    def _root_tries(want, pid):
        """plans.ts rootTries: the one asked for, _2 to _50, then one ending in
        the plan's own id, and the id alone; each fits 60."""
        cut = lambda sfx: (re.sub(r"[_-]+$", "", want[:60 - len(sfx)]) or "plan") + sfx
        return [cut("")] + [cut(f"_{i}") for i in range(2, 51)] + [cut(f"_{pid}"), pid]

    def _plan_tags(self, v, doc, picks):
        """3.8.0, plans.ts planTag and planDoc's tags: {id, name, notes?, tags?,
        decks?, search?, n?}, unique by their Anki name, under `tagroot`."""
        tags = v.get("tags")
        if tags is not None:
            if not isinstance(tags, list):
                raise Bad(400, "plan")
            if len(tags) > self.PLAN_CEILINGS["tags"]:
                raise _over("tags", len(tags), self.PLAN_CEILINGS["tags"])
            out = []
            for t in tags:
                if (not isinstance(t, dict) or not set(t) <= {"id", "name", "notes", "cards", "tags", "decks", "search", "n"}
                        or not self.UNIT_ID.fullmatch(str(t.get("id"))) or not isinstance(t.get("name"), str)
                        or not t["name"].strip() or len(t["name"]) > 40):
                    raise Bad(400, "plan")
                nt = {"id": t["id"], "name": t["name"].strip()}
                for k in ("tags", "decks", "search"):
                    x = t.get(k) or []
                    if not isinstance(x, list) or len(x) > (10 if k == "search" else 50) or not all(isinstance(y, str) and y for y in x):
                        raise Bad(400, "plan")
                    if x:
                        nt[k] = list(dict.fromkeys(x))
                notes = t.get("notes") or []
                if not isinstance(notes, list) or len(notes) > 5000 or not all(isinstance(g, str) and 0 < len(g) <= 40 for g in notes):
                    raise Bad(400, "plan")
                if notes:
                    nt["notes"] = list(dict.fromkeys(notes))
                cards = t.get("cards") or []  # 3.8.1: single cards, guid + card number
                if not isinstance(cards, list) or len(cards) > 5000 or not all(
                        isinstance(c, (list, tuple)) and len(c) == 2 and isinstance(c[0], str) and c[0] and _is_int(c[1], 0, 1000) for c in cards):
                    raise Bad(400, "plan")
                if cards:
                    nt["cards"] = [list(c) for c in dict.fromkeys((c[0], c[1]) for c in cards)]
                if not any(k in nt for k in ("tags", "decks", "search", "notes", "cards")):
                    raise Bad(400, "plan")
                if t.get("n") is not None:
                    if not _is_int(t["n"], 0, 1_000_000):
                        raise Bad(400, "plan")
                    nt["n"] = t["n"]
                out.append(nt)
            if len({t["id"] for t in out}) != len(out) or len({self._tag_part(t["name"]).lower() for t in out}) != len(out):
                raise Bad(400, "plan")
            if out:
                root = v.get("tagroot")
                if not isinstance(root, str) or not 0 < len(root) <= 60 or self._tag_part(root) != root:
                    raise Bad(400, "plan")
                doc["tagroot"], doc["tags"] = root, out
                picks += sum(len(t.get("notes") or []) + len(t.get("cards") or []) for t in out)
        if "tags" not in doc and v.get("tagroot") is not None:
            root = v["tagroot"]
            if not isinstance(root, str) or not 0 < len(root) <= 60 or self._tag_part(root) != root:
                raise Bad(400, "plan")
            doc["tagroot"] = root
        if picks > self.PLAN_CEILINGS["cards"]:
            raise _over("cards", picks, self.PLAN_CEILINGS["cards"])

    def _plan_doc(self, v):
        if not isinstance(v, dict) or not set(v) <= {"deck", "exam", "end", "phases", "pace", "reviews", "units", "events", "every",
                                                      "tags", "tagroot", "deckUrl", "remarks"}:
            raise Bad(400, "plan")
        units = v.get("units")
        if not isinstance(v.get("deck"), str) or not v["deck"] or not isinstance(units, list):
            raise Bad(400, "plan")
        if len(units) > self.PLAN_CEILINGS["sets"]:
            raise _over("sets", len(units), self.PLAN_CEILINGS["sets"])
        out = []
        for u in units:
            if (not isinstance(u, dict) or not set(u) <= self.UNIT_KEYS or not self.UNIT_ID.fullmatch(str(u.get("id")))
                    or u.get("id") == "every"):  # taken: the weekly lines are ticked as pid:every:…
                raise Bad(400, "plan")
            if not DATE_RE.fullmatch(str(u.get("opens"))) or (u.get("due") is not None and (
                    not DATE_RE.fullmatch(str(u["due"])) or u["due"] < u["opens"])):
                raise Bad(400, "plan")
            cards, seen = [], set()
            for c in u.get("cards") or []:
                if not (isinstance(c, (list, tuple)) and len(c) == 2 and isinstance(c[0], str)
                        and _is_int(c[1], 0, 1000)):
                    raise Bad(400, "plan")
                if f"{c[0]}:{c[1]}" not in seen:
                    seen.add(f"{c[0]}:{c[1]}")
                    cards.append([c[0], c[1]])
            nu = {"id": u["id"], "name": " ".join(str(u.get("name") or "").split())[:60] or "?",
                  "opens": u["opens"], "tags": list(dict.fromkeys(u.get("tags") or [])),
                  "decks": list(dict.fromkeys(u.get("decks") or [])), "cards": cards}
            if u.get("due"):
                nu["due"] = u["due"]
            if u.get("todo") is not None:  # Due: a date's lines to tick by hand
                if not isinstance(u["todo"], list) or len(u["todo"]) > 8:
                    raise Bad(400, "plan")
                if u["todo"]:
                    nu["todo"] = [_todo_line(x) for x in u["todo"]]
            if u.get("search"):
                nu["search"] = list(dict.fromkeys(u["search"]))
            if u.get("sn"):
                nu["sn"] = dict(u["sn"])
            if u.get("cut") is not None:  # 3.8.1: a tag kept to a plan tag's cards; its search for older add-ons
                cut, seen = [], set()
                if not isinstance(u["cut"], list) or len(u["cut"]) > 10:
                    raise Bad(400, "plan")
                for c in u["cut"]:
                    if (not isinstance(c, dict) or not set(c) <= {"tag", "in", "q"} or not isinstance(c.get("tag"), str) or not c["tag"]
                            or not self.UNIT_ID.fullmatch(str(c.get("in"))) or c.get("q") not in (nu.get("search") or [])):
                        raise Bad(400, "plan")
                    if (c["tag"], c["in"]) not in seen:
                        seen.add((c["tag"], c["in"]))
                        cut.append({"tag": c["tag"], "in": c["in"], "q": c["q"]})
                if cut:
                    nu["cut"] = cut
            if u.get("ids"):
                nu["ids"] = list(dict.fromkeys(u["ids"]))
            for k in ("nids", "cids"):  # E1
                got = u.get(k)
                if got is None:
                    continue
                if not isinstance(got, list) or len(got) > 5000 or not all(_is_int(x, 1, 2 ** 53) for x in got):
                    raise Bad(400, "plan")
                if got:
                    nu[k] = list(dict.fromkeys(got))
            notes = u.get("notes")  # 3.6.5: notes by guid
            if notes is not None:
                if not isinstance(notes, list) or len(notes) > 5000 or not all(isinstance(g, str) and 0 < len(g) <= 40 for g in notes):
                    raise Bad(400, "plan")
                if notes:
                    nu["notes"] = list(dict.fromkeys(notes))
            idr = u.get("idr")  # 3.6.5: the pasted ids as guid + card number, from the author's Anki
            if idr is not None:
                if not isinstance(idr, list) or len(idr) > 20000 or not all(
                        isinstance(c, (list, tuple)) and len(c) == 2 and isinstance(c[0], str) and _is_int(c[1], 0, 1000) for c in idr):
                    raise Bad(400, "plan")
                if idr and (nu.get("nids") or nu.get("cids")):
                    nu["idr"] = [[c[0], c[1]] for c in idr]
            if u.get("idn") is not None and (nu.get("nids") or nu.get("cids") or nu.get("notes")):
                nu["idn"] = u["idn"]
            pn = u.get("pn")  # 3.6.5, P1
            if pn is not None:
                if not isinstance(pn, list) or len(pn) != 3 or not all(_is_int(x, 0, 1_000_000) for x in pn):
                    raise Bad(400, "plan")
                nu["pn"] = list(pn)
            if u.get("pl") is not None:  # 3.8.1: what its picks are, while it has picks
                pl = _labels(u["pl"])
                if pl is None:
                    raise Bad(400, "plan")
                if pl and any(_picks(nu)):
                    nu["pl"] = pl
            if u.get("for"):
                nu["for"] = u["for"]  # F1
            if u.get("even"):
                if u["even"] is not True or not u.get("due") or u["due"] == u["opens"]:
                    raise Bad(400, "plan")
                nu["even"] = True
            if u.get("check"):
                if not DATE_RE.fullmatch(str(u["check"])) or u["check"] < u["opens"]:
                    raise Bad(400, "plan")
                nu["check"] = u["check"]
            if u.get("n") is not None:
                if not _is_int(u["n"], 0, 1_000_000):
                    raise Bad(400, "plan")
                nu["n"] = u["n"]
            out.append(nu)
        if len({u["id"] for u in out}) != len(out):
            raise Bad(400, "plan")
        out.sort(key=lambda u: u["opens"])
        doc = {"deck": v["deck"], "units": out}
        self._plan_tags(v, doc, sum(len(u["cards"]) + len(u.get("notes") or []) + len(u.get("nids") or []) + len(u.get("cids") or [])
                                    for u in out))
        for k in ("ids", "idr"):  # a date's note ids, its pasted ids' cards: IDS_MAX each, in all
            n = sum(len(u.get(k) or []) for u in out)
            if n > self.PLAN_CEILINGS["ids"]:
                raise _over("ids", n, self.PLAN_CEILINGS["ids"])
        if v.get("reviews") is not None:  # planDoc checks the review days' count before the events
            if not isinstance(v["reviews"], list):
                raise Bad(400, "plan")
            if len(v["reviews"]) > self.PLAN_CEILINGS["reviews"]:
                raise _over("reviews", len(v["reviews"]), self.PLAN_CEILINGS["reviews"])
        ids = {t["id"] for t in doc.get("tags") or []}
        for u in out:  # 3.8.1: a cut whose plan tag went is its whole tag again, its search with it
            if not u.get("cut"):
                continue
            for c in [c for c in u["cut"] if c["in"] not in ids]:
                u["tags"] = list(dict.fromkeys(u["tags"] + [c["tag"]]))
                u["search"] = [q for q in u.get("search") or [] if q != c["q"]]
                (u.get("sn") or {}).pop(c["q"], None)
            u["cut"] = [c for c in u["cut"] if c["in"] in ids]
            for k in ("cut", "search", "sn"):
                if k in u and not u[k]:
                    del u[k]
        if v.get("exam"):
            doc["exam"] = v["exam"]
        evs = v.get("events") or []  # F1
        if not isinstance(evs, list):
            raise Bad(400, "plan")
        if len(evs) > self.PLAN_CEILINGS["events"]:
            raise _over("events", len(evs), self.PLAN_CEILINGS["events"])
        # 3.9.9: an event may be marked the exam (kind: "exam", nothing else); the Worker's own check
        if not all(isinstance(e, dict) and set(e) <= {"id", "day", "name", "kind"} and e.get("id")
                   and e.get("kind", "exam") == "exam"
                   and DATE_RE.fullmatch(str(e.get("day") or "")) and str(e.get("name") or "").strip() for e in evs):
            raise Bad(400, "plan")
        if evs:
            doc["events"] = sorted((dict(e) for e in evs), key=lambda e: e["day"])
        ev_ids = {e["id"] for e in evs}
        for u in out:
            if u.get("for") and u["for"] not in ev_ids:
                del u["for"]
        if v.get("end"):
            doc["end"] = v["end"]
        if v.get("deckUrl") not in (None, ""):  # 3.8.1: where to get the deck
            if not isinstance(v["deckUrl"], str) or _js_len(v["deckUrl"]) > 300 or not DECK_URL_RE.fullmatch(v["deckUrl"]):
                raise Bad(400, "plan")
            doc["deckUrl"] = v["deckUrl"]
        if v.get("remarks") is not None:  # 3.8.1: the authors' notes on a tag or a card
            if not isinstance(v["remarks"], list) or len(v["remarks"]) > 300:
                raise Bad(400, "plan")
            rs = [_remark(r) for r in v["remarks"]]
            if len({r["id"] for r in rs}) != len(rs):
                raise Bad(400, "plan")
            if rs:
                doc["remarks"] = rs
        every = v.get("every")  # 3.8.0: lines every week, on their weekdays (plans.ts todoLine)
        if every is not None:
            if not isinstance(every, list) or len(every) > 6:
                raise Bad(400, "plan")
            lines = [_todo_line(x, True) for x in every]
            if lines:
                doc["every"] = lines
        if v.get("reviews"):
            ids = {u["id"] for u in out}
            if not all(isinstance(r, dict) and r.get("from") in ids and r.get("to") in ids for r in v["reviews"]):
                raise Bad(400, "plan")
            doc["reviews"] = [dict(r) for r in v["reviews"]]
        if v.get("pace") is not None:
            pc = v["pace"]
            if (not isinstance(pc, dict) or not set(pc) <= {"mode", "days", "daily", "cover"}
                    or pc.get("mode") not in ("end", "daily", "placed")
                    or not isinstance(pc.get("days"), list) or len(pc["days"]) != 7
                    or not all(x in (0, 1) and not isinstance(x, bool) for x in pc["days"]) or not any(pc["days"])
                    or (pc.get("daily") is not None and not _is_int(pc["daily"], 1, 5000))
                    or not isinstance(pc.get("cover") or [], list) or len(pc.get("cover") or []) > 500):
                raise Bad(400, "plan")
            doc["pace"] = {k: pc[k] for k in ("mode", "days", "daily", "cover") if pc.get(k) is not None}
        ph = v.get("phases") or {}
        if ph.get("catchup") or ph.get("taper"):
            if ph.get("taper") and not v.get("end"):
                raise Bad(400, "plan")
            doc["phases"] = {"catchup": int(ph.get("catchup") or 0), "taper": int(ph.get("taper") or 0)}
        size = _js_len(json.dumps(doc, separators=(",", ":"), ensure_ascii=False))  # JSON.stringify(out).length
        if size > self.PLAN_CEILINGS["size"]:
            raise _over("size", size, self.PLAN_CEILINGS["size"])
        return doc

    def _plan_bytes(self, owner):
        """plans.ts ownerBytes: what an owner's plans keep, their docs and the copies Undo holds (SQLite's LENGTH)."""
        size = lambda d: len(json.dumps(d, separators=(",", ":"), ensure_ascii=False))
        return sum(size(p["doc"]) + (size(self.plan_prev[pid]) if self.plan_prev.get(pid) is not None else 0)
                   for pid, p in self.plans.items() if p["owner"] == owner)

    def _plan_save_counted(self, me):
        """plans.ts limitOrThrow(planput): a person's saves, PLAN_SAVES_A_DAY a day."""
        k = (me, datetime.date.today().isoformat())
        self.plan_saves[k] = self.plan_saves.get(k, 0) + 1
        if self.plan_saves[k] > self.PLAN_SAVES_A_DAY:
            raise Bad(429, "slow_down", {"retryAfter": 86400})

    def _may_read(self, p, pid, me, code=None):
        """The author, a follower, or whoever may follow it."""
        if p["owner"] == me or (pid, me) in self.follows:
            return True
        if me in (p.get("editors") or ()) or me in (p.get("invited") or {}):  # 3.8.1: an invitee may look first
            return True
        member = bool(p["squad"]) and (p["squad"], me) in self.members
        if p["audience"] == "squad":
            return member
        return (bool(code) and code == p["code"]) or member

    def _plan_view(self, pid, me):
        p = self.plans[pid]
        f = self.follows.get((pid, me))
        role = ("owner" if p["owner"] == me else "editor" if me in (p.get("editors") or ())
                else "follower" if f else "reader")  # plans.ts shape
        out = {"id": pid, "role": role, "name": p["name"], "line": p["line"], "owner": p["owner"],
               "ownerName": (self.users.get(p["owner"]) or {}).get("name") or "?", "audience": p["audience"],
               "squad": p["squad"], "version": p["version"], "doc": json.loads(json.dumps(p["doc"])),
               "followers": self._totals(pid)[0]}
        if p["owner"] == me:
            out["code"] = p["code"]
        if f:
            out["following"] = {"share": f["share"], "paused": f["paused"], "sched": f.get("sched"),
                                **({"own": f["own"]} if f.get("own") else {})}  # 3.8.0: at my own pace
        # 3.8.1: its co-authors; its authors also see the invites (pending) and whom it's offered to
        def ed(u):
            x = self.users.get(u) or {}
            return {"uid": u, "name": x.get("name") or "?", "emoji": x.get("emoji") or ""}
        authors = role in ("owner", "editor")
        out["library"] = p.get("listed") == 1  # 3.5, B; its authors see the switch's state (and the admin's note)
        if authors:
            out["listed"] = p.get("listed", 0)
            if p.get("listed") == -1:
                out["listedNote"] = p.get("listedNote", "")
        if p.get("basedOn"):
            out["basedOn"] = p["basedOn"]
        out["editors"] = [ed(u) for u in sorted(p.get("editors") or ()) if u in self.users] + (
            [dict(ed(u), pending=True) for u, _at in sorted((p.get("invited") or {}).items(), key=lambda x: x[1]) if u in self.users]
            if authors else [])
        if authors and p.get("handover"):
            out["handover"] = p["handover"]
        return out

    @staticmethod
    def _norm(code):
        return "".join(ch for ch in str(code or "").upper() if ch in SQUAD_ALPHABET)

    def _by_code(self, code):
        return next((pid for pid, p in self.plans.items() if p["code"] == code), None)

    def _plans(self, method, me, rest, query, body):
        if rest == ["trees"] and method == "PUT":
            if not isinstance(body.get("deck"), str) or not body["deck"]:
                raise Bad(400, "plan")
            def nested(v, prefix=0):
                for x in v:
                    if not (isinstance(x, list) and len(x) in (2, 3) and isinstance(x[0], str) and x[0]
                            and "::" not in x[0] and _is_int(x[1])):
                        raise Bad(400, "tree")
                    ln = prefix + (2 if prefix else 0) + len(x[0])
                    if ln > 200:
                        raise Bad(400, "tree")
                    if len(x) == 3:
                        nested(x[2], ln)
            for k in ("tags", "decks"):
                if body.get("v") == 2:
                    nested(body.get(k) or [])
                    continue
                for x in body.get(k) or []:
                    if not (isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and _is_int(x[1])):
                        raise Bad(400, "tree")
            doc = {"tags": body.get("tags") or [], "decks": body.get("decks") or []}
            if body.get("v") == 2:
                doc["v"] = 2
            if self.plan_trees.get((me, body["deck"])) != doc:
                self.plan_trees[(me, body["deck"])] = doc
                self._count("plan_trees")
            return 200, {"ok": True}
        if rest == ["mine"] and method == "GET":
            # plans.ts mine: mine, co-authored, and followed while I can see them (FOLLOWED)
            ids = [pid for pid, p in self.plans.items()
                   if self._writes(p, me) or ((pid, me) in self.follows and self._sees(p, me))]
            out = [self._plan_view(pid, me) for pid in ids]
            for v in out:  # plans.ts mine: json_remove(unit, '$.ids', '$.cards'), a lean list
                v["doc"]["units"] = [{k: x for k, x in u.items() if k not in ("ids", "cards")} for u in v["doc"].get("units") or []]
            return 200, {"plans": out}
        if rest == ["peek"] and method == "GET":
            code = self._norm(query.get("code"))
            pid = self._by_code(code) if len(code) == 8 else None
            if not pid or not self._may_read(self.plans[pid], pid, me, code):
                raise Bad(404, "no_plan")
            return 200, self._plan_view(pid, me)
        if rest == ["follow"] and method == "POST":
            if not isinstance(body.get("code"), str):
                raise Bad(400, "code")
            code = self._norm(body["code"])
            pid = self._by_code(code)
            if not pid or not self._may_read(self.plans[pid], pid, me, code):
                raise Bad(404, "no_plan")
            old = self.follows.get((pid, me))
            if not old:
                # plans.ts follow: 20 that I can see (a squad's plan I left is kept, hidden), 100 kept in all
                mine = [q for (q, u) in self.follows if u == me and q in self.plans]
                if (sum(1 for q in mine if self._sees(self.plans[q], me)) >= self.FOLLOWS_MAX
                        or len(mine) >= self.FOLLOWS_MAX * 5):
                    raise Bad(409, "too_many_plans")
            sched = self._sched(body["sched"]) if "sched" in body else (old or {}).get("sched")
            if body.get("own") not in (None, "ready", "next"):  # 3.8.0: at my own pace
                raise Bad(400, "follow")
            own = body["own"] if "own" in body else (old or {}).get("own")
            self.follows[(pid, me)] = {"share": bool(old and old["share"]), "paused": False,
                                       "progress": old["progress"] if old else None, "sched": sched,
                                       "teamAsk": bool(old and old.get("teamAsk")), **({"own": own} if own else {})}
            self._count("plan_follows")
            if body.get("team") is True:  # 3.7.6: following onto its team; share alone does nothing now
                self._join_team(pid, me)
            return 200, self._plan_view(pid, me)
        if not rest and method == "POST":
            # plans.ts create: a new plan, no units yet; I'm its author (PLANS_MAX of my own)
            name = " ".join(str(body.get("name") or "").split())[:60]
            if not name:
                raise Bad(400, "bad_name")
            if sum(1 for q in self.plans.values() if q["owner"] == me) >= 50:
                raise Bad(409, "too_many_plans")
            pid, _code = self.add_plan(me, name, str(body.get("deck") or ""), [])
            self.plans[pid]["line"] = " ".join(str(body.get("line") or "").split())[:120]
            self._count("plans")
            return 200, self._plan_view(pid, me)
        pid = rest[0] if rest else ""
        if rest[1:] == ["follow"] and method == "DELETE":
            self.follows.pop((pid, me), None)  # stopping: my progress goes with it
            self.team.pop((pid, me), None)  # 3.7.3: and my place on its team
            return 200, {"ok": True}
        if pid not in self.plans:
            raise Bad(404, "no_plan")
        p = self.plans[pid]
        if rest[1:] == ["editors"] and method == "POST":  # plans.ts addEditor: 3.8.1, an invite until a yes
            if p["owner"] != me:
                raise Bad(403, "not_author")
            uid = body.get("uid")
            if not isinstance(uid, str) or not uid or uid == me:
                raise Bad(400, "bad_editor")
            if not self.mutual(me, uid):
                raise Bad(403, "not_crew")
            eds, asked = set(p.get("editors") or ()), p.setdefault("invited", {})
            if len(eds) + len(asked) >= 10:
                raise Bad(409, "too_many_editors")
            if uid not in eds and uid not in asked:
                self._invite_n = getattr(self, "_invite_n", 0) + 1
                asked[uid] = self._invite_n
                self._count("plan_editors")
            return 200, self._plan_view(pid, me)
        if len(rest) == 3 and rest[1] == "editors" and method == "DELETE":  # the owner removes or takes back; anyone leaves
            uid = rest[2]
            if p["owner"] != me and uid != me:
                raise Bad(403, "not_owner")
            p["editors"] = set(p.get("editors") or ()) - {uid}
            (p.get("invited") or {}).pop(uid, None)
            if p.get("handover") == uid:
                p["handover"] = None
            return 200, {"ok": True}
        if rest[1:] == ["owner"] and method == "POST":  # 3.8.1: plans.ts offerPlan
            if p["owner"] != me:
                raise Bad(403, "not_author")
            to = body.get("uid")
            if set(body) != {"uid"} or (to is not None and not (isinstance(to, str) and to)):
                raise Bad(400, "bad_owner")
            if to is not None and to not in (p.get("editors") or ()):
                raise Bad(400, "not_coauthor")
            if to != p.get("handover"):
                p["handover"] = to
                self._count("plans")
            return 200, self._plan_view(pid, me)
        if rest[1:] == ["invite"] and method == "POST":  # 3.8.1: plans.ts answerInvite
            kind = body.get("kind")  # which question it answers, as the board showed it
            if not set(body) <= {"yes", "kind"} or not isinstance(body.get("yes"), bool) or kind not in (None, "coauthor", "owner"):
                raise Bad(400, "bad_invite")
            eds, asked = set(p.get("editors") or ()), p.setdefault("invited", {})
            if kind != "coauthor" and me in eds and p.get("handover") == me and p["owner"]:
                if body["yes"]:  # mine now; its owner a co-author; code, tag root, followers stay
                    if sum(1 for q in self.plans.values() if q["owner"] == me) >= 50:
                        raise Bad(409, "too_many_plans")
                    if p.get("listed") and sum(1 for q in self.plans.values() if q["owner"] == me and q.get("listed")) >= 20:
                        raise Bad(409, "too_many_listed")
                    p["editors"] = (eds - {me}) | {p["owner"]}
                    p["owner"] = me
                    p["invited"] = {}  # the old owner's invites go with them
                p["handover"] = None
                self._count("plans")
            elif kind != "owner" and me in asked:
                del asked[me]
                if body["yes"]:
                    p["editors"] = eds | {me}
                self._count("plan_editors")
            else:
                raise Bad(404, "no_invite")
            return 200, self._plan_view(pid, me)
        if rest[1:] == ["remarks"] and method == "POST":  # 3.8.1: plans.ts remarks, a note from Anki's Browse
            if not self._writes(p, me):
                raise Bad(403, "not_author")
            if len(body) != 1 or next(iter(body)) not in ("add", "remove"):
                raise Bad(400, "bad_remark")
            doc = json.loads(json.dumps(p["doc"]))
            rs = doc.get("remarks") or []
            target = lambda r: ("tag", r["tag"].lower()) if "tag" in r else ("card", tuple(r["card"]))
            if "add" in body:
                a = body["add"]
                if not isinstance(a, dict) or "id" in a:
                    raise Bad(400, "bad_remark")
                r = _remark(dict(a, id="new"))
                had = next((x for x in rs if target(x) == target(r)), None)
                if had:  # one note there: a second changes its text
                    had["text"] = r["text"]
                else:
                    if len(rs) >= 300:
                        raise Bad(409, "too_many_remarks")
                    self._remark_n = getattr(self, "_remark_n", 0) + 1
                    rs.append(dict(r, id=f"m{self._remark_n:07d}"))
            else:
                if not isinstance(body["remove"], str) or not UNIT_ID_RE.fullmatch(body["remove"]):
                    raise Bad(400, "bad_remark")
                rs = [x for x in rs if x["id"] != body["remove"]]
            if rs:
                doc["remarks"] = rs
            else:
                doc.pop("remarks", None)
            clean = self._plan_doc(doc)
            if clean != p["doc"]:
                p["doc"] = clean
                p["version"] += 1
                self._count("plans")
            return 200, self._plan_view(pid, me)
        if rest[1:] == ["follow"] and method == "PATCH":
            if not set(body) <= {"share", "paused", "sched", "early", "shift", "until", "since", "skipped", "moved", "own"} or (
                    body.get("own") not in (None, "ready", "next")) or (
                    "early" in body and not _is_int(body["early"], 0, 7)) or (
                    "shift" in body and not _is_int(body["shift"], 0, 365)) or any(
                    body.get(k) is not None and not DATE_RE.fullmatch(str(body[k])) for k in ("until", "since") if k in body) or (
                    "skipped" in body and not (isinstance(body["skipped"], list) and len(body["skipped"]) <= 200
                                               and all(isinstance(u, str) and u for u in body["skipped"]))) or (
                    "moved" in body and not (isinstance(body["moved"], dict)
                                             and all(_is_int(n, 1, 365) for n in body["moved"].values()))):
                raise Bad(400, "follow")
            f = self.follows.get((pid, me))
            if not f:
                raise Bad(404, "not_following")
            if isinstance(body.get("share"), bool) and body["share"] != f["share"]:  # 3.7.6: the team
                (self._join_team if body["share"] else self._leave_team)(pid, me)
            share = f["share"]
            paused = body["paused"] if isinstance(body.get("paused"), bool) else f["paused"]
            sched = self._sched(body["sched"]) if "sched" in body else f.get("sched")
            early = body["early"] if "early" in body else f.get("early", 0)
            if (paused, sched, early) != (f["paused"], f.get("sched"), f.get("early", 0)):
                f.update(paused=paused, sched=sched, early=early)
                self._count("plan_follows")
            for k in ("shift", "until", "since"):  # G3, G4: my own days
                if k in body and body[k] != f.get(k):
                    f[k] = body[k]
                    self._count("plan_follows")
            if "skipped" in body and list(dict.fromkeys(body["skipped"])) != f.get("skipped", []):
                f["skipped"] = list(dict.fromkeys(body["skipped"]))
                self._count("plan_follows")
            if "moved" in body and dict(body["moved"]) != f.get("moved", {}):  # 3.7.6
                f["moved"] = dict(body["moved"])
                self._count("plan_follows")
            if "own" in body and body["own"] != f.get("own"):  # 3.8.0
                f["own"] = body["own"]
                self._count("plan_follows")
            return 200, {"share": share, "paused": paused, "sched": sched, "early": early,
                         "shift": f.get("shift", 0), "until": f.get("until"), "since": f.get("since"), "skipped": f.get("skipped", []),
                         "moved": f.get("moved", {}), **({"own": f["own"]} if f.get("own") else {})}
        if rest[1:] == ["ids"] and method == "PUT":
            if not self._writes(p, me):  # plans.ts authorOnly: the owner or a co-author
                raise Bad(403, "not_author")
            doc = json.loads(json.dumps(p["doc"]))
            for uid, v in (body.get("counts") or {}).items():
                u = next((x for x in doc["units"] if x["id"] == uid), None)
                if u:
                    sn = {q: n for q, n in v.items() if q in (u.get("search") or [])}
                    if sn:
                        u["sn"] = dict(u.get("sn") or {}, **sn)
                    if "#ids" in v and (u.get("nids") or u.get("cids") or u.get("notes")):
                        u["idn"] = v["#ids"]  # E1
                    pn = v.get("#pn")  # 3.6.5, P1
                    if isinstance(pn, list) and len(pn) == 3 and all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 1_000_000 for x in pn):
                        u["pn"] = list(pn)
                    pl = _labels(v["#lbl"]) if "#lbl" in v else None  # 3.8.1: what its picks are; anything else skipped
                    if pl is not None and any(_picks(u)):
                        if pl:
                            u["pl"] = pl
                        else:
                            u.pop("pl", None)
            for uid, (nids, cids, refs) in (body.get("refs") or {}).items():  # 3.6.5
                u = next((x for x in doc["units"] if x["id"] == uid), None)
                if u and (u.get("nids") or []) == nids and (u.get("cids") or []) == cids:
                    if refs:
                        u["idr"] = [list(r) for r in refs]
                    else:
                        u.pop("idr", None)
            for uid, v in (body.get("units") or {}).items():
                if not isinstance(v, list) or len(v) not in (3, 4):
                    raise Bad(400, "ids")
                tags, decks, ids = v[:3]
                u = next((x for x in doc["units"] if x["id"] == uid), None)
                cut = [[c["tag"], c["in"]] for c in (u or {}).get("cut") or []]
                if u and u["tags"] == tags and u["decks"] == decks and (len(v) == 3 or v[3] == cut):  # 3.8.1: and its cuts
                    if ids:
                        u["ids"] = list(ids)
                    else:
                        u.pop("ids", None)
            clean = self._plan_doc(doc)
            if clean != p["doc"]:
                p["doc"] = clean
                p["version"] += 1
                self._count("plans")
            return 200, {"version": p["version"]}
        if rest[1:] == ["tags"] and method == "POST":  # 3.8.0: plans.ts tagNotes
            if p["owner"] != me and me not in (p.get("editors") or ()):
                raise Bad(403, "not_author")
            name, add, remove = body.get("name"), body.get("add") or [], body.get("remove") or []
            if (not set(body) <= {"name", "add", "remove", "n"} or not isinstance(name, str) or not name.strip()
                    or len(name) > 40 or not isinstance(add, list) or not isinstance(remove, list)
                    or len(add) > 5000 or len(remove) > 5000
                    or not all(isinstance(g, str) and 0 < len(g) <= 40 for g in add + remove) or not (add or remove)
                    or (body.get("n") is not None and not _is_int(body["n"], 0, 1_000_000))):
                raise Bad(400, "bad_tag")
            doc = json.loads(json.dumps(p["doc"]))
            tags = doc.get("tags") or []
            t = next((x for x in tags if self._tag_part(x["name"]).lower() == self._tag_part(name.strip()).lower()), None)
            if t is None:
                if not add:
                    raise Bad(404, "no_tag")
                t = {"id": f"t{len(tags):07d}", "name": name.strip(), "notes": []}
                tags.append(t)
            had = list(t.get("notes") or [])
            notes = [g for g in dict.fromkeys(had + list(add)) if g not in set(remove)]
            if len(notes) > 5000:
                raise Bad(400, "too_many")
            if notes:
                t["notes"] = notes
            else:
                t.pop("notes", None)
            if t.get("cards"):  # 3.8.1: a note taken off takes its single cards
                t["cards"] = [c for c in t["cards"] if c[0] not in set(remove)]
                if not t["cards"]:
                    del t["cards"]
            if body.get("n") is not None:
                t["n"] = body["n"]
            doc["tags"] = [x for x in tags if any(x.get(k) for k in ("notes", "cards", "tags", "decks", "search"))]
            if not doc["tags"]:
                doc.pop("tags")
            if not doc.get("tagroot"):
                # plans.ts rooted: a plan's root is its own (case aside), else the first of rootTries free
                taken = {str(q["doc"].get("tagroot") or "").lower() for k, q in self.plans.items() if k != pid}
                root = next((r for r in self._root_tries(self._tag_root(p["name"]), pid) if r.lower() not in taken), None)
                if root is None:
                    raise Bad(503, "try_again")
                doc["tagroot"] = root
            clean = self._plan_doc(doc)
            if clean != p["doc"]:
                p["doc"] = clean
                p["version"] += 1
                self._count("plans")
            return 200, self._plan_view(pid, me)
        if rest[1:] == ["cards"] and method == "POST":
            if not self._writes(p, me):  # plans.ts authorOnly: the owner or a co-author
                raise Bad(403, "not_author")
            search = body.get("search")
            cards = [] if search else body.get("cards")
            if search is not None and (not isinstance(search, str) or not search or not _is_int(body.get("n"), 0, 10 ** 6)):
                raise Bad(400, "cards")
            if not search and (not isinstance(cards, list) or not cards):
                raise Bad(400, "cards")
            doc = json.loads(json.dumps(p["doc"]))
            if "unit" in body:
                u = next((x for x in doc["units"] if x["id"] == body["unit"]), None)
                if not u:
                    raise Bad(404, "no_unit")
            else:
                if not DATE_RE.fullmatch(str(body.get("opens"))):
                    raise Bad(400, "opens")
                u = {"id": f"n{len(doc['units']):07d}", "name": body.get("name") or f"Cards · {body['opens']}",
                     "opens": body["opens"], "tags": [], "decks": [], "cards": []}
                doc["units"].append(u)
            u["cards"] = u["cards"] + list(cards)
            if search:
                u["search"] = list(dict.fromkeys((u.get("search") or []) + [search]))
                u["sn"] = dict(u.get("sn") or {}, **{search: body["n"]})
            clean = self._plan_doc(doc)
            old = {x["id"]: x for x in p["doc"]["units"]}
            for x in clean["units"]:  # 3.8.1: picks changed, pl goes (plans.ts stalePl)
                if x.get("pl") and (x["id"] not in old or _picks(old[x["id"]]) != _picks(x)):
                    del x["pl"]
            if clean != p["doc"]:
                p["doc"] = clean
                p["version"] += 1
                self._count("plans")
            return 200, self._plan_view(pid, me)
        if rest[1:] == ["progress"] and method == "GET":  # plans.ts progress: its squad's counts a date, for its authors
            if not self._writes(p, me):
                raise Bad(403, "not_author")
            sharing = self._counted(pid)  # 3.9.5: who counts, and no date's counts under three in the squad
            in_squad = self._in_squad(pid)
            others = sum(1 for u in sharing if u != me)  # nor under two besides me
            units = ({u["id"]: {"opened": 0, "done": 0} for u in p["doc"].get("units") or []}
                     if in_squad >= self.COUNTS_MIN and others >= self.BESIDES_MIN else {})
            for g in sharing.values() if units else ():
                for uid, (opened, seen, total) in json.loads(g["progress"]).items():
                    if uid in units:
                        units[uid]["opened"] += opened > 0
                        units[uid]["done"] += total > 0 and seen >= total
            return 200, {"followers": sum(1 for (pl, _u) in self.follows if pl == pid), "sharing": len(sharing),
                         "inSquad": in_squad, "others": others, "units": units}
        if rest[1:] == ["listed"] and method == "PUT":  # library.ts setListed: the owner's switch
            if p["owner"] != me:
                raise Bad(403, "not_owner")
            if not isinstance(body.get("listed"), bool) or set(body) != {"listed"}:
                raise Bad(400, "bad_listed")
            if p.get("listed") == -1:
                raise Bad(403, "taken_out")
            if not body["listed"]:
                if p.get("listed") == 1:
                    p["listed"] = 0
            elif p.get("listed") != 1:
                if p["audience"] != "code":
                    raise Bad(409, "squad_plan")
                if not (p["doc"].get("units") or []):
                    raise Bad(409, "no_dates")
                if sum(1 for q in self.plans.values() if q["owner"] == me and q.get("listed") == 1) >= 20:
                    raise Bad(409, "too_many_listed")
                p["listed"] = 1
            return 200, self._plan_view(pid, me)
        if rest[1:] == ["copy"] and method == "POST":  # library.ts copy: a plan of my own, its first date on start
            if not (self._writes(p, me) or (p.get("listed") == 1 and p["audience"] == "code")):
                raise Bad(404, "no_plan")
            if not DATE_RE.fullmatch(str(body.get("start") or "")) or set(body) != {"start"}:
                raise Bad(400, "bad_start")
            if sum(1 for q in self.plans.values() if q["owner"] == me) >= 50:
                raise Bad(409, "too_many_plans")
            doc = p["doc"]
            firsts = sorted([u["opens"] for u in doc.get("units") or []] + [e["day"] for e in doc.get("events") or []])
            n = (datetime.date.fromisoformat(body["start"]) - datetime.date.fromisoformat(firsts[0])).days if firsts else 0

            def later(d):
                return (datetime.date.fromisoformat(d) + datetime.timedelta(days=n)).isoformat()
            new = json.loads(json.dumps(doc))
            for u in new.get("units") or []:
                for k in ("opens", "due", "check"):
                    if u.get(k):
                        u[k] = later(u[k])
            for x in (new.get("reviews") or []) + (new.get("events") or []):
                x["day"] = later(x["day"])
            if new.get("end"):
                new["end"] = later(new["end"])
            name = f"{p['name']} (copy)"[:60] if p["owner"] == me else p["name"]
            nid, _code = self.add_plan(me, name, new.get("deck") or "", [])
            self.plans[nid].update(doc=new, line=p["line"])
            if p["owner"] != me:
                self.plans[nid]["basedOn"] = {"id": pid, "name": p["name"], "owner": (self.users.get(p["owner"]) or {}).get("name") or "?"}
            self.plan_log.append((nid, 1, me, f"copied from {p['name']}"[:120], int(time.time())))
            self._count("plans")
            return 200, self._plan_view(nid, me)
        if not rest[1:] and method == "DELETE":  # plans.ts remove: the owner takes it down; followers keep what's open
            if p["owner"] != me:
                raise Bad(403, "not_owner")
            del self.plans[pid]
            for key in [k for k in self.follows if k[0] == pid]:
                del self.follows[key]
            self.plan_posts.pop(pid, None)
            self.plan_prev.pop(pid, None)
            self.plan_notes = [x for x in self.plan_notes if x["plan"] != pid]
            return 200, {"ok": True}
        if rest[1:] == ["notes"] or (len(rest) == 3 and rest[1] == "notes"):  # plans.ts notes: anyone in the plan
            if not (self._writes(p, me) or (pid, me) in self.follows):
                raise Bad(404, "no_plan")
            author = self._writes(p, me)
            authors = {p["owner"], *(p.get("editors") or ())}
            if len(rest) == 2 and method == "GET":  # every note, oldest first; in the library, its authors' and my own
                return 200, {"notes": [{"id": x["id"], "uid": x["uid"], "name": (self.users.get(x["uid"]) or {}).get("name") or "?",
                                        "emoji": "", "day": x["day"], "text": x["text"], "at": x["at"], "mine": x["uid"] == me,
                                        "remove": x["uid"] == me or author}
                                       for x in sorted(self.plan_notes, key=lambda x: x["id"])
                                       if x["plan"] == pid and (p.get("listed") != 1 or x["uid"] in authors or x["uid"] == me)][:500]}
            if len(rest) == 2 and method == "POST":  # addNote: one line, 280; in the library only its authors
                if p.get("listed") == 1 and me not in authors:
                    raise Bad(403, "authors_only")
                day, raw = body.get("day"), body.get("text")
                if not (isinstance(day, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)) or not isinstance(raw, str) \
                        or not 1 <= len(raw) <= 280 * 4 or not _one_line(raw, 280):
                    raise Bad(400, "bad_note")
                mine = [x for x in self.plan_notes if x["plan"] == pid]
                if len(mine) >= 500 or (sum(1 for x in mine if x["uid"] == me) >= 50 and me not in authors):
                    raise Bad(409, "too_many_notes")
                self._note_n = getattr(self, "_note_n", 0) + 1
                self.plan_notes.append({"id": self._note_n, "plan": pid, "uid": me, "day": day, "text": _one_line(raw, 280),
                                        "at": int(time.time())})
                return 200, {"id": self._note_n, "day": day, "text": _one_line(raw, 280)}
            if len(rest) == 3 and method == "DELETE" and rest[2].isdigit():  # removeNote: its writer, or an author
                self.plan_notes = [x for x in self.plan_notes
                                   if not (x["plan"] == pid and x["id"] == int(rest[2]) and (author or x["uid"] == me))]
                return 200, {"ok": True}
        if rest[1:] == ["log"] and method == "GET":  # plans.ts log: every save, newest first (LOG_KEEP); the latest undoes
            if not self._writes(p, me):
                raise Bad(403, "not_author")
            rows = sorted((x for x in self.plan_log if x[0] == pid), key=lambda x: -x[1])[:30]
            return 200, {"log": [{"version": x[1], "uid": x[2], "name": (self.users.get(x[2]) or {}).get("name") or "?",
                                  "at": x[4] if len(x) > 4 else 0, "summary": x[3], "undo": i == 0 and pid in self.plan_prev}
                                 for i, x in enumerate(rows)]}
        if rest[1:] == ["posts"] and method == "GET":  # plans.ts posts: anyone in the plan, newest first
            if not (self._writes(p, me) or (pid, me) in self.follows):
                raise Bad(404, "no_plan")
            eds = set(p.get("editors") or ())
            return 200, {"posts": [{"id": x["id"], "uid": x.get("_uid"), "name": x["name"], "emoji": "", "text": x["text"],
                                    "withSave": x["withSave"], "at": x["at"], "coauthor": x.get("_uid") in eds,
                                    "remove": x.get("_uid") == me or p["owner"] == me}
                                   for x in sorted(self.plan_posts.get(pid, []), key=lambda x: -x["id"])[:50]]}
        if rest[1:] == ["posts"] and method == "POST":  # plans.ts addPost: one line, 5 a day a plan, the newest 50 kept
            if not self._writes(p, me):
                raise Bad(403, "not_author")
            raw = body.get("text")
            text = _one_line(raw, 200) if isinstance(raw, str) and 1 <= len(raw) <= 800 else ""
            if not text:
                raise Bad(400, "bad_post")
            now = int(time.time())
            if sum(1 for x in self.plan_posts.get(pid, []) if x["at"] > now - 86400) >= 5:
                raise Bad(429, "too_many_posts")
            self.add_post(pid, me, text)
            self.plan_posts[pid] = sorted(self.plan_posts[pid], key=lambda x: -x["id"])[:50]
            return 200, {"id": self._post_n, "text": text}
        if len(rest) == 3 and rest[1] == "posts" and method == "DELETE":  # plans.ts removePost: its writer, or the owner
            if not self._writes(p, me):
                raise Bad(403, "not_author")
            self.plan_posts[pid] = [x for x in self.plan_posts.get(pid, [])
                                    if not (str(x["id"]) == rest[2] and (p["owner"] == me or x.get("_uid") == me))]
            return 200, {"ok": True}
        if len(rest) == 1 and method == "GET":
            if not self._may_read(p, pid, me, self._norm(query.get("code"))):
                raise Bad(404, "no_plan")
            return 200, self._plan_view(pid, me)
        if len(rest) == 1 and method == "PUT":  # plans.ts put: an author's save, from the version it started at
            if not self._writes(p, me):
                raise Bad(403, "not_author")
            self._plan_save_counted(me)
            if not set(body) <= {"version", "name", "line", "audience", "squad", "doc", "summary", "post"}:
                raise Bad(400, "bad_plan")
            if p["owner"] != me and (("audience" in body and body["audience"] != p["audience"])
                                     or ("squad" in body and body["squad"] != p["squad"])):
                raise Bad(403, "not_owner")
            if not _is_int(body.get("version"), 1):
                raise Bad(400, "bad_version")
            name = " ".join(str(body["name"]).split())[:60] if "name" in body else p["name"]
            if not name:
                raise Bad(400, "bad_name")
            line = " ".join(str(body["line"] or "").split())[:120] if "line" in body else p["line"]
            audience, squad = p["audience"], p["squad"]
            if "audience" in body:
                if body["audience"] not in ("code", "squad"):
                    raise Bad(400, "bad_audience")
                audience = body["audience"]
            if "squad" in body:
                if body["squad"] is not None and (not isinstance(body["squad"], str) or (body["squad"], me) not in self.members):
                    raise Bad(400, "bad_squad")
                squad = body["squad"]
            if audience == "squad" and not squad:
                raise Bad(400, "bad_squad")
            try:
                doc = self._keep_idr(self._plan_doc(body["doc"]), p["doc"]) if "doc" in body else p["doc"]
            except Bad as e:  # the Worker's V.bad("plan") is "bad_plan"; a ceiling's numbers with it (3.9.9)
                raise Bad(e.status, e.code if e.code.startswith("bad_") else "bad_" + e.code, e.extra) from None
            if "post" in body:  # plans.ts put: a post that comes with a save is checked before it
                raw = body["post"]
                if not isinstance(raw, str) or not 1 <= len(raw) <= 800 or not _one_line(raw, 200):
                    raise Bad(400, "bad_post")
            if name == p["name"] and line == p["line"] and doc == p["doc"] and audience == p["audience"] and squad == p["squad"]:
                out = self._plan_view(pid, me)  # nothing changed: nothing written (but its line, as postWithSave)
                return 200, dict(out, **self._post_with_save(pid, me, body, None))
            if doc != p["doc"]:  # plans.ts roomForSave: the new doc, less the copy Undo held (it goes)
                size = lambda d: len(json.dumps(d, separators=(",", ":"), ensure_ascii=False))
                held = size(self.plan_prev[pid]) if self.plan_prev.get(pid) is not None else 0
                have, cap = self._plan_bytes(p["owner"]), self.PLAN_CEILINGS["total"]
                if size(doc) - held > 0 and have + size(doc) - held > cap:
                    raise Bad(409, "plans_full", {"limit": "total", "have": have, "max": cap})
            if body["version"] != p["version"]:
                raise Bad(409, "stale", {"version": p["version"]})
            self.plan_prev[pid] = p["doc"]
            if audience == "squad" and p.get("listed") == 1:
                p["listed"] = 0  # a plan for one squad leaves the library
            p.update(name=name, line=line, doc=doc, audience=audience, squad=squad)
            p["version"] += 1
            self.plan_log.append((pid, p["version"], me, " ".join(str(body.get("summary") or "").split())[:120]
                                  or "changed the plan", int(time.time())))
            self._count("plans")
            return 200, dict(self._plan_view(pid, me), **self._post_with_save(pid, me, body, p["version"]))
        if rest[1:] == ["undo"] and method == "POST":  # plans.ts undo: what the latest save replaced, back
            if not self._writes(p, me):
                raise Bad(403, "not_author")
            self._plan_save_counted(me)  # a save, as far as the ceiling goes
            if body.get("version") != p["version"]:
                raise Bad(409, "stale", {"version": p["version"]})
            prev = self.plan_prev.get(pid)
            if prev is None:
                raise Bad(404, "nothing_to_undo")
            self.plan_prev[pid] = p["doc"]  # its own undo puts it back again
            p["doc"] = prev
            p["version"] += 1
            last = next((x[3] for x in reversed(self.plan_log) if x[0] == pid), "")
            self.plan_log.append((pid, p["version"], me, f"undid: {last}"[:120], int(time.time())))
            self._count("plans")
            return 200, self._plan_view(pid, me)
        raise Bad(405, "method")

    @staticmethod
    def _sched(v):
        if v is None:
            return None
        days = v.get("days") if isinstance(v, dict) else None
        if (not isinstance(v, dict) or not set(v) <= {"start", "days", "minutes"} or not isinstance(days, list)
                or len(days) != 7 or not all(_is_int(x, 0, 2) for x in days) or not any(days)
                or not _is_int(v.get("minutes"), 10, 600)
                or (v.get("start") is not None and not DATE_RE.fullmatch(str(v["start"])))):
            raise Bad(400, "bad_sched")
        out = {"days": list(days), "minutes": v["minutes"]}
        if v.get("start"):
            out["start"] = v["start"]
        return out

    def _progress_part(self, v):
        if not isinstance(v, dict) or len(v) > 50:
            raise Bad(400, "plans")
        out = {}
        for pid, units in v.items():
            if not re.fullmatch(r"[a-z0-9]{1,32}", pid) or not isinstance(units, dict) or len(units) > 200:
                raise Bad(400, "plans")
            out[pid] = {}
            for uid, t in units.items():
                if (not self.UNIT_ID.fullmatch(uid) or not isinstance(t, list) or len(t) != 3
                        or not all(_is_int(n) for n in t) or t[0] > t[2] or t[1] > t[2]):
                    raise Bad(400, "plans")
                out[pid][uid] = list(t)
        return out

    # ---- 3.7.3: a plan's team (worker/src/team.ts) ----

    def today_label(self):
        return getattr(self, "today", None) or datetime.date.today().isoformat()

    def _teams_for_board(self, me):
        out = {}
        for (pid, uid) in sorted(self.team):
            if uid != me:
                continue
            rows = [(u, r) for (p, u), r in self.team.items() if p == pid]
            shown = [u for u, r in rows if self.today_label() in r["days"]]
            threads = sorted((a for a in self.team_asks if a["plan"] == pid and a["parent"] is None),
                             key=lambda a: (-a["act"], -a["id"]))[:20]
            last = next((a for a in threads if a["uid"] != me), None)
            out[pid] = {"shown": len(shown), "of": len(rows),
                        "faces": [self.users[u]["emoji"] or "" for u in shown][:4], "who": shown[:4],
                        "act": [a["act"] for a in threads if a.get("act_by", a["uid"]) != me]}
            if last:
                out[pid]["last"] = {"name": self.users[last["uid"]]["name"] or "?", "text": last["text"]}
        return out

    def _team_view(self, pid, me, wk=None):
        rows = [(u, r) for (p, u), r in sorted(self.team.items()) if p == pid]
        if not any(u == me for u, _r in rows):
            return {"on": False, "count": len(rows)}
        p = self.plans[pid]
        authors = {p["owner"]}
        today = self.today_label()
        faces = sorted(({"uid": u, "name": self.users[u]["name"] or "?", "emoji": self.users[u]["emoji"] or "",
                         "shown": today in r["days"]} for u, r in rows), key=lambda f: not f["shown"])
        asks = []
        for a in sorted((a for a in self.team_asks if a["plan"] == pid and a["parent"] is None),
                        key=lambda a: (-a["act"], -a["id"]))[:30]:
            reps = [{"id": r["id"], "uid": r["uid"], "name": self.users[r["uid"]]["name"] or "?", "emoji": "",
                     "text": r["text"], "at": r["at"], "helped": r["helped"], "author": r["uid"] in authors,
                     "mine": r["uid"] == me, "remove": r["uid"] == me or me in authors}
                    for r in self.team_asks if r["parent"] == a["id"]]
            x = {"id": a["id"], "uid": a["uid"], "name": self.users[a["uid"]]["name"] or "?", "emoji": self.users[a["uid"]]["emoji"] or "",
                 "text": a["text"], "at": a["at"], "act": a["act"], "topic": a["topic"] or "",
                 "mine": a["uid"] == me, "remove": a["uid"] == me or me in authors, "author": a["uid"] in authors, "replies": reps}
            if a["guid"]:
                x.update(guid=a["guid"], ord=a["ord"])
            asks.append(x)
        out = {"on": True, "count": len(rows), "shown": sum(1 for f in faces if f["shown"]), "streak": 0,
               "faces": faces[:24], "more": max(0, len(rows) - 24), "asks": asks}
        if wk and wk in self.bingo_cards:
            card = dict(self.bingo_cards[wk], middle={"id": "tq", "group": "team", "icon": "🙋", "name": "Ask away",
                                                       "rule": "Questions asked", "detail": "", "type": "team", "params": {}, "goal": 3, "unit": ""})
            n = [sum(1 for _u, r in rows if r["play"] and r["play"].get("s", 0) & (1 << i)) for i in range(8)]
            out["bingo"] = {"card": card, "ev": {"squares": [{"n": k, "need": 1, "done": k >= 1} for k in n],
                                                 "middle": {"have": 0, "goal": 3, "done": False}, "lines": 0}}
        return out

    def _join_team(self, pid, me):
        """3.7.6: on the team is sharing my progress."""
        self.team.setdefault((pid, me), {"joined": int(time.time()), "days": [], "play": None})
        f = self.follows.get((pid, me))
        if f:
            f.update(share=True, teamAsk=False)

    def _leave_team(self, pid, me):
        self.team.pop((pid, me), None)
        f = self.follows.get((pid, me))
        if f:
            f.update(share=False, teamAsk=False)  # progress stays mine

    def _team_route(self, method, me, pid, rest, query, body):
        p = self.plans.get(pid)
        in_plan = p and (p["owner"] == me or (pid, me) in self.follows)
        if not in_plan:
            raise Bad(404, "no_plan")
        now = int(time.time())
        if rest == ["team"]:
            if method == "GET":
                return 200, self._team_view(pid, me, query.get("wk"))
            if method == "POST":
                self._join_team(pid, me)
                return 200, self._team_view(pid, me, query.get("wk"))
            if method == "DELETE":
                self._leave_team(pid, me)  # also No thanks to the ask
                return 200, {"ok": True}
        if (pid, me) not in self.team and not (method == "DELETE"):
            raise Bad(403, "not_on_team")
        if rest == ["asks"] and method == "POST":
            text = " ".join(str(body.get("text") or "").split())[:280]
            if not text:
                raise Bad(400, "bad_ask")
            parent = body.get("parent")
            if parent is not None and not any(a["id"] == parent and a["plan"] == pid and a["parent"] is None for a in self.team_asks):
                raise Bad(404, "no_ask")
            mine_today = sum(1 for a in self.team_asks if a["plan"] == pid and a["uid"] == me and a["parent"] is None and a["at"] > now - 86400)
            if parent is None and mine_today >= 10:
                raise Bad(429, "too_many_asks")
            aid = max([a["id"] for a in self.team_asks] + [0]) + 1
            self.team_asks.append({"id": aid, "plan": pid, "uid": me, "parent": parent, "text": text,
                                   "guid": body.get("guid") if parent is None else None, "ord": body.get("ord") or 0,
                                   "topic": body.get("topic") if parent is None else None, "helped": False, "at": now, "act": now, "act_by": me})
            if parent is not None:
                for a in self.team_asks:
                    if a["id"] == parent:
                        a["act"], a["act_by"] = now, me
            return 200, {"id": aid, "text": text}
        if len(rest) >= 2 and rest[0] == "asks":
            aid = int(rest[1])
            a = next((x for x in self.team_asks if x["id"] == aid and x["plan"] == pid), None)
            if a is None:
                raise Bad(404, "no_ask")
            if len(rest) == 2 and method == "DELETE":
                if a["uid"] != me and p["owner"] != me:
                    raise Bad(403, "not_yours")
                self.team_asks = [x for x in self.team_asks if x["id"] != aid and x["parent"] != aid]
                return 200, {"ok": True}
            if rest[2:] == ["helped"]:
                q = next((x for x in self.team_asks if x["id"] == a["parent"]), None)
                if not q or q["uid"] != me:
                    raise Bad(403, "not_yours")
                a["helped"] = bool(body.get("on"))
                return 200, {"ok": True}
        raise Bad(404, "nope")

    def _plans_for_board(self, me, same=False):
        """The plans I follow that I can see (a squad's plan only while I'm in
        the squad), with crew counts (live here: see _totals), and squad offers.
        same (3.8.1): the add-on has each doc as it stands, so none comes."""
        plans = []
        for (pid, uid), f in sorted(self.follows.items()):
            if uid != me or pid not in self.plans or not self._sees(self.plans[pid], me):
                continue
            p = self.plans[pid]
            followers, done = self._totals(pid, sharing=bool(f["share"]))
            plans.append({"id": pid, "name": p["name"], "owner": p["owner"],
                          "ownerName": (self.users.get(p["owner"]) or {}).get("name") or "?",
                          "version": p["version"], **({"same": True} if same else {"doc": json.loads(json.dumps(p["doc"]))}),
                          "share": f["share"], **({"teamAsk": True} if f.get("teamAsk") else {}),
                          "paused": f["paused"], "sched": f.get("sched"), "early": f.get("early", 0),
                          "shift": f.get("shift", 0), "until": f.get("until"), "since": f.get("since"), "skipped": f.get("skipped", []),
                          "moved": f.get("moved", {}), **({"own": f["own"]} if f.get("own") else {}),
                          "followers": followers, **({"crewDone": done} if done is not None else {}),
                          "posts": [{k: v for k, v in x.items() if not k.startswith("_")}
                                    for x in sorted(self.plan_posts.get(pid, []), key=lambda x: -x["id"])[:3]]})
        offers = [{"id": pid, "name": p["name"], "code": p["code"], "squad": p["squad"],
                   "ownerName": (self.users.get(p["owner"]) or {}).get("name") or "?"}
                  for pid, p in sorted(self.plans.items()) if self._offered(pid, p, me)]
        authored = [{"id": pid, "version": p["version"], "name": p["name"], "doc": dict({"deck": p["doc"]["deck"], "units": [
            dict({"id": u["id"], "tags": u["tags"], "decks": u["decks"]}, **({"search": u["search"]} if u.get("search") else {}),
                 **{k: u[k] for k in ("nids", "cids", "notes", "opens", "cut", "cards") if u.get(k)})
            for u in p["doc"]["units"] if u["tags"] or u["decks"] or u.get("search") or u.get("nids") or u.get("cids")
            or u.get("notes") or u.get("cards")]}, **{k: p["doc"][k] for k in ("tagroot", "tags", "remarks") if p["doc"].get(k)})}  # 3.8.0: its own tags; 3.8.1: its notes
            for pid, p in sorted(self.plans.items()) if self._writes(p, me)]
        return {"plans": plans, "planOffers": offers, "authored": authored, "planInvites": self._plan_invites(me)}

    def _delete_account(self, me):
        email = self.users[me]["email"]
        for sid, sq in list(self.squads.items()):
            if sq["founder"] == me:
                others = sorted((r["joined"], u) for (s2, u), r in self.members.items() if s2 == sid and u != me)
                if others:
                    sq["founder"] = others[0][1]
                else:
                    del self.squads[sid]
        self.members = {k: v for k, v in self.members.items() if k[1] != me}
        mine = {pid for pid, p in self.plans.items() if p["owner"] == me}
        for p in self.plans.values():  # 3.8.1
            if p.get("editors"):
                p["editors"] = set(p["editors"]) - {me}
            (p.get("invited") or {}).pop(me, None)
            if p.get("handover") == me:
                p["handover"] = None
        self.follows = {k: v for k, v in self.follows.items() if k[1] != me and k[0] not in mine}
        self.plans = {pid: p for pid, p in self.plans.items() if pid not in mine}
        self.knows = {k for k in self.knows if k[0] != me}
        self.tips = {k: v for k, v in self.tips.items() if k[1] != me}
        self.helped = {k for k in self.helped if me not in (k[1], k[2])}
        self.logs.pop(me, None)
        self.plan_trees = {k: v for k, v in self.plan_trees.items() if k[0] != me}
        self.friends = {e for e in self.friends if me not in e}
        self.cheers = {k: v for k, v in self.cheers.items() if me not in k}
        self.knocks = {k: v for k, v in self.knocks.items() if me not in k}
        for table in (self.weeks, self.decks, self.heat, self.settings):
            table.pop(me, None)
        self.codes = {c: u for c, u in self.codes.items() if u != me}
        self.tokens = {t: u for t, u in self.tokens.items() if u != me}
        self.otp.pop(email, None)
        del self.users[me]


class FakeSession:
    def __init__(self, store):
        self.store = store

    def request(self, method, url, headers=None, timeout=None, **kw):
        if kw.get("params"):
            from urllib.parse import urlencode
            url += ("&" if "?" in url else "?") + urlencode(kw["params"])
        with self.store.lock:
            return self.store.handle(method, url, headers=headers, json_body=kw.get("json"))


def install_fake_requests(store):
    """Make `import requests` inside due_crew resolve to the fake."""
    mod = types.ModuleType("requests")
    mod.Session = lambda: FakeSession(store)
    mod.RequestException = RequestException
    mod.Timeout = Timeout
    mod.exceptions = types.SimpleNamespace(ConnectTimeout=ConnectTimeout, RequestException=RequestException, Timeout=Timeout,
                                           ReadTimeout=ReadTimeout)
    mod.request = lambda method, url, **kw: FakeSession(store).request(
        method, url, headers=kw.get("headers"), json=kw.get("json"))
    sys.modules["requests"] = mod


class _Any:
    """Any Qt enum or flag: an attribute of anything, callable."""
    def __getattr__(self, name):
        return _Any()

    def __call__(self, *a, **k):
        return _Any()


class _FakeBox:
    """QMessageBox and QInputDialog: whatever's asked, the first button
    (the yes) is clicked and the text is what it was set to."""
    Icon = ButtonRole = StandardButton = InputMode = _Any()

    def __init__(self, *a, **k):
        self._buttons, self._text = [], ""

    def addButton(self, *a, **k):
        self._buttons.append(_FakeCheck())  # a button: any call does nothing
        return self._buttons[-1]

    def clickedButton(self):
        return self._buttons[0] if self._buttons else None

    def exec(self):
        return 1

    def setTextValue(self, text):
        self._text = text

    def textValue(self):
        return self._text

    def findChildren(self, *a):
        return []

    def __getattr__(self, name):
        return lambda *a, **k: None


class _FakeCheck:
    def __init__(self, *a, **k):
        self._on = False

    def setChecked(self, on):
        self._on = bool(on)

    def isChecked(self):
        return self._on

    def __getattr__(self, name):
        return lambda *a, **k: None


def board_source():
    """3.9.8: the board's parts as one text (due_crew/board/, a package by
    feature; once board.py), for the checks that read its source."""
    import os as _os
    here = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "due_crew", "board")
    names = ["__init__.py"] + sorted(n for n in _os.listdir(here) if n.endswith(".py") and n != "__init__.py")
    return "".join(open(_os.path.join(here, n), encoding="utf-8").read() for n in names)


def board_files():
    """3.9.8: the board's parts' paths (due_crew/board/*.py)."""
    import os as _os
    here = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "due_crew", "board")
    return [_os.path.join(here, n) for n in sorted(_os.listdir(here)) if n.endswith(".py")]


def install_fake_aqt():
    """Minimal aqt/anki surface so due_crew modules import."""
    os.environ["DUE_CREW_INSIGHTS_WHOLE"] = "1"  # 3.9.9: Insights whole, not a part a turn (team_flow.insights_soon)
    aqt = types.ModuleType("aqt")
    aqt.mw = types.SimpleNamespace(
        pm=types.SimpleNamespace(name="TestProfile"),
        col=None, state="deckBrowser",
        addonManager=types.SimpleNamespace(
            getConfig=lambda name: {}, writeConfig=lambda n, c: None,
            setConfigAction=lambda n, f: None, setWebExports=lambda n, r: None,
            addonFromModule=lambda m: m.split(".")[0]),
        taskman=types.SimpleNamespace(
            run_on_main=lambda f: f(), run_in_background=lambda f: f()),
        web=types.SimpleNamespace(eval=lambda js: None),
        deckBrowser=types.SimpleNamespace(refresh=lambda: None),
        form=types.SimpleNamespace(menuTools=types.SimpleNamespace(addAction=lambda a: None)),
        activateWindow=lambda: None, raise_=lambda: None,
    )
    hooks = types.ModuleType("aqt.gui_hooks")
    for name in ("deck_browser_will_render_content", "overview_will_render_content", "deck_browser_did_render",
                 "sync_did_finish", "webview_did_receive_js_message",
                 "profile_did_open", "profile_will_close", "card_will_show",
                 "reviewer_will_show_context_menu", "reviewer_did_show_question",
                 "reviewer_did_show_answer", "reviewer_did_answer_card", "state_did_change", "top_toolbar_did_redraw",
                 "browser_will_show_context_menu", "state_shortcuts_will_change", "browser_did_fetch_row", "browser_will_show",
                 "add_cards_did_add_note", "webview_will_set_content", "theme_did_change",
                 "state_will_change"):
        setattr(hooks, name, types.SimpleNamespace(append=lambda f: None))
    aqt.gui_hooks = hooks
    deckbrowser = types.ModuleType("aqt.deckbrowser")
    deckbrowser.DeckBrowser = type("DeckBrowser", (), {})
    qt = types.ModuleType("aqt.qt")
    for name in ("QAction", "QApplication", "QCursor", "QMenu"):
        setattr(qt, name, type(name, (), {"__init__": lambda self, *a, **k: None}))
    for name in ("setOverrideCursor", "restoreOverrideCursor", "activeModalWidget", "activeWindow"):
        setattr(qt.QApplication, name, staticmethod(lambda *a: None))
    # deferred calls are recorded, never run: tests drive the glue directly
    qt.QTimer = type("QTimer", (), {"singleShot": staticmethod(lambda ms, fn: None)})
    # ui.confirm / ask_text / ask_item off the board (sheets.py): yes, as askUser's fake, the words as they were
    qt.Qt = _Any()
    qt.QMessageBox = qt.QInputDialog = _FakeBox
    qt.QCheckBox = _FakeCheck
    qt.QLabel = type("QLabel", (), {"__init__": lambda self, *a, **k: None})
    utils = types.ModuleType("aqt.utils")
    utils.tooltip = lambda *a, **k: None
    utils.askUser = lambda *a, **k: True
    sys.modules["aqt"] = aqt
    sys.modules["aqt.gui_hooks"] = hooks
    sys.modules["aqt.deckbrowser"] = deckbrowser
    sys.modules["aqt.qt"] = qt
    sys.modules["aqt.utils"] = utils
    return aqt


def day_cutoff_for(today, rollover_hour=4):
    """Epoch seconds of today's rollover-end (like Anki's day_cutoff)."""
    dt = datetime.datetime.combine(today + datetime.timedelta(days=1),
                                   datetime.time(rollover_hour))
    return int(dt.timestamp())

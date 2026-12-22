"""The Due Crew API client (3.0): one Cloudflare Worker at api.duecrew.com.

A refresh is one request (GET /board) and a sync is one request (POST
/sync). The server holds consent (who may read whom), shapes, and the
"don't write what didn't change" guards; the client sends what it has.

Sign-in is an emailed code; the session is a bearer token the Worker made,
kept in session.json. A 401 means that token is over (signed out elsewhere,
idle 180 days, account deleted), which is not the same as being offline:
it sets auth_dead, and the board asks for a sign-in instead of aging.

All calls have a 10s timeout and must run off the main thread. A request
that fails on the network is retried once, on a fresh connection; the
server's writes are idempotent (upserts keyed by their owner), so that's
safe.
"""

import hashlib
import json
import os
import re
import threading

import datetime

import requests

from .. import bingo as _bingo
from .. import errs as _errs
from ..room_model import clean_room, is_fifteen, is_over
from ..songs import clean as clean_song
from .. import store
from .shapes import (
    AuthError, NOTE_MAX, REPORT_NOTE_MAX, TIP_MAX, TransportError, TIMEOUT, WEEK_WINDOW, _clean_day, _clean_decks, _clean_member,
    _exam_value, _live_room, _week_days, away_range, clean_accent, clean_days, clean_doodle, clean_look, clean_emoji, clean_squad_name, clean_note, clean_offer, clean_authored, clean_plan, clean_sched, clean_recap, clean_cards, clean_notice,
    TRICKY_MAX, clean_tricky, day_doc, friend_code_from, invite_code_from, live_now, normalize_code,
    clean_team_view, clean_teams, clean_plan_invites,
)

FEEDBACK_MAX = 2000  # 3.6.5, P6: the Worker's own limit
API_BASE = "https://api.duecrew.com"
# session.json keys that belong to one account on this computer, and go
# when a different account signs in
# what sessions from before 3.8.0 kept and nothing reads now (2.x sign-in, its restore)
_LEGACY_AUTH = ("id_token", "refresh_token", "auth_dead", "auth_gone", "rules_check", "rules_stale_hint",
                "needs_restore", "restored_to")


def _version_tuple(text):
    try:
        return tuple(int(x) for x in str(text or "").split(".")[:3])
    except ValueError:
        return ()


def _digest(obj):
    return hashlib.sha1(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _said(path):
    """A path fit for an error message: no query, and never a code (friend
    codes and invites are in some paths; codes are never logged)."""
    return re.sub(r"/(codes|invites)/[^/]+", r"/\1/…", path.split("?")[0])


def _addon_version():
    """This add-on's version (its manifest), for the plan docs it keeps."""
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "manifest.json"), encoding="utf-8") as f:
            return str(json.load(f).get("version") or "?")
    except (OSError, ValueError):
        return "?"


_KEPT_BY = _addon_version()


def _with_kept_docs(plans, kept):
    """3.8.1: the board's plans, each one sent without its doc (`same`, my
    stamp hadn't moved) given the doc I kept for that version. None when I
    kept no such doc: then nothing of them is used."""
    have = {(p.get("id"), p.get("version")): p.get("doc") for p in kept if isinstance(p, dict)}
    out = []
    for p in plans:
        if isinstance(p, dict) and p.get("same") is True and "doc" not in p:
            key = (p.get("id"), p.get("version"))
            if key not in have:
                return None
            p = dict(p, doc=have[key])
        out.append(p)
    return out



# Answers that are how a request says "nothing yet", not something going wrong (the field log, 15 Nov: GET /settings
# 404 is every new account's first pull, before its first save): not counted for the maintainer
EXPECTED = {("GET", "/settings", 404)}


# said when an invite matches nobody: old, used up, or mistyped (the field log, 14 Nov: one person tried one eight
# times; ): what to do next, not only what went wrong
NO_INVITE = "That invite doesn’t work any more. Ask them for a new one, or for their code."

class Saved:
    """put_settings's answer: true when it saved. `rev`, the server's rev now
    (None from a Worker before 3.8.1); `conflict`, the doc someone saved
    since this save started ({v, at, settings, rev}), or None."""

    def __init__(self, status, data):
        self.status = status
        data = data if isinstance(data, dict) else {}
        rev = data.get("rev")
        self.rev = rev if isinstance(rev, int) and not isinstance(rev, bool) else None
        self.conflict = data if status == 409 and isinstance(data.get("settings"), dict) else None

    def __bool__(self):
        return self.status == 200


class ApiClient:
    def __init__(self, session_file, base=None):
        self.session_file = session_file
        self.base = (base or os.environ.get("DUE_CREW_API") or API_BASE).rstrip("/")
        self.http = requests.Session()
        self._session_lock = threading.Lock()
        self.session = self._load_session()

    # ---- local session ----

    def _load_session(self):
        # damaged: the next sign-in writes a new one (never kept aside: it holds the token)
        return store.read_mine(self.session_file, aside=lambda _path: None)[0] or {}

    def _save_session(self):
        with self._session_lock:
            try:
                os.makedirs(os.path.dirname(self.session_file), exist_ok=True)
                # holds the session token: mine alone from the first byte (store.write_json, private)
                store.write_json(self.session_file, dict(self.session), private=True)
            except OSError:
                pass

    @property
    def signed_in(self):
        if not self.session and store.held(self.session_file):  # another program held it at launch: asked again
            self.session = self._load_session()
        return bool(self.session.get("token"))

    @property
    def session_dead(self):
        """The server refused my token outright (401). Cleared by signing in."""
        return bool(self.session.get("auth_dead"))

    @property
    def deleted_quiet(self):
        """Q4: the server deleted this account after 12 months without
        activity (it keeps a hash of the uid a year to say so)."""
        return bool(self.session.get("auth_gone"))

    def _ask_gone(self):
        """Q4: after a 401, whether it's because the account went quiet and
        was deleted. A yes or no; failure is a no."""
        uid = self.session.get("user_id") or ""
        if not uid:
            return False
        try:
            r = self.http.request("GET", f"{self.base}/auth/gone", params={"uid": uid}, timeout=TIMEOUT)
            return bool(r.status_code == 200 and (r.json() or {}).get("gone"))
        except Exception:
            return False

    @property
    def user_id(self):
        return self.session.get("user_id", "")

    @property
    def email(self):
        return self.session.get("email", "")

    @property
    def display_name(self):
        return self.session.get("display_name", "")

    def sign_out(self):
        """Local at once; the server's copy of the session ends in the
        background (best effort: offline, it just idles out)."""
        token = self.session.get("token")
        if token:
            def bye():
                try:
                    self.http.request("POST", f"{self.base}/auth/signout", timeout=TIMEOUT,
                                      headers={"Authorization": f"Bearer {token}"})
                except Exception:
                    pass
            threading.Thread(target=bye, daemon=True).start()
        self.session = {}
        store.let_go(self.session_file)
        try:
            os.remove(self.session_file)
        except OSError:
            pass

    # ---- transport ----

    def _call(self, method, path, body=None, auth=True, retry=True):
        """(status, json). Raises TransportError when there's no answer, and
        on a 401 (after marking the session dead)."""
        if ".." in path or "\\" in path or not path.startswith("/"):
            raise TransportError("bad path")  # an id that isn't one never becomes another route
        headers = {}
        if auth:
            headers["Authorization"] = f"Bearer {self.session.get('token', '')}"
        # 3.9.7 (the security review): a redirect isn't followed; the API never sends one, and the
        # session's token goes to the API's own address alone
        kw = {"headers": headers, "timeout": TIMEOUT, "allow_redirects": False}
        if body is not None:
            kw["json"] = body
        try:
            r = self.http.request(method, f"{self.base}{path}", **kw)
        except requests.RequestException as e:
            # once more, when sending it twice can't do a thing twice: a read,
            # a PUT/PATCH/DELETE, a sync (the server writes only what
            # changed), or a request that never got out. A POST that may
            # have landed (a new squad, a plan, cards added) isn't repeated.
            again = (method != "POST" or path.startswith("/sync")
                     or isinstance(e, requests.exceptions.ConnectTimeout))
            if retry and again:
                return self._call(method, path, body, auth, retry=False)
            # 3.9.9: counted for the maintainer by its route (never its ids or codes)
            _errs.count(_errs.req_code(path, "timeout" if isinstance(e, requests.exceptions.Timeout) else "offline"))
            # from None: requests' own message carries the whole URL (a
            # friend, plan or squad code), and a chained traceback prints it
            raise TransportError(f"{method} {_said(path)} failed",
                                 landed=isinstance(e, requests.exceptions.ReadTimeout)) from None
        try:
            data = r.json() if r.content else {}
        except ValueError:
            data = {}
        if r.status_code >= 300 and (method, path, r.status_code) not in EXPECTED:
            _errs.count(_errs.req_code(path, r.status_code))  # 3.9.9: a request that failed, by route and status
        if r.status_code == 401 and auth:
            if not self.session.get("auth_dead"):
                self.session["auth_gone"] = self._ask_gone()  # once, the first time it's refused
            self.session["auth_dead"] = True
            self._save_session()
            raise TransportError("signed out", 401)
        if r.status_code >= 500 or r.status_code == 429:
            raise TransportError(f"{method} {_said(path)}: {r.status_code}", r.status_code)
        return r.status_code, data if isinstance(data, dict) else {}

    # ---- sign-in (3.0: an emailed code; no passwords) ----

    def request_code(self, email):
        try:
            status, data = self._call("POST", "/auth/code", {"email": email}, auth=False)
        except TransportError as e:
            if e.status == 429:
                raise AuthError("slow_down")
            if e.status in (502, 503):  # 3.8.1 (the audit): the mail, not the address
                raise AuthError("mail_failed")
            raise
        if status != 200:
            raise AuthError(str(data.get("error") or "bad_email"))

    def verify_code(self, email, code, device=""):
        """{uid, name, new}. The session becomes this account's; signing in
        again to the same account keeps what it knew (squads' state, seen cheers)."""
        try:
            status, data = self._call("POST", "/auth/verify",
                                      {"email": email, "code": code, "device": device[:60]}, auth=False)
        except TransportError as e:
            if e.status == 429:
                raise AuthError("locked")
            raise
        if status != 200 or not data.get("token"):
            raise AuthError(str(data.get("error") or "wrong_code"))
        uid = str(data["uid"])
        same = self.session.get("user_id") == uid
        if not same:
            self.session = {}  # another account: nothing carries over
        for k in _LEGACY_AUTH:
            self.session.pop(k, None)
        name = str(data.get("name") or "") or (self.session.get("display_name", "") if same else "")
        self.session.update(user_id=uid, email=email.strip().lower(), token=data["token"],
                            display_name=name)
        store.let_go(self.session_file)  # one that couldn't be read is over: this is the session now
        self._save_session()
        return {"uid": uid, "name": name, "new": bool(data.get("new")) or not name}

    def set_display_name(self, name):
        status, _ = self._call("POST", "/sync", {"profile": {"name": name}})
        if status != 200:
            return False
        self.session["display_name"] = name
        self._save_session()
        return True

    def delete_account(self):
        """Everything of mine, server-side, then signed out here."""
        status, _ = self._call("DELETE", "/account")
        if status != 200:
            raise TransportError(f"delete refused: {status}", status)
        self.session.pop("token", None)
        self.sign_out()

    # ---- the server's version ----

    def check_version(self, today_label, version):
        """One GET /version a day. Below the server's minClient, the footer
        says the server has moved on (rules_stale, the 2.x name)."""
        cached = self.session.get("version_check") or {}
        if cached.get("day") == today_label:
            return self.rules_stale
        try:
            status, data = self._call("GET", "/version", auth=False)
        except TransportError:
            return self.rules_stale
        if status == 200:
            stale = bool(_version_tuple(version)) and _version_tuple(version) < _version_tuple(data.get("minClient"))
            self.session["version_check"] = {"day": today_label, "stale": stale}
            self._save_session()
        return self.rules_stale

    @property
    def rules_stale(self):
        return bool((self.session.get("version_check") or {}).get("stale"))

    # ---- a refresh: one request ----

    def fetch_board(self, labels, tomorrow=None, with_decks=False, heat=False):
        """Everything the board shows. labels: this week's day labels,
        newest first. Raises TransportError; the caller keeps its cache.
        What the reply says is kept with the session by part (`_keep_*`),
        and the session is written once, only when something in it changed."""
        since = self._heat_since() if heat else ""
        status, data = self._call("GET", self._board_path(labels, with_decks, heat, since))
        if status != 200:
            raise TransportError(f"board: {status}", status)
        changed = self._keep_server_takes(data)
        friends = [str(f.get("uid")) for f in data.get("friends") or [] if f.get("uid")]
        changed |= self._keep(friend_ids=friends)
        plans_came, moved = self._keep_plans(data)
        changed |= moved
        # 3.7.3: the teams I'm on, as counts (none: on no team)
        teams = clean_teams(data.get("teams"))
        if teams != (self.session.get("teams") or {}):
            changed |= self._keep(teams=teams)
        squads = None
        if with_decks:
            squads, moved = self._keep_squads(data)
            changed |= moved
            if heat and isinstance(data.get("heat"), dict):
                changed |= self._keep_heat(data["heat"], labels, since)
            changed |= self._keep(bingo=_bingo.clean_card(data.get("bingo")))  # 3.6: none when I'm in no squad
        if changed:
            self._save_session()
        return {"entries": self._board_entries(data, labels, tomorrow, with_decks),
                "plans": list(self.session.get("plans") or []),
                "plan_offers": list(self.session.get("plan_offers") or []),
                "plan_invites": list(self.session.get("plan_invites") or []),  # 3.8.1
                "plans_fresh": plans_came,
                # 3.7.3: plans that came later in the day (an update): ask, don't open
                "plans_update": plans_came and not with_decks,
                "pending": [str(f.get("name") or "?") for f in data.get("friends") or [] if not f.get("mutual")],
                "cheers": self._board_cheers(data),
                "cheers_at": int(data.get("cheersAt") or 0) if isinstance(data.get("cheersAt"), (int, float)) else 0,
                # 3.9.11: who a hook of mine helped, each once: [(guid, uid)]
                "thanks": [(str(t["guid"])[:64], str(t["by"])[:128]) for t in data.get("thanks") or []
                           if isinstance(t, dict) and isinstance(t.get("guid"), str) and isinstance(t.get("by"), str)][:50],
                "my_friends": friends,
                "my_code": str((data.get("me") or {}).get("code") or ""),
                "knocks": self._knocks(data.get("knocks")),
                "squads": squads,
                "notice": clean_notice(data.get("notice")),  # 3.2.1
                # 3.7.1: when the account's settings were last saved (the site
                # can change them: Delete my to-dos)
                "settings_at": str(data.get("settingsAt") or "")}

    def _keep(self, **what):
        """These, with the session. True when one of them wasn't there as it is (the caller saves)."""
        new = {k: v for k, v in what.items() if k not in self.session or self.session[k] != v}
        self.session.update(new)
        return bool(new)

    def _board_path(self, labels, with_decks, heat, since):
        """GET /board as this refresh asks it."""
        # 3.7.2: got= says the last reply's cheers arrived, so the server lets
        # them go only now: a reply lost on the way loses no cheer
        got = int(self.session.get("cheers_got") or 0)
        # 3.7.3: the plans' stamp as I last saw it; they come again only when it moved
        pv = re.sub(r"[^0-9a-f]", "", str(self.session.get("plans_pv") or ""))[:40]
        if not with_decks:
            return f"/board?got={got}&pv={pv}"
        # 3.6: the day's first refresh asks for my week's bingo card too
        wk = _bingo.week_key(labels[0]) if labels else ""
        # 3.8.1: same=1, I keep the docs I have: a morning whose stamp didn't move brings none.
        # Only docs this version cleaned: an older add-on's cleaner left out what it didn't know
        same = "&same=1" if self.session.get("plans_by") == _KEPT_BY else ""
        return f"/board?decks=1&wk={wk}&got={got}&pv={pv}{same}" + (f"&heat={since or 1}" if heat else "")

    def _heat_since(self):
        """3.11.5: heat=1, the crew's heat maps as a shade a day (the heat map's panel, while it's on).
        What's kept is added to: from the day's first after, heat=<three days before the last pull> brings only
        the days since (a friend's last few can still move), and someone new to me brings the whole again next time."""
        if not isinstance(self.session.get("crew_heat"), dict) or self.session.get("crew_heat_whole"):
            return ""
        try:
            return (datetime.date.fromisoformat(str(self.session.get("crew_heat_day"))) - datetime.timedelta(days=3)).isoformat()
        except (TypeError, ValueError):
            return ""

    def _keep_server_takes(self, data):
        """What this Worker takes, as its board says: an add-on sends each only once it has."""
        def number(k):
            v = data.get(k)
            return v if isinstance(v, int) and not isinstance(v, bool) else 0
        # each: what it is now, and what the session has (never said: 0, or False)
        takes = {
            # 3.11.0: a Worker that hands an ask to the one person it names says so (and how many stay open);
            # until one does, an ask goes to everyone as before and none names a person
            "ask_to": (number("askTo"), self.session.get("ask_to") or 0),
            "tip_max": (number("tipMax"), self.session.get("tip_max") or 0),  # 3.11.3: how long a tip it takes; none said, a line
            "ask_sq": (data.get("askSq") is True, self.session.get("ask_sq") is True),  # 3.11.3: an ask may name one squad of mine
            # 3.9.9: a Worker that takes a sync's error counts says so; until one does, none go
            # (an older one turns a sync with a part it doesn't know away whole)
            "errs_ok": (data.get("errs") is True, self.session.get("errs_ok") is True),
        }
        return self._keep(**{k: now for k, (now, had) in takes.items() if now != had})

    def _keep_plans(self, data):
        """(whether my plans came, whether the session moved). 3.1: plans ride the day's first refresh;
        3.7.3: and any refresh whose stamp moved (an author saved, posted, or my own days changed on the site)."""
        # 3.8.0: only a list counts: a refresh without one isn't "following nothing"
        # (the morning would forget every plan and unsuspend what Hold back kept)
        came, changed = isinstance(data.get("plans"), list), False
        if came:
            raw = _with_kept_docs(data["plans"], self.session.get("plans") or [])
            if raw is None:
                # a doc I don't have: keep the plans as they are, and the next refresh brings them all
                return False, self._keep(plans_pv="")
            changed = self._keep(
                plans_by=_KEPT_BY,  # 3.8.1: the docs I keep, cleaned by this version
                plans=[p for p in map(clean_plan, raw) if p],
                plan_offers=[o for o in map(clean_offer, data.get("planOffers") or []) if o],
                plans_authored=[a for a in map(clean_authored, data.get("authored") or []) if a],  # 3.3, C5
                plan_invites=clean_plan_invites(data.get("planInvites")))  # 3.8.1: to co-write a plan, or to keep one
        if isinstance(data.get("pv"), str):
            changed |= self._keep(plans_pv=data["pv"][:40])
        return came, changed

    def _keep_squads(self, data):
        """(the squads I'm in or None, whether the session moved). 3.6: as the server knows them (it's
        the truth; the config caches it)."""
        if not isinstance(data.get("squads"), list):
            return None, False
        rows = [q for q in data["squads"] if isinstance(q, dict) and isinstance(q.get("id"), str)]
        squads = [{"id": q["id"], "name": clean_squad_name(q.get("name")) or "squad", "founder": str(q.get("founder") or "")}
                  for q in rows if q["id"]]
        # 3.11.3: of each, the members who are my mutual friends: who an ask for that squad reaches.
        # Kept with the session, not the config: it's the server's word about other people
        reach = {q["id"]: [str(u) for u in q["crew"] if isinstance(u, str)][:200] for q in rows if isinstance(q.get("crew"), list)}
        return squads, reach != (self.session.get("squad_crew") or {}) and self._keep(squad_crew=reach)

    def _keep_heat(self, raw, labels, since):
        """The crew's heat maps, added to what's kept (`since`: only the days from then came)."""
        from .. import heat as _heat
        got, had, whole = _heat.clean_crew(raw), self.session.get("crew_heat") or {}, False
        if since:
            merged = {}
            for uid, days in got.items():  # who shares now; someone gone from the reply is gone from what's kept
                if uid not in had:
                    whole = True           # new to me: only their last days came; the whole of theirs next time
                    merged[uid] = days
                else:
                    merged[uid] = dict({d: v for d, v in had[uid].items() if d < since}, **days)
            got = merged
        today = labels[0] if labels else ""
        floor = (datetime.date.fromisoformat(today) - datetime.timedelta(days=_heat.CREW_KEEP)).isoformat() if today else ""
        got = {uid: {d: v for d, v in days.items() if d >= floor} for uid, days in got.items()}
        return self._keep(crew_heat=got, crew_heat_day=today, crew_heat_whole=whole)

    def _board_entries(self, data, labels, tomorrow, with_decks):
        """A row a person: me, then my mutual friends."""
        span = list(labels) + ([tomorrow] if tomorrow else [])
        today = labels[0] if labels else ""
        decks = data.get("decks") if with_decks else None
        people = [(data.get("me") or {}, True)] + [(f, False) for f in data.get("friends") or [] if f.get("mutual")]
        entries = []
        for p, you in people:
            uid = str(p.get("uid") or "")
            week = p.get("week") if isinstance(p.get("week"), dict) else {}
            days = {lb: _clean_day(d) for lb, d in _week_days(week, list(labels) if you else span).items()}
            entry = {
                "user_id": uid,
                "name": str(p.get("name") or (self.display_name if you else "") or "?"),
                "emoji": clean_emoji(p.get("emoji")),
                "you": you,
                "paused": bool(week.get("paused")),
                "last_updated": str(p.get("updatedAt") or ""),
                "exam_date": str(week.get("examDate") or ""),
                "days": days,
                "decks": None if decks is None else _clean_decks((decks or {}).get(uid)),
            }
            # what a person has set or is doing now: mine is this computer's
            entry.update(self._my_now(entry, today) if you else self._their_now(p, week, today))
            entries.append(entry)
        return entries

    def _my_now(self, entry, today):
        return {"accent": "", "look": [], "song": None, "tricky": [],
                "last_updated": max(entry["last_updated"], str(self.session.get("last_ok") or "")),
                "live_until": str(self.session.get("live_until") or ""),
                "room": _live_room(self.session.get("room")),
                "recap": clean_recap(self.session.get("recap"), today)}

    @staticmethod
    def _their_now(p, week, today):
        return {"accent": clean_accent(p.get("accent")),  # 3.8.1
                "look": clean_look(p.get("look")),        # 3.8.2: what their Pip has on
                "song": clean_song(p.get("song")),        # 3.9.6: their song of the moment
                # 2.10: studying now, and the cards they've flagged
                "live_until": str(week.get("liveUntil") or ""),
                "tricky": clean_tricky(week.get("tricky"), today),
                "room": _live_room(week.get("room")),     # 2.12: the study room they're in
                "recap": clean_recap(week.get("recap"), today)}  # 3.2: their last plan week done, for a cheer

    @staticmethod
    def _board_cheers(data):
        by_uid = {f.get("uid"): f for f in data.get("friends") or []}
        cheers = []
        for c in data.get("cheers") or []:
            emoji = clean_emoji(c.get("emoji"))
            sender = by_uid.get(c.get("from"))
            if not emoji or not sender or not sender.get("mutual"):
                continue
            cheers.append({"from": str(c["from"]), "name": str(sender.get("name") or "?"),
                           "emoji": emoji, "at": str(c.get("at") or ""),
                           "note": clean_note(c.get("note"), TIP_MAX if c.get("guid") else NOTE_MAX),  # 3.11.3: a tip may be a paragraph
                           "luck": c.get("luck") is True,
                           "guid": str(c.get("guid") or "")[:40],
                           "doodle": clean_doodle(c.get("doodle"))})  # 3.9.1
        return cheers

    @staticmethod
    def _knocks(rows):
        return [(str(k.get("from")), str(k.get("name") or "?"), str(k.get("squad") or ""))
                for k in rows or [] if isinstance(k, dict) and k.get("from")]

    def list_knocks(self):
        """[(sender_uid, name, squad_id)], for the Squads tab."""
        status, data = self._call("GET", "/knocks")
        if status != 200:
            raise TransportError(f"knocks: {status}", status)
        return self._knocks(data.get("knocks"))

    def fetch_decks(self):
        """{uid: decks} for the Decks tab: mine and my crew's."""
        status, data = self._call("GET", "/decks")
        if status != 200:
            raise TransportError(f"decks: {status}", status)
        return {str(u): _clean_decks(d) for u, d in (data.get("decks") or {}).items()}

    def fetch_heatmap(self, uid):
        """{day_label: n}, or None when they don't share one (or can't be read)."""
        try:
            status, data = self._call("GET", f"/heatmap/{uid}")
        except TransportError:
            return None
        counts = data.get("counts") if status == 200 else None
        if not isinstance(counts, dict):
            return None
        return {str(k): int(v) if isinstance(v, int) else 0 for k, v in counts.items()}

    def profile(self, uid):
        """{uid, name, emoji} for anyone, or None."""
        status, data = self._call("GET", f"/users/{uid}")
        return data if status == 200 else None

    # ---- a sync: one request ----

    def my_days(self, cfg, today_label=None):
        """My week as it goes out, from what this computer counted: {label:
        day}. Built fresh from the numbers each time, so a Privacy switch
        turned off takes that number off every day at once. Today's status
        rides today only."""
        raw = self.session.get("week_raw") or {}
        return {lb: day_doc(v, cfg, cfg.get("status") if lb == today_label else None)
                for lb, v in raw.items() if isinstance(v, dict)}

    def sent_days(self):
        """{label: numbers} this computer last sent (held_streak reads the
        streak from it while a phone's reviews are on their way)."""
        return dict(self.session.get("week_raw") or {})

    def _note_days(self, labels, stats, backfill):
        raw = dict(self.session.get("week_raw") or {})
        if stats is not None and labels:
            raw[labels[0]] = {"reviews": int(stats.reviews), "studyTimeMs": int(stats.time_ms),
                              "accuracy": None if stats.accuracy is None else float(stats.accuracy),
                              "streak": int(stats.streak),
                              "newCards": int(getattr(stats, "new_cards", 0) or 0)}
        for d in backfill or []:
            raw[d["label"]] = {"reviews": int(d["reviews"]), "studyTimeMs": int(d["time_ms"]),
                               "accuracy": None if d["accuracy"] is None else float(d["accuracy"]),
                               "streak": int(d["streak"]), "newCards": int(d.get("new_cards") or 0)}
        if backfill is not None and labels:
            # a full count: a past day it didn't find had no answers here
            found = {d["label"] for d in backfill}
            for lb in labels[1:]:
                if lb not in found:
                    raw.pop(lb, None)
        keep = sorted(raw)[-WEEK_WINDOW:]
        self.session["week_raw"] = {lb: raw[lb] for lb in keep}

    def week_doc(self, labels, cfg):
        """The week doc: my last eight days, the away spell as a range, and
        what rides along (studying now, flagged cards, my room)."""
        paused = bool(cfg.get("paused"))
        doc = {"v": 1, "days": {} if paused else self.my_days(cfg, labels[0] if labels else None),
               "paused": paused}
        if paused:
            return doc
        exam = _exam_value(cfg.get("exam_date"), labels[0]) if labels else None
        if exam:
            doc["examDate"] = exam
        rng = away_range(cfg)
        if rng:
            doc["awayFrom"], doc["awayTo"] = rng[0].isoformat(), rng[1].isoformat()
        live = self.session.get("live_until")
        if live and live_now(live):
            doc["liveUntil"] = str(live)
        # a flag goes out as its note's guid, its deck and its day: never the card's text
        # 3.11.0: an ask for one person goes only to a Worker that hands it to them alone (ask_to); to an
        # older one it stays here, never out as an ask to everyone
        ask_to = self.session.get("ask_to") or 0
        ask_sq = bool(ask_to and self.session.get("ask_sq"))  # 3.11.3: and one for a squad, to one that hands it to its members
        tricky = [{k: t[k] for k in ("guid", "deck", "at", "q", "to", "sq") if k in t}
                  for t in clean_tricky(self.session.get("tricky"), labels[0] if labels else None)
                  if (ask_to or not t.get("to")) and (ask_sq or not t.get("sq"))][-(ask_to or TRICKY_MAX):]
        if tricky:
            doc["tricky"] = tricky
        room = clean_room(self.session.get("room"))
        if room and not is_over(room) and not is_fifteen(room):
            doc["room"] = room  # 3.8.1: a fifteen isn't a room to join: it's studying now, above
        recap = clean_recap(self.session.get("recap"), labels[0] if labels else None)
        if recap:
            doc["recap"] = recap
        return doc

    def push(self, labels, cfg, stats=None, backfill=None, shared_decks=None, heatmap=None,
             squad_row=None, squads=(), version=None, clock=None, plans=None,
             known=None, stuck=None, log=None, log_back=None, log_window=None, team=None, due=None, due_day=None,
             errs=None, errs_sent=None):
        """One POST /sync with whatever this sync has. Returns (ok, gone):
        gone lists the squads I'm no longer in. heatmap: counts to share,
        "off" to take it down, None to leave it. plans (3.1): {plan id:
        {unit id: [opened, seen, total]}} for the plans I share progress
        on, sent only when it changed since the last sync that went.
        3.2: known, the guids of cards I have down in decks I share (sent
        as changes since the last that went); stuck, the guids I'm stuck
        on (the answer lands in session["cards"]); log, my study log's
        days, sent when they changed. 3.7.3: team, {plan id: {day?, play?}}
        for the plans whose team I'm on, sent when it changed. 3.9.0: due,
        the guids of the cards due today (the day's first sync; who knows
        them lands in session["cards_due"], kept for due_day). 3.9.9:
        errs, the finished days' error counts (errs.part), sent only once
        /board has said the Worker takes them; errs_sent() once they went,
        or may have (a person's day counts once: never sent twice).
        Raises TransportError."""
        if stats is not None or backfill is not None:
            self._note_days(labels, stats, backfill)
        body, sent_known = self._sync_body(labels, cfg, shared_decks, heatmap, squad_row, squads, version, clock,
                                           plans, known, stuck, log, log_back, team, due, errs)
        status, data, body = self._sync_older(body, errs_sent)
        if status != 200:
            print(f"due crew: sync refused ({status}: {data.get('error', '?')})")
            self._save_session()
            return False, []
        if "errs" in body and errs_sent is not None:
            errs_sent()
        if "knows" in body:
            self._save_known(sent_known)
        self._note_sent(body, data)
        if due is not None and not cfg.get("paused"):
            # asked for today; a Worker that doesn't take `due` yet isn't asked again till tomorrow
            self.session["due_day"] = str(due_day or "")
            if "due" not in body:
                self.session["cards_due"] = {}
        self._note_log(body, data, log, log_back, log_window)
        self.session["last_ok"] = _now_iso()
        self._save_session()
        return True, [str(s) for s in data.get("gone") or []]

    def _sync_body(self, labels, cfg, shared_decks, heatmap, squad_row, squads, version, clock,
                   plans, known, stuck, log, log_back, team, due, errs):
        """(what a sync carries, the known cards it says or None): each part only when it has something
        the server hasn't been told. Paused: my profile, an empty week and what takes a share down."""
        paused = bool(cfg.get("paused"))

        def new(part, key, none=None):
            return _digest(part) != self.session.get(key, none)
        body = {"profile": {"name": self.display_name or "Me", "emoji": clean_emoji(cfg.get("emoji")) or None}}
        if version:
            body["profile"]["clientVersion"] = str(version)[:20]
        if clock:
            body["profile"]["tz"] = int(clock.get("tz", 0))
            body["profile"]["rollover"] = int(clock.get("rollover", 4))
        body["week"] = self.week_doc(labels, cfg)
        if shared_decks is not None:
            shared_decks = [] if paused else shared_decks  # nothing for now: the decks come down too, as the heatmap does
            if new(shared_decks, "decks_hash"):
                body["decks"] = shared_decks
        if heatmap is not None:
            want = {"counts": heatmap} if isinstance(heatmap, dict) and not paused else None
            if new(want, "heatmap_hash"):
                body["heatmap"] = want
        sent_known = None
        if not paused:
            if squad_row is not None and squads:
                body["squads"] = {"row": squad_row, "ids": list(squads)}
            if plans is not None and new(plans, "plans_hash", _digest({})):
                body["plans"] = plans
            if known is not None:
                part, sent_known = self._knows_part(known)
                if part:
                    body["knows"] = part
            if stuck is not None:
                body["stuck"] = list(stuck)[:300]
            if due is not None:
                body["due"] = list(due)[:1000]
            if team and new(team, "team_hash"):
                body["team"] = team
        if log and new(log, "log_hash"):
            body["log"] = {"days": log}
        if log_back and log_back[0]:
            # 3.7.1: a year of my history, riding this sync (the server merges it)
            body["log"] = {"days": {**log_back[0], **(log or {})}}
        if errs and self.session.get("errs_ok") is True:
            body["errs"] = errs  # 3.9.9: what went wrong here, by code, for the maintainer
        return body, sent_known

    def _sync_older(self, body, errs_sent):
        """POST /sync, and again without the part a Worker from before it turned away: (status, reply,
        the body that went)."""
        status, data = self._sync_once(body, errs_sent)
        if status == 400 and data.get("error") == "bad_errs" and "errs" in body:
            # 3.9.9: counts this Worker won't take go no further (sent again, they'd be refused again)
            if errs_sent is not None:
                errs_sent()
            body = {k: v for k, v in body.items() if k != "errs"}
            status, data = self._call("POST", "/sync", body)
        if status == 400 and data.get("error") == "bad_sync" and ("due" in body or "errs" in body):
            # 3.9.0 against a Worker that doesn't take `due` yet: the rest goes as before.
            # 3.9.9: nor `errs` (one put back after it said it did): none till /board says so again
            if "errs" in body:
                self.session["errs_ok"] = False
            body = {k: v for k, v in body.items() if k not in ("due", "errs")}
            status, data = self._call("POST", "/sync", body)
        if status == 400 and data.get("error") in ("bad_sync", "bad_week"):
            # 3.2 against a server that doesn't know 3.2's parts yet (a Worker
            # not yet deployed): the day's numbers still go, without them
            older = self._without_32(body)
            if older != body:
                body = older
                status, data = self._call("POST", "/sync", body)
        return status, data, body

    def _note_sent(self, body, data):
        """What went, so the next sync says only what's new; and the answer about my cards."""
        for part, key in (("decks", "decks_hash"), ("heatmap", "heatmap_hash"), ("plans", "plans_hash"), ("team", "team_hash")):
            if part in body:
                self.session[key] = _digest(body[part])
        if "stuck" in body or "due" in body:
            got = clean_cards(data.get("cards"))
            for part, key in (("stuck", "cards"), ("due", "cards_due")):
                if part in body:
                    mine = set(body[part])
                    self.session[key] = {g: v for g, v in got.items() if g in mine}

    def _note_log(self, body, data, log, log_back, log_window):
        """How far my study log is up, and its history's import."""
        if log_back and "log" in body and data.get("logAll"):
            # only a server that keeps the whole log moves the import on (one
            # still trimming to 400 days would drop the year this carried)
            self.session["log_back"] = {"uid": self.user_id, "skip": int(log_back[1])}
        if data.get("logCut"):
            # 3.7.1: I deleted my log on the site; the old years stay home
            self.session["log_back"] = {"uid": self.user_id, "skip": 0, "done": True}
        if "log" in body and log:
            self.session["log_hash"] = _digest(log)
        if self.session.get("log_try_day"):
            # the log through this day is up (sent now, or the same as last time)
            self.session["log_sent_day"] = self.session.pop("log_try_day")
        if log_window == "full":
            # the long first window went (or had nothing to send: a break of
            # months): 8 days from now on, and the history import may start
            self.session["log_full"] = self.user_id

    def _sync_once(self, body, errs_sent=None):
        """POST /sync. 3.9.9: one carrying error counts whose answer never
        came isn't sent again as it was (it may have landed, and a person's
        day counts once): they're taken as gone, and the rest goes once
        more. One that never got out goes again whole."""
        if "errs" not in body:
            return self._call("POST", "/sync", body)
        for last in (False, True):
            try:
                return self._call("POST", "/sync", body, retry=False)
            except TransportError as e:
                if e.landed and "errs" in body:
                    if errs_sent is not None:
                        errs_sent()
                    body.pop("errs")
                if e.status is not None or last:
                    raise

    @staticmethod
    def _without_32(body):
        """The sync as a 3.1 server takes it: no known or stuck cards, no
        log, and the week without a recap or asks' lines."""
        out = {k: v for k, v in body.items() if k not in ("knows", "stuck", "log", "team", "due")}
        week = out.get("week")
        if isinstance(week, dict) and ("recap" in week or any("q" in t for t in week.get("tricky") or [])):
            week = {k: v for k, v in week.items() if k != "recap"}
            if week.get("tricky"):
                week["tricky"] = [{k: v for k, v in t.items() if k != "q"} for t in week["tricky"]]
            out["week"] = week
        return out

    # ---- 3.2: the cards I know, kept beside the session ----

    KNOWS_PER_SYNC = 2000

    def _known_file(self):
        return os.path.join(os.path.dirname(self.session_file), "known.json")

    def _load_known(self):
        """(uid, [guids]) the server has for me, as far as this computer knows."""
        try:
            with open(self._known_file()) as f:
                data = json.load(f)
            return str(data.get("uid") or ""), list(data.get("guids") or [])
        except Exception:
            return "", None

    def _save_known(self, guids):
        store.write_json(self._known_file(), {"uid": self.user_id, "guids": sorted(guids)})

    def _knows_part(self, known):
        """(the sync's `knows` part or None, what the server will have after it).
        A first upload, or one for another account, starts from nothing."""
        uid, sent = self._load_known()
        known = set(known)
        if sent is None or uid != self.user_id:
            add = sorted(known)[:self.KNOWS_PER_SYNC]
            return {"reset": True, "add": add}, set(add)
        sent = set(sent)
        add = sorted(known - sent)[:self.KNOWS_PER_SYNC]
        gone = sorted(sent - known)[:self.KNOWS_PER_SYNC]
        if not add and not gone:
            return None, sent
        return {"add": add, "del": gone}, (sent | set(add)) - set(gone)

    def put_hook(self, guid, text):
        """3.9.11: my own hook on a card, read by mutual friends stuck on it; no
        text takes it down. One request, on a click (a PUT: twice is once)."""
        status, _ = self._call("PUT", "/hooks", {"guid": str(guid), "text": str(text or "")})
        # True: there; None: refused for good (its shape, or no room), not worth sending again; False: try later
        return True if status == 200 else (None if status in (400, 409) else False)

    def tip_max(self):
        """How long a tip may be: what the Worker says it takes (3.11.3), never past ours; an older one, a line."""
        return max(NOTE_MAX, min(int(self.session.get("tip_max") or 0), TIP_MAX))

    def tip_helped(self, guid, from_uid, helped=True):
        """3.2: "This helped" on a crewmate's tip. One request, on a click."""
        status, _ = self._call("POST", "/tips/helped", {"guid": str(guid), "from": str(from_uid), "helped": bool(helped)})
        if status == 200:
            for kept in ("cards", "cards_due"):
                for t in (self.session.get(kept) or {}).get(guid, {}).get("tips") or []:
                    if t.get("from") == from_uid:
                        t["helped"] = bool(helped)
            self._save_session()
        return status == 200

    # ---- settings (2.13) ----

    def cheer_counts(self):
        """3.8.0: {year: cheers my crew sent me} for my year and all-time
        pictures, or None. One read on a click; an older Worker ignores
        ?cheers=1 and sends my whole log, its cheers with it."""
        status, data = self._call("GET", "/log?cheers=1")
        got = data.get("cheers") if status == 200 else None
        if not isinstance(got, dict):
            return None
        return {str(k): int(v) for k, v in got.items() if str(k).isdigit() and isinstance(v, int) and v >= 0}

    def get_settings(self):
        """(doc, status): {v, at, settings, rev}; 404 when there's none yet."""
        status, data = self._call("GET", "/settings")
        return (data if status == 200 else None), status

    def put_settings(self, at, settings, base=None):
        """A Saved: true when it saved. 3.8.1 (the audit, #2): `base`, the rev
        this save started from; someone saved since, it's turned away with
        their doc (`conflict`) to merge with. A Worker before 3.8.1 refuses
        `base` (400): the save goes again without it, as before."""
        body = {"v": 1, "at": at, "settings": settings}
        if base is not None:
            body["base"] = int(base)
        status, data = self._call("PUT", "/settings", body)
        if status == 400 and base is not None:
            del body["base"]
            status, data = self._call("PUT", "/settings", body)
        return Saved(status, data)

    # ---- friends and codes ----

    def friends_view(self):
        """(code, [(uid, name, emoji, mutual)], knocks) for the Friends
        dialog. A code is made on the spot for an account without one."""
        status, data = self._call("GET", "/friends")
        if status != 200:
            raise TransportError(f"friends: {status}", status)
        code = str(data.get("code") or "") or self.ensure_friend_code(None) or ""
        people = [(str(f["uid"]), str(f.get("name") or "?"), clean_emoji(f.get("emoji")), bool(f.get("mutual")))
                  for f in data.get("friends") or [] if f.get("uid")]
        return code, people, self._knocks(data.get("knocks"))

    def ensure_friend_code(self, existing=None):
        if existing:
            return existing
        status, data = self._call("POST", "/codes", {})
        return str(data.get("code") or "") or None if status == 200 else None

    def new_friend_code(self, old=None):
        """(code, error): a fresh code; the old one stops working."""
        try:
            status, data = self._call("POST", "/codes", {})
        except TransportError:
            return None, "Couldn’t make a new code. Check your connection."
        if status != 200:
            return None, "Couldn’t make a new code. Try again."
        return str(data["code"]), None

    def add_friend(self, code):
        """(info, error). Adding a code also knocks its owner, so their
        board offers Add back."""
        code = friend_code_from(code) or str(code or "").strip().upper()
        if not code:
            return None, "That code doesn’t match anyone."
        status, data = self._call("POST", f"/codes/{code}/add")
        err = data.get("error")
        if status == 200:
            return {"user_id": str(data["uid"]), "name": str(data.get("name") or "?"),
                    "mutual": bool(data.get("mutual")), "knocked": bool(data.get("knocked"))}, None
        return None, {"own_code": "That’s your own code.", "already": "Already in your crew.",
                      "no_match": "That code doesn’t match anyone."}.get(err, "Couldn’t add. Try again.")

    def create_invite(self):
        """3.5.0: a one-time invite's code, or None (offline, or the day's
        ceiling). Whoever redeems it is crew with me at once."""
        try:
            status, data = self._call("POST", "/invites", {})
        except TransportError:
            return None
        code = str(data.get("code") or "")
        return code if status == 200 and re.fullmatch(r"[A-Z0-9]{10}", code) else None

    def redeem_invite(self, code):
        """(info, error), as add_friend: the invite's maker and I are crew
        (its first use), or I've added them and they add back (after)."""
        code = invite_code_from(code)
        if not code:
            return None, NO_INVITE
        status, data = self._call("POST", f"/invites/{code}/redeem")
        if status == 200:
            # used or old, it adds (knocked), and they add back
            return {"user_id": str(data["uid"]), "name": str(data.get("name") or "?"),
                    "mutual": bool(data.get("mutual")), "knocked": bool(data.get("knocked"))}, None
        return None, {"own_code": "That’s your own invite.",
                      "no_match": NO_INVITE}.get(data.get("error"), "Couldn’t add. Try again.")

    def add_back(self, uid):
        """Add someone by uid (Add back, a knock's Add). {uid, name, emoji,
        mutual} or None."""
        status, data = self._call("PUT", f"/friends/{uid}")
        return data if status == 200 else None

    def remove_friend(self, uid):
        status, _ = self._call("DELETE", f"/friends/{uid}")
        return status == 200

    # ---- cheers and knocks ----

    def send_cheer(self, to_uid, emoji, note=None, luck=False, guid=None, doodle=None):
        """One cheer; it replaces my last one to the same person. doodle
        (3.9.1): a drawing or a sign (clean_doodle), on a plain cheer only.
        True when it went; "plain" when it went without its doodle."""
        emoji = clean_emoji(emoji)
        if not emoji:
            return False  # nothing that isn't one emoji is ever sent
        body = {"emoji": emoji}
        note = clean_note(note, self.tip_max() if guid else NOTE_MAX)  # 3.11.3: a tip as long as this server takes
        if note:
            body["note"] = note
        if luck:
            body["luck"] = True
        if guid:
            body["guid"] = str(guid)[:40]
        doodle = None if luck or guid else clean_doodle(doodle)
        if doodle:
            body["doodle"] = doodle
        status, _ = self._call("POST", f"/cheers/{to_uid}", body)
        if status == 400 and doodle:
            # a Worker from before 3.9.1 turns the field away and writes nothing: the cheer still goes
            body.pop("doodle")
            status, _ = self._call("POST", f"/cheers/{to_uid}", body)
            return "plain" if status == 200 else False
        return status == 200

    def send_knock(self, to_uid, squad):
        status, _ = self._call("POST", f"/knocks/{to_uid}", {"squad": str(squad)})
        return status == 200

    def delete_knock(self, sender_uid):
        status, _ = self._call("DELETE", f"/knocks/{sender_uid}")
        return status == 200

    def report(self, uid, reason, note=""):
        """3.0.1: a report to Due Crew. The server stores nothing and tells
        no one; it mails their name, emoji and last cheer to us."""
        body = {"uid": str(uid), "reason": str(reason)}
        note = " ".join(str(note or "").split())[:REPORT_NOTE_MAX]
        if note:
            body["note"] = note
        status, _ = self._call("POST", "/reports", body)
        return status == 200

    def send_feedback(self, text, ver=""):
        """3.6.5, P6: feedback for the admin page. A POST that adds a row,
        so it's sent once. Returns the status (201 sent, 429 five today)."""
        body = {"text": str(text or "").strip()[:FEEDBACK_MAX]}
        if ver:
            body["ver"] = " ".join(str(ver).split())[:120]
        try:
            status, _ = self._call("POST", "/feedback", body)
        except TransportError as e:
            if e.status:
                return e.status  # 429: five today; 400: too long
            raise
        return status

    # ---- squads ----

    def create_squad(self, name):
        """The new squad, {"error": "too_many_squads"} when I'm in 20 already
        (3.9.5), or None."""
        status, data = self._call("POST", "/squads", {"name": name})
        if status == 409 and isinstance(data, dict) and data.get("error") == "too_many_squads":
            return {"error": "too_many_squads"}
        if status != 200:
            return None
        return {k: data[k] for k in ("id", "code", "name", "founder")}

    def peek_squad(self, code):
        """The join preview: (info-or-None, status). 404 = no such squad."""
        status, data = self._call("GET", f"/squads/peek?code={code}")
        if status != 200:
            return None, status
        return {"id": data["id"], "code": data["code"], "name": data.get("name") or "?",
                "founder": str(data.get("founder") or ""), "open": data.get("open") is True,
                "founder_name": str(data.get("founderName") or "")}, status

    def join_squad(self, sid, code=""):
        """200, or 403 when the door is locked (or I'm blocked, or the code
        doesn't match), 404 gone; 409 when I'm in 20 squads already, 429
        after a lot of tries (3.9.5). The code is what only a join sends."""
        try:
            return self._call("POST", f"/squads/{sid}/join", {"code": code})[0]
        except TransportError as e:
            if e.status == 429:  # the second review: _call raises it; the squad window has its own words for it
                return 429
            raise

    def leave_squad(self, sid):
        return self._call("DELETE", f"/squads/{sid}/members/{self.user_id}")[0] == 200

    def remove_member(self, sid, member_uid):
        return self._call("DELETE", f"/squads/{sid}/members/{member_uid}")[0] == 200

    def block_member(self, sid, member_uid):
        return self._call("POST", f"/squads/{sid}/block/{member_uid}")[0] == 200

    def set_founder(self, sid, member_uid):
        return self._call("PATCH", f"/squads/{sid}", {"founder": member_uid})[0] == 200

    def set_squad_open(self, sid, is_open):
        return self._call("PATCH", f"/squads/{sid}", {"open": bool(is_open)})[0] == 200

    def fetch_squad(self, sid, wk=""):
        """The squad and every member's row, or None when it's gone. Raises
        TransportError (status 403: I'm not in it any more). 3.6: with wk,
        the week's bingo card too (kept in the session, as from the board)."""
        status, data = self._call("GET", f"/squads/{sid}?wk={wk}" if wk else f"/squads/{sid}")
        if status == 404:
            return None
        if status != 200:
            raise TransportError(f"squad: {status}", status)
        return {"id": sid, "name": data.get("name") or "?", "founder": str(data.get("founder") or ""),
                "open": data.get("open") is True,
                "banned": [b for b in data.get("banned") or [] if isinstance(b, str)],
                "rows": [r for r in map(_clean_member, data.get("rows") or []) if r],
                "bingo": self._keep_card(data.get("bingo")) if wk else self.session.get("bingo")}

    def _keep_card(self, v):
        card = _bingo.clean_card(v)
        if card and card != self.session.get("bingo"):
            self.session["bingo"] = card
            self._save_session()
        return card or self.session.get("bingo")

    # ---- 3.1: plans (each one request, on a click) ----

    def put_tree(self, deck, tags, decks):
        """The deck's tag and subdeck names with card counts, for the
        builder. Names and counts only."""
        from .. import plans as P
        # 3.3: nested, each name once, so a deep deck's tags fit
        nt, _kept, _left = P.nest(tags)
        nd, _k2, _l2 = P.nest(decks, budget=40_000)
        status, data = self._call("PUT", "/plans/trees", {"deck": str(deck), "v": 2, "tags": nt, "decks": nd})
        if status == 400:
            # a 3.2 server: the old lists, as many as it takes
            first = sorted(tags, key=lambda r: (r[0].count("::"), -r[1]))[:5000]
            status, _ = self._call("PUT", "/plans/trees", {"deck": str(deck), "tags": first, "decks": decks[:5000]})
        return status == 200

    def site_link(self):
        """A one-time sign-in token for the site (five minutes, single use),
        or None. It goes in the URL's fragment and is never printed."""
        status, data = self._call("POST", "/auth/link")
        token = data.get("token") if status == 200 else None
        return token if isinstance(token, str) and token else None

    def open_table(self):
        """3.9.5, game night: (status, {code, key}) for a new table, its key
        what makes the TV the host. Sent once (a POST that may have landed
        isn't sent again); the key is never printed."""
        try:
            return self._call("POST", "/table", retry=False)
        except TransportError as e:
            if e.status == 429:  # ten an hour: the window says so
                return 429, {}
            raise

    def peek_plan(self, code):
        """(plan, status) for a code, before following. 404: no such plan,
        or one I may not follow (a squad plan outside the squad)."""
        code = normalize_code(code)
        status, data = self._call("GET", f"/plans/peek?code={code}")
        return (clean_plan(data) if status == 200 else None), status

    def follow_plan(self, code, team=False, sched=None, own=None):
        """3.7.6: `team` puts me on the plan's team too, which is what shares
        my progress with its authors (the reply says share: false when the
        team was full). 3.8.0: `own`, "ready" or "next", at my own pace."""
        body = {"code": normalize_code(code), "team": bool(team)}
        if sched is not None:
            body["sched"] = sched  # 3.2: my days and time
        if own in ("ready", "next"):
            body["own"] = own
        status, data = self._call("POST", "/plans/follow", body)
        if status == 200:
            self.session.pop("plans_hash", None)  # my progress goes out whole at the next sync
            self._save_session()
        return (clean_plan(data) if status == 200 else None), status

    def set_follow(self, plan_id, share=None, paused=None):
        """PATCH my follow: {share, paused} as the server has it, or None."""
        body = {k: bool(v) for k, v in (("share", share), ("paused", paused)) if v is not None}
        status, data = self._call("PATCH", f"/plans/{plan_id}/follow", body)
        if status != 200:
            return None
        if share:
            self.session.pop("plans_hash", None)  # sharing off cleared it on the server
        self._note_follow(plan_id, share=data.get("share") is True, paused=data.get("paused") is True)
        return {"share": data.get("share") is True, "paused": data.get("paused") is True}

    def set_schedule(self, plan_id, sched):
        """3.2: PATCH my schedule (None: no schedule, units open whole). The
        schedule as the server keeps it, or False when it didn't take."""
        status, data = self._call("PATCH", f"/plans/{plan_id}/follow", {"sched": sched})
        if status != 200:
            return False
        got = clean_sched(data.get("sched"))
        self._note_follow(plan_id, sched=got)
        return got

    def unfollow_plan(self, plan_id):
        status, _ = self._call("DELETE", f"/plans/{plan_id}/follow")
        if status == 200:
            self.session["plans"] = [p for p in self.session.get("plans") or [] if p.get("id") != plan_id]
            self._save_session()
        return status == 200

    def _note_follow(self, plan_id, **kw):
        """Keep the cached board plan in step with a change made here."""
        for p in self.session.get("plans") or []:
            if p.get("id") == plan_id:
                p.update(kw)
        self._save_session()

    def remember_plan(self, plan):
        """A plan just followed joins the cached board plans at once, so the
        Decks tab shows it before the next day's first refresh."""
        plans = [p for p in self.session.get("plans") or [] if p.get("id") != plan["id"]]
        plans.append(dict(plan, crewDone=plan.get("crewDone")))  # 3.9.5: None till three are counted
        self.session["plans"] = plans
        self.session["plan_offers"] = [o for o in self.session.get("plan_offers") or []
                                       if o.get("id") != plan["id"]]
        self._save_session()

    def add_plan_cards(self, plan_id, cards, unit=None, opens=None, search=None, n=0):
        """Single cards onto a date of a plan I wrote ([[guid, ord]]), or
        onto a new date. 3.3: or an Anki search, with how many it found
        here. (plan, status)."""
        body = ({"search": str(search), "n": int(n)} if search
                else {"cards": [[str(g), int(o)] for g, o in cards]})
        if unit:
            body["unit"] = str(unit)
        else:
            body["opens"] = str(opens)
        status, data = self._call("POST", f"/plans/{plan_id}/cards", body)
        return (clean_plan(data) if status == 200 else None), status

    def tag_plan_notes(self, plan_id, name, add=(), remove=()):
        """3.8.0: notes (by guid) put on one of a plan's own tags, made if new,
        or taken off it. (plan, status)."""
        body = {"name": str(name)[:40]}
        if add:
            body["add"] = [str(g) for g in add]
        if remove:
            body["remove"] = [str(g) for g in remove]
        status, data = self._call("POST", f"/plans/{plan_id}/tags", body)
        return (clean_plan(data) if status == 200 else None), status

    def set_days(self, plan_id, **fields):
        """G3, G4: PATCH my follow's own days (any of paused, shift, until,
        since, skipped, and 3.7.6's moved). The follow as the server has it, or None."""
        body = {k: v for k, v in fields.items() if k in ("paused", "shift", "until", "since", "skipped", "moved")}
        status, data = self._call("PATCH", f"/plans/{plan_id}/follow", body)
        if status != 200:
            return None
        got = dict(clean_days(data), paused=data.get("paused") is True)
        self._note_follow(plan_id, **got)
        return got

    def set_own(self, plan_id, own):
        """3.8.0: how the plan's cards open for me: None (its dates), "ready" or
        "next". The follow's days as the server has them, or None."""
        status, data = self._call("PATCH", f"/plans/{plan_id}/follow", {"own": own if own in ("ready", "next") else None})
        if status != 200:
            return None
        got = dict(clean_days(data), paused=data.get("paused") is True)
        self._note_follow(plan_id, **got)
        return got

    def set_early(self, plan_id, days):
        """3.3, C2: open each date `days` early (0-7). True when it took."""
        status, data = self._call("PATCH", f"/plans/{plan_id}/follow", {"early": int(days)})
        if status != 200:
            return False
        for p in self.session.get("plans") or []:
            if p.get("id") == plan_id:
                p["early"] = int(data.get("early") or 0)
        self._save_session()
        return True

    def answer_plan_invite(self, plan_id, yes):
        """3.8.1: my answer to an invite on the board: to co-write a plan, or to
        keep one handed to me. On the server's word the invite goes from the
        session; a yes writes the plan with me from now (the next board says so
        too). (plan, status): 404 when the invite was taken back meanwhile."""
        # the question it answers, as the board showed it: a stale "co-write?" Yes never takes the plan
        kind = next((x.get("kind") for x in self.session.get("plan_invites") or [] if x.get("id") == plan_id), None)
        body = {"yes": bool(yes), **({"kind": kind} if kind in ("coauthor", "owner") else {})}
        status, data = self._call("POST", f"/plans/{plan_id}/invite", body, retry=False)
        if status in (200, 404):
            self.session["plan_invites"] = [x for x in self.session.get("plan_invites") or [] if x.get("id") != plan_id]
            got = clean_plan(data) if status == 200 else None
            a = clean_authored(data) if got and yes and isinstance(data.get("doc"), dict) else None
            if a and not any(x.get("id") == a["id"] for x in self.session.get("plans_authored") or []):
                self.session["plans_authored"] = list(self.session.get("plans_authored") or []) + [a]  # Browse's items, now
            self._save_session()
            return got, status
        return None, status

    def plan_remark(self, plan_id, add=None, remove=None):
        """3.8.1: an author's note for the plan's followers, on a card ({card:
        [guid, ord], text}) or a tag ({tag, text}), or one taken off by its id.
        It rides the plan's doc, so followers get it with the plan. (plan, status)."""
        body = {"remove": str(remove)} if remove else {"add": dict(add or {})}
        status, data = self._call("POST", f"/plans/{plan_id}/remarks", body, retry=False)
        return (clean_plan(data) if status == 200 else None), status

    def put_ids(self, plan_id, units, counts=None, refs=None):
        """3.3, C5: the note ids behind a plan's tags, from my copy, and
        (3.4, D1) how many cards its searches find here. One request, only
        when they changed. True when it took."""
        body = {"units": units}
        if counts:
            body["counts"] = counts
        if refs:
            body["refs"] = refs  # 3.6.5: pasted ids as guid + card number
        status, _ = self._call("PUT", f"/plans/{plan_id}/ids", body)
        return status == 200

    # ---- 3.7.3: a plan's team (each one request, on a click) ----

    def team(self, plan_id, wk=""):
        """The team as its tab shows it, or None. Raises TransportError."""
        status, data = self._call("GET", f"/plans/{plan_id}/team" + (f"?wk={wk}" if wk else ""))
        return clean_team_view(data) if status == 200 else None

    def team_join(self, plan_id, wk=""):
        status, data = self._call("POST", f"/plans/{plan_id}/team" + (f"?wk={wk}" if wk else ""), retry=False)
        if status != 200:
            return status  # 409: the team is full
        self.session.setdefault("teams", {})[plan_id] = {"shown": 0, "of": 1, "streak": 0, "faces": [], "who": [], "act": [], "last": None}
        self._note_follow(plan_id, share=True, teamAsk=False)  # 3.7.6: on the team is sharing
        return clean_team_view(data)

    def team_leave(self, plan_id):
        status, _ = self._call("DELETE", f"/plans/{plan_id}/team")
        if status == 200:
            (self.session.get("teams") or {}).pop(plan_id, None)
            self._note_follow(plan_id, share=False, teamAsk=False)  # and stops sharing; No thanks too
        return status == 200

    def team_ask(self, plan_id, text, parent=None, guid=None, ord=0, topic=""):
        """A question to the team (a card's: guid + card number, a topic),
        or a reply. Never sent twice: it would post twice. The status."""
        body = {"text": str(text)}
        if parent:
            body["parent"] = int(parent)
        elif guid:
            body.update(guid=str(guid)[:40], ord=int(ord or 0))
        if topic and not parent:
            body["topic"] = str(topic)[:80]
        status, _ = self._call("POST", f"/plans/{plan_id}/asks", body, retry=False)
        return status

    def team_remove(self, plan_id, ask_id):
        status, _ = self._call("DELETE", f"/plans/{plan_id}/asks/{int(ask_id)}")
        return status == 200

    def team_helped(self, plan_id, ask_id, on):
        status, _ = self._call("POST", f"/plans/{plan_id}/asks/{int(ask_id)}/helped", {"on": bool(on)})
        return status == 200

    def plan(self, plan_id):
        """3.8.1: one plan as its page has it, every field of its doc (/plans/mine
        leaves a date's single cards and note ids out). Raises TransportError."""
        status, data = self._call("GET", f"/plans/{plan_id}")
        if status != 200:
            raise TransportError(f"plan: {status}", status)
        return clean_plan(data)

    def my_plans(self):
        """[plan]: the plans I wrote and the ones I follow. Raises TransportError."""
        status, data = self._call("GET", "/plans/mine")
        if status != 200:
            raise TransportError(f"plans: {status}", status)
        return [p for p in map(clean_plan, data.get("plans") or []) if p]


def _now_iso():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

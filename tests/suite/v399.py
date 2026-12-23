"""The suite: 3.9.9 on: calm offline, what gets used, Magic search's field."""

from due_crew import board
import srcs
import datetime
import json
import os
import re
import sys
import tempfile
import types

from .base import REPO, TODAY, as_board, check, make_user_col, new_client, world
from .board import _day, _plan_units


def test_calm_offline_v399():
    """3.9.9 (Off the Board, 11, the maintainer's pick): when Due Crew can't be reached
    the board says so in a line on top of every tab (the foot's "Couldn't
    sync" was the only word), with when a refresh last got through and Try
    now; a cheer sent then waits, marked on its crewmate's row, and goes
    with the next refresh that gets an answer. Only no answer at all, or the
    server away, holds a cheer: a refusal, a sign-in gone or a ceiling
    would only be refused again."""
    import inspect
    import time as _time
    import due_crew as dc
    from due_crew import app as A, social as S
    from due_crew.backend.shapes import TransportError
    from due_crew.board import draw as D
    from due_crew.app import _state
    labels = [(TODAY - datetime.timedelta(days=i)).isoformat() for i in range(7)]
    tomorrow = (TODAY + datetime.timedelta(days=1)).isoformat()
    day = {labels[0]: {"reviews": 40, "studyTimeMs": 600000, "retention": 90.0, "streak": 3}}
    base = {"days": day, "last_updated": "", "decks": [], "paused": False, "room": None}
    ents = [dict(base, user_id="me", name="Sammy", you=True), dict(base, user_id="dre", name="Dre", you=False),
            dict(base, user_id="kai", name="Kai", you=False)]
    data = {"entries": ents, "labels": labels, "tomorrow": tomorrow, "pending": [], "decks": {}, "my_friends": []}
    now = _time.mktime((2026, 11, 8, 18, 0, 0, 0, 0, -1))
    at = _time.mktime((2026, 11, 8, 15, 10, 0, 0, 0, -1))
    check("offline: when a refresh last got through, as a person says it (today, this week, before)",
          D._clock(at, now) == "15:10" and D._clock(at - 2 * 86400, now) == "Fri 15:10"
          and D._clock(at - 9 * 86400, now) == "30 Oct" and D._clock(0, now) == "", D._clock(at, now))
    line = D.offline_html(at, now)
    check("offline: the line says it plainly, when, and Try now refreshes (the board's own command)",
          "Can’t reach Due Crew. Your studying still counts and sends when it’s back. Last refresh 15:10."
          in line and "duecrew:refresh|" in line and "Try now" in line and 'role="status"' in line)
    page = board.render(data, {"period": "today"}, at, offline=True, notice={"id": 1, "text": "Hi"})
    calm = board.render(data, {"period": "today"}, at)
    check("offline: on top of the board, above even the admin's notice; nothing when a refresh got through",
          "dc-wrap off" in page and page.index("dc-wrap off") < page.index("dc-wrap notice")
          and "dc-wrap off" not in calm and "#due-crew .dc-wrap.off" in page)
    held = board.render(dict(data, held={"dre"}), {"period": "today"}, at)
    rows = {u: next(r for r in re.findall(r"<tr class=\"[^\"]*\">.*?</tr>", held, re.S) if n in r)
            for u, n in (("dre", "Dre"), ("kai", "Kai"))}
    check("offline: a held cheer's crewmate shows Waiting to send, on a line of its own; the others the usual pill",
          board.CHEER_IC + " Waiting<span class=\"ts\"> to send</span>" in rows["dre"] and 'class="dc-cpill held"' in rows["dre"]
          and "waiting to send" in rows["dre"] and "a.dc-cpill.held .ts { display: none; }" in held
          and rows["dre"].startswith('<tr class="') and " ch" in rows["dre"].split('"')[1]
          and board.CHEER_IC + "</a>" in rows["kai"] and "Waiting to send" not in rows["kai"]
          and "#due-crew tr.ch a.dc-cpill.held" in held)

    # holding: what's held, what isn't, and sending them when a refresh gets through
    sent, tips, answers = [], [], []
    cl = types.SimpleNamespace(session={}, user_id="me", _save_session=lambda: None)

    def send_cheer(to, emoji, note=None, luck=False, guid=None, doodle=None):
        sent.append((to, emoji, note, luck, guid))
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    cl.send_cheer = send_cheer
    saved = (S.client, S._bg, S.tooltip, A.swap, dict(_state))
    try:
        S.client = lambda: cl
        S._bg = lambda job, done=None: done(job()) if done else job()
        S.tooltip = lambda t, **k: tips.append(t)
        A.swap = lambda c: None
        _state["labels"] = labels
        answers[:] = [TransportError("no network")]
        S._send_cheer("dre", "Dre", "\U0001F389", "go")
        after_net = (S.held_uids(), tips[-1])
        answers[:] = [TransportError("server busy", 503)]
        S._send_cheer("kai", "Kai", "\U0001F525")
        after_5xx = S.held_uids()
        for err in (TransportError("slow down", 429), TransportError("signed out", 401)):
            answers[:] = [err]
            S._send_cheer("max", "Max", "\U0001F389")
        refused = S.held_uids()
        answers[:] = [TransportError("no network")]
        S._send_cheer("dre", "Dre", "\U0001F340", "newer")  # a second to the same crewmate replaces the first
        one_each = [(h["to"], h["emoji"], h["note"]) for h in S.held_cheers()]
        sent.clear()
        answers[:] = [True, TransportError("no network")]  # in the order held: Kai's goes; Dre's gets no answer again
        n = S.send_held(labels[0])
        resend = (n, [s[0] for s in sent], S.held_uids())
        cl.session["cheers_held"]["list"][0]["day"] = (TODAY - datetime.timedelta(days=4)).isoformat()
        sent.clear()
        stale = (S.send_held(labels[0]), sent[:], S.held_uids())
        cl.session["cheers_held"] = {"uid": "someone-else", "list": [{"to": "dre", "emoji": "x", "day": labels[0]}]}
        other = (S.held_uids(), S.send_held(labels[0]))
    finally:
        S.client, S._bg, S.tooltip, A.swap = saved[:4]
        _state.clear()
        _state.update(saved[4])
    check("offline: no answer holds a cheer, and says so with who it's for",
          after_net[0] == {"dre"} and "sends when Due Crew is back" in after_net[1] and "Dre" in after_net[1], after_net)
    check("offline: the server away (5xx) holds one too; a ceiling (429) or a sign-in gone (401) doesn't",
          after_5xx == {"dre", "kai"} and refused == {"dre", "kai"}, (after_5xx, refused))
    check("offline: one held a crewmate, the newest (the server keeps one a pair as well)",
          sorted(one_each) == [("dre", "\U0001F340", "newer"), ("kai", "\U0001F525", "")], one_each)
    check("offline: a refresh that gets through sends each held cheer as it was; one with no answer again waits again",
          resend[0] == 2 and resend[1] == ["kai", "dre"] and resend[2] == {"dre"}, resend)
    check("offline: a cheer held more than three days goes unsent; another sign-in's are never sent",
          stale[0] == 0 and stale[1] == [] and stale[2] == set() and other == (set(), 0), (stale, other))
    src = inspect.getsource(dc._sync_failed) + inspect.getsource(dc._commit) + inspect.getsource(dc._after_push)
    check("offline: a refresh with no answer sets the line (not when the sign-in's gone); any answer clears it and "
          "sends what's held",
          '_state["offline"] = not client().session_dead' in inspect.getsource(dc._sync_failed)
          and "offline=False" in inspect.getsource(dc._commit) and src.count("send_held(labels[0])") == 2
          and 'offline=bool(_state.get("offline"))' in inspect.getsource(dc._board_html))
def test_know_when_it_breaks_v399():
    """3.9.9, Know when it breaks: each install counts its
    own failures by code, never by content (errs.py); the first sync after a
    day ends sends that day's counts once, behind Privacy's switch, and only
    to a Worker that has said it takes them (errs_flow.py, api.push). The
    Worker's side is restated in tests/fakes.py and proved in
    worker/test/field.test.ts."""
    import contextlib
    import io
    import time as _time
    from urllib.parse import quote
    import due_crew as dc
    from due_crew import app as appmod, errs, errs_flow, sheets, team_flow
    from due_crew.backend.shapes import TransportError
    from due_crew.planner import remote
    from aqt.deckbrowser import DeckBrowser
    CARD = "The external iliac artery <b>becomes</b> the femoral · Sam's /Users/sam/Anki"
    WORDS = ("iliac", "femoral", "the maintainer's", "Users", "becomes", "secret", "ZZCODE", "<b>", "artery")
    was = dict(errs._now)
    tmp = tempfile.mkdtemp()
    t = errs.Tally(os.path.join(tmp, "errs.json"))
    errs.use(t, on=True)
    errs.after(None)
    seen = []  # every code counted here, for the last check
    add = t.add
    t.add = lambda code, day, n=1: (seen.append(code), add(code, day, n))[1]
    col_was, state_was = dc.mw.col, dc.mw.state
    dc.mw.col, dc.mw.state = None, "deckBrowser"  # the day as errs.set_day says it, no collection to read

    real = (datetime.datetime.now() - datetime.timedelta(hours=4)).date()
    D, Y, Y2 = real.isoformat(), (real - datetime.timedelta(days=1)).isoformat(), (real - datetime.timedelta(days=2)).isoformat()
    errs.set_day(_time.time() + 3600, D)  # today is D for an hour (mw.col is none here)
    try:
        # ---- codes: the alphabet, and built from our own names ----
        check("errs: a code is [a-z0-9_.:-], 80 at most; anything else is none",
              errs.clean_code("save:bad_plan") == "save:bad_plan" and errs.clean_code("x" * 80) == "x" * 80
              and not any(errs.clean_code(c) for c in ("x" * 81, "Save:x", "req:/plans", "a b", "", "py:é", None, 7)))
        check("errs: req codes name the route as the Worker does, never an id, a code or a query",
              errs.req_code("/plans/p123secret/notes/77", 400) == "req:plans.:id.notes.:n:400"
              and errs.req_code("/plans/trees", 500) == "req:plans.trees:500"
              and errs.req_code("/plans/mine", 404) == "req:plans.mine:404"
              and errs.req_code("/board?decks=1&wk=2026-W45&got=9&pv=abc", "offline") == "req:board:offline"
              and errs.req_code("/codes/ZZCODE99/add", 404) == "req:codes.:code.add:404"
              and errs.req_code("/squads/s1/members/u2", 403) == "req:squads.:id.members.:id:403"
              and errs.req_code("/nope/zz", 404) == "req:other:404" and errs.req_code("/sync", 999) == "req:sync:other"
              and errs.req_code("/sync", "timeout") == "req:sync:timeout")
        # the routes are the Worker's: every one of index.ts is one of ROUTES, and none more
        ts = open(os.path.join(REPO, "worker", "src", "index.ts"), encoding="utf-8").read()
        found = set()
        for raw in re.findall(r'(?:authed|open)\("[A-Z]+", r\([`"]([^`"]+)[`"]\)', ts):
            def name(m):
                g = m.group(0)
                return ":code" if ("{1,12}" in g and "A-Za-z0-9" in g) or "A-Za-z]{4}" in g else ":n" if "d{" in g or "[0-9]{1," in g else ":id"
            found.add(re.sub(r"\([^)]*\)", name, raw.replace("${ID}", ":id")))
        check("errs: ROUTES is the Worker's routes (worker/src/index.ts), both ways",
              len(found) > 100 and found == set(errs.ROUTES), sorted(found ^ set(errs.ROUTES)))

        # an exception the add-on caught and printed: where it was and its type, never its message.
        # A sheet's answer whose step raises (sheets.answer catches it), sent as the board sends it
        def boom():
            raise ValueError(CARD)
        board_was = appmod._decks[0]
        appmod._decks[0] = True
        err = io.StringIO()
        try:
            sheets.confirm("Sure?", "x", "Yes", boom)
            sid = next(iter(sheets._open))
            with contextlib.redirect_stderr(err):
                dc._on_js(False, as_board(f"duecrew:sheet:{sid}:" + quote(json.dumps({"ok": True}), safe="")), DeckBrowser())
        finally:
            appmod._decks[0] = board_was
            sheets._open.clear()
        check("errs: a caught exception prints as before (its words on this computer only) and counts by place and type",
              "Traceback" in err.getvalue() and "iliac" in err.getvalue() and t.of(D).get("py:sheets:lambda:valueerror") == 1,
              (t.of(D), err.getvalue()[-200:]))
        ns = {}
        exec(compile("def plan_step():\n    raise KeyError('" + CARD.replace("'", "") + "')\n",
                     os.path.join(errs.ROOT, "planner", "flow.py"), "exec"), ns)
        try:
            ns["plan_step"]()
        except KeyError:
            kind, _e, tb = sys.exc_info()
            deep = errs.py_code(kind, tb)
        try:
            raise TransportError(CARD)
        except TransportError:
            kind, _e, tb = sys.exc_info()
            outside = errs.py_code(kind, tb)
        check("errs: the deepest frame in the add-on's folder, a subfolder's file named with it; none in it is other",
              deep == "py:planner.flow:plan_step:keyerror" and outside == "py:other:other:transporterror", (deep, outside))

        # board commands: a name of the table's with values that don't pass, or one bucket for any other
        dc._on_js(False, as_board("duecrew:iliacsecret:" + quote(CARD, safe="")), DeckBrowser())
        dc._on_js(False, as_board("duecrew:femoralsecret"), DeckBrowser())
        dc._on_js(False, as_board("duecrew:sort:nonsense"), DeckBrowser())
        Previewer = type("Previewer", (), {})
        dc._on_js(False, "duecrew:arterysecret:x", Previewer())  # a card's page: refused before the table, not counted
        check("errs: cmd:<name>:bad for the table's own name, cmd:unknown for any other (it could be a card's), "
              "and a card page's message is no board command",
              t.of(D).get("cmd:unknown") == 2 and t.of(D).get("cmd:sort:bad") == 1, t.of(D))

        # requests that failed, through the client against the fake Worker
        store = world({"sam": "Sammy", "dre": "Dre"})
        store.today = D
        cl = new_client(store, "sam", "Sammy")
        labels = [D, Y]
        store.fail_status = 503
        try:
            cl.plan("psecret123")
        except TransportError:
            pass
        store.fail_status = None
        for down in (True, "connect"):
            store.down = down
            try:
                cl.fetch_board(labels)
            except TransportError:
                pass
        store.down = False
        cl.add_friend("ZZCODE99")
        check("errs: a request that failed, by route and status, offline or timeout; once each, not once a try",
              t.of(D).get("req:plans.:id:503") == 1 and t.of(D).get("req:board:offline") == 1
              and t.of(D).get("req:board:timeout") == 1 and t.of(D).get("req:codes.:code.add:404") == 1, t.of(D))

        # a plan save the server refused: its error when the window has words for it, else save:other
        pid, _c = store.add_plan("sam", "Heme", "Big Step 1", _plan_units())
        said = remote.save(new_client(store, "dre", "Dre"), pid, 1, {"deck": "Big Step 1", "units": []}, "x")
        remote._refused({"error": "<b>" + CARD})
        remote._view(400, {"error": "not_owner"})
        refused = [c for c in t.of(D) if c.startswith("save:")]
        check("errs: a refused save is save:<its error>, a word of the window's; any other error is save:other",
              said[0] == "refused" and "save:other" in refused and "save:not_owner" in refused
              and all(c[5:] in remote.SAVE_CODES or c == "save:other" for c in refused) and len(refused) == 3, refused)

        # ---- the tally: caps, days, the file ----
        cap = errs.Tally()
        for i in range(60):
            cap.add(f"c{i}", Y)
        cap.add("c0", Y, 20000)
        cap.add("Not A Code", Y)
        day = cap.of(Y)
        check("errs: 50 codes a day at most (the 50th holds the rest), each count at most 9,999, no code that isn't one",
              len(day) == 50 and day["errs:more"] == 11 and day["c0"] == 9999 and "c55" not in day, (len(day), day.get("errs:more")))
        held = errs.Tally()
        for n in range(11):
            held.add("a", (real - datetime.timedelta(days=n)).isoformat())
        ready = held.ready(D)
        check("errs: today and the 7 days before are held; a sync sends the 7 that are over, older ones go unsent",
              len(held.days) == 8 and sorted(ready) == [(real - datetime.timedelta(days=n)).isoformat() for n in range(7, 0, -1)]
              and D not in ready, sorted(held.days))
        path = os.path.join(tmp, "bad.json")
        with open(path, "w") as f:
            json.dump({"v": 1, "days": {Y: {"ok:a": 2, "Bad Code": 1, "z": 0, "y": "3", "w": True}, "nope": {"a": 1}}}, f)
        with open(os.path.join(tmp, "junk.json"), "w") as f:
            f.write("{not json")
        t.save()
        check("errs: kept in a small file, read back as written; a file not ours, or bad parts of one, read as nothing",
              errs.Tally(t.path).days == t.days and errs.Tally(path).days == {Y: {"ok:a": 2}}
              and errs.Tally(os.path.join(tmp, "junk.json")).days == {})

        # ---- the day: Anki's, from any thread ----
        errs.set_day(1_800_000_000, "2026-11-07")
        rolled = (errs.today(1_800_000_000 - 1), errs.today(1_800_000_000), errs.today(1_800_000_000 + 2 * 86400 + 5))
        errs.set_day(_time.time() - 1, Y)  # the rollover just passed, and nobody read the collection since
        errs.count("rollover:test")
        errs.set_day(_time.time() + 3600, D)
        check("errs: a count lands on Anki's day: the cutoff last read, a day on for each day past it",
              rolled == ("2026-11-07", "2026-11-08", "2026-11-10") and t.of(D).get("rollover:test") == 1
              and "rollover:test" not in t.of(Y), rolled)

        # ---- sending: once, finished days only, only to a Worker that takes them ----
        conf = {}
        V = errs.clean_version(appmod.ADDON_VERSION)
        glue = (appmod.client, appmod.cfg, sheets.confirm)
        shown = []
        appmod.client, appmod.cfg = (lambda: cl), (lambda: conf)
        sheets.confirm = lambda title, text, yes, then, **k: shown.append((title, text))
        try:
            t.clear()
            t.add("save:bad_plan", Y, 2)
            t.add("req:plans.:id:400", Y, 2)
            t.add("py:plan_flow:maybe_morning:keyerror", Y2)
            t.add("cmd:unknown", D)
            cl.session.pop("errs_ok", None)
            gate = errs_flow.for_sync(conf)
            errs_flow.see_what_went()
            check("errs: before /board says the Worker takes them, none go, and See what went says why",
                  gate == {} and "server doesn’t take them yet" in shown[-1][1], shown[-1])
            cl.fetch_board(labels)
            check("errs: /board's errs: true is kept in the session", cl.session.get("errs_ok") is True)
            dc._on_js(False, as_board("duecrew:errsee"), DeckBrowser())  # Settings › Privacy's See what went
            title, text = shown[-1]
            sending = errs_flow.for_sync(conf)
            n = len(store.log)
            ok, _gone = cl.push(labels, conf, stats=types.SimpleNamespace(reviews=3, time_ms=60000, accuracy=90.0, streak=2,
                                                                         new_cards=0), version="3.9.9", **sending)
            body = store.bodies[-1][2]
            listed, at = {}, None
            for line in text.split("\n"):
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", line):
                    at = line
                elif " × " in line and at:
                    code, count = line.rsplit(" × ", 1)
                    listed.setdefault(at, {})[code] = int(count.replace(",", ""))
            check("errs: the day's first sync carries the days that are over, in one request; today's wait",
                  ok and len(store.log) - n == 1 and store.log[-1][:2] == ("POST", "/sync")
                  and body["errs"]["days"] == {Y: {"save:bad_plan": 2, "req:plans.:id:400": 2},
                                               Y2: {"py:plan_flow:maybe_morning:keyerror": 1}}
                  and body["errs"]["v"] == V, body.get("errs"))
            check("errs: See what went lists exactly what that sync sent",
                  title == errs.SHEET_TITLE and listed == body["errs"]["days"] and f"Due Crew {body['errs']['v']}" in text,
                  (listed, text))
            check("errs: the Worker (the fake) keeps them added up, a person once, no uid",
                  store.field[(Y, V, "save:bad_plan")] == [2, 1]
                  and all("sam" not in k for key in store.field for k in key))
            check("errs: once sent they're gone; today's are still kept", sorted(t.days) == [D], sorted(t.days))
            cl.push(labels, conf, version="3.9.9", **errs_flow.for_sync(conf))
            check("errs: the day's next sync carries none", "errs" not in store.bodies[-1][2])
            errs.set_day(_time.time() + 3600, (real + datetime.timedelta(days=1)).isoformat())
            store.today = (real + datetime.timedelta(days=1)).isoformat()
            cl.push(labels, conf, version="3.9.9", **errs_flow.for_sync(conf))
            check("errs: the next day's first sync carries the day before",
                  store.bodies[-1][2].get("errs", {}).get("days") == {D: {"cmd:unknown": 1}} and t.days == {})
            nxt = (real + datetime.timedelta(days=1)).isoformat()

            # a lost reply: it landed, so it never goes again (a person's day counts once); never got out, it goes later
            t.add("lost:reply", D)
            sending = errs_flow.for_sync(conf)
            store.lose_replies, n = 1, len(store.log)
            ok, _gone = cl.push(labels, conf, version="3.9.9", **sending)
            check("errs: an answer that never came: the counts are taken as sent, the rest goes once more",
                  ok and len(store.log) - n == 2 and "errs" not in store.bodies[-1][2] and D not in t.days
                  and store.field[(D, V, "lost:reply")] == [1, 1], (store.log[-2:], t.days))
            t.add("never:out", D)
            store.down = "connect"
            try:
                cl.push(labels, conf, version="3.9.9", **errs_flow.for_sync(conf))
            except TransportError:
                pass
            store.down = False
            errs_flow._flying.clear()  # the next sync is more than a push's while later
            cl.push(labels, conf, version="3.9.9", **errs_flow.for_sync(conf))
            check("errs: a sync that never got out keeps them, and the next one sends them",
                  store.field.get((D, V, "never:out")) == [1, 1] and D not in t.days, t.days)
            t.add("two:syncs", D)
            first, second = errs_flow.for_sync(conf), errs_flow.for_sync(conf)
            check("errs: two syncs at once don't both send a day", bool(first) and second == {})
            first["errs_sent"]()

            # a Worker put back to one from before: its sync turns errs away; the rest goes, and none till it says so
            store.takes_errs = False
            t.add("old:worker", D)
            sending = errs_flow.for_sync(conf)
            n = len(store.log)
            ok, _gone = cl.push(labels, conf, version="3.9.9", **sending)
            check("errs: an older Worker refuses a sync with errs: sent again without them, the flag off, the counts kept",
                  ok and len(store.log) - n == 2 and cl.session.get("errs_ok") is False and "errs" not in store.bodies[-1][2]
                  and t.of(D).get("old:worker") == 1, store.log[-2:])
            cl.fetch_board(labels)
            errs_flow._flying.clear()
            n = len(store.log)
            ok, _gone = cl.push(labels, conf, version="3.9.9", errs={"days": {D: {"old:worker": 1}}, "v": "3.9.9"})
            check("errs: without the flag nothing goes, whatever's handed to the push: one request, no errs",
                  ok and len(store.log) - n == 1 and "errs" not in store.bodies[-1][2] and errs_flow.for_sync(conf) == {})
            store.takes_errs = True
            cl.fetch_board(labels)
            dropped = []
            n = len(store.log)
            ok, _gone = cl.push(labels, conf, version="3.9.9", errs={"days": {"nope": {"a": 1}}, "v": "3.9.9"},
                                errs_sent=lambda: dropped.append(1))
            check("errs: counts the Worker won't take (bad_errs) go no further; the sync goes without them",
                  ok and dropped == [1] and len(store.log) - n == 2 and "errs" not in store.bodies[-1][2])
            t.clear()

            # Privacy's switch: off, nothing is counted, kept or sent
            t.add("before:off", Y)
            saved = (dc._swap, dc.cfg, dc.save_cfg)
            dc._swap, dc.cfg, dc.save_cfg = (lambda c, focus=None: None), (lambda: conf), (lambda c, **k: None)
            try:
                dc._on_js(False, as_board("duecrew:set:send_errs:0"), DeckBrowser())
            finally:
                dc._swap, dc.cfg, dc.save_cfg = saved
            errs.count("while:off")
            cl.push(labels, conf, version="3.9.9", **errs_flow.for_sync(conf))
            errs_flow.see_what_went()
            check("errs: Send what went wrong off (its switch, through the board): nothing kept, counted or sent",
                  conf.get("send_errs") is False and t.days == {} and "errs" not in store.bodies[-1][2]
                  and "is off" in shown[-1][1], (conf, t.days, shown[-1]))
            conf["send_errs"] = True
            errs.switch(True)
            errs.count("back:on")
            check("errs: on again, it counts from then", t.days == {nxt: {"back:on": 1}}, t.days)
            t.clear()
        finally:
            appmod.client, appmod.cfg, sheets.confirm = glue

        # the glue: _on_sync_done hands the push what for_sync gives
        pushes = []
        names = ("client", "cfg", "_profile_files", "_awaiting_phone", "refresh_board", "_pushed", "_closing", "_last_attempt")
        saved = {k: getattr(dc, k) for k in names}
        saved_mods = (dc.mw.col, dc.account.ready, dc.plan_flow.for_sync, dc.plan_flow.maybe_morning, dc.crew_cards.for_sync,
                      dc.bingo_flow.for_row, team_flow.for_sync, errs_flow.for_sync)
        dc.mw.col, dc.client, dc.cfg, dc._profile_files = make_user_col([TODAY]), (lambda: cl), (lambda: {}), (lambda: tmp)
        dc._awaiting_phone = lambda: False
        dc.account.ready = lambda: True
        dc.refresh_board = lambda **kw: pushes.append(kw)
        dc.plan_flow.for_sync = lambda: None
        dc.plan_flow.maybe_morning = lambda *a, **k: None
        dc.crew_cards.for_sync = lambda c, light=False: {"stuck": ["g1"]}
        dc.bingo_flow.for_row = lambda c: None
        team_flow.for_sync = lambda c: None
        marker = object()
        errs_flow.for_sync = lambda c: {"errs": {"days": {Y: {"a": 1}}, "v": "3.9.9"}, "errs_sent": marker}
        try:
            dc._on_sync_done(light=True)
            errs_flow.for_sync = lambda c: {}
            dc._on_sync_done(light=True)
        finally:
            for k, v in saved.items():
                setattr(dc, k, v)
            (dc.mw.col, dc.account.ready, dc.plan_flow.for_sync, dc.plan_flow.maybe_morning, dc.crew_cards.for_sync,
             dc.bingo_flow.for_row, team_flow.for_sync, errs_flow.for_sync) = saved_mods
        check("errs: a sync's extras carry for_sync's errs beside the rest, and nothing when it has none",
              len(pushes) == 2 and pushes[0]["extras"]["errs_sent"] is marker and pushes[0]["extras"]["stuck"] == ["g1"]
              and "errs" not in pushes[1]["extras"], [p.get("extras") for p in pushes])

        # the Privacy row and its default
        from due_crew import account, settings_model
        on_html = board.settings_html({"tab": "privacy", "signed_in": True}, {})
        off_html = board.settings_html({"tab": "privacy", "signed_in": True}, {"send_errs": False})
        check("errs: Privacy's row: Send what went wrong, its line, See what went, the switch as set (on by default)",
              "Send what went wrong, and what gets used" in on_html and "Never your cards, plans or crew." in on_html
              and "duecrew:errsee" in on_html and "duecrew:set:send_errs:0" in on_html and "duecrew:set:send_errs:1" in off_html
              and errs.wanted({}) is errs.SEND_DEFAULT and errs.SEND_DEFAULT is True)
        check("errs: the switch is the account's (every computer), a Settings switch, never Reset board's",
              "send_errs" in account.ACCOUNT_KEYS and account.clean({"send_errs": False}) == {"send_errs": False}
              and settings_model.change(["set", "send_errs", "0"], {}) == {"send_errs": False}
              and "send_errs" not in settings_model.change(["setreset"], {}))
        idx = board.settings_index({"signed_in": True}, {})
        check("errs: Find a setting finds it", any(x["l"] == "Send what went wrong, and what gets used" and "errors" in x["k"] for x in idx)
              and any(x["l"] == "See what went" for x in idx))

        # nothing a card or a request said is in any code made here, or in what went
        made = set(seen) | {k[2] for k in store.field}
        sent = json.dumps([b for m, p, b in store.bodies if p == "/sync" and b and "errs" in b])
        check("errs: no code carries a message, a card's words, a command a card sent, an id or a friend code",
              made and all(errs.clean_code(c) for c in made)
              and not any(w.lower() in (c + sent).lower() for c in made for w in WORDS), sorted(made))
    finally:
        errs._now.clear()
        errs._now.update(was)
        errs_flow._flying.clear()
        dc.mw.col, dc.mw.state = col_was, state_was


def test_in_the_field_panel_v399():
    """3.9.9: the admin Inbox's In the field, yesterday (fieldPanel in
    site/public/app.js), run in node on a small DOM: a code a row with its
    counts and versions, the line of codes new since the day before, and
    what the server sends set as text, never as HTML. Needs node."""
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        print("SKIP In the field panel: no node")
        return
    js = open(os.path.join(REPO, "site", "public", "app.js"), encoding="utf-8").read()
    src = (js[js.index("function h(tag, attrs, ...kids) {"):js.index("function page(")]
           + js[js.index("const MONTHS ="):js.index("\n", js.index("const DAYS ="))] + "\n"
           + js[js.index("function fieldPanel() {"):js.index("/** 3.11.8: what gets used, four weeks")])
    dom = r"""
class Node { constructor() { this.kids = []; }
  append(...k) { for (const x of k) this.kids.push(x instanceof Node ? x : new Text(String(x))); }
  replaceChildren(...k) { this.kids = []; this.append(...k); }
  get textContent() { return this.kids.map((c) => c.textContent).join(""); } }
class Text extends Node { constructor(t) { super(); this.t = t; } get textContent() { return this.t; } }
class El extends Node { constructor(tag) { super(); this.tag = tag; this.className = ""; this.attrs = {}; }
  setAttribute(k, v) { this.attrs[k] = v; } addEventListener() {} }
globalThis.Node = Node;
globalThis.document = { createElement: (t) => new El(t) };
const tags = (n) => (n instanceof El ? [n.tag, ...n.kids.flatMap(tags)] : []);
const text = (n) => n.textContent;
"""
    days = {"day": "2026-11-07", "before": "2026-11-06", "beforeCodes": 2,
            "rows": [{"code": "save:bad_plan", "n": 345, "people": 3, "versions": ["3.9.10", "3.9.9"]},
                     {"code": "<img src=x onerror=alert(1)>", "n": 1, "people": 1, "versions": ["3.9.9"]}],
            "new": ["<img src=x onerror=alert(1)>"]}
    cases = [days, dict(days, beforeCodes=0, new=[r["code"] for r in days["rows"]]),
             {"day": "2026-11-07", "before": "2026-11-06", "beforeCodes": 0, "rows": [], "new": []},
             dict(days, new=[])]
    prog = (dom + src + "\nconst cases = " + json.dumps(cases) + ";\n(async () => { const out = [];"
            " for (const c of cases) { globalThis.api = async () => c; const box = fieldPanel();"
            " await new Promise((r) => setTimeout(r, 0)); out.push({ text: text(box), tags: tags(box) }); }"
            " console.log(JSON.stringify(out)); })();")
    run = subprocess.run([node, "-e", prog], capture_output=True, text=True, timeout=60)
    try:
        got = json.loads(run.stdout)
    except ValueError:
        got = None
    ok = isinstance(got, list) and len(got) == 4
    full, fresh, empty, same = got if ok else ({}, {}, {}, {})
    check("in the field: yesterday's codes, a row each, most first, with times, people and versions",
          ok and "In the field, yesterday" in full["text"] and "Sat 7 Nov · 2 codes" in full["text"]
          and "save:bad_plan34533.9.10, 3.9.9" in full["text"], (got, run.stderr[-400:]))
    check("in the field: a line for the codes new since the day before; none to compare with, it says so; none new, it says so",
          ok and "New since Fri 6 Nov: <img src=x onerror=alert(1)>" in full["text"]
          and "Nothing came in for Fri 6 Nov, so nothing to compare with." in fresh["text"] and "New since" not in fresh["text"]
          and "Nothing new since Fri 6 Nov." in same["text"], got)
    check("in the field: an empty day says so, with no stray null",
          ok and "Nothing went wrong, or nothing has come in yet." in empty["text"] and "null" not in empty["text"]
          and "undefined" not in "".join(g["text"] for g in got), got)
    check("in the field: what the server sends is text, never HTML (no element made from it); the Inbox opens with it",
          ok and "img" not in sum((g["tags"] for g in got), []) and full["tags"].count("code") == 2
          and "fieldPanel()" in js[js.index("inbox: ["):js.index("\n", js.index("inbox: ["))], got)


def test_every_press_has_its_part():
    """3.11.8: what gets used (uses.py): each command the add-on can send is named once, under the part it uses or
    with why it's nobody's (put away, sent by the page), so a new button can't go uncounted or be counted as
    another part's, as matching by first letters did. And what's counted away from the pages: the menus, a deck's
    own heat map, an AI app's asks."""
    import glob
    import due_crew as dc
    from due_crew import errs, uses
    names = set(dc.BOARD_CMDS) | set(dc.plan_flow.PLAN_CMDS) | {"veiltap", "lookopen", "dancechip"}
    src = {p: open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(REPO, "due_crew", "**", "*.py"), recursive=True)}
    for path, text in src.items():
        if os.sep + os.path.join("planner", "") in path:
            continue  # the plan window's own bridge (dcplan:): it counts as planwin, opened
        for rx in (r'_pycmd\(\s*f?["\']([a-z0-9]+)', r'duecrew:([a-z0-9]+)', r'"(?:cmd|actcmd)":\s*f?"([a-z0-9]+)', r'\bcmd == "([a-z0-9]+)"'):
            names |= set(re.findall(rx, text))
        for group in re.findall(r'\bcmd in \(([^)]*)\)', text):
            names |= set(re.findall(r'"([a-z0-9]+)"', group))
    names -= {"plan", "room", "knows", "hm", "ins", "set"} - set(dc.BOARD_CMDS)  # a name built at run time: its first letters
    names |= {"set"}
    missing = sorted(n for n in names if not uses.known(n))
    check("used: every press is named under its part or under why it has none", not missing and len(names) > 200, (missing, len(names)))
    gone = sorted(c for c in list(uses._PART) + list(uses._NOT) if c not in names)
    check("used: the table names nothing the add-on doesn't send, and nothing twice", not gone and not uses.twice(), (gone, uses.twice()))
    check("used: putting a line away, folding, OK and a menu opening aren't using; a tab opened is a look, not a deed",
          [uses.part_of(*c) for c in (("planofferx", "p"), ("planok", "p"), ("duefold",), ("duex", "x"), ("roomx", "u"), ("songaskoff",),
                                      ("magichow", "ok"), ("sharemenu",), ("aiapp", "off"), ("dancefold", "1"), ("typing", "1"))] == [None] * 11
          and [uses.part_of("duetab", v) for v in ("plans", "insights", "party", "ai", "today", "upcoming", "later")]
          == ["see.plans", "see.insights", "see.party", "see.ai", "see.due", "see.upcoming", "see.later"]
          and [uses.part_of("period", v) for v in ("today", "week", "decks", "squads")] == ["see.today", "see.week", "see.decks", "see.squads"],
          uses.PARTS)
    check("used: studying from a plan is its own part, apart from arranging one; the presses that had no part have one",
          [uses.part_of(*c) for c in (("planstudy", "p"), ("planskip", "p"), ("duestudy",), ("status",), ("ecard", "u"), ("addcode",),
                                      ("tricktip", "u", "0")[:2], ("exampick",), ("dancefold", "0"), ("room15",))]
          == ["planstudy", "plans", "study", "status", "squads", "friends", "asks", "insights", "dance", "fifteen"], uses.PARTS)

    class Overview:
        pass
    saved, went, heard = errs.used, [], []
    from due_crew import heat_flow
    was = heat_flow.on_message
    try:
        errs.used = went.append
        heat_flow.on_message = lambda cmd, parts: heard.append(cmd)
        dc._on_js((False, None), "duecrew:hmday:2026-11-02", Overview())
    finally:
        errs.used, heat_flow.on_message = saved, was
    check("used: a day pressed on a deck's own heat map (Overview) counts too", went == ["heatmap"] and heard == ["hmday"], (went, heard))
    tools = src[os.path.join(REPO, "due_crew", "glue", "profile.py")]
    parts = set(re.findall(r'errs\.(?:used|on_press)\((?:\w+, )?"([a-z.]+)"', "\n".join(src.values()))) | set(
        re.findall(r', "([a-z.]+)"\)', tools[tools.index("for item in"):tools.index("if item is None")]))
    check("used: what's counted from a menu or a window is a part on the list", parts and parts <= set(uses.PARTS)
          and {"study", "friends", "squads", "browse", "asks", "tips", "share", "aiasked", "partyhost", "any"} <= parts, parts)


def test_what_gets_used_panel():
    """3.11.8: the admin Inbox's What gets used (usePanel in site/public/app.js), run in node on a small DOM."""
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        print("SKIP What gets used panel: no node")
        return
    js = open(os.path.join(REPO, "site", "public", "app.js"), encoding="utf-8").read()
    src = (js[js.index("function h(tag, attrs, ...kids) {"):js.index("function page(")]
           + js[js.index("function usePanel() {"):js.index("/** 3.8.1 (the audit): reports, kept for the admin")])
    dom = r"""
class Node { constructor() { this.kids = []; }
  append(...k) { for (const x of k) this.kids.push(x instanceof Node ? x : new Text(String(x))); }
  replaceChildren(...k) { this.kids = []; this.append(...k); }
  get textContent() { return this.kids.map((c) => c.textContent).join(" "); } }
class Text extends Node { constructor(t) { super(); this.t = t; } get textContent() { return this.t; } }
class El extends Node { constructor(tag) { super(); this.tag = tag; } setAttribute() {} addEventListener() {} }
globalThis.Node = Node; globalThis.document = { createElement: (t) => new El(t) };
"""
    full = {"from": "2026-11-01", "to": "2026-11-28", "days": 28, "active": 142, "told": 39, "board": 400,
            "has": {"plans": 42, "tips": 9}, "parts": [{"part": "plans", "people": 100}, {"part": "see.plans", "people": 160}]}
    prog = (dom + src + "\nconst cases = " + json.dumps([full, dict(full, board=0, parts=[], has={})]) + ";\n(async () => { const out = [];"
            " for (const c of cases) { globalThis.api = async () => c; const box = usePanel();"
            " await new Promise((r) => setTimeout(r, 0)); out.push(box.textContent); } console.log(JSON.stringify(out)); })();")
    run = subprocess.run([node, "-e", prog], capture_output=True, text=True, timeout=60)
    got = json.loads(run.stdout) if run.stdout.strip() else ["", ""]
    words = " ".join(got[0].split())
    check("what gets used: a part's days of the board's days, and who has it set up; a part set up and never used is there; tabs apart",
          "plans 100 25% 42 of 142" in words and "tips 0 0% 9 of 142" in words and "Tabs opened" in words and "plans 160 40%" in words
          and "39 of the 142" in words, (got, run.stderr[-300:]))
    check("what gets used: nothing in yet says so", "Nothing yet" in got[1] and "null" not in got[1] and "undefined" not in "".join(got), got)


def test_plan_exam_asked_once_v399():
    """3.9.9: an author marks
    an event the exam; a follower's plan card asks, once, "Heme–Onc block
    exam is Fri 12 Dec. Make it your exam?" Make it mine sets my exam to it
    (the crew's countdown, the good-luck card) and remembers the plan; Not
    now only remembers it asked. My own exam ahead wins and nothing is
    asked, but one that came from the plan is asked about again when the
    plan's exam moves."""
    from due_crew import plans as P, plan_flow as F, account, app as A
    from due_crew.app import _state
    today = TODAY.isoformat()
    d = lambda n: (TODAY + datetime.timedelta(days=n)).isoformat()  # noqa: E731
    plan = lambda pid, name, evs: {"id": pid, "name": name, "doc": {"deck": "d", "units": [], "events": evs}}  # noqa: E731
    heme = plan("p1", "Heme-Onc", [{"id": "q", "day": d(10), "name": "Heme quiz"},
                                   {"id": "x", "day": d(33), "name": "Heme-Onc block exam", "kind": "exam"}])
    renal = plan("p2", "Renal", [{"id": "y", "day": d(60), "name": "Renal exam", "kind": "exam"}])
    old = plan("p3", "Cardio", [{"id": "z", "day": d(-2), "name": "Cardio exam", "kind": "exam"}])
    o = P.exam_offer([renal, heme, old], "", today)
    check("exam: the soonest exam ahead across the plans I follow is asked about; a quiz, or one passed, never",
          o == {"pid": "p1", "name": "Heme-Onc", "day": d(33), "ename": "Heme-Onc block exam", "was": ""}, o)
    check("exam: once asked about at that day, the next plan's comes up; asked about both, nothing",
          P.exam_offer([renal, heme], "", today, {"p1": d(33)})["pid"] == "p2"
          and P.exam_offer([renal, heme], "", today, {"p1": d(33), "p2": d(60)}) is None)
    check("exam: my own exam ahead wins: nothing is asked; one passed doesn't count",
          P.exam_offer([heme], d(20), today) is None and P.exam_offer([heme], d(-1), today)["pid"] == "p1")
    check("exam: it's my exam already: nothing", P.exam_offer([heme], d(33), today) is None)
    moved = plan("p1", "Heme-Onc", [{"id": "x", "day": d(36), "name": "Heme-Onc block exam", "kind": "exam"}])
    mv = P.exam_offer([moved], d(33), today, {"p1": d(33)}, {"pid": "p1", "day": d(33)})
    check("exam: made mine, then moved by its author: asked again, with my day", mv and mv["day"] == d(36) and mv["was"] == d(33), mv)
    check("exam: …not when I'd set my own day since (it didn't come from the plan any more)",
          P.exam_offer([moved], d(40), today, {"p1": d(33)}, {"pid": "p1", "day": d(33)}) is None)
    check("exam: …and asked about at the new day, not again",
          P.exam_offer([moved], d(33), today, {"p1": d(36)}, {"pid": "p1", "day": d(33)}) is None)
    check("exam: the two settings keys clean to their shapes and ride the account",
          P.clean_exam_from({"pid": "p1", "day": d(3), "x": 1}) == {"pid": "p1", "day": d(3)} and P.clean_exam_from({"pid": "", "day": d(3)}) is None
          and P.clean_exam_asked({"p1": d(3), "p2": "soon", 5: d(1)}) == {"p1": d(3)}
          and len(P.clean_exam_asked({f"p{i}": d(1) for i in range(90)})) == P.EXAM_ASKED_MAX
          and {"exam_from", "exam_asked"} <= set(account.ACCOUNT_KEYS)
          and account.clean({"exam_from": {"pid": "p1", "day": d(3)}, "exam_asked": {"p1": d(3)}})
          == {"exam_from": {"pid": "p1", "day": d(3)}, "exam_asked": {"p1": d(3)}})
    card = {"id": "p1", "title": "Heme-Onc", "exam_ask": dict(o, ename="<b>Block</b> exam")}
    html_ = board._exam_ask(card, "p1")
    check("exam: the card's line asks it, the exam's name escaped, both ways answered by the board's own commands",
          "&lt;b&gt;Block&lt;/b&gt; exam is <b>" in html_ and "Make it your exam?" in html_ and "Make it mine" in html_
          and "Not now" in html_ and "duecrew:planexam:yes:p1|" in html_ and "duecrew:planexam:no:p1|" in html_, html_)
    mv_html = board._exam_ask({"exam_ask": dict(mv, ename="Heme-Onc block exam")}, "p1")
    check("exam: moved: Move mine, or keep my day", "moved to <b>" in mv_html and "Move mine" in mv_html and "Keep " in mv_html, mv_html)
    check("exam: no question, no line", board._exam_ask({"id": "p1"}, "p1") == "")

    # answering it, through the board's command
    cfgs, tips = [{"exam_date": ""}], []
    saved = (F.followed, F.cfg, F.save_cfg, F.tooltip, A.swap, dict(_state))
    try:
        F.followed = lambda: [heme, renal]
        F.cfg = lambda: dict(cfgs[-1])
        F.save_cfg = lambda c: cfgs.append(dict(c))
        F.tooltip = lambda t, **k: tips.append(t)
        A.swap = lambda c: None
        _state["labels"] = [today]
        F.on_message("planexam", ["duecrew", "planexam", "no", "p1"])
        after_no = dict(cfgs[-1])
        F.on_message("planexam", ["duecrew", "planexam", "yes", "p2"])
        after_yes = dict(cfgs[-1])
        n = len(cfgs)
        F.on_message("planexam", ["duecrew", "planexam", "yes", "p2"])
        again = len(cfgs) == n
    finally:
        F.followed, F.cfg, F.save_cfg, F.tooltip, A.swap = saved[:5]
        _state.clear()
        _state.update(saved[5])
    check("exam: Not now remembers it was asked, and sets nothing",
          after_no.get("exam_asked") == {"p1": d(33)} and not after_no.get("exam_date") and not after_no.get("exam_from"), after_no)
    check("exam: Make it mine sets my exam to it (Settings' own setexam), remembers the plan, says so; asked again: nothing",
          after_yes.get("exam_date") == d(60) and after_yes.get("exam_from") == {"pid": "p2", "day": d(60)}
          and after_yes.get("exam_asked") == {"p1": d(33), "p2": d(60)} and tips and "Your exam:" in tips[-1] and again, after_yes)
    store = world({"priya": "Priya"})
    cl = new_client(store, "priya", "Priya")
    pid = cl._call("POST", "/plans", {"name": "Heme-Onc", "deck": "d"})[1]["id"]
    ok = cl._call("PUT", f"/plans/{pid}", {"version": 1, "doc": {"deck": "d", "units": [], "events": [
        {"id": "x", "day": d(33), "name": "Block exam", "kind": "exam"}]}})[0]
    bad = []
    for ev in ({"id": "x", "day": d(33), "name": "Block exam", "kind": "quiz"}, {"id": "x", "day": d(33), "name": "E", "big": 1}):
        try:
            bad.append(cl._call("PUT", f"/plans/{pid}", {"version": 2, "doc": {"deck": "d", "units": [], "events": [ev]}})[0])
        except Exception as e:
            bad.append(getattr(e, "status", "raised"))
    check("exam: the fake server keeps the mark, and takes no other kind or field (worker/test/exam.test.ts's twin)",
          ok == 200 and store.plans[pid]["doc"]["events"][0].get("kind") == "exam" and bad == [400, 400], (ok, bad))


def test_insights_only_when_something_changed_v399():
    """3.9.9's review: Insights took seconds of the log on a big deck, again
    every ten minutes. Past its ten minutes it is worked out again only when
    the collection changed (its stamp); and the three slow reads of the log
    give what the old ones gave."""
    import sqlite3
    from due_crew import team_flow as TF
    from due_crew.app import _state
    import due_crew as dc
    stamp, calls = [(1, 2, 3, 4, 5)], []
    db = types.SimpleNamespace(first=lambda sql: stamp[0])
    saved = (TF.cfg, TF._work_out, dc.mw.col, _state.get("insights"))
    try:
        TF.cfg = lambda: {}
        TF._work_out = lambda did, pid=None, exam="": calls.append(did) or {"n": len(calls)}
        dc.mw.col = types.SimpleNamespace(db=db, sched=types.SimpleNamespace(day_cutoff=100))
        _state["insights"] = {}
        a = TF.insights(7)
        _state["insights"][7]["at"] -= TF.INSIGHTS_FRESH + 1
        b = TF.insights(7)
        _state["insights"][7]["at"] -= TF.INSIGHTS_FRESH + 1
        stamp[0] = (1, 9, 3, 4, 5)  # an answer since
        c = TF.insights(7)
        db.first = lambda sql: 1 / 0  # a stamp that can't be read: worked out, as before
        _state["insights"][7]["at"] -= TF.INSIGHTS_FRESH + 1
        d = TF.insights(7)
        check("insights: kept past ten minutes while nothing changed; again after an answer, or when the stamp can't be read",
              (a, b, c, d) == ({"n": 1}, {"n": 1}, {"n": 2}, {"n": 3}), (a, b, c, d))
        # Pip Party's tab asks the same thing before it shows (a loading screen or not), and keeps its own
        # reading of every card's tags by the same stamp
        import time
        from due_crew import gamenight_flow as GF, app as A
        db.first = lambda sql: stamp[0]
        _state["insights"] = {}
        TF.insights(7)
        _state["insights"][7]["at"] -= TF.INSIGHTS_FRESH + 1
        same = TF.insights_ready(7)
        stamp[0] = (1, 10, 3, 4, 5)
        moved = TF.insights_ready(7)
        was = GF.TAB.get("corpus")
        try:
            old = time.time() - GF.CORPUS_FOR - 5
            GF.TAB["corpus"] = (A.generation, old, {"rows": []}, TF._stamp())
            kept_ = GF._kept(GF.TAB["corpus"]) and GF.TAB["corpus"][1] > old
            GF.TAB["corpus"] = (A.generation, old, {"rows": []}, (0,))
            changed = GF._kept(GF.TAB["corpus"])
            other = GF._kept((A.generation - 1, time.time(), {"rows": []}, TF._stamp()))
        finally:
            GF.TAB["corpus"] = was
        check("pip party: past ten minutes its map is at hand while nothing changed (no loading screen, no second read of the tags); "
              "read again after a change, and never another profile's",
              (same, moved, kept_, changed, other) == (True, False, True, False, False), (same, moved, kept_, changed, other))
    finally:
        TF.cfg, TF._work_out, dc.mw.col, _state["insights"] = saved
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE revlog (id INTEGER PRIMARY KEY, cid INTEGER, ease INTEGER, type INTEGER)")
    conn.execute("CREATE INDEX ix_revlog_cid ON revlog (cid)")
    conn.execute("CREATE TABLE cards (id INTEGER PRIMARY KEY)")
    rows = [(10, 1, 3, 0), (60, 1, 1, 1), (70, 1, 3, 1),      # card 1: started before, missed, then right
            (55, 2, 2, 0), (65, 2, 1, 1),                       # card 2: started since, never right in a review
            (20, 3, 0, 4), (58, 3, 3, 1), (80, 3, 4, 1),        # card 3: a manual entry before (ease 0), first answer since
            (30, 4, 3, 1)]                                      # card 4: nothing since
    conn.executemany("INSERT INTO revlog VALUES (?, ?, ?, ?)", rows)
    conn.executemany("INSERT INTO cards VALUES (?)", [(i,) for i in range(1, 6)])
    col = types.SimpleNamespace(db=types.SimpleNamespace(
        list=lambda q, *a: [r[0] for r in conn.execute(q, a)], all=lambda q, *a: conn.execute(q, a).fetchall()))
    old = [r[0] for r in conn.execute("SELECT cid FROM revlog WHERE ease > 0 AND cid IN (1,2,3,4,5) GROUP BY cid HAVING min(id) >= ?", (50,))]
    new = TF._first_since(col, "1,2,3,4,5", 50)
    check("insights: the cards first answered since a day, read from that day on, are the ones the whole log gave",
          sorted(new) == sorted(old) == [2, 3], (new, old))
    old_first = dict(conn.execute("SELECT cid, min(id) FROM revlog WHERE type = 1 AND ease > 1 AND cid IN (1,2,3,4,5) GROUP BY cid"))
    new_first = {c: r for c, r in conn.execute(
        "SELECT c.id, (SELECT r.id FROM revlog r WHERE r.cid = c.id AND r.type = 1 AND r.ease > 1 ORDER BY r.id LIMIT 1) "
        "FROM cards c WHERE c.id IN (1,2,3,4,5)") if r is not None}
    old_last = dict(conn.execute("SELECT cid, max(id) FROM revlog WHERE type = 1 AND ease > 0 AND cid IN (1,2,3,4,5) GROUP BY cid"))
    new_last = {c: r for c, r in conn.execute(
        "SELECT c.id, (SELECT r.id FROM revlog r WHERE r.cid = c.id AND r.type = 1 AND r.ease > 0 ORDER BY r.id DESC LIMIT 1) "
        "FROM cards c WHERE c.id IN (1,2,3,4,5)") if r is not None}
    check("insights: a card's first right review and its last review, read from its own log's ends, are the same",
          new_first == old_first == {1: 70, 3: 58, 4: 30} and new_last == old_last == {1: 70, 2: 65, 3: 80, 4: 30},
          (new_first, old_first, new_last, old_last))


def test_what_gets_used_v399():
    """3.9.9: which parts were opened today, on the error counts' own path:
    "did:<part>" once a day however often, "did:any" beside it; nothing
    before the person has been told, nothing with the switch off, and no
    name on the switch."""
    from due_crew import errs, errs_flow, uses
    saved = dict(errs._now)
    try:
        t = errs.Tally()
        errs.use(t, on=True)
        errs.use_ok(False)
        errs.used("insights")
        untold = dict(t.days)
        errs.use_ok(True)
        for _ in range(3):
            errs.used("insights")
        errs.used(uses.part_of("planskip"))
        errs.used(uses.part_of("cheersend"))
        errs.used("not a part")
        errs.used(None)
        day = errs.today()
        check("used: nothing before being told; then a part once a day however often, use:any once, only parts on the list",
              untold == {} and t.days[day] == {"did:any": 1, "did:insights": 1, "did:plans": 1, "did:cheers": 1}, (untold, t.days))
        check("used: every code passes the server's rule, and a day's parts fit a day's codes",
              all(errs.clean_code(errs.CODE + p) for p in uses.PARTS) and len(uses.PARTS) < errs.CODES_MAX, uses.PARTS)
        errs.switch(False)
        errs.used("magic")
        check("used: the switch off, nothing counted and what was is gone", t.days == {}, t.days)
        from due_crew import board
        import due_crew as dc
        from aqt.deckbrowser import DeckBrowser
        c = {"send_errs": True}
        line = board.draw._use_line(c)
        words = line + errs.sheet_text({"v": "3.9.9", "days": {"2026-11-09": {"did:any": 1}}})
        today = datetime.date.today().isoformat()
        drawn = [board.render({"entries": [], "labels": [today], "tomorrow": "", "pending": []}, dict(c, period="today", use_told=t), 0)
                 .split('class="dc-sheet">')[1] for t in (False, True)]
        check("used: the note is the first thing on the board till it's answered, and not at the foot (3.11.8)",
              drawn[0].startswith('<div class="dc-calm top">') and drawn[0].count("usetold") == 1 and "usetold" not in drawn[1])
        check("used: said once in a line on the board (no window): what's new, Privacy and Got it; nobody named",
              "Sam" not in words and "counts which of its parts get opened" in line and "usesee" in line and "usetold" in line
              and "did:any × 1" in words and board.draw._use_line({"send_errs": False}) == ""
              and board.draw._use_line({"send_errs": True, "use_told": True}) == "", line)
        was = (dc.cfg, dc.save_cfg, dc._swap, dc.open_settings, errs_flow.app.cfg, errs_flow.app.save_cfg)
        went = []
        try:
            dc.cfg = errs_flow.app.cfg = lambda: c
            dc.save_cfg = errs_flow.app.save_cfg = lambda x, **k: None
            dc._swap = lambda *a, **k: went.append("swap")
            dc.open_settings = lambda tab=None: went.append(tab)
            errs.switch(True)
            errs.use_ok(False)
            dc._on_js(False, as_board("duecrew:usetold"), DeckBrowser())
            got_it = (c.get("use_told"), errs._now.get("use_ok"), list(went))
            c.pop("use_told")
            dc._on_js(False, as_board("duecrew:usesee"), DeckBrowser())
            check("used: Got it puts the line away and counting starts; Privacy does too, and opens the switch's tab",
                  got_it == (True, True, ["swap"]) and c.get("use_told") is True and went == ["swap", "privacy"], (got_it, went))
        finally:
            dc.cfg, dc.save_cfg, dc._swap, dc.open_settings, errs_flow.app.cfg, errs_flow.app.save_cfg = was
    finally:
        errs._now.clear()
        errs._now.update(saved)


def test_calm_board_v399():
    """3.9.9, the calm board: a new person sees Crew and Today; a part
    stays folded until it has something to show, then says so in one line;
    Show all, Settings and any link to a part let it out for good. Off for
    everyone who had the board before."""
    from due_crew import calm, board, settings_model as SM
    import due_crew as dc
    from aqt.deckbrowser import DeckBrowser
    if "aqt.reviewer" not in sys.modules:
        sys.modules["aqt.reviewer"] = types.SimpleNamespace(Reviewer=type("Reviewer", (), {}))
    old = {"hidden_tabs": ["party"]}
    check("calm: off unless asked: the board as it was", board.hidden_tabs(old) == {"party"} and board.draw._calm_line(old) == "")
    c = {"calm": True, "calm_open": [], "calm_news": [], "hidden_tabs": []}
    check("calm: a new person's board: every part but Crew and Today folded, and the way out said",
          board.hidden_tabs(c) == set(calm.PARTS) and "Show all" in board.draw._calm_line(c) and "calmall" in board.draw._calm_line(c))
    check("calm: what's ready: a friend, a squad, a plan, two weeks of reviews; Pip Party never by itself",
          calm.ready({"friends": 0, "squads": 0, "plans": 0, "days": 13}) == []
          and calm.ready({"friends": 2, "squads": 1, "plans": 1, "days": 14}) == ["decks", "squads", "plans", "insights"]
          and calm.ready({"days": None}) == [])
    changed = calm.release(c, calm.ready({"friends": 1, "days": 20}), news=True)
    line = board.draw._calm_line(c)
    check("calm: a part lets itself out once, with its line: its words, Open and its way off",
          changed and board.hidden_tabs(c) == {"squads", "plans", "party"} and "Decks is ready" in line
          and "calmopen:decks" in line and "calmx" in line and not calm.release(c, ["decks"], news=True), line)
    saved = (dc.cfg, dc.save_cfg, dc._swap, dc._cmd_period, dc.due_flow.on_message)
    went = []
    try:
        dc.cfg = lambda: c
        dc.save_cfg = lambda x, **k: None
        dc._swap = lambda *a, **k: went.append("swap")
        dc._cmd_period = lambda cc, p: went.append(("period", p[2]))
        dc.due_flow.on_message = lambda cmd, p: went.append((cmd, p[2]))
        send = lambda m: dc._on_js(False, as_board("duecrew:" + m), DeckBrowser())
        send("calmopen:decks")
        send("calmx")
        after_x = list(c["calm_news"])
        send("calmopen:insights")
        send("calmopen:nonsense")
        check("calm: Open goes to the part and its line goes; x puts the next away; a made-up part is no command",
              went == [("period", "decks"), "swap", ("duetab", "insights")] and after_x == [] and c["calm_news"] == [], (went, c))
        c["calm_news"] = ["insights"]
        send("calmall")
        check("calm: Show all: every tab, the switch off, nothing left to say",
              c["calm"] is False and board.hidden_tabs(c) == set() and board.draw._calm_line(c) == "" and c["calm_news"] == [], c)
    finally:
        dc.cfg, dc.save_cfg, dc._swap, dc._cmd_period, dc.due_flow.on_message = saved
    c2 = {"calm": True, "calm_open": [], "hidden_tabs": []}
    got = SM.change(["settabs", "squads", "1"], c2)
    check("calm: a tab shown by hand in Settings is out for good; the switch is Settings › Board's",
          got.get("calm_open") == ["squads"] and "calm" in SM.SWITCHES and SM.change(["set", "calm", "1"], {}) == {"calm": True}, got)


def test_magic_field_on_the_decks_page_v399():
    """3.9.9: the Decks page gets Magic search's field after
    Anki's deck list and over its "Studied…" line (the start of
    content.stats), the board after that line; not with Magic search off, not signed out."""
    import due_crew as dc
    from due_crew.app import _state
    store = world({"sam": "Sam"})
    cl = new_client(store, "sam", "Sam")
    conf = {"show_leaderboard": True}
    saved = (dc.cfg, dc.client, dc._board_html, dc._push_if_stale, _state.get("entries"), _state.get("settings_tab"),
             _state.get("closet_open"), _state.get("wrapped_open"), dc.magic_flow.cfg)
    try:
        dc.cfg = dc.magic_flow.cfg = lambda: conf
        dc.client = lambda: cl
        dc._board_html = lambda c: "<div id=\"due-crew\">BOARD</div>"
        dc._push_if_stale = lambda: None
        _state.update(entries=[], settings_tab=None, closet_open=False, wrapped_open=False)
        page = types.SimpleNamespace(tree="<table>DECKS</table>", stats="Studied 9 cards")
        dc._on_render(None, page)
        # (the maintainer's screenshot: content.tree is inside Anki's <table>, where a div is lifted to above the list)
        st = page.stats
        check("decks page: the field under the deck list (outside Anki's table), over its own line, the board after",
              page.tree == "<table>DECKS</table>" and st.startswith("<style>#dc-mgf") and 'id="dc-mgf"' in st
              and st.index('id="dc-mgf"') < st.index("Studied 9 cards") < st.index("BOARD") and st.endswith("BOARD</div>"), st[:120])
        ph = lambda h: re.search(r'<input type="text"[^>]*placeholder="([^"]*)"', h).group(1)
        page2 = types.SimpleNamespace(tree="", stats="")
        dc._on_render(None, page2)
        check("decks page: one question in the field, the same every time (3.9.10: no sample searches), never cycled",
              ph(st) == dc.board.MAGIC_PROMPT == ph(page2.stats) == "What do you want to study?" and not hasattr(dc.board, "MAGIC_EXAMPLES")
              and "setTimeout(type" not in st and "__EX__" not in st, (ph(st), ph(page2.stats)))
        conf["magic_search"] = False
        page = types.SimpleNamespace(tree="T", stats="S")
        dc._on_render(None, page)
        check("decks page: Magic search off: no field, the board as ever", page.tree == "T" and "BOARD" in page.stats)
        conf["magic_search"] = True
        dc.client = lambda: types.SimpleNamespace(signed_in=False, session_dead=False, deleted_quiet=False)
        page = types.SimpleNamespace(tree="T", stats="S")
        dc._on_render(None, page)
        check("decks page: signed out: no field", page.tree == "T")
    finally:
        (dc.cfg, dc.client, dc._board_html, dc._push_if_stale) = saved[:4]
        dc.magic_flow.cfg = saved[8]
        _state.update(entries=saved[4], settings_tab=saved[5], closet_open=saved[6], wrapped_open=saved[7])


def test_load_across_plans_v399():
    """3.9.9 (plans, what was missing: 2): You › Plans adds up the next
    seven days across plans, reviews and each plan's new cards at my own
    pace; a day half again over my usual is heavy, and its smallest set not
    yet open moves, in one press, to the nearest later day that stays
    under heavy, before its event. My follow only."""
    from due_crew import plans as P, board
    pace = {"new_s": 60, "rev_s": 6, "day_min": 60, "known": True}
    t = _day(0)
    sets = [{"pid": "a", "plan": "Heme", "uid": "h1", "name": "Anemias", "day": t, "ask": 20, "moved": 0, "cap": ""},
            {"pid": "a", "plan": "Heme", "uid": "h2", "name": "Coag", "day": _day(1), "ask": 70, "moved": 0, "cap": ""},
            {"pid": "b", "plan": "Pharm <b>", "uid": "p6", "name": "Pharm 6", "day": _day(1), "ask": 30, "moved": 1, "cap": _day(4)},
            {"pid": "b", "plan": "Pharm <b>", "uid": "p7", "name": "Pharm 7", "day": _day(9), "ask": 30, "moved": 0, "cap": ""}]
    rev = {t: 300, _day(1): 200, _day(2): 500, _day(3): 100, _day(4): 0, _day(20): 900}
    v = P.load_week(sets, rev, t, pace)
    d = v["days"]
    check("load: seven days from today, reviews and each plan's new cards, minutes at my pace",
          len(d) == 7 and d[0]["today"] and [p["pid"] for p in v["plans"]] == ["a", "b"]
          and d[0]["parts"] == [20, 0] and d[0]["rev"] == 300 and d[0]["min"] == 50
          and d[1]["parts"] == [70, 30] and d[1]["min"] == 120 and d[6]["min"] == 0, d[:2])
    check("load: heavy is half again over my usual day, and only with new cards in it",
          [x["heavy"] for x in d] == [False, True, False, False, False, False, False] and v["top"] == 120)
    check("load: a day's shares add up, reviews first", abs(sum(d[1]["share"]) - 1) < 1e-9 and abs(d[1]["share"][0] - 20 / 120) < 1e-9)
    mv = v["hint"]["move"]
    check("load: the hint names the day's cards; the move is its smallest set, to the nearest later day with room before its event, "
          "on top of the days it already runs later",
          v["hint"]["day"] == _day(1) and v["hint"]["new"] == 100 and v["hint"]["plans"] == 2 and v["hint"]["rev"] == 200
          and mv == {"pid": "b", "uid": "p6", "name": "Pharm 6", "to": _day(2), "n": 2}, v["hint"])
    tight = P.load_week([dict(x, cap=_day(2)) if x["uid"] == "p6" else x for x in sets], rev, t, pace)
    check("load: no day before its event stays under heavy with it: the bigger set moves instead",
          tight["hint"]["move"]["uid"] == "h2" and tight["hint"]["move"]["to"] == _day(3), tight["hint"])
    none = P.load_week(sets, {_day(i): 2000 for i in range(7)}, t, pace)
    check("load: nowhere lighter: the line, no move", none["hint"] and none["hint"]["move"] is None)
    today_heavy = P.load_week([dict(x, day=t) if x["uid"] in ("h2", "p6") else x for x in sets], rev, t, pace)
    check("load: today's sets are open already: heavy said, nothing moved", today_heavy["hint"]["day"] == t and today_heavy["hint"]["move"] is None)
    check("load: before my usual day is known nothing is heavy", P.load_week(sets, rev, t, dict(pace, known=False))["hint"] is None)
    check("load: one plan in the week: no view (its own week says it)", P.load_week(sets[:2], rev, t, pace) is None
          and P.load_week([], rev, t, pace) is None)
    back = P.load_week([dict(x, day=_day(3), moved=3) if x["uid"] == "p6" else x for x in sets], rev, t, pace, back=("b", "p6"))
    check("load: after a move, the set and where it went, for Put it back",
          back["back"] == {"pid": "b", "uid": "p6", "name": "Pharm 6", "day": _day(3)} and not back["days"][1]["heavy"], back["back"])
    check("load: a set put back is no longer named", P.load_week(sets, rev, t, pace, back=("b", "p7"))["back"] is None)
    check("load: time words", [P.load_time(x) for x in (0, 45, 60, 130)] == ["0m", "45m", "1h 00m", "2h 10m"])
    h = board.plancards._load_html(v)
    check("load: drawn: the key, a row a day, the heavy day's time marked, the move as a command, names escaped",
          h.count('class="lwd') == 7 and 'class="n hv">2h 00m' in h and "planmoveto:b:p6:2" in h and "Pharm &lt;b&gt;" in h
          and "<b>Tomorrow" not in h and "is heavy:</b> 100 new across 2 plans on top of 200 reviews." in h
          and "Move Pharm 6 to " in h and "your own pace" in h, h[-700:])
    hb = board.plancards._load_html(back)
    check("load: drawn after a move: Put it back, on the same screen", "planmoveback:b:p6" in hb and "Pharm 6 moved to " in hb)
    check("load: nothing to show, nothing drawn; a typical pace says so",
          board.plancards._load_html(None) == "" and "typical pace" in board.plancards._load_html(P.load_week(sets, rev, t, dict(pace, known=False))))


def test_insights_a_part_at_a_time_v399():
    """3.9.9 (the performance review): the board's Insights is worked out a
    part at a time, Anki live between parts, and drawn again when done; until
    then the last view (marked working) or a line saying so. Off outside
    Anki's own run (the suite, the tools), where it's worked out whole."""
    from due_crew import team_flow as TF, app as A, board
    from due_crew.app import _state
    import due_crew as dc

    def steps(did, pid=None, exam=""):
        seen.append("a")
        yield
        seen.append("b")
        yield
        return {"n": len(seen)}
    seen, later, swaps = [], [], []
    saved = (TF.cfg, TF._work_steps, TF._later, TF.ASYNC, dc.mw.col, _state.get("insights"), _state.get("ins_job"), A.swap, TF._stamp)
    try:
        TF.cfg = lambda: {}
        TF._work_steps = steps
        TF._later = lambda fn, ms=0: later.append(fn)
        TF._stamp = lambda: (1,)
        A.swap = lambda *a, **k: swaps.append(1)
        dc.mw.col = types.SimpleNamespace()
        _state["insights"], _state["ins_job"] = {}, None
        check("soon: off (the suite, the tools): worked out whole, at once", TF._work_out(7) == {"n": 2} and TF.insights_soon(7) == {"n": 4})
        TF.ASYNC, seen[:] = True, []
        check("soon: the suite's stand-in for Anki says whole", os.environ.get(TF.WHOLE) == "1" and TF.insights_soon(8) == {"n": 2})
        os.environ.pop(TF.WHOLE)
        seen[:] = []
        _state["insights"] = {}
        first = TF.insights_soon(7)
        again = TF.insights_soon(7)
        check("soon: not at hand: a line saying so, one job however often the board draws, nothing worked out yet",
              first == {"working": True} == again and len(later) == 1 and seen == [], (first, later, seen))
        while later:
            later.pop(0)()
        check("soon: a part a turn, then the view kept and the board drawn again",
              seen == ["a", "b"] and swaps == [1] and _state["ins_job"] is None and TF.insights_soon(7) == {"n": 2}, (seen, swaps))
        _state["insights"][7]["at"] -= TF.INSIGHTS_FRESH + 1
        TF._stamp = lambda: (2,)
        stale = TF.insights_soon(7)
        check("soon: changed since: the last view stays up, marked working, while the next is worked out",
              stale == {"n": 2, "working": True} and len(later) == 1, stale)
        A.generation += 1
        later.pop(0)()
        check("soon: the profile changed meanwhile: the job lets go, nothing kept or drawn", _state["ins_job"] is None and swaps == [1])
        A.generation -= 1
        html = board.insights._you_insights({"decks": [{"did": 7, "name": "Deck"}], "did": 7, "view": {"working": True}})
        check("soon: the board's line while it works", "Reading your reviews" in html, html[-120:])
        # warming ahead: quietly, standing back from a card on screen, no redraw at its end
        had = (TF.you_decks, board.hidden_tabs, getattr(dc.mw, "state", None), TF.used_lately, TF.warm_line)
        lined = []
        try:
            TF.you_decks = lambda: [{"did": 9, "name": "Deck", "pid": None}]
            board.hidden_tabs = lambda c=None: {"insights"}
            TF.used_lately = lambda c, today=None: True  # 3.11.8: the warm-up is for where Insights was opened lately (test_warm_only_where_used_v3118)
            TF.warm_line = lambda d: lined.append(d["did"])
            _state["insights"], seen[:], later[:], swaps[:] = {}, [], [], []
            TF.warm()
            check("warm: Insights hidden (Settings, or the calm board): Insights isn't worked out (3.11.8: only the board's line is)",
                  later == [] and _state["ins_job"] is None and lined == [9])
            board.hidden_tabs = lambda c=None: set()
            TF.warm()
            dc.mw.state = "review"
            later.pop(0)()
            check("warm: a card on screen: it waits, nothing worked out", seen == [] and len(later) == 1)
            dc.mw.state = "deckBrowser"
            while later:
                later.pop(0)()
            check("warm: worked out ahead a part a turn, kept, the board not redrawn; the tab then opens on it at once",
                  seen == ["a", "b"] and swaps == [] and TF.insights_ready(9) and TF.insights_soon(9) == {"n": 2} and later == [])
            TF.warm()
            check("warm: at hand already: nothing started", later == [] and _state["ins_job"] is None)
            _state["insights"], seen[:] = {}, []
            TF.warm()
            got = TF.insights_soon(9)
            while later:
                later.pop(0)()
            check("warm: asked for while warming: the same job, and now the board is drawn again at its end",
                  got == {"working": True} and seen == ["a", "b"] and swaps == [1])
            os.environ[TF.WHOLE] = "1"
            _state["insights"] = {}
            TF.warm()
            check("warm: off outside Anki's own run", later == [])
            os.environ.pop(TF.WHOLE)
        finally:
            TF.you_decks, board.hidden_tabs, TF.used_lately, TF.warm_line = had[0], had[1], had[3], had[4]
            dc.mw.state = had[2]
    finally:
        (TF.cfg, TF._work_steps, TF._later, TF.ASYNC, dc.mw.col, _state["insights"], _state["ins_job"], A.swap, TF._stamp) = saved
        os.environ[TF.WHOLE] = "1"


def test_a_quiet_draw_of_the_same_board_is_skipped_v3912():
    """3.9.12: a refresh that comes back with nothing new doesn't draw the board again (the page is left
    as it is); one with something new does; a click's own draw is never skipped."""
    import due_crew as dc
    from due_crew import app as A
    from due_crew.app import _state
    evals = []
    names = ("_board_html", "_board_js", "_arrive_js", "_dance_seen", "_joy_show")
    saved = {n: getattr(dc, n) for n in names}
    was = (A.board_eval, _state["entries"], dict(dc._SCRIPTS), list(A.pages))
    box = {"html": "<div id=\"due-crew\">one</div>", "arrive": ""}
    try:
        dc._board_html = lambda c: box["html"]
        dc._board_js = lambda drawn=False: ("", "")
        dc._arrive_js = lambda: box["arrive"]
        dc._dance_seen = lambda: None
        dc._joy_show = lambda: None
        A.board_eval = evals.append
        A.pages[:] = [7]
        _state["entries"] = []
        dc._SCRIPTS.update(page=7, css=None, html=None)
        dc._swap({}, quiet=True)
        check("quiet: the first draw on a page is drawn", len(evals) == 1 and "one" in evals[0])
        dc._swap({}, quiet=True)
        check("quiet: the same board again: the page is left alone", len(evals) == 1)
        box["arrive"] = "arrive();"
        dc._swap({}, quiet=True)
        check("quiet: the same board with a cheer arriving: only the cheer is played", evals[1:] == ["arrive();"])
        box["arrive"] = ""
        dc._swap({})
        check("a click's own draw of the same board is drawn all the same", len(evals) == 3 and "one" in evals[2])
        box["html"] = "<div id=\"due-crew\">two</div>"
        dc._swap({}, quiet=True)
        check("quiet: something new: drawn", len(evals) == 4 and "two" in evals[3])
        A.pages[:] = [8]
        dc._swap({}, quiet=True)
        check("quiet: a new page (the Decks screen came back): drawn, whatever the last page held", len(evals) == 5)
        src = srcs.glue_src()
        check("the draws nobody asked for are the quiet ones (a refresh, a push, a squad gone)", src.count("_swap(cfg(), quiet=True)") == 4)
    finally:
        for n, f in saved.items():
            setattr(dc, n, f)
        A.board_eval, _state["entries"] = was[0], was[1]
        dc._SCRIPTS.clear()
        dc._SCRIPTS.update(was[2])
        A.pages[:] = was[3]


def test_deck_counts_without_buried_siblings_v3912():
    """3.9.12: Anki's deck list as what there is to do: the smaller of Anki's count and the notes
    due where a deck buries siblings, a deck and the decks under it; behind a switch, on unless turned off (3.10.0)."""
    import due_crew as dc
    from due_crew import deck_counts as DC, settings_model as SM
    names = {1: "T", 2: "T::Kid", 3: "Plain", 4: "Tx"}
    bury = {1: (True, True), 2: (True, True), 3: (False, False), 4: (True, False)}
    rows = [(1, 8, 4, 8, 4), (2, 6, 3, 6, 3), (3, 4, 2, 4, 2), (4, 4, 2, 4, 2)]
    got = DC.to_do(rows, bury, names)
    check("to do: a note once where its deck buries, a deck with the decks under it; a deck that doesn't bury as Anki has it; "
          "each kind by its own switch; a name that only starts the same isn't under it",
          got == {1: (7, 7), 2: (3, 3), 3: (4, 4), 4: (2, 4)}, got)

    def row(did, new, learn, due):
        span = lambda n, k: f'<span class="{k if n else "zero-count"}">{n}</span>'  # noqa: E731
        return (f"<tr class='deck current' id='{did}' onclick='if(event.shiftKey) return pycmd(\"select:{did}\")'><td class=decktd>x</td>"
                f"<td align=end>{span(new, 'new-count')}</td><td align=end>{span(learn, 'learn-count')}</td>"
                f"<td align=end>{span(due, 'review-count')}</td><td align=center class=opts>o</td></tr>")
    tree = row(1, 14, 3, 14) + row(2, 6, 0, 6) + row(3, 4, 0, 4) + row(9, 5, 0, 5)
    out = DC.rewrite(tree, got)
    check("the list: T says 7 and 7 (Anki's 14 on a hover), its learning count as it was",
          '<span class="new-count" title="Anki counts 14. 7 are siblings it will bury as you go.">7</span>' in out
          and '<span class="review-count" title="Anki counts 14. 7 are siblings it will bury as you go.">7</span>' in out
          and '<span class="learn-count">3</span>' in out)
    check("the list: a deck that doesn't bury, and one it wasn't told about, are exactly as Anki wrote them",
          row(3, 4, 0, 4) in out and row(9, 5, 0, 5) in out)
    check("the list: Anki's count under a daily limit stands (the smaller of the two)", DC.rewrite(row(1, 5, 0, 5), got) == row(1, 5, 0, 5))
    check("the list: one sibling, said as one; none left to do reads as Anki's zero",
          "1 is a sibling it will bury" in DC.rewrite(row(2, 4, 0, 0), got)
          and '<span class="zero-count" title="Anki counts 2. 2 are siblings' in DC.rewrite(row(2, 0, 0, 2), {2: (0, 0)}))
    check("the list: a page that isn't shaped as expected is left alone", DC.rewrite("<table>no rows</table>", got) == "<table>no rows</table>"
          and DC.rewrite(None, got) is None)
    check("the switch: Look's (3.11.5; Settings › Study's till then), on unless turned off, this computer's",
          SM.BOARD_DEFAULTS["deck_counts"] is True and "Deck counts leave out buried siblings" not in board._settings_study({})
          and __import__("due_crew.backdrop", fromlist=["x"]).look_view({}, False)["counts"]["on"] is True
          and __import__("due_crew.backdrop", fromlist=["x"]).look_view({"deck_counts": False}, False)["counts"]["on"] is False
          and "deck_counts" not in __import__("due_crew.account", fromlist=["x"]).ACCOUNT_KEYS)
    # the glue: nothing read with the switch off; on, one query and the page's rows rewritten
    asked = []
    col = types.SimpleNamespace(
        decks=types.SimpleNamespace(all_names_and_ids=lambda: [types.SimpleNamespace(id=k, name=v) for k, v in names.items()],
                                    config_dict_for_deck_id=lambda did: {"new": {"bury": bury[did][0]}, "rev": {"bury": bury[did][1]}}),
        db=types.SimpleNamespace(all=lambda q, *a: asked.append((q, a)) or rows), sched=types.SimpleNamespace(today=100))
    saved = (dc.cfg, dc.mw.col)
    box = {"cfg": {"deck_counts": False}}
    try:
        dc.cfg = lambda: box["cfg"]
        dc.mw.col = col
        content = types.SimpleNamespace(tree=tree, stats="")
        dc._deck_counts(content)
        check("off: Anki's list as it was, nothing read", content.tree == tree and asked == [])
        box["cfg"] = {}  # nothing set: on
        dc._deck_counts(content)
        check("on: one query (today's day), the list rewritten", len(asked) == 1 and asked[0][1] == (100,) and content.tree == out)
        col.db.all = lambda q, *a: 1 / 0
        content = types.SimpleNamespace(tree=tree, stats="")
        dc._deck_counts(content)
        check("on, and the read fails: Anki's list as it was", content.tree == tree)
    finally:
        dc.cfg, dc.mw.col = saved


def test_the_hook_button_reaches_its_window_v3912():
    """3.9.12: the chip's hookadd, sent as the
    review screen's bottom bar and the card above it send it, opens the hook's window; from a card's own
    script (a preview, no key) it does nothing."""
    import due_crew as dc
    from due_crew import cards as CC, hooks as H, room_model as rm
    Bar = type("ReviewerBottomBar", (), {})
    had = sys.modules.get("aqt.reviewer")
    sys.modules["aqt.reviewer"] = types.SimpleNamespace(Reviewer=type("Reviewer", (), {}), ReviewerBottomBar=Bar)
    got, saved = [], CC.hook_edit
    CC.hook_edit = lambda: got.append("edit")
    try:
        view, _asked = H.view(None, False, True, False, False)
        check("the chip that offers a tip sends hookadd", view["cmd"] == "hookadd" and view["kind"] == "hookadd")
        dc._on_js(False, "duecrew:" + view["cmd"], Bar())
        check("Add a tip, from the review screen's bottom bar: the tip's window", got == ["edit"])
        dc._on_js(False, f"duecrew:hookadd|{rm.CMD_KEY}", type("Reviewer2", (), {})())
        check("…and from the card above the bar (keyed)", got == ["edit", "edit"])
        dc._on_js(False, "duecrew:hookadd", type("Previewer", (), {})())
        check("a card's own script, no key: nothing", got == ["edit", "edit"])
        mine, _ = H.view({"text": "loops"}, True, False, False, False)
        check("my tip's Edit is the same command", mine["cmd"] == "hookadd" and mine["act"] == "Edit")
        src = srcs.glue_src()
        check("every command the chip can send is one the glue passes to cards.on_message",
              all(c.startswith("knows") or c == "hookadd" for c in ("knowsask", "knowstip", "knowsbar", "knowshelped", "hookadd"))
              and '== ["hookadd"]' in src)
    finally:
        CC.hook_edit = saved
        if had is None:
            sys.modules.pop("aqt.reviewer", None)
        else:
            sys.modules["aqt.reviewer"] = had


def test_settings_pruned_v3912():
    """3.9.12: Compact rows, Highlight my row, Crew name in shares,
    Room chip and Shortcuts on leave Settings; Dancing moves to the floor; Suggestions and Recover leeches share a row."""
    from due_crew import settings_model as SM
    pages = board._settings_board({}) + board._settings_study({}) + board._settings_you({"signed_in": True}, {})
    gone = [w for w in ("Compact rows", "Highlight my row", "Crew name in shares", "Shortcuts on", ">Dancing<") if w in pages]
    check("gone from Settings", gone == [], gone)
    study = board._settings_study({})
    check("Today's extras: one row, each still its own switch", "Today&rsquo;s extras" in study and "set:due_suggest:" in study
          and "set:due_leeches:" in study and study.count("st-two") == 1)
    old = {"compact": True, "highlight_me": False, "crew_label": "Night owls", "room_chip_side": "left", "shortcuts": False, "accent": "rose"}
    back = SM.retire(old)
    check("a switch that left goes back to its default once, so nobody is left in a look they can't change; the rest is untouched",
          back == {"compact": False, "highlight_me": True, "shortcuts": True}
          and SM.retire(dict(old, **back)) == {} and SM.retire({}) == {})
    check("their commands are no longer settings", SM.change(["set", "compact", "1"], {}) is None and SM.change(["set", "shortcuts", "0"], {}) is None
          and "Room chip" in pages and SM.change(["set", "room_chip_side", "left"], {}) == {"room_chip_side": "left"})
    check("at a profile's open", "settings_model.retire(cfg())" in srcs.glue_src())



def test_what_offers_a_tip_v3912():
    """3.9.12: the way to add a tip comes up on a
    card I pressed Again or Hard on today or yesterday, one that took well over my usual, a leech or nearly one; a
    crewmate's ask has its own Tip button."""
    import sqlite3 as _sql
    import types
    from due_crew import cards as K, hooks
    check("slow: twice my usual and never under eight seconds; not known, no",
          hooks.slow(20000, 9000) and not hooks.slow(17000, 9000) and not hooks.slow(7000, 2000) and hooks.slow(8000, 2000)
          and not hooks.slow(60000, None) and not hooks.slow(None, 5000) and not hooks.slow("x", 5))
    check("nearly a leech: the tag, or within two lapses of the deck's threshold; leeches off or no lapse, no",
          hooks.near_leech(0, 8, True) and hooks.near_leech(6, 8) and hooks.near_leech(9, 8) and not hooks.near_leech(5, 8)
          and not hooks.near_leech(3, 0) and not hooks.near_leech(0, 2) and not hooks.near_leech("x", 8))
    conn = _sql.connect(":memory:")
    conn.execute("CREATE TABLE revlog (id INTEGER, cid INTEGER, ease INTEGER, time INTEGER)")
    conn.executemany("INSERT INTO revlog VALUES (?, 1, 3, ?)", [(i, 4000 + (i % 2) * 2000) for i in range(1, 11)])
    db = types.SimpleNamespace(scalar=lambda q, *a: (conn.execute(q, a).fetchone() or [None])[0])
    conf = {"lapse": {"leechFails": 8}}
    col = types.SimpleNamespace(db=db, decks=types.SimpleNamespace(config_dict_for_deck_id=lambda did: conf if did == 7 else {}))
    K._USUAL.clear()
    check("my usual: the average of my last answers, asked once a day", K._usual(col, "d1") == 5000 and
          (conn.execute("DELETE FROM revlog") and K._usual(col, "d1") == 5000) and K._usual(col, "d2") is None)
    K._USUAL.clear()
    card = types.SimpleNamespace(did=1, odid=7, time_taken=lambda: 12345, note=lambda: types.SimpleNamespace(has_tag=lambda t: t == "leech"))
    check("how long it's been up, and the deck's leech rule (a filtered deck's card: its home deck's); an Anki that says neither, nothing",
          K._taken(card) == 12345 and K._leech(col, card) == (8, True)
          and K._taken(types.SimpleNamespace()) == 0 and K._leech(types.SimpleNamespace(), types.SimpleNamespace()) == (0, False))
    src = open(os.path.join(REPO, "due_crew", "cards.py"), encoding="utf-8").read()
    check("the offer: Again or Hard since yesterday, or slow, or nearly a leech; and an ask still has its Tip",
          "ease IN (1, 2) LIMIT 1" in src and "hooks.slow(_taken(card), _usual(col, day)) or hooks.near_leech(card.lapses, *_leech(col, card))" in src
          and '"kind": "asked"' in src and '"act": _t("Tip")' in src)


def test_languages_v3100():
    """3.10.0 (the maintainer: Spanish, Portuguese, German, French; drafted by AI and said so, with a way to send a better
    wording; Anki's language unless Settings says otherwise): words.py, the files, the crew board in another language."""
    import importlib.util
    from due_crew import words
    check("which language: Settings' pick, or Anki's; one we haven't got is English",
          words.pick("auto", "pt_BR") == "pt" and words.pick(None, "es-ES") == "es" and words.pick("de", "fr") == "de"
          and words.pick("auto", "ja") == "en" and words.pick("xx", "") == "en" and words.code_of("FR_fr") == "fr")
    try:
        check("English is the key: said as written, names filled, a count picks its phrase",
              words.use("en") == "en" and words.t("{n} days", n=3) == "3 days" and words.tn("{n} day this week", "{n} days this week", 1) == "1 day this week"
              and words.t("no such phrase") == "no such phrase" and words.later("Today") == "Today")
        check("another language: its phrase, the English when it hasn't got one, months by name",
              words.use("es") == "es" and words.lang() == "es" and words.t("Today") == "Hoy" and words.t("{n} days", n=3) == "3 días"
              and words.t("no such phrase") == "no such phrase" and words.month(8) == "ago" and words.use("xx") == "en")
        spec = importlib.util.spec_from_file_location("dc_words_tool", os.path.join(REPO, "tools", "words.py"))
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        rep = tool.report()
        check("every language has every phrase the code asks for, none left over, each with its English's {names} and no markup of its own",
              sorted(rep) == ["de", "es", "fr", "pt"] and all(not any(r.values()) for r in rep.values()),
              {c: {k: v[:3] for k, v in r.items() if v} for c, r in rep.items()})
        labels = ["2026-09-27", "2026-09-26", "2026-09-25", "2026-09-24", "2026-09-23", "2026-09-22", "2026-09-21"]
        ent = lambda uid, name, days, you=False, last="2026-09-27T10:00:00Z": {
            "user_id": uid, "name": name, "you": you, "paused": False, "last_updated": last, "exam_date": "", "days": days, "decks": []}
        data = {"entries": [ent("me", "Sammy", {labels[0]: {"studied": True, "reviews": 50, "studyTimeMs": 600000}}, you=True),
                            ent("n", "Nia", {labels[1]: {"studied": True, "reviews": 30, "studyTimeMs": 60000}}),
                            ent("w", "Wren", {}, last="2026-01-02T10:00:00Z")],
                "labels": labels, "tomorrow": "2026-09-28", "pending": []}
        words.use("de")
        page = board.render(data, {"period": "today"}, 0)
        check("the crew board in German: its views, heads, yesterday's row, the bench, the foot; none of their English left",
              all(w in page for w in (">Heute<", ">Woche<", ">Wiederholungen<", ">Serie<", "&middot; gestern<", ">seit Jan<", ">Freunde<", 'aria-label="Meine Zahlen teilen"', "Aktualisiert "))
              and not any(w in page for w in (">Today<", ">Reviews<", "&middot; yesterday<", ">since Jan<", ">Friends<", "Share my stats")), page[:300])
        st = board._settings_board({"lang": "fr"})
        check("Settings › Board › Language: Anki's or one of five, each in its own name; who drafted them, and where a better wording goes",
              all(f"set:lang:{c}" in st for c in words.CHOICES) and ">Español<" in st and ">Français<" in st and "une IA" not in st and "KI entworfen" in st
              and "setfeedback" in st and settings_model_change(["set", "lang", "pt"]) == {"lang": "pt"} and settings_model_change(["set", "lang", "xx"]) is None)
    finally:
        words.use("en")
    check("spoken at a profile's open and when the setting changes; never a file of its own to write",
          "speak()" in srcs.glue_src() and 'if "lang" in changed:' in srcs.glue_src() and "open(" in srcs.due_src("words.py") and '"w"' not in srcs.due_src("words.py"))


def test_languages_squads_round():
    """3.10.0, the Squads round: a squad's table, bingo's words, the fridge, the scrapbook, the room's lobby, the Cheer
    window and a cheer's banner say theirs in another language (from lang/de.json, or the round's part until it's merged)."""
    import json
    from due_crew import bingo, scrapbook, words
    cat = dict(words.catalog("de"))
    part = os.path.join(REPO, "lang_parts", "squads.json")
    if os.path.exists(part):
        with open(part, encoding="utf-8") as fh:
            cat.update({k: v[2] for k, v in json.load(fh).items()})
    view = {"state": "ok", "squads": [{"id": "s1", "name": "orca"}], "current": "s1", "name": "orca", "open": False, "founder_me": True,
            "day": "2026-09-27", "yesterday": "2026-09-26", "people": 2, "reviews": 80,
            "rows": [{"user_id": "me", "name": "Sammy", "you": True, "day": "2026-09-27", "reviews": 50, "time_ms": 600000, "retention": 90.0, "streak": 3, "week": 5},
                     {"user_id": "n", "name": "Nia", "day": "2026-09-26", "reviews": 30, "time_ms": 60000, "retention": 80.0, "streak": 1, "week": 2}]}
    item = {"from": "dre", "name": "Dre", "at": "2026-10-29", "a": "purple", "n": "", "d": {"k": "draw", "s": [[0, 10, 10, 50, 50]]}}
    english = board._squads_html(view, {})
    try:
        words.use("de")
        words._state["cat"] = cat
        sq = board._squads_html(view, {})
        check("a squad's table in German: its heads, its line, its foot; none of their English left",
              all(w in sq for w in (">Wiederholungen", "2 in orca &middot; gesperrt", "1 lernen heute", "&middot; gestern<", ">Einladung kopieren<",
                                    ">Verlassen<", "5/7 Tage<", "+ Gruppe gründen / beitreten"))
              and not any(w in sq for w in ("locked", "studying today", ">Leave<", "7 days", "Create / join")), sq[-600:])
        check("the squad's page is the same but for its words", len(re.findall(r"<tr", sq)) == len(re.findall(r"<tr", english))
              and re.findall(r"duecrew:[a-z0-9:]+", sq) == re.findall(r"duecrew:[a-z0-9:]+", english))
        week = bingo.week_labels("2026-09-23")
        facts = bingo.facts(week, "2026-09-23", {}, {}, {})
        check("bingo's progress, the board's days and the scrapbook's lines in German, each phrase whole",
              bingo.progress({"type": "days", "params": {"days": 3}}, facts) == (False, "0 von 3 Tagen")
              and bingo.progress({"type": "nope"}, facts)[1] == "Aktualisiere Due Crew, um dieses zu spielen"
              and board._short_day("2026-10-14") == "14. Okt" and board._week_span("2026-W40") == "Woche vom 28. Sep"
              and scrapbook.month_line([], 3) == ("", "3 Tage", " dabei gewesen.") and scrapbook.month_said("May") == "Mai"
              and scrapbook.year_line(2026, 2, 1200, False) == ("2 Tage dabei gewesen, und ", "1,200 Wiederholungen", ".")
              and board.and_more(["Dre", "Mo", "Ana", "Kai", "Lu"]) == "Dre, Mo, Ana und 2 weitere")
        fr = board.fridge_html([item], {}, {"sev": True})
        cw = board.cheer_overlay_js({"uid": "dre", "name": "Dre", "emojis": ["x"]})
        said = json.loads(re.search(r"var V = (\{.*?\});\n", cw).group(1).replace("<\\/", "</"))["w"]
        check("the fridge is drawn again for another language; the Cheer window is sent its words, and says them by their English",
              'title="Abnehmen"' in fr
              and said.get("Cancel") == "Abbrechen" and said.get("Cheer {name}") == "{name} anfeuern" and "say('Cancel')" in cw
              and "klick, um eins zur" in board.flurry_js(["x"], "t", back=("dre", "x")))
    finally:
        words.use("en")
    check("back in English the fridge is drawn again, and the Cheer window is sent no words",
          'title="Take it down"' in board.fridge_html([item], {}, {"sev": True})
          and '"w": {}' in board.cheer_overlay_js({"uid": "dre", "name": "Dre", "emojis": ["x"]}))


def settings_model_change(parts):
    from due_crew import settings_model
    return settings_model.change(parts, {})


def test_polaroid_tape_is_the_pips_colour():
    """After 3.9.12: a doodle drawn in one
    colour by someone who has since changed theirs is taped in the colour their Pip wears now; the drawing keeps its ink."""
    draw = {"k": "draw", "s": [[0, 10, 10, 50, 50]]}
    people = {"dre": {"user_id": "dre", "name": "Dre", "look": [], "accent": "rose"}}
    item = {"from": "dre", "name": "Dre", "at": "2026-10-29", "a": "purple", "n": "", "d": draw}
    fr = board.fridge_html([item], people, {"sev": True})
    rose, purple = board.accent_pair("rose"), board.accent_pair("purple")
    rgb = lambda c: ",".join(str(int(c.lstrip("#")[i:i + 2], 16)) for i in (0, 2, 4))
    check("the fridge: taped in the Pip's colour now, the drawing in the ink it came in",
          f"--ft:rgba({rgb(rose[1])},.6)" in fr and f"--pa:{rose[0]}" in fr and f"--fa:{purple[0]}" in fr and f"rgba({rgb(purple[1])}" not in fr, fr[:300])
    gone = board.fridge_html([item], {}, {"sev": True})
    check("the fridge: someone no longer in my crew keeps the colour it came in", f"--ft:rgba({rgb(purple[1])},.6)" in gone)
    check("the scrapbook's polaroid is taped in the same: its person's colour now, else the one it came in",
          "background: var(--a)" in srcs.due_src("board/scrapbook.py") and "accent_pair(now or x.get(\"a\"))" in srcs.due_src("board/scrapbook.py"))


def test_field_log_15_nov():
    """The field log of 14 Nov: view:insights on 3.9.12 (5 times, 3 people) was the map's own `_map_know`, missing
    from views.INSIGHTS, so every Insights with a map slipped; req:settings:404 was a new account's first pull."""
    import re as _re
    from due_crew import views
    src = srcs.due_src("team_flow.py")
    keys = set(_re.findall(r'out\["([a-z_]+)"\]', src[src.index("def _work_steps("):src.index("def _since_ms(")]))
    keys |= set(_re.findall(r'out\["(_?map_[a-z]+)"\]', src))  # and what the map's picture leaves on the view (map_prev, map_since: 17 Nov)
    check("every key the Insights view is given is in its shape", keys and keys <= set(views.INSIGHTS), sorted(keys - set(views.INSIGHTS)))
    check("a map's view fits: no slip", views.insights_wrong({"map": [], "map_by": "deck", "_map_know": {"x": 1}, "_map_missed": set(), "map_ways": []}) == [])
    from due_crew.backend import api
    check("a new account's first GET /settings 404 isn't counted as going wrong; anything else is",
          ("GET", "/settings", 404) in api.EXPECTED and "not in EXPECTED" in open(api.__file__).read() and ("PUT", "/settings", 404) not in api.EXPECTED)


def test_never_imports_itself_by_name():
    """the maintainer's crash, 15 Nov: the reviewer's "Due Crew: your tip…" did __import__("due_crew.cards"), but AnkiWeb installs
    the add-on in a folder named 2035408484, so it raised ModuleNotFoundError. Every import of its own modules is
    relative; no code names the package (an import, __import__ or import_module of "due_crew…")."""
    import ast
    bad = []
    for root, _dirs, files in os.walk(os.path.join(REPO, "due_crew")):
        for f in files:
            if not f.endswith(".py"):
                continue
            path = os.path.join(root, f)
            for n in ast.walk(ast.parse(open(path, encoding="utf-8").read())):
                if isinstance(n, ast.ImportFrom) and n.level == 0 and (n.module or "").split(".")[0] == "due_crew":
                    bad.append((path, n.lineno))
                elif isinstance(n, ast.Import) and any(a.name.split(".")[0] == "due_crew" for a in n.names):
                    bad.append((path, n.lineno))
                elif (isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)
                      and n.args[0].value.split(".")[0] == "due_crew"
                      and getattr(n.func, "id", getattr(n.func, "attr", "")) in ("__import__", "import_module")):
                    bad.append((path, n.lineno))
    check("the add-on never imports itself by its folder's name (AnkiWeb's is 2035408484)", bad == [], bad)


def test_scrapbook_scattered_and_fridge_stays_v3912():
    """the maintainer, 16 Nov: the scrapbook swept his Decks screen (a sign-out did, 3.9.10's rule) and Pin up lost each drawing's
    place; "They shouldn't leave when a 13th arrives"; a month's keepsakes scattered on the page, not stacked."""
    import re as _re
    from due_crew import fridge as FR, scrapbook as S
    from due_crew.board import scrapbook as BS
    draw = {"k": "draw", "s": [[0, 10, 10, 50, 50]]}
    items = [S.clean_one({"k": "pz", "from": "dre", "name": "Dre", "at": f"2026-11-{d:02d}", "n": f"n{d}", "d": draw}) for d in range(1, 9)]
    lies = [BS._scatter(x) for x in items]
    got = [_re.fullmatch(r"--r:(-?[\d.]+)deg;--dx:(-?\d+)px;--dy:(-?\d+)px;width:(\d+)%;justify-self:(start|center|end)", s) for s in lies]
    check("scattered: each keepsake lies its own way (a tilt of three degrees at most, a nudge smaller than the gap), the same at every draw",
          all(got) and all(abs(float(m.group(1))) <= 3 and abs(int(m.group(2))) <= 6 and abs(int(m.group(3))) <= 7 and 80 <= int(m.group(4)) <= 100 for m in got)
          and len(set(lies)) > 4 and lies == [BS._scatter(x) for x in items], lies[:3])
    page = BS._columns(items, {}, False, [])
    check("scattered: drawn askew in its column, straight under the pointer, still with Reduce motion",
          page.count('<div class="sb-s" style="--r:') == 8 and "#due-crew .sb-s:hover, #due-crew .sb-s:focus-within { transform: none; z-index: 2; }" in BS.SCRAP_CSS
          and "prefers-reduced-motion: reduce" in BS.SCRAP_CSS)
    check("the fridge: only I take one down (its ceiling is the file's, not the screen's); a kept polaroid remembers where it hung",
          FR.KEEP == 100 and S.clean_one(S.from_fridge({"from": "dre", "name": "Dre", "at": "2026-11-01", "d": draw, "p": ["l", -30, 200]}))["p"] == ["l", -30, 200]
          and "p" not in S.clean_one(S.from_fridge({"from": "dre", "name": "Dre", "at": "2026-11-01", "d": draw, "p": [1, 2]}))
          and "_make_way(w, uid)" in srcs.due_src("closet_flow.py") and 'w["fridge"] = []\n    if uid:' not in srcs.due_src("closet_flow.py"))


def test_field_log_choices_v3100():
    """the maintainer, 16 Nov, after the field log: a computer off the network counts once a day a route; an invite that matches
    nobody says what to do next."""
    from due_crew import errs
    from due_crew.backend import api
    t = errs.Tally()
    was = dict(errs._now)
    try:
        errs._now.update(on=True, tally=t, after=None)
        for _ in range(5):
            errs.count("req:sync:offline")
            errs.count("req:sync:timeout")
        errs.count("req:board:offline")
        day = t.days[errs.today()]
        check("offline: once a day a route, however often it tried; anything else as often as it happened",
              day.get("req:sync:offline") == 1 and day.get("req:board:offline") == 1 and day.get("req:sync:timeout") == 5, day)
    finally:
        errs._now.clear()
        errs._now.update(was)
    check("an invite that matches nobody: what to do next", "Ask them for a new one, or for their code." in api.NO_INVITE
          and open(api.__file__, encoding="utf-8").read().count("NO_INVITE") == 3)


def test_answer_side_offers_can_be_turned_off_v3101():
    """3.10.1: two switches in Settings › Study › Reviewing, on by default, a person's (they follow the account)."""
    from due_crew import account, settings_model as SM
    study = board._settings_study({})
    check("two rows under Reviewing, each a switch, on unless turned off, found by Find a setting",
          "set:tip_offer:0" in study and "set:knows_show:0" in study and "Offer to add a tip" in study and "Friends who know a card" in study
          and "set:tip_offer:1" in board._settings_study({"tip_offer": False})
          and SM.change(["set", "tip_offer", "0"], {}) == {"tip_offer": False} and SM.change(["set", "knows_show", "1"], {}) == {"knows_show": True}
          and {"tip_offer", "knows_show"} <= set(account.ACCOUNT_KEYS) and '"set:tip_offer:"' in srcs.due_src("board/settings.py"))
    src = srcs.due_src("cards.py")
    check("off: who knows it isn't shown (a tip or a question someone left still is), and nothing offers a tip or asks what made it click",
          'view.get("kind") == "knows" and not app.cfg().get("knows_show", True)' in src
          and 'hooks.view(hook, stuck, offer and offers, has_turned, offers and has_turned and hooks.may_ask(guid, day))' in src)


def test_a_plans_deck_is_shared_v3102():
    """3.10.2: who knows a card, friends' tips and Crew › Decks read the decks I share, and a plan on a
    deck didn't count, so almost nobody had any. A plan's deck is shared with my crew, said before Follow and once
    at the board's foot for a plan already running; unticking it in Crew › Decks is the way off; stopping asks."""
    from due_crew import plan_share as PS
    states = {"a": {"deck_id": 11}, "b": {"deck_id": 12}, "c": {"deck_id": 13, "share": PS.ON}, "d": {"deck_id": 99}, "e": {}, "f": {"deck_id": 11}}
    add, mark = PS.due(states, [12], lambda d: d != 99)
    check("each plan looked at once: its deck shared, one I share already marked mine, a deck that's gone or a plan with none left alone",
          add == [("a", 11)] and sorted(mark) == [("b", PS.MINE), ("f", PS.MINE)], (add, mark))
    states["a"]["share"] = PS.ON
    check("never added twice: unticking it in Crew › Decks stays off", PS.due(states, [], lambda d: True)[0] == [("b", 12), ("d", 99), ("f", 11)]
          and PS.due({"a": {"deck_id": 11, "share": PS.ON}}, [], lambda d: True) == ([], []))
    check("stopping asks only when this shared it and it's still shared; Stop sharing takes that deck alone off",
          PS.asks({"deck_id": 11, "share": PS.ON}, [11, 12]) and not PS.asks({"deck_id": 11, "share": PS.MINE}, [11])
          and not PS.asks({"deck_id": 11, "share": PS.ON}, [12]) and not PS.asks({}, [11]) and PS.without([11, 12], 11) == [12])
    note = board._share_line({"plan_share_note": ["Big <Step> 1"]})
    two = board._share_line({"plan_share_note": ["A", "B"]})
    check("said once at the board's foot, the deck's name escaped, with the way off and Got it; nothing when there's nothing to say",
          "<b>Big &lt;Step&gt; 1</b> is shared with your crew" in note and "duecrew:sharesee" in note and "duecrew:sharetold" in note
          and "<b>A and B</b> are shared" in two and board._share_line({}) == "")
    src = srcs.flow_src() + srcs.due_src("plan_share_flow.py")
    check("the glue: at a follow (no note: the window said so), at the morning for a plan already running, and at a stop",
          'plan_share_flow.sync(new=plan["id"])' in src and "plan_share_flow.sync()  # 3.10.2" in src and "plan_share_flow.stopped(was)" in src
          and "if pid != new" in src and "no=stop, no_label=_t(\"Stop sharing\")" in src)
    check("said before Follow, in the window", "Your crew sees this deck while you’re on the plan" in srcs.due_src("ui/follow_dialog.py"))
    from due_crew import views
    check("the map's picture leaves its week-ago map on the Insights view: in its shape (it slipped)",
          views.insights_wrong({"map_prev": {"x": 1}, "map_since": "2026-11-10"}) == [] and views.insights_wrong({"map_prev": None, "map_since": ""}) == [])


def test_beside_a_dashboard_v3102():
    """3.10.2: a dashboard in
    the Decks screen's place asks our hook only for what a person put in its grid. Under it by default, in
    its grid where placed, the whole row either way."""
    from due_crew import onigiri
    js = onigiri.under_js('<div id="due-crew">x</div><script>window.a = "</script>";</script>')
    check("under a dashboard: into #dc-oni, the page's main column, scripts run",
          "host.id = 'dc-oni'" in js and ".main-content" in js
          and "createElement('script')" in js and "</script>" not in js and "<\\/script>" in js)

    class _Mw:
        onigiri_present = True

    class _Cell:
        stats = ""

    class _Page(_Cell):
        tree = ""
    check("its grid asking for a cell's worth is told apart from a page's own draw; the hook draws nothing there",
          onigiri.asked(_Mw(), _Cell()) and not onigiri.asked(_Mw(), _Page()) and not onigiri.asked(object(), _Cell())
          and not hasattr(onigiri, "GRID_JS")
          and "if onigiri.asked(mw, content):\n        return" in srcs.due_src("glue/render.py"))
    check("its sidebar's entry: never raises where there's no such add-on", onigiri.sidebar("duecrew:onishow|k") is False)
    src = srcs.due_src("glue/render.py")
    check("the Decks screen drawn without asking us gets the same draw under it; one that asked doesn't get two",
          '_state["hook_drew"] = True' in src and 'if _state.pop("hook_drew", False) or mw.state != "deckBrowser" or not getattr(mw, onigiri.PRESENT, False)' in src
          and "onigiri.under_js(c.stats)" in src and src.index("_under(deck_browser)") < src.index("keep, fridge = _board_js(drawn=True)", src.index("def _on_did_render")))
    check("the sidebar's command has its handler, and carries the board's key",
          '"onishow": (0, None' in srcs.due_src("glue/table.py")
          and 'onigiri.sidebar("duecrew:onishow|" + board.BOARD_KEY)' in srcs.due_src("glue/profile.py"))
    check("it is never imported by the folder's name but its own", 'ADDON = "1011095603"' in srcs.due_src("onigiri.py"))


def test_the_fifteens_sound_v3103():
    """3.10.3: Fire and Brown noise, picked from the arrow beside Fifteen?, played by the top bar's page
    while a session runs."""
    from due_crew import focus_sound as fs
    conf = json.load(open(os.path.join(REPO, "due_crew", "config.json")))
    check("off unless picked; this computer's; a pick that isn't one of ours is off",
          conf.get(fs.KEY) == "off" and fs.pick({}) == "off" and fs.pick({fs.KEY: "fire"}) == "fire"
          and fs.pick({fs.KEY: "waves"}) == "off" and fs.KINDS == ("off", "fire", "brown"))
    from due_crew import account
    check("never the account's: each computer its own", fs.KEY not in account.ACCOUNT_KEYS)
    a = datetime.datetime(2026, 11, 22, 18, 0, tzinfo=datetime.timezone.utc)
    st = fs.state((a, a + datetime.timedelta(minutes=15)), "fire", fs.files("2035408484", ["fire"]))
    check("the player is told the pick, the session's span and where the recording is",
          st["kind"] == "fire" and st["until"] - st["from"] == 15 * 60 * 1000
          and st["files"] == {"fire": "/_addons/2035408484/sounds/fire.ogg"} and fs.state(None, "fire") is None)
    on, off, stop = fs.js(st), fs.js(dict(st, kind="off")), fs.js(None)
    check("the sounds themselves go only once one is picked; in no session it's told to stop",
          "window.dcSounds" in on and "dcRoomSound" in on and "AudioBufferSourceNode" not in off and "dcRoomSound" in off
          and stop == "window.dcRoomSound && window.dcRoomSound.set(null);")
    src = srcs.due_src("rooms.py")
    check("picked from Fifteen?'s arrow, heard at once, and every redraw of the bars tells the player",
          "for kind in focus_sound.KINDS:" in src and "act.setCheckable(True)" in src and "set_sound(k)" in src
          and "t, m, b = [_sound_js(top, room)], [], []" in src
          and 'setWebExports(__name__.split(".")[0], r"(sounds/[^/]+\\.ogg|' in srcs.due_src("glue/joined.py"))  # 3.11.4: and a background photo
    check("the recording's credit and licence are said", "inchadney" in open(os.path.join(REPO, "due_crew", "sounds", "CREDITS.md")).read()
          and "sounds/fire.ogg" in open(os.path.join(REPO, "LICENSE")).read())


def test_typing_and_tools_menu_v3103():
    """3.10.3 (reported on Anki 26.09, a Mac): typing in a box of ours set off Anki's letter keys
    (b: Browse), and Tools › Pip's closet opened it out of sight under a long deck list."""
    from due_crew import keys

    class _Key:
        def __init__(self, t): self.t = t
        def toString(self): return self.t

    class _Sc:
        def __init__(self, t, on=True): self.t, self.on, self.log = t, on, []
        def key(self): return _Key(self.t)
        def isEnabled(self): return self.on
        def setEnabled(self, v): self.on = v; self.log.append(v)

    class _Mw:
        def __init__(self, scs): self.scs = scs
        def findChildren(self, _): return self.scs
    b, ctrl, f5, off = _Sc("B"), _Sc("Ctrl+B"), _Sc("F5"), _Sc("T", on=False)
    m = _Mw([b, ctrl, f5, off])
    keys.typing(True, m)
    held = (b.on, ctrl.on, f5.on, off.on)
    keys.typing(True, m)  # a second box gains the caret before the first says it lost it
    keys.typing(False, m)
    check("while a box of ours is typed in, Anki's bare letter keys are off; the rest, and ones already off, are left",
          held == (False, True, True, False) and (b.on, ctrl.on, f5.on, off.on) == (True, True, True, False) and not off.log)
    check("the page says so from any text box, with the board's key; never from a tick or a button",
          "focusin" in keys.WATCH_JS and "focusout" in keys.WATCH_JS and "'duecrew:typing:' + on + '|' + window.dcBK" in keys.WATCH_JS
          and "checkbox|radio|button" in keys.WATCH_JS)
    check("its command has a handler, the page gets the watcher at each draw, and a screen left mid-typing gives the keys back",
          '"typing": (1, lambda p: p[2] in ("0", "1")' in srcs.due_src("glue/table.py")
          and 'content.stats += "<script>" + keys.WATCH_JS + "</script>"' in srcs.due_src("glue/render.py") and "</script>" not in keys.WATCH_JS
          and "gui_hooks.state_will_change.append(lambda new, old: keys.typing(False))" in srcs.due_src("glue/joined.py"))
    src = srcs.due_src("glue/profile.py")
    check("Tools › Settings, Pip's closet and Scrapbook bring what they open into view",
          'SHOWN = ("Settings…", "Pip’s closet…", "Scrapbook…")' in src and "if label in SHOWN:\n            fn = _then_show(fn)" in src
          and "app.board_eval(onigiri.SHOW_JS)" in src)


def test_streak_across_a_clock_change_v3104():
    """3.10.4 (feedback, 25 Nov 2026: a streak of over 300 days read as 170-something): past days were cut
    in 86400-second blocks back from today's rollover, so every day on the far side of a clock change had
    bounds an hour off; a day studied only in that hour read as a day missed, and the streak ended there
    the next time it was counted from the log."""
    import sqlite3
    import time as _time
    from due_crew.stats.streak import StreakTracker
    from due_crew.stats.queries import StatsQueries
    import fakes
    was = os.environ.get("TZ")
    os.environ["TZ"] = "America/New_York"
    _time.tzset()
    try:
        today = datetime.date(2026, 11, 25)
        early = datetime.date(2026, 6, 10)  # in summer time; the clocks went back on 1 Nov
        conn = sqlite3.connect(":memory:")
        fakes.make_collection(conn)
        for i in range(0, 301):
            d = today - datetime.timedelta(days=i)
            at = datetime.datetime.combine(d, datetime.time(4, 30) if d == early else datetime.time(12))
            fakes.add_review(conn, int(_time.mktime(at.timetuple())) * 1000)
        cutoff = int(_time.mktime(datetime.datetime(2026, 11, 26, 4, 0).timetuple()))
        q = StatsQueries(fakes.FakeCol(conn, cutoff))
        ago = (today - early).days
        check("a day studied only in the hour after rollover, before a clock change, is still that day",
              q.reviews_for_day(ago) == 1 and q.reviews_for_day(ago + 1) == 1 and ago in q.studied_days_ago(None)
              and q.studied_days_ago(64) == set(range(0, 64)))
        check("so the streak runs through it", StreakTracker(q, tempfile.mkdtemp()).current() == 301,
              StreakTracker(q, tempfile.mkdtemp()).current())
        check("today's own bounds are Anki's, to the second", q.day_bounds_ms(0)[1] == cutoff * 1000
              and q.day_bounds_ms(0)[0] == (cutoff - 86400) * 1000)
    finally:
        if was is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = was
        _time.tzset()


def test_ask_one_person_v3110():
    """3.11.0: an ask may be for one person. The server hands it to them alone; an older server never gets
    one; the one asked sees a line on the board and "asked you" on the card."""
    import fakes
    from due_crew import together
    from due_crew.app import _state
    from due_crew.backend import shapes
    store = world({"sam": "Sammy", "dre": "Dre", "mo": "Mo"},
                  {"sam": ["dre", "mo"], "dre": ["sam"], "mo": ["sam"]})
    labels = [(TODAY - datetime.timedelta(days=i)).isoformat() for i in range(7)]
    tomorrow = (TODAY + datetime.timedelta(days=1)).isoformat()
    sam, dre, mo = new_client(store, "sam", "Sammy"), new_client(store, "dre", "Dre"), new_client(store, "mo", "Mo")
    sam.fetch_board(labels, tomorrow=tomorrow)
    check("the server says an ask may name who it's for, and how many stay open", sam.session.get("ask_to") == 12)
    sam.session["tricky"] = [{"guid": "g1", "text": "S3", "deck": "Cardio", "at": labels[0], "q": "why?", "to": "dre"},
                             {"guid": "g2", "text": "S4", "deck": "Cardio", "at": labels[0]}]
    sam.push(labels, {})
    kept = json.loads(store.weeks["sam"][0])["tricky"]
    check("it rides my week with who it's for, and never the card's text",
          [(t["guid"], t.get("to")) for t in kept] == [("g1", "dre"), ("g2", None)] and not any("text" in t for t in kept))
    for_dre = next(e for e in dre.fetch_board(labels, tomorrow=tomorrow)["entries"] if e["user_id"] == "sam")["tricky"]
    for_mo = next(e for e in mo.fetch_board(labels, tomorrow=tomorrow)["entries"] if e["user_id"] == "sam")["tricky"]
    check("the one it's for is handed it, marked theirs; anyone else gets only the ask to everyone",
          [(t["guid"], t.get("mine"), "to" in t) for t in for_dre] == [("g1", True, False), ("g2", None, False)]
          and [t["guid"] for t in for_mo] == ["g2"], (for_dre, for_mo))
    # Dec 2026 (the consent pass): a tip takes an ask down only from someone it was handed to; a card's guid
    # is no secret, so a friend who was never handed it could take it off my week (worker/test/ask.test.ts)
    mo.send_cheer("sam", "💡", note="like this", guid="g1")
    check("a tip from a friend the ask wasn't for leaves it up",
          [t["guid"] for t in json.loads(store.weeks["sam"][0])["tricky"]] == ["g1", "g2"])
    sam.push(labels, {})
    check("and so does my next sync, their cheer still waiting",
          [t["guid"] for t in json.loads(store.weeks["sam"][0])["tricky"]] == ["g1", "g2"])
    dre.send_cheer("sam", "💡", note="like this", guid="g1")
    check("the one it's for answers it: down", [t["guid"] for t in json.loads(store.weeks["sam"][0])["tricky"]] == ["g2"])
    store.cheers.pop(("sam", "dre"), None)
    store.cheers.pop(("sam", "mo"), None)
    sam.session["tricky"] = [{"guid": "g1", "text": "S3", "deck": "Cardio", "at": labels[0], "q": "why?", "to": "dre"},
                             {"guid": "g2", "text": "S4", "deck": "Cardio", "at": labels[0]}]
    sam.push(labels, {})
    # an older server: nothing that names a person leaves this computer
    store.takes_ask_to = False
    sam.fetch_board(labels, tomorrow=tomorrow)
    sam.push(labels, {})
    check("to a server that wouldn't hand it to one person, an ask for one person isn't sent at all",
          not sam.session.get("ask_to") and [t["guid"] for t in json.loads(store.weeks["sam"][0])["tricky"]] == ["g2"]
          and [t.get("to") for t in sam.session["tricky"]] == ["dre", None])
    store.takes_ask_to = True
    check("more asks stay open than the three there were, to a ceiling",
          len(shapes.clean_tricky([{"guid": f"g{i}", "at": labels[0]} for i in range(20)], labels[0])) == 12)
    bad = dict(json.loads(store.weeks["sam"][0]), tricky=[{"guid": "g1", "deck": "", "at": labels[0], "to": "not a uid!"}])
    try:
        store._clean_week(bad)
        refused = False
    except fakes.Bad:
        refused = True
    check("who it's for has to look like a person", refused)
    # the one asked: a line on the board, one a person, till looked at
    saved = dict(_state)
    was = together._wrap_data().get("asked_seen")
    try:
        together._wrap_data().pop("asked_seen", None)
        _state["entries"] = [{"user_id": "sam", "name": "Sammy <b>", "you": False,
                              "tricky": [{"guid": "g1", "mine": True}, {"guid": "g3", "mine": True}, {"guid": "g2"}]},
                             {"user_id": "dre", "name": "Dre", "you": True}]
        line = together.asked_of_me()
        check("one line a person, however many cards", [(a["uid"], a["name"], a["n"]) for a in line] == [("sam", "Sammy", 2)], line)
        together.asked_seen("sam")
        check("Answer or Not now: looked at; a new ask brings the line back", together.asked_of_me() == []
              and (_state["entries"][0]["tricky"].append({"guid": "g9", "mine": True}) or together.asked_of_me()[0]["n"] == 1))
    finally:
        _state.clear()
        _state.update(saved)
        if was is None:
            together._wrap_data().pop("asked_seen", None)
        else:
            together._wrap_data()["asked_seen"] = was
    src = srcs.due_src("board/draw.py")
    check("the line is first in the board's run, its name escaped, with Answer and Not now",
          '_pycmd("askedsee:" + str(a.get("uid") or ""))' in src and '_pycmd("askedx:" + str(a.get("uid") or ""))' in src
          and '_html.escape(str(a.get("name") or "?"))' in src and "bans.insert(0," in src
          and all(f'"{c}": (1, None' in srcs.due_src("glue/table.py") for c in ("askedsee", "askedx")))
    csrc = srcs.due_src("cards.py")
    check("on the card it says asked you; the ask's window names who it's for only when the server hands it to them alone",
          '_t("{who} asked you about this", who=who) if me' in csrc and 'if client().session.get("ask_to") else []' in csrc
          and 'entry["to"] = str(to)' in csrc)
    check("my answer goes to the one who asked; sharing it with everyone stuck on the card is asked after",
          "_tip_for_all(flag[\"guid\"], tip, first)" in srcs.due_src("together.py")
          and 'hooks.put(guid, tip, log_today(mw.col), share=True)' in srcs.due_src("together.py"))


def test_ask_from_a_pip_v3111():
    """3.11.1: a knower's Pip on the card, clicked, is an ask for them.
    The ask, the list and a conversation are panes in Anki's own window (ui/panes.py), never windows."""
    import due_crew as dc
    from due_crew import cards, room_model as rm
    from due_crew.app import _state, client
    saved, was = dict(_state), dict(client().session)
    asked, real = [], cards.ask
    cards.ask = lambda card=None, to=None: asked.append(to)
    try:
        _state["entries"] = [{"user_id": "me", "name": "Me", "you": True}, {"user_id": "dre", "name": "Dre"}]
        client().session["ask_to"] = 12
        page = type("Ctx", (), {})()  # the review screen: a card's page, so the command comes keyed
        dc._on_js((False, None), f"duecrew:knowsask:dre|{rm.CMD_KEY}", page)
        dc._on_js((False, None), f"duecrew:knowsask:zed|{rm.CMD_KEY}", page)
        dc._on_js((False, None), f"duecrew:knowsask|{rm.CMD_KEY}", page)
        dc._on_js((False, None), "duecrew:knowsask:dre", page)  # no key: a card's own script
        check("a knower's Pip asks them; someone not in my crew, or no one named, is the ask as it was; unkeyed, nothing",
              asked == ["dre", None, None], asked)
        client().session.pop("ask_to", None)
        dc._on_js((False, None), f"duecrew:knowsask:dre|{rm.CMD_KEY}", page)
        check("a server that hands no ask to one person: the Pip is the ask to everyone", asked[-1] is None)
    finally:
        cards.ask = real
        _state.clear()
        _state.update(saved)
        client().session.clear()
        client().session.update(was)
    src = srcs.due_src("cards.py")
    panes = open(os.path.join(REPO, "due_crew", "ui", "panes.py")).read()
    check("the card's Pips carry who they are only for who knows it, and the click is keyed",
          '**({"u": u} if view.get("kind") == "knows" else {})' in src and "send('knowsask:' + who)" in src)
    check("the ask is a pane inside Anki's window: no dialog, no menu, no exec",
          "QDialog" not in panes and "QMenu" not in panes and ".exec()" not in panes and "panes.swap(panes.AskPane(" in src
          and not os.path.exists(os.path.join(REPO, "due_crew", "ui", "ask_dialog.py")))
    check("a pane's typing is its own (Anki's 1-4, Space and Enter stay out of it), and Esc closes it",
          "QEvent.Type.ShortcutOverride" in panes and "Key_Escape" in panes and "self._host.web.setFocus()" in panes)


def test_no_messages_v3113():
    """3.11.3: messages while studying are gone, everywhere: the add-on's parts, the Worker's routes and its
    inbox object, the beta list. An ask for one person stays, and waits on their board as asks do."""
    import glob
    from due_crew import account, errs, settings_model
    gone = [p for p in ("due_crew/chat.py", "due_crew/chat_flow.py", "due_crew/ui/chat_dialog.py", "worker/src/chat.ts",
                        "worker/test/chat.test.ts") if os.path.exists(os.path.join(REPO, p))]
    check("no messages: their files are gone", not gone, gone)
    left = []
    for path in glob.glob(os.path.join(REPO, "due_crew", "**", "*.py"), recursive=True) + glob.glob(os.path.join(REPO, "worker", "src", "*.ts")):
        text = open(path).read()
        if re.search(r"chat_flow|chat_ok|/chat/|INBOXES|CHAT_ALL|chat_ticket|duecrew:chat|FROM beta", text):
            left.append(os.path.relpath(path, REPO))
    check("no messages: nothing in the add-on or the Worker still reaches for them", not left, left)
    toml = open(os.path.join(REPO, "worker", "wrangler.toml")).read()
    check("no messages: the Worker deletes the inbox class it made (a migration that ran stays listed), and binds none",
          'deleted_classes = ["Inbox"]' in toml and 'new_sqlite_classes = ["Inbox"]' in toml and "INBOXES" not in toml)
    check("no messages: the beta list is dropped by a migration of its own, the one that made it untouched",
          "DROP TABLE IF EXISTS beta" in open(os.path.join(REPO, "worker", "migrations", "0034_no_beta.sql")).read()
          and "CREATE TABLE beta" in open(os.path.join(REPO, "worker", "migrations", "0033_beta.sql")).read())
    check("no messages: no switch, no account key, no route named",
          "chat" not in account.ACCOUNT_KEYS and "chat" not in [s if isinstance(s, str) else s[0] for s in settings_model.SWITCHES]
          and not [r for r in errs.ROUTES if "chat" in r or r.endswith("/beta")])
    check("no messages: the privacy page and the admin page say nothing of them",
          "Messages while studying" not in open(os.path.join(REPO, "site", "public", "privacy.html")).read()
          and "messages beta" not in open(os.path.join(REPO, "site", "public", "app.js")).read())
    store = world({"sam": "Sammy", "dre": "Dre"}, {"sam": ["dre"], "dre": ["sam"]})
    sam = new_client(store, "sam", "Sammy")
    labels = [(TODAY - datetime.timedelta(days=i)).isoformat() for i in range(7)]
    sam.fetch_board(labels, tomorrow=(TODAY + datetime.timedelta(days=1)).isoformat())
    check("an ask for one person stays: the server still says it hands one over", sam.session.get("ask_to") == 12 and "chat_ok" not in sam.session)


def test_ask_window_v3113():
    """3.11.3: the ask lists only crew with the card (who has it down, then who shares its deck, A to Z),
    is dragged by its top bar and opens where it was left."""
    from due_crew import cards
    from due_crew.app import _state
    src = srcs.due_src("cards.py")
    check("the ask and the chip read who knows a card the same way (the last sync's answer, or the morning's for one missed "
          "today for the first time): one function, and neither reads the session's cards by itself",
          src.count("card_info(card)") >= 3 and src.count('sess["cards_due"][guid]') == 1
          and 'info = (client().session.get("cards") or {}).get(guid) or {}' not in src)
    check("same deck: the same name, or one inside the other, whatever the case; never two different decks",
          cards.same_deck("Big Deck::Cardio", "big deck") and cards.same_deck("Big Deck", "Big Deck::Renal")
          and cards.same_deck("A", "a") and not cards.same_deck("Big Deck", "Big Deck 2")
          and not cards.same_deck("A::B", "A::C") and not cards.same_deck("", "A") and not cards.same_deck("A", None))
    saved = dict(_state)
    from aqt import mw as _mw
    was_col = getattr(_mw, "col", None)
    try:
        _state["entries"] = [{"user_id": "me", "name": "Me", "you": True, "decks": [{"name": "Big Deck"}]},
                             {"user_id": "dre", "name": "Dre", "decks": [{"name": "Big Deck"}]},
                             {"user_id": "mo", "name": "Mo", "decks": [{"name": "Other"}]},
                             {"user_id": "zo", "name": "Zo"}]
        _mw.col = types.SimpleNamespace(decks=types.SimpleNamespace(name=lambda did: {7: "Big Deck::Cardio"}[did]))
        card = types.SimpleNamespace(did=3, odid=7)
        check("with the card: crewmates who share its deck (a filtered deck's card by its home deck), never me",
              cards.with_deck(card) == {"dre"}, cards.with_deck(card))
        check("a deck that can't be named is nobody's", cards.with_deck(types.SimpleNamespace(did=99, odid=0)) == set())
    finally:
        _state.clear()
        _state.update(saved)
        _mw.col = was_col
    src, panes = srcs.due_src("cards.py"), open(os.path.join(REPO, "due_crew", "ui", "panes.py")).read()
    check("the ask's list is who knows the card, then who has it; no one else",
          "if u not in knows and u in have" in src and "have = with_deck(card)" in src)
    check("the pane is dragged by its top bar, stays inside Anki's window, and its place is kept on this computer",
          "class _Grip" in panes and "def _fit" in panes and 'c["ask_pos"] = [int(x), int(y)]' in src
          and '"pos": c.get("ask_pos"), "moved": _ask_moved' in src and "**_pane_at()" in src)
    from due_crew import account
    check("where the ask sits is this computer's, not the account's", "ask_pos" not in account.ACCOUNT_KEYS)


def test_ask_a_squad_v3113():
    """3.11.3: an ask may be for one squad of mine: its members who are my mutual friends are handed it,
    and only squads where one of them has the card are offered."""
    import fakes
    from due_crew import cards
    from due_crew.app import client
    store = world({"sam": "Sammy", "dre": "Dre", "mo": "Mo", "zo": "Zo"},
                  {"sam": ["dre", "mo"], "dre": ["sam"], "mo": ["sam"]})
    labels = [(TODAY - datetime.timedelta(days=i)).isoformat() for i in range(7)]
    tomorrow = (TODAY + datetime.timedelta(days=1)).isoformat()
    sam, dre, mo, zo = (new_client(store, u, n) for u, n in (("sam", "Sammy"), ("dre", "Dre"), ("mo", "Mo"), ("zo", "Zo")))
    sq = sam.create_squad("MS2")
    for other in (dre, zo):
        other.join_squad(sq["id"], sq["code"])
    sam.fetch_board(labels, tomorrow=tomorrow, with_decks=True)
    check("squad ask: the server says it takes one, and who each of my squads reaches: its members in my crew",
          sam.session.get("ask_sq") is True and sam.session.get("squad_crew") == {sq["id"]: ["dre"]}, sam.session.get("squad_crew"))
    sam.session["tricky"] = [{"guid": "g1", "text": "S3", "deck": "Cardio", "at": labels[0], "q": "why?", "sq": sq["id"]}]
    sam.push(labels, {})
    kept = json.loads(store.weeks["sam"][0])["tricky"]
    check("squad ask: it rides my week with its squad, never the card's text", kept == [{"guid": "g1", "deck": "Cardio", "at": labels[0], "q": "why?", "sq": sq["id"]}], kept)
    see = lambda who: next((e for e in who.fetch_board(labels, tomorrow=tomorrow)["entries"] if e["user_id"] == "sam"), {}).get("tricky") or []  # noqa: E731
    check("squad ask: a member in my crew is handed it, marked theirs; a friend outside the squad isn't; "
          "a member who isn't my friend gets no week of mine at all",
          [(t["guid"], t.get("mine"), "sq" in t) for t in see(dre)] == [("g1", True, False)] and see(mo) == [] and see(zo) == [])
    store.takes_ask_sq = False
    sam.fetch_board(labels, tomorrow=tomorrow)
    sam.push(labels, {})
    check("squad ask: a server that wouldn't hand it to a squad is never sent one (it stays here)",
          "tricky" not in json.loads(store.weeks["sam"][0]) and sam.session["tricky"][0].get("sq") == sq["id"])
    store.takes_ask_sq = True
    bad = dict(json.loads(store.weeks["sam"][0]), tricky=[{"guid": "g1", "deck": "", "at": labels[0], "sq": sq["id"], "to": "dre"}])
    try:
        store._clean_week(bad)
        refused = False
    except fakes.Bad:
        refused = True
    check("squad ask: a squad or a person, never both", refused)
    from due_crew import squads as squads_mod
    real, was_session = squads_mod._my_squads, dict(client().session)
    try:
        squads_mod._my_squads = lambda c=None: [{"id": "s1", "name": "MS2"}, {"id": "s2", "name": "Lab"}, {"id": "s3", "name": "Empty"}]
        client().session["squad_crew"] = {"s1": ["dre", "mo"], "s2": ["mo"], "s3": []}
        check("squad ask: only squads where someone I can reach has the card are offered, with how many",
              cards.ask_squads({"dre"}) == [("s1", "MS2", 1)] and cards.ask_squads({"dre", "mo"}) == [("s1", "MS2", 2), ("s2", "Lab", 1)]
              and cards.ask_squads(set()) == [], cards.ask_squads({"dre"}))
    finally:
        squads_mod._my_squads = real
        client().session.clear()
        client().session.update(was_session)
    src = srcs.due_src("cards.py")
    check("squad ask: the flag carries the squad and no person; asked before, the ask opens on that squad",
          'entry["sq"], to = squad, ""' in src and 'was = ("sq:" + asked["sq"]) if (asked or {}).get("sq")' in src)


def test_longer_tips_v3113():
    """3.11.3: a tip may be a paragraph (400 characters, one run of words), where the server takes one; my
    tip, the tips on a card and an answer to an ask are panes inside Anki's window."""
    from due_crew import hooks as H, cards as K
    from due_crew.backend import shapes
    store = world({"sam": "Sammy", "dre": "Dre"}, {"sam": ["dre"], "dre": ["sam"]})
    labels = [(TODAY - datetime.timedelta(days=i)).isoformat() for i in range(7)]
    tomorrow = (TODAY + datetime.timedelta(days=1)).isoformat()
    sam, dre = new_client(store, "sam", "Sammy"), new_client(store, "dre", "Dre")
    check("longer tips: before the server says, a tip is a line", sam.tip_max() == 80)
    sam.fetch_board(labels, tomorrow=tomorrow)
    check("longer tips: the server says how long, and it's never past ours", sam.tip_max() == 400 == shapes.TIP_MAX)
    para = "Loops lose calcium.\n\n  Thiazides " + "x" * 360
    check("longer tips: my tip goes up whole, its line breaks as spaces; one past the ceiling is refused",
          sam.put_hook("g1", para) is True and store.tips[("g1", "sam")]["text"] == " ".join(para.split())
          and sam.put_hook("g1", "y" * 401) is None, store.tips.get(("g1", "sam")))
    sam.send_cheer("dre", "\U0001F4A1", "z" * 400 + "tail", guid="g2")
    check("longer tips: an answer to an ask is a tip too: a paragraph, cut at the ceiling",
          store.tips[("g2", "sam")]["text"] == "z" * 400, store.tips.get(("g2", "sam")))
    got = dre.fetch_board(labels, tomorrow=tomorrow)["cheers"]
    check("longer tips: it's read whole on the other side; a cheer's own note stays a line",
          [len(c["note"]) for c in got if c.get("guid")] == [400]
          and len(shapes.clean_note("n" * 200)) == 80)
    store.takes_tip_max = False
    sam.fetch_board(labels, tomorrow=tomorrow)
    sam.send_cheer("dre", "\U0001F4A1", "w" * 300, guid="g3")
    check("longer tips: to a server that doesn't say, a tip is sent as the line it takes",
          sam.tip_max() == 80 and store.tips[("g3", "sam")]["text"] == "w" * 80)
    store.takes_tip_max = True
    kept = H.put("gx", "a  b\n" + "c" * 500, "2026-12-06", share=False, most=400)
    check("longer tips: kept here as one run of words, at most what I'm given", kept == "a b " + "c" * 396 and H.get("gx") == kept, kept)
    H.put("gx", "", "2026-12-06")
    src = srcs.due_src("cards.py")
    panes = open(os.path.join(REPO, "due_crew", "ui", "panes.py")).read()
    check("longer tips: my tip is as long as this server takes, asked in a pane; the note on the card says when there's more",
          "most=client().tip_max()" in src and "panes.TipPane(mw" in src and "W('Read it all')" in src
          and "-webkit-line-clamp:6" in src and "class Box(QPlainTextEdit)" in panes)
    check("the tips on a card are a pane, not a system menu; the tip's window is gone",
          "panes.TipsPane(mw" in src and "QMenu" not in src and not os.path.exists(os.path.join(REPO, "due_crew", "ui", "hook_dialog.py")))
    check("an answer on the review screen is a pane too (a sheet needs the board)",
          'if mw.state == "review":' in open(os.path.join(REPO, "due_crew", "together.py")).read()
          and "heading=_t(\"Send a tip\")" in open(os.path.join(REPO, "due_crew", "together.py")).read())
    check("the review screen's This helped never thanks anyone from the card's page", "confirm(mw" not in src and K.on_message is not None)


def test_quiet_review_v3113():
    """3.11.3: Quiet review (the review screen with less on it) and Hold for a card's actions: each behind
    a switch that starts off, and neither answers a card or touches its template."""
    from due_crew import account, quiet, settings_model
    check("quiet: how far through the sitting: answered, of answered and left",
          quiet.progress(0, 50) == 0 and quiet.progress(10, 30) == 0.25 and quiet.progress(5, 0) == 1 and quiet.progress(0, 0) == 0
          and quiet.progress(-3, None) == 0)
    on, off = quiet.bar_js(True, ("#111", "#eee")), quiet.bar_js(False)
    check("quiet: the bottom bar's look goes on as one style sheet and one class, and comes off whole",
          "dc-quiet-css" in on and "classList.add('dc-quiet')" in on and "#111" in on and "#eee" in on
          and "remove()" in off and "classList.remove('dc-quiet')" in off)
    check("quiet: the answers are Anki's own buttons, restyled where they stand: an interval in brackets beside each, "
          "Edit and More there on a hover, each answer in its own colour and none marked out (Show Answer in mine, with its line); nothing of ours answers a card or sends a command",
          '.nobold::before { content: "("; }' in quiet.BAR_CSS and "text-transform" not in quiet.BAR_CSS
          and ".stat > button { opacity: 0" in quiet.BAR_CSS and 'button[data-ease="1"] { color: __E1__ !important; }' in quiet.BAR_CSS and 'button[data-ease="4"] { color: __E4__' in quiet.BAR_CSS
          and "defease" not in quiet.BAR_CSS and "button#ansbut { color: __ACC__ !important; font-weight: 700; border-bottom-color: __ACC__" in quiet.BAR_CSS
          and "#dc2626" in quiet.bar_js(True) and "dcQuietFit" not in quiet.bar_js(True) and "pycmd" not in open(os.path.join(REPO, "due_crew", "quiet.py")).read().split('"""', 2)[2])
    plain = quiet.card_js(0.5)
    check("quiet: the line on the card's page sends nothing and is taken off whole",
          "pycmd" not in quiet._CARD_JS and "dc-quiet-nums" in quiet.CARD_OFF and "dc-quiet-line" in quiet.CARD_OFF
          and "clearInterval" in quiet.CARD_OFF and quiet.card_js(None) == quiet.CARD_OFF and "0.5," in plain)
    cut = quiet.card_js(0.25, counts=(20, 0, 27), at=2)
    check("quiet: what's left is Anki's three counts, in the line (no pill, no choice); Anki not showing them, the line is plain",
          "[20, 0, 27], 2, [[" in cut and "null, null, [[" in quiet.card_js(0.25, counts=None) and "backdrop-filter" not in quiet._CARD_JS)
    timed = quiet.card_js(0.25, counts=(20, 0, 27), clock={"end": 1700000000000, "total": 900, "brk": False, "say": "{n} min left"})
    check("quiet: a Fifteen makes the line its clock (when it ends, how long it is, the minutes said), and no clock, none",
          '"end": 1700000000000' in timed and '"total": 900.0' in timed and '"say": "{n} min left"' in timed and plain.rstrip().endswith('null, 0, 14, "0 2px 10px rgba(0,0,0,.2)", 0);}'))
    check("quiet: the answers float over the middle of the card's foot only where a corner each side stays free for the Pips; "
          "the page leaves them room and a Pip's bubble stands above them",
          quiet.bar_width(839) is None and quiet.bar_width(840) == 440 and quiet.bar_width(1000) == 600 and quiet.bar_width(3000) == 600
          and "dc-quiet-foot" in quiet._CARD_JS and "background-color:var(--dc-quiet-ground" in quiet._CARD_JS
          and "__FIND__" not in quiet.card_js(0.5, pad=52) and "document.documentElement,document.getElementById('qa')" in quiet.GROUND_FIND
          and "pycmd" not in quiet.GROUND_FIND and "page.evalWithCallback(quiet.GROUND_FIND, ground)" in open(os.path.join(REPO, "due_crew", "quiet_flow.py")).read() and "dc-quiet-foot" in quiet.CARD_OFF
          and quiet.card_js(0.5, pad=52).rstrip().endswith('null, 52, 14, "0 2px 10px rgba(0,0,0,.2)", 0);}') and "(PAD + SHADE) + 'px'" in quiet._CARD_JS
          and "--dc-quiet-shadow" in quiet._CARD_JS and "--dc-quiet-corner', (CORNER || 0) + 'px'" in quiet.card_def()
          and quiet.card_js(0.5, pad=52, corner=320).rstrip().endswith(', 320);}')
          and "function seat()" in open(os.path.join(REPO, "due_crew", "cards.py")).read() and "var(--dc-quiet-shadow, 0 6px 18px rgba(0,0,0,.22))" in open(os.path.join(REPO, "due_crew", "cards.py")).read() and "--dc-quiet-lift" in quiet._CARD_JS
          and "dc-quiet-pad" in quiet.CARD_OFF and "--dc-quiet-lift" in quiet.CARD_OFF
          and "var(--dc-quiet-lift, 0px)" in open(os.path.join(REPO, "due_crew", "cards.py")).read())
    flow = open(os.path.join(REPO, "due_crew", "quiet_flow.py")).read()
    check("quiet: Anki's own counts are not on its bar, hover or no (they have their home); in a Fifteen they're said at the clock's end on a hover; "
          "and the line's left end is today's answers in this deck, not this sitting's",
          ".stattxt { display: none" in quiet.BAR_CSS and "dc-quiet-pill" not in quiet._CARD_JS and "line.onmouseenter = C ? function" in quiet._CARD_JS
          and "_Run.done = _done_today()" in flow and "day_cutoff" in flow and "_back(lay, top, last=False)" in flow and "_back(lay, bottom, last=True)" in flow
          and "setMask" not in flow and "for ms in (250, 900):" in flow and "quiet.found(said)" in flow
          and "QPropertyAnimation" not in flow and "maximumHeight" not in flow and "QTimer.singleShot(int(SLIDE_MS * BAR_AT), reveal)" in flow
          and "dc-quiet-out" in quiet.top_js(44) and quiet.top_js(44.126, 260).rstrip().endswith("(44.13,260,false);")
          and quiet.top_js(-5, 260, True).rstrip().endswith("(0.0,260,true);") and "dc-quiet-topcss" in quiet.CARD_OFF
          and "transform:translateY(var(--dc-quiet-top,0px))" in quiet._TOP_JS and "padding" not in quiet._TOP_JS
          and "position" not in quiet._TOP_JS
          and "_on_answers()" in flow and "if colour != _Run.ground" not in flow)
    say = lambda **k: json.dumps(k)  # noqa: E731
    check("quiet: the bar takes the card's ground only when it's a colour the page computed",
          quiet.found(say(c="rgb(255, 255, 255)", bg="", w=900, h=700)) == ("rgb(255, 255, 255)", None)
          and "rgb(255, 255, 255)" in quiet.ground_js("rgb(255, 255, 255)")
          and all(quiet.found(say(c=bad))[0] == "" for bad in ("red;} body{display:none", "url(x)", None, 5, "rgba(0, 0, 0, 0)", "rgb(1,2,3);x"))
          and quiet.found("not json") == ("", None) and quiet.found(None) == ("", None))
    pic = 'rgb(1, 2, 3) url("http://127.0.0.1:1/bg.jpg") no-repeat fixed 50% 50% / cover padding-box border-box'
    colour, picture = quiet.found(say(c="rgb(1, 2, 3)", bg=pic, w=1200, h=800))
    drawn = quiet.ground_js(colour, picture, (200, 740, 1.5))
    check("quiet: a picture that stays put behind the card runs through the bar (a box the page's size, set where the page "
          "stands behind it); one that scrolls, an odd one, or a bar under the card: the solid colour",
          picture == {"bg": pic, "w": 1200.0, "h": 800.0} and '"x": 200.0' in drawn and '"y": 740.0' in drawn and '"k": 1.5' in drawn
          and "dc-quiet-bg" in drawn and "backgroundAttachment='scroll'" in drawn
          and quiet.ground_js(colour, picture, None).rstrip().endswith("(null);") and quiet.ground_js(colour).rstrip().endswith("(null);")
          and quiet.found(say(c="rgb(1, 2, 3)", bg=pic.replace("fixed", "scroll"), w=1200, h=800))[1] is None
          and quiet.found(say(c="rgb(1, 2, 3)", bg=pic + ";} x{", w=1200, h=800))[1] is None
          and quiet.found(say(c="rgb(1, 2, 3)", bg=pic, w="x", h=800))[1] is None
          and "/fixed/.test(s.backgroundAttachment)" in quiet.GROUND_FIND and "dc-quiet-bg" in quiet.bar_js(False))
    keys = [s if isinstance(s, str) else s[0] for s in settings_model.SWITCHES]
    check("quiet: two switches of a person's own, each off till asked for; where the counts go shows once Quiet review is on",
          all(k in keys and k in account.ACCOUNT_KEYS for k in ("quiet",)) and "quiet_counts" not in account.ACCOUNT_KEYS
          and "hold_keys" not in keys and "hold_keys" not in account.ACCOUNT_KEYS
          and not any(os.path.exists(os.path.join(REPO, "due_crew", f)) for f in ("hold_keys.py", "hold_flow.py", os.path.join("ui", "hold_pane.py")))
          and "quiet_counts" not in settings_model.CHOICES and "quiet_rail" not in keys
          and "set:quiet:" in board.settings_html({"tab": "study", "signed_in": True}, {})
          and "set:quiet_counts:" not in board.settings_html({"tab": "study", "signed_in": True}, {"quiet": True})
          and "set:hold_keys:" not in board.settings_html({"tab": "study", "signed_in": True}, {}))
    off_html = board.settings_html({"tab": "study", "signed_in": True}, {})
    check("quiet: off by default: its switch and the held key's are drawn off",
          re.search(r'set:quiet:1', off_html) is not None, None)
    qflow = open(os.path.join(REPO, "due_crew", "quiet_flow.py")).read()
    check("quiet: Anki puts its own top bar away (its setting, asked for while quiet is on); what's changed is put back",
          "pm.hide_top_bar = lambda: True if active() else hide()" in qflow and "quiet.card_js(None)" in qflow
          and "quiet.bar_js(False)" in qflow)
    rooms_src = srcs.due_src("rooms.py")
    check("quiet: the Fifteen has one clock on the card, the line: its chip waits in the top bar; a Fifteen starting or ending redraws it",
          'if quiet_flow.active():\n        return "chip"' in rooms_src and "quiet.apply()" in rooms_src
          and not os.path.exists(os.path.join(REPO, "due_crew", "ui", "rail.py")))


def test_streak_marks_v3113():
    """3.11.3: a crewmate's streak mark is said on the day their streak is it, once: never the marks a
    streak well past them crosses again after being sent low for a moment."""
    from due_crew import social
    from due_crew.app import STREAK_MILESTONES as M
    check("streak marks: reached from below on the day it's the mark, a missed refresh or two allowed",
          social.streak_hits(99, 100, M) == [100] and social.streak_hits(6, 7, M) == [7] and social.streak_hits(97, 100, M) == [100]
          and social.streak_hits(0, 30, M) == [30])
    check("streak marks: a streak sent low and then right again is no mark at all, however many it passes",
          social.streak_hits(0, 151, M) == [] and social.streak_hits(1, 400, M) == [] and social.streak_hits(99, 101, M) == []
          and social.streak_hits(150, 151, M) == [] and social.streak_hits(151, 0, M) == [])
    check("streak marks: once a session each; nothing before I've seen them, and nothing from what isn't a number",
          social.streak_hits(0, 100, M, said={100}) == [] and social.streak_hits(None, 100, M) == []
          and social.streak_hits(99, None, M) == [] and social.streak_hits(True, 100, M) == [])
    src = srcs.glue_src()
    check("streak marks: the refresh asks it, and remembers what it said",
          "social.streak_hits(old, streak_val, STREAK_MILESTONES, said)" in src and "old < t <= streak_val" not in src)


def test_words_take_any_name_v3113():
    """3.11.3: a phrase is given by place, so it may name anything, {text} and {n} too: sending a tip from
    the board said t("On “{text}”.", text=...) and raised instead."""
    from due_crew import words
    check("words: a phrase with {text} in it is said, not a TypeError; a count's phrase may bring its own n",
          words.t("On “{text}”.", text="the loop of Henle") == "On “the loop of Henle”."
          and words.tn("{n} set", "{n} sets", 2, n="two") == "two sets" and words.tn("{n} set", "{n} sets", 1) == "1 set")
    import inspect
    check("words: t and tn take their phrases by place alone",
          [p.kind for p in inspect.signature(words.t).parameters.values()][0] == inspect.Parameter.POSITIONAL_ONLY
          and all(p.kind == inspect.Parameter.POSITIONAL_ONLY for p in list(inspect.signature(words.tn).parameters.values())[:3]))



def test_asks_land_v3113():
    """3.11.3: an ask for me is hard to miss: its asker's Pip brings it to the card I'm on, the top bar counts
    what's waiting, one I put off comes back once the next day, and a tip of mine that helped is said on
    the board and counted. None of it is a request, and the tally is mine alone."""
    from due_crew import cards, room_model, together
    from due_crew.app import _state
    from due_crew.board import crew
    day = lambda n: (datetime.date(2026, 12, 6) + datetime.timedelta(days=n)).isoformat()  # noqa: E731
    entries = [{"user_id": "sam", "name": "Sammy <b>", "you": False, "accent": "blue",
                "tricky": [{"guid": "g1", "mine": True, "q": "why?", "deck": "Renal", "at": day(-1)},
                           {"guid": "g2", "deck": "Cardio", "at": day(-1)},
                           {"guid": "g3", "mine": True, "deck": "Pharm", "at": day(0)}]},
               {"user_id": "dre", "name": "Dre", "you": True, "tricky": [{"guid": "g7", "mine": True, "at": day(-3)}]}]
    saved, w = dict(_state), together._wrap_data()
    kept = {k: w.get(k) for k in ("asked_seen", "asked_nudged", "thanked", "helped", "answered")}
    try:
        for k in kept:
            w.pop(k, None)
        _state["entries"], _state["labels"] = entries, [day(0)]
        new = together.asked_new()
        check("asks for me, not looked at: each with whose it is and its place in their week; never one for everyone, never mine",
              [(a["uid"], a["index"], a["guid"], a["q"]) for a in new] == [("sam", 0, "g1", "why?"), ("sam", 2, "g3", "")], new)
        view = cards.arrival_view(new[0], "Sammy", True)
        check("a Pip brings it: who asked and what, Answer on that person's ask, their Pip; with Pip off, the bubble alone",
              view["kind"] == "asked" and view["cmd"] == "knowsanswer:sam:0" and view["act"] == "Answer"
              and view["peek"] == {"uids": ["sam"], "head": "Sammy asked you: “why?”", "act": "Answer"}
              and cards.arrival_view(new[1], "Sammy", False)["peek"]["uids"] == []
              and cards.arrival_view(new[1], "Sammy", False)["text"] == "Sammy asked you about a card")
        check("Answer on one a Pip brought is the card page's to send (keyed), the top bar's dot is not",
              "knowsanswer" in room_model.CARD_PAGE_CMDS and "knowsasked" not in room_model.CARD_PAGE_CMDS)
        dot = cards.asked_dot_js(2, ("#111", "#eee"), "left", "2 asks waiting for you")
        check("the dot: how many, on my Pip's chip (or alone at the chip's end of the bar), a click opens them; none, it's taken off",
              dot.rstrip().endswith('(2, ["#111", "#eee"], "%s", "2 asks waiting for you", "left");' % room_model.CMD_KEY)
              and "dc-room-chip" in cards.ASKED_DOT and "dc-room-start" in cards.ASKED_DOT and "duecrew:knowsasked|" in cards.ASKED_DOT
              and "if (!N) { return; }" in cards.ASKED_DOT and cards.asked_dot_js(-3, ("#1", "#2")).rstrip().startswith("(function")
              and '(0, ["#1", "#2"]' in cards.asked_dot_js(-3, ("#1", "#2")))
        # a second look
        seen = {"sam": ["g1", "g3"]}
        look = together.second_look(entries, seen, {}, day(0))
        check("a second look: one I looked at on an earlier day and never answered, once, a line a person; today's, an ask "
              "for everyone and one not looked at yet, never",
              [(a["uid"], a["name"], a["deck"], a["days"], a["guid"]) for a in look] == [("sam", "Sammy", "Renal", 1, "g1")]
              and together.second_look(entries, {}, {}, day(0)) == []
              and together.second_look(entries, seen, {"sam": {"g1": day(0)}}, day(0)) == look
              and together.second_look(entries, seen, {"sam": {"g1": day(-1)}}, day(0)) == []
              and together.second_look(entries, seen, {"sam": {"g1": "x"}}, day(0)) == [], look)
        together.asked_seen("sam")
        again = together.asked_again()
        check("it comes back the day after, is remembered as having come back, and × is the end of it",
              [a["guid"] for a in again] == ["g1"] and w["asked_nudged"] == {"sam": {"g1": day(0)}}
              and [a["guid"] for a in together.asked_again()] == ["g1"]
              and (together.asked_again_off("sam") or together.asked_again() == []), (again, w.get("asked_nudged")))
        # thanks
        check("nothing helped yet: no tally", together.helped_tally() is None and together.thanked() == [])
        together.thanked_add([("sam", "Your tip on a Renal card helped Sammy."), ("zed", "Your tip on a card helped a crewmate.")])
        together.thanked_add([("sam", "Your tip on a Pharm card helped Sammy.")])
        together.answered_note()
        got = together.thanked()
        check("a tip of mine helped: a line each waits on the board with the Pip of who it helped, and the tally counts tips, "
              "people and this week's answers",
              [(t["uid"], t["name"]) for t in got] == [("sam", "Sammy <b>"), ("zed", ""), ("sam", "Sammy <b>")]
              and together.helped_tally() == {"n": 3, "who": 2, "week": 1}, (got, together.helped_tally()))
        together.thanked_off(1)
        check("seen, a line goes; the tally stays", [t["line"][-6:] for t in together.thanked()] == ["Sammy.", "Sammy."]
              and together.helped_tally()["n"] == 3 and (together.thanked_off(9) or len(together.thanked()) == 2))
        html = crew._helped_html({"n": 3, "who": 2, "week": 1})
        check("the tally is said where asks are answered; nothing to say, nothing drawn",
              "<b>3</b> tips of yours helped" in html and "2 people" in html and "1 ask answered this week" in html
              and crew._helped_html(None) == "" and crew._helped_html({"n": 0, "who": 0, "week": 0}) == ""
              and "people" not in crew._helped_html({"n": 1, "who": 1, "week": 0}))
    finally:
        _state.clear()
        _state.update(saved)
        for k, v in kept.items():
            if v is None:
                w.pop(k, None)
            else:
                w[k] = v
        from due_crew.wrap import _save_wrap
        _save_wrap()
    draw, table, csrc = srcs.due_src("board/draw.py"), srcs.due_src("glue/table.py"), srcs.due_src("cards.py")
    check("the board's lines: a second look and a thank-you, names and words escaped, each with its way off; their commands have handlers",
          '_pycmd("askedagainx:" + str(a.get("uid") or ""))' in draw and '_pycmd("thankx:" + str(i))' in draw
          and '_html.escape(str(t.get("line") or ""))' in draw and '"askedagainx": (1, None' in table and '"thankx": (1, lambda p: p[2].isdigit()' in table)
    check("a Pip brings an ask at the next question, once, never the card it's about, only a card I have; the dot is drawn with the "
          "chip, after a refresh and when an ask is looked at",
          "_arrive(card)" in csrc and "(a[\"uid\"], a[\"guid\"]) not in _Arrive.said]" in csrc and "a[\"guid\"] != here and a[\"uid\"] in names" in csrc
          and "SELECT 1 FROM notes WHERE guid = ? LIMIT 1" in csrc and "cards.asked_dot()" in srcs.due_src("rooms.py")
          and "_crew_cards.asked_dot()" in srcs.glue_src() and "cards.asked_dot()" in srcs.due_src("together.py")
          and "if not from_card_page:  # the top bar's dot" in csrc)


def test_share_picture_pip_colour_v3113():
    """3.11.3: Pip on a picture I share is my own colour, not the card's green."""
    from due_crew import sharecard as S
    measure = lambda s, px, weight: len(s) * px * 0.5  # noqa: E731
    days = {"2026-10-12": (80, 20 * 60000), "2026-10-13": (60, 15 * 60000), "2026-10-14": (60, 20 * 60000)}
    wk = S.week(days, "2026-10-14", False, {}, 4, 2, sev=True)
    pips = lambda ops: [o[5] for o in ops if o[0] == "sev"]  # noqa: E731
    mine = pips(S.draw("week", "story", dict(wk, pip="#1e5fb4"), {}, "light", measure)[2])
    check("a picture's Pip wears the colour it's given; none given, or one that isn't a colour, the card's green",
          mine == ["#1e5fb4"] and pips(S.draw("week", "story", wk, {}, "light", measure)[2]) == [S.LOOKS["light"]["g"]]
          and pips(S.draw("week", "story", dict(wk, pip="url(x)"), {}, "dark", measure)[2]) == [S.LOOKS["dark"]["g"]], mine)
    check("the window that paints it gives it my accent, in the card's look; the site's twin takes one the same way",
          'pip=accent_pair(cfg().get("accent"))[1 if look == "dark" else 0]' in open(os.path.join(REPO, "due_crew", "ui", "share_card_dialog.py")).read()
          and "sevImg(d.pip || pal.g" in open(os.path.join(REPO, "site", "public", "cards.js")).read()
          and "sevImg(pal.g" not in open(os.path.join(REPO, "site", "public", "cards.js")).read()
          and "sevImg(pip || pal.g)" in open(os.path.join(REPO, "site", "public", "cards.js")).read()
          and open(os.path.join(REPO, "site", "public", "cards.js")).read().count(", pal, d.pip);") == 2)


def test_quiet_sends_little_v3113():
    """3.11.3, the efficiency pass: what Quiet review and the ask's count put on a page is sent when it's
    new, not at every question and answer."""
    from due_crew import quiet
    args = quiet.card_args(0.25, counts=(20, 0, 27), at=2, pad=45)
    whole = quiet.card_js(0.25, counts=(20, 0, 27), at=2, pad=45)
    check("the card's drawing is a function its page keeps, and a draw is a line: the two together are what was sent every time",
          whole == quiet.card_def() + quiet.card_call(args) and quiet.card_def().startswith("window.dcQuietCard = (function (F, A, C,")
          and quiet.card_def().rstrip().endswith("});") and len(quiet.card_call(args)) < 400 < 5000 < len(quiet.card_def())
          and "window.dcQuietCard=null" in quiet.CARD_OFF, (len(quiet.card_call(args)), len(quiet.card_def())))
    check("the same draw again is the same text (so it isn't sent), and a number that moved isn't",
          args == quiet.card_args(0.25, counts=(20, 0, 27), at=2, pad=45) and args != quiet.card_args(0.26, counts=(20, 0, 26), at=2, pad=45))
    flow = open(os.path.join(REPO, "due_crew", "quiet_flow.py")).read()
    check("the glue sends the drawing once a page, a draw only when it changed, the bar's look once a page of its, its ground only "
          "when it's new, and asks the card's colour at a question (again, settled, only on a page's first card)",
          "if page != _Run.card_page:" in flow and "elif args != _Run.card_sent:" in flow and "if key != _Run.bar_key:" in flow
          and "if key != _Run.ground_sent:" in flow and "if card != _Run.ground_card or _Run.ground is None:" in flow
          and "web.loadFinished.connect(lambda _ok=True, w=which: _loaded(w))" in flow
          and "if page != _Run.ground_page or not _Run.ground:" in flow
          and "_Run.bar_key = _Run.card_page = _Run.card_sent = _Run.ground_sent = _Run.ground_page = None" in flow)
    csrc = srcs.due_src("cards.py")
    check("the top bar's count is drawn again only when it or its chip is new; an ask's arrival looks nothing up on a card with none",
          "if key == _Dot.key:" in csrc and "rooms.drawn_count(top)" in csrc and "def drawn_count(web):" in srcs.due_src("rooms.py")
          and csrc.index("return  # (nearly every card: nothing else is looked up)") < csrc.index("here = card.note().guid"))


def test_quiet_answers_v3114():
    """3.11.4: Quiet review's answers as I like them: in their colours, in one ink, or away till the
    pointer is at the window's foot."""
    from due_crew import account, quiet, settings_model
    check("three ways, colour the one a person starts with; anything else is colour",
          quiet.ANSWERS == ("colour", "plain", "hidden") == settings_model.CHOICES["quiet_answers"]
          and "quiet_answers" in account.ACCOUNT_KEYS and quiet.answers_mode("x") == quiet.answers_mode(None) == "colour"
          and quiet.answers_mode("hidden") == "hidden")
    plain, colour, hidden = (quiet.bar_js(True, answers=a) for a in ("plain", "colour", "hidden"))
    check("plain is one class on the bar (the answers in one ink, Show Answer still mine); hidden looks as colour does when it's out; "
          "off, the class goes",
          "classList.toggle('dc-quiet-plain',true)" in plain and "classList.toggle('dc-quiet-plain',false)" in colour
          and hidden == colour and "body.dc-quiet.dc-quiet-plain #middle button[data-ease] { color: var(--fg-subtle" in quiet.BAR_CSS
          and "classList.remove('dc-quiet-plain')" in quiet.bar_js(False))
    off = board.settings_html({"tab": "study", "signed_in": True}, {})
    on = board.settings_html({"tab": "study", "signed_in": True}, {"quiet": True, "quiet_answers": "hidden"})
    check("its row shows once Quiet review is on, with the one in use pressed",
          "set:quiet_answers:" not in off and all(f"set:quiet_answers:{a}" in on for a in quiet.ANSWERS)
          and re.search(r'class="on" aria-pressed="true"[^>]*set:quiet_answers:hidden', on) is not None)
    check("a little air: 12 px more above the card, a spacer of ours before the card's holder, taken off with the rest",
          quiet.AIR == 12 and "air.style.cssText = 'height:12px;pointer-events:none;'" in quiet.card_def()
          and "document.body.insertBefore(air, document.body.firstChild)" in quiet.card_def() and "'dc-quiet-air'" in quiet.CARD_OFF
          and "__AIR__" not in quiet.card_js(0.5))
    check("the pointer goes when it's still over the card (one timer, set again as it moves) and is back at a move; off, it's Anki's",
          quiet.STILL_MS == 3000 and "cursor: none !important" in quiet.card_def() and "}, 3000);" in quiet.card_def()
          and "addEventListener('mousemove', moved" in quiet.card_def() and "setInterval" not in quiet.card_def().split("dcQuietIdle")[1][:900]
          and "dc-quiet-idle" in quiet.CARD_OFF and "classList.remove('dc-quiet-still')" in quiet.CARD_OFF)
    rsrc = srcs.due_src("rooms.py")
    check("Quiet review's switch is on ▶ Fifteen?'s arrow too, saved as Settings saves it",
          'quiet = menu.addAction(_t("Quiet review"))' in rsrc and '_apply_settings({"quiet": bool(on)})' in rsrc
          and 'quiet.setChecked(bool(cfg().get("quiet", False)))' in rsrc)
    flow = open(os.path.join(REPO, "due_crew", "quiet_flow.py")).read()
    check("hidden: the bar floats in a window of any width and is away, the card runs to the foot, and a strip that draws nothing "
          "brings it out; put back, the bar is there again",
          'if host is not None and _answers() == "hidden":\n        return True' in flow and "return 0  # hidden answers cover nothing" in flow
          and "WA_NoSystemBackground" in flow and "def enterEvent(self, ev):\n                _peek(True)" in flow
          and "_QW.setVisible(bottom, True)  # (hidden answers: there again)" in flow
          and '"quiet" in changed or "quiet_answers" in changed' in srcs.glue_src())


def test_backdrop_v3114():
    """3.11.4 Backgrounds: off till picked; a scene has a day and a night picture; Follow the day is the hour's
    scene; only files Due Crew named are photos, eight at most; a moving scene's clock counts only while it
    played; a varied width is never the last one, never past the widest; the Look window's clicks are checked
    before they're taken."""
    from due_crew import backdrop, backdrop_flow
    assert backdrop.chosen({}) == ("", "plain", 0)
    assert backdrop.view({}, False, "card") is None
    assert backdrop.picked({"backdrop": "nowhere"}) == "" and backdrop.picked({"backdrop": "photo"}) == ""
    assert set(backdrop.ORDER) == set(backdrop.SCENES) and set(backdrop.PICKS) == set(backdrop.names()) and len(backdrop.ORDER) == 7
    # the day's four are Follow the day's alone: never picked one by one, and each of them moves
    assert backdrop.PICKS == ("aurora", "snow", "paper") and all(backdrop.moving(k) for k in backdrop.DAY)
    assert backdrop.picked({"backdrop": "sky"}) == "day" and not backdrop_flow.look_ok(["duecrew", "look", "bg", "night"])
    hours = {"dawn": 6, "sky": 12, "dusk": 18, "night": 23}
    for k in backdrop.ORDER:
        c = {"backdrop": "day" if k in backdrop.DAY else k}
        day, night = backdrop.view(c, False, "deck", hour=hours.get(k, 12)), backdrop.view(c, True, "deck", hour=hours.get(k, 12))
        assert day["bg"] != night["bg"], k
        assert bool(day["layers"]) == backdrop.moving(k), k
        for layer in day["layers"]:
            assert "dc-bg-" + layer["move"] in day["keys"], k
        assert "http" not in day["bg"].replace("http://www.w3.org/2000/svg", "").replace("http%3A//www.w3.org/2000/svg", ""), k  # nothing fetched
    assert backdrop.SCENES == backdrop._scenes()  # the same picture every time
    assert sum(len(backdrop.SCENES[k][1]) + len(backdrop.SCENES[k][2]) for k in backdrop.ORDER) < 120000
    # a bar's page is never given a height of the window's: Anki sizes its top bar by the page's height, and one
    # that follows the bar's own grows with it (a release candidate's top bar took half the window)
    assert "100vh" not in backdrop.JS and "height:100%" not in backdrop.JS
    # Follow the day
    assert [backdrop.scene_now(h) for h in (4, 5, 8, 9, 16, 17, 20, 21, 23)] == ["night", "dawn", "dawn", "sky", "sky", "dusk", "dusk", "night", "night"]
    assert backdrop.picked({"backdrop": "day"}) == "day" and backdrop.chosen({"backdrop": "day"}, 7)[0] == "dawn"
    # dim: hundredths, to its ceiling; the switch it was for a day
    assert backdrop.dim({"backdrop_dim": 30}) == 30 and backdrop.dim({"backdrop_dim": 999}) == backdrop.DIM_MAX and backdrop.dim({"backdrop_soft": True}) == 55
    assert backdrop.view({"backdrop": "snow", "backdrop_dim": 40}, False, "deck")["dim"] == 0.4
    # photos: names of ours only, never a path
    c = {"backdrop_photos": ["photo-17.jpg", "../x.jpg", "photo-1.svg", "photo-.png", "a/photo-1.png", "photo-1.jpg.tmp", "photo-2.png"], "backdrop_photo": "photo-2.png"}
    assert backdrop.photos(c) == ["photo-17.jpg", "photo-2.png"] and backdrop.photo_name(c) == "photo-2.png"
    assert backdrop.photos({"backdrop_photo": "photo-9.webp"}) == ["photo-9.webp"]
    assert len(backdrop.photos({"backdrop_photos": ["photo-%d.jpg" % i for i in range(20)]})) == backdrop.PHOTOS_MAX
    assert backdrop.photo_ok("/x/A.JPG", 10) and not backdrop.photo_ok("/x/a.gif", 10) and not backdrop.photo_ok("/x/a.png", backdrop.PHOTO_MAX + 1)
    assert "url('/p/a%27b.png')" in backdrop.ground("photo", False, "/p/a'b.png")
    # the clock: at rest it stands; playing, it runs to its end and no further
    assert backdrop.clock(500, None, None, 99.0) == 500
    assert backdrop.clock(500, 10.0, 20.0, 12.0) == 2500 and backdrop.clock(500, 10.0, 20.0, 50.0) == 10500
    # a session's look (3.11.5): drawn once from the kinds picked; a width never past the widest; lines from the left or as they are
    assert backdrop.vary({"backdrop_vary": True}) == ["width"] and backdrop.vary({"backdrop_vary": ["size", "nope", "place"]}) == ["place", "size"]
    assert backdrop.vary({}) == [] and backdrop.draw_look([], lambda xs: xs[0]) == {}
    assert max(backdrop.WIDTHS) == 100 and min(backdrop.WIDTHS) >= 70 and "right" not in backdrop.ALIGNS and max(backdrop.SIZES) <= 1.1
    L = backdrop.draw_look(backdrop.VARY, lambda xs: xs[-1])
    assert L == {"w": 1.0, "h": "right", "v": "middle", "a": "left", "z": 1.08}
    assert backdrop.view({"backdrop": "snow"}, False, "card", look=L)["look"] == L and backdrop.view({"backdrop": "snow"}, False, "deck", look=L)["look"] == {}
    assert "dcBackdrop.look(" in backdrop.session_js(L) and "--dc-bg-mt" in backdrop.JS and "--dc-bg-fs" in backdrop.JS
    # card text: nothing said when it's as the card has it
    assert backdrop.text_look({}) == (1.0, "") and backdrop.text_look({"card_text": "large", "card_font": "serif"})[0] == 1.15
    assert "zoom" not in backdrop.text_js(1, "") and "--dc-text-z:1.15" in backdrop.text_js(1.15, "") and "font-family" in backdrop.text_js(1, backdrop.FONTS["serif"])
    # the window's commands
    ok = lambda *p: backdrop_flow.look_ok(["duecrew", "look"] + list(p))  # noqa: E731
    for good in (("bg", "snow"), ("bg", "none"), ("bg", "day"), ("card", "plain"), ("dim", "80"), ("varyk", "place"), ("photo", "1"), ("use", "photo-3.png"),
                 ("drop", "photo-3.png"), ("text", "larger"), ("font", "round"), ("quiet", "1"), ("answers", "hidden"), ("theme", "dark"), ("accent", "rose")):
        assert ok(*good), good
    for bad in (("bg", "x"), ("bg", "photo"), ("card", "1"), ("dim", "81"), ("dim", "-1"), ("use", "../a.png"), ("drop", "x"), ("text", "huge"),
                ("font", "x"), ("varyk", "shape"), ("vary", "1"), ("quiet", "yes"), ("theme", "x"), ("accent", "x"), ("else", "1")):
        assert not ok(*bad), bad
    v = backdrop.look_view({"backdrop": "aurora", "backdrop_vary": ["width", "align"], "backdrop_photos": ["photo-1.png"]}, True, {"photo-1.png": "/p/photo-1.png"})
    assert v["at"] == "aurora" and [x[2] for x in v["vary"]["items"]] == [True, False, True, False] and len(v["tiles"]) == 3 and len(v["photos"]) == 1 and v["can_add"]
    assert "100%" in backdrop.look_js(v) and "__VIEW__" not in backdrop.look_js(v)


def test_looks_v3118():
    """3.11.8 Looks (looks/): five, in the Look window; a look is the backdrop's setting under another name, its
    colour remembered look by look; its page has its styles, its fonts and no picture of ours; a click there is
    checked; a cheer comes its own way and lands as ever; words from the server are escaped."""
    import due_crew as dc
    from aqt.deckbrowser import DeckBrowser
    from due_crew import backdrop, backdrop_flow, looks
    import re as _re
    assert set(looks.IDS) == set(looks.names()) == set(looks.COLOURS) == set(looks.FACES) == set(looks.FONTS)
    assert not set(looks.IDS) & (set(backdrop.ORDER) | {"day", "photo", "none", ""})
    fonts = os.path.join(REPO, "due_crew", "looks", "fonts")
    for look in looks.IDS:
        cfg = {"backdrop": look}
        assert backdrop.picked(cfg) == look and looks.at(cfg) == look
        first = looks.COLOURS[look][0][0]
        assert looks.hue(cfg, look) == first and looks.hue(dict(cfg, backdrop_hue={look: "nope"}), look) == first
        for col, _name, _dot in looks.COLOURS[look]:
            c = dict(cfg, backdrop_hue={look: col})
            assert looks.hue(c, look) == col
            for night in (False, True):
                for kind in ("deck", "over", "bar", "card"):
                    v = backdrop.view(c, night, kind, base="/_addons/x/looks/")
                    assert v["look"] == {} or v["outfit"] == look
                    assert v["outfit"] == look and v["layers"] == [] and v["dim"] == 0, (look, kind)
                    css = v["css"]
                    assert css.count("{") == css.count("}") and "/*" not in css and "==" not in css, (look, col, kind)
                    out = (css + v["bg"]).replace("http://www.w3.org/2000/svg", "").replace("http%3A//www.w3.org/2000/svg", "")
                    assert "http" not in out and "</" not in css.replace("%3C/", ""), (look, kind)  # nothing fetched; no way out of its style
                    for name in _re.findall(r"/_addons/x/looks/fonts/([\w-]+\.woff2)", css):
                        assert os.path.exists(os.path.join(fonts, name)) and _re.fullmatch(looks.FONT_FILES, "looks/fonts/" + name), name
                    # every colour a style names is one the look gives (or has a fallback), but the board's own: --dc-*, a Pip's, a note's paper (--ft)
                    have = set(_re.findall(r"--([\w-]+):", css))
                    miss = {n for n, end in _re.findall(r"var\(--([\w-]+)([,)])", css) if end == ")"} - have
                    assert not {m for m in miss if not m.startswith(("dc-", "sv-", "rs-", "ft"))}, (look, kind, miss)
        assert {"bg", "card", "head", "dot", "ink"} <= set(looks.tile(look, first, False))
    said = {f for look in looks.IDS for _fam, _w, f in looks.FONTS[look]}
    assert {f.rsplit("-", 1)[0] for f in os.listdir(fonts) if f.endswith(".woff2")} == said  # none missing, none left over
    # nothing Anki's oldest Chromium here can't read: no :has(), no color-mix() (a rule with either is dropped whole)
    for look in looks.IDS:
        for kind in ("deck", "bar", "card"):
            css = looks.css(look, looks.COLOURS[look][0][0], False, kind)
            assert ":has(" not in css and "color-mix(" not in css
    assert looks.css("diner", "mint", False, "deck", accent=("#123456", "#abcdef")).count("--ac:#123456;") == 1  # my accent stays mine
    # the window
    ok = lambda *p: backdrop_flow.look_ok(["duecrew", "look"] + list(p))  # noqa: E731
    app_ = backdrop_flow.app
    before, was, drawn = app_.cfg(), (app_.cfg, app_.save_cfg, backdrop_flow.apply), []
    backdrop_flow.apply = lambda: drawn.append(looks.at(app_.cfg()))  # the pages: tools/click_test.py's
    kept = [before]
    app_.cfg, app_.save_cfg = lambda: json.loads(json.dumps(kept[0])), lambda c, **_k: kept.__setitem__(0, c)
    try:
        for look in looks.IDS:
            assert ok("bg", look), look
        app_.save_cfg(dict(before, backdrop="subway"))
        dc._on_js(False, as_board("duecrew:look:hue:green"), DeckBrowser())
        assert ok("hue", "green") and not ok("hue", "x") and not ok("hue", "")
        assert looks.hue(app_.cfg(), "subway") == "green"
        dc._on_js(False, as_board("duecrew:look:bg:diner"), DeckBrowser())
        dc._on_js(False, as_board("duecrew:look:hue:mint"), DeckBrowser())
        assert app_.cfg().get("backdrop_hue") == {"subway": "green", "diner": "mint"}  # each keeps its own
        v = backdrop.look_view(app_.cfg(), False, {})
        assert len(v["looks"]["items"]) == 5
        dc._on_js(False, as_board("duecrew:look:bg:none"), DeckBrowser())
        assert looks.at(app_.cfg()) == ""
    finally:
        app_.cfg, app_.save_cfg, backdrop_flow.apply = was
    assert drawn == ["subway", "diner", "diner", ""]
    # a cheer
    assert looks.arrive_js("", "Dre", None, "LAND()") == "LAND()"
    for look in looks.IDS:
        js = looks.arrive_js(look, '<img src=x>"', {"a": ['"><b>'], "svg": ""}, "LAND()")
        assert "LAND()" in js and "<img" not in js.replace("Open <img", "") and '"><b>' not in js and "prefers-reduced-motion" in js, look
    check("looks: five, whole in every colour, light and dark; picked, coloured and turned off as the window sends it; a cheer's names escaped", True)


def test_deck_detail_v3115():
    """3.11.5 (deck_detail.py): the deck list's Detail pill and, on, each deck's bars with its numbers; a deck
    with the decks under it; nothing read while it's off; the pill sent as the page sends it."""
    import due_crew as dc
    from aqt.deckbrowser import DeckBrowser
    from due_crew import deck_detail as DD
    names = {1: "T", 2: "T::Kid", 3: "Plain", 4: "Tx", 5: "T::Kid::Deep"}
    # did, mature, young, unseen, suspended, buried, cards, notes
    cards = [(1, 10, 5, 5, 0, 1, 20, 12), (2, 4, 0, 6, 30, 0, 40, 40), (5, 1, 1, 0, 0, 0, 2, 2), (3, 0, 0, 9, 0, 0, 9, 9), (99, 1, 1, 1, 1, 1, 4, 4)]
    got = DD.roll_up(cards, [(2, 3), (3, 1)], [(1, 7, 2), (5, 4, 1)], names)
    check("detail: a deck with the decks under it, a name that only starts the same apart, a deck it has no name for left out",
          got[1] == [11, 3, 1, 15, 6, 11, 30, 62, 54, 3] and got[2] == [4, 1, 0, 5, 1, 6, 30, 42, 42, 3]
          and got[5] == [4, 1, 0, 1, 1, 0, 0, 2, 2, 0] and got[3] == [0, 0, 0, 0, 0, 9, 0, 9, 9, 1] and got[4] == [0] * 10 and 99 not in got, got)
    cellh = DD.cell(got[2], 2)
    check("detail: the deck's bar is true to the whole deck: suspended its real share (30 of 42), nothing held back",
          'class="s" style="width:71.43%"' in cellh and 'class="m" style="width:11.90%"' in cellh and "all = d[4] + d[5] + d[6] + d[7]" in DD.JS
          and "<em>" in DD.JS)
    def row(did, new, learn, due):
        span = lambda n, k: f'<span class="{k if n else "zero-count"}">{n}</span>'  # noqa: E731
        return (f"<tr class='deck' id='{did}' onclick='if(event.shiftKey) return pycmd(\"select:{did}\")'><td class=decktd colspan=5>x</td>"
                f"<td align=end>{span(new, 'new-count')}</td><td align=end>{span(learn, 'learn-count')}</td>"
                f"<td align=end>{span(due, 'review-count')}</td><td align=center class=opts>o</td></tr>")
    head = "\n<tr><th colspan=5 align=start>Deck</th>\n<th class=count>New</th>\n<th class=count>Learn</th>\n<th class=count>Due</th>\n<th class=optscol></th></tr>"
    tree = head + row(1, 3, 1, 5) + row(2, 0, 0, 2) + row(77, 1, 0, 0)
    words = {"detail": "Detail <b>", "today": "Today", "deck": "Deck"}
    off = DD.rewrite(tree, False, {}, words)
    check("detail, off: the pill in the heading (escaped), not pressed; every row as Anki wrote it",
          'id="dc-dd-pill"' in off and 'aria-pressed="false"' in off and 'title="Detail &lt;b&gt;"' in off and "<i></i><i></i><i></i></button>" in off
          and ">Detail" not in off and "dc-dd-h" not in off
          and off.index("Due</th>") < off.index('id="dc-dd-pill"')
          and row(1, 3, 1, 5) in off and "td class=\"dc-dd\"" not in off)
    on = DD.rewrite(tree, True, got, words)
    check("detail: its heading says Today over the bars and no second Deck; today's lines have their percents too (done and to do of the day, again of done)",
          "<span>Today</span><span></span>" in on and "kv(W.done, d[0], '', 0, d[0] + d[1])" in DD.JS and "kv(W.again, d[2], '', 1, d[0])" in DD.JS)
    check("detail, on: the pill pressed, a heading for the bars, and each deck's numbers on its bars: done, left (Anki's own counts), the rest",
          'aria-pressed="true"' in on and on.count('class="dc-dd-h"') == 1 and 'data-d="11,9,3,1,15,6,11,30,62,54,3"' in on
          and 'data-d="4,2,1,0,5,1,6,30,42,42,3"' in on and on.count("dcDD.open(this)") == 2, on[:600])
    check("detail, on: a deck it wasn't told about has an empty cell, so the columns line up; today's bar is done of done and left",
          "<td class=\"dc-dd\"></td><td align=center class=opts>" in on and 'style="width:55.00%"' in on)
    check("detail: a page that isn't shaped as expected is left alone", DD.rewrite("<table>x</table>", True, got, words) == "<table>x</table>"
          and DD.rewrite(None, True, got, words) is None)
    check("detail: its script carries the panel's words, escaped; its styles the accent by theme",
          "Not &lt;seen&gt;" in DD.js({"unseen": "Not <seen>"}) and "--dc-dd-a: #123456" in DD.css("#123456", "#abcdef", lambda sel, lt, dk: f"{sel} {{ {lt} }}"))
    check("detail: this computer's, never the account's", "deck_detail" not in __import__("due_crew.account", fromlist=["x"]).ACCOUNT_KEYS)
    # the glue: nothing read while it's off; on, three reads, and none again till the collection changes
    asked, stamp = [], [1]
    col = types.SimpleNamespace(
        decks=types.SimpleNamespace(all_names_and_ids=lambda: [types.SimpleNamespace(id=k, name=v) for k, v in names.items()]),
        db=types.SimpleNamespace(all=lambda q, *a: asked.append(q) or (cards if q == DD.CARDS else []),
                                 scalar=lambda q, *a: stamp[0]),
        sched=types.SimpleNamespace(today=100, day_cutoff=1_800_000_000))
    from due_crew.glue import render as R
    saved = (R.cfg, R.mw.col, dict(R._DD))
    box = {"cfg": {}}
    try:
        R.cfg = lambda: box["cfg"]
        R.mw.col = col
        R._DD.clear()
        content = types.SimpleNamespace(tree=tree, stats="")
        R._deck_detail(content)
        check("glue, off: the pill, its styles and script on the page, nothing read",
              'id="dc-dd-pill"' in content.tree and asked == [] and "dcDD" in content.stats and "<style>" in content.stats
              and "classList.toggle('dc-dd-on', false)" in content.stats)
        box["cfg"] = {"deck_detail": True}
        content = types.SimpleNamespace(tree=tree, stats="")
        R._deck_detail(content)
        check("glue, on: three reads, the bars drawn", asked == [DD.CARDS, DD.MARKED, DD.TODAY] and "data-d=" in content.tree
              and "classList.toggle('dc-dd-on', true)" in content.stats)
        R._deck_detail(types.SimpleNamespace(tree=tree, stats=""))
        check("glue, on, nothing changed: not read again", len(asked) == 3)
        # the collection changed: the page never waits for the read (the numbers as last read, the read a turn after)
        import aqt.qt as Q
        timers, was_shot, was_tree, drew = [], Q.QTimer.singleShot, R._dd_tree, []
        Q.QTimer.singleShot = staticmethod(lambda ms, fn: timers.append(fn))
        R._dd_tree = lambda on, fresh: drew.append((on, fresh))
        try:
            stamp[0] = 2
            content = types.SimpleNamespace(tree=tree, stats="")
            R._deck_detail(content)
            R._deck_detail(types.SimpleNamespace(tree=tree, stats=""))
            check("glue, on, the collection changed: drawn from the last numbers, nothing read, one read waiting",
                  len(asked) == 3 and "data-d=" in content.tree and len(timers) == 1)
            timers.pop()()
            check("glue, on, a turn later: read, and the same numbers draw nothing again", len(asked) == 6 and drew == []
                  and R._DD.get("key", (0,))[0] == 2)
            R._deck_detail(types.SimpleNamespace(tree=tree, stats=""))
            check("glue, on, read for this collection: no more reads, none waiting", len(asked) == 6 and timers == [])
        finally:
            Q.QTimer.singleShot, R._dd_tree = was_shot, was_tree
        col.db.all = lambda q, *a: 1 / 0
        stamp[0] = 3
        R._DD.clear()  # nothing kept (a session's first draw): the read is the draw's own
        content = types.SimpleNamespace(tree=tree, stats="")
        R._deck_detail(content)
        check("glue, on, and a read fails: Anki's list as it was", content.tree == tree)
    finally:
        R.cfg, R.mw.col = saved[0], saved[1]
        R._DD.clear()
        R._DD.update(saved[2])
    # 3.11.5, the easier things: Look's three parts fold and say what's on, its button's dot till it's opened,
    # Deck counts' switch there, and a plan on its dates has the way to my pace on its card
    from due_crew import backdrop as BD, backdrop_flow as BF
    lv = BD.look_view({"heat_map": True, "quiet": True}, False)
    check("look: each part says what's on while shut; words on the picture unless a sheet was picked",
          lv["card"]["sum"] == "Words on the picture · Quiet review" and "Heat map" in lv["board"]["sum"] and lv["bg"]["sum"] == "None"
          and BD.look_view({"backdrop_card": "sheet"}, False)["card"]["at"] == "sheet" and "sect('board'" in BD.LOOK_JS and "dcLookOpen" in BD.LOOK_JS)
    check("look: a dot on its button while there's something new, none after", "dc-look-new" in BD.button_html(fresh=True)
          and "dc-look-new" not in BD.button_html() and BD.LOOK_NEW >= 1)
    check("look: Deck counts' switch is taken, and nothing else by its name", BF.look_ok(["duecrew", "look", "counts", "0"])
          and not BF.look_ok(["duecrew", "look", "counts", "x"]))
    dated = board._pace_ctl({}, "p1")
    mine = board._pace_ctl({"own": {"mode": "next", "by": "set"}}, "p1")
    check("plans: how it runs, one control: on its dates the way to my pace; at my pace By date | By set left of it",
          'class="pmo"' in dated and "planown:p1:ready" in dated and "planby" not in dated
          and mine.index("planby:p1:date") < mine.index("planown:p1:|") < mine.index("planown:p1:next"))
    # the pill, sent as the page sends it
    from due_crew.glue import commands as C
    saved = (C.save_cfg, C._rerender, dc.cfg)
    kept, drew = {}, []
    try:
        C.save_cfg = lambda c: kept.update(c)
        C._rerender = lambda: drew.append(1)
        dc._on_js(False, as_board("duecrew:deckdetail:1"), DeckBrowser())
        check("the pill: on is kept; with no list to draw again in place, the page is drawn again", kept.get("deck_detail") is True and drew == [1], str((kept.get("deck_detail"), drew)))
        dc._on_js(False, as_board("duecrew:deckdetail:0"), DeckBrowser())
        check("the pill: off is kept", kept.get("deck_detail") is False)
        n = len(drew)
        dc._on_js(False, as_board("duecrew:deckdetail:junk"), DeckBrowser())
        check("the pill: anything else is not taken", len(drew) == n and kept.get("deck_detail") is False)
    finally:
        C.save_cfg, C._rerender = saved[0], saved[1]


def test_heat_map_v3115():
    """3.11.5 (heat.py): my year of squares (this year, or the last 365 days and four weeks ahead), a year
    back; the four numbers; the crew's strips, a hundred days, only who shares; a day's search; the panel; the
    crew's days on the day's first board only while the panel is on, as shades; its clicks sent as the page does."""
    import due_crew as dc
    from aqt.deckbrowser import DeckBrowser
    from due_crew import heat as H, heat_flow as HF
    D = datetime.date
    today = D(2026, 12, 9)
    iso = lambda d: d.isoformat()  # noqa: E731
    counts = {iso(today - datetime.timedelta(days=i)): 20 for i in range(5)}                  # five days up to today
    counts.update({iso(D(2026, 3, 1) + datetime.timedelta(days=i)): 100 for i in range(12)})  # twelve in March
    counts[iso(D(2025, 6, 1))] = 7                                                            # a day last year
    v = H.view(iso(today), counts, {1: 30, 2: 200, 500: 9}, None)
    days = [c for c in v["cells"] if isinstance(c, dict)]
    check("heat: nine months, every day of them once, a block a month with a gap between, weeks from Monday, today marked, the days ahead as what's due",
          len(days) == 273 and days[0]["day"] == "2026-08-01" and days[-1]["day"] == "2027-04-30" and len(v["cells"]) % 7 == 0
          and len(v["blocks"]) == 9 and v["cells"].count("gap") == 8 * 7
          and len(v["cells"]) == 7 * (v["weeks"] + 8) and [c["k"] for c in days if c["day"] == iso(today)] == ["today"]
          and [(c["k"], c["n"], c["l"]) for c in days if c["day"] == "2026-12-11"] == [("due", 200, 3)], str((len(days), v["weeks"])))
    check("heat: a day is in its weekday's row", all(v["cells"].index(c) % 7 == datetime.date.fromisoformat(c["day"]).weekday() for c in days[:40]))
    check("heat: the four numbers: on the days I studied, how much; how many of the days shown so far; the longest run and this one",
          v["avg"] == 20 and v["pct"] == round(100 * 5 / 131) and v["best"] == 12 and v["streak"] == 5, str((v["avg"], v["pct"])))
    check("heat: back as far as my first month, no further; none newer with nothing due past this view; there's no year view (asked for, it is this one)",
          v["older"] and not v["newer"] and v["mode"] == "now" and H.view(iso(today), counts, {}, "year")["mode"] == "now"
          and len(H.view(iso(today), counts, {}, "year")["blocks"]) == 9)
    ahead = H.view(iso(today), counts, {200: 3}, None)
    check("heat: something due past the view: a step ahead is there, and no further",
          ahead["newer"] and H.view(iso(today), counts, {200: 3}, None, back=-1)["blocks"][0]["month"] == 5
          and H.view(iso(today), counts, {200: 3}, None, back=-5)["blocks"][0]["month"] == 5 and not H.view(iso(today), counts, {200: 3}, None, back=-1)["newer"])
    w = H.view(iso(today), counts, {1: 30}, "now")
    wd = [c for c in w["cells"] if isinstance(c, dict)]
    check("heat, around today: four months behind, this one, four ahead, whole; what's ahead is what's due",
          [(b["year"], b["month"]) for b in w["blocks"]] == [(2026, 8), (2026, 9), (2026, 10), (2026, 11), (2026, 12), (2027, 1), (2027, 2), (2027, 3), (2027, 4)]
          and wd[0]["day"] == "2026-08-01" and wd[-1]["day"] == "2027-04-30" and wd[-1]["k"] == "due" and w["mode"] == "now"
          and H.view(iso(today), counts, {}, "365")["mode"] == "now", str(w["blocks"]))
    check("heat, around today: a step back is the nine months before, as far as my first month",
          [(b["year"], b["month"]) for b in H.view(iso(today), counts, {}, "now", back=1)["blocks"]][0] == (2025, 11)
          and [(b["year"], b["month"]) for b in H.view(iso(today), counts, {}, "now", back=99)["blocks"]][0] <= (2025, 6)
          and (2025, 6) in [(b["year"], b["month"]) for b in H.view(iso(today), counts, {}, "now", back=99)["blocks"]])
    check("heat: today not started doesn't break the run", H.runs({today - datetime.timedelta(days=1), today - datetime.timedelta(days=2)}, today) == (2, 2)
          and H.runs(set(), today) == (0, 0))
    crew = H.clean_crew({"dre": {iso(today): 3, "junk": 2, iso(today - datetime.timedelta(days=1)): 9}, "kai": "x", 5: {}, "ana": {}})
    check("heat: the crew's days kept only as they should be", crew == {"dre": {iso(today): 3}, "ana": {}})
    v = H.view(iso(today), counts, {}, "now", crew, [("dre", "Dre <b>"), ("zed", "Zed"), ("ana", "Ana")], opened=True)
    check("heat: a strip each for me and who shares theirs, a hundred days, in the board's order; who doesn't share isn't there",
          [r["name"] for r in v["rows"]] == ["", "Dre <b>", "Ana"] and v["rows"][0]["you"] and all(len(r["cells"]) == 100 for r in v["rows"])
          and v["rows"][0]["cells"][-1] == 2 and v["rows"][1]["cells"][-1] == 3 and v["crew"] == 2 and v["open"])
    days_dre = {iso(today - datetime.timedelta(days=i)): 2 for i in range(3)}
    days_dre.update({iso(D(2026, 3, 1) + datetime.timedelta(days=i)): 1 for i in range(9)})
    vd = H.view(iso(today), counts, {}, "now", {"dre": days_dre, "ana": {iso(today): 1}}, [("dre", "Dre"), ("ana", "Ana")],
                today_with=["Dre", "Ana <i>"], times={iso(today): 1900}, by="time")
    check("heat: company: who studied today (the board's), and my run of days shared with one crewmate, now and at its best",
          vd["with"] == ["Dre", "Ana <i>"] and vd["me_today"] and vd["duet"] == {"cur": ("Dre", 3), "best": ("Dre", 9)}, str(vd["duet"]))
    hd = board.heat_panel(vd, {})
    check("heat, the strips: a crewmate's name opens their card (their uid, cleaned), mine doesn't; the days and words for a day's label ride once",
          'data-u="dre"' in hd and hd.count("data-u=") == 2 and 'class="who me"' in hd and 'class="rbd"' in hd and '"both": "you both studied"' in hd
          and "send('profile:' + u)" in hd and len(vd["row_days"]) == 100 and vd["row_days"][-1] == iso(today)
          and 'data-u="abc"' in board.heat_panel(dict(vd, rows=[vd["rows"][0], dict(vd["rows"][1], uid='a"b<c')]), {}))
    check("heat, the keys: the map is one stop; arrows, Enter and Page Up and Down are its own; the day in focus is said",
          "ArrowLeft: -7" in hd and "'PageUp'" in hd and "hm.addEventListener('focusin'" in hd and "aria-label" in hd and "home.tabIndex = 0" in hd)
    check("heat, the panel: those two said, names escaped; shaded by time, a day says how long and the average is a time",
          "2 studied with you today: Dre, Ana &lt;i&gt;" in hd and "3 days in a row with Dre" in hd and "best 9 days with Dre" in hd
          and [c["l"] for c in vd["cells"] if isinstance(c, dict) and c["day"] == iso(today)] == [3] and "31m" in hd and vd["by"] == "time", hd[-900:-500])
    dk = H.view(iso(today), counts, {}, None, {"dre": days_dre}, [("dre", "Dre")], back=1, deck="Big::Cardio <b>", today_with=["Dre"])
    hk = board.heat_panel(dk, {}, keyed=False)
    check("heat, a deck's own map: its name (escaped), now only, no way back, no crew, and its clicks go bare (a deck's description runs there)",
          dk["back"] == 0 and not dk["arrows"] and dk["crew"] == 0 and dk["with"] == [] and "Cardio &lt;b&gt;" in hk and 'class="ar"' not in hk
          and "dcBK" not in hk and "pycmd('duecrew:' + c)" in hk and "dcBK" in board.heat_panel(dk, {}))
    check("heat, the panel: the seven weekdays down the side", 'class="wd"' in hk and hk.count("<span>M</span>") == 1 and hk.count("<span>S</span>") == 2)
    check("heat: no crew, nothing to pull down", H.view(iso(today), counts, {}, "now", {}, [("zed", "Zed")], opened=True)["open"] is False)
    check("heat: a day's cards: answered that day, or due on it; further back than Anki's search goes, by the log",
          H.search(iso(today), iso(today)) == "prop:rated=0" and H.search(iso(today), "2026-12-01") == "prop:rated=-8"
          and H.search(iso(today), "2026-12-12") == "prop:due=3" and H.search(iso(today), "2025-06-01") == "" and H.search(iso(today), "junk") is None)
    check("heat: a square's shade deepens with the amount all the way up: none, seen from the first, full at the most shown, never past it",
          [H.shade(n, 900) for n in (0, 1, 900, 9000)] == [0, 21, 100, 100] and H.shade(300, 900) == 61
          and H.shade(300, 900) < H.shade(450, 900) < H.shade(600, 900) < H.shade(900, 900))
    check("heat: the most shown is my highest day, but for one freak day; never under its floor",
          H.top_of([100, 90, 5], 20) == 100 and H.top_of([5000, 300, 200], 20) == 600 and H.top_of([3], 20) == 20 and H.top_of([], 20) == 20)
    big = dict(counts)
    big.update({"2026-12-01": 400, "2026-12-02": 800, "2026-12-03": 1200})
    bv = {c["day"]: c["p"] for c in H.view(iso(today), big, {1: 10, 2: 40}, "now")["cells"] if isinstance(c, dict)}
    check("heat: three heavy days that four steps called the same are three shades; the days ahead are shaded against their own most",
          bv["2026-12-01"] < bv["2026-12-02"] < bv["2026-12-03"] == 100 and bv["2026-12-11"] == 100 and 20 < bv["2026-12-10"] < 100
          and 'style="--p: ' in hd and 'class="ramp"' in hd, str([bv[k] for k in ("2026-12-01", "2026-12-02", "2026-12-03", "2026-12-10")]))
    check("heat: the shades are the profile card's and the server's", H.LEVELS == board.HEAT_LEVELS and [H.level(n) for n in (0, 1, 10, 50, 150)] == [0, 1, 2, 3, 4])
    # the panel
    html = board.heat_panel(v, {})
    check("heat, the panel: its squares by day, a friend's name escaped, the four numbers, the legend, no title",
          'id="dc-heat"' in html and html.count("data-d=") == 273 and "Dre &lt;b&gt;" in html and "Dre <b>" not in html
          and "Daily average" in html and "Longest streak" in html and ">less " in html and "Heat map" not in html)
    check("heat, the panel: a year back and on beside the dates, the crew to pull down, no choice of view on it; its commands",
          "hmmode" not in html and "365 days" not in html and "hmback:" in html and "hmcrew:" in html and "hmday:" in html and 'class="cw"' in html
          and 'data-b="newer"' in html and "disabled" in html and "grid-template-columns: repeat(" in html and " 0.45fr " in html
          and "Dec &rsquo;26" in html and 'class="pop"' in html)
    check("heat, the panel: none without a view; no Crew button without a crew",
          board.heat_panel(None, {}) == "" and 'class="cw"' not in board.heat_panel(H.view(iso(today), counts, {}, "now"), {}))
    # the server's part: the day's first board, only when asked, a shade a day
    store = world({"sam": "Sam", "dre": "Dre", "kai": "Kai"}, {"sam": ["dre", "kai"], "dre": ["sam"]})
    store.heat["dre"] = {"counts": {"2026-09-01": 60, "2026-08-31": 0, "2026-08-30": 3}}
    store.heat["kai"] = {"counts": {"2026-09-01": 5}}  # added, not back: not mine to see
    cl = new_client(store, "sam")
    labels = [TODAY.isoformat()]
    cl.fetch_board(labels, with_decks=True)
    check("heat: a board that doesn't ask brings no one's days", "crew_heat" not in cl.session)
    cl.fetch_board(labels, with_decks=False, heat=True)
    check("heat: nor any but the day's first", "crew_heat" not in cl.session)
    n = len(store.log)
    cl.fetch_board(labels, with_decks=True, heat=True)
    check("heat: the day's first, asked: a mutual friend's days as shades (never a count), in the same one request",
          cl.session.get("crew_heat") == {"dre": {"2026-09-01": 3, "2026-08-30": 1}} and len(store.log) == n + 1
          and store.last_query.get("heat") == "1" and cl.session.get("crew_heat_day") == "2026-09-01", str(cl.session.get("crew_heat")))
    # the next days: what's kept is added to, only the days since asked for
    store.heat["dre"] = {"counts": {"2026-09-03": 200, "2026-09-01": 60, "2026-08-31": 0, "2026-08-30": 0, "2026-03-01": 5}}
    store.befriend("ana", "sam") if "ana" in store.users else (store.add_user("ana", "Ana"), store.befriend("ana", "sam"))
    store.befriend("sam", "ana")
    store.heat["ana"] = {"counts": {"2026-09-03": 12, "2026-07-01": 12}}
    cl.fetch_board(["2026-09-03"], with_decks=True, heat=True)
    check("heat, a later day: asked from three days before the last pull; a friend's new days join what's kept, a day of theirs that "
          "moved within those days is as it is now, and what's older than is kept goes",
          store.last_query.get("heat") == "2026-08-29" and cl.session["crew_heat"]["dre"] == {"2026-09-03": 4, "2026-09-01": 3}, str(cl.session["crew_heat"]))
    check("heat: someone new to me comes with their last days, and the whole of theirs is asked for next time",
          cl.session["crew_heat"]["ana"] == {"2026-09-03": 2} and cl.session["crew_heat_whole"] is True)
    cl.fetch_board(["2026-09-04"], with_decks=True, heat=True)
    check("heat: the whole again, once: theirs too now; then the days since again",
          store.last_query.get("heat") == "1" and cl.session["crew_heat"]["ana"] == {"2026-09-03": 2, "2026-07-01": 2}
          and "2026-03-01" not in cl.session["crew_heat"]["dre"] and cl.session["crew_heat_whole"] is False)
    del store.heat["dre"]
    cl.fetch_board(["2026-09-05"], with_decks=True, heat=True)
    check("heat: someone who stopped sharing is gone from what's kept", store.last_query.get("heat") == "2026-09-01" and set(cl.session["crew_heat"]) == {"ana"})
    # the clicks, sent as the page sends them
    got = []
    saved = (HF.on_message,)
    try:
        HF.on_message = lambda cmd, parts: got.append((cmd, parts[2]))
        for cmd in ("hmday:2026-12-01", "hmcrew:1", "hmback:older"):
            dc._on_js(False, as_board("duecrew:" + cmd), DeckBrowser())
    finally:
        HF.on_message = saved[0]
    check("heat: a day, the crew and a year back reach its handler",
          got == [("hmday", "2026-12-01"), ("hmcrew", "1"), ("hmback", "older")], str(got))
    check("heat: only what it knows passes", not HF.ok("hmmode", ["duecrew", "hmmode", "year"])
          and not HF.ok("hmback", ["duecrew", "hmback", "3"]) and HF.ok("hmday", ["duecrew", "hmday", "2026-12-01"]))
    check("heat: this computer's, never the account's; off to start",
          not ({"heat_map", "heat_mode", "heat_crew", "deck_pill"} & set(__import__("due_crew.account", fromlist=["x"]).ACCOUNT_KEYS)) and not HF.on({}))


def test_heat_map_reads_little_v3115():
    """3.11.5, after a launch held the window: the heat map's days are kept and found again (they were written
    and never read back, so every launch read the whole log), a draw reads two days and counts a month, a log
    never read comes a month at a time, and a sync's older reviews are read as that month, not the log."""
    from due_crew import heat_flow as HF, app
    from due_crew.stats import StatsQueries
    days = [TODAY - datetime.timedelta(days=i) for i in (0, 1, 3, 9, 40, 41, 95, 200, 400)]
    col = make_user_col(days)
    q = StatsQueries(col)
    asked = []
    real_all = col.db.all
    col.db.all = lambda sql, *a: asked.append((sql, a)) or real_all(sql, *a)
    tmp = tempfile.mkdtemp()
    saved = (app._profile_files, dict(HF._kept))
    whole = lambda: HF._read(col, q, 0, q._cutoff_s() * 1000)[0]  # noqa: E731
    try:
        app._profile_files = lambda: tmp
        HF._kept.clear()
        first, _s = HF._counts(q, col)
        check("heat, a log never read: the first draw reads a month and what's newest, not the log",
              sorted(first) == sorted(d.isoformat() for d in days[:4]) and HF._kept["back"] > 0
              and all(a[1][1] > 0 for a in asked), str(sorted(first)))
        n = 0
        while HF._kept["back"] > 0 and n < 60:
            HF._fill_step(q, col)
            n += 1
        got, _s = HF._counts(q, col)
        check("heat: a month a step, it ends with every day in, the same as one whole read", 13 <= n <= 16 and got == whole() and len(got) == 9, str((n, sorted(got))))
        HF._kept.clear()  # the next launch
        del asked[:]
        again, _s = HF._counts(q, col)
        spans = [(a[1][2] - a[1][1]) / 86400000.0 for a in asked]
        check("heat, the next launch: the days kept are found again, and only yesterday and today are read",
              again == got and HF._kept["back"] == 0 and len(asked) == 1 and spans[0] <= 2.1, str(spans))
        # a phone's reviews from five days back arrive with a sync
        late = TODAY - datetime.timedelta(days=5)
        __import__("fakes").add_review(col.db.conn, int(datetime.datetime.combine(late, datetime.time(12)).timestamp() * 1000) + 5, ease=3)
        del asked[:]
        after, _s = HF._counts(q, col)
        spans = sorted((a[1][2] - a[1][1]) / 86400000.0 for a in asked)
        check("heat, a sync's older reviews: that month is read again, never the log, and the day is there",
              after.get(late.isoformat()) == 1 and max(spans) <= HF.WINDOW and len(spans) == 2 and after == whole(), str(spans))
        f, _t = __import__("due_crew.store", fromlist=["x"]).read_json(os.path.join(tmp, HF.FILE), {})
        check("heat: what's kept is days and counts and where it has read to, nothing of a card",
              set(f) == {"counts", "secs", "through", "back", "win"} and f["back"] == 0)
    finally:
        app._profile_files = saved[0]
        HF._kept.clear()
        HF._kept.update(saved[1])
        col.db.all = real_all


def test_closet_history_in_steps_v3115():
    """3.11.5: a closet history never read doesn't read the whole log at a launch: the newest two months, then
    two more a step; a launch after counts two months and reads the last week; a file from before is whole."""
    from due_crew import closet_flow as cf
    days = [TODAY - datetime.timedelta(days=i) for i in (0, 2, 10, 50, 130, 400, 700)]
    col = make_user_col(days)
    tmp = tempfile.mkdtemp()
    saved = (cf._profile_files, cf._span)
    reads, real = [], cf._span
    try:
        cf._profile_files = lambda: tmp
        cf._span = lambda c, cut, lo, hi: reads.append((hi - lo) / 86400000.0) or real(c, cut, lo, hi)
        cf._RF.update(key=None, hist=None, filling=False)
        first = cf.revlog_facts(col)
        check("closet, a history never read: the first read is two months and the last week, not the log",
              max(reads) <= 60.01 and first["days"] == 4 and cf._RF["hist"]["lo"] > 0, str((reads, first["days"])))
        n = 0
        while not cf._fill_step(col):
            n += 1
        check("closet: two months a step till the log's first day; every step the same size or the last",
              n >= 8 and cf._RF["hist"]["lo"] == 0 and cf.revlog_facts(col)["days"] == 7
              and sum(1 for r in reads if r > 60.01) == 1, str((n, reads[-3:])))  # the last step is from the log's start
        cf._RF.update(key=None, hist=None)
        del reads[:]
        asked = []
        real_scalar = col.db.scalar
        col.db.scalar = lambda sql, *a: asked.append(sql) or real_scalar(sql, *a)
        again = cf.revlog_facts(col)
        col.db.scalar = real_scalar
        check("closet, the next launch: from the file; only the last week is read, and no count is of the whole log",
              again["days"] == 7 and len(reads) == 1 and reads[0] <= 7.01
              and not any("COUNT(*) FROM revlog" in q and "id >=" not in q for q in asked), str((reads, asked)))
        f = json.load(open(os.path.join(tmp, cf.HISTORY)))
        f.pop("lo"), f.pop("wn")
        f["n"] = 123
        json.dump(f, open(os.path.join(tmp, cf.HISTORY), "w"))
        cf._RF.update(key=None, hist=None)
        del reads[:]
        check("closet: a file from before 3.11.5 is whole as it is (nothing read again)", cf.revlog_facts(col)["days"] == 7 and reads == [7.0], str(reads))
    finally:
        cf._profile_files, cf._span = saved
        cf._RF.update(key=None, hist=None, filling=False)


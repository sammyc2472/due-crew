"""The suite: 3.11.6 (Labs): Finish line, and the AI app's wider tools with You › AI."""

from due_crew import board
import datetime
import fakes
import json
import os
import sqlite3
import tempfile
import time
import types
import zipfile

from .base import REPO, TODAY, as_board, check


def _hab():
    from due_crew import ahead as A
    return {k: (0.16, (1.8, 2.5, 3.4), 1) for k in range(len(A.BUCKETS))}


def test_finish_pure_v312():
    """Finish line's counting: my week's shape, the day the last card starts at a pace, the pace a date
    needs, a new card's reviews past six weeks, the busiest week, the pace a daily limit allows, a block's
    place, and the view with its ready-made paces. The date is an answer, never a setting."""
    from due_crew import ahead as A, finish as F
    sh = F.shape([10, 20, 30, 0, 0, 5, 5])
    check("finish: my week as shares that average 1; a week with no new cards is an even one; days off are 0",
          abs(sum(sh) - 7) < 1e-9 and sh[3] == 0 and F.shape([0] * 7) == [1.0] * 7
          and F.shape([5] * 7, [True, False] * 3 + [True])[1] == 0, sh)
    even = [1.0] * 7
    check("finish: the day the last new card starts: 100 at 10 a day is day 10; none left is today; no pace, never",
          F.days_for(100, 10, even, 0) == 10 and F.days_for(0, 10, even, 0) == 0 and F.days_for(100, 0, even, 0) is None
          and F.days_for(10 ** 6, 1, even, 0) is None)
    check("finish: only on the weekdays I study: 70 cards at 10 a day, weekdays only, ends on a weekday",
          F.days_for(70, 10, F.shape([1, 1, 1, 1, 1, 0, 0]), 0) == 5)
    p = F.pace_for(1000, 50, even, 0)
    check("finish: the least pace that gets there: 1,000 in 50 days is 20 a day; too close has none",
          p == 20 and F.days_for(1000, p, even, 0) <= 50 < F.days_for(1000, p - 1, even, 0)
          and F.pace_for(10 ** 5, 10, even, 0) is None and F.pace_for(0, 10, even, 0) == 0, p)
    kc, ka = F.unit(A.GENERIC, _hab(), 1.0, 400)
    check("finish: a new card's answers: my curve for six weeks, then still some at its interval, to the horizon",
          len(ka) == 400 and ka[:A.H] == list(A.GENERIC[1][:A.H]) and sum(ka[A.H:]) > 0 and max(ka[A.H:]) < max(ka[:A.H]) and all(x >= 0 for x in ka))
    ex = [100.0] * 400
    resp = F.response(ka, even, 0, 400)
    slow, fast = F.peak(ex, resp, 10, F.days_for(2000, 10, even, 0, 400), 9.0), F.peak(ex, resp, 40, F.days_for(2000, 40, even, 0, 400), 9.0)
    check("finish: a faster pace has a busier busiest week; no new cards is the reviews alone",
          fast > slow > F.peak(ex, resp, 0, 0, 9.0) == 15.0, (slow, fast))
    cap = F.cap_pace(2000, ex, resp, even, 0, 9.0, 60)
    check("finish: the fastest pace under a daily limit; none when my reviews alone pass it",
          cap >= 1 and F.peak(ex, resp, cap, F.days_for(2000, cap, even, 0, 400), 9.0) <= 60
          < F.peak(ex, resp, cap + 1, F.days_for(2000, cap + 1, even, 0, 400), 9.0)
          and F.cap_pace(2000, ex, resp, even, 0, 9.0, 10) == 0, cap)
    check("finish: a block I'm in (new cards these two weeks), been through (a burst that stopped, or a quarter seen), ahead",
          F.block_state([0] * 16 + [30, 30], 60, 500) == "now" and F.block_state([0] * 16 + [8, 8], 16, 120) == "now"
          and F.block_state([0] * 16 + [8, 8], 16, 2000) == "ahead" and F.block_state([200, 200] + [0] * 16, 400, 2000) == "done"
          and F.block_state([0] * 18, 60, 200) == "done" and F.block_state([0] * 18, 10, 2000) == "ahead")
    args = dict(left=2000, togo=2000, total=3000, seen=1000, mature=600, goal="seen", rate=[20] * 7, on=None, wd0=0,
                ex_a=ex, ka=ka, secs=9.0, exam_in=100, cap=60, usual=40.0, lag=35, paces={"4": 20, "12": 30}, due_next=90)
    v = F.view(pace=20, **args)
    ways = {w["key"]: w for w in v["ways"]}
    check("finish: the view: the day, what kind, a bar a week, tomorrow; my two paces, my exam's, the limit's",
          v["days"] == 100 and v["end"] == 100 and v["kind"] == "seen" and len(v["weeks"]) == v["span"] // 7 + (1 if v["span"] % 7 else 0)
          and v["next"] == dict(v["next"], new=20, reviews=90) and list(ways) == ["pace4", "pace12", "exam", "cap"]
          and ways["pace4"]["on"] and ways["pace12"]["pace"] == 30 and ways["exam"]["end"] <= 93 and ways["cap"]["pace"] == cap, v["ways"])
    m = F.view(pace=20, **dict(args, goal="mature", togo=2400))
    check("finish: mature is the last card's start and my own days to mature after it; the exam's pace allows for them",
          m["end"] == 135 and m["kind"] == "mature" and {w["key"]: w for w in m["ways"]}["exam"]["pace"] > ways["exam"]["pace"])
    none = F.view(pace=20, **dict(args, exam_in=None, cap=10))
    check("finish: no exam and a limit my reviews pass are said, never guessed",
          [(w["key"], w.get("why")) for w in none["ways"] if w["pace"] is None] == [("exam", "noexam"), ("cap", "over")])
    done = F.view(pace=20, **dict(args, left=0, togo=0))
    check("finish: nothing left is done, with no paces to pick; a pace that never gets there says so",
          done["kind"] == "done" and done["ways"] == [] and F.view(pace=1, **dict(args, left=10 ** 6, togo=10 ** 6))["kind"] == "none")
    w3 = A.existing([(0, 10, 0.5), (0, 10, 0.5)], _hab(), 1.0, 30)
    check("ahead: a third value is how many cards a row stands for (finish.py's share of one)",
          w3 == A.existing([(0, 10)], _hab(), 1.0, 30))


def _finish_world():
    """A deck of 300: 160 started over ten weeks (120 Cardio, 40 Renal), 40 new in my reviews, 100 new suspended;
    half of each block tagged high yield."""
    conn = sqlite3.connect(":memory:")
    fakes.make_collection(conn)
    cut = fakes.day_cutoff_for(TODAY)
    at = lambda days, k=0: (cut - days * 86400 - 3600) * 1000 + k  # noqa: E731
    for i in range(300):
        cid = 1000 + i
        block = "Cardio" if i < 120 or 160 <= i < 200 else "Renal"
        tags = f"Big::^Systems::{block}" + (f" part_1_{block.lower()}" if i % 10 == 1 else "") + (" Big::^Other::^HighYield::1" if i % 2 == 0 else "")
        if i < 160:
            started = 70 - (i * 68) // 160  # two or three a day, the last two days ago
            fakes.add_card(conn, cid, did=10, ctype=2, queue=2, ivl=25 if i < 60 else 8, tags=tags, due=1000 + 1 + i % 9)
            fakes.add_review(conn, at(started, i), ease=3, cid=cid, rtype=0, time_ms=9000, ivl=1)
            fakes.add_review(conn, at(max(1, started - 4), i), ease=3, cid=cid, time_ms=9000, last_ivl=1, ivl=4)
            if i < 60:
                fakes.add_review(conn, at(max(1, started - 30), i), ease=3, cid=cid, time_ms=9000, last_ivl=8, ivl=25)
        else:
            fakes.add_card(conn, cid, did=10, ctype=0, queue=0 if i < 200 else -1, tags=tags, due=i)
    col = fakes.FakeCol(conn, cut)
    col.decks = fakes.FakeDecks({10: "Big <i>Step", 20: "Other"})
    return conn, col


def test_finish_line_v312():
    """3.11.6: Finish line's screen went before it left Labs (the maintainer's call, 15 Dec 2026); the forecast stays
    for my AI app: worked out from my own log, the choice coming with each ask, nothing kept, and no command of
    the board's reaches it."""
    import due_crew as dc
    from aqt import mw
    from aqt.deckbrowser import DeckBrowser
    from due_crew import finish_flow as FF, plan_flow as F, team_flow as TF, views
    from due_crew.app import _state
    conn, col = _finish_world()
    pc, saves = {}, []
    keys = ("finish_cards", "finish_day", "finish_ex", "ahead_day")
    saved = (F._pcfg, F._psave, mw.col, {k: _state.get(k) for k in keys})
    try:
        F._pcfg = lambda: pc
        F._psave = lambda d: saves.append(1)
        mw.col = col
        for k in keys:
            _state[k] = {}
        deck = TF._deck_sql(col, 10)
        check("finish: the screen is gone: no part of the board draws it, Insights has no line for it, its command isn't taken",
              not hasattr(board, "_ins_finish") and not hasattr(board, "_finish_line") and not hasattr(FF, "on_message")
              and not hasattr(FF, "open_view") and "insfinish" not in board._insights_html(10, {"deck_name": "x"})
              and "insfinish" not in __import__("srcs").due_src("team_flow.py") and "finish_line" not in views.INSIGHTS and "finish" not in views.INSIGHTS)
        dc._on_js(False, as_board("duecrew:insfinish:10:open:0"), DeckBrowser())

        def look(**over):
            return FF.view(col, 10, deck, "", over)
        v = look()
        check("finish: the whole deck, seen once, at my last 4 weeks' pace",
              v["scope"] == "all" and v["goal"] == "seen" and v["way"] == "pace4" and v["total"] == 300
              and v["seen"] == 160 and v["left"] == 140 and v["mature"] == 60 and v["kind"] == "seen" and v["day"] > TODAY.isoformat()
              and v["ready"] == 40 and v["has_susp"] and v["has_hy"], {k: v.get(k) for k in ("scope", "way", "total", "seen", "left", "mature", "kind", "day", "ready")})
        check("finish: the view fits its shape (views.FINISH)", views.finish_wrong(v) == [], views.finish_wrong(v))
        f = v["facts"]
        check("finish: what it's counted from is mine: new cards a day, my week, my seconds, the days I studied",
              2.0 <= f["p4"] <= 3.0 and len(f["week"]) == 7 and f["studied"] >= 20 and f["secs"] > 0 and f["lag"] >= 21, f)
        by = {b["name"]: b for b in v["blocks"]}
        check("finish: the deck by block, from its own tags: seen, left, hours at my speed, and where I am in each",
              set(by) == {"Cardio", "Renal"} and by["Cardio"]["total"] == 160 and by["Cardio"]["seen"] == 120 and by["Cardio"]["left"] == 40
              and by["Renal"]["left"] == 100 and by["Renal"]["state"] == "now" and by["Renal"]["hours"] > by["Cardio"]["hours"] > 0, by)
        o = look(scope="open")
        check("finish: In my reviews counts only what isn't suspended", o["scope"] == "open" and o["total"] == 200 and o["left"] == 40
              and o["end"] < v["end"], (o["total"], o["left"]))
        h = look(scope="open", hy=True)
        check("finish: High yield only halves it", h["hy"] and h["total"] == 100, h["total"])
        m = look(goal="mature")
        check("finish: Mature ends later than Seen once, by my own days to mature", m["goal"] == "mature" and m["end"] == m["days"] + m["lag"]
              and m["togo"] == 240, (m["end"], m["days"], m["lag"]))
        p = look(way="own", pace=20)
        check("finish: my own pace: sooner, a busier week, and the way says so", p["way"] == "own" and p["pace"] == 20
              and p["end"] < v["end"] and p["peak"] >= v["peak"], (p["end"], v["end"]))
        c = look(way="cap", cap=90)
        check("finish: a daily limit is a pace too: the fastest that stays under it", c["way"] == "cap" and c["cap"] == 90 and c["peak"] <= 90,
              (c["way"], c["peak"]))
        e = FF.view(col, 10, deck, (TODAY + datetime.timedelta(days=30)).isoformat())
        ex = {w["key"]: w for w in e["ways"]}["exam"]
        check("finish: with my exam set, the pace that ends a week before it", ex["pace"] and ex["end"] <= 23 and e["exam_in"] == 30, ex)
        renal = next(b["key"] for b in FF._cards(col, 10, deck)["blocks"] if b["name"] == "Renal")
        b1 = look(blocks=[renal])
        check("finish: only some blocks counts only them", b1["n_blocks"] == 1 and b1["total"] == 140 and b1["left"] == 100, b1["total"])
        check("finish: nothing is kept: no choice, no last answer, plans.json untouched", pc == {} and saves == [] and look()["total"] == 300, pc)
        few = FF.view(col, 20, TF._deck_sql(col, 20), "")
        check("finish: a deck with too little log says so", few == {"few": True})
        check("finish: high yield is a tag's own words, never a low-yield one",
              FF.high_yield("Big::^Other::^HighYield::1") and FF.high_yield("high_yield") and not FF.high_yield("Big::Low_Yield")
              and not FF.high_yield("Big::Cardio"))
    finally:
        (F._pcfg, F._psave, mw.col, st) = saved
        for k, x in st.items():
            _state[k] = x


class _AiHost:
    """mcp.Server's host with the wider tools, as mcp_host.Host hands them over."""

    def __init__(self, af):
        self.af = af

    def more_tools(self):
        return self.af.tools()

    def more(self, name, args):
        return self.af.tool(name, args)

    def plans(self):
        return []


def test_ai_connect_v312():
    """One-press connect's unseen half: another app's settings file gets our entry and loses only our entry."""
    from due_crew import ai_connect as C
    toml = '# mine\nmodel = "x"\n\n[mcp_servers.other]\ncommand = "npx"\n\n[profiles.a]\nb = 1\n'
    a = C.codex_add(toml, "due-crew", "http://127.0.0.1:5/mcp", "Bearer K1")
    a2 = C.codex_add(a, "due-crew", "http://127.0.0.1:5/mcp", "Bearer K2")
    check("connect: Codex's config.toml: our table added after what's there, every other line as written; again (a new key) replaces it, "
          "never a second; out again leaves the file exactly as it was",
          a.startswith(toml) and '[mcp_servers.due-crew]\nurl = "http://127.0.0.1:5/mcp"\nhttp_headers = { Authorization = "Bearer K1" }' in a
          and a2.count("[mcp_servers.due-crew]") == 1 and "K2" in a2 and "K1" not in a2 and C.codex_has(a2, "due-crew")
          and C.codex_remove(a2, "due-crew") == toml and not C.codex_has(toml, "due-crew") and C.codex_remove(toml, "due-crew") == toml, a2)
    mid = '[mcp_servers.due-crew]\nurl="u"\n[mcp_servers.due-crew.env]\nx=1\n[mcp_servers.due-crewmate]\ny=2\n'
    check("connect: ...a table under ours goes with it; one that only starts with our name is someone else's",
          C.codex_remove(mid, "due-crew") == "[mcp_servers.due-crewmate]\ny=2\n")
    g = C.gemini_add('{"theme": "x", "mcpServers": {"a": {"command": "c"}}}', "due-crew", "u", "Bearer K")
    back = json.loads(C.gemini_remove(g, "due-crew"))
    alone = json.loads(C.gemini_remove(C.gemini_add("", "due-crew", "u", "Bearer K"), "due-crew"))
    check("connect: Gemini's settings.json: ours beside the servers there (httpUrl, the key in a header), the rest key for key; out again, "
          "and an mcpServers we made goes when it's empty",
          json.loads(g)["mcpServers"]["due-crew"] == {"httpUrl": "u", "headers": {"Authorization": "Bearer K"}} and json.loads(g)["theme"] == "x"
          and back == {"theme": "x", "mcpServers": {"a": {"command": "c"}}} and alone == {}, g)
    said = []
    for fn, text in ((C.gemini_add, "{not json"), (C.gemini_add, '{"mcpServers": []}'), (C.codex_add, "[broken\nx = ")):
        try:
            fn(text, "due-crew", "u", "a")
            said.append("")
        except C.Refused as e:
            said.append(str(e))
    import importlib.util
    toml_ok = "TOML" in said[2] if importlib.util.find_spec("tomllib") else True
    check("connect: a file that doesn't read as its format is refused in words, never rewritten",
          "JSON" in said[0] and "left it alone" in said[1] and toml_ok, said)
    home = tempfile.mkdtemp()
    os.mkdir(os.path.join(home, ".gemini"))
    path = os.path.join(home, ".gemini", "settings.json")
    open(path, "w").write('{"theme": "x"}')
    os.chmod(path, 0o640)
    C.connect("gemini", "due-crew", "u", "Bearer K1", home)
    C.connect("gemini", "due-crew", "u", "Bearer K2", home)
    kept = open(path + C.BACKUP).read()
    was_in = C.connected("gemini", "due-crew", home)
    mode = os.stat(path).st_mode & 0o777
    out = C.disconnect("gemini", "due-crew", home)
    try:
        C.connect("codex", "due-crew", "u", "a", home)
        no_folder = ""
    except C.Refused as e:
        no_folder = str(e)
    check("connect: on disk: the file as it was before our first entry kept beside it (never one with our key in), the file's own "
          "permissions kept, no .tmp left; disconnect takes ours out and says if there was one; an app with no folder here gets none made",
          kept == '{"theme": "x"}' and "K1" not in kept and was_in and mode == 0o640 and out and not C.disconnect("gemini", "due-crew", home)
          and json.load(open(path)) == {"theme": "x"} and sorted(os.listdir(os.path.join(home, ".gemini"))) == ["settings.json", "settings.json" + C.BACKUP]
          and "isn’t on this computer" in no_folder and not os.path.exists(os.path.join(home, ".codex")), (kept, mode, no_folder))
    far = os.path.join(home, "dotfiles.json")  # a settings file kept elsewhere, linked here; and one with Windows line ends
    os.replace(path, far)
    os.symlink(far, path)
    C.connect("gemini", "due-crew", "u", "Bearer K1", home)
    linked = os.path.islink(path) and C.connected("gemini", "due-crew", home) and "due-crew" in open(far).read()
    os.mkdir(os.path.join(home, ".codex"))
    crlf = C.path_of("codex", home)
    open(crlf, "wb").write(b'# mine\r\nmodel = "x"\r\n')
    C.connect("codex", "due-crew", "u", "Bearer K", home)
    C.disconnect("codex", "due-crew", home)
    check("connect: a linked settings file stays a link; one with Windows line ends comes back byte for byte",
          linked and open(crlf, "rb").read() == b'# mine\r\nmodel = "x"\r\n', (linked, open(crlf, "rb").read()))
    os.remove(crlf)
    C.connect("codex", "due-crew", "u", "Bearer K", home)
    check("connect: a settings file that isn't there yet is made mine alone (it holds the key); the apps found are the folders they keep",
          os.stat(C.path_of("codex", home)).st_mode & 0o777 == 0o600 and C.connected("codex", "due-crew", home)
          and C.found(home, "linux") == {"gemini": True, "codex": True, "claude": False, "chatgpt": False}
          and C.found(tempfile.mkdtemp(), "win32", {}) == {"gemini": False, "codex": False, "claude": False, "chatgpt": False})
    src = open(os.path.join(os.path.dirname(C.__file__), "ai_connect.py")).read()
    check("connect: nothing there prints, and it imports no Anki", "print(" not in src and "aqt" not in src.replace("isn't", "") and "import anki" not in src)


def test_ai_app_v312():
    """Your AI app, wider (Labs): the tools by switch, start_here and the prompts on the server; cards read only
    with the cards switch; a change waits in You › AI for my yes and is one undo step; (till 3.11.7) never a rewrite, or a
    shared deck's tag off; the one-click file; every control on the tab a command with its handler."""
    import due_crew as dc
    from aqt import mw
    from aqt.deckbrowser import DeckBrowser
    from due_crew import ai_flow as AF, plan_flow as F, sheets
    from due_crew.app import _state, cfg
    from due_crew.planner import mcp, mcp_host, mcp_tools as M
    check("ai: every tool has its switch, a name of its own, its words and a JSON Schema; never one that answers or deletes",
          len(set(M.NAMES)) == len(M.TOOLS) and all(M.LEVEL[t["name"]] in ("", "numbers", "cards", "changes") and t["description"]
                                                     and t["inputSchema"]["type"] == "object" for t in M.TOOLS)
          # 3.11.7: propose_edit is the one that changes a card I have (the maintainer's call, 15 Dec 2026): one card, its own yes
          and not any(w in n for n in M.NAMES for w in ("answer", "delete", "send", "crew", "friend"))
          and [n for n in M.NAMES if "edit" in n] == ["propose_edit"], M.NAMES)
    check("ai: what reads a card's words needs the cards switch; what changes anything is a propose_ and needs changes (take_back only drops one still waiting)",
          {n for n in M.NAMES if M.LEVEL[n] == "cards"} == {"match_cards", "find_cards", "read_cards", "card_media", "card_history", "note_types"}
          and all(t["annotations"]["readOnlyHint"] is (M.LEVEL[t["name"]] != "changes") and t["annotations"]["openWorldHint"] is False for t in M.TOOLS)
          and all(n.startswith("propose_") or n == "take_back" for n in M.NAMES if M.LEVEL[n] == "changes")
          and all(M.LEVEL[n] == "changes" for n in M.NAMES if n.startswith("propose_")))
    sh = M.start_here({"numbers": True, "cards": False, "changes": False}, "3.11.6")
    check("ai: start_here says what Due Crew is, what's on here, the tools by switch and the steps for the usual jobs",
          "Anki add-on" in sh["due_crew"] and sh["on_here"] == {"numbers": True, "cards": False, "changes": False}
          and "read_cards" in sh["tools"]["cards"] and len(sh["recipes"]) >= 5 and "list_plans" in sh["tools"]["plans"]
          and all(any(s.split(" ")[0] in M.NAMES + ("list_plans", "read_plan", "deck_tags", "ops_vocabulary", "preview_changes", "add_to_changes", "say", "name")
                      for s in r["steps"]) for r in sh["recipes"]))
    got = M.prompt("cards_from_notes", {"notes": "the loop of Henle"})
    check("ai: the ready-made prompts, an argument put in; one that isn't there is None",
          "the loop of Henle" in got["messages"][0]["content"]["text"] and M.prompt("nope", {}) is None
          and [p["name"] for p in M.prompt_list()] == ["what_can_you_do", "on_track", "cards_from_notes", "lecture", "missed_question", "why_missing"]
          and "2026-09-03" in M.prompt("lecture", {"name": "Renal 4", "date": "2026-09-03"})["messages"][0]["content"]["text"])
    bad = ('<b>Loop</b> of {{c1::Henle}}<script>pycmd("x")</script><img src="https://evil.example/p.png" onerror="go()">'
           '<a href="javascript:x()">see</a><iframe src="//evil.example"></iframe><scr<script>ipt>alert(1)</script><div style="background:url(x)">ok</div>')
    safe = AF.safe_field(bad)
    check("ai: a new card's field from an app keeps its words and plain markup, and nothing that runs or reaches out "
          "(script, frame, handler, any address, style)", "<b>Loop</b> of {{c1::Henle}}" in safe and ">see</a>" in safe and "<div>ok</div>" in safe
          and not any(w in safe.lower() for w in ("script", "onerror", "evil.example", "javascript:", "iframe", "src=", "href=", "style=", "alert")), safe)
    sly = ['<img alt=">" src=x onerror=alert(1)>', "<img/src=x/onerror=alert(1)>", '<b title="x"onmouseover=alert(1)>hi</b>', "<img src=x onerror=alert(1) ",
           "<b><img src=x onerror=alert(1)//", "<<img src=x onerror=alert(1)>", "<a href='java&#115;cript:alert(1)'>x</a>", "<!--><img src=x onerror=alert(1)>-->",
           "<svg/onload=alert(1)>", "<scr<!-- -->ipt>alert(1)</scr<!-- -->ipt>", "<1<!-- --><img src=x onerror=alert(1)>", "[sound:http://evil.example/a.mp3]"]
    from html.parser import HTMLParser

    def runs(text):
        """What a page would read out of it that isn't plain markup."""
        got = []

        class P(HTMLParser):
            def handle_starttag(self, tag, attrs):
                got.extend([tag] if tag not in AF.FIELD_TAGS else [k for k, _v in attrs if k not in AF.FIELD_ATTRS])
        p = P()
        p.feed(text + '">')
        p.close()
        return got
    check("ai: ...nor any spelling of them: a > inside an attribute, / for a space, no space after a quote, a tag never closed, a tag made by taking another out",
          not any(runs(AF.safe_field(x)) for x in sly) and "[sound:" not in AF.safe_field(sly[-1]), [(x, AF.safe_field(x)) for x in sly])
    keep = 'p < 0.05 and x > 3, a <= b<br><ul class="k"><li>one &amp; two</li></ul><table><td colspan="2">{{c2::x<sub>2</sub>::hint}}</td></table>'
    check("ai: ...and words with a < in them, lists, tables, classes and clozes come through as written", AF.safe_field(keep) == keep, AF.safe_field(keep))
    check("ai: a field as plain text: markup and sounds out, a cloze's braces kept, cut at its most",
          AF.plain("<div>The {{c1::loop}} of <b>Henle</b></div><br>[sound:a.mp3]next &amp; last<script>x()</script>") == "The {{c1::loop}} of Henle\nnext & last"
          and len(AF.plain("x" * 5000)) == M.TEXT_MAX)
    # ---- in Anki ----
    conn, col = _finish_world()
    notes_added = []
    model = {"name": "Basic", "type": 0, "flds": [{"name": "Front"}, {"name": "Back"}]}
    col.models = types.SimpleNamespace(by_name=lambda n: model if n == "Basic" else None, get=lambda i: model,
                                       all_names_and_ids=lambda: [types.SimpleNamespace(id=1, name="Basic")])
    col.decks.is_filtered = lambda did: False

    class Note(dict):
        tags = ()
    col.new_note = lambda m: Note({"Front": "", "Back": ""})
    col.add_note = lambda note, did: notes_added.append((dict(note), list(note.tags), did))
    col.find_cards = lambda q: [1000, 1001, 1200] if q != "bad(" else (_ for _ in ()).throw(ValueError("x"))

    def get_card(cid):
        q, t, iv, lap = conn.execute("SELECT queue, type, ivl, lapses FROM cards WHERE id = ?", (cid,)).fetchone()
        note = types.SimpleNamespace(id=cid + 5, guid=f"guid{cid:06d}", tags=["Big::^Systems::Cardio"], note_type=lambda: model,
                                     items=lambda: [("Front", f"<b>front {cid}</b>"), ("Back", "")])
        return types.SimpleNamespace(id=cid, queue=q, type=t, ivl=iv, lapses=lap, reps=3, ord=1, odid=0, did=10, odue=0, due=1003, note=lambda: note)
    col.get_card = get_card
    tmp = tempfile.mkdtemp()
    pc, said, shown, asked, studied = {}, [], [], [], []
    keys = ("ai_log", "ai_store", "ai_guide", "ai_met", "finish_cards", "finish_day", "finish_ex", "finish_view", "ahead_day", "insights", "you_decks")
    from due_crew import team_flow as TF
    saved = (F._pcfg, F._psave, F._after_change, F._browse, mw.col, AF.tooltip, AF.app.swap, AF.labs, AF._path,
             sheets.confirm, TF.study_deck, AF._copy, {k: _state.get(k) for k in keys},
             (mw.addonManager.getConfig, mw.addonManager.writeConfig))
    try:
        from due_crew import ai_connect as AC
        ac_home = tempfile.mkdtemp()  # another app's settings are never this computer's real ones
        os.mkdir(os.path.join(ac_home, ".gemini"))
        ac_saved = (AC.found, AC.path_of)
        AC.found = lambda *a_, **k_: {"claude": True, "gemini": True, "codex": False, "chatgpt": True}
        AC.path_of = lambda kind, home=None, _p=AC.path_of: _p(kind, ac_home)
        box = {}  # this computer's config, kept (the fake Anki's keeps none)
        mw.addonManager.getConfig = lambda name: json.loads(json.dumps(box))
        mw.addonManager.writeConfig = lambda name, c: (box.clear(), box.update(json.loads(json.dumps(c))))
        AF.app._CFG["text"] = None
        F._pcfg = lambda: pc
        F._psave = lambda d: None
        F._after_change = lambda: None
        F._browse = lambda cids, q=None, empty="": shown.append(list(cids))
        TF.study_deck = lambda title, cids, until=None: studied.append((title, list(cids))) or True
        mw.col = col
        AF.tooltip = lambda m, **k: said.append(m)
        AF.app.swap = lambda c=None: None
        AF._path = lambda: os.path.join(tmp, "ai.json")
        sheets.confirm = lambda title, text, yes, then, **k: asked.append(title) or then()
        for k in keys:
            _state[k] = None
        check("ai: it's out of Labs: for everyone", AF.labs() is True)
        AF.labs = lambda: False
        check("ai: switched off in code the server offers plans alone, as before, and You › AI isn't there",
              AF.tools() == [] and not AF.shown() and AF.n_waiting() == 0)
        try:
            AF.tool("today", {})
            off = False
        except mcp.ToolError:
            off = True
        check("ai: ...and a wider tool called anyway isn't one", off)
        AF.labs = lambda: True
        srv = mcp.Server(_AiHost(AF), "tok")
        init = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]
        names = [t["name"] for t in srv.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]]
        check("ai: on the server: plans' six tools, then the wider ones; prompts offered; the instructions point at start_here",
              names[:6] == [t["name"] for t in mcp.TOOLS] and names[6:] == list(M.NAMES) and init["capabilities"] == {"tools": {}, "prompts": {}}
              and "start_here" in init["instructions"]
              and len(srv.handle({"jsonrpc": "2.0", "id": 3, "method": "prompts/list"})["result"]["prompts"]) == 6
              and all(w in init["instructions"] for w in ("Anki add-on", "on_track", "match_cards", "propose_lecture", "waits in Anki", "their friends"))
              and "finish_line" in srv.handle({"jsonrpc": "2.0", "id": 4, "method": "prompts/get", "params": {"name": "on_track"}})["result"]["messages"][0]["content"]["text"])

        def call(name, args=None):
            r = srv.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": name, "arguments": args or {}}})["result"]
            return r["isError"], (r.get("structuredContent") if not r["isError"] else r["content"][0]["text"])
        from due_crew import closet, closet_flow as CF
        tal = {}
        real_tal = (CF._tallies, CF._save)
        CF._tallies, CF._save = (lambda: tal), (lambda: None)
        _state["ai_met"] = False
        before = AF.tab_view()["heard"]
        call("start_here")
        call("start_here")
        CF._tallies, CF._save = real_tal
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        check("ai: the first answer an app gets here earns Pip's Antenna (a secret, drawn, on the site's kit too) and You \u203a AI says when an app last asked",
              tal == {"ai_app": 1} and "antenna" in closet.earned({"ai_app": 1}) and closet.BY["antenna"]["group"] == "Secret"
              and before == "" and "Your AI app last asked just now" in html and "No app has connected yet" in board.ai_html({"on": True, "running": True})
              and '"antenna"' in open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "site", "public", "sev.js")).read(), (tal, before))
        check("ai: the switches start as numbers on, cards off, changes off", AF.switches() == {"numbers": True, "cards": False, "changes": False})
        err, words = call("read_cards", {"cards": [1000]})
        err2, words2 = call("propose_open", {"cards": [1200]})
        check("ai: a tool whose switch is off says where to turn it on, and does nothing",
              err and "You › AI" in words and "My cards" in words and err2 and "Changes" in words2 and AF.waiting() == [], (words, words2))
        _e, sh = call("start_here")
        check("ai: start_here answers with what's on in this Anki", not _e and sh["on_here"]["numbers"] and not sh["on_here"]["cards"])
        col.sched.due = {10: (42, 7)}
        _e, td = call("today")
        check("ai: today: a deck a row, due and new, the day", not _e and td["day"] == TODAY.isoformat()
              and td["decks"] == [{"deck": "Big <i>Step", "deck_id": 10, "due": 42, "new": 7, "answered": 0, "minutes": 0.0}], td)
        _e, fl = call("finish_line", {"deck": "Big <i>Step", "pace": 20, "goal": "mature"})
        check("ai: finish_line tries a pace and a goal without changing my own choice in Anki",
              not _e and fl["pace"] == {"new_a_day": 20, "is": "the pace asked"} and fl["done_means"].startswith("mature") and fl["finish"]
              and fl["cards"]["new_left"] == 140 and "finish" not in pc and len(fl["other_paces"]) == 4
              and fl["counted_from"]["days_studied_of_28"] >= 20, fl)
        _e, bl = call("blocks", {"deck": "10"})
        check("ai: blocks: each with its cards, seen, left, hours and where I am", not _e
              and {b["name"]: b["left"] for b in bl["blocks"]} == {"Cardio": 40, "Renal": 100} and bl["blocks"][0]["where"] == "in it now", bl)
        e3, nd = call("finish_line", {"deck": "Nope"})
        check("ai: a deck that isn't here is said, with the ones that are", e3 and "No deck here is called Nope" in nd and "Other" in nd, nd)
        conn.execute("UPDATE cards SET lapses = 6 WHERE id IN (1003, 1004)")
        _e, st = call("stuck_cards", {"deck": "10"})
        check("ai: stuck_cards: ids and counts, a topic from its tag, never a card's words", not _e
              and [c["card"] for c in st["cards"]] == [1003, 1004] and st["cards"][0]["lapses"] == 6 and st["cards"][0]["topic"]
              and "front" not in json.dumps(st), st)
        _e, tp = call("find_topics", {"deck": "10", "words": "renal part 1"})
        check("ai: find_topics: the deck's tags with those words, counted, with a search for each", not _e
              and tp["tags"] == [{"tag": "part_1_renal", "cards": tp["tags"][0]["cards"], "seen": tp["tags"][0]["seen"],
                                  "search": 'tag:"part_1_renal"'}] and tp["tags"][0]["cards"] > tp["tags"][0]["seen"] > 0, tp)
        _e, ot = call("on_track", {"deck": "10"})
        check("ai: on_track: am I on track in one call (today, the days ahead, the finish line, the blocks, the stuck cards), so an app "
              "that asks before each call asks once", not _e and ot["today"]["day"] == TODAY.isoformat() and ot["finish_line"]["finish"]
              and len(ot["blocks"]["blocks"]) == 2 and [c["card"] for c in ot["stuck_cards"]["cards"]] == [1003, 1004]
              and "week_ahead" in ot and "front" not in json.dumps(ot), list(ot))
        # 3.11.8: am I ready for my exam, as counts (Insights' exam box; ready.py)
        was_ins = _state.get("insights")
        _state["insights"] = {}
        _e, r0 = call("readiness", {"deck": "10"})
        real_exam = AF._exam
        AF._exam = lambda: (TODAY + datetime.timedelta(days=5)).isoformat()
        _state["insights"] = {}
        try:
            _e1, r1 = call("readiness", {"deck": "10"})
        finally:
            AF._exam = real_exam
            _state["insights"] = was_ins
        check("ai: readiness: with no exam in three weeks it says so and where the date is set; with one, the exam's cards as counts "
              "(solid and slipping with FSRS, else seen; not seen), the day, never a card's words or a score",
              not _e and "no_exam_soon" in r0 and "Insights" in r0["no_exam_soon"]
              and not _e1 and r1["exam"] == {"day": (TODAY + datetime.timedelta(days=5)).isoformat(), "in_days": 5, "is": "their own exam date"}
              and r1["cards"] == r1["not_seen"] + r1.get("solid", r1.get("seen", 0)) + r1.get("slipping", 0) and r1["cards"] > 0
              and "weakest_topics" not in r1 and "front" not in json.dumps(r1) and "score" in r1["means"]
              and M.LEVEL["readiness"] == "numbers", (r0, r1))
        n_shut = conn.execute("SELECT count() FROM cards WHERE did = 10 AND queue = -1").fetchone()[0]
        check("ai: readiness says how many suspended cards its counts leave out, so nearly all seen isn't said of a deck that's mostly shut",
              n_shut > 0 and r1["suspended_not_counted"] == n_shut and 0 <= r1["suspended_opening_before_the_exam"] <= n_shut
              and "covers them" in r1["suspended_means"], (n_shut, r1))
        real_pl = (F.followed, F.refresh_progress)
        F.followed = lambda: [{"id": "pCV", "name": "CV <b>2</b>", "doc": {"units": [
            {"id": "u1", "name": "Heart sounds", "opens": (TODAY - datetime.timedelta(days=3)).isoformat()},
            {"id": "u2", "name": "Murmurs", "opens": (TODAY + datetime.timedelta(days=2)).isoformat()}, {"id": "gone"}]}},
            {"id": "pX", "name": "Elsewhere", "doc": {"units": []}}]
        F.refresh_progress = lambda: {"pCV": {"u1": [40, 30, 40], "u2": [0, 0, 25]}}
        from due_crew import plans as P
        real_st = (F._state_cfg, F._index, P.unit_matches)
        try:
            F._state_cfg = lambda c=None: {"pCV": {"deck_id": 10}}
            F._index = lambda c, st, idxs: None
            P.unit_matches = lambda idx, doc, swap=None: {"u1": {1000, 1001, 1070, 1200}, "u2": set()}
            more = AF._set_stats({"id": "pCV", "doc": {}})
            P.unit_matches = lambda idx, doc, swap=None: {"u1": {1000, 1001, 1070, 1200}, "u2": {1001, 1070, 1005}}
            twice = AF._set_stats({"id": "pCV", "doc": {"units": [{"id": "u2", "opens": "2026-01-02"}, {"id": "u1", "opens": "2026-01-01"}]}})
            F._index = lambda c, st, idxs: types.SimpleNamespace(counts=lambda cids: [len(cids) - 1, 2, len(cids)])
            once = AF._once({"id": "pCV", "doc": {}})
            F._index = lambda c, st, idxs: None
            P.unit_matches = lambda idx, doc, swap=None: {"u1": {1000, 1001, 1070, 1200}, "u2": set()}
            hist = AF.tool("study_history", {"deck": "10", "days": 14})
            wk = AF.tool("study_history", {"days": 120})
            sk = AF.tool("stuck_cards", {"deck": "10"})
        finally:
            F._state_cfg, F._index, P.unit_matches = real_st
        check("ai: a plan set's cards here: young and mature, due now, its review answers these 30 days and how often right (not said under 10)",
              more["u1"]["mature"] == 2 and more["u1"]["young"] == 1 and set(more["u1"]) == {"new_to_plan", "young", "mature", "due_now", "review_answers_30d", "right_pct_30d", "missed_30d"}
              and (more["u1"]["right_pct_30d"] is None) == (more["u1"]["review_answers_30d"] < 10) and more["u2"]["mature"] == 0, more)
        check("ai: a card on two sets is new to the plan on the earlier one alone, and the plan's own total counts it once (the audit's 3,464 against 2,527)",
              (twice["u1"]["new_to_plan"], twice["u2"]["new_to_plan"]) == (4, 1) and more["u1"]["new_to_plan"] == 4 and once == [4, 2, 5], (twice, once))
        dk = AF.tool("decks", {})
        dk2 = AF.tool("decks", {"find": "other"})
        check("ai: decks: a row a deck with cards (its path and id, filtered or not, the cards in it and with its subdecks, new, learning, review, suspended); "
              "one with none only when asked for; never a card's words",
              [d["deck"] for d in dk["decks"]] == ["Big <i>Step"] and dk["decks"][0]["cards_in_it"] == dk["decks"][0]["cards_with_subdecks"] == 300
              and dk["decks"][0]["filtered"] is False and dk["decks"][0]["suspended"] == 100 and dk["decks"][0]["review"] == 160
              and [d["deck"] for d in dk2["decks"]] == ["Other"] and M.LEVEL["decks"] == "numbers" and "front" not in json.dumps(dk), dk)
        check("ai: study_history: by day to 60 days (answers, different cards, new started, minutes, right %), by week beyond; never today's unfinished day twice",
              hist["by"] == "day" and hist["rows"] and all(set(r) == {"day", "answers", "cards", "new_started", "minutes", "right_pct"} for r in hist["rows"])
              and hist["rows"] == sorted(hist["rows"], key=lambda r: r["day"]) and hist["days_studied"] == len(hist["rows"]) <= 14
              and wk["by"] == "week" and "week_from" in wk["rows"][0] and sum(r["answers"] for r in wk["rows"]) >= sum(r["answers"] for r in hist["rows"]), (hist, wk["rows"][:2]))
        check("ai: stuck_cards: each with its kind of miss, counted by kind, and grouped by topic so one weak idea is one row",
              sk["stuck"] == len(sk["cards"]) == 2 and sk["by_kind"] == {"keeps lapsing": 2} and all(c["kind"] == "keeps lapsing" for c in sk["cards"])
              and (sk["topics"] == [] or sk["topics"][0]["cards"] == 2) and "forgotten" in sk["kinds"], sk)
        try:
            _e, pp = call("plan_progress", {"plan": "cv"})
            e_p, nop = call("plan_progress", {"plan": "nope"})
            _e2, ot2 = call("on_track", {"deck": "10"})
        finally:
            F.followed, F.refresh_progress = real_pl
        check("ai: plan_progress: a plan I follow set by set (its day, cards, open, seen), its totals and what's past and not all seen; "
              "one that isn't mine is said; on_track carries it", not _e and len(pp["plans"]) == 1
              and pp["plans"][0]["sets"] == [
                  {"set": "Heart sounds", "day": (TODAY - datetime.timedelta(days=3)).isoformat(), "cards": 40, "open": 40, "seen": 30, "seen_pct": 75, "when": "past"},
                  {"set": "Murmurs", "day": (TODAY + datetime.timedelta(days=2)).isoformat(), "cards": 25, "open": 0, "seen": 0, "seen_pct": 0, "when": "ahead"}]
              and (pp["plans"][0]["cards"], pp["plans"][0]["seen"], pp["plans"][0]["seen_pct"], pp["plans"][0]["past_sets_not_all_seen"]) == (65, 30, 46, 1)
              and e_p and "No plan they follow" in nop and not _e2 and [x["id"] for x in ot2["plans"]["plans"]] == ["pCV", "pX"]
              and "not_here" in ot2["plans"]["plans"][1], (pp, nop))
        tl = srv.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        check("ai: every tool says if it only reads (all but the propose_ ones, take_back and add_to_changes), and that none reaches past this computer",
              all(t["annotations"]["openWorldHint"] is False for t in tl)
              and {t["name"] for t in tl if not t["annotations"]["readOnlyHint"]} == {n for n in M.NAMES if n.startswith("propose_")} | {"add_to_changes", "take_back"})
        # ---- You › AI's switches ----
        dc._on_js(False, as_board("duecrew:aiapp:sw:cards:1"), DeckBrowser())
        check("ai: My cards is asked before it's on (what it means, in a sheet), then on", asked == ["Let your AI app read your cards?"]
              and AF.switches()["cards"])
        dc._on_js(False, as_board("duecrew:aiapp:sw:changes:1"), DeckBrowser())
        dc._on_js(False, as_board("duecrew:aiapp:sw:bogus:1"), DeckBrowser())
        check("ai: Changes on; a switch that isn't one changes nothing", AF.switches() == {"numbers": True, "cards": True, "changes": True}
              and "bogus" not in cfg()["mcp"])
        _e, rc = call("read_cards", {"cards": [1000, 1200, 555]})
        check("ai: read_cards: a card's fields as plain text, tags, deck, state; one that isn't here left out; it's in Lately",
              not _e and [c["card"] for c in rc["cards"]] == [1000, 1200] and rc["cards"][0]["fields"] == {"Front": "front 1000"}
              and rc["cards"][0]["state"] == "review" and rc["cards"][1]["state"] == "suspended, never seen"
              and rc["cards"][0]["plan_pick"] == ["guid001000", 1] == [rc["cards"][0]["note_guid"], rc["cards"][0]["card_number"]] and rc["cards"][0]["note_id"] == 1005
              and rc["cards"][0]["deck"] == "Big <i>Step" and _state["ai_log"][0]["what"] == "Read 2 cards", rc)
        for i, words in ((1000, "the loop of Henle"), (1001, "Henle, a thing\x1fno loop"), (1200, "Henle's LOOP")):
            conn.execute("UPDATE notes SET flds = ? WHERE id = (SELECT nid FROM cards WHERE id = ?)", (words, i))
        _e, mc = call("match_cards", {"deck": "10", "ideas": ["loop of Henle", "a thing no card has"], "each": 2})
        check("ai: match_cards: every idea of a lecture against the deck in one call, each with its cards' first field and state",
              not _e and mc["ideas"][0] == {"idea": "loop of Henle", "matches": 3, "direct": 0, "cards": [
                  {"card": 1000, "text": "front 1000", "suspended": False, "seen": True, "score": 0, "match": "mentions"},
                  {"card": 1001, "text": "front 1001", "suspended": False, "seen": True, "score": 0, "match": "mentions"}]}
              and mc["none_for"] == ["loop of Henle", "a thing no card has"] and mc["look_at"] == []
              and "direct" in mc["match_means"] and _state["ai_log"][0]["what"] == "Matched 2 ideas to your cards, read " + str(sum(i["matches"] for i in mc["ideas"])), mc)
        turns, real_step = 0, AF.STEP
        AF.STEP = 0
        try:
            work = AF.steps("match_cards", {"deck": "10", "ideas": ["loop of Henle"]})
            while True:
                next(work)
                turns += 1
        except StopIteration as e:
            stepped = e.value
        halted = ""
        try:
            work = AF.steps("match_cards", {"deck": "10", "ideas": ["loop of Henle"]})
            next(work)
            box["mcp"] = dict(cfg()["mcp"], cards=False)
            AF.app._CFG["text"] = None
            next(work)
        except mcp.ToolError as e:
            halted = str(e)
        finally:
            AF.STEP = real_step
            box["mcp"] = dict(cfg()["mcp"], cards=True)
            AF.app._CFG["text"] = None
        check("ai: match_cards works in steps, Anki live between them, to the same answer; My cards turned off halfway stops it there",
              turns >= 2 and stepped["ideas"][0]["cards"][0] == mc["ideas"][0]["cards"][0] and halted == M.OFF["cards"], (turns, stepped, halted))
        _e, fc = call("find_cards", {"search": "deck:Big", "limit": 2})
        e4, bad = call("find_cards", {"search": "bad("})
        check("ai: find_cards: Anki's own search, how many and the first ids; a search Anki can't read is said",
              not _e and fc == {"matches": 3, "cards": [1000, 1001]} and e4 and "couldn't read that search" in bad)
        _e, hist = call("card_history", {"card": 1000})
        check("ai: card_history: each review's day, answer, interval and seconds", not _e and len(hist["reviews"]) == 3
              and hist["reviews"][0]["answer"] == "good" and hist["reviews"][0]["seconds"] == 9.0 and hist["reviews"][-1]["interval_after_days"] == 25, hist)
        _e, nt = call("note_types")
        check("ai: note_types: name and fields", not _e and nt["note_types"][0]["name"] == "Basic" and nt["note_types"][0]["fields"] == ["Front", "Back"])
        # ---- changes wait for my yes ----
        _e, w1 = call("propose_open", {"cards": [1200, 1201, 1000], "why": "Renal lecture <b>4</b>"})
        check("ai: propose_open waits: nothing unsuspended yet, only the suspended ones counted, the app told it waits",
              not _e and w1["what"] == "Unsuspend 2 cards" and "waits in Anki" in w1["next"] and AF.n_waiting() == 1
              and conn.execute("SELECT count() FROM cards WHERE queue = -1").fetchone()[0] == 100
              and json.load(open(os.path.join(tmp, "ai.json")))["waiting"][0]["data"] == {"cids": [1200, 1201]}, w1)
        view = AF.tab_view()
        html = board.ai_html(dict(view, on=True, running=True))
        check("board: You › AI lists it with Look, No and Yes; what the app wrote is escaped; the three switches; how to connect",
              "Unsuspend 2 cards" in html and "Renal lecture &lt;b&gt;4&lt;/b&gt;" in html and "<b>4</b>" not in html
              and all(f"duecrew:aiapp:{c}" in html for c in ("yes:1", "no:1", "look:1", "sw:numbers:0", "sw:cards:0", "sw:changes:0", "app:claude", "app:chatgpt", "app:gemini", "app:other", "key", "off"))
              and "never answers a review" in html and board.ai_tab_label(1) == "AI <i>1</i>", html[:600])
        check("board: off, it's one card and one button", "duecrew:aiapp:on" in board.ai_html({"on": False})
              and "aiapp:sw" not in board.ai_html({"on": False}))
        dc._on_js(False, as_board("duecrew:aiapp:look:1"), DeckBrowser())
        dc._on_js(False, as_board("duecrew:aiapp:yes:1"), DeckBrowser())
        check("ai: Look opens them in Browse; Yes unsuspends them in one undo step and it's gone from the list",
              shown == [[1200, 1201]] and conn.execute("SELECT count() FROM cards WHERE queue = -1").fetchone()[0] == 98
              and col.undo_steps[-1][0] == "Due Crew: unsuspended from your AI app" and AF.waiting() == [] and "Undo" in said[-1], (shown, said))
        _e, w2 = call("propose_tags", {"cards": [1000, 1001], "add": ["Lecture::Renal 4", "mine"], "remove": ["old"]})
        e5, shared = call("propose_tags", {"cards": [1000], "remove": ["Big::^Systems::Cardio"]})
        check("ai: propose_tags: tags cleaned; a shared deck's own tag never comes off", not _e and "add Lecture::Renal4, mine" in w2["what"]
              and e5 and "stays" in shared and AF.n_waiting() == 1, (w2, shared))
        dc._on_js(False, as_board("duecrew:aiapp:no:2"), DeckBrowser())
        check("ai: No drops it, nothing done", AF.waiting() == [] and "mine" not in conn.execute("SELECT tags FROM notes WHERE id = 1000").fetchone()[0])
        _e, w3 = call("propose_cards", {"deck": "Other", "note_type": "Basic", "why": "from slides", "notes": [
            {"fields": {"Front": "What makes the <i>medulla</i> salty?", "Back": "The loop of Henle"}, "tags": ["renal"]},
            {"fields": {"Front": "Second"}}]})
        e6, odd = call("propose_cards", {"deck": "Other", "note_type": "Basic", "notes": [{"fields": {"Frnt": "x"}}]})
        e7, nodeck = call("propose_cards", {"deck": "Missing", "note_type": "Basic", "notes": [{"fields": {"Front": "x"}}]})
        check("ai: propose_cards: checked against the note type and the deck before it waits; nothing added yet",
              not _e and w3["what"] == "2 new cards in Other" and e6 and "no field called Frnt" in odd and e7 and "No deck here" in nodeck
              and notes_added == [] and AF.tab_view()["waiting"][0]["lines"][0] == "What makes the medulla salty?", (w3, odd))
        dc._on_js(False, as_board("duecrew:aiapp:yes:3"), DeckBrowser())
        check("ai: Yes adds them in one undo step, tagged from-ai so they're found again",
              [n[0].get("Front") for n in notes_added] == ["What makes the <i>medulla</i> salty?", "Second"]
              and notes_added[0][1] == ["renal", "from-ai"] and notes_added[0][2] == 20
              and col.undo_steps[-1][0] == "Due Crew: cards from your AI app" and AF.waiting() == [], notes_added)
        _e, w4 = call("propose_study", {"cards": [1000, 1001, 1200], "title": "Renal::misses"})
        dc._on_js(False, as_board("duecrew:aiapp:yes:4"), DeckBrowser())
        check("ai: propose_study: a filtered deck of the ones in my reviews, on my yes", not _e
              and studied == [("Renal: misses", [1000, 1001, 1200])], studied)
        # ---- a lecture, scheduled ahead ----
        two = (TODAY + datetime.timedelta(days=2)).isoformat()

        def add_note(note, did):
            nid = 9000 + len(notes_added)
            notes_added.append((dict(note), list(note.tags), did))
            note.id = nid
            fakes.add_card(conn, nid, did=did)
        col.add_note = add_note
        was_added = len(notes_added)
        held0 = conn.execute("SELECT count() FROM cards WHERE queue = -1").fetchone()[0]
        el, late = call("propose_lecture", {"name": "Renal 4", "date": "2020-01-01", "cards": [1000]})
        el2, none = call("propose_lecture", {"name": "Renal 4", "date": two})
        _e, w6 = call("propose_lecture", {"name": "Renal  4", "date": two, "cards": [1000, 1210, 1211, 555], "deck": "Other", "note_type": "Basic",
                                          "notes": [{"fields": {"Front": "What does the <b>macula densa</b> sense?"}}],
                                          "covers": {"have": 9, "of": 10}, "why": "Tuesday's slides"})
        lid = w6["waiting"] if not _e else "0"
        check("ai: propose_lecture: one thing waits (the cards I have and the new ones, its day, what my deck covered); a past day "
              "or an empty one is said; nothing changed yet", el and "today or later" in late and el2 and "needs cards" in none and not _e
              and w6["what"] == "Renal 4 · Thu 3 Sep 2026: 3 cards you have and 1 new" and AF.n_waiting() == 1
              and AF.tab_view()["waiting"][0]["lines"] == ["Your deck already covered 9 of its 10 ideas", "What does the macula densa sense?"]
              and len(notes_added) == was_added and AF.lectures() == []
              and conn.execute("SELECT count() FROM cards WHERE queue = -1").fetchone()[0] == held0, (late, none, w6))
        dc._on_js(False, as_board(f"duecrew:aiapp:yes:{lid}"), DeckBrowser())
        lec = (AF.lectures() or [{}])[0]
        tagged = conn.execute("SELECT count() FROM notes WHERE tags LIKE '%Lecture::Renal_4%'").fetchone()[0]
        check("ai: my yes, once: the new card added and held back, all of it tagged Lecture::<name>, the held cards still held, "
              "scheduled for its day; one undo step", lec.get("name") == "Renal 4" and lec.get("day") == two and lec.get("tag") == "Lecture::Renal_4"
              and lec.get("cids") == [1000, 1210, 1211, 9000 + was_added] and lec.get("new") == 1 and tagged == 4
              and notes_added[-1][1] == ["from-ai"] and conn.execute("SELECT queue FROM cards WHERE id = ?", (9000 + was_added,)).fetchone()[0] == -1
              and conn.execute("SELECT count() FROM cards WHERE queue = -1").fetchone()[0] == held0 + 1
              and col.undo_steps[-1][0] == "Due Crew: a lecture from your AI app" and "Thu 3 Sep" in said[-1] and AF.waiting() == [], (lec, said[-1]))
        e9, twice = call("propose_lecture", {"name": "renal 4", "date": two, "cards": [1000]})
        _e, sc = call("scheduled")
        check("ai: scheduled lists it for the app; the same lecture twice is said", e9 and "scheduled already" in twice and not _e
              and sc["lectures"] == [{"name": "Renal 4", "day": two, "cards": 4, "new": 1, "tag": "Lecture::Renal_4"}]
              and sc["changes_waiting_for_a_yes"] == [] and sc["answered"][0]["answer"] == "yes" and sc["answered"][0]["what"].startswith("Renal 4")
              and [a["answer"] for a in sc["answered"]].count("no") == 1 and sc["answered"][0]["day"] == TODAY.isoformat(), sc)
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        check("board: You › AI's Scheduled: the lecture, its day and cards, with Browse, Open now and Cancel",
              "Scheduled" in html and "Thu 3 Sep 2026 · 4 cards, 1 new" in html
              and all(f"duecrew:aiapp:lec:{c}:{lec.get('id')}" in html for c in ("look", "open", "x")), html[:900])
        AF.on_state("deckBrowser")
        check("ai: before its day a morning opens nothing", len(AF.lectures()) == 1
              and conn.execute("SELECT count() FROM cards WHERE queue = -1").fetchone()[0] == held0 + 1)
        real_today = AF._today
        AF._today = lambda: two
        n_said = len(said)
        # ---- AnkiWeb's sync is still to come: the lecture waits for it ----
        from due_crew.glue.refresh import _run
        real_later, TF._later = TF._later, lambda fn, ms=0: laters.append(ms)
        had = (getattr(mw, "pm", None), _state.get("anki_synced"), _run.closing)
        laters = []
        mw.pm = types.SimpleNamespace(sync_auth=lambda: object())
        _state["anki_synced"], _state["ai_sync"] = False, None
        try:
            AF.on_state("deckBrowser")
            AF.on_state("overview")
            waited = len(AF.lectures()) == 1 and len(said) == n_said and laters == [AF.SYNC_WAIT * 1000 + 500]
            _state["anki_synced"], _run.closing = True, True
            AF.on_sync()  # the sync Anki closes on
            waited = waited and len(AF.lectures()) == 1
        finally:
            TF._later = real_later
            mw.pm, _state["anki_synced"], _run.closing = had
            _state["ai_sync"] = None
        check("ai: a lecture whose day came waits for AnkiWeb's sync (one timer, three minutes at most), and never opens as Anki closes", waited, laters)
        try:
            AF.on_state("deckBrowser")
            AF.on_state("overview")
        finally:
            AF._today = real_today
        check("ai: on its morning its held cards go into my reviews, once, in one undo step, and it leaves the list",
              AF.lectures() == [] and conn.execute("SELECT count() FROM cards WHERE queue = -1").fetchone()[0] == held0 - 2
              and col.undo_steps[-1][0] == "Due Crew: Renal 4 opened" and len(said) == n_said + 1 and "Renal 4: 3 cards opened" in said[-1]
              and _state["ai_log"][0]["what"] == "Opened Renal 4: 3 cards", (said[-1], AF.lectures()))
        _e, w7 = call("propose_lecture", {"name": "Cardio 2", "date": two, "cards": [1212, 1213]})
        dc._on_js(False, as_board(f"duecrew:aiapp:yes:{w7['waiting']}"), DeckBrowser())
        l2 = AF.lectures()[0]["id"]
        shown.clear()
        dc._on_js(False, as_board(f"duecrew:aiapp:lec:look:{l2}"), DeckBrowser())
        dc._on_js(False, as_board("duecrew:aiapp:lec:open:999"), DeckBrowser())
        dc._on_js(False, as_board(f"duecrew:aiapp:lec:x:{l2}"), DeckBrowser())
        check("ai: Browse shows its cards; Cancel asks, then it's off the list with its cards as they were, still tagged; one that isn't there does nothing",
              shown == [[1212, 1213]] and asked[-1] == "Cancel Cardio 2?" and AF.lectures() == []
              and conn.execute("SELECT count() FROM cards WHERE queue = -1 AND id IN (1212, 1213)").fetchone()[0] == 2
              and conn.execute("SELECT count() FROM notes WHERE tags LIKE '%Lecture::Cardio_2%'").fetchone()[0] == 2, (shown, asked[-1]))
        _e, w8 = call("propose_lecture", {"name": "Cardio 3", "date": two, "cards": [1212, 1213]})
        dc._on_js(False, as_board(f"duecrew:aiapp:yes:{w8['waiting']}"), DeckBrowser())
        dc._on_js(False, as_board(f"duecrew:aiapp:lec:open:{AF.lectures()[0]['id']}"), DeckBrowser())
        _eX, wX = call("propose_lecture", {"name": "<img src=x onerror=a()>", "cards": [1214], "deck": "Other", "note_type": "Basic",
                                           "notes": [{"fields": {"Front": "Q<script>x()</script>"}}]})
        dc._on_js(False, as_board(f"duecrew:aiapp:yes:{wX['waiting']}"), DeckBrowser())
        check("ai: an app's own words never reach a tooltip or a new card as markup: the name is escaped, the field's script gone",
              "&lt;img" in said[-1] and "<img" not in said[-1] and notes_added[-1][0]["Front"] == "Q", (said[-1], notes_added[-1][0]))
        conn.execute("UPDATE cards SET queue = -1 WHERE id = 1214")
        _e, w9 = call("propose_lecture", {"name": "Today's", "cards": [1214]})
        dc._on_js(False, as_board(f"duecrew:aiapp:yes:{w9['waiting']}"), DeckBrowser())
        check("ai: Open now opens it early; a lecture for today opens on the yes and is never scheduled",
              AF.lectures() == [] and conn.execute("SELECT count() FROM cards WHERE queue = -1 AND id IN (1212, 1213, 1214)").fetchone()[0] == 0
              and w9["what"] == "Today's · today: 1 card you have" and "1 card ready" in said[-1], (w9, said[-1]))
        # 3.11.8, lecture coverage (mock "Due Crew next four"): the lecture's ideas, each with the deck's cards or the new note for it
        n_added, seen_cids = len(notes_added), []
        real_browse = F._browse
        F._browse = lambda cids, q=None, empty="": seen_cids.append(sorted(cids))
        try:
            _e, wc = call("propose_lecture", {"name": "Valves", "date": two, "cards": [1000, 1210, 1211], "deck": "Other", "note_type": "Basic",
                                              "notes": [{"fields": {"Front": "Pulse pressure in AS?"}}, {"fields": {"Front": "Referral rule?"}}],
                                              "ideas": [{"idea": "Murmurs <b>of</b> each lesion", "cards": [1000, 1210, 99999]}, {"idea": "Syncope", "cards": [1211]},
                                                        {"idea": "Pulse pressure", "note": 0}, {"idea": "Referral <rule>", "note": 1, "cards": [1211]},
                                                        {"idea": "Echo signs"}, {"idea": ""}, "x", {"idea": "Bad note", "note": 7}]})
            cw = wc["waiting"] if not _e else "0"
            row0 = AF.tab_view()["waiting"][-1]
            shut = board.ai_html(dict(AF.tab_view(), on=True, running=True))
            press_c = lambda c: dc._on_js(False, as_board(f"duecrew:aiapp:{c}"), DeckBrowser())  # noqa: E731
            press_c(f"look:{cw}")
            op = AF.tab_view()["waiting"][-1]["open"]
            html_c = board.ai_html(dict(AF.tab_view(), on=True, running=True))
            check("ai: lecture coverage: an app lists the lecture's ideas, each with the deck's cards for it or the new note written for it; "
                  "an idea with cards and no new note is covered, the rest are gaps; only the lecture's own cards count, a note that "
                  "isn't there is no note, an idea with no words is dropped; nothing changed yet",
                  not _e and row0["lines"][0] == "Your deck has 2 of this lecture’s 6 ideas" and row0["look"] and "open" not in row0
                  and op["cover"] == {"of": 6, "have": 2, "gaps": 4, "cards": 3, "new": 2, "made": 2, "when": op["cover"]["when"],
                                      "open": ["Echo signs", "Bad note"], "seen": False, "ideas": []}
                  and op["cover"]["when"].startswith("Thu 3 Sep") and [i.get("idea") for i in op["items"]] == ["Pulse pressure", "Referral <rule>"]
                  and op["x"] and len(notes_added) == n_added, (row0, op))
            check("board: Show opens a lecture on what the deck has of its ideas, then only the gaps, each named with its new card and a ×; "
                  "an idea with no card says so; the covered ones are folded behind Show; Leave out new cards; an app's words escaped; "
                  "shut, none of it is drawn",
                  "Your deck has 2 of this lecture’s 6 ideas</b>" in html_c and "4 gaps · 2 new cards" in html_c and "Referral &lt;rule&gt;" in html_c
                  and "<rule>" not in html_c and "No card written" in html_c and f"duecrew:aiapp:ideas:{cw}" in html_c
                  and f"duecrew:aiapp:nonew:{cw}" in html_c and f"duecrew:aiapp:drop:{cw}:0" in html_c and f"aiapp:idea:{cw}:" not in html_c
                  and "<b>2 covered</b>" in html_c and "One yes tags all 5. They open Thu 3 Sep 2026." in html_c
                  and "ai-cv" not in shut.split("</style>")[-1], html_c[html_c.find("ai-open"):][:900])
            press_c(f"ideas:{cw}")
            html_s = board.ai_html(dict(AF.tab_view(), on=True, running=True))
            press_c(f"idea:{cw}:0")
            press_c(f"idea:{cw}:2")  # a gap: no cards of the deck's to browse
            press_c(f"idea:{cw}:99")
            check("board: See lists each idea the deck has with its cards, and an idea's cards open in Browse (a gap's, or a row that isn't there, nothing)",
                  f"duecrew:aiapp:idea:{cw}:0" in html_s and f"duecrew:aiapp:idea:{cw}:1" in html_s and f"aiapp:idea:{cw}:2" not in html_s
                  and "Murmurs &lt;b&gt;of&lt;/b&gt; each lesion" in html_s and "<b>of</b>" not in html_s and ">2 cards</a>" in html_s and ">Hide</a>" in html_s and seen_cids == [[1000, 1210]], seen_cids)
            press_c(f"drop:{cw}:0")
            after1 = AF.tab_view()["waiting"][-1]
            press_c(f"nonew:{cw}")
            after2 = AF.tab_view()["waiting"][-1]
            check("ai: × on a lecture's new card leaves that card out and the lecture stays: its idea is a gap with no card, the other "
                  "idea still names its own card; Leave out new cards keeps only the cards I have (an idea that had both is covered now); "
                  "the title and the count follow",
                  after1["title"] == "Valves · Thu 3 Sep 2026: 3 cards you have and 1 new" and after1["lines"][0] == "Your deck has 2 of this lecture’s 6 ideas"
                  and [i.get("idea") for i in after1["open"]["items"]] == ["Referral <rule>"]
                  and after1["open"]["cover"]["open"] == ["Pulse pressure", "Echo signs", "Bad note"]
                  and after2["title"] == "Valves · Thu 3 Sep 2026: 3 cards you have" and after2["lines"] == ["Your deck has 3 of this lecture’s 6 ideas"]
                  and after2["open"]["items"] == [] and after2["open"]["cover"]["new"] == 0 and AF.n_waiting() == 1, (after1, after2))
            check("ai: the app hears what it proposed: the ideas counted, and the gaps it wrote no card for",
                  wc["coverage"] == {"ideas": 6, "their_deck_has": 2, "gaps": 4} and wc["gaps_with_no_card"] == ["Echo signs", "Bad note"]
                  and "no_ideas" not in wc, wc)
            press_c(f"yes:{cw}")
            lec_c = AF.lectures()[-1] if AF.lectures() else {}
            _e2, wn = call("propose_lecture", {"name": "Only new", "date": two, "deck": "Other", "note_type": "Basic",
                                               "notes": [{"fields": {"Front": "A gap?"}}], "ideas": [{"idea": "A gap", "note": 0}]})
            press_c(f"nonew:{wn['waiting']}")
            check("ai: the yes schedules it as any lecture (its cards, nothing of the ideas kept); a lecture of new cards alone, all left out, is a No",
                  lec_c.get("name") == "Valves" and sorted(lec_c.get("cids") or []) == [1000, 1210, 1211] and "ideas" not in lec_c
                  and len(notes_added) == n_added and AF.n_waiting() == 0, lec_c)
            AF._lecture_drop(lec_c.get("id"))
        finally:
            F._browse = real_browse
            _state["ai_open"] = _state["ai_ideas"] = None
        # 22 Dec 2026, an AI app walked through it as a student's: what tripped it
        _eI, wI = call("propose_lecture", {"name": "From ideas", "date": two, "ideas": [{"idea": "One", "cards": [1000, 1210]}, {"idea": "Two", "cards": [1210, 99999]}]})
        itemI = AF.waiting()[-1]
        _eT, back = call("take_back", {"id": wI["waiting"]})
        eT2, gone = call("take_back", {"id": wI["waiting"]})
        _eN, wN = call("propose_lecture", {"name": "No ideas", "date": two, "cards": [1000]})
        call("take_back", {"id": wN["waiting"]})
        check("ai: an idea's cards are the lecture's without being listed twice (only cards that are here); a lecture with no ideas says "
              "what that costs; take_back drops one still waiting, once, with nothing done and no answer of mine kept",
              not _eI and itemI["data"]["cids"] == [1000, 1210] and wI["coverage"]["their_deck_has"] == 2 and not _eT
              and back["taken_back"] == wI["what"] and eT2 and "Nothing waiting" in gone and "take_back" in wN["no_ideas"]
              and AF.n_waiting() == 0 and all(a["what"] != wI["what"] for a in AF._data().get("answered") or []), (wI, back, gone, wN))
        check("ai: a cloze note's cards are counted as Anki will make them, one a number",
              AF._new_cards([{"fields": {"Text": "{{c1::a}} and {{c2::b}}, {{c1::c}}"}}, {"fields": {"Front": "q"}}]) == 3)
        pl = board.ai_html(dict(AF.tab_view(), on=True, running=True, waiting=[{
            "id": "9", "kind": "cards", "title": "t", "look": True, "lines": ["{{c1::<b>x</b>::hint}} y"],
            "open": {"kind": "cards", "x": True, "items": [{"i": 0, "text": "Class {{c1::III}} & {{c2::IV}}", "files": []}]}}]))
        check("board: new cards of words alone take no picture's place, and a cloze reads as its answer underlined, still escaped",
              "no picture" not in pl and "Text only" not in pl and "Class <u>III</u> &amp; <u>IV</u>" in pl
              and "<u>&lt;b&gt;x&lt;/b&gt;</u> y" in pl and "{{c1" not in pl, pl[-900:])
        searched = []
        real_find = col.find_cards
        col.find_cards = lambda q: searched.append(q) or [1000, 1001]
        _eR, wR = call("propose_study", {"missed_days": 7, "search": "tag:renal", "deck": "10", "title": "This week's misses"})
        eR2, noR = call("propose_study", {"title": "x"})
        col.find_cards = real_find
        check("ai: propose_study by rule: what I missed in the last N days and/or a search, only cards in my reviews; it waits with its rule said; "
              "no cards and no rule is said", not _eR and wR["what"] == "Study deck “This week's misses”: 2 cards"
              and searched == ['-is:suspended "deck:Big <i>Step" rated:7:1 (tag:renal)'] and eR2 and "a rule" in noR
              and AF.tab_view()["waiting"][-1]["lines"] == ["missed in the last 7 days", "tag:renal"], (wR, searched, noR))
        dc._on_js(False, as_board(f"duecrew:aiapp:no:{wR['waiting']}"), DeckBrowser())
        day = (TODAY + datetime.timedelta(days=90)).isoformat()
        e8, past = call("propose_exam", {"date": "2020-01-01"})
        _e, w5 = call("propose_plan", {"finish_by": day})
        check("ai: a date is checked (after today, within two years); a plan waits as the rest do",
              e8 and "after today" in past and not _e and w5["what"].startswith("New plan ending") and AF.n_waiting() == 1, (past, w5))
        dc._on_js(False, as_board(f"duecrew:aiapp:no:{w5['waiting']}"), DeckBrowser())
        # ---- a whole new plan from their materials: one yes ----
        from due_crew.planner import flow as PFl
        made, opened_p = [], []
        started_p, real_start = [], PFl.Ops.start_own
        real_mk = (PFl.StartOps.make, PFl.StartOps.open_plan, F._signed_in)
        txt = ("2026-09-07 | Heart failure | tag:Big::^Systems::Cardio\n2026-09-09 | Nephron | tag:Big::^Systems::Renal\n"
               "2026-09-11 | Acid base | tag:Big::^Systems::Renal")
        _eb, br = call("plan_brief", {"deck": "10", "name": "CV 3", "finish_by": (TODAY + datetime.timedelta(days=60)).isoformat()})
        check("ai: plan_brief: the plan's own prompt for this deck (the line format, the deck's tags with counts), so the app writes lines propose_plan reads",
              not _eb and "YYYY-MM-DD | a short name" in br["brief"] and "CV 3" in br["brief"] and "Cardio" in br["brief"] and "Renal" in br["brief"]
              and "propose_plan" in br["then"] and "front 1" not in br["brief"], br["brief"][:300])
        _eb2, br2 = call("plan_brief", {"deck": "10", "name": "CV 3", "exam": "2026-10-30"})
        check("ai: plan_brief: a deck with few tags has them all, and any left out are found with find_topics, not asked of me; an exam given as a date is its day, on a line of its own",
              not _eb2 and "ask me for a branch" not in br2["brief"]
              and br2["then"].endswith("2026-10-30 | exam | Exam"), br2["then"])
        _eW, wW = call("propose_plan", {"name": "Odd", "deck": "10", "text": "2026-09-07 | Nothing | tag:Not::A::Tag"})
        call("take_back", {"id": wW["waiting"]})
        check("ai: a plan's tag that matches no card is named, with what it means and the way to fix it",
              not _eW and "tag:Not::A::Tag" in " ".join(wW["check"]) and "take_back" in wW["check_means"], wW)
        eP, noname = call("propose_plan", {"deck": "10", "text": txt})
        eP2, bad = call("propose_plan", {"name": "CV 3", "deck": "10", "text": "not a plan line at all"})
        _e, wp = call("propose_plan", {"name": "CV  3", "deck": "10", "text": txt, "why": "from the block calendar"})
        item = AF.waiting()[-1] if not _e else {}
        check("ai: propose_plan with its text: read against the deck here before it waits (a name, real sets); the whole plan is one thing to say yes to",
              eP and "name" in noname and eP2 and not _e and wp["what"] == "New plan “CV 3”: 3 sets on Big <i>Step"
              and item["lines"] == ["Mon 7 Sep 2026: Heart failure", "Wed 9 Sep 2026: Nephron", "and 1 more set, to Fri 11 Sep 2026. Each opens on its morning."]
              and len(item["data"]["doc"]["units"]) == 3 and item["data"]["doc"]["deck"] == "Big <i>Step", (noname, bad, wp))
        try:
            F._signed_in = lambda: True
            fate = {"got": None}
            PFl.StartOps.make = lambda self, owner, name, doc, done, pid=None: (made.append((name, len(doc["units"]), pid)), done(fate["got"]))
            PFl.StartOps.open_plan = lambda self, pid: opened_p.append(pid)
            fate["got"] = ("made", "pHalf", "Check your connection.")
            dc._on_js(False, as_board(f"duecrew:aiapp:yes:{wp['waiting']}"), DeckBrowser())
            still = AF.n_waiting()
            eH, half = call("take_back", {"id": wp["waiting"]})
            check("ai: take_back leaves a plan I said yes to that is only half made: the next yes finishes it",
                  eH and "said yes" in half and AF.n_waiting() == still, half)
            fate["got"] = ("saved", {"id": "pNew", "code": "ABCD2345"})
            PFl.Ops.start_own = lambda self, owner, raw, did, own, lesson_deck, done: (started_p.append((raw["code"], did, own, lesson_deck)), done(True))
            dc._on_js(False, as_board(f"duecrew:aiapp:yes:{wp['waiting']}"), DeckBrowser())
        finally:
            PFl.StartOps.make, PFl.StartOps.open_plan, F._signed_in = real_mk
            PFl.Ops.start_own = real_start
        check("ai: my yes makes it with every set, starts it here on its deck (its sets open on their mornings) and opens it; a dropped connection leaves it waiting, and the next yes finishes that plan, never a second",
              made == [("CV 3", 3, None), ("CV 3", 3, "pHalf")] and still == 1 and any("still waiting" in x for x in said[-4:]) and opened_p == ["pNew"]
              and started_p == [("ABCD2345", 10, "", False)] and "is started" in said[-1]
              and AF.waiting() == [] and AF._data()["answered"][0]["answer"] == "yes", (made, said[-3:], opened_p))
        call("propose_tags", {"cards": [1000], "add": ["a1"]})
        call("propose_tags", {"cards": [1001], "add": ["a2"]})
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        dc._on_js(False, as_board("duecrew:aiapp:yesall"), DeckBrowser())
        check("ai: Yes to all, offered from two waiting, asked once, then each done as its own yes",
              "duecrew:aiapp:yesall" in html and "Yes to all 2" in html and asked[-1] == "Yes to all 2?" and AF.waiting() == []
              and "a1" in conn.execute("SELECT tags FROM notes WHERE id = 1000").fetchone()[0]
              and "a2" in conn.execute("SELECT tags FROM notes WHERE id = 1001").fetchone()[0])
        # ---- 14 Dec: ranked matching, the what-if, filtered decks, a card's pictures ----
        from due_crew import finish as FN
        ws = AF._idea_words("Aortic stenosis and pulse pressure")
        beside = AF.rank_note(ws, ["Aortic regurgitation has a {{c1::wide}} pulse pressure, unlike aortic stenosis; {{c2::diastolic}} murmur", ""], [0, 1])
        asks = AF.rank_note(ws, ["Aortic stenosis has a {{c1::wide}} murmur and a {{c2::narrow pulse pressure}}", ""], [0, 1])
        check("ai: match_cards ranks: small words dropped, a note that asks the idea over one that mentions it beside its own point, "
              "and the cloze of the note that hides it; stenosis isn't stenotic's match",
              ws == ["aortic", "stenosis", "pulse", "pressure"] and asks[0] > beside[0] and asks[0] >= 75 and asks[1] == 1
              and AF.rank_note(ws, ["Mitral valve", ""], [0])[0] == 0 and not AF._has("a stenotic valve", "stenosis") and AF._has("two murmurs", "murmur"), (asks, beside))
        base = dict(left=700, togo=700, goal="seen", ex_a=[50.0] * 400, ka=[2.0] + [0.2] * 60, secs=10.0, rate=[1.0] * 7, wd0=0, lag=35)
        s0 = FN.simulate(pace=10, **base)
        s_brk = FN.simulate(pace=10, breaks=[(10, 23)], **base)
        s_off = FN.simulate(pace=10 * 6 / 7.0, off=[6], **base)
        s_fast = FN.simulate(pace=10, paces=[(35, 20.0)], **base)
        s_blk = FN.simulate(pace=10, extra=[(0, 6, 140, True), (0, 6, 70, False)], **base)
        s_never = FN.simulate(pace=0, **base)
        check("finish: a what-if on my own calendar: 700 cards at 10 a day is day 70; a two-week break moves it two weeks; a day off a week "
              "at the same pace on the others takes a sixth longer; a faster pace from a day on, sooner; a block's cards in the deck count "
              "toward it and others only cost minutes; no pace never ends, and says what's left",
              s0["done"] == 70 and s_brk["done"] == 84 and 80 <= s_off["done"] <= 83 and s_fast["done"] < 60
              and s_blk["done"] == 56 and round(s_blk["weeks"][0][0]) == 280 and s_blk["weeks"][0][1] > s0["weeks"][0][1]
              and s_never["done"] is None and s_never["left_after"] == 700 and s0["peak"] >= s0["weeks"][0][1] > 0, (s0["done"], s_brk["done"], s_off["done"], s_fast["done"], s_blk["done"]))
        far = (TODAY + datetime.timedelta(days=20)).isoformat()
        _e, sim = call("simulate", {"deck": "10", "new_a_day": 5, "days_off": ["sun"], "breaks": [{"from": (TODAY + datetime.timedelta(days=1)).isoformat(), "to": far}],
                                    "blocks": [{"name": "Renal", "from": far, "cards": 30, "in_this_deck": True}]})
        _e0, sim0 = call("simulate", {"deck": "10", "new_a_day": 5})
        e_s, bad_s = call("simulate", {"deck": "10", "breaks": [{"from": "soon", "to": far}]})
        check("ai: simulate: finish_line on a calendar (days off, a break, a block's cards), each week's new cards and minutes, what it assumed; "
              "a break ends later than none; a day that isn't one is said; it only reads",
              not _e and not _e0 and sim["finish"] and sim["in_days"] > sim0["in_days"] and sim["by_week"][0]["minutes_a_day"] >= 0
              and sim["assumed"]["days_off"] == ["sun"] and sim["assumed"]["blocks"] == [{"name": "Renal", "cards": 30, "counted_toward_finishing": True}]
              and e_s and "YYYY-MM-DD" in bad_s and M.LEVEL["simulate"] == "numbers", (sim, bad_s))
        e_f, not_f = call("propose_filtered_deck", {"deck": "10", "do": "empty"})
        real_get, done_f = col.decks.get, []
        col.decks.get = lambda did, default=True: {"id": did, "name": "Other", "dyn": 1, "terms": [["is:due", 50, 0]], "resched": True} if did == 20 else real_get(did)
        col.sched.empty_filtered_deck = lambda did: done_f.append(("empty", did))
        col.sched.rebuild_filtered_deck = lambda did: done_f.append(("rebuild", did))
        try:
            _e, wf = call("propose_filtered_deck", {"deck": "Other", "do": "rebuild", "why": "its search <b>grew</b>"})
            e_e, emp = call("propose_filtered_deck", {"deck": "Other", "do": "empty"})
            e_c, chg = call("propose_filtered_deck", {"deck": "Other", "do": "change"})
            e_m, mrg = call("propose_filtered_deck", {"deck": "Other", "do": "merge", "from": "Other"})
            html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
            n_before = len(done_f)
            dc._on_js(False, as_board(f"duecrew:aiapp:yes:{wf['waiting']}"), DeckBrowser())
        finally:
            col.decks.get = real_get
        check("ai: propose_filtered_deck: only a filtered deck, and only rebuild, empty, change or merge; it waits (escaped), nothing done till "
              "my yes, then that one thing; emptying says how many go back, a change says what, a deck isn't merged into itself",
              e_f and "isn't a filtered deck" in not_f and not _e and wf["what"] == "Rebuild “Other”" and n_before == 0
              and done_f == [("rebuild", 20)] and "its search &lt;b&gt;grew" in html and not e_e and "back to their decks" in emp["what"]
              and e_c and "What changes" in chg and e_m and "same deck" in mrg and M.LEVEL["propose_filtered_deck"] == "changes", (not_f, wf, done_f, emp, chg, mrg))
        mdir = tempfile.mkdtemp()
        open(os.path.join(mdir, "ecg 1.png"), "wb").write(b"\x89PNG1234")
        open(os.path.join(mdir, "big.png"), "wb").write(b"x" * (AF.MEDIA_BYTES + 1))
        open(os.path.join(os.path.dirname(mdir), "outside.png"), "wb").write(b"no")
        col.media = types.SimpleNamespace(dir=lambda: mdir)
        real_gc = col.get_card

        def pic_card(cid):
            c = real_gc(cid)
            n = c.note()
            n.items = lambda: [("Front", '<img src="ecg%201.png"><img src=big.png><img src="../outside.png"><img src="x.svg"> [sound:gone.mp3] '
                                         "{{c2::image-occlusion:rect:left=.1:top=.2:width=.3:height=.4}}")]
            return types.SimpleNamespace(**dict(c.__dict__, note=lambda: n))
        col.get_card = pic_card
        try:
            r = srv.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "card_media", "arguments": {"card": 1000}}})["result"]
            AF.set_switch("cards", False)
            e_off, off_m = call("card_media", {"card": 1000})
            AF.set_switch("cards", True)
        finally:
            col.get_card = real_gc
        os.remove(os.path.join(os.path.dirname(mdir), "outside.png"))
        cm = r["structuredContent"]
        check("ai: card_media: a card's own pictures as image content beside the JSON, never in it; only a picture or sound by its bare name "
              "in this Anki's media (none from outside the folder, none too big, none of another kind); an occlusion's mask as numbers; "
              "it's My cards' switch",
              not r["isError"] and [c["type"] for c in r["content"]] == ["text", "image"] and r["content"][1]["mimeType"] == "image/png"
              and "_media" not in cm and "data" not in json.dumps(cm) and [f["sent"] for f in cm["files"]] == [True, False, False, False, False]
              and cm["files"][1]["why"] == "too big to send" and cm["masks"] == [{"cloze": 2, "shape": "rect", "this_card": True, "left": ".1", "top": ".2", "width": ".3", "height": ".4"}]
              and e_off and "My cards" in off_m and M.LEVEL["card_media"] == "cards", (cm, off_m))
        for w in list(AF.waiting()):
            AF._drop(w["id"])
        for i in range(M.WAITING_MAX + 1):
            last = call("propose_plan", {"finish_by": day})
        check("ai: what waits has a ceiling, said to the app", last[0] and "waiting in Anki already" in last[1] and AF.n_waiting() == M.WAITING_MAX)
        # ---- connecting ----
        c = cfg()
        c["mcp"] = dict(c["mcp"], on=True, port=45123, token="s3cret-token")
        AF.app.save_cfg(c)
        path = AF.bundle(tmp)
        with zipfile.ZipFile(path) as z:
            man = json.loads(z.read("manifest.json"))
            js = z.read("server/index.js").decode()
        check("ai: Add to Claude's file: a manifest that starts the bridge on this computer's port, the key in its environment",
              path.endswith("due-crew.mcpb") and man["manifest_version"] == "0.3" and man["server"]["type"] == "node"
              and man["server"]["mcp_config"]["args"] == ["${__dirname}/server/index.js", "45123"]
              and man["server"]["mcp_config"]["env"] == {"DUE_CREW_MCP_TOKEN": "s3cret-token"} and "127.0.0.1" in js
              and "s3cret" not in js and "console.log" not in js, man["server"])
        copied = []
        AF._copy = lambda text: copied.append(text) or True
        dc._on_js(False, as_board("duecrew:aiapp:copy"), DeckBrowser())
        check("ai: Copy setup copies the mcpServers block for any other app", copied and "mcpServers" in copied[0] and "due-crew" in copied[0])
        # ---- one-press connect (14 Dec) ----
        gpath = os.path.join(ac_home, ".gemini", "settings.json")
        open(gpath, "w").write('{"theme": "x"}')
        rows0 = {r["key"]: r for r in AF.tab_view()["apps"]["rows"]}
        html0 = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        n_asked = len(asked)
        dc._on_js(False, as_board("duecrew:aiapp:app:gemini"), DeckBrowser())
        ginn = json.load(open(gpath))
        rows1 = {r["key"]: r for r in AF.tab_view()["apps"]["rows"]}
        html1 = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        check("ai: Connect: the apps this computer has, a row each (one it hasn't behind More apps); Gemini's Connect asks first (its settings "
              "file, a copy kept, Disconnect takes it out), then writes Due Crew's entry with this computer's address and the key, and the "
              "row waits with what to do next; the key is never drawn",
              list(rows0) == ["claude", "gemini", "chatgpt"] and rows0["gemini"]["state"] == "none" and AF.tab_view()["apps"]["more"] == 1
              and "More apps" in html0 and html0.count(">Connect</a>") == 2 and asked[n_asked:] == ["Add Due Crew to Gemini?"]
              and ginn == {"theme": "x", "mcpServers": {"due-crew": {"httpUrl": "http://127.0.0.1:45123/mcp?app=gemini", "headers": {"Authorization": "Bearer s3cret-token"}}}}
              and open(gpath + AC.BACKUP).read() == '{"theme": "x"}' and "Open Gemini" in said[-1]
              and rows1["gemini"]["state"] in ("added", "on") and "duecrew:aiapp:dis:gemini" in html1 and "s3cret" not in html1, (rows0, rows1, said[-1]))
        for k in ("heard_by", "heard_plain"):
            AF._data().pop(k, None)
        AF._data()["heard"] = 0
        waits = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        AF._data()["heard"] = int(time.time()) + 5  # kept by a build before an address named its app
        on_v = AF.tab_view()
        check("ai: ...added and waiting till an app asks, then Connected with when it last asked",
              "Added. Open Gemini and ask it about your Anki." in waits and "ai-dot wait" in waits
              and {r["key"]: r["state"] for r in on_v["apps"]["rows"]}["gemini"] == "on" and "Connected" in board.ai_html(dict(on_v, on=True, running=True)))
        # ---- 15 Dec: "last asked" is each app's own ----
        from due_crew.planner import mcp as MCPM
        kept = dict(AF._data())
        legacy = board.ai_html(dict(on_v, on=True, running=True))
        AF._data().pop("heard", None)
        AF._data()["added"] = dict(AF._data().get("added") or {}, claude=int(time.time()) - 600)
        AF.tool("decks", {}, "gemini")
        by1 = dict(AF._data().get("heard_by") or {})
        v1 = AF.tab_view()
        r1 = {r["key"]: r for r in v1["apps"]["rows"]}
        h1 = board.ai_html(dict(v1, on=True, running=True))
        AF._data()["heard_by"]["gemini"] -= 7200
        AF._data()["heard"] -= 7200
        AF.tool("decks", {})
        v2 = AF.tab_view()
        r2 = {r["key"]: r for r in v2["apps"]["rows"]}
        h2 = board.ai_html(dict(v2, on=True, running=True))
        check("ai: last asked is each app's own: an address names its app (/mcp?app=gemini; nothing else is read from it), an ask through "
              "it is that app's, and only its row says when; one kept from before says Connected with no time",
              MCPM.app_of("/mcp?app=gemini") == "gemini" and MCPM.app_of("/mcp?x=1&app=claude") == "claude" and MCPM.app_of("/mcp") == ""
              and MCPM.app_of("/mcp?app=<b>") == "" and MCPM.asker() == ""
              and "Connected · last asked" not in legacy
              and list(by1) == ["gemini"] and r1["gemini"]["state"] == "on" and r1["gemini"]["asked"] == "just now"
              and r1["claude"]["state"] == "added" and not r1["claude"]["asked"] and h1.count("Connected · last asked just now") == 1,
              (by1, r1))
        check("ai: ...an ask that doesn't say whose (Claude's file from before, or one set up by hand) lights Claude's row with no time, "
              "never one Due Crew wrote the address for; the top line is still the last ask of all",
              r2["claude"]["state"] == "on" and not r2["claude"]["asked"] and r2["gemini"]["asked"] == "2h ago"
              and h2.count("Connected · last asked") == 1 and "Connected · last asked 2h ago" in h2 and v2["heard"] == "just now"
              and "/mcp?app=claude" in open(os.path.join(os.path.dirname(MCPM.__file__), "mcp_bridge.js")).read(), (r2, v2["heard"]))
        gkept = open(gpath).read()
        open(gpath, "w").write(json.dumps({"mcpServers": {"due-crew": {"httpUrl": "http://127.0.0.1:45123/mcp", "headers": {"Authorization": "Bearer old"}}}}))
        AF.name_files()
        named = json.load(open(gpath))["mcpServers"]["due-crew"]
        AF.name_files()
        check("ai: ...and an entry Due Crew wrote before addresses named their app gets one that does as the server starts, once",
              named["httpUrl"] == "http://127.0.0.1:45123/mcp?app=gemini" and named["headers"] == {"Authorization": "Bearer s3cret-token"}
              and json.load(open(gpath))["mcpServers"]["due-crew"] == named, named)
        open(gpath, "w").write(gkept)
        AF._data().clear()
        AF._data().update(kept)
        n_asked = len(asked)
        dc._on_js(False, as_board("duecrew:aiapp:key"), DeckBrowser())
        new_tok = mcp_host.settings()["token"]
        check("ai: New key, asked first: the settings file Due Crew wrote gets the new one, so that app goes on working, and it says which",
              asked[n_asked:] == ["Make a new key?"] and new_tok != "s3cret-token"
              and json.load(open(gpath))["mcpServers"]["due-crew"]["headers"] == {"Authorization": "Bearer " + new_tok}
              and "Gemini has it" in said[-1] and new_tok not in said[-1], said[-1])
        c = cfg()
        c["mcp"] = dict(c["mcp"], token="s3cret-token")
        AF.app.save_cfg(c)
        dc._on_js(False, as_board("duecrew:aiapp:dis:gemini"), DeckBrowser())
        dc._on_js(False, as_board("duecrew:aiapp:dis:claude"), DeckBrowser())
        dc._on_js(False, as_board("duecrew:aiapp:app:codex"), DeckBrowser())
        check("ai: Disconnect, on the same row, takes only Due Crew's entry out; an app with no folder here is said and gets none made",
              json.load(open(gpath)) == {"theme": "x"} and {r["key"]: r["state"] for r in AF.tab_view()["apps"]["rows"]}["gemini"] == "none"
              and "isn’t on this computer" in said[-1] and not os.path.exists(os.path.join(ac_home, ".codex")), said[-2:])
        dc._on_js(False, as_board("duecrew:aiapp:more"), DeckBrowser())
        more_rows = [r["key"] for r in AF.tab_view()["apps"]["rows"]]
        dc._on_js(False, as_board("duecrew:aiapp:more"), DeckBrowser())
        off1 = board.ai_html({"on": False, "apps": {"rows": [{"key": "claude", "name": "Claude"}], "more": 3, "first": "claude"}})
        off0 = board.ai_html({"on": False, "apps": {"rows": [], "more": 4, "first": ""}})
        check("ai: More apps shows the rest and puts them away again; off, one app found is one press to turn on and connect it, none found is Turn on",
              more_rows == ["claude", "gemini", "codex", "chatgpt"] and [r["key"] for r in AF.tab_view()["apps"]["rows"]] == ["claude", "gemini", "chatgpt"]
              and "duecrew:aiapp:go:claude" in off1 and "Connect Claude" in off1 and "duecrew:aiapp:on" in off0 and "Turn on" in off0)
        AC.found = lambda *a_, **k_: {"claude": False, "gemini": False, "codex": True, "chatgpt": True}
        both = AF.tab_view()["apps"]
        AC.found = lambda *a_, **k_: {"claude": True, "gemini": True, "codex": False, "chatgpt": True}
        check("ai: Codex found beside ChatGPT is one row, ChatGPT's (the app people know); Codex waits under More apps, and is never the one-press app",
              [r["key"] for r in both["rows"]] == ["chatgpt"] and both["more"] == 3 and both["first"] == "", both)
        for k in ("other", "nope"):
            dc._on_js(False, as_board(f"duecrew:aiapp:app:{k}"), DeckBrowser())
        check("ai: Another app copies mcpServers, this computer's address and the key; Gemini's own form is still there to copy by hand",
              len(copied) == 2 and "mcpServers" in copied[1]
              and json.loads(AF.setup_for("gemini"))["mcpServers"]["due-crew"] == {"httpUrl": "http://127.0.0.1:45123/mcp?app=gemini", "headers": {"Authorization": "Bearer s3cret-token"}}, copied[1:])
        dc._on_js(False, as_board("duecrew:aiapp:first"), DeckBrowser())
        check("ai: Copy a first message: what to say to an app in a new chat so it says what it can do here",
              copied[-1] == M.FIRST_MESSAGE and "start_here" in copied[-1] and "duecrew:aiapp:first" in board.ai_html(dict(AF.tab_view(), on=True, running=True)))
        copied.pop()
        dc._on_js(False, as_board("duecrew:aiapp:app:chatgpt"), DeckBrowser())
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        for k in ("url", "name", "value", "nope"):
            dc._on_js(False, as_board(f"duecrew:aiapp:cp:{k}"), DeckBrowser())
        check("ai: ChatGPT's is a form, so its pill opens the fields, each with its own Copy; the key is copied, never drawn",
              "Streamable HTTP" in html and "http://127.0.0.1:45123/mcp" in html and "s3cret" not in html
              and all(f"duecrew:aiapp:cp:{c}" in html for c in ("url", "name", "value"))
              and copied[2:] == ["http://127.0.0.1:45123/mcp?app=chatgpt", "Authorization", "Bearer s3cret-token"], copied[2:])
        dc._on_js(False, as_board("duecrew:aiapp:app:chatgpt"), DeckBrowser())
        check("ai: ...and the pill again puts them away", AF.tab_view()["guide"] is None
              and "aiapp:cp:" not in board.ai_html(dict(AF.tab_view(), on=True, running=True)))
        check("ai: ChatGPT's and Codex's config.toml form, for whoever edits the file", AF.setup_for("chatgpt").startswith("[mcp_servers.due-crew]")
              and 'Authorization = "Bearer s3cret-token"' in AF.setup_for("chatgpt"))
        check("ai: the switches ride the server's own config key and outlast its saves",
              mcp_host.settings()["token"] == "s3cret-token" and (mcp_host._keep(mcp_host.settings()), cfg()["mcp"]["cards"])[1] is True)
    finally:
        (F._pcfg, F._psave, F._after_change, F._browse, mw.col, AF.tooltip, AF.app.swap, AF.labs, AF._path,
         sheets.confirm, TF.study_deck, AF._copy, st, was) = saved
        try:
            AC.found, AC.path_of = ac_saved
        except NameError:
            pass
        for k, x in st.items():
            _state[k] = x
        mw.addonManager.getConfig, mw.addonManager.writeConfig = was
        AF.app._CFG["text"] = None


def test_ahead_line_kept_for_the_day_v312():
    """3.11.6, the launch: the board's Reviews ahead line read the log two seconds into every launch (a second
    of Anki's window held, on a big collection). The day's answer is kept in plans.json, so only the day's first
    launch works it out; a pause, my exam moving, a new day or the deck gone work it out again."""
    from aqt import mw
    from due_crew import ahead_flow as AF, plan_flow as F, team_flow as TF
    from due_crew.app import _state
    pc, saves, worked, swaps = {}, [], [], []
    today, conf = ["2026-12-15"], {"exam_date": ""}
    here = {10}
    col = types.SimpleNamespace(decks=types.SimpleNamespace(get=lambda did, default=True: {"id": did} if did in here else default))
    v = {"climb": (3, 330.2), "days": [f"d{k}" for k in range(40)], "past": [250] * 7, "cause": 1}
    saved = (F._today, F._pcfg, F._psave, mw.col, AF.cfg, AF.app.swap, TF.you_decks, AF.deck_view, TF._deck_sql,
             {k: _state.get(k) for k in ("ahead_line", "board_shown", "entries", "insights")})
    F._today, F._pcfg, F._psave = (lambda: today[0]), (lambda: pc), (lambda d: saves.append(1))
    mw.col, AF.cfg, AF.app.swap = col, (lambda: conf), (lambda c=None, **k: swaps.append(1))
    TF.you_decks, TF._deck_sql = (lambda: [{"did": 10, "name": "Spanish"}]), (lambda c, did: "0")
    AF.deck_view = lambda *a, **k: (worked.append(1), v)[1]
    _state.update(ahead_line=None, board_shown=True, entries=[])

    def launch():
        _state["ahead_line"] = None  # as a profile opening leaves it (app._reset_runtime)
        AF.check()
        return (AF.board_line(conf) or {}).get("n")
    try:
        first = launch()
        check("launch: the day's first launch works the line out, keeps it with its day, and draws it",
              first == 330 and len(worked) == 1 and pc["ahead_line_day"]["day"] == today[0] and saves and swaps, (first, worked, pc))
        again = launch()
        check("launch: a second launch that day draws the kept line and reads nothing", again == 330 and len(worked) == 1, (again, worked))
        AF.check()
        check("launch: asked again in the same session, nothing at all", len(worked) == 1)
        conf["exam_date"] = "2027-03-01"
        check("launch: my exam set since: worked out again", launch() == 330 and len(worked) == 2, worked)
        AF._forget(10)
        check("launch: a pause made or lifted drops the kept line too", "ahead_line_day" not in pc and _state["ahead_line"] is None, pc)
        check("launch: ...so the next look works it out", launch() == 330 and len(worked) == 3, worked)
        today[0] = "2026-12-16"
        check("launch: a new day: worked out again", launch() == 330 and len(worked) == 4, worked)
        here.clear()
        check("launch: a kept line whose deck has gone isn't drawn: worked out again", (launch(), len(worked))[1] == 5, worked)
        here.add(10)
        v["climb"] = None
        today[0] = "2026-12-17"
        none = launch()
        check("launch: a day with no line keeps that too: the next launch reads nothing",
              none is None and len(worked) == 6 and pc["ahead_line_day"]["line"] is None and (launch(), len(worked)) == (None, 6), (none, worked, pc))
        AF.deck_view = lambda *a, **k: 1 / 0
        today[0] = "2026-12-18"
        launch()
        check("launch: a read that failed keeps nothing: the next launch tries again", pc["ahead_line_day"]["day"] == "2026-12-17", pc)
    finally:
        (F._today, F._pcfg, F._psave, mw.col, AF.cfg, AF.app.swap, TF.you_decks, AF.deck_view, TF._deck_sql, st) = saved
        _state.update(st)


def test_launch_log_v312():
    """3.11.6 (Labs): the launch timer runs only with this computer's labs on, says whose the main thread is
    (Due Crew's and where, another add-on's by folder, Anki's, or at rest), and its report holds times and
    function names alone."""
    from aqt import mw
    from due_crew import launch_log as LL
    kept, was = dict(LL._L), mw.addonManager.getConfig

    def frame(*path):
        """A stack, outermost first: (file, function) pairs."""
        f = None
        for fn, name in path:
            f = types.SimpleNamespace(f_code=types.SimpleNamespace(co_filename=fn, co_name=name), f_back=f)
        return f
    sep = os.sep
    aqt_run = (f"{sep}x{sep}aqt{sep}__init__.py", "_run")
    try:
        mw.addonManager.getConfig = lambda name: {"labs": False}
        LL._L.clear()
        LL._L["on"] = False
        LL.start("due_crew")
        check("launch log: without Labs nothing starts, and there's nothing to copy", LL._L.get("t0") is None and LL.report() == "")
        LL._L.update(folder="due_crew")
        a = "/p/addons21/"
        check("launch log: at rest in Anki's loop is nobody's time", LL._where(frame(aqt_run)) == ("", "", "", ""))
        check("launch log: in Due Crew: the way in and the function it's in now",
              LL._where(frame(aqt_run, (a + "due_crew/glue/render.py", "_on_render"), (a + "due_crew/board/draw.py", "render")))
              == ("due_crew", "glue/render:_on_render", "board/draw:render", ""))
        check("launch log: ...and what Due Crew's function was inside: Anki's own, or another add-on it called into",
              LL._where(frame(aqt_run, (a + "due_crew/glue/render.py", "_rerender"), ("/x/aqt/deckbrowser.py", "_renderPage")))[3] == "aqt/deckbrowser:_renderPage"
              and LL._where(frame(aqt_run, (a + "due_crew/glue/render.py", "_rerender"), (a + "1234567/main.py", "wrap"), ("/x/aqt/deckbrowser.py", "refresh")))[2:]
              == ("glue/render:_rerender", "add-on 1234567"))
        check("launch log: another add-on's time is its folder's; Anki's own is Anki's",
              LL._where(frame(aqt_run, (a + "1234567/__init__.py", "go")))[0] == "1234567"
              and LL._where(frame(aqt_run, ("/x/anki/collection.py", "load")))[0] == "anki")
        check("launch log: who asked for a build of the Decks screen: Due Crew's function, another add-on, or Anki's callers",
              LL._asked(frame(aqt_run, (a + "due_crew/glue/refresh.py", "_commit"), (a + "due_crew/glue/render.py", "_rerender"), ("/x/aqt/deckbrowser.py", "refresh")))
              == "glue/render:_rerender"
              and LL._asked(frame(aqt_run, (a + "1234567/main.py", "go"), ("/x/aqt/deckbrowser.py", "refresh"))) == "add-on 1234567"
              and LL._asked(frame(("/x/aqt/main.py", "loadCollection"), ("/x/aqt/main.py", "moveToState"), ("/x/aqt/deckbrowser.py", "show")))
              == "anki main:moveToState < main:loadCollection")
        LL._L.update(t0=time.perf_counter() - 2, secs=LL.SECS, kind="launch", on=True, screens=[], asked=["0.08s: anki main:moveToState"],
                     at={"deck_list": 0.4}, who={}, entry={}, inner={}, under={}, sec={}, stalls=[[1.5, 300, "team_flow:warm"]])
        LL._screen("review", "overview")
        LL._L["under"] = __import__("collections").Counter()
        LL._L["who"], LL._L["entry"], LL._L["inner"] = (__import__("collections").Counter({"due_crew": 30, "1234567": 10}),
                                                       __import__("collections").Counter({"glue/render:_on_render": 30}),
                                                       __import__("collections").Counter({"board/draw:render": 30}))
        got = json.loads(LL.report())
        check("launch log: the report: when things drew, whose the time was in ms, each freeze",
              got["at_s"] == {"deck_list": 0.4} and got["main_thread_ms"] == {"due_crew": 300, "1234567": 100}
              and got["window_froze"] == ["1.5s: 300 ms in team_flow:warm"] and got["due_crew_by_entry_ms"] == {"glue/render:_on_render": 300}, got)
        check("launch log: ...who asked for each build, the screens I moved to, and which watch it is",
              got["decks_screen_asked_by"] == ["0.08s: anki main:moveToState"] and len(got["screens"]) == 1 and got["screens"][0].endswith(": review")
              and got["watch"] == "launch", got)
        check("launch log: time what I do next runs ten minutes, where a launch runs one", LL.LONG == 600 and LL.SECS == 60)
    finally:
        mw.addonManager.getConfig = was
        LL._L.clear()
        LL._L.update(kept)


def test_ahead_line_waits_for_the_warm_up_v312():
    """3.11.6, Anki first: with Insights' warm-up still to come, the board's line reads nothing itself (the read held
    Anki's window two seconds into a launch); when the warm-up is through, the line comes from what's at hand."""
    from aqt import mw
    from due_crew import ahead_flow as AF, plan_flow as F, team_flow as TF
    from due_crew import app
    from due_crew.app import _state
    pc, worked, asked = {}, [], []
    v = {"climb": (3, 330.2), "days": [f"d{k}" for k in range(40)], "past": [250] * 7, "cause": 1}
    col = types.SimpleNamespace(decks=types.SimpleNamespace(get=lambda did, default=True: {"id": did}))
    saved = (F._today, F._pcfg, F._psave, mw.col, AF.cfg, AF.app.swap, TF.you_decks, AF.deck_view, TF._deck_sql, TF.insights_ready,
             TF.insights, {k: _state.get(k) for k in ("ahead_line", "board_shown", "entries", "ins_warm", "ins_job")})
    F._today, F._pcfg, F._psave = (lambda: "2026-12-15"), (lambda: pc), (lambda d: None)
    mw.col, AF.cfg, AF.app.swap = col, (lambda: {"exam_date": ""}), (lambda c=None, **k: None)
    TF.you_decks, TF._deck_sql = (lambda: [{"did": 10, "name": "Spanish"}]), (lambda c, did: "0")
    AF.deck_view = lambda *a, **k: (worked.append(1), v)[1]
    ready = [False]
    TF.insights_ready = lambda did, pid=None, exam="": ready[0]
    TF.insights = lambda did, pid=None, exam="": (asked.append(did), {"ahead": v})[1]
    _state.update(ahead_line=None, board_shown=True, entries=[], ins_job=None)
    try:
        _state["ins_warm"] = {"gen": app.generation, "till": time.time() + 60}
        AF.check()
        check("anki first: the warm-up still to come: the line reads nothing and stays to be asked",
              not worked and not asked and _state["ahead_line"] is None and AF.board_line({}) is None, (worked, asked))
        ready[0] = True
        TF._warm_over()
        check("anki first: the warm-up through: the line is what it worked out, read once by nobody else, and kept for the day",
              not worked and asked == [10] and (AF.board_line({}) or {}).get("n") == 330 and pc["ahead_line_day"]["line"]["n"] == 330
              and "ins_warm" not in _state, (worked, asked, pc))
        _state.update(ahead_line=None, ins_warm={"gen": app.generation, "till": time.time() - 1})
        pc.clear()
        ready[0] = False
        AF.check()
        check("anki first: a warm-up that never came (past its wait): the line reads for itself, as before", len(worked) == 1 and pc.get("ahead_line_day"), worked)
        _state.update(ahead_line=None, ins_warm={"gen": app.generation - 1, "till": time.time() + 60})
        pc.clear()
        AF.check()
        check("anki first: another profile's warm-up isn't waited for", len(worked) == 2, worked)
    finally:
        (F._today, F._pcfg, F._psave, mw.col, AF.cfg, AF.app.swap, TF.you_decks, AF.deck_view, TF._deck_sql, TF.insights_ready,
         TF.insights, st) = saved
        for k, x in st.items():
            if x is None and k == "ins_warm":
                _state.pop(k, None)
            else:
                _state[k] = x


def test_plan_searches_kept_across_launches_v312():
    """3.11.6, the launch: a plan's searches were all found again at every launch (2.3 s of a 5 s freeze on the
    maintainer's deck). What they found is kept by deck while its notes are as they were, read back at the next
    launch; a search about my own reviews is never kept, and a deck whose notes changed finds them again."""
    from due_crew import plans as P
    from .plans import _plan_col
    was = dict(P.SEARCH_KEEP)
    kept, runs = {}, []
    col = _plan_col()
    col.find_cards = lambda q: (runs.append(q), [5, 6, 999])[1]
    try:
        P.SEARCH_KEEP.update(load=lambda did, sig: kept.get((did, sig), {}), save=lambda did, sig, qs: kept.__setitem__((did, sig), qs))
        P._STATIC.clear()
        a = P.DeckIndex(col, 10)
        first = set(a.search_cards("heart"))
        a.search_cards("is:due")
        P.keep_searches({10: a})
        check("launch: a search's cards are kept by deck and fingerprint (only this deck's); one about my reviews isn't",
              runs == ["heart", "is:due"] and first == {5, 6} and list(kept.values()) == [{"heart": [5, 6]}], (runs, kept))
        P._STATIC.clear()  # the next launch
        b = P.DeckIndex(col, 10)
        check("launch: the next launch reads them back and runs nothing", b.search_cards("heart") == first and len(runs) == 2, runs)
        P.keep_searches({10: b})
        check("launch: nothing new, nothing written again", len(kept) == 1)
        col.db.conn.execute("UPDATE notes SET mod = mod + 5 WHERE id = (SELECT nid FROM cards WHERE id = 5)")
        P._STATIC.clear()
        c = P.DeckIndex(col, 10)
        c.search_cards("heart")
        check("launch: a note changed since: the deck's searches are found again", runs[-1] == "heart" and len(runs) == 3, runs)
        P.SEARCH_KEEP.update(load=None, save=None)
        P._STATIC.clear()
        d = P.DeckIndex(col, 10)
        d.search_cards("heart")
        P.keep_searches({10: d})
        check("launch: with nothing set to keep them (the suite, a tool), as before: run, kept nowhere", len(runs) == 4 and len(kept) == 1, (runs, kept))
    finally:
        P.SEARCH_KEEP.update(was)
        P._STATIC.clear()


def test_plan_searches_warmed_in_steps_v312():
    """3.11.6, Anki first: a launch after a note changed found every search of my plans in the turn that drew the
    board (5.2 s frozen on the maintainer's Mac, with a shared deck's own sync changing notes most days). They're
    found before the refresh's answer is committed, a step at a time with Anki's loop between; the commit follows,
    an answer that comes meanwhile waits behind it, and with nothing cold the commit runs at once."""
    qt = __import__("sys").modules["aqt.qt"]
    from aqt import mw
    from due_crew import plans as P, app
    from due_crew.plan_flow import lessons as L
    from due_crew.glue import refresh as RF, commands as C
    import inspect
    from .plans import _plan_col
    col = _plan_col()
    runs, later, done = [], [], []
    col.find_cards = lambda q: (runs.append(q), [5, 6])[1]
    doc = {"units": [{"id": "u1", "search": ["heart", "is:due"]}, {"id": "u2", "search": ["lung", "heart"]}]}
    saved = (L.followed, L._state_cfg, L._deck_ok, mw.col, qt.QTimer, L.SEARCH_STEP, L.P.units, app.generation)

    class Timer:
        @staticmethod
        def singleShot(_ms, fn):
            later.append(fn)

    def turn():
        fns = list(later)
        del later[:]
        for fn in fns:
            fn()
    try:
        L.followed = lambda: [{"id": "p1", "doc": doc}]
        L._state_cfg = lambda: {"p1": {"deck_id": 10}}
        L._deck_ok = lambda _col, _did: True
        L.P.units = lambda d: d["units"]
        mw.col, qt.QTimer, L.SEARCH_STEP = col, Timer, 0     # a step is one search
        P._STATIC.clear()
        L._warm["then"] = None
        L.warm_searches(lambda: done.append("a"))
        check("warm: cold searches: nothing found in the asking turn, the commit waits, and it says it's warming",
              runs == [] and done == [] and L.warming() and len(later) == 1, (runs, done))
        L.warm_searches(lambda: done.append("b"))    # another answer came in meanwhile
        turn()
        check("warm: a step finds one search and gives Anki's loop its turn", len(runs) == 1 and done == [] and len(later) == 1, runs)
        turn()
        turn()
        check("warm: each search of the plan once (one about my own reviews is the refresh's), then the commits in the order they came",
              sorted(runs) == ["heart", "lung"] and done == ["a", "b"] and not L.warming() and later == [], (runs, done))
        idx = P.DeckIndex(col, 10)
        idx.search_cards("heart")
        check("warm: the refresh's own index reads what was found and runs nothing again", sorted(runs) == ["heart", "lung"], runs)
        L.warm_searches(lambda: done.append("c"))
        check("warm: with the deck read this session, the commit runs at once", done[-1] == "c" and later == [] and not L.warming())
        P._STATIC.clear()
        L.warm_searches(lambda: done.append("d"))
        app.generation += 1          # the profile closed
        turn()
        check("warm: another profile since: nothing more is found or committed", "d" not in done and not L.warming() and later == [], done)
    finally:
        (L.followed, L._state_cfg, L._deck_ok, mw.col, qt.QTimer, L.SEARCH_STEP, L.P.units, app.generation) = saved
        L._warm["then"] = None
        P._STATIC.clear()
    src = inspect.getsource(RF.refresh_board)
    check("warm: a refresh's answer goes through it to the commit; a fetch isn't asked again while it runs, and a redraw waits",
          "plan_flow.warm_searches(" in src and "plan_flow.warming()" in src and "plan_flow.warming()" in inspect.getsource(C._swap), src[-900:])


def test_board_swapped_into_the_loading_page_v312():
    """3.11.6, the launch: the first refresh's answer rebuilt Anki's whole Decks screen to put the board on it (on the
    maintainer's Mac, a second of another add-on's work each time). The loading page now carries the rest of the
    board's page, the answer is swapped into it, and a redraw asked for while it loads waits for that answer."""
    from due_crew.glue import render as R, refresh as RF, commands as C
    import inspect
    r, f = inspect.getsource(R._on_render), inspect.getsource(RF._commit)
    loading = r[r.index('elif _state["entries"] is None:'):r.index("else:", r.index('elif _state["entries"] is None:'))]
    check("launch: the loading page has the Magic search field and the heat map around the loading card, and says it's loading",
          "board.magic_field(c)" in loading and "heat_flow.panel(c)" in loading and "board.loading_card(c)" in loading
          and '_state["board_loading"] = True' in loading and '_state["board_loading"] = False' in r, loading)
    swap = f[f.index('_state.get("board_loading")'):f.index("_board_off(c) and mw.state", f.index('_state.get("board_loading")'))]
    check("launch: the refresh's answer goes into that page (a swap, with what arrived played), never a rebuilt Decks screen; "
          "a dashboard add-on's page, the board off or signed out keep the rebuild",
          "_swap(cfg())" in swap and "_rerender()" not in swap and "_play_cheers()" in swap and '_state["board_shown"] = True' in swap
          and "onigiri.PRESENT" in swap and "_board_off(c)" in swap and "signed_in" in swap, swap)
    from due_crew import app, magic_flow as MF
    from due_crew.app import _state
    dr = inspect.getsource(R._on_did_render)
    check("launch: Magic search's how-to is asked for once the board is swapped in, and not by the loading card's draw "
          "(asked by both, it was drawn twice: the second came up later over another window); the page keeps to one wait",
          "_magic_howto" in swap and 'not _state.get("board_loading")' in dr[dr.index("wrapped_open"):]
          and "dcMagicHowWaits" in board.MAGIC_HOWTO_JS, swap)
    was = (MF.show_board_howto, app.board_up, R.errs_flow.use_ready, _state.get("board_loading"))
    shown = []
    try:
        MF.show_board_howto, app.board_up, R.errs_flow.use_ready = (lambda: shown.append(1)), (lambda: True), (lambda: None)
        _state["board_loading"] = True
        R._magic_howto()
        over_loading = list(shown)
        _state["board_loading"] = False
        R._magic_howto()
        check("launch: ...and never comes over the loading card (it came, was lost in the swap, and came back over another window)",
              over_loading == [] and shown == [1], (over_loading, shown))
    finally:
        MF.show_board_howto, app.board_up, R.errs_flow.use_ready = was[:3]
        _state["board_loading"] = was[3]
    asked = []
    saved = (C._rerender, app.board_up, RF._run.fetching, {k: _state.get(k) for k in ("entries", "board_loading")})
    C._rerender = lambda: asked.append(1)
    try:
        _state.update(entries=None, board_loading=True)
        app.board_up, RF._run.fetching = (lambda: True), True
        C._swap({})
        check("launch: a redraw asked for while the loading card's refresh is out waits for its answer", not asked, asked)
        RF._run.fetching = False
        C._swap({})
        check("launch: with no refresh out (or no loading card) it rebuilds, as before", asked == [1], asked)
    finally:
        C._rerender, app.board_up, RF._run.fetching, st = saved
        _state.update(st)


def test_ai_media_v3117():
    """3.11.7: an AI app's cards with pictures and sound, a change to a card I have, image occlusion. A file is one
    on this computer (or Anki's media's), taken for what's in it, copied at the yes and only if it's still the
    file that was looked at; a card I have changes one at a time with its own yes, its words only when I asked;
    an occlusion's boxes are drawn before the yes. The AI is told how, in the tools and in start_here."""
    import sys
    import due_crew as dc
    from aqt import mw
    from aqt.deckbrowser import DeckBrowser
    from due_crew import ai_flow as AF, ai_media as AM, plan_flow as F, sheets
    from due_crew.app import _state
    from due_crew.planner import mcp, mcp_tools as M
    PNG = b"\x89PNG\r\n\x1a\n" + b"p" * 40
    tmp = tempfile.mkdtemp()
    mdir = os.path.join(tmp, "collection.media")
    out = os.path.join(tmp, "Downloads")
    os.mkdir(mdir)
    os.mkdir(out)

    def put(name, data, where=out):
        with open(os.path.join(where, name), "wb") as f:
            f.write(data)
        return os.path.join(where, name)
    loop, murmur = put("pv loop<1>.jpeg", PNG), put("murmur.mp3", b"ID3" + b"\x00" * 30)
    put("ecg.png", PNG + b"another", mdir)
    # ---- pure: what a file is ----
    check("media: a file is taken for what's in it (a PNG named .jpeg is a PNG), named plainly, with its size and hash; a sound likewise",
          AM.check(loop, mdir) == dict(AM.check(loop, mdir), src=os.path.realpath(loop), name="pv loop_1.png", kind="image", have=False, bytes=48)
          and AM.check(murmur, mdir)["kind"] == "audio" and AM.check(murmur, mdir)["name"] == "murmur.mp3" and len(AM.check(loop, mdir)["sha"]) == 64)
    check("media: one Anki's media has is named by its bare name and isn't copied", AM.check("ecg.png", mdir)["have"] is True
          and AM.check("ecg.png", mdir)["src"] == os.path.realpath(os.path.join(mdir, "ecg.png")))

    def why(file):
        try:
            AM.check(file, mdir)
        except AM.Refused as e:
            return str(e)
        return ""
    big = put("big.png", PNG + b"x" * AM.FILE_BYTES)
    check("media: refused, each with why: a web address, a relative path, nothing there, too big, empty, a script or a page or an SVG "
          "or a film whatever its name, a folder",
          "not an address" in why("https://x.test/a.png") and "whole path" in why("notes/a.png") and "no file is there" in why(os.path.join(out, "gone.png"))
          and "5 MB at most" in why(big) and "is empty" in why(put("empty.png", b""))
          and all("isn't a picture or sound" in why(put(n, d)) for n, d in (("a.png", b"<script>alert(1)</script>"), ("b.svg", b"<svg onload=x>"),
                                                                             ("c.mp4", b"\x00\x00\x00\x18ftypmp42"), ("d.jpg", b"MZ\x90\x00")))
          and "no file is there" in why(out) and "path on this computer" in why(""), [why(x) for x in ("notes/a.png", big, out)])
    check("media: the kinds by their first bytes", [AM.sniff(b) for b in (b"\xff\xd8\xff\xe0", b"GIF89a", b"RIFF\x00\x00\x00\x00WEBPVP8 ", b"RIFF\x00\x00\x00\x00WAVEfmt ",
                                                                      b"OggS\x00", b"\xff\xfb\x90\x00", b"\xff\xf9\x90\x00", b"hello")]
          == ["jpeg", "gif", "webp", "wav", "ogg", "mp3", None, None] and AM.sniff(b"\x00\x00\x00\x18ftypM4A ", "a.m4a") == "m4a")
    check("media: how a field names one (a name escaped), put at the field's end; an occlusion's field as Anki writes it; a box inside the picture or none",
          AM.markup('a"b.png', "image") == '<img src="a&quot;b.png">' and AM.markup("m].mp3", "audio") == "[sound:m.mp3]"
          and AM.add_to("Text", ["<img src=\"a.png\">", "[sound:b.mp3]"]) == 'Text<br><img src="a.png">[sound:b.mp3]' and AM.add_to("", ["x"]) == "x"
          and AM.occlusion([AM.box({"left": 0.1, "top": "0.25", "width": 0.3, "height": 0.2, "label": " SVC "})])
          == "{{c1::image-occlusion:rect:left=.1:top=.25:width=.3:height=.2:oi=1}}<br>"
          and AM.box({"left": 0.9, "top": 0, "width": 0.3, "height": 0.1}) is None and AM.box({"left": "x"}) is None and AM.box([]) is None
          and AM.box({"left": 0, "top": 0, "width": 1, "height": 1})["label"] == "")
    # ---- in Anki ----
    conn, col = _finish_world()
    basic = {"name": "Basic", "type": 0, "flds": [{"name": "Front"}, {"name": "Back"}]}
    io = {"name": "Image Occlusion", "type": 1, "originalStockKind": 6, "flds": [{"name": n} for n in ("Occlusion", "Image", "Header", "Back Extra", "Comments")]}
    col.models = types.SimpleNamespace(by_name=lambda n: basic if n == "Basic" else None, all=lambda: [basic, io])
    col.decks.is_filtered = lambda did: False
    wrote, added, updated = [], [], []
    col.media = types.SimpleNamespace(dir=lambda: mdir, write_data=lambda name, data: wrote.append((name, len(data))) or "in-" + name)

    class Note(dict):
        tags = ()
        id = 0
    col.new_note = lambda m: Note({f["name"]: "" for f in m["flds"]})
    col.add_note = lambda note, did: added.append((dict(note), list(note.tags), did))
    mine = Note({"Front": "Preload &amp; the <b>loop</b>", "Back": "It shifts right. It shifts right."})
    mine.id, mine.tags = 1005, ["mine"]
    shared = Note({"Front": "x", "Back": ""})
    shared.id, shared.tags = 1006, ["Big::^Systems::Cardio"]
    col.get_card = lambda cid: types.SimpleNamespace(id=cid, ord=0, note=lambda: mine if cid == 1000 else shared)
    col.get_note = lambda nid: mine if nid == 1005 else shared
    col.update_note = lambda note: updated.append(dict(note))
    said, asked, swaps = [], [], []
    keys = ("ai_log", "ai_store", "ai_open", "ai_thumbs", "ai_met")
    saved = (F._after_change, mw.col, AF.tooltip, AF.app.swap, AF._path, sheets.confirm, {k: _state.get(k) for k in keys},
             (mw.addonManager.getConfig, mw.addonManager.writeConfig))
    try:
        box = {"mcp": {"cards": True, "changes": True}}
        mw.addonManager.getConfig = lambda name: json.loads(json.dumps(box))
        mw.addonManager.writeConfig = lambda name, c: (box.clear(), box.update(json.loads(json.dumps(c))))
        AF.app._CFG["text"] = None
        F._after_change = lambda: None
        mw.col = col
        AF.tooltip = lambda m, **k: said.append(m)
        AF.app.swap = lambda c=None: swaps.append(1)
        AF._path = lambda: os.path.join(tmp, "ai.json")
        sheets.confirm = lambda title, text, yes, then, **k: asked.append((title, text)) or then()
        for k in keys:
            _state[k] = None

        def call(name, args):
            try:
                return False, AF.tool(name, args)
            except mcp.ToolError as e:
                return True, str(e)

        def press(c):
            dc._on_js(False, as_board("duecrew:aiapp:" + c), DeckBrowser())
        # ---- new cards with pictures and sound ----
        e1, w1 = call("propose_cards", {"deck": "Other", "note_type": "Basic", "why": "Tuesday's lecture", "notes": [
            {"fields": {"Front": "What shifts the loop right?", "Back": 'More preload <img src="https://x.test/t.gif">'},
             "media": [{"file": loop, "field": "Back"}, {"file": murmur, "field": "Back"}, {"file": "ecg.png", "field": "Front"}]},
            {"fields": {"Front": "Text only"}},
            {"fields": {}, "media": [{"file": loop, "field": "Front"}]}]})
        e2, nofield = call("propose_cards", {"deck": "Other", "note_type": "Basic", "notes": [{"fields": {"Front": "x"}, "media": [{"file": loop, "field": "Extra"}]}]})
        e3, web = call("propose_cards", {"deck": "Other", "note_type": "Basic", "notes": [{"fields": {"Front": "x"}, "media": [{"file": "http://x.test/a.png", "field": "Back"}]}]})
        e4, many = call("propose_cards", {"deck": "Other", "note_type": "Basic", "notes": [
            {"fields": {"Front": "x"}, "media": [{"file": loop, "field": "Back"}] * (AM.FILES_MAX + 1)}]})
        check("ai media: propose_cards takes each note's files by path or by Anki's own name, says how many in its title, and copies nothing yet; "
              "a field the type hasn't, a web address and too many files are each said; a note may be a picture alone",
              not e1 and w1["what"] == "3 new cards in Other · 3 pictures, 1 sound" and wrote == [] and added == []
              and e2 and "which field" in nofield and e3 and "not an address" in web and e4 and "20 files a change" in many and AF.n_waiting() == 1, (w1, nofield, web, many))
        view = AF.tab_view()["waiting"][0]
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        check("board: the change waiting shows its sounds as pills that play, with Look; an app's file name is escaped",
              view["look"] and [f["kind"] for f in view["strip"]] == ["image", "image", "image", "audio"] and view["strip"][3]["k"] == 1
              and "duecrew:aiapp:play:1:1" in html and "duecrew:aiapp:look:1" in html and "ai-snd" in html and "murmur.mp3" in html, view)
        played = []
        real_snd = sys.modules.get("aqt.sound")
        sys.modules["aqt.sound"] = types.SimpleNamespace(av_player=types.SimpleNamespace(play_file=played.append))
        try:
            press("play:1:1")
            press("play:1:0")   # a picture isn't played
            press("play:1:99")
        finally:
            if real_snd is None:
                del sys.modules["aqt.sound"]
            else:
                sys.modules["aqt.sound"] = real_snd
        check("ai media: a sound's pill plays that file, the one looked at; nothing else is played", played == [os.path.realpath(murmur)], played)
        press("look:1")
        opened = AF.tab_view()["waiting"][0]
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        check("board: Show opens it in place: every new card with its files' names and sizes and a × to leave it out; Hide closes it",
              opened["open"]["kind"] == "cards" and [it["text"] for it in opened["open"]["items"]] == ["What shifts the loop right?", "Text only", "(a picture)"]
              and "pv loop_1.png · 1 KB" in html and "Text only" in html and all(f"duecrew:aiapp:drop:1:{i}" in html for i in (0, 1, 2)) and ">Hide<" in html
              and "x.test" not in html, html[html.find("ai-open"):][:700])
        press("drop:1:1")
        check("ai media: × leaves that one card out and the rest waits, its title said again",
              AF.waiting()[0]["title"] == "2 new cards in Other · 3 pictures, 1 sound" and len(AF.waiting()[0]["data"]["notes"]) == 2)
        press("yes:1")
        check("ai media: Yes copies each file once into Anki's media (never one Anki has) and puts it at its field's end by the name Anki gave it; "
              "what the app wrote into a field that reaches out is gone; one undo step",
              wrote == [("pv loop_1.png", 48), ("murmur.mp3", 33)]
              and added[0][0] == {"Front": 'What shifts the loop right?<br><img src="ecg.png">', "Back": 'More preload <img><br><img src="in-pv loop_1.png">[sound:in-murmur.mp3]'}
              and added[1][0]["Front"] == '<img src="in-pv loop_1.png">' and added[0][1] == ["from-ai"]
              and col.undo_steps[-1][0] == "Due Crew: cards from your AI app" and AF.waiting() == [], (wrote, added))
        # ---- a file that changed between the look and the yes ----
        call("propose_cards", {"deck": "Other", "note_type": "Basic", "notes": [{"fields": {"Front": "y"}, "media": [{"file": loop, "field": "Back"}]}]})
        put("pv loop<1>.jpeg", PNG + b"another picture")
        del wrote[:], added[:]
        press("yes:2")
        check("ai media: a file that changed since it was looked at: nothing is copied or added, it's said, and the change goes",
              wrote == [] and added == [] and AF.waiting() == [] and "changed or went" in said[-1] and AF._data()["answered"][0]["answer"].startswith("couldn’t"), said[-1])
        put("pv loop<1>.jpeg", PNG)
        # ---- a card I have ----
        e5, noask = call("propose_edit", {"card": 1000, "field": "Back", "find": "It shifts right. It shifts right.", "replace": "It shifts right."})
        e6, twice = call("propose_edit", {"card": 1000, "field": "Back", "find": "It shifts right.", "replace": "Right.", "they_asked": "fix the back of this card"})
        e7, nothere = call("propose_edit", {"card": 1000, "field": "Back", "find": "leftward", "replace": "x", "they_asked": "fix the back of this card"})
        e8, nofld = call("propose_edit", {"card": 1000, "field": "Extra", "media": [{"file": loop}]})
        e9, nothing = call("propose_edit", {"card": 1000, "field": "Back"})
        check("ai edit: a card's words change only with the person's own words asking (they_asked); the stretch must be there once; a field the card has; something to change",
              e5 and "only when the person asked" in noask and e6 and "more than once" in twice and e7 and "aren't in Back" in nothere
              and e8 and "This card's fields: Front, Back" in nofld and e9 and "What changes?" in nothing and AF.waiting() == [], (noask, twice, nothere))
        _e, w3 = call("propose_edit", {"card": 1000, "field": "Front", "find": "Preload & the", "replace": "Preload and <script>x</script>the",
                                       "they_asked": "change the & on this card to <b>and</b>", "why": "as you asked"})
        _e2, w4 = call("propose_edit", {"card": 1000, "field": "Back", "media": [{"file": loop}], "why": "the loop shows it"})
        _e3, w5 = call("propose_edit", {"card": 1001, "field": "Back", "media": [{"file": murmur}]})
        _e4, w6 = call("propose_tags", {"cards": [1000], "add": ["a"]})
        call("propose_tags", {"cards": [1000], "add": ["b"]})
        rows = AF.tab_view()["waiting"]
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        check("ai edit: a reword and an added picture each wait as one card's change, before and after shown without a Look, what I asked beside it (escaped); "
              "a shared deck's card says its update may undo it",
              not _e and w3["what"] == "Reword Front on a card you have" and not _e2 and w4["what"] == "Add a picture to a card you have"
              and w5["what"] == "Add a sound to a card you have" and [r["own"] for r in rows] == [True, True, True, False, False]
              and rows[0]["open"]["before"] == "Preload & the loop" and rows[0]["open"]["after"] == "Preload and the loop"
              and "You asked: “change the &amp; on this card to &lt;b&gt;and&lt;/b&gt;”" in html and "Now · Front" in html and "After · Back" in html
              and rows[2]["open"]["shared"] and not rows[1]["open"]["shared"] and html.count("its next update may undo this") == 1 and updated == [], (w3, w4, rows[0]))
        check("board: Yes to all counts only the others", "Yes to all 2<" in html)
        press("yesall")
        check("ai edit: Yes to all does the others and leaves every change to a card I have waiting for its own yes, and says so",
              [w["kind"] for w in AF.waiting()] == ["edit", "edit", "edit"] and updated == [] and asked[-1][0] == "Yes to all 2?"
              and "its own yes" in asked[-1][1], asked[-1])
        del wrote[:]
        press(f"yes:{w3['waiting']}")
        check("ai edit: Yes rewords that stretch alone (markup around it kept, nothing that runs let in) in one undo step",
              updated == [{"Front": "Preload and the <b>loop</b>", "Back": "It shifts right. It shifts right."}] and wrote == []
              and col.undo_steps[-1][0] == "Due Crew: a card changed from your AI app" and "Undo" in said[-1], updated)
        mine["Front"] = updated[-1]["Front"]
        press(f"yes:{w4['waiting']}")
        check("ai edit: Yes puts the picture at the field's end and changes nothing else",
              updated[-1] == {"Front": "Preload and the <b>loop</b>", "Back": 'It shifts right. It shifts right.<br><img src="in-pv loop_1.png">'}, updated[-1])
        shared["Back"] = "edited by me meanwhile"
        press(f"yes:{w5['waiting']}")
        check("ai edit: a card that changed since the change was shown is left as it is, said, and the change goes",
              len(updated) == 2 and AF.waiting() == [] and "changed since" in said[-1], said[-1])
        # ---- image occlusion ----
        boxes = [{"left": 0.05, "top": 0.1, "width": 0.25, "height": 0.08, "label": "Superior <b>vena</b> cava"},
                 {"left": 0.7, "top": 0.1, "width": 0.25, "height": 0.08, "label": "Pulmonary trunk"}, {"left": 0.1, "top": 0.5, "width": 0.2, "height": 0.1}]
        e10, badbox = call("propose_occlusion", {"deck": "Other", "file": loop, "boxes": boxes + [{"left": 0.9, "top": 0.9, "width": 0.5, "height": 0.5}]})
        e11, notpic = call("propose_occlusion", {"deck": "Other", "file": murmur, "boxes": boxes})
        _e, w7 = call("propose_occlusion", {"deck": "Other", "file": loop, "header": "Heart, anterior", "boxes": boxes, "tags": ["anat"], "extra": "<i>From lab 3</i>"})
        check("ai occlusion: a picture and its boxes as fractions inside it; a box that leaves the picture, or a sound, is said; it waits with Look",
              e10 and "fraction of the picture" in badbox and e11 and "is a picture" in notpic and not _e
              and w7["what"] == "Heart, anterior · 3 boxes, 3 cards in image occlusion" and AF.tab_view()["waiting"][0]["look"], (badbox, w7))
        wid = w7["waiting"]
        press(f"look:{wid}")
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        check("board: opened, every box is drawn on the picture where it would sit, numbered, each label (escaped) with a × to leave it out",
              'style="left:5.00%;top:10.00%;width:25.00%;height:8.00%">1</i>' in html and "1 · Superior &lt;b&gt;vena&lt;/b&gt; cava" in html and "3 · no label" in html
              and all(f"duecrew:aiapp:dropbox:{wid}:{i}" in html for i in (0, 1, 2)), html[html.find("ai-io"):][:600])
        press(f"dropbox:{wid}:2")
        del added[:], wrote[:]
        press(f"yes:{wid}")
        check("ai occlusion: Yes makes one note of Anki's own image occlusion type, a card a box left in, its labels on the back, tagged from-ai, one undo step",
              wrote == [("pv loop_1.png", 48)] and len(added) == 1
              and added[0][0]["Occlusion"] == "{{c1::image-occlusion:rect:left=.05:top=.1:width=.25:height=.08:oi=1}}<br>{{c2::image-occlusion:rect:left=.7:top=.1:width=.25:height=.08:oi=1}}<br>"
              and added[0][0]["Image"] == '<img src="in-pv loop_1.png">' and added[0][0]["Header"] == "Heart, anterior"
              and added[0][0]["Back Extra"] == "<i>From lab 3</i><br>1. Superior &lt;b&gt;vena&lt;/b&gt; cava<br>2. Pulmonary trunk"
              and added[0][1] == ["anat", "from-ai"] and col.undo_steps[-1][0] == "Due Crew: image occlusion from your AI app" and AF.waiting() == [], added)
        # ---- the review of 3.11.6 to 3.11.8 (22 Dec 2026) ----
        was = dict(mine)
        asks = {"they_asked": "please fix the wording here"}
        mine["Front"] = 'A <img alt="the loop" src="a.png"> of {{c1::Henle}} and {{c2::sodium}} &amp; water [sound:loop.mp3]'
        inside = [call("propose_edit", dict(asks, card=1000, field="Front", find=a, replace=b))
                  for a, b in (("the loop", 'x" onerror="go()'), ("loop", "img onerror=go()"), ("amp", "lt"), ("a.png", "http://x.test/a.png"))]
        lost = call("propose_edit", dict(asks, card=1000, field="Front", find="{{c2::sodium}}", replace="sodium"))
        renum = call("propose_edit", dict(asks, card=1000, field="Front", find="{{c2::sodium}}", replace="{{c2::salt}}"))
        check("ai edit: words inside a tag, a sound's name or an entity can't be reworded into markup; a cloze number can't be lost (its card would go blank), "
              "its words may change", all(e for e, _w in inside) and lost[0] and "cloze c2" in lost[1] and not renum[0] and len(AF.waiting()) == 1, (inside, lost, renum))
        press("no:" + str(renum[1]["waiting"]))
        mine["Front"] = "word " * 200 + "the kidney keeps sodium" + " tail" * 200
        far = call("propose_edit", dict(asks, card=1000, field="Front", find="keeps sodium", replace="loses sodium"))[1]
        o = AF.tab_view()["waiting"][-1]["open"]
        press(f"no:{far['waiting']}")
        mine["Front"] = "plain words"
        bold = call("propose_edit", dict(asks, card=1000, field="Front", find="words", replace="<b>words</b>"))[1]
        o2 = AF.tab_view()["waiting"][-1]["open"]
        press(f"no:{bold['waiting']}")
        check("ai edit: a change deep in a long field is what before and after show, not the field's first lines; one to the formatting alone shows it",
              "keeps sodium" in o["before"] and "loses sodium" in o["after"] and len(o["after"]) < 400 and o["after"].startswith("…")
              and (o2["before"], o2["after"]) == ("plain words", "plain <b>words</b>"), (o, o2))
        mine.clear()
        mine.update(was)
        # ---- Yes to all is what waited when it was asked ----
        real_confirm, held = sheets.confirm, []
        sheets.confirm = lambda title, text, yes, then, **k: held.append((title, text, then))
        call("propose_tags", {"cards": [1000], "add": ["r1"]})
        call("propose_tags", {"cards": [1000], "add": ["r2"]})
        press("yesall")
        late = call("propose_tags", {"cards": [1000], "add": ["r3"]})[1]
        held[0][2]()
        check("ai: Yes to all does what waited when I was asked; a change that came while the question was up waits for its own",
              held[0][0] == "Yes to all 2?" and [str(w["id"]) for w in AF.waiting()] == [str(late["waiting"])], (held[0][0], AF.waiting()))
        press(f"no:{late['waiting']}")
        for n in ("Plan A", "Plan B"):
            AF._propose("plan", n, "", doc={"units": []}, name=n)
        call("propose_tags", {"cards": [1000], "add": ["r4"]})
        call("propose_tags", {"cards": [1000], "add": ["r5"]})
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        press("yesall")
        two_plans = [w["title"] for w in AF.waiting() if w["id"] not in AF.in_all()]
        for w in list(AF.waiting()):
            press(f"no:{w['id']}")
        AF._propose("plan", "Plan A", "", doc={"units": []}, name="Plan A")
        alone = len(AF.in_all())
        sheets.confirm = real_confirm
        check("ai: two whole plans waiting are options: Yes to all leaves each its own yes and says so; one plan alone is in it",
              two_plans == ["Plan A", "Plan B"] and "Yes to all 2<" in html and "Each plan waits" in held[1][1] and alone == 1, (two_plans, held[1], alone))
        # ---- a plan being made is known to this session alone ----
        from due_crew.planner import flow as PFl
        wp, ends, real_mk = AF.waiting()[0], [], (PFl.StartOps.make, F._signed_in)
        F._signed_in = lambda: True
        PFl.StartOps.make = lambda self, owner, name, doc, done, pid=None: ends.append(done)
        try:
            press(f"yes:{wp['id']}")
            press(f"yes:{wp['id']}")
            pressed = len(ends)
            AF._save()
            kept = open(AF._path()).read()
            _state["ai_making"] = None  # Anki closed before it came back
            press(f"yes:{wp['id']}")
        finally:
            PFl.StartOps.make, F._signed_in = real_mk
        check("ai: a plan being made isn't made twice, and an Anki closed meanwhile leaves it answerable", pressed == 1 and len(ends) == 2 and "busy" not in kept, (pressed, len(ends)))
        press(f"no:{wp['id']}")
        _state["ai_making"] = None
        # ---- the rest ----
        real_lec = AF.lectures
        AF.lectures = lambda: [{"name": str(i)} for i in range(AF.LECTURES_MAX)]
        full = call("propose_lecture", {"name": "One more", "date": (TODAY + datetime.timedelta(days=2)).isoformat(), "cards": [1000]})
        AF.lectures = real_lec
        check("ai: a lecture past the most is refused, never an earlier one dropped", full[0] and "scheduled already" in full[1], full)
        looked, real_real = [], AM.os.path.realpath
        AM.os.path.realpath = lambda p, **k: looked.append(p) or real_real(p, **k)
        try:
            share = [why(x) for x in (r"\\evil.example\share\a.png", "//evil.example/share/a.png", r"/\evil.example\a.png")]
        finally:
            AM.os.path.realpath = real_real
        check("ai media: a path on another computer is refused before anything looks at it", all("not on another" in x for x in share) and looked == [], (share, looked))
        call("propose_cards", {"deck": "Other", "note_type": "Basic", "notes": [{"fields": {"Front": "Which way?", "Back": "To the <right>\n & up"}}]})
        wl = AF.waiting()[-1]
        press(f"look:{wl['id']}")
        html = board.ai_html(dict(AF.tab_view(), on=True, running=True))
        check("board: Look shows a new card's other fields too, escaped: the answer is what the yes is about",
              "Which way?" in html and AF.tab_view()["waiting"][-1]["open"]["items"][0]["rest"].startswith("To the")
              and "up</span>" in html and "<right>" not in html, AF.tab_view()["waiting"][-1]["open"])
        press(f"no:{wl['id']}")
        # ---- the AI is told how ----
        sh = M.start_here({"numbers": True, "cards": True, "changes": True})
        desc = {t["name"]: t["description"] for t in M.TOOLS}
        props = {t["name"]: t["inputSchema"]["properties"] for t in M.TOOLS}
        check("ai: the app is told how, where it reads: start_here has media_how, edit_how and occlusion_how and a job for each; each tool says its own rule "
              "(a path not an address; a reword only when asked; fractions, and look before placing); the briefing names all three",
              all(w in sh["media_how"] for w in ("whole path", "web address", "says yes", "5 MB", "can't write files"))
              and all(w in sh["edit_how"] for w in ("ONLY when the person asked", "they_asked", "its own yes", "ask first"))
              and all(w in sh["occlusion_how"] for w in ("fraction", "top left corner", "instead of guessing"))
              and sum(1 for r in sh["recipes"] if "propose_edit" in " ".join(r["steps"]) or "propose_occlusion" in " ".join(r["steps"])) == 2
              and "media" in props["propose_cards"]["notes"]["items"]["properties"] and "media" in props["propose_lecture"]["notes"]["items"]["properties"]
              and "ONLY" in desc["propose_edit"] and "they_asked" in props["propose_edit"] and "fractions" in desc["propose_occlusion"]
              and all(n in M.briefing() for n in ("propose_edit", "propose_occlusion", "only when they asked"))
              and M.FILES_MAX == AM.FILES_MAX and M.FILE_MB * 1000000 == AM.FILE_BYTES and M.BOXES_MAX == AM.BOXES_MAX)
    finally:
        (F._after_change, mw.col, AF.tooltip, AF.app.swap, AF._path, sheets.confirm, st, was) = saved
        for k, x in st.items():
            _state[k] = x
        mw.addonManager.getConfig, mw.addonManager.writeConfig = was
        AF.app._CFG["text"] = None


def test_exam_readiness_v3118():
    """3.11.8 (mock "Due Crew next four"): Insights' exam box as three counts of the cards the exam covers: solid,
    slipping, not seen; what to do about each (its weakest topics went the same week:
    Not sticking yet says that). Pure in ready.py, drawn by board._ins_ready.
    Mine alone, never sent; never a score."""
    from due_crew import ready as R, views
    check("ready: started cards are solid or slipping, the rest not seen; without FSRS nothing is called slipping",
          R.counts(2140, 310, 387) == {"of": 2527, "solid": 1830, "slip": 310, "unseen": 387, "checked": True}
          and R.counts(2140, 310, 387, checked=False) == {"of": 2527, "solid": 2140, "slip": 0, "unseen": 387, "checked": False}
          and R.counts(5, 9, 0)["slip"] == 5)
    check("ready: at my pace (the cards I started in 28 days), the day the not-seen ones are all seen, and how many are left on "
          "the exam's day; nothing said with no pace or nothing left",
          R.seen_by(387, 672, "2026-12-16", "2027-01-08") == {"pace": 24.0, "by": "2027-01-02", "late": 0}
          and R.seen_by(387, 280, "2026-12-16", "2027-01-08") == {"pace": 10.0, "by": "2027-01-24", "late": 157}
          and R.seen_by(387, 0, "2026-12-16", "2027-01-08") == {} and R.seen_by(0, 50, "2026-12-16", "2027-01-08") == {}
          and R.seen_by(5, 50, "x", "y") == {})
    check("ready: about how long the slipping ones take, from my seconds a card", R.minutes(310, 8700) == 45 and R.minutes(310, None) == 0)
    check("ready: no topics of its own (Not sticking yet names them)", not hasattr(R, "topics"))
    bad = '<img src=x onerror=1>"'
    v = {"target": 90, "did": 20, "aim": {"day": "2027-01-08", "name": "Your exam", "in": 23, "scoped": False, "kind": "exam", "checked": True},
         "hero": list(range(310)),
         "ready": {"of": 2527, "solid": 1830, "slip": 310, "unseen": 387, "checked": True, "mins": 45,
                   "by": {"pace": 24.0, "by": "2027-01-02", "late": 0},
                   "topics": [{"name": bad, "n": 412, "solid": 292, "slip": 96, "unseen": 24, "cids": [1]}]}}
    html = board._insights_html(20, v)
    check("board: the exam box says the three counts, a bar of them, Study for the slipping ones (the box's own deck) and when the "
          "not-seen ones are seen at my pace; no topics under it, whatever the view carries",
          "<b>1,830</b> of 2,527 solid" in html and "class=\"rk\"" not in html  # (3.11.8: the key under the bar went)
          and "duecrew:insstudy:20:h" in html and "duecrew:insbrowse:20:h" in html and "About 45 min." in html
          and "At your pace, all seen by" in html and "2 Jan" in html and "duecrew:insstudy:20:r" not in html
          and "&lt;img" not in html and "onerror" not in html and "Weakest" not in html and "Study 96" not in html
          and 'class="ihero irdy"' in html and "Study 310 early" not in html, html[:1500])
    late = dict(v, hero=[], ready={"of": 900, "solid": 610, "slip": 0, "unseen": 290, "checked": True,
                                   "by": {"pace": 12.0, "by": "2027-02-01", "late": 206}})
    h2 = board._insights_html(20, late)
    off = dict(v, hero=[], fsrs_on=False, aim=dict(v["aim"], checked=False),
               ready={"of": 900, "solid": 610, "slip": 0, "unseen": 290, "checked": False})
    h3 = board._insights_html(20, off)
    check("board: nothing slipping, no Study and no empty count; behind my pace, it says how many are still not seen on the day; "
          "without FSRS it says seen and not seen, and why there's no more",
          "insstudy:20:h" not in h2 and "slipping" not in h2 and "At your pace, 206 still not seen on the day." in h2
          and "<b>610</b> of 900 seen" in h3 and "solid" not in h3 and "With FSRS on in Anki" in h3, (h2[:600], h3[:600]))
    old = board._insights_html(20, dict(v, ready=None))
    week = board._insights_html(20, dict(v, aim={"day": "2026-12-23", "name": "", "in": 7}))
    check("board: with no date to aim at the box is as it was (the week's cards, Browse), and a view with no counts draws the old box; "
          "the view's shape has both keys; no word of a score, a grade or a rank anywhere in it",
          "irdy" not in old and "Study 310 early" in old and "irdy" not in week and "ready" in views.INSIGHTS and "_ready" in views.INSIGHTS
          and not any(w in (html + h2 + h3).lower() for w in ("score", "grade", "rank", "predict")), old[:400])


def test_start_here_v3118():
    """3.11.8 (mock "Due Crew next four"): a new person's board says Start here for their first two weeks: add a
    friend, a plan, connect an AI app, a row each with its way in (commands the board had), a tick once done; gone
    when all are done, on its ×, or when the two weeks are up. Nobody who had the board before gets it. Tools ›
    Due Crew › Your AI app… opens the tab."""
    import sys
    import due_crew as dc
    from aqt.deckbrowser import DeckBrowser
    from due_crew import ai_flow as AF, calm, views
    if "aqt.reviewer" not in sys.modules:
        sys.modules["aqt.reviewer"] = types.SimpleNamespace(Reviewer=type("Reviewer", (), {}))
    c = {"start": "2026-12-16"}
    none = {"friend": False, "plan": False, "ai": False}
    check("start: off unless a new account turned it on; a row a thing, done or not; a thing this Anki hasn't is no row",
          calm.start_view({}, none, "2026-12-16") is None and calm.start_view({"start": ""}, none, "2026-12-16") is None
          and calm.start_view(c, none, "2026-12-16") == {"rows": [{"key": "friend", "done": False}, {"key": "plan", "done": False}, {"key": "ai", "done": False}]}
          and calm.start_view(c, {"friend": 1, "plan": 0}, "2026-12-20") == {"rows": [{"key": "friend", "done": True}, {"key": "plan", "done": False}]})
    check("start: over once every row is done, after two weeks, or with a day that isn't one",
          calm.start_view(c, {"friend": 1, "plan": 1, "ai": 1}, "2026-12-17") is None and calm.start_view(c, none, "2026-12-29") is not None
          and calm.start_view(c, none, "2026-12-30") is None and calm.start_view({"start": "soon"}, none, "2026-12-16") is None
          and calm.start_view(c, {}, "2026-12-16") is None)
    card = board.draw._start_card({"rows": [{"key": "friend", "done": True}, {"key": "plan", "done": False}, {"key": "ai", "done": False}]})
    check("board: Start here draws a row a thing in Settings' look: a tick and no link on what's done, its way in on what isn't "
          "(Friends, You › Plans, You › AI: commands the board had), and × to put it away; nothing to draw, nothing drawn",
          "Start here" in card and card.count('class="sh-row') == 3 and card.count("sh-t on") == 1 and "duecrew:friends" not in card
          and "duecrew:duetab:plans" in card and "duecrew:duetab:ai" in card and "duecrew:startx" in card
          and board.draw._start_card({"rows": []}) == "" and board.draw._start_card(None) == ""
          and "start" in views.CHECKS and views.start_wrong({"rows": "x"}), card)
    data = {"entries": [], "labels": [(TODAY - datetime.timedelta(days=i)).isoformat() for i in range(8)],
            "tomorrow": (TODAY + datetime.timedelta(days=1)).isoformat(), "pending": [], "decks": {}, "my_friends": []}
    whole = board.render(data, {"period": "today"}, 0, start={"rows": [{"key": "friend", "done": False}]})
    plain = board.render(data, {"period": "today"}, 0)
    check("board: the card sits in the board's sheet, above the crew; without a view the board is as it was",
          'class="dc-start"' in whole and "duecrew:friends" in whole.split('class="dc-start"')[1][:900] and 'class="dc-start"' not in plain)
    conf = {"start": "2026-12-16"}
    saved = (dc.cfg, dc.save_cfg, dc._swap)
    went = []
    try:
        dc.cfg = lambda: conf
        dc.save_cfg = lambda x, **k: went.append("save")
        dc._swap = lambda *a, **k: went.append("swap")
        dc._on_js(False, as_board("duecrew:startx"), DeckBrowser())
        check("start: × puts it away for good (saved, the board drawn again)", conf["start"] == "" and went == ["save", "swap"], (conf, went))
    finally:
        dc.cfg, dc.save_cfg, dc._swap = saved
    src = __import__("srcs").due_src("__init__.py")
    check("start: a new account's board starts with it, beside the calm board; someone signing back in gets neither; the Tools "
          "menu has Your AI app…, which opens the You bubble on AI",
          'c["start"] = errs.today()' in src.split("if dlg.joined:")[1].split("else:")[0]
          and '(_later("Your AI app…"), open_ai, "see.ai")' in src and callable(AF.open_tab) and 'c["due_tab"] = "ai"' in __import__("srcs").due_src("ai_flow.py"))


def test_warm_only_where_used_v3118():
    """3.11.8, Lighter startup (the maintainer's pick, option A): Insights is worked out ahead only where it was
    opened in the last two weeks (this computer's `ins_seen`). Anywhere else only the board's Reviews ahead line
    is worked out, in quiet steps, and only on the day's first launch; a plan on the line's deck keeps the
    warm-up it had (its forecast is Insights' own)."""
    from aqt import mw
    from due_crew import ahead_flow as AF, plan_flow as F, team_flow as TF
    from due_crew import app
    from due_crew.app import _state
    check("warm: used lately is Insights on screen here in the last 14 days; never, long ago or a day that isn't one is not",
          TF.used_lately({"ins_seen": "2026-12-16"}, "2026-12-16") and TF.used_lately({"ins_seen": "2026-12-03"}, "2026-12-16")
          and not TF.used_lately({"ins_seen": "2026-12-02"}, "2026-12-16") and not TF.used_lately({}, "2026-12-16")
          and not TF.used_lately({"ins_seen": "x"}, "2026-12-16") and TF.WARM_DAYS == 14)
    conf, pc, soon, lined, later, parts, viewed, hidden = {}, {}, [], [], [], [], [], [set()]
    v = {"climb": (3, 330.2), "days": [f"d{k}" for k in range(40)], "past": [250] * 7, "cause": 1}
    decks = [{"did": 10, "name": "Spanish", "pid": None}, {"did": 20, "name": "French", "pid": None}]
    col = types.SimpleNamespace(decks=types.SimpleNamespace(get=lambda did, default=True: {"id": did}))
    from due_crew import board as B
    saved = (F._today, F._pcfg, F._psave, mw.col, AF.cfg, TF.cfg, TF.save_cfg, AF.app.swap, TF.you_decks, AF.deck_view, AF.day_steps, TF._deck_sql,
             TF.insights_soon, TF._later, TF.ASYNC, TF._plan, B.hidden_tabs, getattr(mw, "state", None),
             {k: _state.get(k) for k in ("ahead_line", "board_shown", "entries", "ins_warm", "ins_job", "line_job", "ahead_warm")})
    F._today, F._pcfg, F._psave = (lambda: "2026-12-16"), (lambda: pc), (lambda d: None)
    mw.col = col
    AF.cfg = TF.cfg = lambda: conf
    TF.save_cfg = lambda c, **k: None
    AF.app.swap = lambda c=None, **k: None
    TF.you_decks, TF._deck_sql = (lambda: decks), (lambda c, did: "0")

    def day(c, did, deck, today):
        parts.append(did)
        yield
    AF.day_steps = day
    AF.deck_view = lambda *a, **k: (viewed.append(a[1]), v)[1]
    TF.insights_soon = lambda did, pid=None, exam="", quiet=False: soon.append((did, pid, quiet)) or {}
    TF._later = lambda fn, ms=0: later.append((fn, ms))
    TF._plan = lambda pid: {"id": pid}
    B.hidden_tabs = lambda c: hidden[0]
    TF.ASYNC = True
    whole = os.environ.pop(TF.WHOLE, None)  # the suite's stand-in for Anki works Insights out whole: here, as Anki does
    real_line = TF.warm_line

    def run():
        n = 0
        while later and n < 20:
            fn, _ms = later.pop(0)
            fn()
            n += 1
    try:
        _state.update(ahead_line=None, board_shown=True, entries=[], ins_job=None, line_job=None, ahead_warm=None)
        TF.warm_line = lambda d: lined.append(d["did"])
        conf.update(ins_seen="2026-12-10", ins_deck=20)
        TF.warm()
        conf["ins_seen"] = "2026-11-01"
        TF.warm()
        conf.pop("ins_seen")
        TF.warm()
        conf["ins_seen"] = "2026-12-16"
        hidden[0] = {"insights"}
        TF.warm()
        check("warm: opened lately, Insights is worked out ahead as before (the deck picked, quietly); not lately, never, or with the "
              "tab hidden, only the line's deck's forecast is",
              soon == [(20, None, True)] and lined == [10, 10, 10], (soon, lined))
        hidden[0] = set()
        conf["ins_seen"] = "2026-11-01"
        decks[0]["pid"] = "pI"
        TF.warm()
        decks[0]["pid"] = None
        check("warm: a plan on the line's deck: its Insights, with the plan, as before (its forecast has the plan's dates)",
              soon[-1] == (10, "pI", True) and len(lined) == 3, soon)
        TF.warm_line = real_line
        # the line alone, in steps
        _state["ins_warm"] = {"gen": app.generation, "till": time.time() + 60}
        AF.check()
        TF.warm()
        waiting = (len(later), list(parts), list(viewed), _state["ahead_line"])
        mw.state = "review"
        later.pop(0)[0]()
        held = (list(parts), later[0][1] if later else None)
        mw.state = "deckBrowser"
        run()
        line = AF.board_line({}) or {}
        check("warm: the line alone: nothing read till its turn, never while a card is on screen (it asks again in 3 s); then the "
              "log, a turn of the screen, the forecast, and the line that was waiting for it, kept for the day, the forecast read once",
              waiting == (1, [], [], None) and held == ([], 3000) and parts == [10] and viewed == [10] and line.get("n") == 330
              and pc["ahead_line_day"]["line"]["n"] == 330 and "ins_warm" not in _state and _state.get("line_job") is None
              and not _state.get("ahead_warm"), (waiting, held, parts, viewed, line))
        _state["ahead_line"] = None
        TF.warm()
        check("warm: later launches that day: the line is kept, so nothing is started and nothing read",
              later == [] and parts == [10] and viewed == [10] and _state.get("line_job") is None, (later, parts))
        saw = []
        TF.save_cfg = lambda c, **k: saw.append(c.get("ins_seen"))
        TF.you_view(conf)
        TF.you_view(conf)
        check("warm: Insights drawn marks the day on this computer, once a day", saw == ["2026-12-16"] and conf["ins_seen"] == "2026-12-16", saw)
    finally:
        TF.warm_line = real_line
        if whole is not None:
            os.environ[TF.WHOLE] = whole
        (F._today, F._pcfg, F._psave, mw.col, AF.cfg, TF.cfg, TF.save_cfg, AF.app.swap, TF.you_decks, AF.deck_view, AF.day_steps, TF._deck_sql,
         TF.insights_soon, TF._later, TF.ASYNC, TF._plan, B.hidden_tabs, st_mw, st) = saved
        mw.state = st_mw
        for k, x in st.items():
            if x is None and k in ("ins_warm", "line_job", "ahead_warm"):
                _state.pop(k, None)
            else:
                _state[k] = x


def test_slimmer_v3118():
    """3.11.8, the cut list: Reviews ahead's chart opens and folds on the same screen, by deck, and the
    board's own line opens it; no view carries what was cut; Settings' rows that went are found by a word;
    Pip Party's slow but right cards are worked out by gamenight itself (habits.py went)."""
    import due_crew as dc
    from aqt.deckbrowser import DeckBrowser
    from due_crew import gamenight as G, plans as P, team as T, team_flow as TF, views
    from due_crew.app import _state
    conf, swaps = {}, []
    saved = (TF.app.swap, TF.cfg, TF.save_cfg, _state.get("ahead_open"))
    TF.app.swap, TF.cfg, TF.save_cfg = (lambda *a, **k: swaps.append(1)), (lambda: conf), (lambda c, **k: None)
    try:
        _state["ahead_open"] = {}
        dc._on_js(False, as_board("duecrew:insaheadsee:10:1"), DeckBrowser())
        opened = dict(_state["ahead_open"])
        dc._on_js(False, as_board("duecrew:insaheadsee:10:0"), DeckBrowser())
        check("ahead: See six weeks opens that deck's chart, Hide the chart folds it; each a redraw",
              opened == {10: True} and not _state["ahead_open"].get(10) and len(swaps) == 2, (opened, _state["ahead_open"], swaps))
        for bad in ("insaheadsee:x:1", "insaheadsee:10:2", "insaheadsee:10"):
            dc._on_js(False, as_board("duecrew:" + bad), DeckBrowser())
        check("ahead: not a deck, or not open or shut: nothing", len(swaps) == 2 and not _state["ahead_open"].get(10), _state["ahead_open"])
        dc._on_js(False, as_board("duecrew:youins:20"), DeckBrowser())
        check("ahead: the board's own line (See ahead) opens Insights with the chart already open",
              _state["ahead_open"].get(20) is True and conf.get("due_tab") == "insights", (_state["ahead_open"], conf))
    finally:
        TF.app.swap, TF.cfg, TF.save_cfg, _state["ahead_open"] = saved
        _state["ahead_open"] = _state["ahead_open"] or {}
    check("cut: Insights' view has no key for the lines that went, and nothing works them out",
          not {"behind", "fsrs", "hard", "pid"} & set(views.INSIGHTS) and "ahead_open" in views.INSIGHTS
          and not any(hasattr(T, f) for f in ("fsrs_gap", "hard_habit")) and not any(hasattr(P, f) for f in ("export_notes", "export_plan_lines")))
    # (revlog id in ms, card, ease, time): a usual of 4 s, the last one slow (8 s), wrong, too slow, or before the week
    day = 86400000
    past = lambda c: [(day * k + c, c, 3, 4000) for k in range(1, 4)]  # noqa: E731
    rows = sorted(past(1) + [(day * 50 + 1, 1, 3, 8000)] + past(2) + [(day * 50 + 2, 2, 1, 8000)] + past(3) + [(day * 50 + 3, 3, 3, 40000)]
                  + past(4) + [(day * 20 + 4, 4, 3, 8000)] + [(day * 50 + 5, 5, 3, 9000)] + past(6) + [(day * 50 + 6, 6, 4, 10000)])
    check("party: slow but right: its last answer right this week and 1.5 to 3 times the card's usual, slowest first; not one wrong, "
          "one left open, one from before, or one with no usual yet", G.slow_right(rows, day * 45) == [6, 1], G.slow_right(rows, day * 45))


def test_past_you_v3118():
    """3.11.8, Past you: a row under mine from my own log, the same day a month or a year ago, as far from my last
    exam, or in my first week. By itself only while I'm the whole crew; never sorted, never sent; a day off says so."""
    import sqlite3
    import due_crew as dc
    from aqt.deckbrowser import DeckBrowser
    from due_crew import past, settings_model as SM, views
    from due_crew.stats import StatsQueries
    D = datetime.date
    check("past: the same date a month and a year back (a short month's last day when it has no such date)",
          past._months_back(D(2026, 3, 31), 1) == D(2026, 2, 28) and past._months_back(D(2026, 1, 15), 1) == D(2025, 12, 15)
          and past._months_back(D(2028, 2, 29), 12) == D(2027, 2, 28) and past._months_back(D(2026, 12, 31), 1) == D(2026, 11, 30))
    got = past.days(D(2026, 12, 22), D(2025, 11, 5), "2027-01-10", "2026-10-20")
    check("past: last block is as many days before the last exam as today is before this one; the first week is the same weekday in it",
          got == {"month": D(2026, 11, 22), "year": D(2025, 12, 22), "block": D(2026, 10, 1), "first": D(2025, 11, 11)}, got)
    check("past: only the times the log reaches, no last block without both exams or once this one's passed, no first week inside it",
          past.days(D(2026, 12, 22), D(2026, 12, 10), "2027-01-10") == {"first": D(2026, 12, 15)}
          and past.days(D(2026, 12, 22), D(2026, 12, 18)) == {} and past.days(D(2026, 12, 22), None) == {}
          and "block" not in past.days(D(2026, 12, 22), D(2025, 1, 1), "2026-12-01", "2026-10-20"))
    have = {"month": 1, "year": 1, "first": 1}
    check("past: by itself while I'm the whole crew, the furthest back; gone once someone joins, unless picked; off is off",
          past.pick(None, have, True) == "year" and past.pick("auto", {"first": 1}, True) == "first" and past.pick("auto", have, False) is None
          and past.pick("month", have, False) == "month" and past.pick("off", have, True) is None and past.pick("block", have, True) is None)
    # a log: a year ago 4 answers (one Again, one a Set Due Date), the day before it 1, nothing a month ago
    today = D(2026, 12, 23)  # a Wednesday
    conn = sqlite3.connect(":memory:")
    fakes.make_collection(conn)
    q = StatsQueries(fakes.FakeCol(conn, fakes.day_cutoff_for(today)))
    y = (today - D(2025, 12, 23)).days
    lo, hi = q.day_bounds_ms(y)
    for i, (rid, ease, kind) in enumerate(((lo, 3, 1), (lo + 1000, 1, 1), (hi - 1, 3, 1), (lo + 2000, 4, 0), (lo + 3000, 0, 4),
                                           (hi, 3, 1), (lo - 1, 3, 1), (q.day_bounds_ms(400)[0] + 5, 3, 1))):
        conn.execute("INSERT INTO revlog (id, ease, time, type, cid) VALUES (?, ?, 60000, ?, ?)", (rid, ease, kind, i))
    r = past.row(q, {}, "today", True)
    check("past: that day's answers, minutes and % right, by its own Anki day to the edge; a Set Due Date is no answer",
          r == {"when": "year", "day": "2025-12-23", "week": False, "reviews": 4, "time_ms": 240000, "retention": 75.0}, r)
    wk = past.row(q, {"past_you": "year"}, "week", False)
    check("past: in the week, the days then that match this week's so far (Monday to today: three)", wk["reviews"] == 5 and wk["week"], wk)
    off = past.row(q, {"past_you": "month"}, "today", False)
    check("past: a day off is a row of its own; nothing in show-up mode, on Decks or Squads, off, or with friends and nothing picked",
          off["reviews"] == 0 and off["retention"] is None and past.row(q, {"show_up": True}, "today", True) is None
          and past.row(q, {}, "decks", True) is None and past.row(q, {"past_you": "off"}, "today", True) is None
          and past.row(q, {}, "today", False) is None and not views.past_wrong(r) and not views.past_wrong(off) and views.past_wrong({"when": 3}))
    labels = [(today - datetime.timedelta(days=i)).isoformat() for i in range(8)]

    def person(uid, name, n, you=False):
        return {"user_id": uid, "name": name, "you": you, "me": you, "paused": False, "last_updated": "", "emoji": "",
                "days": {labels[0]: {"reviews": n, "studyTimeMs": 60000, "accuracy": 90.0, "streak": 2}}}
    crew = [person("a", "Ann", 900), person("m", "Me", 5, True), person("b", "Bo", 2)]
    data = {"entries": crew, "labels": labels, "tomorrow": "", "pending": [], "my_code": "ABCD12", "held": []}
    for sort in ("reviews", "time", "retention"):
        body = board.crew._table_html(data, {"sort": sort}, "today", past=dict(r, reviews=5000))
        rows = body.split("<tr")
        mine = next(i for i, x in enumerate(rows) if x.startswith(' class="you'))
        check(f"board: Past you sits under my row whatever the sort ({sort}), however big its numbers, with no profile and no cheer",
              rows[mine + 1].startswith(' class="past"') and body.count('class="past"') == 1 and "duecrew:profile" not in rows[mine + 1]
              and "cheer" not in rows[mine + 1] and "duecrew:pastx" in rows[mine + 1] and "You, a year ago" in rows[mine + 1])
    alone = dict(data, entries=[crew[1]])
    check("board: a day off says so, its Pip asleep; with Pip off there is none; alone, the invite is still there under it",
          "took the day off" in board.crew._past_html(off, {}) and "took the week off" in board.crew._past_html(dict(off, week=True), {})
          and "<svg" in board.crew._past_html(off, {}) and "<svg" not in board.crew._past_html(off, {"sev": False})
          and "Friends are better." in board.crew._table_html(alone, {}, "today", past=r) and "copyinvite" in board.crew._table_html(alone, {}, "today", past=r)
          and "Friends are better." not in board.crew._table_html(alone, {}, "today") and board.crew._past_html(None, {}) == "")
    page = board.settings_html({"tab": "board", "signed_in": True, "past": {"have": ["month", "first"], "when": "month"}}, {})
    check("settings: Board has Past you with only the times this log reaches, the one drawn lit; a click is kept, Reset puts it back by itself",
          "set:past_you:month" in page and "set:past_you:first" in page and "set:past_you:off" in page and "set:past_you:year" not in page
          and 'class="on" aria-pressed="true" data-f="set:past_you:month"' in page
          and SM.change(["set", "past_you", "first"], {}) == {"past_you": "first"} and SM.change(["set", "past_you", "x"], {}) is None
          and SM.change(["setreset"], {})["past_you"] == "auto")
    conf, went = {"past_you": "year"}, []
    saved = (dc.cfg, dc.save_cfg, dc._swap)
    try:
        dc.cfg, dc.save_cfg, dc._swap = (lambda: conf), (lambda x, **k: went.append("save")), (lambda *a, **k: went.append("swap"))
        dc._on_js(False, as_board("duecrew:pastx"), DeckBrowser())
    finally:
        dc.cfg, dc.save_cfg, dc._swap = saved
    check("past: × puts it away (saved, the board drawn again)", conf["past_you"] == "off" and went == ["save", "swap"], (conf, went))
    from due_crew import account
    check("past: this computer's alone: not an account key, so nothing about it is sent", "past_you" not in account.ACCOUNT_KEYS)


def test_the_log_read_in_small_steps_v3118():
    """The speed review: what Insights reads of the log comes in steps a month long at most, with the same answers
    as one read; the track record starts after the forecast is up, from the log it read, never beside a card."""
    from aqt import mw
    from due_crew import ahead as A, ahead_flow as AF, app, plan_flow as F, runtime, team as T, team_flow as TF
    from due_crew.app import _state
    from .v382 import _sim_log
    rows, _first, now = _sim_log(days=230, pace=12, seed=5)
    conn = sqlite3.connect(":memory:")
    fakes.make_collection(conn)
    cut = fakes.day_cutoff_for(TODAY)
    conn.executemany("INSERT INTO revlog (id, ease, time, type, cid, lastIvl, ivl) VALUES (?,?,?,?,?,?,?)",
                     [((cut + (d - 1) * 86400 + 3600) * 1000 + n, e, 6000, ty, c, li, i)
                      for n, (d, c, e, i, li, ty) in enumerate(rows)])
    conn.executemany("INSERT INTO revlog (id, ease, time, type, cid, lastIvl, ivl) VALUES (?,3,6000,1,?,4,9)",
                     [((cut - 3600) * 1000 + n, c) for n, c in enumerate(list(now)[:20])])  # and twenty today
    for c, (due, ivl) in now.items():
        fakes.add_card(conn, c, did=10, ctype=2, queue=2, ivl=ivl, due=1000 + due)
    col = fakes.FakeCol(conn, cut)
    col.sched.today = 1000
    col.decks = fakes.FakeDecks({10: "Spanish"})
    deck = TF._deck_sql(col, 10)
    reads, real_all = [], col.db.all

    def spy(sql, *args):
        if "lastIvl, type FROM revlog" in sql:
            reads.append(((args[2] - args[1]) / 86400000.0, (cut - args[1] / 1000) / 86400.0, (cut - args[2] / 1000) / 86400.0))
        return real_all(sql, *args)
    col.db.all = spy
    back = max(A.BACK) + A.LOOK + 1
    whole = [tuple(r) for r in real_all(
        f"SELECT -CAST((? - id / 1000) / 86400 AS INTEGER), cid, ease, ivl, lastIvl, type FROM revlog WHERE id >= ? "
        f"AND cid IN ({deck}) ORDER BY id", cut - 1, (cut - back * 86400) * 1000)]
    check("steps: the log a month at a time is the log read at once, in its order",
          runtime.whole(AF._log(col, deck, cut, back)) == whole and len(reads) == 7 and max(r[0] for r in reads) <= AF.READ_DAYS
          and all(a[2] == b[1] for a, b in zip(reads, reads[1:])) and reads[-1][2] == 0, reads)
    pc, later, bg = {}, [], []
    saved = (F._today, F._pcfg, F._psave, mw.col, AF.cfg, AF.app.swap, AF._bg, TF._later, TF.ASYNC, getattr(mw, "state", None),
             {k: _state.get(k) for k in ("ahead_day", "ahead_asked", "ahead_log")})
    env = os.environ.pop(TF.WHOLE, None)
    try:
        F._today, F._pcfg, F._psave = (lambda: TODAY.isoformat()), (lambda: pc), (lambda d: None)
        mw.col, AF.cfg, AF.app.swap = col, (lambda: {}), (lambda c=None, **k: None)
        AF._bg = lambda job, done=None: bg.append((job, done))
        TF._later = lambda fn, ms=0: later.append((fn, ms))
        today = AF._today()
        TF.ASYNC = False
        _state.update(ahead_day={}, ahead_asked=set(), ahead_log=None)
        one = AF.deck_view(col, 10, deck)
        check("steps: outside Anki's own run the track record is worked out at once, as before",
              len(bg) == 1 and later == [] and _state["ahead_log"] is None)
        first_one = bg.pop()[0]()
        TF.ASYNC, mw.state = True, "deckBrowser"
        _state.update(ahead_day={}, ahead_asked=set())
        n = 0
        for _ in AF.day_steps(col, 10, deck, today):
            n += 1
        reads[:] = []
        two = AF.deck_view(col, 10, deck)
        check("steps: the day's read stops between its parts, and the forecast after it is the same; the track record waits its turn",
              n >= 5 and two == one and reads == [] and bg == [] and [ms for _f, ms in later] == [AF.TRUST_AFTER], (n, reads, later))
        mw.state = "review"
        later.pop(0)[0]()
        held = (list(reads), [ms for _f, ms in later])
        mw.state = "deckBrowser"
        while later:
            later.pop(0)[0]()
        spans = [(r[1], r[2]) for r in reads]
        check("steps: a card on screen: it asks again in 3 s and reads nothing; then only what the forecast hadn't read (the "
              "months before, and today)", held == ([], [3000]) and spans[-1] == (1, 0) and all(b >= A.LOOK + 1 for _a, b in spans[:-1])
              and spans[0][0] == back and _state["ahead_log"] is None, (held, spans))
        check("steps: and the track record is the same one", len(bg) == 1 and bg.pop()[0]() == first_one and first_one is not None)
        _state.update(ahead_day={}, ahead_asked=set())
        AF.deck_view(col, 10, deck)
        app.generation += 1
        later.pop(0)[0]()
        app.generation -= 1
        check("steps: another profile meanwhile: it lets go", later == [] and bg == [])
    finally:
        (F._today, F._pcfg, F._psave, mw.col, AF.cfg, AF.app.swap, AF._bg, TF._later, TF.ASYNC, mw.state, st) = saved
        _state.update(st)
        if env is not None:
            os.environ[TF.WHOLE] = env
    tags = {c: [f"Sys::{'Cardio' if c % 3 else 'Renal'}::P{c % 5}", "Anki::x"] for c in range(300)}
    know = {c: (c % 7) / 7 for c in range(0, 300, 2)}
    n = 0
    g = T.subjects_steps(tags, know, set(tags))
    try:
        while True:
            next(g)
            n += 1
    except StopIteration as e:
        tiles, ways = e.value
    names = lambda ts: [(t["key"], t["n"], t["know"], [k["key"] for k in t.get("kids") or []]) for t in ts]  # noqa: E731
    same = T.subjects_by(tags, know, set(tags))
    check("steps: the topic map in steps is the topic map", n >= 2 and names(tiles) == names(same[0]) and tiles and ways == same[1], n)


def test_the_days_i_studied_v3118():
    """The speed review: the days with an answer, a look a day off the log, are the ones each answer's own date
    gives (3.10.4's rule), over clock changes, a midnight that's skipped, and any rollover."""
    import random
    from due_crew.stats.queries import StatsQueries

    def by_date(q, conn, days):
        cut = datetime.datetime.fromtimestamp(q._cutoff_s())
        today = (cut - datetime.timedelta(days=1)).date()
        got = conn.execute("SELECT DISTINCT date(id / 1000 - ?, 'unixepoch', 'localtime') FROM revlog WHERE ease > 0 AND id >= ? AND id < ?",
                           (cut.hour * 3600, 0 if days is None else q._day_end_s(days) * 1000, q._cutoff_s() * 1000))
        return {(today - datetime.date.fromisoformat(d)).days for d, in got}
    rnd, off, had = random.Random(8), [], os.environ.get("TZ")
    if not hasattr(time, "tzset"):
        return  # Windows: one clock a run
    try:
        for tz in ("UTC", "America/New_York", "Europe/Berlin", "Africa/Cairo", "America/Havana", "Australia/Lord_Howe"):
            os.environ["TZ"] = tz
            time.tzset()
            for roll in (0, 4):
                cut = int(time.mktime((2026, rnd.randint(1, 12), rnd.randint(1, 28), roll, 0, 0, 0, 0, -1)))
                conn = sqlite3.connect(":memory:")
                fakes.make_collection(conn)
                ids = {(cut - d * 86400 + rnd.randint(-4000, 4000)) * 1000 for d in range(420) if rnd.random() < .6}
                conn.executemany("INSERT INTO revlog (id, ease, time, type, cid, lastIvl, ivl) VALUES (?,?,1,1,1,1,1)",
                                 [(i, rnd.choice((0, 1, 3))) for i in ids])
                q = StatsQueries(fakes.FakeCol(conn, cut))
                off += [(tz, roll, n) for n in (None, 7, 365) if q.studied_days_ago(n) != by_date(q, conn, n)]
    finally:
        os.environ.pop("TZ", None)
        if had is not None:
            os.environ["TZ"] = had
        time.tzset()
    check("days studied: a look a day finds the same days as every answer's date, six zones, two rollovers", off == [], off)
    conn = sqlite3.connect(":memory:")
    fakes.make_collection(conn)
    check("days studied: an empty log has none", StatsQueries(fakes.FakeCol(conn, fakes.day_cutoff_for(TODAY))).studied_days_ago() == set())


def test_a_decks_tag_tree_v3118():
    """The speed review: a deck's tags counted once a level (each path's cards go up from the deepest): a card under
    two tags of one topic counts once, spellings of one path are one, and a leech is still one."""
    from due_crew import plans as P
    x = P.DeckIndex.__new__(P.DeckIndex)
    x.name, x.rel, x.spelled = "D", {"": 1}, {"": ""}
    rows = [(1, 1, 0, "a", "Sys::Cardio::HF Sys::Cardio::MI", 1), (2, 1, 0, "b", "sys::cardio::MI Leech", 2),
            (3, 1, 0, "c", "Sys", 3), (4, 1, 0, "d", "Other leech", 4), (5, 9, 0, "e", "Sys::Cardio", 5)]
    x._read_static(types.SimpleNamespace(db=types.SimpleNamespace(all=lambda q, *a: rows)), [1], "")
    tags, decks = x.tree()
    check("tag tree: each card once a path, one spelling a path, another deck's card left out",
          dict((p, n) for p, n in tags) == {"Sys": 3, "Sys::Cardio": 2, "Sys::Cardio::HF": 1, "Sys::Cardio::MI": 2, "Other": 1, "Leech": 2}
          and decks == [["D", 4]] and x.leech == {2, 4} and x.tag_cards("sys::cardio") == {1, 2}, (tags, decks, x.leech))


def test_one_look_v3118():
    """The consistency round: a main button, one beside it and a box are each drawn once; a cheer shows wherever a
    crewmate does; nothing with one choice is a switch; Find a setting still knows every row."""
    import re
    css = board._css({"theme": "light"})
    from due_crew.board import base
    look = base.control_css()
    check("one look: the board carries the one drawing of its buttons and boxes", look and look in css, look[:200])
    again = []
    for part in ("aitab", "crew", "closet", "due", "insights", "party", "plancards", "squads", "style", "settings"):
        src = open(os.path.join(REPO, "due_crew", "board", part + ".py"), encoding="utf-8").read()
        for s in [s for group in (base.MAIN_BUTTONS, base.SIDE_BUTTONS) for those in group.values() for s in those]:
            for rule in re.findall(r"#due-crew " + re.escape(s) + r"(?:, [^{]*)? \{+([^}]*)\}", src):
                if re.search(r"(?<![-\w])(background|border-radius|font-weight|padding)\s*:", rule):
                    again.append((part, s, rule.strip()[:80]))
    check("one look: no part draws a main button over again, it only places it", again == [], again)
    rows = [{"user_id": u, "name": n, "you": u == "me", "crew": u == "dre", "day": "2026-09-01", "reviews": 5, "time_ms": 60000,
             "retention": 90.0, "streak": 1} for u, n in (("me", "Me"), ("dre", "Dre"), ("zoe", "Zoe"))]
    view = {"state": "ok", "squads": [{"id": "abc", "name": "orca"}], "current": "abc", "name": "orca", "open": False,
            "founder_me": True, "rows": rows, "day": "2026-09-01", "yesterday": "2026-08-31", "people": 3, "studying": 0, "reviews": 15}
    html = board._squads_html(view, {})
    check("cheer: on a squad's table for my crew, never on me or a squadmate who isn't crew",
          "duecrew:cheerpick:dre" in html and "cheerpick:me" not in html and "cheerpick:zoe" not in html)
    labels = [(datetime.date(2026, 9, 1) - datetime.timedelta(days=i)).isoformat() for i in range(8)]
    base_row = {"paused": False, "quiet": False, "stale": False, "away": "", "studied_today": True, "last_updated": None, "accent": "", "look": []}
    days = board._presence_html([dict(base_row, user_id="dre", name="Dre", you=False), dict(base_row, user_id="me", name="Me", you=True)],
                                [], labels, [{"user_id": "dre", "days": {}}, {"user_id": "me", "days": {}}])
    check("cheer: on the days-only view too", "duecrew:cheerpick:dre" in days and "cheerpick:me" not in days)
    app_js = open(os.path.join(REPO, "site", "public", "app.js"), encoding="utf-8").read()
    check("cheer: duecrew.com's three tables take the same pill", app_js.count("cheerPill(") == 3 and app_js.count("withPill(") == 2)
    check("a switch with one choice isn't drawn; with two it is",
          board._st_seg("theme", [("light", "Light")], "light", "Theme") == "" and board._st_seg("theme", [("light", "Light"), ("dark", "Dark")], "light", "Theme").count("<button") == 2)
    drawn = board._settings_tab("board", {"signed_in": True}, {"accent": "green"}, pip=False)
    found = {x["f"] for x in board.settings_index({"signed_in": True}, {"accent": "green"})}
    rows = re.findall(r'<div class="st-row one"><span class="st-l">.*?data-f="(set:[^":]+)', drawn)
    lost = [f for f in rows if not any(x.startswith(f) for x in found)]
    check("Find a setting knows a row whose switch sits beside its words", rows and lost == [], (rows, lost))


def test_one_wording_v3118():
    """The consistency round: a length, a date and a clock are each written one way, and a thing has one name."""
    import re
    from due_crew import words
    from due_crew.board import draw
    check("a length: 45m, 1h 05m, and 2h where it's a choice",
          [words.length(m) for m in (0, 45, 60, 65, 135)] == ["0m", "45m", "1h 00m", "1h 05m", "2h 15m"]
          and [words.length(m, round_hours=True) for m in (45, 60, 65, 120)] == ["45m", "1h", "1h 05m", "2h"])
    now = time.mktime((2026, 9, 4, 18, 0, 0, 0, 0, -1))
    at = lambda d, h, m: time.mktime((2026, 9, d, h, m, 0, 0, 0, -1))  # noqa: E731
    check("a clock is 24 hours: today's, this week's with its day, then the date, day first",
          [draw._clock(at(4, 15, 10), now), draw._clock(at(4, 9, 5), now), draw._clock(at(1, 15, 10), now),
           draw._clock(time.mktime((2026, 8, 2, 9, 0, 0, 0, 0, -1)), now)] == ["15:10", "09:05", "Tue 15:10", "2 Aug"])
    check("dates: day first on the board", board._exam_text("2026-10-11", "2026-09-28") == "exam 11 Oct", board._exam_text("2026-10-11", "2026-09-28"))
    said = {en: t for c in ("es", "pt", "de", "fr") for en, t in words.catalog(c).items()}
    straight = [p for p in said if re.search(r"\w'\w|\w' ", p)]
    check("phrases: a curly apostrophe, never a straight one", straight == [], straight[:5])
    old = ("Open now", "Its own deck", "When I’m ready", "New token", "Delete Account", "Make Founder", "Your first fifteen minutes")
    left = [p for p in said if p.rstrip("…") in old]
    check("one name a thing: the older names are gone", left == [], left)
    webtabs = open(os.path.join(REPO, "due_crew", "planner", "webtabs.py"), encoding="utf-8").read()
    planface = open(os.path.join(REPO, "site", "public", "planface.js"), encoding="utf-8").read()
    modes = re.findall(r'"(daily|end|placed)", "([^"]+)"', webtabs)[:3]
    check("the plan's three ways to pace new cards read the same here and on duecrew.com",
          len(modes) == 3 and all(f'["{k}", "{v}"]' in planface for k, v in modes), modes)
    check("one way in to the AI app: its own older window is gone", not os.path.exists(os.path.join(REPO, "due_crew", "planner", "mcp_dialog.py")))


def test_the_cheer_icon_v3118():
    """Asked: the drawn popper is on whatever sends a cheer, never a party emoji in its place; the emoji a cheer
    carries is still that emoji. One drawing (icons.py), and duecrew.com's copies are it."""
    import re
    from due_crew import icons, room_model as rm, sharecard
    ic = icons.CHEER_IC
    app_js, cards_js = (open(os.path.join(REPO, "site", "public", f), encoding="utf-8").read() for f in ("app.js", "cards.js"))
    check("the cheer icon: one drawing, and duecrew.com's two copies are it",
          board.CHEER_IC is ic and "".join(re.findall(r"'([^']*)'", re.search(r"const CHEER_IC = (.*?);\n", app_js, re.S).group(1))) == ic
          and f"const CHEER = '{icons.still(ic, '%A%')}';" in cards_js and "currentColor" not in icons.still(ic, "#123456"))
    win = board.cheer_overlay_js({"uid": "dre", "name": "Dre", "emojis": ["\U0001F389", "\U0001F525"]})
    card = {"uid": "dre", "name": "Dre", "days": [], "you": False}
    them, me = board.profile_overlay_js(card), board.profile_overlay_js(dict(card, you=True))
    check("the cheer icon: on the Cheer window's Send and a crewmate's card, not on my own card",
          json.dumps(ic).replace("</", "<\\/") in win and "drawn(go, V.ic, say('Send'))" in win and "ic = " + json.dumps(ic) in them and 'ic = "";' in me)
    now = datetime.datetime.now(datetime.timezone.utc)
    room = {"start": now.isoformat().replace("+00:00", "Z"), "rounds": 4, "round": 25, "brk": 5, "host": "dre"}
    data = rm.widget_data(room, [], ("#6b3fb5", "#b89cf0"))
    done = board.room_html({"done": {"rounds": 4, "minutes": 115}})
    check("the cheer icon: on Cheer the room, at its break and once it's done",
          "pop.innerHTML = " + json.dumps(ic) in rm.widget_js("break", data) and f"{ic} Cheer the room</a>" in done, done[:300])
    loose = []
    for root, _dirs, files in os.walk(os.path.join(REPO, "due_crew")):
        for f in files:
            if not f.endswith((".py", ".js")):
                continue
            for i, line in enumerate(open(os.path.join(root, f), encoding="utf-8"), 1):
                if re.search(r"\U0001F389|&#127881;|U0001F389", line) and re.search(r"[Cc]heer", line) and re.search(r"_t\(|say\(|W\(|\.text\(", line):
                    loose.append((f, i, line.strip()[:90]))
    check("the cheer icon: no words about a cheer carry a party emoji in its place", loose == [], loose)
    yr = sharecard.year({"2026-03-02": [5, 60000]}, "2026", "2026-03-10", 7)
    for on, want in ((True, [ic]), (False, [])):
        ops = sharecard.draw("year", "story", yr, {"cheers": on}, "light", lambda s, px, w: len(s) * px * 0.5)[2]
        check(f"the cheer icon: on a shared picture's cheers line ({'on' if on else 'off'})", [o[1] for o in ops if o[0] == "icon"] == want)

import { beforeEach, describe, expect, it, vi } from "vitest";
import { WEEK, api, befriend, db, person } from "./helpers";

type P = Awaited<ReturnType<typeof person>>;
let sam: P, dre: P, nia: P;
const TODAY = "2026-09-26";

beforeEach(async () => {
  [sam, dre, nia] = await Promise.all(["sam", "dre", "nia"].map((u) => person(u)));
  await befriend(sam, dre);
  await befriend(dre, sam);
  await befriend(sam, nia);  // Nia hasn't added the maintainer back
});

const writes = async () => (await db().prepare("SELECT COUNT(*) AS n FROM weeks").first<number>("n"));

describe("GET /board", () => {
  it("me, my crew with their weeks, pending people by name only", async () => {
    await dre.call("POST", "/sync", { week: WEEK(TODAY, 42), profile: { emoji: "🐢" } });
    await nia.call("POST", "/sync", { week: WEEK(TODAY, 7) });
    await sam.call("POST", "/sync", { week: WEEK(TODAY, 100) });
    const b = (await sam.call("GET", "/board")).body;
    expect(b.me.uid).toBe("sam");
    expect(b.me.week.days[TODAY].reviews).toBe(100);
    expect(b.me.updatedAt).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/);
    const dreRow = b.friends.find((f: any) => f.uid === "dre");
    expect(dreRow).toMatchObject({ name: "Dre", emoji: "🐢", mutual: true });
    expect(dreRow.week.days[TODAY].reviews).toBe(42);
    expect(b.friends.find((f: any) => f.uid === "nia")).toEqual({ uid: "nia", name: "Nia", emoji: "", mutual: false });
    expect(b.cheers).toEqual([]);
    expect(b.knocks).toEqual([]);
    expect(b.decks).toBeUndefined();
  });

  it("cheers are delivered once, from the crew only, with the sender's real name", async () => {
    await dre.call("POST", "/cheers/sam", { emoji: "🎉", note: "go  go\ngo", luck: true, guid: "g1" });
    await db().prepare("INSERT INTO cheers (to_uid, from_uid, emoji, at) VALUES ('sam', 'nia', '🔥', 1)").run();
    const first = (await sam.call("GET", "/board")).body.cheers;
    expect(first).toHaveLength(1);
    expect(first[0]).toMatchObject({ from: "dre", name: "Dre", emoji: "🎉", note: "go go go", luck: true, guid: "g1" });
    expect((await sam.call("GET", "/board")).body.cheers).toEqual([]);
    expect(await db().prepare("SELECT COUNT(*) AS n FROM cheers").first("n")).toBe(0);  // the stray went too
  });

  it("a new cheer overwrites the last one from the same person, words and all", async () => {
    await dre.call("POST", "/cheers/sam", { emoji: "🎉", note: "first", guid: "g1" });
    await dre.call("POST", "/cheers/sam", { emoji: "🔥" });
    const c = (await sam.call("GET", "/board")).body.cheers;
    expect(c).toHaveLength(1);
    expect(c[0]).toMatchObject({ emoji: "🔥", note: "", guid: "", luck: false });
  });

  it("3.9.1: a cheer carries a doodle or a sign, and the next one without takes it away", async () => {
    const draw = { k: "draw", s: [[0, 10, 20, 30, 40], [3, 299, 169]] };
    expect((await dre.call("POST", "/cheers/sam", { emoji: "🎉", note: "go", doodle: draw })).status).toBe(200);
    let c = (await sam.call("GET", "/board")).body.cheers;
    expect(c[0]).toMatchObject({ emoji: "🎉", note: "go", doodle: draw });
    await dre.call("POST", "/cheers/sam", { emoji: "💪", doodle: { k: "sign", t: "  you've\ngot   this " } });
    c = (await sam.call("GET", "/board")).body.cheers;
    expect(c[0].doodle).toEqual({ k: "sign", t: "you've got this" });
    await dre.call("POST", "/cheers/sam", { emoji: "🎉", doodle: draw });
    await dre.call("POST", "/cheers/sam", { emoji: "🔥" });  // overwrites, drawing and all
    c = (await sam.call("GET", "/board")).body.cheers;
    expect(c[0].doodle).toBeUndefined();
  });

  it("3.9.1: a doodle is numbers on the pad, within its ceilings, and never on a tip or a good-luck line", async () => {
    const send = (doodle: unknown, extra = {}) => dre.call("POST", "/cheers/sam", { emoji: "🎉", doodle, ...extra });
    const many = Array.from({ length: 2001 }, (_, i) => [i % 300, i % 170]).flat();
    for (const bad of [
      { k: "draw", s: [] }, { k: "draw", s: [[16, 1, 1]] }, { k: "draw", s: [[0, 1]] }, { k: "draw", s: [[0, 301, 1]] },
      { k: "draw", s: [[0, 1, 171]] }, { k: "draw", s: [[0, 1.5, 1]] }, { k: "draw", s: [[0, -1, 1]] }, { k: "draw", s: [["0", 1, 1]] },
      { k: "draw", s: [[0, ...many]] }, { k: "draw", s: Array.from({ length: 201 }, () => [0, 1, 1]) },
      { k: "draw", s: [[0, 1, 1]], c: "#f00" }, { k: "sign", t: "" }, { k: "sign", t: "   " }, { k: "sign", t: 5 },
      { k: "sign", t: "x".repeat(97) }, { k: "pic", d: "data:" }, "draw", [],
    ]) expect((await send(bad)).status).toBe(400);
    expect((await send({ k: "sign", t: "hi" }, { guid: "g1" })).status).toBe(400);
    expect((await send({ k: "sign", t: "hi" }, { luck: true })).status).toBe(400);
    expect((await send({ k: "sign", t: "x".repeat(40) })).status).toBe(200);  // cut to 24
    expect((await sam.call("GET", "/board")).body.cheers[0].doodle.t).toBe("x".repeat(24));
    expect((await send({ k: "draw", s: [[2, ...many.slice(0, 4000)]] })).status).toBe(200);  // 2,000 points, the ceiling
    // every accent (pen >> 1: 0 mine, 1 black, 2 to 7 the six), thin or thick: pens 0 to 15
    expect((await send({ k: "draw", s: Array.from({ length: 16 }, (_, p) => [p, 1, 1]) })).status).toBe(200);
    expect((await sam.call("GET", "/board")).body.cheers[0].doodle.s.map((st: number[]) => st[0])).toEqual([...Array(16).keys()]);
    expect((await send(null)).status).toBe(200);
  });

  it("decks come along when asked, mine and my crew's only", async () => {
    const deck = { name: "Big Deck", sig: ["a", "b"], total: 100, seen: 40, mature: 10 };
    for (const p of [sam, dre, nia]) await p.call("POST", "/sync", { decks: [deck] });
    const b = (await sam.call("GET", "/board?decks=1")).body;
    expect(Object.keys(b.decks).sort()).toEqual(["dre", "sam"]);
    expect((await sam.call("GET", "/decks")).body.decks.dre[0]).toMatchObject({ name: "Big Deck", seen: 40 });
  });

  it("knocks ride the board", async () => {
    await db().prepare("INSERT INTO codes VALUES ('SAM123', 'sam')").run();
    const zed = await person("zed");
    await zed.call("POST", "/codes/SAM123/add");
    expect((await sam.call("GET", "/board")).body.knocks).toEqual([{ from: "zed", name: "Zed", emoji: "", squad: "" }]);
    await sam.call("PUT", "/friends/zed");  // adding back clears it
    expect((await sam.call("GET", "/board")).body.knocks).toEqual([]);
  });
});

describe("POST /sync", () => {
  it("an unchanged part is not written again", async () => {
    const body = { profile: { name: "Sammy", tz: -240, rollover: 4, clientVersion: "3.0.0" }, week: WEEK(TODAY),
                   decks: [], heatmap: { counts: { [TODAY]: 3 } } };
    const a = (await sam.call("POST", "/sync", body)).body.wrote;
    expect(a).toEqual({ profile: true, week: true, decks: true, heatmap: true });
    const stamp = await db().prepare("SELECT updated_at FROM weeks WHERE uid = 'sam'").first("updated_at");
    const b = (await sam.call("POST", "/sync", body)).body.wrote;
    expect(b).toEqual({ profile: false, week: false, decks: false, heatmap: false });
    expect(await db().prepare("SELECT updated_at FROM weeks WHERE uid = 'sam'").first("updated_at")).toBe(stamp);
    expect(await writes()).toBe(1);
  });

  it("null takes the heatmap down", async () => {
    await sam.call("POST", "/sync", { heatmap: { counts: { [TODAY]: 3 } } });
    expect((await sam.call("POST", "/sync", { heatmap: null })).body.wrote.heatmap).toBe(true);
    expect((await dre.call("GET", "/heatmap/sam")).body.counts).toBeNull();
  });

  it("a flagged card is its guid, deck and day: the text never reaches the server", async () => {
    const week = { ...WEEK(TODAY), tricky: [{ guid: "Ab3$kQ", text: "The capital of Kentucky is […]", deck: "Geo", at: TODAY }] };
    expect((await sam.call("POST", "/sync", { week })).status).toBe(200);
    const stored = await db().prepare("SELECT doc FROM weeks WHERE uid = 'sam'").first<string>("doc");
    expect(stored).not.toContain("Kentucky");
    expect(JSON.parse(stored!).tricky).toEqual([{ guid: "Ab3$kQ", deck: "Geo", at: TODAY }]);
  });

  it("an exam's set is topics and deck names, kept as sent (3.11.5)", async () => {
    const week = { ...WEEK(TODAY), examDate: TODAY, examSet: { tags: ["Cardio::Murmurs", "Renal"], decks: ["Block 3"] } };
    expect((await sam.call("POST", "/sync", { week })).status).toBe(200);
    const stored = JSON.parse((await db().prepare("SELECT doc FROM weeks WHERE uid = 'sam'").first<string>("doc"))!);
    expect(stored.examSet).toEqual({ tags: ["Cardio::Murmurs", "Renal"], decks: ["Block 3"] });
  });

  it("the week's shape is checked, and a bad part writes nothing at all", async () => {
    const bads = [
      { days: { nope: {} } },
      { days: { [TODAY]: { reviews: -1 } } },
      { days: { [TODAY]: { accuracy: 101 } } },
      { days: { [TODAY]: { status: "x".repeat(81) } } },
      { days: { [TODAY]: { secret: 1 } } },
      { examDate: "soon" },
      { examSet: { tags: new Array(21).fill("t") } },  // 3.11.5: twenty topics, ten decks
      { examSet: { decks: ["x".repeat(81)] } },
      { examSet: { cards: ["guid"] } },
      { awayFrom: TODAY },
      { tricky: new Array(13).fill({ guid: "g", at: TODAY }) },  // 3.11.0: twelve stay open (it was three)
      { tricky: [{ guid: "g", at: TODAY, to: "not a uid!" }] },
      { room: { host: "sam", start: "2026-09-26T18:00:00Z", rounds: 9, round: 25, brk: 5 } },
      { extra: true },
    ];
    for (const w of bads) {
      const r = await sam.call("POST", "/sync", { profile: { name: "Changed" }, week: { v: 1, ...w } });
      expect(r.status, JSON.stringify(w)).toBe(400);
    }
    expect(await db().prepare("SELECT name FROM users WHERE uid = 'sam'").first("name")).toBe("Sam");
    expect(await writes()).toBe(0);
  });

  it("a room and studying-now ride the week", async () => {
    const room = { host: "sam", start: "2026-09-26T18:00:00Z", rounds: 4, round: 25, brk: 5 };
    await sam.call("POST", "/sync", { week: { ...WEEK(TODAY), room, liveUntil: "2026-09-26T19:00:00Z" } });
    const w = (await dre.call("GET", "/board")).body.friends[0].week;
    expect(w.room).toEqual(room);
    expect(w.liveUntil).toBe("2026-09-26T19:00:00Z");
  });

  it("unknown parts are refused", async () => {
    expect((await sam.call("POST", "/sync", { friends: ["x"] })).status).toBe(400);
  });

  it("squad rows update, never insert, and say which squads I'm out of", async () => {
    const sq = (await sam.call("POST", "/squads", { name: "orca" })).body;
    const row = { name: "Sam", day: TODAY, reviews: 5, newCards: 2 };
    const a = (await sam.call("POST", "/sync", { squads: { row, ids: [sq.id, "f".repeat(24)] } })).body;
    expect(a.gone).toEqual(["f".repeat(24)]);
    expect(a.wrote.squads).toBe(true);
    expect((await sam.call("POST", "/sync", { squads: { row, ids: [sq.id] } })).body.wrote.squads).toBe(false);
    const got = (await sam.call("GET", `/squads/${sq.id}`)).body.rows[0];
    expect(got).toMatchObject({ uid: "sam", reviews: 5, newCards: 2, studyTimeMs: null });
    // show-up mode: a numbers-free row clears the numbers that stood
    await sam.call("POST", "/sync", { squads: { row: { name: "Sam", day: TODAY, week: 3 }, ids: [sq.id] } });
    expect((await sam.call("GET", `/squads/${sq.id}`)).body.rows[0]).toMatchObject({ reviews: null, week: 3 });
  });
});

describe("friends and codes", () => {
  it("add by code: errors say what happened", async () => {
    await db().prepare("INSERT INTO codes VALUES ('SAM123', 'sam'), ('DRE123', 'dre')").run();
    expect((await sam.call("POST", "/codes/SAM123/add")).body.error).toBe("own_code");
    expect((await sam.call("POST", "/codes/DRE123/add")).body.error).toBe("already");
    expect((await sam.call("POST", "/codes/ZZZZZZ/add")).body.error).toBe("no_match");
    const back = await nia.call("POST", "/codes/sam123/add");  // typed in lower case
    expect(back.body).toMatchObject({ uid: "sam", mutual: true, knocked: false });
  });

  it("a code is claimed once; a new one retires the old", async () => {
    const a = (await sam.call("POST", "/codes")).body.code;
    expect(a).toMatch(/^[A-Z0-9]{6}$/);
    const b = (await sam.call("POST", "/codes")).body.code;
    expect(b).not.toBe(a);
    expect(await db().prepare("SELECT code FROM codes WHERE uid = 'sam'").all().then((r) => r.results)).toEqual([{ code: b }]);
    expect((await sam.call("GET", "/board")).body.me.code).toBe(b);
    expect((await sam.call("POST", "/codes", { code: b })).body.code).not.toBe(b);  // a body asks for nothing (3.8.0)
  });

  it("twenty new codes a day: a click, each writing four rows", async () => {
    for (let i = 0; i < 20; i++) expect((await sam.call("POST", "/codes")).status).toBe(200);
    expect((await sam.call("POST", "/codes")).status).toBe(429);
  });

  it("thirty code tries an hour", async () => {
    for (let i = 0; i < 30; i++) await dre.call("POST", `/codes/Q${String(i).padStart(5, "0")}/add`);
    expect((await dre.call("POST", "/codes/ZZZZZZ/add")).status).toBe(429);
  });

  it("GET /friends: the dialog's view, and it consumes nothing", async () => {
    await dre.call("POST", "/cheers/sam", { emoji: "🎉" });
    const f = (await sam.call("GET", "/friends")).body;
    expect(f.friends).toEqual([
      { uid: "dre", name: "Dre", emoji: "", mutual: true },
      { uid: "nia", name: "Nia", emoji: "", mutual: false },
    ]);
    expect(f.knocks).toEqual([]);
    expect((await sam.call("GET", "/board")).body.cheers).toHaveLength(1);  // still there
  });

  it("adding someone who doesn't exist, or myself, is refused", async () => {
    expect((await sam.call("PUT", "/friends/ghost")).status).toBe(404);
    expect((await sam.call("PUT", "/friends/sam")).status).toBe(400);
  });
});

describe("squads", () => {
  it("create hands back a code whose peek finds it, however it's typed", async () => {
    const sq = (await sam.call("POST", "/squads", { name: "  orca  study " })).body;
    expect(sq.name).toBe("orca study");
    expect(sq.code).toMatch(/^[A-HJ-NP-Z2-9]{8}$/);
    const typed = sq.code.toLowerCase().replace(/(.{4})/, "$1-");
    expect((await dre.call("GET", `/squads/peek?code=${typed}`)).body.id).toBe(sq.id);
    expect((await dre.call("GET", "/squads/peek?code=AAAAAAAA")).status).toBe(404);
  });

  it("the id is sha1 of the code, as it always was, so an old config still points at it", async () => {
    const { squadId } = await import("../src/squads");
    // the id 2.x computed for "KQ9P2X3A"
    expect(await squadId("KQ9P2X3A")).toBe("612af6ba77ba48200974a238");
    expect(await squadId("kq9p-2x3a")).toBe("612af6ba77ba48200974a238");
  });

  it("a squad fills at 500", async () => {
    const sq = (await dre.call("POST", "/squads", { name: "big" })).body;
    await db().prepare(`WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c WHERE x < 499)
      INSERT INTO members (squad, uid, name, joined_at) SELECT ?, 'm' || x, 'M', 0 FROM c`).bind(sq.id).run();
    expect(await sam.status("POST", `/squads/${sq.id}/join`, { code: sq.code })).toBe(403);
  });

  it("only the founder sees the block list", async () => {
    const sq = (await sam.call("POST", "/squads", { name: "orca" })).body;
    await dre.call("POST", `/squads/${sq.id}/join`, { code: sq.code });
    await nia.call("POST", `/squads/${sq.id}/join`, { code: sq.code });
    await sam.call("POST", `/squads/${sq.id}/block/nia`);
    expect((await sam.call("GET", `/squads/${sq.id}`)).body.banned).toEqual(["nia"]);
    expect((await dre.call("GET", `/squads/${sq.id}`)).body.banned).toEqual([]);
  });
});

describe("a tip takes the flag down (3.0.1)", () => {
  const flagged = (...guids: string[]) => ({ ...WEEK(TODAY), tricky: guids.map((guid) => ({ guid, deck: "Geo", at: TODAY })) });
  const docOf = async (uid: string) =>
    JSON.parse((await db().prepare("SELECT doc FROM weeks WHERE uid = ?").bind(uid).first<string>("doc"))!);
  const flagsOf = async (uid: string) => ((await docOf(uid)).tricky ?? []).map((t: any) => t.guid);

  it("the first tip takes that flag off the week, for everyone, and leaves the rest", async () => {
    await sam.call("POST", "/sync", { week: flagged("g1", "g2") });
    await db().prepare("UPDATE weeks SET updated_at = 1000 WHERE uid = 'sam'").run();
    expect((await dre.call("POST", "/cheers/sam", { emoji: "💡", note: "Ken-tuck-y", guid: "g1" })).status).toBe(200);
    expect(await flagsOf("sam")).toEqual(["g2"]);
    expect((await dre.call("GET", "/board")).body.friends.find((f: any) => f.uid === "sam").week.tricky)
      .toEqual([{ guid: "g2", deck: "Geo", at: TODAY }]);
    // a tip isn't the maintainer studying: his "last active" stays where it was
    expect(await db().prepare("SELECT updated_at FROM weeks WHERE uid = 'sam'").first<number>("updated_at")).toBe(1000);
    await dre.call("POST", "/cheers/sam", { emoji: "💡", note: "again", guid: "g2" });
    expect(await docOf("sam")).not.toHaveProperty("tricky");
  });

  it("a cheer without a guid, or on a card not flagged, writes nothing", async () => {
    await sam.call("POST", "/sync", { week: flagged("g1") });
    const doc = await db().prepare("SELECT doc FROM weeks WHERE uid = 'sam'").first<string>("doc");
    await dre.call("POST", "/cheers/sam", { emoji: "🎉" });
    await dre.call("POST", "/cheers/sam", { emoji: "💡", note: "x", guid: "other" });
    expect(await db().prepare("SELECT doc FROM weeks WHERE uid = 'sam'").first<string>("doc")).toBe(doc);
  });

  it("only a tip from someone the flag was shown to counts", async () => {
    // Nia added the maintainer; the maintainer never added Nia back, so he never saw her flag
    await befriend(nia, sam);
    await db().prepare("DELETE FROM friends WHERE owner = 'sam' AND friend = 'nia'").run();
    await nia.call("POST", "/sync", { week: flagged("g1") });
    expect((await sam.call("POST", "/cheers/nia", { emoji: "💡", note: "x", guid: "g1" })).status).toBe(200);
    expect(await flagsOf("nia")).toEqual(["g1"]);
    expect((await nia.call("POST", "/sync", { week: flagged("g1") })).body.wrote.week).toBe(false);
    expect(await flagsOf("nia")).toEqual(["g1"]);
  });

  it("the race: a sync before I've read the tip doesn't put the flag back", async () => {
    await sam.call("POST", "/sync", { week: flagged("g1", "g2") });
    await dre.call("POST", "/cheers/sam", { emoji: "💡", note: "Ken-tuck-y", guid: "g1" });
    // the maintainer's client still has both flags: it hasn't read the tip yet
    const r = await sam.call("POST", "/sync", { week: flagged("g1", "g2") });
    expect(r.body.wrote.week).toBe(false);  // what's stored already has g1 down
    expect(await flagsOf("sam")).toEqual(["g2"]);
    // the tip is still waiting, and arrives with its card
    expect((await sam.call("GET", "/board")).body.cheers[0]).toMatchObject({ from: "dre", guid: "g1" });
    // once it's read, the client drops the flag itself; flagging it again is the maintainer's call
    await sam.call("POST", "/sync", { week: flagged("g1", "g2") });
    expect(await flagsOf("sam")).toEqual(["g1", "g2"]);
  });
});

describe("POST /reports (3.0.1)", () => {
  const report = (who: P, body: unknown, env: Record<string, unknown> = {}) =>
    api("POST", "/reports", { token: who.token, body, env: env as any });

  it("mails who, what and why to REPORT_TO, never the reporter's address; keeps one row and touches nothing else", async () => {
    const sent: any[] = [];
    const EMAIL = { send: async (m: any) => { sent.push(m); } };
    await dre.call("POST", "/sync", { profile: { emoji: "🐢" } });
    await dre.call("POST", "/cheers/sam", { emoji: "🔥", note: "hi there" });
    const tables = async () => JSON.stringify(await Promise.all(["users", "friends", "cheers", "knocks", "settings", "weeks"]
      .map((t) => db().prepare(`SELECT * FROM ${t}`).all().then((r) => r.results))));
    const before = await tables();
    const r = await report(sam, { uid: "dre", reason: "cheers", note: "too  many\ncheers" },
                           { EMAIL, REPORT_TO: "reports@duecrew.com" });
    expect(r.status).toBe(200);
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({ to: "reports@duecrew.com", from: "codes@duecrew.com", subject: "Due Crew report" });
    const text: string = sent[0].text;
    for (const want of ["Reporter: sam", "Reported: dre", "Name: Dre", "Emoji: 🐢", "Unwanted cheers or knocks",
                        "Note: too many cheers", '🔥 "hi there"']) expect(text).toContain(want);
    expect(text).not.toContain("@example.com");
    expect(await tables()).toBe(before);  // and the cheer is still the maintainer's to read
    // 3.8.1: and it's kept for the admin's Inbox
    expect(await db().prepare("SELECT by_uid, kind, target, reason, note, done FROM reports").all().then((r) => r.results))
      .toEqual([{ by_uid: "sam", kind: "person", target: "dre", reason: "cheers", note: "too many cheers", done: 0 }]);
  });

  it("3.8.1: without REPORT_TO it's still kept (it used to go nowhere); nothing sent, nothing logged", async () => {
    const log = vi.spyOn(console, "log").mockImplementation(() => {});
    const sent: any[] = [];
    const EMAIL = { send: async (m: any) => { sent.push(m); } };
    expect((await report(sam, { uid: "dre", reason: "name", note: "dre" }, { EMAIL })).status).toBe(200);
    expect(sent).toEqual([]);
    expect(log).not.toHaveBeenCalled();
    expect(await db().prepare("SELECT target, reason FROM reports").all().then((r) => r.results))
      .toEqual([{ target: "dre", reason: "name" }]);
  });

  it("checks what it's given", async () => {
    const bads: [unknown, number][] = [
      [{ uid: "dre", reason: "spam" }, 400],
      [{ uid: "dre", reason: "toString" }, 400],
      [{ uid: "dre" }, 400],
      [{ uid: "dre", reason: "other", note: "x".repeat(501) }, 400],
      [{ uid: "dre", reason: "other", note: 5 }, 400],
      [{ uid: "dre", reason: "other", extra: 1 }, 400],
      [{ uid: "ghost", reason: "other" }, 404],
      [{ uid: "../x", reason: "other" }, 404],
      [{ reason: "other" }, 404],
      [{ uid: "sam", reason: "other" }, 400],
    ];
    for (const [body, status] of bads) expect((await report(sam, body)).status, JSON.stringify(body)).toBe(status);
    expect((await report(sam, { uid: "dre", reason: "other", note: "x".repeat(500) })).status).toBe(200);
    expect((await api("POST", "/reports", { body: { uid: "dre", reason: "other" } })).status).toBe(401);
  });

  it("ten an hour per reporter", async () => {
    for (let i = 0; i < 10; i++) expect((await report(sam, { uid: "dre", reason: "other" })).status).toBe(200);
    expect((await report(sam, { uid: "nia", reason: "other" })).status).toBe(429);
    expect((await report(dre, { uid: "sam", reason: "other" })).status).toBe(200);
  });

  it("3.8.1: mail that fails doesn't fail the report: it's kept, so nobody sends it twice; the log names no one", async () => {
    const log = vi.spyOn(console, "log").mockImplementation(() => {});
    const EMAIL = { send: async () => { throw new Error("nope"); } };
    expect((await report(sam, { uid: "dre", reason: "other" }, { EMAIL, REPORT_TO: "reports@duecrew.com" })).status).toBe(200);
    expect(await db().prepare("SELECT COUNT(*) AS n FROM reports").first("n")).toBe(1);
    const said = log.mock.calls.map((c) => c.join(" ")).join("\n");
    expect(said).not.toMatch(/sam|dre/);
  });
});

// How many times a refresh and a sync wait for the database (Dec 2026, the foundations round). A
// question's own time is a fraction of a millisecond; each wait is a trip there and back, and nearly
// all of a request's time. A number that goes up here is a cost to every request: a new part joins
// a trip there is (util.ts, `together`), or the change is deliberate.
import { env } from "cloudflare:workers";
import { beforeEach, describe, expect, it } from "vitest";
import { api, befriend, person, WEEK } from "./helpers";

/** The database, counting: `trips` each call, `waits` the times a request had to stop for it (trips side by side are one). */
function counted() {
  const n = { trips: 0, waits: 0, open: 0 };
  const go = async (f: () => Promise<any>) => {
    n.trips++;
    if (n.open++ === 0) n.waits++;
    try { return await f(); } finally { n.open--; }
  };
  const real = new WeakMap<object, D1PreparedStatement>();
  const wrap = (st: D1PreparedStatement): any => {
    const w = { bind: (...a: unknown[]) => wrap(st.bind(...a)), all: () => go(() => st.all()), run: () => go(() => st.run()),
      first: (c?: any) => go(() => (c === undefined ? st.first() : st.first(c))) };
    real.set(w, st);
    return w;
  };
  const DB = { prepare: (sql: string) => wrap(env.DB.prepare(sql)), batch: (l: any[]) => go(() => env.DB.batch(l.map((x) => real.get(x)!))) };
  return { n, DB: DB as unknown as D1Database };
}

const DAY = new Date().toISOString().slice(0, 10);

describe("trips to the database", () => {
  let sam: Awaited<ReturnType<typeof person>>;
  const cost = async (method: string, path: string, body?: unknown) => {
    const c = counted();
    const r = await api(method, path, { token: sam.token, body, env: { DB: c.DB } });
    expect(r.status).toBe(200);
    return { trips: c.n.trips, waits: c.n.waits, body: r.body };
  };

  beforeEach(async () => {
    sam = await person("sam");
    const dre = await person("dre"), maya = await person("maya");
    for (const p of [dre, maya]) { await befriend(sam, p); await befriend(p, sam); }
    const sq = (await sam.call("POST", "/squads", { name: "Lab" })).body;
    expect(sq.id).toBeTruthy();
    const made = (await dre.call("POST", "/plans", { name: "Step", deck: "D" })).body;
    const plan = await dre.call("PUT", `/plans/${made.id}`, { version: 1,
      doc: { deck: "D", units: [{ id: "a", name: "A", opens: DAY, tags: ["X"] }] } });
    expect(plan.status).toBe(200);
    await sam.call("POST", "/plans/follow", { code: plan.body.code });
    await sam.call("GET", "/board?decks=1&pv=");  // the hour's last_seen, the plan's counts and the week's card are written
    await dre.call("PUT", "/hooks", { guid: "g1", text: "think of the valve" });
    await dre.call("POST", "/sync", { knows: { add: ["g1", "g95", "g250"], del: [] } });
  });

  it("an ordinary refresh: who I am, then everything", async () => {
    const pv = (await cost("GET", "/board?pv=")).body.pv;
    const r = await cost("GET", `/board?pv=${pv}&got=0`);
    expect(r).toMatchObject({ trips: 2, waits: 2 });
    expect(r.body.friends.length).toBe(2);
    expect(r.body.plans).toBeUndefined();
  });

  it("one that brings plans: their docs, then what's written", async () => {
    const r = await cost("GET", "/board?pv=old&got=0");
    expect(r.body.plans.length).toBe(1);
    expect(r.waits).toBeLessThanOrEqual(4);
  });

  it("the day's first refresh", async () => {
    const r = await cost("GET", "/board?decks=1&heat=1&wk=2026-W40&pv=&got=0");
    expect(r.body.plans.length).toBe(1);
    expect(r.waits).toBeLessThanOrEqual(4);
  });

  it("a sync, and one asking about a thousand cards", async () => {
    const small = await cost("POST", "/sync", { week: WEEK(DAY), profile: { name: "Sam" } });
    expect(small).toMatchObject({ trips: 3, waits: 3 });
    const same = await cost("POST", "/sync", { week: WEEK(DAY), profile: { name: "Sam" } });
    expect(same).toMatchObject({ trips: 2, waits: 2 });  // nothing changed: nothing written
    const due = Array.from({ length: 1000 }, (_, i) => `g${i}`);
    const big = await cost("POST", "/sync", { week: WEEK(DAY, 20), due, stuck: ["g1"], knows: { add: ["k1"], del: [] } });
    expect(big).toMatchObject({ trips: 4, waits: 3 });
    expect(Object.keys(big.body.cards).sort()).toEqual(["g1", "g250", "g95"]);  // from three different parts of the list
    expect(big.body.cards.g1.tips[0].text).toBe("think of the valve");
  });

  it("says who I am even with no account left, and writes nothing", async () => {
    await env.DB.prepare("DELETE FROM users WHERE uid = 'sam'").run();
    expect((await api("GET", "/board", { token: sam.token })).status).toBe(401);
    expect((await api("POST", "/sync", { token: sam.token, body: { week: WEEK(DAY) } })).status).toBe(401);
  });
});

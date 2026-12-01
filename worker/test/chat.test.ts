// 3.11.0, messages while two people study (chat.ts): passed to whoever is connected, never kept;
// mutual friends only; a socket needs a one-use ticket and only receives.

import { beforeEach, describe, expect, it } from "vitest";
import { env } from "cloudflare:test";
import worker from "../src/index";
import { befriend, db, person } from "./helpers";

type P = Awaited<ReturnType<typeof person>>;
let sam: P, dre: P, mo: P;

beforeEach(async () => {
  [sam, dre, mo] = await Promise.all(["sam", "dre", "mo"].map((u) => person(u)));
  for (const [a, b] of [[sam, dre], [dre, sam]] as [P, P][]) await befriend(a, b);
});

async function socket(url: string) {
  const res = await worker.fetch(new Request(url.replace(/^wss:/, "https:"), { headers: { upgrade: "websocket" } }), env as any);
  if (res.status !== 101) return { status: res.status, got: [] as any[], ws: null as WebSocket | null };
  const ws = res.webSocket!;
  const got: any[] = [];
  ws.addEventListener("message", (e) => got.push(JSON.parse(e.data as string)));
  ws.accept();
  return { status: 101, got, ws };
}
const listen = async (p: P) => socket((await p.call("POST", "/chat/ticket")).body.url);
const tick = () => new Promise((r) => setTimeout(r, 20));

describe("messages while studying", () => {
  it("nobody connected: nothing is delivered, and the sender is told they're away", async () => {
    expect((await sam.call("POST", "/chat/dre", { text: "hi" })).body).toEqual({ error: "away" });
    expect((await sam.call("POST", "/chat/who", { uids: ["dre", "mo"] })).body).toEqual({ on: [] });
  });

  it("connected: a mutual friend's message arrives at once, with who sent it and the card's id", async () => {
    const d = await listen(dre);
    expect(d.status).toBe(101);
    expect((await sam.call("POST", "/chat/who", { uids: ["dre", "mo"] })).body).toEqual({ on: ["dre"] });
    const r = await sam.call("POST", "/chat/dre", { text: "  why   proximal? ", guid: "g1" });
    expect(r.status).toBe(200);
    await tick();
    expect(d.got.map(({ at, ...m }) => m)).toEqual([{ t: "m", from: "sam", text: "why proximal?", guid: "g1" }]);
    d.ws!.close();
  });

  it("nothing is written anywhere: no table holds a message, and the inbox keeps no copy", async () => {
    const d = await listen(dre);
    await sam.call("POST", "/chat/dre", { text: "a secret line zzqx" });
    await tick();
    const tables = (await db().prepare("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_cf_%' AND name NOT LIKE 'd1_%'").all<{ name: string }>()).results;
    for (const t of tables) {
      const rows = (await db().prepare(`SELECT * FROM ${t.name}`).all()).results;
      expect(JSON.stringify(rows)).not.toContain("zzqx");
    }
    d.ws!.close();
  });

  it("only mutual friends: a stranger, a one-way add and someone I muted all read as nobody there", async () => {
    const d = await listen(dre);
    expect((await mo.call("POST", "/chat/dre", { text: "hi" })).status).toBe(404);
    await befriend(mo, dre);  // one way only
    expect((await mo.call("POST", "/chat/dre", { text: "hi" })).status).toBe(404);
    expect((await mo.call("POST", "/chat/who", { uids: ["dre"] })).body).toEqual({ on: [] });
    await dre.call("PUT", "/settings", { v: 1, at: new Date().toISOString(), settings: { muted: ["sam"] } });
    expect((await sam.call("POST", "/chat/dre", { text: "hi" })).status).toBe(404);
    await tick();
    expect(d.got).toEqual([]);
    d.ws!.close();
  });

  it("a ticket is good once, for its own person, and a socket can't be opened without one", async () => {
    const url = (await dre.call("POST", "/chat/ticket")).body.url as string;
    const first = await socket(url);
    expect(first.status).toBe(101);
    expect((await socket(url)).status).toBe(403);
    expect((await socket(url.replace("u=dre", "u=sam"))).status).toBe(403);
    expect((await socket("https://api.duecrew.com/chat/ws?u=dre&k=guess")).status).toBe(403);
    first.ws!.close();
  });

  it("shapes: a message has words and a ceiling; who asks about a bounded list", async () => {
    await listen(dre);
    expect((await sam.call("POST", "/chat/dre", { text: "" })).status).toBe(400);
    expect((await sam.call("POST", "/chat/dre", { text: "x".repeat(301) })).status).toBe(400);
    expect((await sam.call("POST", "/chat/dre", { text: "ok", guid: 7 })).status).toBe(400);
    expect((await sam.call("POST", "/chat/sam", { text: "me" })).status).toBe(404);
    expect((await sam.call("POST", "/chat/who", { uids: new Array(31).fill("dre") })).status).toBe(400);
    expect((await sam.call("GET", "/board")).body.chat).toBe(true);
  });
});

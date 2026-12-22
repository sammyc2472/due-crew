// A ceiling on the two requests made all day (Dec 2026): a loop gone wrong is turned away before the
// database is asked; nobody using Due Crew meets it.
import { env } from "cloudflare:workers";
import { describe, expect, it } from "vitest";
import { api, person } from "./helpers";

/** Cloudflare's limiter, exact: `max` a key. */
const limiter = (max: number) => {
  const n = new Map<string, number>();
  return { n, limit: async ({ key }: { key: string }) => {
    n.set(key, (n.get(key) ?? 0) + 1);
    return { success: n.get(key)! <= max };
  } };
};
const noDb = { prepare: () => { throw new Error("asked the database"); }, batch: () => { throw new Error("asked the database"); } };

describe("how often", () => {
  it("a refresh and a sync are each counted by sign-in, and past the limit nothing is asked", async () => {
    const sam = await person("sam"), dre = await person("dre");
    const OFTEN = limiter(3);
    const go = (p: typeof sam, method: string, path: string, more = {}) =>
      api(method, path, { token: p.token, body: method === "POST" ? {} : undefined, env: { OFTEN, ...more } as any });
    for (let i = 0; i < 3; i++) expect((await go(sam, "GET", "/board")).status).toBe(200);
    const over = await go(sam, "GET", "/board", { DB: noDb });
    expect(over.status).toBe(429);
    expect(over.body).toEqual({ error: "slow_down", retryAfter: 60 });
    expect(over.headers.get("retry-after")).toBe("60");
    expect((await go(sam, "POST", "/sync")).status).toBe(200);   // its own count
    expect((await go(dre, "GET", "/board")).status).toBe(200);   // and someone else's
    expect((await go(sam, "GET", "/friends")).status).toBe(200); // nothing else is counted here
    expect(OFTEN.n.size).toBe(3);
    for (const key of OFTEN.n.keys()) expect(key).not.toContain(sam.token);  // a token's hash, never a token
  });

  it("nobody is turned away when there's no limiter, or it fails", async () => {
    const sam = await person("sam");
    const broken = { limit: async () => { throw new Error("down"); } };
    for (const OFTEN of [undefined, broken]) {
      expect((await api("GET", "/board", { token: sam.token, env: { OFTEN } as any })).status).toBe(200);
    }
  });

  it("the limit as deployed: a big first upload is far under it, a loop isn't", async () => {
    const sam = await person("sam");
    expect((env as any).OFTEN, "wrangler.toml's binding").toBeTruthy();
    const got: number[] = [];
    for (let i = 0; i < 65; i++) got.push((await sam.call("POST", "/sync", {})).status);
    expect(got.slice(0, 40).every((s) => s === 200)).toBe(true);
    expect(got.at(-1)).toBe(429);
  });
});

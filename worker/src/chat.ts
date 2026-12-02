// 3.11.0, messages while two people study. An inbox is a Durable Object per person that holds that
// person's open sockets and nothing else: a message is passed from the sender's request to whoever is
// connected at that moment, and is never written anywhere. No socket, no delivery (409 away): the
// sender's add-on says they stopped. An add-on connects only while its person is studying (a card
// answered in the last few minutes), with a ticket good for a minute, and the socket only receives.
// Sockets hibernate (acceptWebSocket), so an idle inbox costs nothing.

import { DurableObject } from "cloudflare:workers";
import type { Session } from "./auth";
import { mutedBy } from "./social";
import { Env, HttpError, json, newToken, nowSec, readJson, sha256Hex, timingSafeEqual } from "./util";

export const TEXT_MAX = 300;      // a message's characters
export const WHO_MAX = 30;        // people asked about in one /chat/who
const TICKET_S = 60;              // a ticket's life
const SOCKETS = 3;                // one person's open sockets (a second computer, a reload); the oldest goes
const PER_MIN = 40;               // messages one sender may pass to one inbox a minute
const UID = /^[0-9A-Za-z_-]{1,40}$/;
const GUID_MAX = 64;

type Msg = { from: string; text: string; guid?: string; at: number };

export class Inbox extends DurableObject<Env> {
  hits = new Map<string, number[]>();  // sender -> the times of its last messages (memory only)

  /** A ticket for this person's next socket: its hash is kept a minute, the ticket itself never. */
  async ticket(): Promise<string> {
    const t = newToken();
    await this.ctx.storage.put("ticket", { h: await sha256Hex(`chat:${t}`), until: Date.now() + TICKET_S * 1000 });
    return t;
  }

  /** Whether an add-on of theirs is connected now. */
  async on(): Promise<boolean> { return this.ctx.getWebSockets().length > 0; }

  /** Pass a message to every open socket: "ok", "away" (none open) or "slow" (too many from this sender). */
  async deliver(m: Msg): Promise<"ok" | "away" | "slow"> {
    const socks = this.ctx.getWebSockets();
    if (!socks.length) return "away";
    const now = Date.now();
    const recent = (this.hits.get(m.from) || []).filter((t) => now - t < 60_000);
    if (recent.length >= PER_MIN) return "slow";
    recent.push(now);
    this.hits.set(m.from, recent);
    if (this.hits.size > 200) this.hits.clear();
    const data = JSON.stringify({ t: "m", ...m });
    let sent = 0;
    for (const ws of socks) { try { ws.send(data); sent++; } catch { /* closing */ } }
    return sent ? "ok" : "away";
  }

  async fetch(req: Request): Promise<Response> {
    if ((req.headers.get("upgrade") || "").toLowerCase() !== "websocket") return json({ error: "websocket" }, 426);
    const k = new URL(req.url).searchParams.get("k") || "";
    const kept = await this.ctx.storage.get<{ h: string; until: number }>("ticket");
    await this.ctx.storage.delete("ticket");  // one use
    if (!kept || kept.until < Date.now() || !k || !timingSafeEqual(await sha256Hex(`chat:${k}`), kept.h)) return json({ error: "ticket" }, 403);
    const open = this.ctx.getWebSockets();
    for (const ws of open.slice(0, Math.max(0, open.length - SOCKETS + 1))) { try { ws.close(4000, "replaced"); } catch { /* gone */ } }
    const [client, server] = Object.values(new WebSocketPair());
    this.ctx.acceptWebSocket(server);
    this.ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
    return new Response(null, { status: 101, webSocket: client });
  }

  // a socket only receives: whatever a client sends is dropped
  async webSocketMessage(_ws: WebSocket, _data: string | ArrayBuffer) { /* nothing */ }
  async webSocketClose(ws: WebSocket) { try { ws.close(); } catch { /* closed */ } }
}

const inbox = (env: Env, uid: string) => env.INBOXES.get(env.INBOXES.idFromName(uid));

/** Both added each other, and neither muted the other. One statement for the friendship. */
async function mayTalk(env: Env, a: string, b: string): Promise<boolean> {
  const n = await env.DB.prepare(
    "SELECT COUNT(*) AS n FROM friends WHERE (owner = ?1 AND friend = ?2) OR (owner = ?2 AND friend = ?1)").bind(a, b).first<number>("n");
  return n === 2 && !(await mutedBy(env, b, a)) && !(await mutedBy(env, a, b));
}

/** POST /chat/ticket: where my add-on's socket goes, and a ticket for it. */
/** Messages are a beta: for whoever the admin added (people.ts putBeta), or everyone once CHAT_ALL is "1". */
export async function inBeta(env: Env, uid: string): Promise<boolean> {
  if (env.CHAT_ALL === "1") return true;
  return !!(await env.DB.prepare("SELECT 1 AS x FROM beta WHERE uid = ?").bind(uid).first());
}
const betaOnly = async (env: Env, uid: string) => { if (!(await inBeta(env, uid))) throw new HttpError(404, "not_found"); };

export async function ticket(req: Request, s: Session, env: Env): Promise<Response> {
  await betaOnly(env, s.uid);
  const t = await inbox(env, s.uid).ticket();
  const host = new URL(req.url).host;
  return json({ url: `wss://${host}/chat/ws?u=${encodeURIComponent(s.uid)}&k=${encodeURIComponent(t)}`, ttl: TICKET_S });
}

/** GET /chat/ws?u=&k=: the socket itself. No session: the ticket is what lets it in. */
export async function connect(req: Request, env: Env): Promise<Response> {
  if ((req.headers.get("upgrade") || "").toLowerCase() !== "websocket") throw new HttpError(426, "websocket");
  const u = new URL(req.url).searchParams.get("u") || "";
  if (!UID.test(u)) throw new HttpError(403, "ticket");
  return inbox(env, u).fetch(req);
}

/** POST /chat/who {uids}: which of these mutual friends are connected now. One request on a click. */
export async function who(req: Request, s: Session, env: Env): Promise<Response> {
  await betaOnly(env, s.uid);
  const body = await readJson(req);
  const uids = body.uids;
  if (!Array.isArray(uids) || uids.length > WHO_MAX || !uids.every((u) => typeof u === "string" && UID.test(u))) throw new HttpError(400, "bad_who");
  const asked = [...new Set(uids as string[])].filter((u) => u !== s.uid);
  if (!asked.length) return json({ on: [] });
  const marks = asked.map((_, i) => `?${i + 2}`).join(",");
  const rows = await env.DB.prepare(
    `SELECT f.friend AS uid FROM friends f JOIN friends b ON b.owner = f.friend AND b.friend = f.owner
     WHERE f.owner = ?1 AND f.friend IN (${marks})`).bind(s.uid, ...asked).all<{ uid: string }>();
  const on: string[] = [];
  await Promise.all(rows.results.map(async (r) => { if (await inbox(env, r.uid).on()) on.push(r.uid); }));
  return json({ on: asked.filter((u) => on.includes(u)) });
}

/** POST /chat/{uid} {text, guid?}: pass a message to a mutual friend who is connected now. Never kept. */
export async function send(req: Request, s: Session, env: Env, [to]: string[]): Promise<Response> {
  if (!UID.test(to) || to === s.uid) throw new HttpError(404, "not_found");
  await betaOnly(env, s.uid);
  const body = await readJson(req);
  const text = typeof body.text === "string" ? body.text.replace(/\s+/g, " ").trim() : "";
  if (!text || text.length > TEXT_MAX) throw new HttpError(400, "bad_text");
  if (body.guid !== undefined && (typeof body.guid !== "string" || !body.guid || body.guid.length > GUID_MAX)) throw new HttpError(400, "bad_guid");
  if (!(await mayTalk(env, s.uid, to))) throw new HttpError(404, "not_found");  // a stranger, and someone who muted me, read alike
  const got = await inbox(env, to).deliver({ from: s.uid, text, ...(body.guid ? { guid: body.guid as string } : {}), at: nowSec() });
  if (got === "away") throw new HttpError(409, "away");
  if (got === "slow") throw new HttpError(429, "slow");
  return json({ ok: true });
}

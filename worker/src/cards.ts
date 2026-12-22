// 3.2: who knows this one, tips that stay on a card, and my log. All of it
// rides POST /sync except "This helped", which is one request on a click.
// Cards are note guids; never their text. See docs/plans-design.md.

import type { Session } from "./auth";
import * as V from "./validate";
import { ankiDay, query, Query, Env, HttpError, json, nowSec, readJson } from "./util";

export const KNOWS_PER_SYNC = 2000;
export const KNOWS_MAX = 100000;  // a person's cards "down": a big shared deck has ~35,000 notes
export const TIPS_MAX = 5000;     // tips a person keeps on cards
export const STUCK_MAX = 300;
export const DUE_MAX = 1000;  // 3.9.0: the cards due today, asked about once a day
const CHUNK = 90;           // D1: at most 100 bound parameters a statement
const LOG_DAYS = 400;      // days one sync carries
const LOG_KEEP = 15 * 366;  // 3.7.1: days kept, so a year card reaches back (the history import)
const KNOWERS_SHOWN = 5;
const TIPS_SHOWN = 3;

type Obj = Record<string, unknown>;

function guids(v: unknown, max: number, what: string): string[] {
  if (!Array.isArray(v) || v.length > max || !v.every((g) => V.isStr(g, V.GUID_MAX, 1))) throw V.bad(what);
  return [...new Set(v as string[])];
}

function chunks<T>(xs: T[], n = CHUNK): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < xs.length; i += n) out.push(xs.slice(i, i + n));
  return out;
}

// ---- knows ----

/** A sync's `knows` part: {reset?, add, del}. `reset` clears what the
 *  server has first (a first upload, or the list rebuilt). */
export function knowsPart(v: unknown) {
  if (!V.isObj(v)) throw V.bad("knows");
  for (const k of Object.keys(v)) if (!["reset", "add", "del"].includes(k)) throw V.bad("knows");
  if (v.reset !== undefined && typeof v.reset !== "boolean") throw V.bad("knows");
  const add = guids(v.add ?? [], KNOWS_PER_SYNC, "knows");
  const del = guids(v.del ?? [], KNOWS_PER_SYNC, "knows");
  return { reset: v.reset === true, add, del };
}

export function knowsWrites(env: Env, uid: string, k: ReturnType<typeof knowsPart>): D1PreparedStatement[] {
  const db = env.DB;
  const out: D1PreparedStatement[] = [];
  if (k.reset) out.push(db.prepare("DELETE FROM knows WHERE uid = ?").bind(uid));
  for (const c of chunks(k.del)) {
    out.push(db.prepare(`DELETE FROM knows WHERE uid = ? AND guid IN (${c.map(() => "?").join(",")})`).bind(uid, ...c));
  }
  for (const c of chunks(k.add, 49)) {
    out.push(db.prepare(`INSERT INTO knows (uid, guid) VALUES ${c.map(() => "(?, ?)").join(",")} ON CONFLICT DO NOTHING`)
      .bind(...c.flatMap((g) => [uid, g])));
  }
  return out;
}

// ---- stuck: who knows it, and its tips ----

export function stuckPart(v: unknown): string[] {
  return guids(v, STUCK_MAX, "stuck");
}

/** 3.9.0: a sync's `due`, the cards due today in the decks I share (the
 *  day's first sync sends them), answered the same way as the stuck ones,
 *  so a card I miss for the first time shows who knows it without waiting
 *  for a sync. Kept nowhere. */
export function duePart(v: unknown): string[] {
  return guids(v, DUE_MAX, "due");
}

/** For each card I'm stuck on: which mutual friends have it down, and the
 *  tips mutual friends left on it (the one that helped most first). The
 *  server answers and keeps nothing about the question. */
export async function forStuck(env: Env, uid: string, stuck: string[]): Promise<Obj> {
  if (!stuck.length) return {};
  const db = env.DB;
  const mutual = `SELECT f.friend FROM friends f JOIN friends b ON b.owner = f.friend AND b.friend = ?1 WHERE f.owner = ?1`;
  const out: Record<string, { knows: string[]; tips: Obj[] }> = {};
  const at = (g: string) => (out[g] ??= { knows: [], tips: [] });
  // every chunk's two questions in one trip (a day's first sync asks about a thousand cards, a dozen chunks)
  const got = await db.batch<any>(chunks(stuck).flatMap((c) => {
    const inList = c.map((_, i) => `?${i + 2}`).join(",");
    return [
      db.prepare(`SELECT guid, uid FROM knows WHERE guid IN (${inList}) AND uid IN (${mutual}) ORDER BY guid, uid`).bind(uid, ...c),
      // +t.uid: found by the card, then checked against my friends. Without the plus SQLite walks every
      // friend for every card (seven times the rows, the same answer)
      db.prepare(
        `SELECT t.guid, t.uid, t.text, t.at,
                (SELECT COUNT(*) FROM tip_helped h WHERE h.guid = t.guid AND h.tip_uid = t.uid) AS n,
                EXISTS (SELECT 1 FROM tip_helped h WHERE h.guid = t.guid AND h.tip_uid = t.uid AND h.by_uid = ?1) AS mine
           FROM tips t WHERE t.guid IN (${inList}) AND +t.uid IN (${mutual})
          ORDER BY t.guid, n DESC, t.at DESC`).bind(uid, ...c),
    ];
  }));
  for (let i = 0; i < got.length; i += 2) {
    for (const r of got[i].results as { guid: string; uid: string }[]) {
      const e = at(r.guid);
      if (e.knows.length < KNOWERS_SHOWN) e.knows.push(r.uid);
    }
    for (const r of got[i + 1].results as { guid: string; uid: string; text: string; at: number; mine: number }[]) {
      const e = at(r.guid);
      if (e.tips.length < TIPS_SHOWN) e.tips.push({ from: r.uid, text: r.text, at: r.at, helped: r.mine === 1 });
    }
  }
  return out;
}

/** Keep a tip on its card (called when a cheer carries a guid and a note).
 *  A new one only while I have fewer than TIPS_MAX; an old one always updates. */
export function tipWrite(env: Env, from: string, guid: string, text: string): D1PreparedStatement {
  return env.DB.prepare(
    `INSERT INTO tips (guid, uid, text, at) SELECT ?1, ?2, ?3, ?4
      WHERE (SELECT COUNT(*) FROM tips WHERE uid = ?2) < ?5 OR EXISTS (SELECT 1 FROM tips WHERE guid = ?1 AND uid = ?2)
     ON CONFLICT(guid, uid) DO UPDATE SET text = excluded.text, at = excluded.at`,
  ).bind(guid, from, text, nowSec(), TIPS_MAX);
}

/** PUT /hooks {guid, text}: 3.9.11, my own hook on a card (the line that
 *  made it click), kept as my tip on it: every mutual friend stuck on the
 *  card reads it with their sync, nobody has to ask first. No text takes
 *  it down, and what was marked helped on it. One request, on a click. */
export async function putHook(req: Request, s: Session, env: Env): Promise<Response> {
  const body = await readJson(req);
  for (const k of Object.keys(body)) if (!["guid", "text"].includes(k)) throw V.bad("hook");
  if (!V.isStr(body.guid, V.GUID_MAX, 1) || !V.isStr(body.text, V.TIP_MAX)) throw V.bad("hook");
  const text = V.oneLine(body.text as string, V.TIP_MAX);  // 3.11.3: a paragraph, not just a line
  if (!text) {
    await env.DB.batch([
      env.DB.prepare("DELETE FROM tips WHERE guid = ? AND uid = ?").bind(body.guid, s.uid),
      env.DB.prepare("DELETE FROM tip_helped WHERE guid = ? AND tip_uid = ?").bind(body.guid, s.uid),
    ]);
    return json({ ok: true, kept: false });
  }
  const res = await tipWrite(env, s.uid, body.guid as string, text).run();
  if (!res.meta.changes) throw new HttpError(409, "hooks_full");  // TIPS_MAX of them: a new one has no room
  return json({ ok: true, kept: true });
}

export const THANKS_MAX = 50;

/** 3.9.11: who said "This helped" on a hook of mine since I was last told:
 *  [{guid, by}], each once (the caller writes `thanksTold` with the reply; nothing is
 *  written on a refresh with none). Only a mutual friend could mark one. */
export const thanksQuery = (env: Env, uid: string): Query<{ guid: string; by: string }[]> => query(
  env.DB.prepare("SELECT guid, by_uid FROM tip_helped WHERE tip_uid = ? AND told = 0 ORDER BY guid, by_uid LIMIT ?").bind(uid, THANKS_MAX),
  (rows) => rows.map((r) => ({ guid: r.guid as string, by: r.by_uid as string })));

export const thanksTold = (env: Env, uid: string, thanks: { guid: string; by: string }[]): D1PreparedStatement[] =>
  thanks.map((r) => env.DB.prepare("UPDATE tip_helped SET told = 1 WHERE guid = ? AND tip_uid = ? AND by_uid = ?").bind(r.guid, uid, r.by));

/** POST /tips/helped {guid, from, helped?}: "This helped" on a mutual
 *  friend's tip. Only orders tips; nobody sees a count. */
export async function helped(req: Request, s: Session, env: Env): Promise<Response> {
  const body = await readJson(req);
  for (const k of Object.keys(body)) if (!["guid", "from", "helped"].includes(k)) throw V.bad("helped");
  if (!V.isStr(body.guid, V.GUID_MAX, 1) || !V.isStr(body.from, 128, 1)) throw V.bad("helped");
  if (body.helped !== undefined && typeof body.helped !== "boolean") throw V.bad("helped");
  const tip = await env.DB.prepare(
    `SELECT 1 FROM tips t WHERE t.guid = ?1 AND t.uid = ?2
       AND EXISTS (SELECT 1 FROM friends WHERE owner = ?3 AND friend = ?2)
       AND EXISTS (SELECT 1 FROM friends WHERE owner = ?2 AND friend = ?3)`,
  ).bind(body.guid, body.from, s.uid).first();
  if (!tip) throw new HttpError(404, "no_tip");
  await env.DB.prepare(body.helped === false
    ? "DELETE FROM tip_helped WHERE guid = ? AND tip_uid = ? AND by_uid = ?"
    : "INSERT INTO tip_helped (guid, tip_uid, by_uid) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
  ).bind(body.guid, body.from, s.uid).run();
  return json({ ok: true });
}

// ---- the log, only mine ----

/** A sync's `log` part: {days: {date: [minutes, reviews, new, retention|null]}}. */
export function logPart(v: unknown): Record<string, (number | null)[]> {
  if (!V.isObj(v) || !V.isObj(v.days) || Object.keys(v).some((k) => k !== "days")) throw V.bad("log");
  const days = v.days;
  if (Object.keys(days).length > LOG_DAYS) throw V.bad("log");
  const out: Record<string, (number | null)[]> = {};
  for (const [d, row] of Object.entries(days)) {
    if (!V.isDate(d) || !Array.isArray(row) || row.length !== 4) throw V.bad("log");
    const [m, r, n, ret] = row;
    if (!V.isInt(m, 0, 1440) || !V.isInt(r, 0, 100000) || !V.isInt(n, 0, 100000)) throw V.bad("log");
    if (ret !== null && !(typeof ret === "number" && ret >= 0 && ret <= 100)) throw V.bad("log");
    out[d] = [m, r, n, ret === null ? null : Math.round(ret * 10) / 10];
  }
  return out;
}

/** Merged into what the server has, newest LOG_KEEP kept; written only when changed.
 *  3.7.1: after Delete my log, `cut` (first in the JSON, so logCut can see
 *  it without parsing) is the oldest day taken again. */
export function logMerge(have: string | null, part: Record<string, (number | null)[]>): string | null {
  const doc = have ? JSON.parse(have) as { cut?: string; days: Record<string, unknown> } : { days: {} };
  const cut = typeof doc.cut === "string" ? doc.cut : "";
  const all: Record<string, unknown> = { ...doc.days };
  for (const [d, v] of Object.entries(part)) if (!cut || d >= cut) all[d] = v;
  const keep = Object.keys(all).sort().slice(-LOG_KEEP);
  const next = JSON.stringify({ ...(cut ? { cut } : {}), days: Object.fromEntries(keep.map((d) => [d, all[d]])) });
  return next === have ? null : next;
}

/** 3.7.1: whether this log was deleted by its owner (no parse: cut is first). */
export const logCut = (have: string | null | undefined) => !!have && have.startsWith('{"cut":');

/** DELETE /log (3.7.1, D2): my log and the cheers counted beside it. The
 *  last 8 days come back with the next syncs; nothing older is taken again,
 *  and the add-on's history import is told it's done. */
export async function deleteLog(s: Session, env: Env): Promise<Response> {
  const clock = await env.DB.prepare("SELECT tz, rollover FROM users WHERE uid = ?").bind(s.uid)
    .first<{ tz: number | null; rollover: number | null }>();
  const cut = ankiDay(nowSec() - 8 * 86400, clock?.tz, clock?.rollover);  // 3.7.2: my day, not UTC's
  await env.DB.batch([
    env.DB.prepare(
      "INSERT INTO logs (uid, json, at) VALUES (?, ?, ?) ON CONFLICT(uid) DO UPDATE SET json = excluded.json, at = excluded.at",
    ).bind(s.uid, JSON.stringify({ cut, days: {} }), nowSec()),
    env.DB.prepare("DELETE FROM cheer_counts WHERE uid = ?").bind(s.uid),
  ]);
  return json({ ok: true, cut });
}

/** GET /log: my log, for the site. ?summary=1 (Account): how many days and
 *  the first, not 15 years of them. ?cheers=1 (3.8.0, the add-on's year
 *  and all-time pictures): the cheers my crew sent me, by year, alone. */
export async function getLog(req: Request, s: Session, env: Env): Promise<Response> {
  const q = new URL(req.url).searchParams;
  if (q.get("cheers") === "1") {
    const counts = await env.DB.prepare("SELECT year, n FROM cheer_counts WHERE uid = ?").bind(s.uid).all<{ year: number; n: number }>();
    return json({ cheers: Object.fromEntries(counts.results.map((r) => [String(r.year), r.n])) });
  }
  if (q.get("summary") === "1") {
    const r = await env.DB.prepare(
      "SELECT COUNT(d.key) AS n, MIN(d.key) AS first FROM logs l, json_each(l.json, '$.days') d WHERE l.uid = ?",
    ).bind(s.uid).first<{ n: number; first: string | null }>();
    return json({ n: r?.n ?? 0, first: r?.first ?? "" });
  }
  const [row, counts] = await Promise.all([
    env.DB.prepare("SELECT json FROM logs WHERE uid = ?").bind(s.uid).first<string>("json"),
    env.DB.prepare("SELECT year, n FROM cheer_counts WHERE uid = ?").bind(s.uid).all<{ year: number; n: number }>(),
  ]);
  // 3.7.1: cheers my crew sent me, by year (only mine to see)
  const cheers = Object.fromEntries(counts.results.map((r) => [String(r.year), r.n]));
  return json({ ...(row ? JSON.parse(row) : { days: {} }), cheers });
}

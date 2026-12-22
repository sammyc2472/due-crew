// The two calls a client makes all day: GET /board (everything a refresh
// shows, in one request) and POST /sync (everything a sync uploads, in
// one request). Plus the lazy reads: shared decks, a heatmap, settings.

import { accentOf, type Session } from "./auth";
import { handedTo, knocksQuery, withoutFlags } from "./social";
import * as B from "./bingo";
import * as C from "./cards";
import * as F from "./field";
import * as N from "./notices";
import * as P from "./plans";
import * as T from "./team";
import { SQUADS_MAX } from "./squads";
import * as V from "./validate";
import { ankiDay, query, Query, queryIf, Env, HttpError, json, nowSec, readJson, together } from "./util";

const SEEN_EVERY = 3600;  // users.last_seen is written at most hourly
const SQUADS_PER_SYNC = SQUADS_MAX;  // 3.9.5: the squads one person may be in

export const iso = (sec: number | null | undefined) => (sec ? new Date(sec * 1000).toISOString().replace(/\.\d{3}Z$/, "Z") : "");

/** users.last_seen, when it's an hour behind: with the request's other writes. */
function seenWrite(env: Env, uid: string, last: number | null): D1PreparedStatement[] {
  const now = nowSec();
  if (last !== null && last > now - SEEN_EVERY) return [];
  return [env.DB.prepare("UPDATE users SET last_seen = ? WHERE uid = ? AND (last_seen IS NULL OR last_seen <= ?)")
    .bind(now, uid, now - SEEN_EVERY)];
}

const FEED_DAYS = 14;
const FEED_MAX = 20;

/** 3.5, H: what the site's home lists since I was last there: who added me
 *  back, notes on days of plans I'm in, and saves by others to those plans
 *  (their one-line summaries). The last FEED_DAYS days, FEED_MAX items,
 *  newest first; nothing from a person I muted. Cheers and crewmates'
 *  exams come with the board already. */
async function feed(env: Env, uid: string) {
  const since = nowSec() - FEED_DAYS * 86400;
  const mine = `SELECT id FROM plans WHERE owner = ?1 UNION ${P.FOLLOWED} UNION ${P.COAUTHORED}`;
  const [back, notes, saves, sett, posted] = await env.DB.batch<any>([
    env.DB.prepare(
      `SELECT f.owner AS uid, f.at, u.name, u.emoji FROM friends f JOIN friends b ON b.owner = ?1 AND b.friend = f.owner
         JOIN users u ON u.uid = f.owner WHERE f.friend = ?1 AND f.at > ?2 AND f.at > b.at ORDER BY f.at DESC LIMIT ?3`).bind(uid, since, FEED_MAX),
    env.DB.prepare(
      `SELECT n.plan, p.name AS plan_name, n.day, n.text, n.at, n.uid, u.name, u.emoji FROM plan_notes n
         JOIN plans p ON p.id = n.plan LEFT JOIN users u ON u.uid = n.uid
        WHERE n.plan IN (${mine}) AND n.uid != ?1 AND n.at > ?2
          AND (p.listed != 1 OR n.uid = p.owner OR n.uid IN (SELECT e.uid FROM plan_editors e WHERE e.plan = n.plan AND e.accepted_at IS NOT NULL))
        ORDER BY n.at DESC LIMIT ?3`).bind(uid, since, FEED_MAX),
    env.DB.prepare(
      `SELECT l.plan, p.name AS plan_name, l.summary, l.at, l.uid, u.name FROM plan_log l
         JOIN plans p ON p.id = l.plan LEFT JOIN users u ON u.uid = l.uid
        WHERE l.plan IN (${mine}) AND l.uid != ?1 AND l.at > ?2 ORDER BY l.at DESC LIMIT ?3`).bind(uid, since, FEED_MAX),
    env.DB.prepare("SELECT json FROM settings WHERE uid = ?").bind(uid),
    // 3.7.3: what the authors posted to a plan I'm in
    env.DB.prepare(
      `SELECT t.plan, p.name AS plan_name, t.text, t.at, t.uid, u.name, u.emoji FROM plan_posts t
         JOIN plans p ON p.id = t.plan LEFT JOIN users u ON u.uid = t.uid
        WHERE t.plan IN (${mine}) AND t.uid != ?1 AND t.at > ?2 ORDER BY t.at DESC LIMIT ?3`).bind(uid, since, FEED_MAX),
  ]);
  let muted = new Set<string>();
  try { muted = new Set((JSON.parse((sett.results[0] as any)?.json || "{}").muted as string[]) || []); } catch { /* none */ }
  const items = [
    ...back.results.map((r: any) => ({ kind: "back", uid: r.uid, name: r.name || "?", emoji: r.emoji || "", at: r.at })),
    ...notes.results.map((r: any) => ({ kind: "note", uid: r.uid, name: r.name || "?", emoji: r.emoji || "", at: r.at,
                                        plan: r.plan, planName: r.plan_name, day: r.day, text: r.text })),
    ...saves.results.map((r: any) => ({ kind: "change", uid: r.uid, name: r.name || "?", at: r.at,
                                        plan: r.plan, planName: r.plan_name, summary: r.summary })),
    ...posted.results.map((r: any) => ({ kind: "post", uid: r.uid, name: r.name || "?", emoji: r.emoji || "", at: r.at,
                                         plan: r.plan, planName: r.plan_name, text: r.text })),
  ].filter((x) => !muted.has(x.uid));
  return items.sort((a, b) => b.at - a.at).slice(0, FEED_MAX).map((x) => ({ ...x, at: iso(x.at) }));
}

/** 3.8.2: a look from a settings doc (json_extract's text of it): what a Pip has
 *  on from the closet, as names (the add-on knows the things; a name it
 *  doesn't know it draws without). Up to LOOK_MAX short names, else none. */
export const LOOK_MAX = 8;
export function lookOf(v: unknown): string[] | null {
  let a: unknown = v;
  if (typeof v === "string") { try { a = JSON.parse(v); } catch { return null; } }
  if (!Array.isArray(a) || !a.length || a.length > LOOK_MAX) return null;
  return a.every((x) => typeof x === "string" && /^[a-z0-9]{2,16}$/.test(x)) ? (a as string[]) : null;
}

/** 3.9.6: a song of the moment from a settings doc (json_extract's text of it): the one
 *  song someone picked from Apple's catalog to show their crew. Title and artist (short,
 *  no control characters), the catalog's id, its page on Apple Music; and, when they hold,
 *  album, year, cover and the day it was picked (no preview: Apple's terms stream those only,
 *  and Anki can't, so 3.9.6 shows none). Links only on Apple's hosts, https, as given.
 *  Anything else: none. The add-on's songs.clean is the same rule. */
export const SONG_TEXT = 120, SONG_URL = 400;
const SONG_HOSTS = {
  url: /^(music|itunes|geo\.music)\.apple\.com$/,
  art: /^([a-z0-9-]+\.)*mzstatic\.com$/,
};
function songText(v: unknown): string | null {
  if (typeof v !== "string") return null;
  const t = v.trim();
  return t && t.length <= SONG_TEXT && !/[\u0000-\u001f\u007f]/.test(t) ? t : null;
}
function songUrl(v: unknown, host: RegExp): string | null {
  if (typeof v !== "string" || !v || v.length > SONG_URL || /[\u0000-\u001f\u007f ]/.test(v)) return null;
  try {
    const u = new URL(v);
    return u.protocol === "https:" && !u.username && !u.password && (u.port === "" || u.port === "443")
      && host.test(u.hostname.toLowerCase()) ? v : null;
  } catch { return null; }
}
export function songOf(v: unknown): Record<string, unknown> | null {
  let o: any = v;
  if (typeof v === "string") { try { o = JSON.parse(v); } catch { return null; } }
  if (!o || typeof o !== "object" || Array.isArray(o)) return null;
  const t = songText(o.t), a = songText(o.a), url = songUrl(o.url, SONG_HOSTS.url);
  const id = o.id;
  if (!t || !a || !url || typeof id !== "number" || !Number.isSafeInteger(id) || id <= 0) return null;
  const out: Record<string, unknown> = { t, a, id, url };
  const al = songText(o.al);
  if (al) out.al = al;
  if (typeof o.y === "number" && Number.isInteger(o.y) && o.y >= 1900 && o.y <= 2100) out.y = o.y;
  const art = songUrl(o.art, SONG_HOSTS.art);
  if (art) out.art = art;
  if (typeof o.at === "string" && /^\d{4}-\d{2}-\d{2}$/.test(o.at)) out.at = o.at;
  return out;
}

/** GET /board[?decks=1][&heat=1|DAY][&wk=2026-W40][&keep=1][&feed=1][&got=N][&pv=STAMP][&same=1]: me, the people I added (with
 *  their week and accent when they added me back, name and emoji only when they haven't
 *  yet), my cheers, my knocks. One request. keep=1 (3.2, the site's home)
 *  shows the cheers waiting and leaves them for Anki to play. got= (3.7.2)
 *  says which cheers the last reply delivered (its `cheersAt`): those go now,
 *  so a reply lost on the way loses no cheer. Without got= (older add-ons)
 *  cheers go as they're read. */
/** 3.11.0: a friend's week as `reader` may have it: an ask its owner sent to one person is handed to
 *  that person alone (and loses the name: the reader knows it's theirs by `mine`). The same object when
 *  nothing in it is for someone else. */
export function weekFor(week: any, reader: string, squads?: Set<string>): any {
  const tricky = week?.tricky;
  if (!Array.isArray(tricky) || !tricky.some((t) => t?.to || t?.sq)) return week;
  // 3.11.3: an ask for a squad is handed to its members (the reader's squads; only mutual friends get a week at all)
  const left = tricky.filter((t) => (!t?.to && !t?.sq) || t.to === reader || (t?.sq && !!squads?.has(t.sq)))
    .map((t) => { if (!t?.to && !t?.sq) return t; const { to: _to, sq: _sq, ...rest } = t; return { ...rest, mine: true }; });
  const out = { ...week };
  if (left.length) out.tricky = left;
  else delete out.tricky;
  return out;
}

export async function board(req: Request, s: Session, env: Env): Promise<Response> {
  const params = new URL(req.url).searchParams;
  const withDecks = params.get("decks") === "1";
  const keep = params.get("keep") === "1";
  const gotRaw = params.get("got");
  const acks = !keep && gotRaw !== null;  // 3.7.2: cheers go when the next request says they arrived
  const got = Number(gotRaw) || 0;
  const db = env.DB;
  const rowsOf = (rows: any[]) => rows;
  const pv = params.get("pv");
  const plansToo = !keep && (withDecks || pv !== null);
  // The foundations round (Dec 2026): each await on the database is a wait of its own, so everything that needs
  // no other answer is asked in one trip; what depends on it (a plan's docs, my teams) in the next, side by
  // side; and what's written, together at the end. trips.test.ts counts them: a new part joins one of these.
  const [, [me], friendRows, cheerRows, mySquadIds, knocks, notices, thanks, stamp, invites, mine, first, bingo] = await together(env,
    queryIf(acks && got > 0, () => query(db.prepare("DELETE FROM cheers WHERE to_uid = ? AND at <= ?").bind(s.uid, Math.floor(got)), rowsOf)),
    // 3.8.2: and what my own Pip has on (the site's rows draw it), from the same settings row
    query(db.prepare(
      `SELECT u.uid, u.name, u.emoji, u.code, u.client_version, u.last_seen, w.doc, w.updated_at,
         t.at AS sat, json_extract(t.json, '$.muted') AS muted, json_extract(t.json, '$.sev_look') AS look,
         json_extract(t.json, '$.song') AS song FROM users u
       LEFT JOIN weeks w ON w.uid = u.uid LEFT JOIN settings t ON t.uid = u.uid WHERE u.uid = ?`).bind(s.uid), rowsOf),
    // a week leaves the server only for someone its owner added; 3.8.1: so
    // does their accent (from their settings: their Pip wears it in a study room);
    // 3.8.2: and what their Pip has on from the closet (its look)
    query(db.prepare(
      `SELECT f.friend AS uid, u.name, u.emoji, b.owner IS NOT NULL AS mutual, w.doc, w.updated_at,
         json_extract(t.json, '$.accent') AS accent, json_extract(t.json, '$.sev_look') AS look,
         json_extract(t.json, '$.song') AS song
       FROM friends f JOIN users u ON u.uid = f.friend
       LEFT JOIN friends b ON b.owner = f.friend AND b.friend = ?1
       LEFT JOIN weeks w ON w.uid = f.friend AND b.owner IS NOT NULL
       LEFT JOIN settings t ON t.uid = f.friend AND b.owner IS NOT NULL
       WHERE f.owner = ?1 ORDER BY f.at, f.friend`).bind(s.uid), rowsOf),
    query(db.prepare(
      `SELECT c.from_uid, c.emoji, c.note, c.luck, c.guid, c.doodle, c.at FROM cheers c WHERE c.to_uid = ?`).bind(s.uid), rowsOf),
    // 3.11.3: the squads I'm in: an ask a friend sent to one of them is mine to read (weekFor)
    query(db.prepare("SELECT squad FROM members WHERE uid = ?").bind(s.uid), (rows) => rows.map((r) => r.squad as string)),
    knocksQuery(env, s.uid),
    N.boardQuery(env),  // 3.2.1
    // 3.9.11: an add-on's refresh says who a hook of mine helped, once (the site's home has no place for it)
    queryIf(!keep, () => C.thanksQuery(env, s.uid)),
    // 3.7.3: every add-on refresh carries a stamp of my plans (below)
    queryIf(plansToo, () => P.stampQuery(env, s.uid)),
    // 3.8.1: the site's home lists my invites to co-write a plan, and plans offered to me
    queryIf(keep, () => P.invitesQuery(env, s.uid)),
    queryIf(!keep, () => T.mineQuery(env, s.uid)),
    queryIf(withDecks, () => firstQuery(env, s.uid, keep, params.get("heat") || "")),
    queryIf(withDecks && !keep, () => B.memberQuery(env, s.uid, params.get("wk"))),
  );
  if (!me) throw new HttpError(401, "auth");
  const later: D1PreparedStatement[] = seenWrite(env, s.uid, me.last_seen ?? null);
  const mySquads = new Set(mySquadIds);
  const friends = friendRows.map((f) => f.mutual
    ? { uid: f.uid, name: f.name || "?", emoji: f.emoji || "", mutual: true,
        week: f.doc ? weekFor(JSON.parse(f.doc), s.uid, mySquads) : null, updatedAt: iso(f.updated_at),
        ...(accentOf(f.accent) ? { accent: f.accent as string } : {}),  // none, or not one of ours: none
        ...(lookOf(f.look) ? { look: lookOf(f.look) } : {}),
        ...(songOf(f.song) ? { song: songOf(f.song) } : {}) }  // 3.9.6: their song of the moment
    : { uid: f.uid, name: f.name || "?", emoji: f.emoji || "", mutual: false });
  const byUid = new Map(friends.map((f) => [f.uid, f]));
  // 3.8.1 (the audit): someone I muted: their cheer goes as if read, on every screen
  let muted = new Set<string>();
  try { const m = JSON.parse(me.muted || "[]"); if (Array.isArray(m)) muted = new Set(m.filter((x) => typeof x === "string")); } catch { /* none */ }
  const cheers = [];
  for (const c of cheerRows) {
    const from = byUid.get(c.from_uid);
    if (!from?.mutual || muted.has(c.from_uid)) continue;  // added me once, not any more (or never back), or muted: dropped
    cheers.push({ from: c.from_uid, name: from.name, emoji: c.emoji, note: c.note || "",
                  luck: c.luck === 1, guid: c.guid || "", at: iso(c.at),
                  ...(c.doodle ? { doodle: JSON.parse(c.doodle) } : {}) });  // 3.9.1: written by validate.doodle
  }
  const cheersAt = Math.max(0, ...cheerRows.map((c) => Number(c.at) || 0));
  if (!keep && !acks) {
    // delivered, or no longer deliverable: either way done. Only the ones
    // read go: a cheer landing mid-request waits for the next refresh.
    later.push(...cheerRows.map((c) => db.prepare(
      "DELETE FROM cheers WHERE to_uid = ? AND from_uid = ? AND at = ?").bind(s.uid, c.from_uid, c.at)));
  }
  const out: Record<string, unknown> = {
    me: { uid: me.uid, name: me.name || "", emoji: me.emoji || "", code: me.code || "",
          week: me.doc ? JSON.parse(me.doc) : null, updatedAt: iso(me.updated_at),
          ...(lookOf(me.look) ? { look: lookOf(me.look) } : {}),  // 3.8.2: as my crew sees it
          ...(songOf(me.song) ? { song: songOf(me.song) } : {}) },  // 3.9.6: my song, as my crew sees it
    friends, cheers, cheersAt, knocks,
    notice: N.forBoard(notices, me.client_version ?? null),  // 3.2.1
    settingsAt: me.sat || "",  // 3.7.1: an add-on pulls a save it hasn't seen
    tipMax: V.TIP_MAX,  // 3.11.3: a tip may be this long; an add-on writes longer than a line only after it reads this
    askSq: true,  // 3.11.3: an ask may name one squad of mine; an add-on sends one only after it reads this
    askTo: V.TRICKY_MAX,  // 3.11.0: an ask may name who it's for, and this many stay open; an add-on asks one person only after it reads this
    errs: true,  // 3.9.9: a sync may carry error counts (field.ts); an add-on sends none till it reads this
  };
  if (thanks?.length) {
    out.thanks = thanks;
    later.push(...C.thanksTold(env, s.uid, thanks));
  }
  if (first) out.decks = first.decks;
  // 3.6: the squads I'm in, so an add-on whose config was reset finds them;
  // 3.11.3: and, of each, the members who are my mutual friends: who an ask for that squad reaches
  if (first && !keep) out.squads = first.squads;
  if (first?.heat) out.heat = first.heat;
  if (invites) out.planInvites = invites;
  // 3.1: the plans I follow, and offers; the site's home (keep=1) reads its plans from /plans/mine.
  // 3.7.3: every add-on refresh carries a stamp of them (pv=, what it last saw);
  // the plans come again only when it moved, so an author's save reaches
  // followers at their next refresh with no request of its own
  const plansPart = async () => {
    if (!stamp) return;
    const now = await P.planStamp(stamp);
    // 3.8.1: an add-on that keeps the docs it has (same=1) gets none on the day's
    // first refresh when nothing moved: the counts and posts come, each doc doesn't
    const same = params.get("same") === "1" && pv === now;
    if (withDecks || pv !== now) Object.assign(out, await P.forBoard(env, s.uid, stamp, later, same));
    out.pv = now;
  };
  // side by side: none of these waits for another
  const [, card, teams, news] = await Promise.all([
    plansPart(),
    B.forMember(env, params.get("wk"), bingo),  // 3.6: squad bingo's card for my week (wk=2026-W40), when I'm in a squad
    T.forBoard(env, s.uid, mine ?? [], muted),  // 3.7.3: the teams I'm on: counts for the Plan tab and the Team badge
    keep && params.get("feed") === "1" ? feed(env, s.uid) : undefined,  // 3.5, H: only the site's home asks
  ]);
  if (card) out.bingo = card;
  if (teams) out.teams = teams;
  if (news) out.feed = news;
  if (later.length) await db.batch(later);
  return json(out);
}

/** What only the day's first refresh asks (decks=1): shared decks, the squads I'm in, the crew's heat maps. */
function firstQuery(env: Env, uid: string, keep: boolean, heat: string) {
  // 3.11.5: the crew's heat maps, for the add-on's panel (heat=1 on the day's first): each mutual friend who
  // shares one, a day as a level (0 to 4), never a count; mine isn't in it (my Anki has it)
  // heat=<day>: only their days from that day on (the add-on keeps the rest: a day's reply is a few days a friend)
  const heatToo = heat === "1" || /^\d{4}-\d{2}-\d{2}$/.test(heat);
  const parts: [Query<Record<string, unknown>>, Query<unknown[] | undefined>, Query<Record<string, Record<string, number>> | undefined>] = [
    decksQuery(env, uid),
    queryIf(!keep, () => ({
      stmts: [
        env.DB.prepare("SELECT q.id, q.name, q.founder FROM members m JOIN squads q ON q.id = m.squad WHERE m.uid = ? ORDER BY m.joined_at LIMIT ?")
          .bind(uid, SQUADS_MAX),
        env.DB.prepare(
          `SELECT m.squad, m.uid FROM members m
           JOIN friends f ON f.owner = ?1 AND f.friend = m.uid JOIN friends b ON b.owner = m.uid AND b.friend = ?1
           WHERE m.squad IN (SELECT squad FROM members WHERE uid = ?1) ORDER BY m.squad, m.uid`).bind(uid),
      ],
      read: ([squads, reach]) => squads.map((q) => ({ ...q, crew: reach.filter((r) => r.squad === q.id).map((r) => r.uid as string) })),
    })),
    queryIf(heatToo, () => heatQuery(env, uid, heat === "1" ? "" : heat)),
  ];
  return {
    stmts: parts.flatMap((p) => p.stmts),
    read: (rows: any[][]) => {
      let at = 0;
      const [decks, squads, heatOf] = parts.map((p) => p.read(rows.slice(at, (at += p.stmts.length))));
      return { decks, squads, heat: heatOf } as { decks: Record<string, unknown>; squads?: unknown[]; heat?: Record<string, Record<string, number>> };
    },
  };
}

/** A day's answers as its shade: the add-on's HEAT_LEVELS (board/windows.py), restated. */
export const HEAT_LEVELS: [number, number][] = [[1, 1], [10, 2], [50, 3], [150, 4]];
export const HEAT_MAX = 200;  // friends' maps in one reply
export function heatLevel(n: number): number {
  let level = 0;
  for (const [from, lvl] of HEAT_LEVELS) if (n >= from) level = lvl;
  return level;
}

/** {uid: {day: level}} for my mutual friends who share a heat map: the days they studied, nothing for the rest. */
export const HEAT_DAYS = 130;  // how far back a whole reply goes: what the add-on draws and a little

const heatQuery = (env: Env, uid: string, since: string) => query(env.DB.prepare(
  `SELECT h.uid, h.json FROM friends f JOIN friends b ON b.owner = f.friend AND b.friend = ?1
     JOIN heatmaps h ON h.uid = f.friend WHERE f.owner = ?1 ORDER BY f.at, f.friend LIMIT ?2`,
).bind(uid, HEAT_MAX), (rows) => heatOf(rows, since));

function heatOf(rows: { uid: string; json: string }[], since: string): Record<string, Record<string, number>> {
  const from = since || new Date(Date.now() - HEAT_DAYS * 86400000).toISOString().slice(0, 10);
  const out: Record<string, Record<string, number>> = {};
  for (const r of rows) {
    let counts: unknown = null;
    try { counts = JSON.parse(r.json)?.counts; } catch { /* none */ }
    if (!counts || typeof counts !== "object") continue;
    const days: Record<string, number> = {};
    for (const [day, n] of Object.entries(counts as Record<string, unknown>)) {
      const lvl = typeof n === "number" ? heatLevel(n) : 0;
      if (lvl && day >= from) days[day] = lvl;
    }
    out[r.uid] = days;
  }
  return out;
}

const decksQuery = (env: Env, uid: string): Query<Record<string, unknown>> => query(env.DB.prepare(
  `SELECT d.uid, d.json FROM decks d WHERE d.uid = ?1 OR d.uid IN
     (SELECT f.friend FROM friends f JOIN friends b ON b.owner = f.friend AND b.friend = ?1 WHERE f.owner = ?1)`,
).bind(uid), (rows) => Object.fromEntries(rows.map((r) => [r.uid, JSON.parse(r.json)])));

/** GET /decks: shared-deck progress, mine and my mutual friends'. */
export async function getDecks(s: Session, env: Env): Promise<Response> {
  return json({ decks: (await together(env, decksQuery(env, s.uid)))[0] });
}

/** GET /heatmap/{uid}: mine, or a mutual friend's. {counts: null} when
 *  they don't share one. */
export async function getHeatmap(s: Session, env: Env, [uid]: string[]): Promise<Response> {
  if (uid !== s.uid) {
    const n = await env.DB.prepare(
      "SELECT COUNT(*) AS n FROM friends WHERE (owner = ?1 AND friend = ?2) OR (owner = ?2 AND friend = ?1)",
    ).bind(s.uid, uid).first<number>("n");
    if (n !== 2) throw new HttpError(403, "not_friends");
  }
  const row = await env.DB.prepare("SELECT json FROM heatmaps WHERE uid = ?").bind(uid).first<string>("json");
  return json({ counts: row ? JSON.parse(row).counts : null });
}

/** POST /sync: whatever changed since the last one, in one body. Each part
 *  is optional, and a part the server already holds verbatim isn't written:
 *  an unchanged day costs no writes. */
export async function sync(req: Request, s: Session, env: Env): Promise<Response> {
  const body = await readJson(req);
  for (const k of Object.keys(body)) {
    if (!["profile", "week", "decks", "heatmap", "squads", "settings", "plans", "knows", "stuck", "log", "team", "due",
          "errs"].includes(k)) throw V.bad("sync");
  }
  // validate everything before writing anything
  const profile = "profile" in body ? V.profile(body.profile) : null;
  const weekDoc = "week" in body ? V.week(body.week) : null;
  const decks = "decks" in body ? JSON.stringify(V.decks(body.decks)) : null;
  const heat = "heatmap" in body ? (body.heatmap === null ? null : JSON.stringify(V.heatmap(body.heatmap))) : undefined;
  // a sync's settings win as they always did (3.8.1's base is PUT /settings's)
  const settings = "settings" in body ? { ...V.settingsDoc(body.settings), base: undefined } : null;
  const planProgress = "plans" in body ? P.progressPart(body.plans) : null;  // 3.1
  const knows = "knows" in body ? C.knowsPart(body.knows) : null;           // 3.2
  const stuck = "stuck" in body ? C.stuckPart(body.stuck) : null;
  const due = "due" in body ? C.duePart(body.due) : null;                   // 3.9.0
  const log = "log" in body ? C.logPart(body.log) : null;
  const team = "team" in body ? T.teamPart(body.team) : null;               // 3.7.3
  const errs = "errs" in body ? F.errsPart(body.errs) : null;               // 3.9.9
  let squads: { row: ReturnType<typeof V.memberRow>; ids: string[] } | null = null;
  if ("squads" in body) {
    const sq = body.squads;
    if (!V.isObj(sq) || !Array.isArray(sq.ids) || sq.ids.length > SQUADS_PER_SYNC
        || !sq.ids.every((x) => V.isStr(x, 40, 1))) throw V.bad("squads");
    squads = { row: V.memberRow(sq.row), ids: [...new Set(sq.ids as string[])] };
  }

  const db = env.DB;
  const now = nowSec();
  const wrote: Record<string, boolean> = {};
  let week: string | null = null;
  // 3.0.1: a flag a crewmate has tipped stays down. A tip still waiting
  // for me means I haven't read it, so my client doesn't know yet, and
  // this sync would put the flag back up.
  // Dec 2026: an ask for one person or one squad stays down only for a tip from someone it was handed to
  const asks = Array.isArray(weekDoc?.tricky) ? weekDoc.tricky as { guid: string; to?: string; sq?: string }[] : [];
  const flags = [...new Set(asks.map((t) => t.guid))];
  // everything this sync compares with, in one trip (as board())
  const [tips, [have], member, plansOf, teamOf, knowsHave] = await together(env,
    queryIf(flags.length, () => query(db.prepare(
      `SELECT c.guid, c.from_uid FROM cheers c WHERE c.to_uid = ?1 AND c.guid IN (${flags.map((_, i) => `?${i + 2}`).join(",")})
       AND EXISTS (SELECT 1 FROM friends f WHERE f.owner = c.from_uid AND f.friend = ?1)`,
    ).bind(s.uid, ...flags), (rows: { guid: string; from_uid: string }[]) => rows)),
    query(db.prepare(`SELECT u.name, u.emoji, u.client_version, u.tz, u.rollover, u.last_seen, w.doc AS week,
                d.json AS decks, h.json AS heat, st.v AS sv, st.at AS sat, st.json AS sjson, lg.json AS log
                FROM users u LEFT JOIN weeks w ON w.uid = u.uid LEFT JOIN decks d ON d.uid = u.uid
                LEFT JOIN heatmaps h ON h.uid = u.uid LEFT JOIN settings st ON st.uid = u.uid
                LEFT JOIN logs lg ON lg.uid = u.uid
                WHERE u.uid = ?`).bind(s.uid), (rows) => rows),
    queryIf(squads?.ids.length, () => query(db.prepare(
      `SELECT squad FROM members WHERE uid = ? AND squad IN (${squads!.ids.map(() => "?").join(",")})`,
    ).bind(s.uid, ...squads!.ids), (rows) => new Set(rows.map((m) => m.squad as string)))),
    queryIf(planProgress, () => P.progressQuery(env, s.uid, planProgress!)),
    queryIf(team, () => T.teamQuery(env, s.uid, team!)),
    // a ceiling on what one person keeps: past it, new ones aren't taken
    queryIf(knows?.add.length && !knows.reset, () => query(db.prepare("SELECT COUNT(*) AS n FROM knows WHERE uid = ?").bind(s.uid), ([r]) => (r?.n as number) ?? 0)),
  );
  if (!have) throw new HttpError(401, "auth");
  if (weekDoc) {
    const tippers = new Map<string, string[]>();  // a flagged card: who has a tip on it waiting for me
    for (const r of tips ?? []) tippers.set(r.guid, [...(tippers.get(r.guid) ?? []), r.from_uid]);
    const inSquad = new Map<string, Set<string>>();  // a tipper's squads, read only when a tipped ask was for one
    const sqs = [...new Set(asks.filter((t) => t.sq && tippers.has(t.guid)).map((t) => t.sq as string))];
    if (sqs.length) {
      const who = [...new Set(asks.filter((t) => t.sq).flatMap((t) => tippers.get(t.guid) ?? []))].slice(0, 80);
      const rows = await db.prepare(
        `SELECT uid, squad FROM members WHERE squad IN (${sqs.map((_, i) => `?${i + 1}`).join(",")})
         AND uid IN (${who.map((_, i) => `?${i + 1 + sqs.length}`).join(",")})`,
      ).bind(...sqs, ...who).all<{ uid: string; squad: string }>();
      for (const r of rows.results) inSquad.set(r.uid, (inSquad.get(r.uid) ?? new Set()).add(r.squad));
    }
    const none = new Set<string>();
    week = JSON.stringify(withoutFlags(weekDoc, new Set(tippers.keys()),
      (t) => (tippers.get(t.guid as string) ?? []).some((by) => handedTo(t, by, inSquad.get(by) ?? none))));
  }
  const writes: D1PreparedStatement[] = [];

  if (profile) {
    const sets: string[] = [];
    const vals: unknown[] = [];
    for (const [k, v] of Object.entries(profile)) {
      if (have[k] !== v) {
        sets.push(`${k} = ?`);
        vals.push(v);
      }
    }
    wrote.profile = sets.length > 0;
    if (sets.length) writes.push(db.prepare(`UPDATE users SET ${sets.join(", ")} WHERE uid = ?`).bind(...vals, s.uid));
  }
  if (week !== null) {
    wrote.week = week !== have.week;
    if (wrote.week) {
      writes.push(db.prepare(
        `INSERT INTO weeks (uid, doc, updated_at) VALUES (?, ?, ?)
         ON CONFLICT(uid) DO UPDATE SET doc = excluded.doc, updated_at = excluded.updated_at`).bind(s.uid, week, now));
    }
  }
  if (decks !== null) {
    wrote.decks = decks !== have.decks;
    if (wrote.decks) {
      writes.push(db.prepare(
        "INSERT INTO decks (uid, json) VALUES (?, ?) ON CONFLICT(uid) DO UPDATE SET json = excluded.json").bind(s.uid, decks));
    }
  }
  if (heat !== undefined) {
    wrote.heatmap = heat !== (have.heat ?? null);
    if (wrote.heatmap) {
      writes.push(heat === null
        ? db.prepare("DELETE FROM heatmaps WHERE uid = ?").bind(s.uid)
        : db.prepare("INSERT INTO heatmaps (uid, json) VALUES (?, ?) ON CONFLICT(uid) DO UPDATE SET json = excluded.json")
          .bind(s.uid, heat));
    }
  }
  if (settings) {
    wrote.settings = !(have.sv === settings.v && have.sat === settings.at && have.sjson === settings.json);
    if (wrote.settings) writes.push(putSettingsStmt(env, s.uid, settings));
  }

  // squad rows: an UPDATE, never an insert. A row can't make me a member;
  // only a join does (the bug where Remove undid itself, 2.3.0-2.5.0).
  let gone: string[] = [];
  const squadAt: number[] = [];
  if (squads && member) {
    const r = squads.row;
    gone = squads.ids.filter((id) => !member.has(id));
    for (const id of member) {
      squadAt.push(writes.length);
      writes.push(db.prepare(
        `UPDATE members SET name = COALESCE(?3, name), day = ?4, reviews = ?5, study_time_ms = ?6,
           accuracy = ?7, streak = ?8, week = ?9, emoji = ?10, new_cards = ?11, updated_at = ?12, play = ?13
         WHERE squad = ?1 AND uid = ?2 AND NOT (name IS COALESCE(?3, name) AND day IS ?4
           AND reviews IS ?5 AND study_time_ms IS ?6 AND accuracy IS ?7 AND streak IS ?8
           AND week IS ?9 AND emoji IS ?10 AND new_cards IS ?11 AND play IS ?13)`,
      ).bind(id, s.uid, r.name, r.day, r.reviews, r.study_time_ms, r.accuracy, r.streak, r.week,
             r.emoji, r.new_cards, now, r.play));
    }
  }
  if (planProgress) {
    // 3.7.2: my history's day is my Anki day (this sync's clock, else the last one)
    const pw = plansOf?.(ankiDay(now, profile?.tz ?? have.tz, profile?.rollover ?? have.rollover)) ?? [];
    wrote.plans = pw.length > 0;
    writes.push(...pw);
  }
  if (team) {
    const tw = teamOf ?? [];
    wrote.team = tw.length > 0;
    writes.push(...tw);
  }
  if (knows && knows.add.length) {
    knows.add = knows.add.slice(0, Math.max(0, C.KNOWS_MAX - (knowsHave ?? 0) + knows.del.length));
  }
  if (knows) {
    const kw = C.knowsWrites(env, s.uid, knows);
    wrote.knows = kw.length > 0;
    writes.push(...kw);
  }
  if (log) {
    const next = C.logMerge(have.log ?? null, log);
    wrote.log = next !== null;
    if (next !== null) {
      writes.push(db.prepare(
        "INSERT INTO logs (uid, json, at) VALUES (?, ?, ?) ON CONFLICT(uid) DO UPDATE SET json = excluded.json, at = excluded.at",
      ).bind(s.uid, next, now));
    }
  }
  if (errs) {
    // 3.9.9: what went wrong, added up by day, version and code; the days in my last 7, by my Anki day
    const ew = F.errsWrites(env, errs, ankiDay(now, profile?.tz ?? have.tz, profile?.rollover ?? have.rollover));
    wrote.errs = ew.length > 0;
    writes.push(...ew);
  }
  writes.push(...seenWrite(env, s.uid, have.last_seen ?? null));
  // side by side. 3.2: the cards I'm stuck on: who has them down, and their tips (3.9.0: and the cards due
  // today). All of it is my friends' rows, and a sync writes only mine
  const [results, cards] = await Promise.all([
    writes.length ? db.batch(writes) : [],  // one transaction
    stuck || due ? C.forStuck(env, s.uid, [...new Set([...(stuck ?? []), ...(due ?? [])])]) : undefined,
  ]);
  // a row UPDATE that matched nothing had nothing new to say
  if (squads) wrote.squads = squadAt.some((i) => (results[i].meta.changes ?? 0) > 0);
  // logAll: this server keeps the whole log, so the add-on's history import moves on
  return json({ ok: true, gone, wrote, logAll: true, ...(C.logCut(have.log) ? { logCut: true } : {}), ...(cards ? { cards } : {}) });
}

// ---- settings (2.13): mine only ----

function putSettingsStmt(env: Env, uid: string, s: { v: number; at: string; json: string; base?: number }) {
  // the same save again writes nothing (3.7.2); each save that writes moves rev (3.8.1).
  // With `base`, only over the rev it started from: someone saved since, it writes nothing
  return env.DB.prepare(
    `INSERT INTO settings (uid, v, at, json, rev) VALUES (?1, ?2, ?3, ?4, 1)
     ON CONFLICT(uid) DO UPDATE SET v = excluded.v, at = excluded.at, json = excluded.json, rev = settings.rev + 1
       WHERE NOT (settings.v IS excluded.v AND settings.at IS excluded.at AND settings.json IS excluded.json)
         AND (?5 IS NULL OR settings.rev = ?5)`,
  ).bind(uid, s.v, s.at, s.json, s.base ?? null);
}

type SettingsRow = { v: number; at: string; json: string; rev: number };
const docOf = (row: SettingsRow) => ({ v: row.v, at: row.at, settings: JSON.parse(row.json), rev: row.rev });

export async function getSettings(s: Session, env: Env): Promise<Response> {
  const row = await env.DB.prepare("SELECT v, at, json, rev FROM settings WHERE uid = ?").bind(s.uid).first<SettingsRow>();
  if (!row) throw new HttpError(404, "no_settings");
  return json(docOf(row));
}

/** PUT /settings {v, at, settings, base?}: 3.8.1 (the audit, #2), with `base` (the rev
 *  the client last saw): written only if nobody saved since; else 409 `conflict` with
 *  the current doc ({v, at, settings, rev}), for the client to merge and save over.
 *  The same doc again is no conflict. Without `base` (older add-ons), the save wins. */
export async function putSettings(req: Request, s: Session, env: Env): Promise<Response> {
  const doc = V.settingsDoc(await readJson(req));
  const r = await putSettingsStmt(env, s.uid, doc).run();
  const row = await env.DB.prepare("SELECT v, at, json, rev FROM settings WHERE uid = ?").bind(s.uid).first<SettingsRow>();
  if (!r.meta.changes && row && doc.base !== undefined && row.rev !== doc.base
      && !(row.v === doc.v && row.at === doc.at && row.json === doc.json)) {
    throw new HttpError(409, "conflict", docOf(row));
  }
  return json({ ok: true, rev: row?.rev ?? 0 });
}

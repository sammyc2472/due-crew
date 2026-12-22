// Fixed-window counters in D1. One upsert per hit; enough at this scale. And, for the two requests
// made all day (a refresh, a sync), Cloudflare's own counter, which costs no trip to the database.

import { Env, HttpError, nowSec } from "./util";

/** Count one hit on `key`; true while the window's count is within `max`. */
export async function hit(env: Env, key: string, max: number, windowSec: number): Promise<boolean> {
  const now = nowSec();
  const stale = now - windowSec;
  const row = await env.DB.prepare(
    `INSERT INTO limits (key, count, window_start) VALUES (?1, 1, ?2)
     ON CONFLICT(key) DO UPDATE SET
       count = CASE WHEN window_start <= ?3 THEN 1 ELSE count + 1 END,
       window_start = CASE WHEN window_start <= ?3 THEN ?2 ELSE window_start END
     RETURNING count`,
  ).bind(key, now, stale).first<{ count: number }>();
  return (row?.count ?? 1) <= max;
}

/** The window's count so far, without counting. */
export async function peek(env: Env, key: string, windowSec: number): Promise<number> {
  const row = await env.DB.prepare("SELECT count, window_start FROM limits WHERE key = ?")
    .bind(key).first<{ count: number; window_start: number }>();
  if (!row || row.window_start <= nowSec() - windowSec) return 0;
  return row.count;
}

export async function limitOrThrow(env: Env, key: string, max: number, windowSec: number): Promise<void> {
  if (!(await hit(env, key, max, windowSec))) throw new HttpError(429, "slow_down", { retryAfter: windowSec });
}

export const OFTEN_SEC = 60;  // the binding's own period (wrangler.toml, `ratelimits`)

/** Whether `key` has asked more than wrangler.toml's `OFTEN` allows this minute. Asked before the
 *  database is, so a client gone wrong in a loop costs nearly nothing. The count is kept where the
 *  Worker runs and is approximate: a ceiling on a runaway, never a quota anyone should notice.
 *  No binding, or one that fails: nobody is turned away for it. */
export async function tooOften(env: Env, key: string): Promise<boolean> {
  if (!env.OFTEN) return false;
  try {
    return !(await env.OFTEN.limit({ key })).success;
  } catch {
    return false;
  }
}

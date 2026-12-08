// Shapes. Every field is checked here, and what the client used to coerce
// on read is coerced here on write, so the board only ever returns clean
// data.

import { HttpError } from "./util";

export type Json = null | boolean | number | string | Json[] | { [k: string]: Json };
type Obj = Record<string, unknown>;

export const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
export const NAME_MAX = 60;
export const NOTE_MAX = 80;
/** 3.11.3: a tip on a card has room to explain: a paragraph, still one run of words (no line breaks kept). */
export const TIP_MAX = 400;
export const EMOJI_MAX = 16;      // UTF-16 units, as the rules' size() counted them
export const GUID_MAX = 40;
export const TRICKY_MAX = 12;  // 3.11.0: asks go to one person too, so more of them stay open (it was 3)
export const WEEK_DAYS_MAX = 9;   // eight days, and tomorrow for a friend ahead of me
export const DECKS_MAX = 200;
export const SIG_MAX = 20;
export const SQUAD_NAME_MAX = 24;
export const HOST_MAX = 128;

export const bad = (what: string) => new HttpError(400, "bad_" + what);

export const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);
export const isInt = (v: unknown, lo = 0, hi = Number.MAX_SAFE_INTEGER): v is number =>
  typeof v === "number" && Number.isInteger(v) && v >= lo && v <= hi;
export const isStr = (v: unknown, max: number, min = 0): v is string =>
  typeof v === "string" && v.length >= min && v.length <= max;
export const isDate = (v: unknown): v is string => typeof v === "string" && DATE_RE.test(v) && !isNaN(Date.parse(v))
  && new Date(v + "T00:00:00Z").toISOString().slice(0, 10) === v;  // Date.parse takes 2026-02-31; Python doesn't
export const isIso = (v: unknown): v is string => isStr(v, 40, 10) && !isNaN(Date.parse(v as string));

/** Any one emoji: no letters, digits or spaces, at most 16 UTF-16 units
 *  (rules-v8). The client keeps exactly one cluster; this is the floor. */
export function isEmoji(v: unknown): v is string {
  return typeof v === "string" && v.length >= 1 && v.length <= EMOJI_MAX && /^[^A-Za-z0-9 ]+$/.test(v);
}

/** One printable line; what clean_note does in the client. */
export function oneLine(v: string, max: number): string {
  // eslint-disable-next-line no-control-regex
  return v.split(/\s+/).join(" ").trim().replace(/[\u0000-\u001f\u007f-\u009f]/g, "").slice(0, max);
}

export function displayName(v: unknown): string {
  if (!isStr(v, NAME_MAX, 1) || !v.trim()) throw bad("name");
  return oneLine(v, NAME_MAX);
}

/** The profile fields a sync carries. */
export function profile(v: unknown) {
  if (!isObj(v)) throw bad("profile");
  const out: { name?: string; emoji?: string | null; client_version?: string; tz?: number; rollover?: number } = {};
  if ("name" in v) out.name = displayName(v.name);
  if ("emoji" in v) {
    if (v.emoji !== null && v.emoji !== "" && !isEmoji(v.emoji)) throw bad("emoji");
    out.emoji = v.emoji ? (v.emoji as string) : null;
  }
  if ("clientVersion" in v) {
    if (!isStr(v.clientVersion, 20)) throw bad("client_version");
    out.client_version = v.clientVersion;
  }
  if ("tz" in v) {
    if (!isInt(v.tz, -900, 900)) throw bad("tz");
    out.tz = v.tz;
  }
  if ("rollover" in v) {
    if (!isInt(v.rollover, 0, 23)) throw bad("rollover");
    out.rollover = v.rollover;
  }
  return out;
}

function day(v: unknown): Obj {
  if (!isObj(v)) throw bad("week");
  const out: Obj = {};
  for (const k of Object.keys(v)) {
    const x = v[k];
    switch (k) {
      case "studied":
        if (typeof x !== "boolean") throw bad("week");
        out[k] = x;
        break;
      case "reviews": case "studyTimeMs": case "streak": case "newCards":
        if (!isInt(x)) throw bad("week");
        out[k] = x;
        break;
      case "accuracy":
        if (typeof x !== "number" || !(x >= 0 && x <= 100)) throw bad("week");
        out[k] = x;
        break;
      case "status":
        if (!isStr(x, NOTE_MAX)) throw bad("week");
        if (x) out[k] = oneLine(x, NOTE_MAX);
        break;
      default:
        throw bad("week");
    }
  }
  return out;
}

export function room(v: unknown): Obj {
  if (!isObj(v) || !isStr(v.host, HOST_MAX, 1) || !isIso(v.start)
      || !isInt(v.rounds, 1, 8) || !isInt(v.round, 5, 90) || !isInt(v.brk, 0, 30)) throw bad("room");
  return { host: v.host, start: v.start, rounds: v.rounds, round: v.round, brk: v.brk };
}

/** The week doc (2.9's shared/week): my last eight days in one document,
 *  plus what rides it. 3.0: a flagged card is its note guid, the deck's
 *  name and the day, never the card's text; crewmates read the text from
 *  their own copy of the note. */
export function week(v: unknown): Obj {
  if (!isObj(v)) throw bad("week");
  const out: Obj = { v: 1, days: {}, paused: false };
  for (const k of Object.keys(v)) {
    const x = v[k];
    switch (k) {
      case "v":
        break;
      case "days": {
        if (!isObj(x) || Object.keys(x).length > WEEK_DAYS_MAX) throw bad("week");
        const days: Obj = {};
        for (const [lb, d] of Object.entries(x)) {
          if (!isDate(lb)) throw bad("week");
          days[lb] = day(d);
        }
        out.days = days;
        break;
      }
      case "paused":
        if (typeof x !== "boolean") throw bad("week");
        out.paused = x;
        break;
      case "examDate": case "awayFrom": case "awayTo":
        if (!isDate(x)) throw bad("week");
        out[k] = x;
        break;
      case "liveUntil":
        if (!isIso(x)) throw bad("week");
        out[k] = x;
        break;
      case "examSet": {
        // 3.11.5: what's on my exam, when I share it: topics (my deck's tag names) and deck names, never a card
        if (!isObj(x) || Object.keys(x).some((n) => n !== "tags" && n !== "decks")) throw bad("week");
        const list = (v: unknown, cap: number, len: number): string[] => {
          if (v === undefined) return [];
          if (!Array.isArray(v) || v.length > cap || v.some((s) => typeof s !== "string" || !oneLine(s, len) || s.length > len)) throw bad("week");
          return (v as string[]).map((s) => oneLine(s, len));
        };
        const set = { tags: list(x.tags, 20, 120), decks: list(x.decks, 10, 80) };
        if (set.tags.length || set.decks.length) out[k] = set;
        break;
      }
      case "tricky": {
        if (!Array.isArray(x) || x.length > TRICKY_MAX) throw bad("week");
        out[k] = x.map((t) => {
          if (!isObj(t) || !isStr(t.guid, GUID_MAX, 1) || !isDate(t.at)) throw bad("week");
          const deck = typeof t.deck === "string" ? oneLine(t.deck, 40) : "";
          const out: Obj = { guid: t.guid, deck, at: t.at };  // no `text`, ever
          // 3.2: an ask, my one line to whoever has this card down
          if (typeof t.q === "string" && oneLine(t.q, NOTE_MAX)) out.q = oneLine(t.q, NOTE_MAX);
          // 3.11.0: an ask for one person: only they are handed it (board.ts, weekFor)
          if (t.to !== undefined) {
            if (typeof t.to !== "string" || !/^[0-9A-Za-z_-]{1,40}$/.test(t.to)) throw bad("week");
            out.to = t.to;
          }
          // 3.11.3: or for one squad of mine: its members who are my mutual friends are handed it
          if (t.sq !== undefined) {
            if (typeof t.sq !== "string" || !/^[0-9A-Za-z_-]{1,40}$/.test(t.sq) || t.to !== undefined) throw bad("week");
            out.sq = t.sq;
          }
          return out;
        });
        break;
      }
      case "room":
        out[k] = room(x);
        break;
      case "recap": {
        // 3.2: last plan week done, on my row: {name, n, day}
        if (!isObj(x) || !isStr(x.name, NAME_MAX, 1) || !isInt(x.n, 1, 200) || !isDate(x.day)) throw bad("week");
        out[k] = { name: oneLine(x.name, NAME_MAX), n: x.n, day: x.day };
        break;
      }
      default:
        throw bad("week");
    }
  }
  if (("awayFrom" in out) !== ("awayTo" in out)) throw bad("week");
  return out;
}

/** Shared-deck progress, coerced as the client's _clean_decks did on read. */
export function decks(v: unknown): Obj[] {
  if (!Array.isArray(v) || v.length > DECKS_MAX) throw bad("decks");
  const out: Obj[] = [];
  for (const d of v) {
    if (!isObj(d) || !Array.isArray(d.sig) || !isInt(d.total, 1)) continue;
    const total = d.total;
    const seen = Math.min(isInt(d.seen) ? d.seen : 0, total);
    const e: Obj = {
      name: typeof d.name === "string" ? oneLine(d.name, 200) : "?",
      sig: d.sig.filter((g): g is string => isStr(g, GUID_MAX, 1)).slice(0, SIG_MAX),
      total, seen,
      mature: Math.min(isInt(d.mature) ? d.mature : 0, seen),
    };
    if (isInt(d.open)) e.open = Math.min(Math.max(d.open, seen), total);
    if (isInt(d.today) && isDate(d.day)) {
      e.today = d.today;
      e.day = d.day;
    }
    if (typeof d.ret === "number" && d.ret >= 0 && d.ret <= 100) e.ret = d.ret;
    out.push(e);
  }
  return out;
}

/** {day label: answers} for the profile heatmap; half a year at most. */
export function heatmap(v: unknown): Obj {
  if (!isObj(v) || !isObj(v.counts) || Object.keys(v.counts).length > 400) throw bad("heatmap");
  const counts: Obj = {};
  for (const [lb, n] of Object.entries(v.counts)) {
    if (!isDate(lb) || !isInt(n)) throw bad("heatmap");
    counts[lb] = n;
  }
  return { counts };
}

/** 3.6, squad bingo: my own week's facts on my row, the same in every
 *  squad I'm in. Short lowercase ids, whole numbers; the Worker never reads
 *  what they mean (the boards and the daily counts do). `wk` is the week
 *  as yyyyww. Returns the JSON to keep, or null. */
export const PLAY_KEYS_MAX = 24;
export function play(v: unknown): string | null {
  if (v === undefined || v === null) return null;
  if (!isObj(v) || Object.keys(v).length > PLAY_KEYS_MAX) throw bad("play");
  const out: Obj = {};
  for (const [k, x] of Object.entries(v)) {
    if (!/^[a-z0-9]{1,8}$/.test(k) || !isInt(x, 0, 2 ** 31 - 1)) throw bad("play");
    out[k] = x;
  }
  if (!isInt(out.wk, 200001, 299953)) throw bad("play");
  return JSON.stringify(out);
}

/** A squad member's row: memberShape, field for field. Absent fields are
 *  cleared (null), as the client's always-in-the-mask write did. */
export function memberRow(v: unknown) {
  if (!isObj(v)) throw bad("row");
  const allowed = new Set(["name", "day", "reviews", "studyTimeMs", "accuracy", "streak", "week", "emoji", "newCards", "play"]);
  for (const k of Object.keys(v)) if (!allowed.has(k)) throw bad("row");
  const int = (k: string, hi = Number.MAX_SAFE_INTEGER) => {
    if (!(k in v) || v[k] === null) return null;
    if (!isInt(v[k], 0, hi)) throw bad("row");
    return v[k] as number;
  };
  if ("name" in v && !isStr(v.name, NAME_MAX)) throw bad("row");
  if ("day" in v && v.day !== null && !isDate(v.day)) throw bad("row");
  if ("emoji" in v && v.emoji !== null && !isStr(v.emoji, EMOJI_MAX)) throw bad("row");
  let accuracy: number | null = null;
  if ("accuracy" in v && v.accuracy !== null) {
    if (typeof v.accuracy !== "number" || !(v.accuracy >= 0 && v.accuracy <= 100)) throw bad("row");
    accuracy = v.accuracy;
  }
  return {
    name: typeof v.name === "string" ? oneLine(v.name, NAME_MAX) : null,
    day: (v.day as string | undefined) ?? null,
    reviews: int("reviews"),
    study_time_ms: int("studyTimeMs"),
    accuracy,
    streak: int("streak"),
    week: int("week", 7),
    emoji: isEmoji(v.emoji) ? v.emoji : null,  // what the slot shows: an emoji or nothing
    new_cards: int("newCards"),
    play: play(v.play),  // 3.6: absent clears it, like the rest
  };
}

export function squadName(v: unknown): string {
  if (typeof v !== "string") throw bad("name");
  const n = oneLine(v, 1000);
  if (!n || n.length > SQUAD_NAME_MAX) throw bad("name");
  return n;
}

/** A cheer: one emoji, a note of at most 80, `luck`, a card's guid, and
 *  (3.9.1) a doodle, which only a plain cheer carries. */
export function cheer(v: unknown) {
  if (!isObj(v)) throw bad("cheer");
  for (const k of Object.keys(v)) if (!["emoji", "note", "luck", "guid", "doodle"].includes(k)) throw bad("cheer");
  if (!isEmoji(v.emoji)) throw bad("emoji");
  // 3.11.3: a note on a card (a tip: it has a guid) may be a paragraph; any other stays a line
  const most = v.guid ? TIP_MAX : NOTE_MAX;
  if ("note" in v && v.note !== null && !isStr(v.note, most)) throw bad("note");
  if ("luck" in v && typeof v.luck !== "boolean") throw bad("luck");
  if ("guid" in v && v.guid !== null && !isStr(v.guid, GUID_MAX)) throw bad("guid");
  const d = "doodle" in v && v.doodle !== null ? doodle(v.doodle) : null;
  if (d && (v.luck === true || v.guid)) throw bad("doodle");  // a tip and a good-luck line are words
  return {
    emoji: v.emoji,
    note: v.note ? oneLine(v.note as string, most) || null : null,
    luck: v.luck === true ? 1 : null,
    guid: (v.guid as string | undefined) || null,
    doodle: d,
  };
}

// 3.9.1, doodle cheers: the pad is DOODLE_W x DOODLE_H; a stroke is its pen
// and then x, y, x, y in whole points. The pen: bit 0 thick; pen >> 1 its
// colour, a number, never a colour of its own: 0 my accent (which a mutual
// friend already has), 1 black, 2 to 7 one of the board's six accents
// (shapes.DOODLE_INKS, ).
export const DOODLE_PEN_MAX = 15;
export const DOODLE_W = 300;
export const DOODLE_H = 170;
export const DOODLE_POINTS = 2000;
export const DOODLE_STROKES = 200;
export const SIGN_MAX = 24;

/** A doodle, as canonical JSON: {k: "draw", s: [[pen, x, y, ...], ...]} or
 *  {k: "sign", t: "you've got this"}. shapes.clean_doodle is the client's
 *  twin; anything it would drop, this turns away. */
export function doodle(v: unknown): string {
  if (!isObj(v)) throw bad("doodle");
  if (v.k === "sign") {
    if (Object.keys(v).length !== 2 || !isStr(v.t, SIGN_MAX * 4)) throw bad("doodle");
    const t = oneLine(v.t, SIGN_MAX);
    if (!t) throw bad("doodle");
    return JSON.stringify({ k: "sign", t });
  }
  if (v.k !== "draw" || Object.keys(v).length !== 2 || !Array.isArray(v.s) || !v.s.length || v.s.length > DOODLE_STROKES) throw bad("doodle");
  let points = 0;
  for (const st of v.s) {
    if (!Array.isArray(st) || st.length < 3 || st.length % 2 !== 1 || !isInt(st[0], 0, DOODLE_PEN_MAX)) throw bad("doodle");
    for (let i = 1; i < st.length; i += 2) {
      if (!isInt(st[i], 0, DOODLE_W) || !isInt(st[i + 1], 0, DOODLE_H)) throw bad("doodle");
    }
    points += (st.length - 1) / 2;
  }
  if (points > DOODLE_POINTS) throw bad("doodle");
  return JSON.stringify({ k: "draw", s: v.s });
}

export function settingsDoc(v: unknown) {
  if (!isObj(v) || !isInt(v.v, 0, 1000) || !isStr(v.at, 40, 1) || !isObj(v.settings)) throw bad("settings");
  for (const k of Object.keys(v)) if (!["v", "at", "settings", "base"].includes(k)) throw bad("settings");
  // 3.8.1 (the audit, #2): the rev this save started from; without it, the save wins as before
  if (v.base !== undefined && !isInt(v.base, 0, 2 ** 31)) throw bad("settings");
  const json = JSON.stringify(v.settings);
  if (json.length > 64 * 1024) throw bad("settings"); // Due: my own to-dos ride it
  return { v: v.v, at: v.at, json, base: v.base as number | undefined };
}

// duecrew.com's app: sign in, your plans, the builder, a plan's page, account.
// No framework. Everything the server sends is set as text, never as HTML.
// The session is an HttpOnly cookie; this script never sees it.
"use strict";

// ---- small helpers ----

const $app = () => document.getElementById("app");

/** h("div", {class: "x", onclick}, child, "text") -> an element. Strings become text nodes. */
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, String(v));
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid instanceof Node ? kid : String(kid));
  return el;
}

function page(...kids) {
  const m = $app();
  m.className = "";
  m.replaceChildren(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false));
  window.scrollTo(0, 0);
  return m;
}

class ApiError extends Error {
  constructor(status, body) { super(body?.error || String(status)); this.status = status; this.body = body || {}; }
}

async function api(method, path, body) {
  const headers = { "x-due-crew": "1" };
  const init = { method, headers, credentials: "same-origin" };
  if (body !== undefined) { headers["content-type"] = "application/json"; init.body = JSON.stringify(body); }
  const res = await fetch(`/api${path}`, init);
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) throw new ApiError(res.status, data);
  return data;
}

// the builder sets onbeforeunload while it has unsaved changes; moving
// within the site asks the same question a closing tab does
let here = location.pathname + location.search;
function leaveOk() {
  const unsaved = window.onbeforeunload;
  if (unsaved && unsaved() && !confirm("Leave without saving your changes?")) return false;
  window.onbeforeunload = null;
  return true;
}

function go(path) {
  if (!leaveOk()) return;
  if (/^\/(table|t\/)/.test(path)) { location.assign(path); return; }  // 3.9.5: game night is a page of its own (table.html)
  history.pushState(null, "", path);
  route();
}

document.addEventListener("click", (e) => {
  const a = e.target.closest && e.target.closest("a[data-go]");
  if (a && !e.metaKey && !e.ctrlKey) { e.preventDefault(); go(a.getAttribute("href")); }
});
window.addEventListener("popstate", () => {
  if (!leaveOk()) { history.pushState(null, "", here); return; }
  route();
});
// a menu (Add to calendar) closes when you click anywhere else
document.addEventListener("click", (e) => {
  for (const d of document.querySelectorAll("details.calmenu[open], details.sharemenu[open]")) if (!d.contains(e.target)) d.open = false;
});

const link = (href, text, cls) => h("a", { href, "data-go": "", class: cls }, text);

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const iso = (d) => d.toISOString().slice(0, 10);
const parseIso = (s) => new Date(`${s}T00:00:00Z`);
const addDays = (s, n) => { const d = parseIso(s); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
/** words.length: a length of time where it stands alone, "45m" or "1h 05m". */
const hm = (min) => { const m = Math.max(0, Math.round(min)); return m < 60 ? `${m}m` : `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`; };
const pretty = (s) => { const d = parseIso(s); return `${DAYS[d.getUTCDay()]} ${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`; };
// 3.8.0: my Anki day, which rolls over at the hour my Anki says (/auth/me), not at midnight
let rollover = 0;
const today = () => iso(new Date(Date.now() - new Date().getTimezoneOffset() * 60000 - rollover * 3600000));
const nextMonday = () => { let d = today(); while (parseIso(d).getUTCDay() !== 1) d = addDays(d, 1); return d; };
const spaced = (code) => `${code.slice(0, 4)} ${code.slice(4)}`;
const leaf = (p) => p.split("::").pop().replace(/_/g, " ");
const uid8 = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), (b) => "abcdefghijkmnpqrstuvwxyz23456789"[b % 32]).join("");
/** 3.8.1: a plan's "where to get the deck" (doc.deckUrl), as plans.ts takes it (DECK_URL):
 *  https://, no spaces, quotes or angle brackets, 300 characters at most. Anything else is never a link here. */
const deckLink = (u) => typeof u === "string" && u.length <= 300 && /^https:\/\/[\x21\x23-\x26\x28-\x2e\x30-\x3b\x3d\x3f-\x7e][\x21\x23-\x26\x28-\x3b\x3d\x3f-\x7e]*$/.test(u);

async function copy(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
    if (window.dcMotion) return dcMotion.copied(btn);  // 3.8.0: Copied ✓ in place, then back
    btn.textContent = "Copied";
  } catch { btn.textContent = "Select and copy"; }
  setTimeout(() => { btn.textContent = "Copy"; }, 1600);
}

// ---- my accent (3.5.0): the one I picked in Anki, here too ----

// [accent, ink on it, my row's fill], by day and by night: board.py's ACCENTS
const ACCENTS = {
  green: [["#2e7d32", "#ffffff", "#e9f2e9"], ["#7cc47f", "#122912", "#2c372b"]],
  blue: [["#1e5fb4", "#ffffff", "#e8f0fb"], ["#7fb2f0", "#0b1f3a", "#263244"]],
  purple: [["#6b3fb5", "#ffffff", "#f0eafb"], ["#b89cf0", "#22143d", "#322a46"]],
  teal: [["#0f766e", "#ffffff", "#e5f4f2"], ["#7dd3c8", "#0b2a28", "#22383a"]],
  amber: [["#a35f00", "#ffffff", "#fbf1e2"], ["#e0a458", "#2d1d05", "#3d3323"]],
  rose: [["#b03052", "#ffffff", "#fbe9ee"], ["#f08fa8", "#3a1220", "#3f2a31"]],
};
let worn = "green";
let brandImgs = null;
/** board.accent_pair (3.8.2): an accent's colour by day and by night; a name that isn't one of ours gets the default's */
const accentPair = (name) => { const a = Object.prototype.hasOwnProperty.call(ACCENTS, name) ? ACCENTS[name] : ACCENTS.green; return [a[0][0], a[1][0]]; };

function wearAccent(name) {
  if (!ACCENTS[name] || name === worn) return;
  worn = name;
  try { localStorage.setItem("dc-accent", name); } catch { /* private window: this page only */ }
  const [day, night] = ACCENTS[name];
  const vars = (t) => `--accent:${t[0]};--accent-ink:${t[1]};--you:${t[2]};`;
  let tag = document.getElementById("dc-accent");
  if (!tag) { tag = document.createElement("style"); tag.id = "dc-accent"; document.head.append(tag); }
  tag.textContent = name === "green" ? "" : `:root{${vars(day)}}@media (prefers-color-scheme: dark){:root{${vars(night)}}}`;
  // the logo's studied days wear it too, as in Anki: our own file, drawn inline
  const brand = document.querySelector("header .brand");
  if (!brand) return;
  brandImgs ||= [...brand.children];
  if (name === "green") { brand.replaceChildren(...brandImgs); return; }
  fetch("/logo.svg").then((r) => r.text()).then((text) => {
    if (worn !== name) return;
    const svg = new DOMParser().parseFromString(text.replace(/fill="#2e7d32"/g, 'style="fill:var(--accent)"')
      .replace(/fill="#242424"/g, 'style="fill:var(--ink)"').replace(/fill="#e2e2da"/g, 'style="fill:var(--line)"'), "image/svg+xml").documentElement;
    svg.setAttribute("class", "logo-inline");
    brand.replaceChildren(svg);
  }).catch(() => {});
}

try { wearAccent(localStorage.getItem("dc-accent") || "green"); } catch { /* no storage: green until I know */ }

/** 3.5.0: Copy invite makes a one-time link, as in Anki; offline it
 *  carries my friend code. Safari only lets a click write the clipboard
 *  if it starts writing at once, so the text goes in as a promise. */
function copyInvite(friendCode, btn) {
  const text = api("POST", "/invites").then((r) => r.code, () => friendCode)
    .then((code) => `Study with me on Due Crew: duecrew.com/i/${code}`);
  const done = (ok) => {
    btn.textContent = ok ? "Copied. Send one per friend." : "Couldn’t copy";
    setTimeout(() => { btn.textContent = "Copy invite"; }, 2400);
  };
  try {
    if (window.ClipboardItem) {
      navigator.clipboard.write([new ClipboardItem({ "text/plain": text.then((t) => new Blob([t], { type: "text/plain" })) })])
        .then(() => done(true), () => text.then((t) => navigator.clipboard.writeText(t)).then(() => done(true), () => done(false)));
    } else text.then((t) => navigator.clipboard.writeText(t)).then(() => done(true), () => done(false));
  } catch { done(false); }
}

// ---- who's signed in ----

let me = null;  // {uid, name} or null

/** 3.8.22: someone's Pip away from the board, by uid, as
 *  board.squad_pip draws them: a crewmate's in their colour and look (crew: /board's friends, which bring
 *  only a mutual friend's), mine in my accent (look: mine, when the page has it), anyone else plain.
 *  Without sev.js, null: the emoji, as before. */
function pipFor(uid, name, crew, look) {
  if (typeof Sev !== "object") return null;
  const you = !!me && uid === me.uid, p = you ? { look } : (crew || []).find((f) => f.uid === uid) || {};
  return Sev.row(p.look, accentPair(you ? worn : p.accent), you ? "Your Pip" : `${name || "?"}’s Pip`);
}

async function whoami() {
  try { me = await api("GET", "/auth/me"); } catch { me = null; }
  rollover = Math.max(0, Math.min(23, Number(me?.rollover) || 0));
  if (me) wearAccent(me.accent || "green");
  renderNav();
  return me;
}

const ANKIWEB = "https://ankiweb.net/shared/info/2035408484";
const SOURCE = "https://github.com/sammyc2472/due-crew";

/** S2: one footer on every page, signed in or not: what this is, and where
 *  a visitor looks. Feedback (signed in) carries the page it came from. */
function renderFoot() {
  const foot = document.getElementById("foot");
  if (!foot) return;
  const a = (href, text) => h("a", { href }, text);
  const links = [a("/classes", "For classes"), link("/library", "Library"), a(ANKIWEB, "AnkiWeb"), a("/privacy", "Privacy"), a(SOURCE, "Source"),
    me ? link("/log", "Log") : null, me?.admin ? link("/admin", "Admin") : null,
    me ? h("a", { href: "/feedback", onclick: (e) => { e.preventDefault(); go(`/feedback?from=${encodeURIComponent(location.pathname)}`); } }, "Feedback") : null].filter(Boolean);
  foot.replaceChildren(h("div", { class: "footin" }, h("span", { class: "fbrand" }, h("b", {}, "due crew"), h("span", { class: "muted" }, " · free for Anki")),
    h("span", { class: "flinks" }, links.flatMap((x, i) => (i ? [h("span", { class: "dot", "aria-hidden": "true" }, "·"), x] : [x])))));
}

/** S3: every page opens the same way: a title, one line, at most one main button on the title's line. */
function phead(title, line, button) {
  return h("div", { class: "phead" }, h("div", {}, h("h1", {}, title), line ? h("p", { class: "muted" }, line) : null), button || null);
}

/** S1/S5: pages to read (sign-in, account, feedback, a plan's or an invite's link) keep
 *  the frame and use a narrower column inside it, left-aligned with the logo. */
function reading() { $app().classList.add("narrow"); }

function renderNav() {
  const nav = document.getElementById("nav");
  renderFoot();
  if (!me) { nav.replaceChildren(link("/sign-in", "Sign in")); return; }
  // 3.4 review, N4: on a phone, Home and Plans, and the rest under me
  const rest = () => [link("/log", "Log"), me.admin ? link("/admin", "Admin") : null, link("/account", me.name || "Account")].filter(Boolean);
  nav.replaceChildren(link("/home", "Home"), link("/plans", "Plans"), link("/library", "Library"),
    h("span", { class: "wide-only" }, rest()),
    h("details", { class: "navme calmenu" }, h("summary", { "aria-label": "More" }, (me.name || "?").slice(0, 1).toUpperCase()),
      h("div", { class: "calpop" }, rest())));
}

/** "5 days (7 blocks)": the calendar days a plan opens on, and its named
 *  blocks only when some day holds more than one. */
function daysText(days, blocks) {
  return `${days} day${days === 1 ? "" : "s"}${blocks > days ? ` (${blocks} blocks)` : ""}`;
}
const planDays = (doc) => daysText(new Set((doc.units || []).map((u) => u.opens)).size, (doc.units || []).length);

function needSignIn() {
  go(`/sign-in?next=${encodeURIComponent(location.pathname + location.search)}`);
}

// ---- sign in ----

/** 3.8.1 (the audit, #5): what went wrong asking for a code, in words that say
 *  what to do. Only a bad address blames the address; mail or the network
 *  being down says so, and that the address is fine. */
function codeTrouble(err) {
  const e = err?.body?.error;
  if (err?.status === 429) return (err.body?.retryAfter || 0) > 3600 ? "Too many codes today. Try again tomorrow." : "Too many codes for now. Try again in an hour.";
  if (e === "bad_email") return "That doesn’t look like an email address.";
  if (e === "mail_unavailable" || e === "mail_failed") return "The email didn’t go out. Your address is fine: try again in a minute.";
  return "Couldn’t reach Due Crew just now. Check your connection and try again.";
}

function signIn() {
  // only a page of this site: "//elsewhere" would leave it
  const asked = new URLSearchParams(location.search).get("next") || "";
  const next = /^\/(?![/\\])/.test(asked) ? asked : "/home";
  const m = page();
  m.className = "narrow";
  const status = h("p", { class: "status", role: "status" });
  const email = h("input", { type: "email", id: "email", autocomplete: "email", required: true, style: "width:100%" });
  const title = h("h1", {}, "Sign in");
  const plan = /^\/p\/([A-Za-z0-9]{8})/.exec(next);
  if (plan) {
    title.textContent = "Sign in to open the plan";
    api("GET", `/plans/public?code=${plan[1]}`).then((p) => { title.textContent = `Sign in to open ${p.name}`; }).catch(() => {});
  }
  const send = h("button", { type: "submit" }, "Send code");
  const form = h("form", { class: "stack", novalidate: true },
    title,
    h("p", { class: "muted" }, "We’ll email you a code."),
    h("label", { for: "email" }, "Email"), email,
    h("div", {}, send), status);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (send.disabled) return;  // one code a click, however fast the clicks
    send.disabled = true;
    status.className = "status"; status.textContent = "Sending…";
    try {
      await api("POST", "/auth/code", { email: email.value });
      codeStep(email.value, next);
    } catch (err) {
      send.disabled = false;  // the address stays as typed
      status.className = "status bad";
      status.textContent = codeTrouble(err);
    }
  });
  m.append(form);
  email.focus();
}

function codeStep(address, next) {
  const m = page();
  m.className = "narrow";
  const status = h("p", { class: "status", role: "status" });
  const code = h("input", { id: "code", class: "otp", inputmode: "numeric", autocomplete: "one-time-code", maxlength: 7 });
  const form = h("form", { class: "stack", novalidate: true },
    h("h1", {}, "Check your email"),
    h("p", { class: "muted" }, "We sent a code to ", h("b", {}, address), ". It expires in 10 minutes."),
    h("label", { for: "code" }, "Code"), code,
    h("div", {}, h("button", { type: "submit" }, "Sign in")), status);
  // 3.8.0 (Board in Motion, 33): each digit lands as it's typed or pasted; a check when the code's right
  let digits = 0;
  code.addEventListener("input", () => {
    const n = code.value.replace(/\D/g, "").length;
    if (n > digits) window.dcMotion?.anim(code, [{ transform: "scale(1)" }, { transform: "scale(1.04)" }, { transform: "scale(1)" }], { duration: 140 });
    digits = n;
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    status.className = "status"; status.textContent = "Checking…";
    try {
      const r = await api("POST", "/auth/verify", { email: address, code: code.value.replace(/\D/g, ""), device: "duecrew.com", web: true });
      status.className = "status good"; status.textContent = "Signed in ✓";
      if (window.dcMotion?.ok()) {
        status.style.display = "inline-block";
        dcMotion.anim(status, [{ transform: "scale(.7)", opacity: 0 }, { transform: "scale(1.08)", opacity: 1, offset: 0.6 }, { transform: "none" }], { duration: 260 });
        await new Promise((ok) => setTimeout(ok, 420));
      }
      if (r.new || !r.name) return nameStep(next);
      await whoami();
      go(next);
    } catch (err) {
      status.className = "status bad";
      status.textContent = { wrong_code: "That code isn’t right.", expired: "That code has expired. Send a new one.",
        locked: "Too many tries. Try again in an hour." }[err.body?.error] || (err.status === 429 ? "Too many tries. Try again in an hour."
        : err.status ? "That didn’t work. Try again." : "Couldn’t reach Due Crew just now. Check your connection and try again.");
    }
  });
  m.append(form);
  code.focus();
}

function nameStep(next) {
  const m = page();
  m.className = "narrow";
  const name = h("input", { id: "name", maxlength: 60, autocomplete: "nickname", style: "width:100%" });
  const status = h("p", { class: "status", role: "status" });
  const form = h("form", { class: "stack", novalidate: true },
    h("h1", {}, "What should your crew call you?"),
    h("label", { for: "name" }, "Name"), name, h("div", {}, h("button", { type: "submit" }, "Continue")), status);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!name.value.trim()) return;
    try { await api("POST", "/sync", { profile: { name: name.value.trim() } }); await whoami(); go(next); }
    catch { status.className = "status bad"; status.textContent = "That didn’t save. Try again."; }
  });
  m.append(form);
  name.focus();
}

// ---- plans ----

async function plansList() {
  const { plans } = await api("GET", "/plans/mine");
  const writes = (p) => p.role === "owner" || p.role === "editor";
  const mineP = plans.filter(writes);
  const followed = plans.filter((p) => !writes(p));
  // 3.4 review, H10: the name, then what it runs on and when, and who follows
  const span = (p) => { const u = Sched.units(p.doc); return u.length ? `${pretty(u[0].opens)} – ${pretty(u[u.length - 1].due || u[u.length - 1].opens)}` : "no sets yet"; };
  const row = (p) => h("a", { class: "plan-row", href: `/plans/${p.id}`, "data-go": "" },
    h("b", {}, p.name), h("small", { class: "fol" }, `${p.followers} following`),
    h("small", {}, [writes(p) ? (p.role === "editor" ? `with ${p.ownerName}` : null) : `${p.ownerName}’s plan`,
      p.doc.deck !== p.name ? p.doc.deck : null, planDays(p.doc), span(p)].filter(Boolean).join(" · ")));
  const how = h("p", { class: "muted small", hidden: true }, "Start it in Anki: Tools › Due Crew › Plans › New plan… It shows up here.");
  page(
    phead("Plans", "A deck’s cards in sets, on days; your Anki opens each set on its day.",
      h("button", { onclick: () => { how.hidden = !how.hidden; } }, "New plan")), how,
    h("h2", {}, "Yours"),
    mineP.length ? h("div", { class: "plans" }, mineP.map(row))
      : h("p", { class: "muted" }, "None yet."),
    h("h2", {}, "Following"),
    followed.length ? h("div", { class: "plans" }, followed.map(row))
      : h("p", { class: "muted" }, "None yet. A plan’s code goes in the box below."),
    h("div", { class: "agrid2", style: "margin-top:20px" },
      h("section", { class: "panel" }, codeBox()),
      h("section", { class: "panel" }, h("h4", {}, "Find one to follow"),
        link("/library", "Open the library ›"))),
  );
}

// ---- 3.5, B: the library ----

/** "Jordan's plan", or the copy's credit: "based on Step 1 in 8 weeks, Jordan's". */
const credit = (b) => (b ? `based on ${b.name}${b.owner && b.owner !== "?" ? `, ${b.owner}’s` : ""}` : null);

/** Copy a plan into one of my own: its first date on the day I pick. */
function copyForm(p, done) {
  const start = h("input", { type: "date", value: nextMonday(), "aria-label": "Its first set’s day" });
  const status = h("span", { class: "status", role: "status" });
  const btn = h("button", { onclick: async () => {
    if (!start.value) return;
    btn.disabled = true; status.className = "status"; status.textContent = "Copying…";
    try {
      const mine = await api("POST", `/plans/${p.id}/copy`, { start: start.value });
      go(`/plans/${mine.id}`);
    } catch (err) {
      btn.disabled = false; status.className = "status bad";
      status.textContent = err.body?.error === "too_many_plans" ? "You have 50 plans. Delete one first."
        : err.body?.error === "plans_full" ? "Your plans hold as much as one account can. Delete one first." : err.status === 429 ? "That’s a lot of new plans. Try again in an hour." : "That didn’t work. Try again.";
    }
  } }, "Copy");
  return h("div", { class: "copyform" }, h("span", { class: "muted small" }, "Starting"), start, btn,
    done ? h("button", { class: "linkish", onclick: done }, "Cancel") : null, status);
}

/** Report a plan in the library: it goes to the admin by mail; nothing is stored. */
function reportForm(p, done) {
  const why = h("select", { "aria-label": "Why" }, [["spam", "Not a study plan"], ["copied", "Copied without credit"], ["other", "Something else"]]
    .map(([v, t]) => h("option", { value: v }, t)));
  const note = h("input", { maxlength: 200, placeholder: "Anything to add (optional)", "aria-label": "Note" });
  const status = h("span", { class: "status", role: "status" });
  const send = h("button", { class: "ghost", onclick: async () => {
    send.disabled = true;
    try { await api("POST", `/plans/${p.id}/report`, { reason: why.value, note: note.value.trim() || null }); status.textContent = "Sent. Thanks."; setTimeout(done, 1400); }
    catch { send.disabled = false; status.className = "status bad"; status.textContent = "That didn’t send. Try again."; }
  } }, "Send");
  return h("div", { class: "copyform" }, why, note, send, h("button", { class: "linkish", onclick: done }, "Cancel"), status);
}

async function libraryPage() {
  const q = new URLSearchParams(location.search);
  const f = { deck: q.get("deck") || "", len: q.get("len") || "", q: q.get("q") || "" };
  let pg = 0;
  const grid = h("div", { class: "lib" });
  const more = h("button", { class: "quiet", hidden: true }, "More");
  const filters = h("div", { class: "filters" });
  const search = h("input", { type: "search", value: f.q, placeholder: "Search plans", "aria-label": "Search plans", style: "flex:1 1 200px" });
  const empty = h("p", { class: "muted", hidden: true });
  const tags = (p) => [daysText(p.daysOn ?? p.dates, p.dates), p.perDay ? `~${p.perDay.toLocaleString()} new a study day` : null,
    p.days ? `${Math.max(1, Math.round(p.days / 7))} week${Math.round(p.days / 7) > 1 ? "s" : ""}` : null,
    p.reviews ? `${p.reviews} review day${p.reviews === 1 ? "" : "s"}` : null, p.events ? `${p.events} event${p.events === 1 ? "" : "s"}` : null].filter(Boolean);
  function card(p) {
    const extra = h("div");
    const el = h("div", { class: "lc" },
      h("a", { href: `/plans/${p.id}`, "data-go": "", class: "lcname" }, p.name),
      h("span", { class: "muted small" }, [`${p.ownerName}’s plan`, p.deck, credit(p.basedOn)].filter(Boolean).join(" · ")),
      p.line ? h("span", { class: "small" }, p.line) : null,
      h("div", { class: "lctags" }, tags(p).map((t) => h("span", {}, t))),
      h("span", { class: "muted small" }, `${p.followers.toLocaleString()} following`),
      h("div", { class: "row" },
        link(`/plans/${p.id}`, "Look", "btn"),
        h("button", { class: "ghost", onclick: () => extra.replaceChildren(copyForm(p, () => extra.replaceChildren())) }, "Copy"),
        p.mine ? h("span", { class: "muted small", style: "margin-left:auto" }, "Yours") : null,
        p.mine && !me.admin ? null : h("details", { class: "calmenu lcmore", style: p.mine ? "" : "margin-left:auto" },
          h("summary", { "aria-label": "More" }, "⋯"),
          h("div", { class: "calpop" },
            p.mine ? null : h("button", { class: "linkish", onclick: (e) => { e.target.closest("details").open = false; extra.replaceChildren(reportForm(p, () => extra.replaceChildren())); } }, "Report…"),
            me.admin ? h("button", { class: "linkish warn", onclick: async () => {
              const note = prompt("Take it out of the library. Its author reads why:", "Not a study plan");
              if (!note) return;
              try { await api("POST", `/admin/library/${p.id}`, { note }); el.remove(); } catch { alert("That didn’t work."); }
            } }, "Take out…") : null))),
      extra);
    return el;
  }
  function pill(k, v, t) {
    return h("button", { class: `pill${f[k] === v ? " on" : ""}`, onclick: () => { f[k] = f[k] === v ? "" : v; load(true); } }, t);
  }
  async function load(fresh) {
    if (fresh) pg = 0;
    const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v));
    history.replaceState(null, "", `/library${qs.toString() ? `?${qs}` : ""}`);
    here = location.pathname + location.search;
    qs.set("page", pg);
    let r;
    try { r = await api("GET", `/library?${qs}`); } catch { empty.hidden = false; empty.textContent = "Couldn’t load the library. Try again."; return; }
    filters.replaceChildren(
      ...r.decks.map(([d]) => pill("deck", d, d)),
      r.decks.length ? h("span", { class: "muted" }, "·") : null,
      pill("len", "short", "Up to 4 weeks"), pill("len", "mid", "4–12 weeks"), pill("len", "long", "Longer"));
    if (fresh) grid.replaceChildren();
    grid.append(...r.plans.map(card));
    more.hidden = !r.more;
    empty.hidden = grid.children.length > 0;
    empty.textContent = f.deck || f.len || f.q ? "Nothing matches. Try fewer filters." : "Nothing here yet. List a plan of yours from its Settings.";
  }
  more.addEventListener("click", () => { pg++; load(false); });
  let t = null;
  search.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { f.q = search.value.trim(); load(true); }, 300); });
  page(phead("Library", "Plans people list for anyone to follow or copy. Newest first."),
    h("div", { class: "row" }, search), filters, grid, empty, more);
  await load(true);
}

/** /plans/new?deck=…#token: signed in by the add-on's link, then a plan for that deck. */
async function newPlan() {
  // the link's token was traded for a session at start
  if (!me) {
    page(h("h1", {}, "That link has expired"),
      h("p", { class: "muted" }, "Links from Anki work once, for five minutes. Open the builder from Anki again, or sign in here."),
      link("/sign-in?next=/plans", "Sign in", "btn"));
    return;
  }
  const deck = new URLSearchParams(location.search).get("deck") || "";
  if (!deck) { page(h("h1", {}, "A new plan"), h("p", { class: "muted" }, "Start it in Anki: Tools › Due Crew › Plans › New plan…")); return; }
  // named for the deck's own last part ("Step 1::Cardio" makes "Cardio"), as long as a name can be
  const name = (deck.split("::").pop().trim() || deck.trim()).slice(0, 60).trim() || "My plan";
  const status = h("p", { class: "status", role: "status" });
  const again = h("button", { class: "ghost", hidden: true, onclick: () => make() }, "Try again");
  // the page is drawn before anything can fail, so a failure has somewhere to say why
  page(h("h1", { style: "overflow-wrap:anywhere" }, name), deck !== name ? h("p", { class: "muted small", style: "overflow-wrap:anywhere" }, deck) : null, status, again);
  status.textContent = "Loading…";
  let plans;
  try { ({ plans } = await api("GET", "/plans/mine")); }
  catch (err) { if (err.status === 401) throw err; status.className = "status bad"; status.textContent = "Couldn’t load your plans. Reload the page."; return; }
  const same = plans.filter((p) => (p.role === "owner" || p.role === "editor") && p.doc.deck === deck);
  async function make() {
    again.hidden = true; status.className = "status"; status.textContent = "Making the plan…";
    try {
      const p = await api("POST", "/plans", { name, deck });
      history.replaceState(null, "", `/plans/${p.id}`);
      route();
    } catch (err) {
      const code = err.body?.error;
      status.className = "status bad";
      status.replaceChildren(...(code === "too_many_plans" ? ["You have 50 plans, as many as an account keeps. Delete one in ", link("/plans", "Your plans"), " first."]
        : [code === "plans_full" ? "Your plans hold as much as one account can. Delete one first."
          : code === "bad_plan" ? "That deck’s name is too long for a plan: 200 characters at most, with its parent decks. Rename it in Anki, then try again."
          : err.status === 429 ? "That’s a lot of new plans. Try again in an hour."
          : !err.status ? "No connection. Try again." : "That didn’t work. Try again."]));
      again.hidden = code === "too_many_plans" || code === "plans_full" || code === "bad_plan";
    }
  }
  // 3.3: straight to the calendar; only a deck that has plans already asks which
  if (!same.length) return make();
  status.textContent = "";
  page(
    h("h1", {}, deck),
    h("div", { class: "plans" }, same.map((p) => h("a", { class: "plan-row", href: `/plans/${p.id}`, "data-go": "" },
      h("b", {}, p.name), h("small", {}, planDays(p.doc))))),
    h("div", { style: "margin-top:12px" }, h("button", { class: "ghost", onclick: () => make() }, "New plan")), status, again,
  );
}

// ---- the builder: builder.js ----

// ---- a plan's own page (author: progress; follower: the dates) ----

/** The add-on keeps my squads in my settings (with the code, for Copy invite):
 *  a squad joined here joins them there too. Only over a read that worked, or
 *  a real "no settings yet": a read that failed never writes (the audit, #1),
 *  and the add-on still finds the squad on its next day's board (heal_squads). */
async function squadToSettings(sq) {
  let doc = null;
  try { doc = await api("GET", "/settings"); } catch (err) { if (err.status !== 404) return; }
  // 3.8.1 (#2): over the rev it read; a save from elsewhere meanwhile comes back
  // with the doc as it is now, and the squad goes onto that instead (once)
  for (let tries = 0; tries < 2; tries++) {
    const set = { ...(doc?.settings || {}) };
    const list = Array.isArray(set.squads) ? set.squads.filter((q) => q && q.id !== sq.id) : [];
    set.squads = [...list, { id: sq.id, code: sq.code, name: sq.name, founder: sq.founder }];
    try {
      await api("PUT", "/settings", { v: doc?.v || 1, at: new Date().toISOString(), settings: set, base: doc?.rev ?? 0 });
      return;
    } catch (err) {
      if (err.status !== 409 || !err.body?.settings) return;
      doc = err.body;
    }
  }
}

/** 3.4 review, H1: any code someone sent: a friend's (6), a plan's or a
 *  squad's (8). It says what it is before anything happens. */
function codeBox() {
  const input = h("input", { id: "anycode", placeholder: "A friend’s, a plan’s or a squad’s code", "aria-label": "A code", autocomplete: "off" });
  const out = h("div", { class: "codeout", role: "status" });
  const say = (cls, ...kids) => out.replaceChildren(h("div", { class: `res ${cls}` }, ...kids));
  const code = () => {
    const t = input.value.toUpperCase();
    const inLink = /\/I\/([A-Z0-9]{10}|[A-Z0-9]{6})(?![A-Z0-9])/.exec(t);  // 3.5.0: an invite's link
    if (inLink) return inLink[1];
    const bare = t.replace(/[^A-Z0-9]/g, "");
    if (bare.length === 6 || bare.length === 8 || bare.length === 10) return bare;
    const m = /(?:^|[^A-Z0-9])([A-Z0-9]{4}\s?[A-Z0-9]{4}|[A-Z0-9]{6})(?:[^A-Z0-9]|$)/.exec(t);  // pasted with its invite
    return m ? m[1].replace(/\s/g, "") : "";
  };
  const done = (text) => { say("ok", h("span", {}, text)); input.value = ""; };
  async function look() {
    const c = code();
    if (!c) { say("bad", h("span", {}, "That doesn’t look like a code. Pasting the whole invite works too.")); return; }
    say("", h("span", { class: "muted" }, "Looking…"));
    try {
      if (c.length === 10) {
        const inv = await api("GET", `/invites/${c}`);
        const who = `${inv.emoji ? `${inv.emoji} ` : ""}${inv.name}`;
        return say("", h("b", {}, who), h("span", { class: "muted" }, "an invite"), h("button", { onclick: async () => {
          try {
            const r = await api("POST", `/invites/${c}/redeem`);
            done(r.mutual ? `You and ${r.name} are crew.` : r.knocked ? `Added ${r.name}. You’re crew once they add you back.` : `${r.name} isn’t in your crew now.`);
          } catch (err) { say("bad", h("span", {}, err.status === 400 ? "That’s your own invite." : "That didn’t work. Try again.")); }
        } }, `Add ${inv.name}`));
      }
      if (c.length === 6) {
        const f = await api("GET", `/codes/${c}`);
        const who = `${f.emoji ? `${f.emoji} ` : ""}${f.name}`;
        if (f.mine) return say("bad", h("span", {}, "That’s your own code."));
        if (f.added) return say("", h("b", {}, who), h("span", { class: "muted" }, "already in your crew"));
        return say("", h("b", {}, who), h("span", { class: "muted" }, "a friend’s code"), h("button", { onclick: async () => {
          try { const r = await api("POST", `/codes/${c}/add`); done(r.mutual ? `You and ${r.name} are crew.` : `Added ${r.name}. You’re crew once they add you back.`); }
          catch { say("bad", h("span", {}, "That didn’t work. Try again.")); }
        } }, `Add ${f.name}`));
      }
      let plan = null;
      // only "no such plan" moves on to squads; anything else is trouble, not a miss
      try { plan = await api("GET", `/plans/peek?code=${c}`); } catch (err) { if (err.status !== 404) throw err; }
      if (plan) {
        if (plan.following) return say("", h("b", {}, plan.name), h("span", { class: "muted" }, "you follow it"), link(`/plans/${plan.id}`, "Open"));
        return say("", h("b", {}, plan.name), h("span", { class: "muted" }, `${plan.ownerName}’s plan · ${planDays(plan.doc)}`), h("button", { onclick: async () => {
          try { await api("POST", "/plans/follow", { code: c }); done("Following. Each set’s cards open in Anki on its day; the first time, Anki asks about holding later ones back."); }
          catch { say("bad", h("span", {}, "That didn’t work. Try again.")); }
        } }, "Follow"));
      }
      const sq = await api("GET", `/squads/peek?code=${c}`);
      return say("", h("b", {}, sq.name), h("span", { class: "muted" }, sq.open ? "a squad" : "a squad · locked"), sq.open ? h("button", { onclick: async () => {
        try {
          await api("POST", `/squads/${sq.id}/join`, { code: c });
          await squadToSettings(sq);
          done(`You’re in ${sq.name}. It shows in Anki’s Squads next time Anki opens.`);
        } catch (err) {
          say("bad", h("span", {}, err.body?.error === "too_many_squads" ? "You’re in 20 squads. Leave one to join another."
            : err.status === 429 ? "That’s a lot of tries. Try again in an hour." : "That didn’t work. The squad may have just closed."));
        }
      } }, "Join") : null);
    } catch (err) {
      say("bad", h("span", {}, err.status === 429 ? "That’s a lot of codes. Try again in an hour."
        : err.status === 404 || err.status === 400 ? "That code doesn’t match a friend, a plan or a squad."
        : "Couldn’t look that up just now. Try again in a minute."));
    }
  }
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") look(); });
  return h("div", { class: "codebox" }, h("label", { for: "anycode" }, "Got a code?"),
    h("div", { class: "row" }, input, h("button", { class: "ghost", onclick: look }, "Look up")), out);
}

/** 3.4: a plan's dates in any calendar, as a subscription that follows changes. */
function calMenu(code) {
  const https = `${location.origin}/p/${code}.ics`;
  const webcal = https.replace(/^https?:/, "webcal:");
  return h("details", { class: "calmenu" }, h("summary", {}, "Add to calendar"),
    h("div", { class: "calpop" },
      h("a", { href: `https://calendar.google.com/calendar/render?cid=${encodeURIComponent(webcal)}`, target: "_blank", rel: "noopener" }, "Google Calendar"),
      h("a", { href: webcal }, "Apple Calendar or Outlook"),
      h("button", { class: "linkish", onclick: (e) => copy(https, e.target) }, "Copy the calendar link")));
}

/** 3.4 review, C2: on a phone, send yourself the link for the computer. */
function emailMe(path) {
  const email = h("input", { type: "email", id: "mailme", autocomplete: "email", placeholder: "you@school.edu", "aria-label": "Your email" });
  const status = h("p", { class: "status", role: "status" });
  const send = h("button", { class: "ghost", onclick: async () => {
    if (!email.value.trim()) return;
    send.disabled = true; status.className = "status"; status.textContent = "Sending…";
    try { await api("POST", "/links/email", { email: email.value, path }); status.textContent = `Sent. Open it on your computer.`; email.value = ""; }
    catch (err) { status.className = "status bad"; status.textContent = err.status === 429 ? "That’s a few already. Try again later." : "That doesn’t look like an email address."; }
    finally { send.disabled = false; }
  } }, "Email it");
  return h("div", { class: "phone-only mailme" },
    h("p", {}, "It’s for Anki on a computer. Send yourself the link:"),
    h("div", { class: "row" }, email, send),
    h("p", { class: "muted small" }, "One email with this link. No account, nothing else."), status);
}

/** A plan as its link shows it: name, whose, the dates. From
 *  /plans/public (signed out) or a peek (signed in). */
function planIntro(p) {
  const u = p.units || [];
  const last = u.length ? u[u.length - 1] : null;
  const shown = u.slice(0, 4);
  return [h("h1", {}, p.name),
    h("p", { class: "muted" }, `${p.ownerName}’s plan · ${u.length} set${u.length === 1 ? "" : "s"}${u.length ? `, ${pretty(u[0].opens)} to ${pretty(last.due || last.opens)}` : ""} · ${p.followers} following`),
    p.line ? h("p", {}, p.line) : null,
    u.length ? h("div", { class: "pdates" }, shown.map((x) => h("div", {}, h("small", {}, pretty(x.opens)), h("span", {}, x.name), h("small", {}, x.n ? `${x.n.toLocaleString()} card${x.n === 1 ? "" : "s"}` : ""))),
      u.length > shown.length ? h("div", {}, h("small", {}), h("span", { class: "muted" }, `and ${u.length - shown.length} more, to ${pretty(last.due || last.opens)}`), h("small", {})) : null) : null];
}

/** /p/CODE, signed in: follow it here, one request on the click, as the
 *  code box does; then where its cards go. Its authors and followers get
 *  the way to it instead. */
function followBox(p, code, followed) {
  const open = p.id ? link(`/plans/${p.id}`, "Open the plan ›") : null;
  if (p.author) return h("section", { class: "panel followbox" }, h("p", {}, h("b", {}, "It’s your plan. "), open));
  if (p.following) return h("section", { class: "panel followbox" }, h("p", {}, h("b", {}, "You follow it. "), open));
  const out = h("p", { class: "status", role: "status" });
  const btn = h("button", { onclick: async () => {
    btn.disabled = true; out.className = "status"; out.textContent = "";
    try {
      await api("POST", "/plans/follow", { code });
      box.replaceChildren(h("p", {}, h("b", {}, "Following. "), "Due Crew in your Anki picks it up at its next refresh and opens each set’s cards on its day. The first time, it asks about holding later ones back. ", open));
      followed?.();
    } catch (err) {
      btn.disabled = false; out.className = "status bad";
      out.textContent = err.body?.error === "too_many_plans" ? "You follow 20 plans. Stop one first."
        : err.status === 429 ? "That’s a lot of codes. Try again in an hour."
        : err.status === 404 ? "This plan isn’t open to you any more." : "That didn’t work. Try again.";
    }
  } }, "Follow");
  const box = h("section", { class: "panel followbox" },
    h("div", { class: "row" }, btn, h("span", { class: "muted small" }, "Its cards open in your Anki on their days.")), out);
  return box;
}

/** /p/CODE: what a shared link shows. */
async function codePage(code) {
  // 3.3: someone who has never heard of Due Crew gets here from a teacher's link
  const copyBtn = (text) => h("button", { class: "quiet", onclick: (e) => copy(text, e.target) }, "Copy");
  // 3.8.1: with the plan's link to the deck, where its authors gave one
  const steps = (deck, follow = true, url = null) => h("ol", { class: "steps" },
    h("li", {}, "Open Anki on your computer (", h("a", { href: "https://apps.ankiweb.net" }, "get it free"), ")", deck ? [", with the deck ", h("b", {}, deck), " in it"] : null, ".",
      deckLink(url) ? [" ", h("a", { href: url, target: "_blank", rel: "noopener" }, "Where to get it ›")] : null),
    h("li", {}, "Add Due Crew: Tools › Add-ons › Get Add-ons, paste ", h("b", { class: "mono" }, "2035408484"), " ", copyBtn("2035408484"), ", then restart Anki."),
    follow ? h("li", {}, "Tools › Due Crew › Follow a plan, and paste ", h("b", { class: "mono" }, code), " ", copyBtn(code), ". The first time, it signs you in with your email.") : null);
  let p = null;
  try {
    if (me) {
      const peek = await api("GET", `/plans/peek?code=${encodeURIComponent(code)}`);
      const n = (x) => (x.n || 0) + (x.cards || []).length + Object.values(x.sn || {}).reduce((a, v) => a + v, 0);
      p = { name: peek.name, ownerName: peek.ownerName, line: peek.line, followers: peek.followers, deck: peek.doc.deck, audience: peek.audience, deckUrl: peek.doc.deckUrl,
            units: peek.doc.units.map((x) => ({ name: x.name, opens: x.opens, due: x.due, n: n(x) })),
            id: peek.id, following: !!peek.following, author: peek.role === "owner" || peek.role === "editor" };
    } else p = await api("GET", `/plans/public?code=${encodeURIComponent(code)}`);
  } catch { p = null; }
  if (!p) {
    page(h("h1", {}, "No plan with that code"), h("p", { class: "muted" }, "Check the code with whoever sent it. A plan for one squad only opens for its members."),
      me ? null : h("p", { class: "muted small" }, link(`/sign-in?next=${encodeURIComponent(`/p/${code}`)}`, "Sign in"), " if it’s your squad’s."));
    reading();
    return;
  }
  const cal = p.audience === "squad" ? null : calMenu(code);
  const card = h("section", { class: "panel stepcard" }, h("h4", {}, me ? "Or in Anki" : "Follow it in Anki"), steps(p.deck, true, p.deckUrl),
    me ? null : h("p", { class: "muted small" }, "Each morning, that day’s cards open in your deck."));
  // followed here: the card is only how to get Due Crew into Anki, signed in as me
  const followed = () => card.replaceChildren(h("h4", {}, "No Due Crew in your Anki yet?"), steps(p.deck, false, p.deckUrl),
    h("p", { class: "muted small" }, "Then sign in with the same email, and the plan is there."));
  page(...planIntro(p),
    me ? followBox(p, code, followed) : null,
    cal ? h("div", { class: "phone-only" }, cal) : null,
    emailMe(`/p/${code}`),
    card,
    cal ? h("div", { class: "wide-only" }, calMenu(code)) : null,
    me ? null : h("p", { class: "muted small" }, "Due Crew opens a plan’s cards in your Anki on their days, and puts friends’ studying next to yours. Free. ", h("a", { href: "/" }, "What’s Due Crew?")));
  reading();
}

/** 3.5.0: /i/CODE, a friend's invite. A one-time invite (10) makes you crew
 *  at once; a friend code (6) adds them, and they add you back. */
async function invitePage(code) {
  let inv = null;
  try { inv = await api("GET", `/invites/${encodeURIComponent(code)}`); } catch (err) { inv = err.status === 429 ? "slow" : null; }
  if (!inv || inv === "slow") {
    page(h("h1", {}, inv ? "Too many tries" : "No invite with that code"),
      h("p", { class: "muted" }, inv ? "Try again in an hour." : "Check the link with whoever sent it."),
      h("p", { class: "muted small" }, h("a", { href: "/" }, "What’s Due Crew?")));
    reading();
    return;
  }
  // a one-time invite, first use within 14 days: crew at once. Used or old,
  // it still adds, and the one who sent it adds back
  const once = inv.kind === "invite" && inv.state === "ok";
  const head = h("div", { class: "invwho" }, inv.emoji ? h("span", { class: "em" }, inv.emoji) : null,
    h("h1", {}, `${inv.name} invited you to study together`));
  if (me) {
    const out = h("p", { class: "status", role: "status" });
    const btn = h("button", { onclick: async () => {
      btn.disabled = true;
      try {
        const r = inv.kind === "invite" ? await api("POST", `/invites/${code}/redeem`) : await api("POST", `/codes/${code}/add`);
        out.textContent = r.mutual ? `You and ${r.name} are crew.` : r.knocked === false ? `${r.name} isn’t in your crew now.`
          : `Added ${r.name}. You’re crew once they add you back.`;
        btn.hidden = true;
      } catch (err) {
        btn.disabled = false;
        out.className = "status bad";
        out.textContent = err.status === 400 ? "That’s your own invite." : err.status === 409 ? `${inv.name} is already in your crew.`
          : "That didn’t work. Try again.";
      }
    } }, `Add ${inv.name}`);
    page(head, h("div", { class: "row" }, btn, link("/home", "Home", "btn quiet")), out);
    reading();
    return;
  }
  const copyBtn = (text) => h("button", { class: "quiet", onclick: (e) => copy(text, e.target) }, "Copy");
  const shown = code.length === 10 ? `${code.slice(0, 5)} ${code.slice(5)}` : code;
  page(head,
    h("p", { class: "muted" }, "Due Crew puts friends’ studying next to yours on Anki’s Decks screen. Free."),
    emailMe(`/i/${code}`),
    h("section", { class: "panel stepcard wide-only" }, h("ol", { class: "steps" },
      h("li", {}, h("b", {}, "Add Due Crew to Anki. "), "Tools › Add-ons › Get Add-ons, paste ", h("b", { class: "mono" }, "2035408484"), " ",
        copyBtn("2035408484"), ", then restart Anki.", h("br"),
        h("span", { class: "muted small" }, "No Anki yet? ", h("a", { href: "https://apps.ankiweb.net" }, "Get it free"))),
      h("li", {}, h("b", {}, "Start with your email. "), "On Anki’s Decks screen. We’ll email you a code."),
      h("li", {}, h("b", {}, `Paste ${inv.name}’s code `), h("b", { class: "mono" }, shown), " ", copyBtn(code),
        once ? " on the welcome screen, and you’re crew." : ` on the welcome screen. You’re crew once ${inv.name} adds you back.`))),
    h("p", { class: "muted small" }, "Only people you add see your studying. ", h("a", { href: "/" }, "What’s Due Crew?")));
  reading();
}

async function account() {
  const out = async (all) => {
    try { await api("POST", all ? "/auth/signout-all" : "/auth/signout"); } catch { return; }
    me = null; wearAccent("green"); renderNav(); go("/sign-in");  // the next person here starts green
  };
  const [fr, pl, lg, st] = await Promise.all([api("GET", "/friends").catch(() => ({})), api("GET", "/auth/places").catch(() => null),
    api("GET", "/log?summary=1").catch(() => null), api("GET", "/settings").catch(() => null)]);
  const code = fr.code || "";
  const n = (k, one) => `${k} ${one}${k === 1 ? "" : "s"}`;
  const where = pl ? [pl.computers ? n(pl.computers, "computer") : null, pl.browsers > 1 ? `this browser and ${n(pl.browsers - 1, "other")}` : "this browser"].filter(Boolean).join(", ") : "";
  const sec = (title, ...kids) => h("section", { class: "panel acc" }, h("h4", {}, title), ...kids);
  page(
    h("div", { class: "phead" }, h("div", { class: "accwho" }, h("span", { class: "em" }, pipFor(me.uid, me.name, [], st?.settings?.sev_look) || face(me.emoji, me.name)),
      h("div", {}, h("h1", {}, me.name || "Account"), h("p", { class: "muted" }, me.email, " · name and emoji change in Anki")))),
    sec("Your code", h("div", { class: "row" }, code ? h("span", { class: "mono codepill" }, spaced(code)) : h("span", { class: "muted" }, "none yet"),
      code ? h("button", { onclick: (e) => copyInvite(code, e.target) }, "Copy invite") : null)),
    sec("Signed in", where ? h("p", {}, where) : null,
      h("div", { class: "row" }, h("button", { class: "quiet", onclick: () => out(false) }, "Sign out here"),
        h("button", { class: "quiet", onclick: () => out(true) }, "Sign out everywhere"))),
    sec("Your data", yourData(lg, st?.settings || {}),
      h("div", { class: "row" }, link("/log", "Your log and CSV ›"), link("/feedback", "Send feedback ›"), h("a", { href: "/privacy" }, "What Due Crew keeps ›")),
      h("p", { class: "muted small" }, "Deleting your account is in Anki: Tools › Due Crew › Settings › Account. It takes everything with it."),
      // Q2: the same sentence as Anki's Settings and the README
      h("p", { class: "muted small" }, "Kept while you use it: after 12 months with no activity (24 when paused), your account is deleted with everything in it. Opening Anki, or signing in here, counts.")));
  reading();
}

/** 3.7.1, D2: Account › Your data. Download everything; delete my log or
 *  my to-dos on their own, each asked once, in place. */
function yourData(lg, set) {
  const days = { length: lg?.n || 0 }, first = lg?.first || "";
  const items = Array.isArray(set.due_items) ? set.due_items : [];
  const ticks = set.due_ticks && typeof set.due_ticks === "object" ? Object.keys(set.due_ticks).length : 0;
  const open = items.filter((x) => x && (dueRepeats(x) || !x.done)).length;
  const when = (d) => { const p = parseIso(d); return `${MONTHS[p.getUTCMonth()]} ${p.getUTCFullYear()}`; };
  const row = (title, line, ...act) => h("div", { class: "drow" }, h("div", {}, h("b", {}, title), h("p", { class: "muted small" }, line)), h("div", { class: "row" }, ...act));
  const dl = h("button", { class: "ghost", onclick: async () => {
    dl.disabled = true;
    try {
      const data = await api("GET", "/account/data");
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 1)], { type: "application/json" }));
      const a = h("a", { href: url, download: `due-crew-data-${new Date().toISOString().slice(0, 10)}.json` });
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) { dl.textContent = err.status === 429 ? "Enough for today" : "Couldn’t download"; }
    dl.disabled = false;
  } }, "Download");
  // Delete…, then the question and its two answers where the row was
  const ask = (title, line, question, sure, path, after) => {
    const box = h("div", {});
    const show = () => box.replaceChildren(row(title, line, h("button", { class: "danger", onclick: () => box.replaceChildren(
      h("div", { class: "drow ask" }, h("div", {}, h("b", {}, question[0]), h("p", { class: "muted small" }, question[1])),
        h("div", { class: "row" },
          h("button", { class: "danger", onclick: async (e) => {
            e.target.disabled = true;
            try { await api("DELETE", path); box.replaceChildren(row(title, after)); }
            catch { e.target.disabled = false; e.target.textContent = "Couldn’t. Try again"; }
          } }, sure),
          h("button", { class: "quiet", onclick: show }, "Keep it")))) }, "Delete…")));
    show();
    return box;
  };
  return h("div", { class: "ydata" },
    row("Everything Due Crew has about you", "One file: your profile, settings, week, log, to-dos, plans and follows.", dl),
    days.length && first ? ask("Your log", `${days.length.toLocaleString()} day${days.length === 1 ? "" : "s"}, from ${when(first)}.`,
      ["Delete your log?", "Your year, your all-time card and the Log page start again from this past week. Your crew sees nothing different. Anki keeps your reviews; it won’t send the old years again."],
      "Delete my log", "/log", "Deleted. It starts again from this past week.")
      : row("Your log", "Nothing yet."),
    items.length || ticks ? ask("Your to-dos", `${open} open, ${items.length - open} ticked.`,
      ["Delete your to-dos?", "Your own to-dos and ticks, on every computer at its next refresh. A plan’s sets stay on your list."],
      "Delete my to-dos", "/account/todos", "Deleted. Anki takes it at its next refresh.")
      : row("Your to-dos", "None."));
}

// ---- routing ----

// ---- 3.2: a schedule's arithmetic (due_crew/schedule.py, the same rules) ----

const Sched = (() => {
  const day = 86400000;
  const units = (doc) => (doc?.units || []).filter((u) => u.id && u.opens);
  const start = (doc) => { const us = units(doc); return us.length ? us.map((u) => u.opens).sort()[0] : null; };
  const monday = (s) => { const d = parseIso(s); const k = (d.getUTCDay() + 6) % 7; return addDays(s, -k); };
  const diff = (a, b) => Math.round((parseIso(a) - parseIso(b)) / day);
  const shift = (doc, sched) => (sched?.start && start(doc) ? Math.max(0, diff(sched.start, start(doc))) : 0);
  function phase(doc, d, sh) {
    const ph = doc.phases || {}; const first = start(doc); const pd = addDays(d, -sh);
    if (doc.end && ph.taper && diff(doc.end, pd) < ph.taper && pd <= doc.end) return "taper";
    if (ph.catchup >= 2 && first && pd >= first && ((diff(monday(pd), monday(first)) / 7 + 1) % ph.catchup) === 0) return "catchup";
    return "build";
  }
  const planDays = (doc) => { const p = doc.pace?.days; return Array.isArray(p) && p.length === 7 && p.some(Boolean) ? p.map((x) => (x ? 1 : 0)) : [1, 1, 1, 1, 1, 1, 1]; };
  const weight = (doc, sched, d, sh) => (phase(doc, d, sh) !== "build" ? 0 : ((sched?.days || planDays(doc))[(parseIso(d).getUTCDay() + 6) % 7] || 0));
  function win(doc, u, sh) {
    let last = u.due;
    if (!last) { const later = units(doc).map((x) => x.opens).filter((o) => o > u.opens).sort(); last = later.length ? addDays(later[0], -1) : u.opens; }
    if (last < u.opens) last = u.opens;
    return [addDays(u.opens, sh), addDays(last, sh)];
  }
  function quota(doc, u, sched, total, d) {
    const sh = shift(doc, sched); const [a, b] = win(doc, u, sh);
    if (d < a || total <= 0) return 0;
    if (!sched) { if (!u.even) return total; sched = { days: planDays(doc) }; }  // an even split: the plan's own days
    let whole = 0; let upto = 0;
    for (let x = a; x <= b; x = addDays(x, 1)) { const w = weight(doc, sched, x, sh); whole += w; if (x <= d) upto += w; }
    if (whole) return Math.min(total, Math.ceil((total * upto) / whole));
    // no study day in the window: all of it on my first study day after it
    let next = b;
    for (let i = 1; i <= 60; i++) { const x = addDays(b, i); if (weight(doc, sched, x, sh)) { next = x; break; } }
    return d >= next ? total : 0;
  }
  return { units, start, shift, win, quota, phase, monday, diff, weight, planDays };
})();

// ---- 3.2: home, my log, the admin's counts ----

const squares = (days, mon) => h("span", { class: "sqs" }, [0, 1, 2, 3, 4, 5, 6].map((i) => {
  const d = addDays(mon, i); const v = days?.[d];
  return h("i", { class: v?.studied || v?.reviews ? "on" : d > today() ? "later" : "", title: pretty(d) });
}));

// 3.8.0: a squad's last 7 days together, totals only: [study days between
// us, how many of us studied]. Twin of board.squad_week.
function squadWeek(rows, day) {
  // a row's week is its 7 days to its own last sync: one `age` days ago counts at most 7 - age of
  // them, a week old or more none, a day ahead (a timezone ahead) as today; board.squad_week
  const at = (iso) => (/^\d{4}-\d{2}-\d{2}$/.test(String(iso)) ? Date.parse(`${iso}T00:00:00Z`) : NaN);
  const t = at(day);
  if (!Number.isFinite(t)) return [0, 0];
  const days = [];
  for (const r of rows || []) {
    if (typeof r.week !== "number" || !Number.isFinite(r.week)) continue;
    const d = at(r.day);
    if (!Number.isFinite(d)) continue;
    const age = Math.round((t - d) / 86400000);
    if (age >= -1 && age < 7) days.push(Math.min(7 - Math.max(age, 0), Math.max(0, Math.trunc(r.week))));
  }
  return [days.reduce((a, d) => a + d, 0), days.filter((d) => d).length];
}

// ---- 3.3: the board, as the add-on draws it (due_crew/board.py) ----

const Board = (() => {
  // 3.4 review, T3: headings as words (the medals keep the emoji)
  const HEADS = [["reviews", "Reviews"], ["time", "Time"], ["retention", "Retention"], ["streak", "Streak"]];
  const SQUAD_HEADS = [...HEADS, ["week", "7 days"]];
  const QUICK = ["🎉", "💪", "🔥", "👏", "🚀", "☕"];
  const fmtTime = (ms) => hm(Math.floor(ms / 60000));
  const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch { return null; } return v; };
  function ago(ts) {
    if (!ts) return ["", "faded"];
    const s = Math.max(0, (Date.now() - Date.parse(ts)) / 1000);
    if (isNaN(s)) return ["", "faded"];
    if (s < 300) return ["just now", "fresh"];
    if (s < 3600) return [`${Math.floor(s / 60)}m ago`, "fresh"];
    if (s < 86400) return [`${Math.floor(s / 3600)}h ago`, "hours"];
    return [`${Math.floor(s / 86400)}d ago`, "faded"];
  }
  const showed = (d) => !!d && ("studied" in d ? !!d.studied : !!(d.reviews || d.studyTimeMs || "accuracy" in d));
  const metrics = (d) => ({ reviews: d.reviews ?? null, time: d.studyTimeMs ?? null, retention: d.accuracy ?? null, streak: d.streak ?? null, new: d.newCards ?? null });
  function weekAgg(days, labels) {
    const found = labels.map((l) => days[l]).filter(Boolean);
    if (!found.length) return null;
    const sum = (k) => { const v = found.filter((d) => k in d).map((d) => d[k]); return v.length ? v.reduce((a, b) => a + b, 0) : null; };
    const accs = found.filter((d) => "accuracy" in d);
    let ret = null;
    if (accs.length) { const w = accs.reduce((n, d) => n + Math.max(d.reviews || 1, 1), 0); ret = accs.reduce((n, d) => n + d.accuracy * Math.max(d.reviews || 1, 1), 0) / w; }
    return { reviews: sum("reviews"), time: sum("studyTimeMs"), retention: ret, streak: ([...found].reverse().find((d) => "streak" in d) || {}).streak ?? null, new: sum("newCards") };
  }
  function examText(iso, today) {
    if (!iso) return "";
    const d = Sched.diff(iso, today);
    if (d < 0 || d > 14) return "";
    if (d === 0) return "exam today";
    if (d === 1) return "exam tomorrow";
    const x = parseIso(iso);
    return d < 7 ? `exam ${DAYS[x.getUTCDay()]}` : `exam ${x.getUTCDate()} ${MONTHS[x.getUTCMonth()]}`;
  }
  /** board.py _away_text: when they're back, from a day flagged away. */
  function awayText(awayTo, today) {
    if (!awayTo) return "away";
    const back = addDays(awayTo, 1);
    if (back <= today) return "away";
    if (back === addDays(today, 1)) return "back tomorrow";
    const d = parseIso(back);
    return `back ${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`;
  }
  /** A day's doc, with the away spell flagged on the days inside it, as the
   *  add-on reads a week (shapes._week_days). */
  function dayOf(w, l) {
    const d = (w.days || {})[l];
    if (w.awayFrom && w.awayTo && w.awayFrom <= l && l <= w.awayTo) return { ...(d || {}), away: true, awayTo: w.awayTo };
    return d;
  }
  /** room_model: a room counts until its last round ends. */
  function roomLive(room) {
    if (!room?.start) return false;
    const end = Date.parse(room.start) + (room.rounds * room.round + Math.max(0, room.rounds - 1) * (room.brk || 0)) * 60000;
    return end > Date.now();
  }
  /** rows for Today or Week, as board.build_rows: [ranked and show-up, the rest]. */
  function rows(people, period, sort, today) {
    const yest = addDays(today, -1), tomorrow = addDays(today, 1);
    const mon = Sched.monday(today);
    const wk = []; for (let x = mon; x <= today; x = addDays(x, 1)) wk.push(x);
    const last7 = []; for (let i = 0; i < 7; i++) last7.push(addDays(today, -i));
    const fresh = [], notyet = [], stale = [], quiet = [], paused = [];
    for (const p of people) {
      const w = p.week || {};
      const host = w.room && roomLive(w.room) ? people.find((x) => x.uid === w.room.host) : null;
      const r = { p, you: p.you, paused: !!w.paused, last: p.updatedAt || "", reviews: null, time: null, retention: null, streak: null, new: null,
        stale: false, quiet: false, notyet: false, status: "", away: "", exam: w.paused ? "" : examText(w.examDate, today),
        live: !w.paused && !!(w.liveUntil && Date.parse(w.liveUntil) > Date.now()),
        room: !w.paused && w.room && roomLive(w.room) ? (host ? `${(host.name || "?").split(" ")[0]}’s room` : "A study room") : "",
        recap: !w.paused && w.recap && w.recap.day === today ? w.recap : null,
        days7: last7.filter((l) => showed(dayOf(w, l))).length, daysWk: wk.filter((l) => showed(dayOf(w, l))).length, showup: false };
      if (r.paused) { paused.push(r); continue; }
      const flags = (d) => { r.status = d.status || ""; r.away = d.away ? awayText(d.awayTo, today) : ""; };
      if (period === "week") {
        const agg = weekAgg(w.days || {}, wk);
        if (!agg) {
          if (r.you || r.days7) { r.showup = !!r.days7; fresh.push(r); } else { r.quiet = true; quiet.push(r); }
          continue;
        }
        if (!r.daysWk) { r.notyet = true; notyet.push(r); continue; }  // a week of zeros: nothing to rank
        Object.assign(r, agg);
        r.showup = !!r.days7 && [r.reviews, r.time, r.retention, r.streak].every((v) => v === null);
        fresh.push(r);
      } else {
        // a friend whose day rolled over ahead of mine writes my "tomorrow"
        const t = dayOf(w, tomorrow) || dayOf(w, today), y = dayOf(w, yest);
        if (t && !showed(t) && (r.you || r.live || r.room)) { flags(t); r.notyet = !r.away; notyet.push(r); }  // me, or studying now: nothing counted yet
        else if (t && showed(t)) { Object.assign(r, metrics(t)); flags(t); r.showup = [r.reviews, r.time, r.retention, r.streak].every((v) => v === null); fresh.push(r); }
        // yesterday's numbers hold a row; a day of nothing doesn't: the bench
        else if (y && showed(y) && !r.you) { Object.assign(r, metrics(y)); flags(t || y); r.stale = true; stale.push(r); }
        else if (r.you) fresh.push(r);
        else { r.quiet = true; quiet.push(r); }
      }
    }
    const key = { reviews: "reviews", time: "time", retention: "retention", streak: "streak" }[sort] || "reviews";
    const val = (r) => (r[key] ?? -1);
    const byLast = (a, b) => (b.last || "").localeCompare(a.last || "");
    fresh.sort((a, b) => val(b) - val(a));
    stale.sort((a, b) => val(b) - val(a));
    return [fresh, [...notyet.sort(byLast), ...stale, ...quiet.sort(byLast), ...paused]];
  }

  function cheerMenu(uid, anchor) {
    document.querySelectorAll(".cheer-pop").forEach((x) => x.remove());
    const pop = h("div", { class: "cheer-pop", role: "menu" }, QUICK.map((e) => h("button", { class: "linkish", title: `Send ${e}`, onclick: async () => {
      pop.remove();
      try { await api("POST", `/cheers/${uid}`, { emoji: e }); anchor.textContent = "✓"; anchor.title = "Cheered"; window.dcMotion?.cheer(uid, e); }
      catch { anchor.title = "Couldn’t send. Try again."; }
    } }, e)));
    // 3.8.0: on the page, not in the table's scroll box (which clipped it), opening up near the bottom
    document.body.append(pop);
    const at = anchor.getBoundingClientRect(), ph = pop.offsetHeight;
    Object.assign(pop.style, { position: "fixed", right: `${Math.max(8, window.innerWidth - at.right)}px`,
      top: `${at.bottom + 4 + ph > window.innerHeight ? Math.max(8, at.top - ph - 4) : at.bottom + 4}px` });
    const close = () => { pop.remove(); window.removeEventListener("scroll", close, true); };
    window.addEventListener("scroll", close, true);
    setTimeout(() => document.addEventListener("click", function off(ev) { if (!pop.contains(ev.target) && ev.target !== anchor) { close(); document.removeEventListener("click", off); } }), 0);
  }

  /** board.plan_target: a status that starts with a number is a plan. */
  const planTarget = (st) => { const m = /^\s*(\d{1,5})(?!\d)/.exec(st || ""); const n = m ? Number(m[1]) : 0; return n > 0 && n <= 20000 ? n : null; };

  /** board._who (3.8.2): a crew row's name, their Pip in the emoji's place (sev.js), in their accent and
   *  their look; mine in my own. The name stays text. Without sev.js, the emoji as before. */
  function who(p) {
    const name = p.name || "?";
    if (typeof Sev !== "object") return h("span", { class: "who" }, `${p.emoji ? p.emoji + " " : ""}${name}`);
    return h("span", { class: "who" }, Sev.row(p.look, accentPair(p.accent), p.you ? "Your Pip" : `${name}’s Pip`), name);
  }

  /** board.squad_pip (3.8.21): someone's Pip on Squads, in the emoji's place: mine, a crewmate's in their
   *  colour and look (pips: the crew by uid, as /board brings them), anyone else plain in the default
   *  colour (a squadmate shares a name and an emoji, nothing more). Without sev.js, null: the emoji. */
  function squadPip(x, pips) {
    if (typeof Sev !== "object") return null;
    const p = pips.get(x.uid) || {}, you = x.uid === me?.uid;
    return Sev.row(p.look, accentPair(you ? p.accent || worn : p.accent), you ? "Your Pip" : `${x.name || "?"}’s Pip`);
  }

  /** board/base.py away_words: how long since someone was last here, in a word or two. */
  function awayWords(last) {
    const t = Date.parse(last || "");
    if (!t) return "";
    const hours = Math.floor(Math.max(0, Date.now() - t) / 3600000), days = Math.floor(hours / 24);
    if (days < 1) return `${Math.max(1, hours)}h`;
    if (days < 2) return "a day";
    if (days < 7) return `${days} days`;
    if (days < 14) return "a week";
    if (days < 28) return `${Math.floor(days / 7)} weeks`;
    if (days < 60) return "a month";
    return `since ${MONTHS[new Date(t).getMonth()]}`;
  }

  // board/crew.py's CHEER_IC, the same drawing: a popper throwing the week's squares, in the person's colour
  const CHEER_IC = '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
    + '<path d="M7.2 9.6c.5-1.2 1.6-1 2.7-.1l4.6 4.6c.9 1.1 1.1 2.2-.1 2.7L3.6 21.8c-.9.4-1.8-.5-1.4-1.4Z"/>'
    + '<rect x="11.2" y="4.2" width="3.6" height="3.6" rx="1" transform="rotate(18 13 6)"/>'
    + '<rect x="16.5" y="9" width="3.6" height="3.6" rx="1" transform="rotate(-14 18.3 10.8)"/>'
    + '<rect x="17.5" y="2.6" width="3.6" height="3.6" rx="1" transform="rotate(30 19.3 4.4)"/>'
    + '<rect x="10.9" y="1" width="2.6" height="2.6" rx="1" opacity="0.55" transform="rotate(-10 12.2 2.3)"/>'
    + '<rect x="20.3" y="14.1" width="2.6" height="2.6" rx="1" opacity="0.55" transform="rotate(12 21.6 15.4)"/>'
    + '</svg>';
  /** board/crew.py's cheer_pill, with_pill: the Cheer pill after a crewmate's name, on Crew, a squad's table and
   *  the days-only view alike; the line gives way (.nmt) in a narrow window, the pill never does. */
  const cheerPill = (uid, name) => {
    const pill = h("button", { class: "linkish cpill", title: "Send a cheer", "aria-label": `Cheer ${name}`, onclick: (e) => cheerMenu(uid, e.currentTarget) });
    pill.innerHTML = CHEER_IC;  // our own drawing, nobody's words
    return pill;
  };
  const withPill = (kids, pill) => h("span", { class: "nml" }, h("span", { class: "nmt" }, kids), pill);
  function nameCell(r, period) {
    const p = r.p;
    // board.py 3.11.8: the line gives way (.nmt), the cheer's pill after it never does; mine has no pill
    const cell = h("span", { class: "nmt" }, who(p));
    // board.py _chip: one chip, the most time-bound; green only for studying
    // now or a room, amber only for an exam
    if (!r.quiet) {
      if (r.room) cell.append(h("span", { class: "chip live" }, `in ${r.room}`));
      else if (r.live) cell.append(h("span", { class: "chip live" }, "studying now"));
      else if (r.exam) cell.append(h("span", { class: "chip exam" }, r.exam));
      else if (r.away) cell.append(h("span", { class: "chip" }, r.away === "away" ? "away" : `away · ${r.away}`));
      else if (r.recap) cell.append(h("span", { class: "chip", title: r.recap.name }, `week ${r.recap.n} done`));
    }
    if (r.paused) cell.append(h("span", { class: "ago faded it" }, " · on a break"));
    else if (r.quiet) { const [t] = ago(r.last); if (t) cell.append(h("span", { class: "ago faded" }, ` (${t})`)); }
    else if (r.notyet) {
      // a phone's reviews reach us only once their computer's Anki syncs:
      // say when we last heard, not that they haven't studied
      const [t] = ago(r.last);
      cell.append(h("span", { class: "ago faded" }, ` · nothing ${period === "week" ? "this week" : "yet"}${t && t !== "just now" ? ` as of ${t}` : ""}`));
    }
    else if (r.stale) cell.append(h("span", { class: "ago faded" }, " · yesterday"));
    else if (r.showup && r.daysWk) cell.append(h("span", { class: "ago faded" }, ` · ${r.daysWk} day${r.daysWk === 1 ? "" : "s"} this week`));
    // board.py 3.9.1: the cheer is a pill after the name (and its line). 3.11.8: always there, drawn
    const line = h("span", { class: "nml" }, cell);
    if (!r.you) line.append(cheerPill(p.uid, p.name));
    const td = h("td", { class: "nm" }, line);
    if (r.status) {
      // 2.10: a status that starts with a number is a plan, ticked by the day's reviews
      const target = planTarget(r.status), done = r.reviews;
      const lead = target && Number.isInteger(done) && !r.stale
        ? (done >= target ? "✓ " : h("span", {}, "📝 ", h("span", { class: "plan" }, h("i", { style: `width:${Math.min(100, Math.round((100 * done) / target))}%` })), `${done.toLocaleString()} · `))
        : null;
      td.append(h("div", {}, h("span", { class: "bub", title: r.status }, lead, r.status)));
    }
    return td;
  }

  /** board._corner (3.8.0, head row B): a picker in the header's top-left corner. */
  const corner = (picker) => h("th", { class: "lt corner", colspan: 2 }, picker);
  function table(people, period, today, onSort, picker = null) {
    const kept = store("dc-sort") || "reviews";  // "week" is the squads' own column
    const sort = HEADS.some(([k]) => k === kept) ? kept : "reviews";
    const [fresh, dormant] = rows(people, period, sort, today);
    const head = h("tr", {}, picker ? corner(picker) : [h("th"), h("th")], HEADS.map(([k, l]) => h("th", { class: `k-${k}${k === sort ? " on" : ""}` },
      h("button", { class: "linkish", onclick: () => { store("dc-sort", k); onSort(); } }, l + (k === sort ? " ▾" : "")))));
    const tr = (r, rank) => {
      // T5: how many were new, on the Week tab
      const rv = r.reviews === null ? "—" : h("span", {}, r.reviews.toLocaleString(), period === "week" && r.new > 0 && r.reviews > 0 ? h("small", {}, r.new >= r.reviews ? "all new" : `${Math.min(r.new, r.reviews).toLocaleString()} new`) : null);
      const dash = r.paused || r.quiet || r.notyet;
      return h("tr", { class: [r.you ? "you" : "", r.stale || r.quiet || r.paused || r.notyet ? "dim" : ""].join(" ").trim(), "data-uid": r.p.uid },
        h("td", { class: "rk" }, rank), nameCell(r, period),
        h("td", { class: "n" }, dash ? "—" : rv), h("td", { class: "n k-time" }, dash || r.time === null ? "—" : fmtTime(r.time)),
        h("td", { class: "n k-retention" }, dash || r.retention === null ? "—" : `${r.retention.toFixed(1)}%`),
        h("td", { class: "n" }, dash || r.streak === null ? "—" : String(r.streak)));
    };
    // board/crew.py's _bench_html (3.9.12): a friend away longer than yesterday, or on a break, has no row: they
    // sit on the bench under the board, a name and how long. (Q3's fold of the long quiet went with it.)
    const bench = dormant.filter((r) => (r.quiet || r.paused) && !r.you);
    const tbl = h("table", { class: "brdt" });
    // board/crew.py (3.9.9): no medals, no places: the order says it
    const body = [...fresh.map((r) => tr(r, r.showup ? "✓" : "")), ...dormant.filter((r) => !bench.includes(r)).map((r) => tr(r, ""))];
    tbl.append(h("thead", {}, head), h("tbody", {}, body));
    const seats = bench.slice(0, 12).map((r) => {
      const how = awayWords(r.last);  // on a break or not: how long since they were here
      const pip = typeof Sev === "object" ? Sev.row(r.p.look, accentPair(r.p.accent), `${r.p.name || "?"}’s Pip, away`) : h("span", { class: "bi" }, (r.p.name || "?").trim().charAt(0).toUpperCase());
      return h("span", { class: "bn", title: `${r.p.name}${how ? ` · ${how}` : ""}` }, pip, h("span", { class: "bm" }, r.p.name), h("span", { class: "bw" }, how));
    });
    if (bench.length > 12) seats.push(h("span", { class: "bn more" }, `+${bench.length - 12} more`));
    return h("div", {}, h("div", { class: "scrollx" }, tbl), bench.length ? h("div", { class: "bench", "aria-label": "Not here lately" }, seats) : null);
  }

  /** show-up mode, as _presence_html: a square a day, Monday to today,
   *  nothing ranked; sorted by squares lit, then name. picker: Crew's views
   *  in the header's corner, "N showed up today" under the table. */
  function presence(people, today, picker = null) {
    const mon = Sched.monday(today); const wk = []; for (let x = mon; x <= today; x = addDays(x, 1)) wk.push(x);
    const [fresh, dormant] = rows(people, "today", "reviews", today);
    const lit = (r) => wk.filter((l) => showed(dayOf(r.p.week || {}, l))).length;
    fresh.sort((a, b) => lit(b) - lit(a) || (a.p.name || "").toLowerCase().localeCompare((b.p.name || "").toLowerCase()));
    const todayN = fresh.filter((r) => showed(dayOf(r.p.week || {}, addDays(today, 1)) || dayOf(r.p.week || {}, today))).length;  // as rows(): a friend ahead's today first
    const note = (r) => r.paused ? h("span", { class: "ago faded it" }, " · on a break")
      : r.quiet ? (ago(r.last)[0] ? h("span", { class: "ago faded" }, ` (${ago(r.last)[0]})`) : null)
      : r.stale ? h("span", { class: "ago faded" }, " · yesterday")
      : r.away ? h("span", { class: "ago faded" }, ` ✈️ ${r.away}`) : null;
    const said = `${todayN} showed up today`;
    return h("div", {}, h("div", { class: "scrollx" }, h("table", { class: "brdt" },
      h("thead", {}, h("tr", {}, picker ? corner(picker) : h("th", { class: "lt", colspan: 2 }, said), wk.map((l) => h("th", { class: l === today ? "sqh on" : "sqh" }, "MTWTFSS"[(parseIso(l).getUTCDay() + 6) % 7])))),
      h("tbody", {}, [...fresh, ...dormant].map((r) => h("tr", { class: [r.you ? "you" : "", r.paused || r.quiet || r.stale ? "dim" : ""].join(" ").trim() },
        h("td", { class: "rk" }), h("td", { class: "nm" }, r.you ? [who(r.p), note(r)] : withPill([who(r.p), note(r)], cheerPill(r.p.uid, r.p.name))),
        wk.map((l) => { const d = dayOf(r.p.week || {}, l); return h("td", { class: "sqc" }, h("i", { class: `sq${showed(d) ? " on" : d?.away ? " away" : ""}` })); })))))),
      picker ? h("p", { class: "muted small sum" }, said) : null);
  }

  /** The Decks tab, as _decks_body: a group per deck I share, my bar and
   *  each crewmate's with the same deck. picker: Crew's views, on a line of
   *  their own with the key at its right (3.8.0, head row B). */
  function decks(me, crew, decksBy, today, picker = null) {
    const mine = decksBy[me.uid] || [];
    const key = () => h("span", { class: "dkey" }, h("i", { class: "fm" }), "mature", h("i", { class: "fs" }), "seen", h("i", { class: "fo" }), "unsuspended");
    const top = picker ? h("div", { class: "pline" }, picker, mine.length ? key() : null) : null;
    if (!mine.length) return h("div", {}, top, h("p", { class: "muted small" }, "No shared decks yet. In Anki: Crew › Decks › Share a deck. Matching decks pair up on their own."));
    const match = (a, b) => { const x = new Set(a.sig || []); return (b.sig || []).some((g) => x.has(g)); };
    const days = [today, addDays(today, 1)];
    const bar = (name, d, isMe) => {
      const total = Math.max(d.total || 0, 1); const pct = (v) => Math.min(100, Math.round((100 * (v || 0)) / total));
      const counts = `${(d.seen || 0).toLocaleString()} / ${(d.total || 0).toLocaleString()}${d.ret != null ? ` · ${Math.round(d.ret)}%` : ""}`;
      const tip = [`${(d.seen || 0).toLocaleString()} seen`, `${(d.mature || 0).toLocaleString()} mature`, d.open != null ? `${Number(d.open).toLocaleString()} unsuspended` : null,
        `${(d.total || 0).toLocaleString()} total`, d.ret != null ? `${Number(d.ret).toFixed(1)}% retention, last 7 days` : null].filter(Boolean).join(" · ");
      return h("div", { class: `dr${isMe ? " me" : ""}`, title: tip },
        h("span", { class: "dn" }, name), h("span", { class: "dtrack" }, d.open != null ? h("i", { class: "fo", style: `left:${pct(d.seen)}%;width:${Math.max(0, pct(d.open) - pct(d.seen))}%` }) : null,
          h("i", { class: "fs", style: `width:${pct(d.seen)}%` }), h("i", { class: "fm", style: `width:${pct(d.mature)}%` })),
        h("span", { class: "n" }, h("span", {}, counts), d.today && days.includes(d.day) ? h("small", { class: "dd" }, `+${Number(d.today).toLocaleString()} today`) : null));
    };
    return h("div", {}, top, mine.map((d) => h("div", { class: "dg" }, h("b", { class: "dgh" }, d.name),
      bar(me.name || "You", d, true), crew.map((f) => { const od = (decksBy[f.uid] || []).find((x) => match(d, x)); return od ? bar(f.name, od, false) : null; }))),
      top ? null : h("p", { class: "muted small dleg" }, key()));
  }

  /** A squad board, as _squads_html: one squad at a time behind a
   *  switcher, no places (3.9.9), no medals, no cheers; these aren't necessarily
   *  people you know. Synced today with nothing studied yet sits under the
   *  ranked, with dashes. */
  let squadsGot = null;  // {at, list, boards: {id: board}}: a sort redraws from these, not the network
  const isoWeek = (iso) => {
    const d = parseIso(iso); const dow = (d.getUTCDay() + 6) % 7; d.setUTCDate(d.getUTCDate() - dow + 3);
    const y = d.getUTCFullYear(); const first = new Date(Date.UTC(y, 0, 4));
    return `${y}-W${String(1 + Math.round(((d - first) / 86400000 - 3 + ((first.getUTCDay() + 6) % 7)) / 7)).padStart(2, "0")}`;
  };
  /** plans: 3.8.0, the plans whose squad I'm in ({id: "plan:<plan id>", pid,
   *  name}), pills after my own; onLeft(pid) when I leave one here. */
  async function squads(showUp, crewUids, pendingUids, onSort, refresh, plans = [], onLeft = () => {}, pips = new Map()) {
    const day = todayLocal(), yday = addDays(day, -1);
    if (!squadsGot || Date.now() - squadsGot.at > 60000) {
      const { squads: got } = await api("GET", "/squads/mine");
      squadsGot = { at: Date.now(), list: got, boards: {} };
    }
    const list = squadsGot.list;
    const joinOrCreate = h("button", { class: "linkish add", onclick: () => { const box = document.querySelector(".rail .codebox input, .rail input"); if (box) { box.focus(); box.scrollIntoView({ block: "center" }); } } }, "+ join or create");
    if (!list.length && !plans.length) return h("div", {}, h("div", { class: "sqsw" }, joinOrCreate),
      h("p", { class: "muted small" }, "Join with a code, or make one in Anki."));
    let cur = store("dc-squad");
    if (!list.some((q) => q.id === cur) && !plans.some((q) => q.id === cur)) cur = (list[0] || plans[0]).id;
    const pill = (q) => h("button", { class: `linkish${q.id === cur ? " on" : ""}`, onclick: () => { store("dc-squad", q.id); onSort(); } }, q.name);
    const sw = h("div", { class: "sqsw" }, list.map(pill), plans.map(pill), joinOrCreate);
    const plan = plans.find((q) => q.id === cur);
    if (plan) return h("div", {}, sw, PlanSquad.view(plan.pid, onSort, { left: () => { store("dc-squad", ""); onLeft(plan.pid); }, pip: (x) => squadPip(x, pips) }));
    // only the squad on screen is fetched; another one when it's picked
    if (!(cur in squadsGot.boards)) squadsGot.boards[cur] = await api("GET", `/squads/${cur}?wk=${isoWeek(day)}`).catch(() => null);
    const sq = squadsGot.boards[cur];
    if (!sq) return h("div", {}, sw, h("p", { class: "muted small" }, "Couldn’t load. Check your connection and Refresh."));
    const sort = store("dc-sort") || "reviews";
    const field = { reviews: "reviews", time: "studyTimeMs", retention: "accuracy", streak: "streak", week: "week" }[sort] || "reviews";
    const rows = sq.rows || [];
    const zero = (r) => r.reviews === 0 && !r.studyTimeMs;
    const live = rows.filter((r) => r.day === day && !zero(r));
    const waitingToday = rows.filter((r) => r.day === day && zero(r));
    const rest = rows.filter((r) => r.day !== day).sort((x, y) => (y.day || "").localeCompare(x.day || ""));
    if (showUp) live.sort((x, y) => (y.week || 0) - (x.week || 0) || x.name.localeCompare(y.name));
    else live.sort((x, y) => (y[field] ?? -1) - (x[field] ?? -1));
    const together = live.reduce((n, r) => n + (r.reviews || 0), 0);
    let line = `${rows.length.toLocaleString()} in ${sq.name}` + (sq.open === false ? " · locked" : "");
    if (live.length) line += showUp ? ` · ${live.length.toLocaleString()} showed up today` : ` · ${live.length.toLocaleString()} studying today · ${together.toLocaleString()} reviews together`;
    const heads = showUp ? [h("th", {}, "📅 7 days")] : SQUAD_HEADS.map(([k, l]) => h("th", { class: `k-${k}${k === sort ? " on" : ""}` },
      h("button", { class: "linkish", onclick: () => { store("dc-sort", k); onSort(); } }, l + (k === sort ? " ▾" : ""))));
    const numberless = (r) => ["reviews", "studyTimeMs", "accuracy", "streak"].every((k) => r[k] == null);
    const body = [...live, ...waitingToday, ...rest].map((r) => {
      const you = r.uid === me.uid, today = r.day === day, nyet = today && zero(r);
      const notes = [];
      if (!you) {
        if (crewUids.has(r.uid)) notes.push(h("span", { class: "ago faded" }, " · crew"));
        else if (pendingUids.has(r.uid)) notes.push(h("span", { class: "ago faded" }, " · waiting"));
      }
      if (!today) notes.push(h("span", { class: "ago faded" }, ` · ${r.day === yday ? "yesterday" : "quiet"}`));
      else if (nyet) notes.push(h("span", { class: "ago faded" }, " · nothing yet today"));
      const rank = today && !nyet && (showUp || numberless(r)) ? "✓" : "";  // 3.9.9: no places, as on Crew (board/squads.py)
      const wk7 = h("td", { class: "n" }, r.week != null ? `${r.week}/7` : "—");
      const cells = showUp ? [wk7] : nyet ? [h("td", { class: "n" }, "—"), h("td", { class: "n k-time" }, "—"), h("td", { class: "n k-retention" }, "—"), h("td", { class: "n" }, "—"), wk7] : [
        h("td", { class: "n" }, r.reviews == null ? "—" : h("span", {}, r.reviews.toLocaleString(), r.newCards > 0 && r.reviews > 0 ? h("small", {}, r.newCards >= r.reviews ? "all new" : `${r.newCards.toLocaleString()} new`) : null)),
        h("td", { class: "n k-time" }, r.studyTimeMs != null ? fmtTime(r.studyTimeMs) : "—"),
        h("td", { class: "n k-retention" }, r.accuracy != null ? `${r.accuracy.toFixed(1)}%` : "—"),
        h("td", { class: "n" }, r.streak != null ? String(r.streak) : "—"), wk7];
      const name = h("span", { class: "who" }, squadPip(r, pips) || (r.emoji ? r.emoji + " " : ""), r.name);
      return h("tr", { class: [you ? "you" : "", today && !nyet ? "" : "dim"].join(" ").trim() },
        h("td", { class: "rk" }, rank), h("td", { class: "nm" }, !you && crewUids.has(r.uid) ? withPill([name, ...notes], cheerPill(r.uid, r.name)) : [name, ...notes]), cells);
    });
    // 3.6: the Squads tab's bingo card, as board.py bingo_card_html: the
    // grid small, how many stamped, what's closest to a line. The Worker
    // works it out with the add-on's own evaluate; never who stamped what.
    let bingo = null;
    if (sq.bingo && sq.bingoEv) {
      const ev = sq.bingoEv, CELLS = [0, 1, 2, 3, 5, 6, 7, 8];
      const cells = [0, 1, 2, 3, 4, 5, 6, 7, 8].map((c) => h("i", { class: c === 4 ? (ev.middle.done ? "on" : "m") : (ev.squares[CELLS.indexOf(c)]?.done ? "on" : "") }));
      const stamps = ev.squares.filter((q) => q.done).length + (ev.middle.done ? 1 : 0);
      const state = ev.lines >= 8 ? "the whole card" : ev.lines ? (ev.lines === 1 ? "BINGO" : `${ev.lines} lines`)
        : (ev.closest || []).length === 1 ? "one away from bingo" : `${(ev.closest || []).length} away from bingo`;
      // K3: the card as a picture, for the group chat; never who stamped what
      const at = (c) => (c === 4 ? { icon: sq.bingo.middle?.icon, done: !!ev.middle.done } : { icon: sq.bingo.squares?.[CELLS.indexOf(c)]?.icon, done: !!ev.squares[CELLS.indexOf(c)]?.done });
      const card = () => {
        const done = [0, 1, 2, 3, 4, 5, 6, 7, 8].map((c) => at(c).done);
        const inLine = Array(9).fill(false);
        for (const l of [[0, 1, 2], [3, 4, 5], [6, 7, 8], [0, 3, 6], [1, 4, 7], [2, 5, 8], [0, 4, 8], [2, 4, 6]]) if (l.every((c) => done[c])) l.forEach((c) => { inLine[c] = true; });
        Cards.open({ kind: "bingo", title: "Share our bingo", file: `due-crew-bingo-${String(sq.bingo.wk || isoWeek(day)).toLowerCase()}`, sizes: ["square"], switches: [],
          data: { name: sq.name || "Our squad", week: String(Number(String(sq.bingo.wk || isoWeek(day)).split("W")[1]) || ""), icons: [0, 1, 2, 3, 4, 5, 6, 7, 8].map((c) => at(c).icon || ""),
            done, inLine, stamps, state, shout: ev.lines ? "BINGO" : "Squad bingo" } });
      };
      bingo = h("div", { class: "bgcard" }, h("span", { class: "bgmini" }, cells),
        h("span", { class: "bgt" }, h("b", {}, "Squad bingo"), h("span", { class: "muted" }, `${stamps} of 9 · ${state}`)),
        h("span", { class: "muted small", title: ev.closest?.length ? `Closest line: ${ev.closest.join(", ")}` : "" }, "The whole card is in Anki · ",
          h("button", { class: "linkish", onclick: card }, "Share ›")));
    }
    // the squad's own line, as the add-on's (its code lives only in Anki)
    const acts = [];
    if (sq.founder === me.uid) acts.push(h("button", { class: "linkish", onclick: async (e) => {
      e.target.disabled = true;
      try { await api("PATCH", `/squads/${sq.id}`, { open: sq.open === false }); squadsGot = null; refresh(); } catch { e.target.disabled = false; }
    } }, sq.open === false ? "Open" : "Lock"));
    const leave = h("button", { class: "linkish", onclick: async (e) => {
      if (e.target.dataset.sure !== "1") { e.target.dataset.sure = "1"; e.target.textContent = `Leave ${sq.name}? Click again`; return; }
      try { await api("DELETE", `/squads/${sq.id}/members/${me.uid}`); store("dc-squad", ""); squadsGot = null; refresh(); } catch { e.target.textContent = "Couldn’t leave. Try again."; }
    } }, "Leave");
    acts.push(leave);
    const foot = h("div", { class: "sqline" }, acts.flatMap((a, i) => (i ? [" · ", a] : [a])));
    if (!body.length) return h("div", {}, sw, bingo, h("p", { class: "muted small" }, "No one’s synced yet."), foot);
    // 3.8.0: the squad's week, totals only, as board._squad_week_line
    const [wkDays, wkPeople] = squadWeek(rows, day);
    const wkLine = wkPeople >= 2 ? h("p", { class: "muted small sum sqwk" }, "Last 7 days: ", h("b", {}, wkDays.toLocaleString()),
      ` study days between ${wkPeople.toLocaleString()} of you`) : null;
    // 3.8.0, head row B: the squads' names in the table's corner, its line under it, then the bingo card
    return h("div", {}, h("div", { class: "scrollx sqb" }, h("table", { class: "brdt" },
      h("thead", {}, h("tr", {}, corner(sw), heads)), h("tbody", {}, body))), h("p", { class: "muted small sum" }, line), wkLine, bingo, foot);
  }

  function shareText(people, today) {
    const me = people.find((p) => p.you); const d = (me?.week?.days || {})[today] || {};
    const bits = [d.reviews != null ? `${d.reviews.toLocaleString()} reviews` : null, d.studyTimeMs ? fmtTime(d.studyTimeMs) : null, d.accuracy != null ? `${d.accuracy.toFixed(1)}%` : null, d.streak ? `🔥 ${d.streak}` : null].filter(Boolean);
    return `Due Crew · ${pretty(today)}: ${bits.join(" · ") || "showed up"}`;
  }

  function shareWeek(people, today) {
    const me = people.find((p) => p.you); const mon = Sched.monday(today);
    const wk = []; for (let x = mon; x <= today; x = addDays(x, 1)) wk.push(x);
    const a = weekAgg(me?.week?.days || {}, wk) || {};
    const n = wk.filter((l) => showed((me?.week?.days || {})[l])).length;
    const bits = [a.reviews != null ? `${a.reviews.toLocaleString()} reviews` : null, a.time ? fmtTime(a.time) : null, `${n} of ${wk.length} days`].filter(Boolean);
    return `Due Crew · week of ${pretty(mon)}: ${bits.join(" · ")}`;
  }
  const forget = () => { squadsGot = null; };  // a page load or Refresh reads them again
  return { table, presence, decks, squads, shareText, shareWeek, ago, store, forget, showed, weekAgg };
})();

const todayLocal = () => today();

async function home() {
  Board.forget();
  const [b, plansR, sett, logR] = await Promise.all([api("GET", "/board?keep=1&decks=1&feed=1"), api("GET", "/plans/mine"),
    api("GET", "/settings").catch(() => null), api("GET", "/log").catch(() => ({ days: {} }))]);
  const t = today();
  const mon = Sched.monday(t);
  const showUp = !!sett?.settings?.show_up;
  // 3.8.2: my row's Pip wears my accent (/auth/me's, the one the site wears) and my look (/board's me)
  const people = [{ ...b.me, you: true, accent: me?.accent || worn }, ...b.friends.filter((f) => f.mutual)];
  const crew = b.friends.filter((f) => f.mutual);
  const waiting = b.friends.filter((f) => !f.mutual);
  // board.py _head (3.8.0): the board is your people, Crew and Squads.
  // Crew's views are its picker (crew_views: Today, Week, Decks; show-up mode
  // has This week and Decks), and the Crew pill goes back to the last one.
  // What's mine (Anki's You bubble: Due, Plans) is the rail's.
  const tabs = [["crew", "Crew"], ["squads", "Squads"]];
  const views = showUp ? [["today", "This week"], ["decks", "Decks"]] : [["today", "Today"], ["week", "Week"], ["decks", "Decks"]];
  let tab = Board.store("dc-tab") || "crew";
  let view = Board.store("dc-crew") || "today";
  if (tab === "today" || tab === "week" || tab === "decks") { view = tab; tab = "crew"; }  // a tab before 3.8.0
  if (!tabs.some(([k]) => k === tab)) tab = "crew";  // and Plans, now the rail's
  if (showUp && view === "week") view = "today";  // _crew_on: one view for both
  if (!views.some(([k]) => k === view)) view = "today";
  const pills = h("span", { class: "pills" });
  const panel = h("div");
  const fetched = Date.now();
  const updated = h("span", { class: "muted" });
  // 3.8.0: what changed moves, as on the add-on's board (motion.js, the same file)
  async function draw() {
    const root = pills.closest(".brd") || panel.parentNode || panel;
    let mo = null;
    try { mo = window.dcMotion ? dcMotion.before(root) : null; } catch { mo = null; }
    await drawNow();
    try { if (mo) dcMotion.after(root, mo); } catch { /* the board's drawn either way */ }
  }
  async function drawNow() {
    if (typeof drawFoot === "function") drawFoot();
    pills.replaceChildren(...tabs.map(([k, l]) => h("button", { class: tab === k ? "on" : "", onclick: () => { tab = k; Board.store("dc-tab", k); draw(); } }, l)));
    const mins = Math.floor((Date.now() - fetched) / 60000);
    updated.textContent = mins < 1 ? "Updated just now" : `Updated ${mins}m ago`;
    if (tab === "squads") {
      // 3.8.0: a plan's squad is a pill too; in it is sharing my progress (3.7.6), unless still asked
      const mine = followed.filter((p) => p.following.share && !p.following.teamAsk).map((p) => ({ id: `plan:${p.id}`, pid: p.id, name: p.name }));
      const left = (pid) => { const p = followed.find((x) => x.id === pid); if (p) p.following.share = false; draw(); };
      panel.replaceChildren(h("p", { class: "muted small" }, "Loading…"));
      return panel.replaceChildren(await Board.squads(showUp, new Set(crew.map((f) => f.uid)), new Set(waiting.map((f) => f.uid)), draw, draw, mine, left,
        new Map(people.map((p) => [p.uid, p]))));  // 3.8.21: their Pips, mine and my crew's in colour
    }
    const picker = h("div", { class: "sqsw" }, views.map(([k, l]) =>
      h("button", { class: `linkish${view === k ? " on" : ""}`, onclick: () => { view = k; Board.store("dc-crew", k); draw(); } }, l)));
    if (view === "decks") return panel.replaceChildren(Board.decks(b.me, crew, b.decks || {}, t, picker));
    panel.replaceChildren(...[showUp ? Board.presence(people, t, picker) : Board.table(people, view, t, draw, picker), crew.length ? null : solo()].filter(Boolean));
  }
  // board.py C5: until a friend adds me back, the invite is the board
  function solo() {
    // board.py's words; the code and Got a code? are the Friends panel's, beside it
    const wait = !waiting.length ? "Send a friend your invite. Once you’ve added each other, they’re here." : waiting.length <= 2
      ? `Waiting for ${waiting.map((f) => f.name).join(" and ")} to add you back.` : `Waiting for ${waiting.length} people to add you back.`;
    return h("div", { class: "solo" }, h("b", {}, "Bring your crew"), h("span", { class: "muted" }, wait),
      b.me.code ? h("div", { class: "row" }, h("button", { onclick: (e) => copyInvite(b.me.code, e.target) }, "Copy invite")) : null);
  }
  // You › Plans (3.8.0), as far as the site can show it, in the rail: each
  // plan I follow, on track or behind; the day-by-day lives on its page and
  // in Anki. Following none, the ways in
  function plansPanel() {
    if (!followed.length) return h("section", { class: "panel" }, h("h4", {}, "Plans"), planInvites(),
      h("small", { class: "muted" }, "A plan opens a deck’s cards on their days. Find one in the library, paste its code below, or make one in Anki."),
      h("div", { class: "row" }, link("/library", "The library ›"), link("/plans", "Your plans ›")));
    return h("section", { class: "panel" }, h("h4", {}, "Plans", link("/log", "Log")), planInvites(), followed.map((p) => onTrack(p, true)));
  }
  /** 3.8.1: a plan I'm asked to co-write, or offered to keep (the board's planInvites), above
   *  the plans, as the add-on's board says it: Yes or No, one request each. */
  function planInvites() {
    const inv = (b.planInvites || []).filter((x) => x && x.id && !x.done);
    if (!inv.length) return null;
    return h("div", { class: "pinvs" }, inv.map((x) => {
      const by = x.by || {};
      const st = h("span", { class: "status small", role: "status" });
      const answer = async (yes, btn) => {
        btn.parentNode.querySelectorAll("button").forEach((y) => { y.disabled = true; });
        try { await api("POST", `/plans/${x.id}/invite`, { yes, ...(x.kind === "coauthor" || x.kind === "owner" ? { kind: x.kind } : {}) }); }
        catch (err) {
          btn.parentNode.querySelectorAll("button").forEach((y) => { y.disabled = false; });
          st.className = "status bad small"; st.textContent = err.body?.error === "no_invite" ? "That invite isn’t there any more." : "That didn’t work. Try again.";
          return;
        }
        x.done = yes ? "yes" : "no";
        line.replaceChildren(yes ? h("span", { class: "small" }, x.kind === "owner" ? `${x.name} is yours. ` : `You co-write ${x.name}. `, link(`/plans/${x.id}/edit`, "Open it ›"))
          : h("span", { class: "small muted" }, x.kind === "owner" ? `You said no to keeping ${x.name}.` : `You said no to co-writing ${x.name}.`));
      };
      const who = [by.emoji ? `${by.emoji} ` : "", h("b", {}, by.name || "Someone")];
      const line = h("div", { class: "pinv" },
        h("span", { class: "small" }, ...(x.kind === "owner" ? [...who, " offered you ", h("b", {}, x.name), " to keep."]
          : [...who, " asked you to co-write ", h("b", {}, x.name), ". Its tags would go on your notes in Anki."])),
        h("span", { class: "row" }, h("button", { class: "ghost", onclick: (e) => answer(true, e.currentTarget) }, "Yes"),
          h("button", { class: "quiet", onclick: (e) => answer(false, e.currentTarget) }, "No")), st);
      return line;
    }));
  }
  // board.py's footer (3.9.10): Friends (adding one, Copy invite; sharing a deck starts in Anki's
  // Crew › Decks) and Share my stats (as text, then as a picture: 3.7.1, H3), who I'm waiting on;
  // Refresh as a quiet icon. The scrapbook is Anki's alone: it's kept on that computer
  const footLeft = h("span", { class: "fl" });
  const toCode = () => { const i = document.getElementById("anycode"); if (i) { i.focus(); i.scrollIntoView({ block: "center" }); } };
  function menu(label, items) {
    const btn = h("button", { class: "linkish", "aria-haspopup": "menu", onclick: (e) => {
      document.querySelectorAll(".crew-pop").forEach((x) => x.remove());
      const pop = h("div", { class: "cheer-pop crew-pop", role: "menu" }, items.map(([l, go]) => go
        ? h("button", { class: "linkish", role: "menuitem", onclick: () => { pop.remove(); go(btn); } }, l)
        : h("span", { class: "hd" }, l)));
      pop.style.left = `${btn.offsetLeft}px`;
      e.currentTarget.after(pop);
      setTimeout(() => document.addEventListener("click", function off(ev) { if (!pop.contains(ev.target)) { pop.remove(); document.removeEventListener("click", off); } }), 0);
    } }, label);  // 3.8.0: no caret, as in Anki
    return btn;
  }
  function drawFoot() {
    const crewItems = [["Add a friend…", toCode]];
    // its "Copied." goes where Share's does, not over the menu's name
    if (b.me.code) crewItems.push(["Copy invite", () => copyInvite(b.me.code, { set textContent(v) {
      if (v === "Copy invite") return;
      updated.textContent = v; setTimeout(() => { updated.textContent = "Updated just now"; }, 2400);
    } })]);
    const shareItems = [["As text"]];
    if (!showUp) shareItems.push(["My day", () => share(Board.shareText(people, t))]);
    shareItems.push(["Our week", () => share(Board.shareWeek(people, t))], ["As a picture"]);
    if (!showUp) shareItems.push(["My day…", () => weekCard(true)]);
    shareItems.push(["My week…", () => weekCard()],
      ["My year…", () => openYearCard(logR.days || {}, t.slice(0, 4), logR.cheers || {})],
      ["All time…", () => openYearCard(logR.days || {}, "all", logR.cheers || {})]);
    footLeft.replaceChildren(...[menu("Friends", crewItems), menu("Share my stats", shareItems), waiting.length ? h("button", { class: "pillw", title: `Waiting for ${waiting.map((f) => f.name).join(", ")} to add you back`,
      onclick: () => { const i = document.getElementById("anycode"); if (i) i.scrollIntoView({ block: "center" }); } }, `${waiting.length} waiting`) : null].filter(Boolean));
  }
  const share = async (text) => {
    try { await navigator.clipboard.writeText(text); updated.textContent = "Copied"; } catch { updated.textContent = text; }
    setTimeout(() => { updated.textContent = "Updated just now"; }, 1800);
  };
  const followed = plansR.plans.filter((p) => p.following);
  await draw();
  // 3.8.0 (Board in Motion, 22): a friend arrives, once each in this browser; the first time, everyone's known
  try {
    const k = `dc-seen:${b.me.uid}`, was = JSON.parse(localStorage.getItem(k) || "null"), now = crew.map((f) => f.uid);
    if (Array.isArray(was)) { const fresh = now.filter((u) => !was.includes(u)); if (fresh.length) window.dcMotion?.arrive(fresh); }
    localStorage.setItem(k, JSON.stringify([...new Set([...(Array.isArray(was) ? was : []), ...now])].slice(-300)));
  } catch { /* no storage: nothing to say */ }
  const my = b.me.week?.days || {};
  // K1: my week as a picture; a number my Privacy switches keep home isn't in my week to draw.
  // K7: today's is the same card with today's numbers.
  function weekCard(oneDay) {
    const lv = heatLevel(logR.days || {});
    const sofar = [];
    const days = [0, 1, 2, 3, 4, 5, 6].map((i) => {
      const l = addDays(mon, i), d = my[l], fut = l > t;
      if (!fut) sofar.push(l);
      const on = !fut && Board.showed(d);
      return { label: "MTWTFSS"[i], future: fut, today: l === t, studied: on,
        lvl: !on ? 0 : d.studyTimeMs != null ? Math.max(1, lv(d.studyTimeMs / 60000)) : 3 };
    });
    const span = oneDay ? [t] : sofar;
    const a = Board.weekAgg(my, span) || {};
    const withMe = crew.filter((f) => span.some((l) => Board.showed((f.week?.days || {})[l]))).length;
    const hidden = "kept home in Privacy";
    const dd = parseIso(t);
    Cards.open({ kind: oneDay ? "today" : "week", title: oneDay ? "Share today" : "Share my week", file: oneDay ? `due-crew-${t}` : `due-crew-week-${mon}`, sizes: ["story", "link"],
      data: { one: !!oneDay, range: oneDay ? `${DAYS[dd.getUTCDay()]} ${Cards.short(t)}` : `${Cards.short(mon)} – ${Cards.short(addDays(mon, 6))}`, days,
        studied: oneDay ? (days.find((x) => x.today)?.studied ? 1 : 0) : days.filter((x) => x.studied).length, elapsed: sofar.length,
        time: a.time, reviews: a.reviews, newCards: a.new, streak: a.streak, crew: withMe, sev: true },  // 3.8.1: Pip hops across it
      switches: [
        { k: "time", label: "Time studied", off: a.time == null ? hidden : "" },
        { k: "reviews", label: "Reviews and new cards", off: a.reviews == null ? hidden : "" },
        { k: "streak", label: "Streak", off: a.streak == null ? hidden : !a.streak ? "none yet" : "" },
        { k: "crew", label: "How many crew studied too", off: withMe ? "" : oneDay ? "none yet today" : "none yet this week" }] });
  }
  const studied = Object.entries(my).filter(([d, v]) => d >= mon && (v.studied || v.reviews)).length;
  const minutes = Object.entries(my).filter(([d]) => d >= mon).reduce((n, [, v]) => n + (v.studyTimeMs || 0), 0) / 60000;
  // 3.4 review, H1 / 3.5, H: my code to give, and any code I was sent, in the rail
  const friends = h("section", { class: "panel" }, h("h4", {}, "Friends"),
    h("div", { class: "row" }, h("span", { class: "small" }, "Your code ", h("b", { class: "mono" }, b.me.code ? spaced(b.me.code) : "—")),
      b.me.code ? h("button", { class: "linkish", onclick: (e) => copyInvite(b.me.code, e.target) }, "Copy invite") : null),
    codeBox());
  // 3.8.1 (the audit, #7): each part says what it is, so a phone can put people first
  // (app.css: the board, what friends said, the way to invite, then mine, my year last)
  const m = (key, el) => { if (el) el.dataset.m = key; return el; };
  page(todayStrip(followed, my[t]), h("div", { class: "wb" },
    h("div", { class: "stack" },
      m("board", h("section", { class: "brd dc-panel" },
        h("div", { class: "top2" }, pills),
        panel,
        h("div", { class: "foot" }, footLeft,
          h("span", {}, updated, " ", h("button", { class: "linkish ico", title: "Refresh", "aria-label": "Refresh", onclick: () => route() }, "↻"))))),
      m("year", yearPanel(logR.days || {}, logR.cheers || {}, "Your year"))),
    h("aside", { class: "rail" },
      m("nudge", yearNudge(logR.days || {}, t, logR.cheers || {})),
      m("week", h("section", { class: "panel" }, h("h4", {}, "This week", h("button", { class: "linkish", onclick: () => weekCard() }, "Share ›")),
        h("div", { class: "row" }, squares(my, mon), h("span", { class: "muted small" }, `${studied} day${studied === 1 ? "" : "s"} · ${hm(minutes)}`)))),
      m("due", duePanel(followed, sett?.settings || {}, t)),
      m("feed", sinceYouWereHere(b, crew, t)),
      m("plans", plansPanel()),
      m("friends", friends))));
  // K7: Anki's "as a picture…" lands here with ?card=, the sheet open; the address goes back to /home
  const want = new URLSearchParams(location.search).get("card");
  if (want === "today" || want === "week" || want === "year" || want === "alltime") {
    history.replaceState(history.state, "", "/home");
    here = "/home";
    if (want === "year" || want === "alltime") openYearCard(logR.days || {}, want === "alltime" ? "all" : t.slice(0, 4), logR.cheers || {});
    else weekCard(want === "today");
  }
}

/** A tick's key per author's line, from what it says (3.7.2): due.line_keys
 *  in the add-on, FNV-1a over code points. Change one, change both. */
function dueLineHash(text) {
  let h = 0x811c9dc5;
  for (const ch of text) h = Math.imul(h ^ ch.codePointAt(0), 0x01000193) >>> 0;
  return h.toString(16).padStart(8, "0");
}
function dueLineKeys(pid, uid, todo) {
  const count = {};
  return todo.map((td) => {
    const hh = dueLineHash(`${td?.k || ""}\n${td?.t || ""}`);
    count[hh] = (count[hh] || 0) + 1;
    return `${pid}:${uid}:${hh}` + (count[hh] > 1 ? `.${count[hh]}` : "");
  });
}

/** 3.8.0: a repeating to-do's weekdays (Monday "0"), as due.py keeps them, or "". */
function dueRepeats(x) { return typeof x?.r === "string" && /^[0-6]{1,7}$/.test(x.r) ? x.r : ""; }
/** due.on_day: a repeat falls on `d` (one of its weekdays, from its start). */
function dueOnDay(x, d) { const r = dueRepeats(x); return !!r && r.includes(String((parseIso(d).getUTCDay() + 6) % 7)) && (!x.d || d >= x.d); }
/** due.every_on (3.8.0): a plan's weekly line falls on `d`: one of its
 *  weekdays, between the plan's first date and its last, as I run it. */
function dueEveryOn(span, ln, d) { const r = dueRepeats(ln); return !!r && span.first <= d && d <= span.last && r.includes(String((parseIso(d).getUTCDay() + 6) % 7)); }
/** plan_every's span: my first date of the plan to my last, its last event or its end, if later. */
function dueEverySpan(p) {
  const shift = p.following?.shift || 0, skipped = new Set(p.following?.skipped || []), moved = p.following?.moved || {};
  const days = Sched.units(p.doc).filter((u) => !skipped.has(u.id)).map((u) => { const by = shift + (moved[u.id] || 0); return by ? addDays(u.opens, by) : u.opens; });
  if (!days.length) return null;
  const ends = [...days, ...(p.doc.events || []).map((e) => e.day).filter(Boolean), ...(p.doc.end ? [shift ? addDays(p.doc.end, shift) : p.doc.end] : [])];
  return { first: days.reduce((a, x) => (x < a ? x : a)), last: ends.reduce((a, x) => (x > a ? x : a)) };
}
/** due.repeat_label: "every day", "weekdays", "every Mon, Thu". */
function dueRepeatLabel(r) { return r === "0123456" ? "every day" : r === "01234" ? "weekdays" : "every " + [...r].map((k) => ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][Number(k)]).join(", "); }

/** Due, as the site can show it: today's dates from the
 *  plans I follow (my own numbers when I share them), their authors' lines,
 *  and my own to-dos from my settings. Ticking and adding happen in Anki,
 *  which counts the cards; this is the look from a phone. */
function duePanel(followed, set, t) {
  if (set.due_show === false) return null;
  const tm = addDays(t, 1);
  const items = Array.isArray(set.due_items) ? set.due_items.filter((x) => x && typeof x.t === "string") : [];
  const ticks = set.due_ticks && typeof set.due_ticks === "object" ? set.due_ticks : {};
  const rows = [];
  const tomorrow = [];
  for (const p of followed.filter((x) => !x.following?.paused)) {
    const prog = p.following?.progress || {};
    const shift = p.following?.shift || 0;
    const skipped = new Set(p.following?.skipped || []);
    const moved = p.following?.moved || {};  // 3.7.6: one date later again
    for (const u of Sched.units(p.doc)) {
      if (skipped.has(u.id)) continue;
      const by = shift + (moved[u.id] || 0);
      const day = by ? addDays(u.opens, by) : u.opens;
      if (day === tm) tomorrow.push(u.name);
      if (day !== t) continue;
      const pr = prog[u.id];
      const keys = dueLineKeys(p.id, u.id, u.todo || []);
      const lines = (u.todo || []).map((x, i) => h("span", { class: "small duel" },
        h("i", { class: `dbx${ticks[keys[i]] || ticks[`${p.id}:${u.id}:${i}`] ? " on" : ""}`, "aria-hidden": "true" }),
        h("b", {}, { watch: "▶ Watch", read: "Read", do: "Do" }[x.k] || "Do"), " · ",
        x.url && /^https:\/\//.test(x.url) ? h("a", { href: x.url, target: "_blank", rel: "noopener" }, x.t) : x.t));
      const done = pr && pr[2] && pr[1] >= pr[2];
      rows.push(h("div", { class: "duer" }, h("i", { class: `dbx auto${done ? " on" : ""}`, "aria-hidden": "true" }),
        h("span", {}, h("b", {}, u.name), h("small", { class: "muted" }, p.name), lines),
        h("small", { class: "muted" }, pr && pr[2] ? `${pr[1].toLocaleString()} / ${pr[2].toLocaleString()}` : "")));
    }
    // 3.8.0: the plan's weekly lines, ticked in Anki for the day (due.every_keys)
    const every = (p.doc.every || []).filter((x) => x && typeof x.t === "string");
    const span = every.length ? dueEverySpan(p) : null;
    if (span) {
      const keys = dueLineKeys(p.id, "every", every);
      every.forEach((ln, i) => {
        if (dueEveryOn(span, ln, tm)) tomorrow.push(ln.t);
        if (!dueEveryOn(span, ln, t)) return;
        rows.push(h("div", { class: "duer" }, h("i", { class: `dbx${ticks[keys[i]] === t ? " on" : ""}`, "aria-hidden": "true" }),
          h("span", {}, h("span", {}, h("b", {}, { watch: "▶ Watch", read: "Read", do: "Do" }[ln.k] || "Do"), " · ",
            ln.url && /^https:\/\//.test(ln.url) ? h("a", { href: ln.url, target: "_blank", rel: "noopener" }, ln.t) : ln.t),
            h("small", { class: "muted" }, `${p.name} · ${dueRepeatLabel(dueRepeats(ln))}`)),
          h("small", {}, "")));
      });
    }
  }
  for (const x of items.filter((x) => (dueRepeats(x) ? dueOnDay(x, t) : x.d === t))) {
    const done = dueRepeats(x) ? x.done === t : !!x.done;  // a repeat is done for the day it was ticked
    rows.push(h("div", { class: "duer" }, h("i", { class: `dbx${done ? " on" : ""}`, "aria-hidden": "true" }),
      h("span", { class: done ? "muted" : "" }, x.t), h("small", {}, "")));
  }
  for (const x of items.filter((x) => (dueRepeats(x) ? dueOnDay(x, tm) : x.d === tm && !x.done))) tomorrow.push(x.t);
  const behind = items.filter((x) => !dueRepeats(x) && x.d && x.d < t && !x.done).length;
  if (!rows.length && !behind && !tomorrow.length) return null;
  return h("section", { class: "panel due", title: "Ticked in Anki, as you study" }, h("h4", {}, "Due today"),
    behind ? h("small", { class: "warn" }, `${behind} of yours from earlier days`) : null,
    rows.length ? rows : h("small", { class: "muted" }, "Nothing due today."),
    tomorrow.length ? h("small", { class: "muted" }, h("b", {}, "Tomorrow: "), tomorrow.slice(0, 3).join(", "), tomorrow.length > 3 ? ` and ${tomorrow.length - 3} more` : "") : null);
}

/** K6: 1 December – 7 January, the year's card opens the rail, once a
 *  season per browser ("Not now" hides it). In January it's last year's. */
function yearNudge(days, t, cheers = {}) {
  const [y, m, d] = t.split("-").map(Number);
  const yr = m === 12 ? y : m === 1 && d <= 7 ? y - 1 : 0;
  if (!yr || !Object.keys(days).some((k) => k.startsWith(`${yr}-`))) return null;
  const key = `dc-year-nudge-${yr}`;
  try { if (localStorage.getItem(key)) return null; } catch { /* no storage: show it */ }
  const data = yearData(days, String(yr));
  if (!data.studied) return null;
  const box = h("section", { class: "panel ynudge" },
    h("h4", {}, `Your ${yr} in Anki`, h("button", { class: "linkish muted", onclick: () => { try { localStorage.setItem(key, "1"); } catch { /* fine */ } box.remove(); } }, "✕ Not now")),
    h("div", { class: "ymini", "aria-hidden": "true" }, data.cells.map((c) => h("i", { class: c.out ? "out" : c.pre || c.fut ? "" : `l${c.lvl}` }))),
    h("span", { class: "small" }, h("b", {}, `${data.studied.toLocaleString()} day${data.studied === 1 ? "" : "s"}`),
      h("span", { class: "muted" }, ` · ${Math.round(data.minutes / 60).toLocaleString()} hours${data.streak ? ` · longest streak ${data.streak}` : ""}`)),
    h("div", {}, h("button", { onclick: () => openYearCard(days, String(yr), cheers) }, "Make the card")));
  return box;
}

/** 3.5, H: what today holds, from the plans I follow and my week so far. */
function todayStrip(followed, mine) {
  const t = today(), y = addDays(t, -1);
  let fresh = 0, behind = 0;
  const opening = [];
  let next = null;
  for (const p of followed.filter((x) => !x.following?.paused)) {
    const prog = p.following?.progress || {};
    const sched = p.following?.sched || null;
    const total = (u) => prog[u.id]?.[2] || u.n || 0;
    const q = (u, d) => Sched.quota(p.doc, u, sched, total(u), d);
    const us = Sched.units(p.doc).filter((u) => !(p.following?.skipped || []).includes(u.id));
    for (const u of us) {
      const n = q(u, t) - q(u, y);
      if (n > 0) { fresh += n; opening.push([p, u]); }
    }
    if (Object.keys(prog).length) {
      const seen = Object.values(prog).reduce((n, x) => n + x[1], 0);
      behind += Math.max(0, us.reduce((n, u) => n + q(u, y), 0) - seen);
    }
    for (const ev of p.doc.events || []) if (ev.day >= t && (!next || ev.day < next.ev.day)) next = { ev, p };
  }
  const card = (cls, label, big, ...rest) => h("div", { class: `ts ${cls}` }, h("small", {}, label), h("b", {}, big), ...rest);
  const cards = [];
  if (followed.length) {
    cards.push(fresh ? card("on", "Opens today", `${fresh.toLocaleString()} new`,
      h("span", {}, link(`/plans/${opening[0][0].id}`, opening[0][0].name), ` · ${opening.slice(0, 3).map(([, u]) => u.name).join(", ")}${opening.length > 3 ? "…" : ""}`),
      null)
      : card("", "Opens today", "Nothing new", h("small", { class: "muted" }, "A day for reviews")));
  }
  if (behind) cards.push(card("", "From earlier sets", behind.toLocaleString(), h("span", {}, "new cards waiting"), h("small", { class: "muted" }, "Catch up in Anki")));
  if (next) {
    const preps = followed.some((p) => Sched.units(p.doc).some((u) => u.for === next.ev.id && opening.some(([, o]) => o.id === u.id)));
    cards.push(card("", "Next", next.ev.name, h("span", {}, `${next.ev.day === t ? "Today" : pretty(next.ev.day)}${preps ? " · today preps for it" : ""}`),
      h("small", { class: "muted" }, next.p.name)));
  }
  const m = mine || {};
  cards.push(card("", "So far today", (m.reviews || 0).toLocaleString(),
    h("span", {}, `reviews · ${Math.round((m.studyTimeMs || 0) / 60000)}m · ${(m.newCards || 0).toLocaleString()} new`),
    h("small", { class: "muted" }, "As of your last sync")));
  return h("div", { class: "tstrip" }, cards);
}

/** 3.5, H: since I was last here (this browser): who added me back, notes on
 *  my plans' days, their authors' changes. Cheers waiting and a crewmate's
 *  exam in the next two weeks show whenever they're true. */
function sinceYouWereHere(b, crew, t) {
  let prev = null;
  try {
    prev = sessionStorage.getItem("dc-since");
    if (!prev) { prev = localStorage.getItem("dc-seen") || ""; sessionStorage.setItem("dc-since", prev); localStorage.setItem("dc-seen", new Date().toISOString()); }
  } catch { prev = ""; }
  const items = (b.feed || []);
  const fresh = prev ? items.filter((x) => x.at > prev) : items;
  const older = items.filter((x) => !fresh.includes(x));
  const when = (iso) => { const d = new Date(iso); return `${DAYS[d.getDay()]} ${d.getHours() % 12 || 12}:${String(d.getMinutes()).padStart(2, "0")} ${d.getHours() < 12 ? "am" : "pm"}`; };
  const who = (x) => { const pip = pipFor(x.uid, x.name, crew); return pip ? [pip, x.name] : `${x.emoji ? `${x.emoji} ` : ""}${x.name}`; };
  const row = (icon, main, sub) => h("div", { class: "fi" }, h("span", { class: "ic" }, icon), h("div", {}, h("span", {}, main), sub ? h("small", { class: "muted" }, sub) : null));
  const item = (x) => x.kind === "back" ? row("🤝", [h("b", {}, who(x)), " added you back"], "Now in your crew")
    : x.kind === "note" ? row("✎", [h("b", {}, x.name), ` on ${pretty(x.day)}, `, link(`/plans/${x.plan}`, x.planName), `: ${x.text}`], "A note on a day")
    : x.kind === "post" ? row("✉", [h("b", {}, x.name), " on ", link(`/plans/${x.plan}`, x.planName), `: ${x.text}`], "Posted to followers")
    : row("↻", [h("b", {}, x.name), " changed ", link(`/plans/${x.plan}`, x.planName), `: ${x.summary}`], "Your Anki has it at its next refresh");
  // 3.9.1: a drawing or a sign waits with it, for Anki to show (its Pip holds it up)
  const drew = (c) => ({ draw: " with a drawing", sign: " with a sign" })[c.doodle?.k] || "";
  const cheers = b.cheers.length ? row(b.cheers[0].emoji, [h("b", {}, b.cheers[0].name), " cheered", drew(b.cheers[0]), b.cheers[0].note ? `: ${b.cheers[0].note}` : ""],
    `${b.cheers.length === 1 ? "It waits" : `${b.cheers.length} cheers wait`} for your Anki screen`) : null;
  const exams = crew.map((f) => [f, f.week?.examDate]).filter(([, d]) => d && d >= t && d <= addDays(t, 14)).sort((a, c) => a[1].localeCompare(c[1]))
    .map(([f, d]) => {
      const box = h("div");
      const sentLine = () => h("small", { class: "muted" }, "Good luck sent ✓");
      const send = luckSent(f.uid, d) ? sentLine() : h("button", { class: "linkish", onclick: () => box.replaceChildren(luckForm(f, () => box.replaceChildren(),
        () => { markLuck(f.uid, d); send.replaceWith(sentLine()); })) }, "Send good luck");
      return h("div", { class: "fi" }, h("span", { class: "ic" }, pipFor(f.uid, f.name, crew) || face(f.emoji, f.name)),
        h("div", {}, h("span", {}, h("b", {}, f.name), `'s exam is ${d === t ? "today" : pretty(d)}`), send, box));
    });
  const earlier = h("div", { class: "stack", hidden: true }, older.map(item));
  const body = [cheers, ...fresh.map(item), ...exams].filter(Boolean);
  return h("section", { class: "panel feed" }, h("h4", {}, "Since you were here", prev ? h("span", { class: "muted" }, when(prev)) : null),
    body.length ? body : h("p", { class: "muted small" }, "Nothing new."),
    older.length ? [h("button", { class: "linkish", onclick: (e) => { earlier.hidden = !earlier.hidden; e.target.textContent = earlier.hidden ? "Earlier, the last two weeks" : "Hide earlier"; } }, "Earlier, the last two weeks"), earlier] : null);
}

/** A good-luck line for a crewmate's exam morning (the add-on's Good-luck card). */
/** A good-luck line sent from this browser, per crewmate and exam date, so
 *  the rail says so instead of asking again (a new exam date asks again). */
const luckKey = (uid, day) => `dc-luck:${uid}:${day}`;
function luckSent(uid, day) { try { return !!localStorage.getItem(luckKey(uid, day)); } catch { return false; } }
function markLuck(uid, day) { try { localStorage.setItem(luckKey(uid, day), "1"); } catch { /* no storage: it asks again */ } }

function luckForm(f, done, sent) {
  const line = h("input", { maxlength: 80, placeholder: `A line for ${f.name.split(" ")[0]}’s exam morning`, "aria-label": "Your line" });
  const status = h("span", { class: "status", role: "status" });
  const send = h("button", { class: "ghost", onclick: async () => {
    if (!line.value.trim()) return;
    send.disabled = true;
    try { await api("POST", `/cheers/${f.uid}`, { emoji: "🍀", note: line.value.trim(), luck: true }); status.textContent = "Sent. They see it when they open Anki that morning."; line.remove(); send.remove(); cancel.remove(); if (sent) sent(); }
    catch { send.disabled = false; status.className = "status bad"; status.textContent = "That didn’t send. Try again."; }
  } }, "Send");
  const cancel = h("button", { class: "linkish", onclick: done }, "Cancel");
  return h("div", { class: "copyform" }, line, send, cancel, status);
}

/** A year of my log, a square a day (Monday at the top), darker with more
 *  minutes; days before my log began are dashed. */
/** K2: my year in Anki, from my log: the calendar year, Monday-first
 *  columns, days before the log dashed. */
function yearData(days, y) {
  const t = today(), jan1 = `${y}-01-01`, dec31 = `${y}-12-31`;
  const logged = Object.keys(days).sort();
  const lv = heatLevel(days);
  const did = (d) => !!days[d] && !!(days[d][0] || days[d][1]);
  const cells = [];
  for (let d = Sched.monday(jan1); d <= addDays(Sched.monday(dec31), 6); d = addDays(d, 1)) {
    cells.push(d < jan1 || d > dec31 ? { out: true } : d < (logged[0] || t) ? { pre: true } : d > t ? { fut: true } : { lvl: did(d) ? Math.max(1, lv(days[d][0])) : 0 });
  }
  const mine = Object.keys(days).filter((d) => d >= jan1 && d <= dec31 && d <= t).sort();
  let streak = 0, run = 0, prev = null, best = null;
  for (const d of mine) {
    if (!did(d)) { run = 0; prev = d; continue; }
    run = prev && addDays(prev, 1) === d && run ? run + 1 : 1; prev = d;
    streak = Math.max(streak, run);
    if (!best || days[d][1] > best.n) best = { n: days[d][1], day: Cards.short(d) };
  }
  const yr = mine.map((d) => days[d]);
  return { year: y, studied: mine.filter(did).length, since: logged[0] > jan1 ? Cards.short(logged[0]) : "",
    cols: cells.length / 7, cells, minutes: yr.reduce((a, r) => a + r[0], 0), reviews: yr.reduce((a, r) => a + r[1], 0), streak, best: best && best.n ? best : null };
}
/** 3.7.1: my Anki, all time, from my log: a bar a year (days studied), the
 *  total, the longest streak and the best year. */
function allTimeData(days, cheers) {
  const did = (d) => !!days[d] && !!(days[d][0] || days[d][1]);
  const mine = Object.keys(days).filter(did).sort();
  if (!mine.length) return null;
  const y0 = Number(mine[0].slice(0, 4)), y1 = Number(today().slice(0, 4));
  const years = [];
  for (let y = y0; y <= y1; y++) years.push({ year: y, days: mine.filter((d) => d.startsWith(`${y}-`)).length });
  let streak = 0, run = 0, prev = null, streakYear = null;
  for (const d of mine) {
    run = prev && addDays(prev, 1) === d ? run + 1 : 1; prev = d;
    if (run > streak) { streak = run; streakYear = Number(d.slice(0, 4)); }
  }
  const best = years.reduce((b, r) => (r.days > (b?.days ?? -1) ? r : b), null);
  const [fy, fm] = mine[0].split("-").map(Number);
  return { since: `${Cards.MONTHS[fm - 1]} ${fy}`, years, days: mine.length,
    reviews: mine.reduce((a, d) => a + days[d][1], 0), minutes: mine.reduce((a, d) => a + days[d][0], 0),
    streak, streakYear, bestYear: years.length > 1 ? best : null,
    cheers: Object.values(cheers || {}).reduce((a, x) => a + (Number(x) || 0), 0) };
}
/** The year card for `y` (or "all", the all-time one), with a row of the
 *  years I studied in to switch between them. `cheers`: {year: received}. */
function openYearCard(days, y, cheers = {}) {
  const years = [...new Set(Object.keys(days).filter((d) => days[d] && (days[d][0] || days[d][1])).map((d) => d.slice(0, 4)))].sort().reverse();
  const cur = String(today().slice(0, 4));
  if (!years.includes(cur)) years.unshift(cur);
  const one = (k) => (k === "all"
    ? { kind: "alltime", title: "Share my Anki, all time", file: "due-crew-all-time", sizes: ["story", "link"], data: allTimeData(days, cheers) }
    : { kind: "year", title: "Share my year", file: `due-crew-${k}`, sizes: ["story"], data: { ...yearData(days, k), cheers: Number(cheers[k]) || 0 } });
  const first = one(String(y));
  if (!first.data) return;
  const has = (k) => k === "all" ? allTimeData(days, cheers)?.days : yearData(days, k).reviews;
  Cards.open({ ...first, picker: { value: String(y), options: [...years.filter((k) => k === cur || has(k)).map((k) => [k, k]), ["all", "All time"]], choose: one },
    switches: [{ k: "time", label: "Hours studied" }, { k: "reviews", label: "Reviews" }, { k: "streak", label: "Longest streak" },
      { k: "best", label: "Biggest day / best year" }, { k: "cheers", label: "Cheers from my crew", off: Object.keys(cheers || {}).length ? "" : "none yet" }] });
}

/** A day's shade by minutes (0–4), against my own log's quarters. */
function heatLevel(days) {
  const mins = Object.values(days).map((r) => r[0]).filter((m) => m > 0).sort((a, c) => a - c);
  const cut = [0.25, 0.5, 0.75].map((q) => mins[Math.floor(q * (mins.length - 1))] || 0);
  return (m) => (!m ? 0 : m <= cut[0] ? 1 : m <= cut[1] ? 2 : m <= cut[2] ? 3 : 4);
}

function yearHeat(days, y = null) {
  const t = today();
  const lastMon = Sched.monday(t);
  // 3.7.1: a calendar year when one's picked, else the last 53 weeks
  const first = y ? Sched.monday(`${y}-01-01`) : addDays(lastMon, -52 * 7);
  const inYear = (d) => !y || d.startsWith(`${y}-`);
  const logged = Object.keys(days).sort();
  const start = logged[0] || t;
  const level = heatLevel(days);
  const cells = [];
  const months = [];
  let lastLabel = -9;
  for (let w = 0; w < 53; w++) {
    const wd = addDays(first, w * 7);
    const d0 = parseIso(wd);
    if ((w === 0 || parseIso(addDays(wd, -7)).getUTCMonth() !== d0.getUTCMonth()) && (w === 0 || w - lastLabel >= 3) && w <= 50) {
      months.push(h("span", { style: `grid-column:${w + 1}` }, MONTHS[d0.getUTCMonth()]));
      lastLabel = w;
    }
    for (let k = 0; k < 7; k++) {
      const d = addDays(wd, k);
      if (d > t || !inYear(d)) { cells.push(h("i", { class: "fut" })); continue; }
      const r = days[d];
      cells.push(h("i", { class: d < start ? "pre" : `l${level(r?.[0] || 0)}${d === t ? " now" : ""}`, "data-d": d, tabindex: "-1" }));
    }
  }
  const wrap = h("div", { class: "heatwrap" }, h("div", { class: "heat" },
    h("div", { class: "hm" }, months), h("div", { class: "hd" }, h("span", {}, "Mon"), h("span", {}, "Wed"), h("span", {}, "Fri")),
    h("div", { class: "hg" }, cells)),
    h("div", { class: "hk" }, "Less ", [1, 2, 3, 4].map((l) => h("i", { class: `l${l}` })), " More", h("i", { class: "pre", style: "margin-left:12px" }), " before your log"));
  if (!y || y === t.slice(0, 4)) setTimeout(() => { wrap.scrollLeft = wrap.scrollWidth; }, 0);  // narrow: today's end shows first
  // 3.8.0 (Board in Motion, 28): the squares fill in, a quick wave to today, the first time each year shows
  const seen = (yearHeat.waved ||= new Set());
  if (!seen.has(y || "now")) { seen.add(y || "now"); requestAnimationFrame(() => window.dcMotion?.wave(wrap.querySelector(".hg"))); }
  // a day's numbers under the squares: on hover with a mouse, on a tap with a finger
  const read = h("div", { class: "hread", "aria-live": "polite" });
  const say = (d) => {
    const r = days[d];
    const bits = !r ? [d < start ? "before your log" : "no study"]
      : [hm(r[0]), `${r[1].toLocaleString()} reviews`, r[2] ? `${r[2].toLocaleString()} new` : "", r[3] != null ? `${r[3]}% right` : ""].filter(Boolean);
    read.replaceChildren(h("b", {}, d === t ? "Today" : pretty(d)), ` · ${bits.join(" · ")}`);
  };
  let picked = null;
  const grid = wrap.querySelector(".hg");
  const pick = (el, keep) => {
    if (!el || !el.dataset.d) return;
    if (keep) { if (picked) picked.classList.remove("sel"); picked = el; el.classList.add("sel"); }
    say(el.dataset.d);
  };
  grid.addEventListener("mouseover", (e) => pick(e.target, false));
  grid.addEventListener("mouseleave", () => { if (picked) say(picked.dataset.d); else say(t); });
  grid.addEventListener("click", (e) => pick(e.target, true));
  say(y && y !== t.slice(0, 4) ? `${y}-12-31` > t ? t : (Object.keys(days).filter((d) => d.startsWith(`${y}-`)).sort().pop() || `${y}-12-31`) : t);
  return h("div", { class: "heatbox" }, wrap, read);
}

/** 3.7.1: the year's squares with ‹ › through the years in my log, and
 *  Share › for the year on screen (All time is on the card's own row). */
function yearPanel(days, cheers, title, after) {
  const t = today();
  const cur = t.slice(0, 4);
  const years = [...new Set(Object.keys(days).map((d) => d.slice(0, 4)))].filter((x) => x <= cur).sort();
  if (!years.includes(cur)) years.push(cur);
  let i = years.length - 1;
  const box = h("div");
  const head = h("h4", {});
  const draw = () => {
    const y = years[i];
    const step = (d, lab, ok) => h("button", { class: "linkish", "aria-label": lab, disabled: ok ? null : true, onclick: () => { i += d; draw(); } }, d < 0 ? "‹" : "›");
    head.replaceChildren(h("span", {}, title, years.length > 1 ? h("span", { class: "yrstep" }, step(-1, "An earlier year", i > 0), h("b", {}, y === cur ? "this year" : y), step(1, "A later year", i < years.length - 1)) : null),
      h("button", { class: "linkish", onclick: () => openYearCard(days, y, cheers) }, "Share ›"));
    box.replaceChildren(yearHeat(days, y === cur ? null : y));
  };
  draw();
  return h("section", { class: "panel" }, head, box, after || null);
}

/** 3.7.1, I1: what my log says over time, a number and a line each. */
function logInsights(days) {
  const did = Object.entries(days).filter(([, r]) => r[1] > 0).sort(([a], [c]) => a.localeCompare(c));
  if (did.length < 14) return null;
  const byMonth = new Map();
  for (const [d, r] of did) { const k = d.slice(0, 7); const m = byMonth.get(k) || [0, 0, 0, 0]; m[0] += r[0]; m[1] += r[1]; if (r[3] !== null) { m[2] += r[3] * r[1]; m[3] += r[1]; } byMonth.set(k, m); }
  const months = [...byMonth.entries()].slice(-24);
  const secs = months.filter(([, m]) => m[1]).map(([k, m]) => [k, (m[0] * 60) / m[1]]);
  const rets = months.filter(([, m]) => m[3]).map(([k, m]) => [k, m[2] / m[3]]);
  const wk = [0, 0, 0, 0, 0, 0, 0], wn = [0, 0, 0, 0, 0, 0, 0];
  for (const [d, r] of did.slice(-180)) { const w = (parseIso(d).getUTCDay() + 6) % 7; wk[w] += r[0]; wn[w] += 1; }
  const wavg = wk.map((m, j) => (wn[j] ? m / wn[j] : 0));
  const weeks = []; const mon = Sched.monday(today());
  for (let j = 25; j >= 0; j--) { const a = addDays(mon, -7 * j), b = addDays(a, 6); weeks.push([a, did.filter(([d]) => d >= a && d <= b).reduce((n, [, r]) => n + r[2], 0)]); }
  const monthLabel = (k) => `${MONTHS[Number(k.slice(5)) - 1]} ${k.slice(0, 4)}`;
  const svg = (inner, hgt = 70) => { const el = document.createElementNS("http://www.w3.org/2000/svg", "svg"); el.setAttribute("viewBox", `0 0 260 ${hgt}`); el.setAttribute("class", "ichart"); el.innerHTML = inner; return el; };
  const esc = (x) => String(x).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const lineChart = (pts, fmt) => {
    if (pts.length < 2) return null;
    const vs = pts.map(([, v]) => v), lo = Math.min(...vs), hi = Math.max(...vs), span = hi - lo || 1;
    const X = (j) => 4 + (j * 252) / (pts.length - 1), Y = (v) => 6 + (1 - (v - lo) / span) * 50;
    const d = pts.map(([, v], j) => `${j ? "L" : "M"}${X(j).toFixed(1)} ${Y(v).toFixed(1)}`).join(" ");
    return svg(`<line class="g" x1="0" x2="260" y1="60" y2="60"/><path class="l" d="${d}"/><circle cx="${X(pts.length - 1)}" cy="${Y(vs[vs.length - 1])}" r="3.5"/>`
      + pts.map(([k, v], j) => `<rect class="hit" x="${(X(j) - 6).toFixed(1)}" y="0" width="12" height="70"><title>${esc(monthLabel(k))}: ${esc(fmt(v))}</title></rect>`).join(""));
  };
  const barChart = (vals, labels, fmt) => {
    const mx = Math.max(1, ...vals), n = vals.length, bw = (260 - 2 * (n - 1)) / n;
    return svg(`<line class="g" x1="0" x2="260" y1="58" y2="58"/>` + vals.map((v, j) => {
      const bh = v ? Math.max(2, (v / mx) * 50) : 0, x = j * (bw + 2);
      return `<g><rect class="b" x="${x.toFixed(1)}" y="${(58 - bh).toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="2"/><rect class="hit" x="${x.toFixed(1)}" y="0" width="${bw.toFixed(1)}" height="70"><title>${esc(fmt(v, j))}</title></rect></g>`
        + (labels ? `<text x="${(x + bw / 2).toFixed(1)}" y="70" text-anchor="middle">${labels[j]}</text>` : "");
    }).join(""));
  };
  const card = (label, big, note, chart, foot) => h("div", { class: "icard" }, h("h5", {}, label), h("div", { class: "ibig" }, big, note ? h("small", {}, note) : null), chart, h("small", { class: "muted" }, foot));
  const first = (a) => a[0]?.[1], last = (a) => a[a.length - 1]?.[1];
  const yearAgo = (a) => a.length > 12 ? a[a.length - 13][1] : first(a);
  const s0 = yearAgo(secs), s1 = last(secs), r1 = last(rets), r0 = yearAgo(rets);
  const top = wavg.indexOf(Math.max(...wavg));
  const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const m30 = did.slice(-30), share = m30.reduce((n, [, r]) => n + r[1], 0) ? Math.round((100 * m30.reduce((n, [, r]) => n + r[2], 0)) / m30.reduce((n, [, r]) => n + r[1], 0)) : 0;
  return h("div", { class: "insights" },
    secs.length >= 2 ? card("Seconds a card", `${s1.toFixed(1)}s`, s0 && Math.abs(s0 - s1) >= 0.1 ? `${s1 < s0 ? "down" : "up"} from ${s0.toFixed(1)}` : "steady", lineChart(secs, (v) => `${v.toFixed(1)}s a card`), "By month") : null,
    rets.length >= 2 ? card("Retention", `${Math.round(r1)}%`, r0 && Math.abs(r1 - r0) >= 1 ? `${r1 > r0 ? "up" : "down"} from ${Math.round(r0)}%` : "steady", lineChart(rets, (v) => `${v.toFixed(1)}% right`), "On reviews, by month") : null,
    card("Your week", DOW[top], "your biggest day", barChart(wavg.map((v) => Math.round(v)), ["M", "T", "W", "T", "F", "S", "S"], (v, j) => `${DOW[j]}: ${hm(v)} on average`), "Minutes on days you studied"),
    card("New cards", `${share}%`, "of reviews, last 30 days", barChart(weeks.map(([, v]) => v), null, (v, j) => `Week of ${pretty(weeks[j][0])}: ${v.toLocaleString()} new`), "A week, last 26 weeks"));
}

/** A plan I follow: cards seen against my schedule, from what my Anki last shared. */
function onTrack(p, compact) {
  const prog = p.following?.progress || {};
  const sched = p.following?.sched || null;
  const seen = Object.values(prog).reduce((n, t) => n + t[1], 0);
  const total = Object.values(prog).reduce((n, t) => n + t[2], 0);
  const want = Sched.units(p.doc).reduce((n, u) => n + Sched.quota(p.doc, u, sched, prog[u.id]?.[2] || 0, today()), 0);
  const gap = want - seen;
  const words = !total ? "Your progress shows once Anki syncs." :
    gap > 0 ? `${gap.toLocaleString()} behind` : "on track";
  if (compact) {
    return h("div", { class: "prow" }, link(`/plans/${p.id}`, p.name), h("span", { class: "bar" }, h("i", { style: `width:${total ? Math.round((100 * seen) / total) : 0}%` })),
      h("small", { class: gap > 0 ? "warn" : "muted" }, total ? words : ""));
  }
  return h("p", { class: gap > 0 ? "warn" : "muted" }, total ? `${seen.toLocaleString()} of ${total.toLocaleString()} seen · ${words}` : words);
}

/** Plan load (trial, admin only): each of my dates on my own day, its new
 *  cards split three ways from the progress my Anki sends ([opened, seen,
 *  total]): seen, open but not seen (already in Anki's new cards, whoever
 *  unsuspended them), and still suspended (what the plan opens on its
 *  morning). A suspended card I've seen counts as seen, so open is opened
 *  less seen, at least 0. The split by video is Anki's: the site never sees
 *  cards. */
function myDates(p) {
  const prog = p.following?.progress || {};
  const shift = p.following?.shift || 0;
  const skipped = new Set(p.following?.skipped || []);
  const moved = p.following?.moved || {};
  const out = [];
  for (const u of Sched.units(p.doc)) {
    if (skipped.has(u.id)) continue;
    const by = shift + (moved[u.id] || 0);
    const pr = prog[u.id];
    const tot = pr ? pr[2] : 0, seen = pr ? Math.min(pr[1], tot) : 0;
    const open = pr ? Math.max(0, Math.min(pr[0] - seen, tot - seen)) : 0;
    out.push({ u, day: by ? addDays(u.opens, by) : u.opens, moved: !!moved[u.id], known: !!pr && tot > 0, seen, open, susp: Math.max(0, tot - seen - open) });
  }
  return out.sort((a, b) => a.day.localeCompare(b.day));
}
/** A date's topics by where they come from, as the plan's Print lists them:
 *  [[resource, [topic…]]…] ("" for no resource). Names only, from the plan. */
function loadTopics(u) {
  const groups = new Map();
  const put = (g, x) => { if (!groups.has(g)) groups.set(g, []); if (!groups.get(g).includes(x)) groups.get(g).push(x); };
  for (const t of u.tags || []) {
    const segs = String(t).split("::");
    const ri = segs.findIndex((x, i) => i > 0 && /^[#^]/.test(x));
    const last = Tags.word(segs[segs.length - 1]);
    put(ri >= 0 && ri < segs.length - 1 ? Tags.word(segs[ri]) : "", last);
  }
  for (const d of u.decks || []) put("", Tags.word(String(d).split("::").pop()));
  const picked = (u.cards || []).length + (u.notes || []).length;
  if ((u.search || []).length) put("", `${u.search.length} search${u.search.length === 1 ? "" : "es"}`);
  if (picked) put("", `${picked} picked card${picked === 1 ? "" : "s"}`);
  return [...groups.entries()];
}
const loadSum = (xs) => xs.reduce((a, x) => ({ seen: a.seen + x.seen, open: a.open + x.open, susp: a.susp + x.susp }), { seen: 0, open: 0, susp: 0 });
/** A date in one number, keeping to the plan: past, what's behind; today,
 *  what's to go; ahead, what will be new to me that day: the cards still
 *  locked. One I've studied, or that's unlocked in my Anki now, I'll have
 *  seen before then. */
function loadNum(x, t) {
  const n = (v) => v.toLocaleString(), left = x.open + x.susp;
  if (x.day > t) return `${n(x.susp)} new`;
  if (!left) return "✓";
  return x.day === t ? `${n(left)} to go` : `${n(left)} behind`;
}
/** What a date asks of me on its day (the number's count): ahead the
 *  cards still locked, else what isn't seen. */
const loadAsk = (x, t) => (x.day > t ? x.susp : x.open + x.susp);
/** A day's bar: a faint track at the day's size (to the week's scale),
 *  filled with what it asks. */
function askBar(tot, ask, of, late, title) {
  return h("span", { class: `abar${late && ask ? " late" : ""}`, title, style: `width:${Math.max(4, Math.round((100 * tot) / Math.max(1, of)))}%` },
    h("i", { style: `width:${tot ? Math.round((100 * ask) / tot) : 0}%` }));
}
/** Plan load (trial, admin only). */
function planLoad(p) {
  const t = today(), ds = myDates(p);
  if (!ds.some((x) => x.known)) return h("p", { class: "muted small" }, "Shows once your Anki syncs this plan.");
  let anchor = Sched.monday(t), picked = t;
  const box = h("div", { class: "pload" });
  const draw = () => {
    const td = ds.filter((x) => x.day === t && x.known), tdS = loadSum(td);
    const behind = loadSum(ds.filter((x) => x.day < t && x.known));
    const head = h("div", { class: "ltoday" }, h("span", { class: "h" }, "Today"),
      h("span", {}, td.length ? [h("b", {}, td.map((x) => x.u.name).join(", ")), ` · ${tdS.open + tdS.susp ? `${(tdS.open + tdS.susp).toLocaleString()} to go` : "✓"}`] : "Nothing new today",
        behind.open + behind.susp ? h("span", { class: "warn" }, ` · ${(behind.open + behind.susp).toLocaleString()} behind`) : null));
    const nav = h("div", { class: "row lnav" },
      h("button", { class: "quiet", "aria-label": "Week before", onclick: () => { anchor = addDays(anchor, -7); draw(); } }, "‹"),
      h("button", { class: anchor === Sched.monday(t) ? "ghost" : "quiet", onclick: () => { anchor = Sched.monday(t); picked = t; draw(); } }, "Today"),
      h("button", { class: "quiet", "aria-label": "Week after", onclick: () => { anchor = addDays(anchor, 7); draw(); } }, "›"),
      h("small", { class: "muted" }, `${pretty(anchor)} – ${pretty(addDays(anchor, 6))}`),
      h("small", { class: "muted lkey" }, h("span", {}, h("i", { class: "kn" }), "new to you"), h("span", {}, h("i", { class: "kc" }), "seen or in your Anki by then"), h("span", {}, "longest = busiest day")));
    const cells = [];
    const inView = ds.filter((x) => x.known && x.day >= anchor && x.day <= addDays(anchor, 6));
    const size = (xs) => xs.reduce((n, x) => n + x.seen + x.open + x.susp, 0);
    const of = Math.max(1, ...[0, 1, 2, 3, 4, 5, 6].map((i) => size(inView.filter((x) => x.day === addDays(anchor, i)))), ...ds.filter((x) => x.known && x.day === picked).map((x) => size([x])));
    for (let i = 0; i < 7; i++) {
      const d = addDays(anchor, i), on = ds.filter((x) => x.day === d), dd = parseIso(d);
      cells.push(h("button", { class: `lday${d === t ? " t" : ""}${d === picked ? " pk" : ""}`, onclick: () => { picked = d; draw(); } },
        h("b", {}, `${DAYS[dd.getUTCDay()]} ${dd.getUTCDate()}`),
        h("span", { class: "lbartop" }, on.some((x) => x.known) ? (() => {
          const k = on.filter((x) => x.known), tot = size(k), ask = k.reduce((n, x) => n + loadAsk(x, t), 0);
          return askBar(tot, ask, of, d < t, `${DAYS[dd.getUTCDay()]} ${dd.getUTCDate()} · ${tot.toLocaleString()} card${tot === 1 ? "" : "s"} · ${ask.toLocaleString()} ${d > t ? "new to you" : d === t ? "to go" : "behind"}`);
        })() : null),
        on.map((x) => h("span", { class: `lu${x.moved ? " mv" : ""}${x.day < t && x.open + x.susp ? " late" : ""}` },
          h("span", { class: "nm" }, x.u.name), h("small", {}, x.known ? loadNum(x, t) : "not counted yet")))));
    }
    const pk = ds.filter((x) => x.day === picked);
    const how = (x) => {
      const n = (v) => v.toLocaleString(), tot = x.seen + x.open + x.susp, before = x.seen + x.open;
      if (x.day <= t) return `${n(x.seen)} of ${n(tot)} seen`;
      return `${n(x.susp)} of ${n(tot)} new` + (before ? ` · ${n(before)} already seen or in your Anki` : "");
    };
    const det = h("div", { class: "ldet" }, h("b", {}, pretty(picked)),
      pk.length ? pk.map((x) => h("div", { class: "lrow" }, h("span", {}, h("b", {}, x.u.name), x.moved ? h("small", { class: "muted" }, " · moved") : null),
        x.known ? h("span", { class: "lfoot" }, askBar(size([x]), loadAsk(x, t), of, x.day < t)) : null,
        h("small", { class: "muted nums" }, x.known ? how(x) : "not counted yet"),
        ...loadMore(p, x)))
        : h("small", { class: "muted" }, "No plan sets that day."));
    box.replaceChildren(head, nav, h("div", { class: "lweek" }, cells), det);
  };
  draw();
  return box;
}
/** More about a date in the details: what's in it, the author's lines,
 *  what it preps for, the plan's own day when mine differs, and the way to
 *  it on the plan's page. All from the plan already loaded. */
function loadMore(p, x) {
  const u = x.u, out = [];
  const tops = loadTopics(u);
  if (tops.length) out.push(h("div", { class: "ltops small" }, tops.map(([g, xs]) => h("span", {}, g ? h("b", {}, `${g}: `) : null, xs.join(", ")))));
  if ((u.todo || []).length) out.push(h("div", { class: "ltodo small" }, u.todo.map((t) => h("span", {},
    h("b", {}, { watch: "▶ Watch", read: "Read", do: "Do" }[t.k] || "Do"), " · ",
    t.url && /^https:\/\//.test(t.url) ? h("a", { href: t.url, target: "_blank", rel: "noopener" }, t.t) : t.t))));
  const ev = u.for ? (p.doc.events || []).find((e) => e.id === u.for) : null;
  out.push(h("small", { class: "muted" }, ev ? `for ${ev.name} · ` : "", x.day !== u.opens ? `plan’s day ${pretty(u.opens)} · ` : "", link(`/plans/${p.id}`, "Plan ›")));
  return out;
}

/** Cards seen against my schedule, as a line: the schedule dashed, me as a dot today. */
function onTrackChart(p) {
  const prog = p.following?.progress || {};
  const sched = p.following?.sched || null;
  const us = Sched.units(p.doc);
  if (!us.length || !Object.keys(prog).length) return null;
  const sh = Sched.shift(p.doc, sched);
  // 3.5, L: my history on it (a point a day, from when it began being kept)
  const hist = Object.entries(p.following?.hist || {}).sort(([a], [b]) => a.localeCompare(b));
  const first = [addDays(Sched.start(p.doc), sh), ...hist.map(([d]) => d)].sort()[0];
  const last = us.map((u) => Sched.win(p.doc, u, sh)[1]).sort().pop();
  const span = Math.max(1, Sched.diff(last, first));
  const step = Math.max(1, Math.ceil(span / 60));
  const pts = [];
  for (let i = 0; i <= span; i += step) {
    const d = addDays(first, i);
    pts.push([i, us.reduce((n, u) => n + Sched.quota(p.doc, u, sched, prog[u.id]?.[2] || 0, d), 0)]);
  }
  const seen = Object.values(prog).reduce((n, t) => n + t[1], 0);
  const top = Math.max(1, ...pts.map((x) => x[1]), seen, ...hist.map(([, v]) => v[0])) * 1.08;
  const W = 560; const H = 190; const L = 44; const R = 70; const T = 12; const B = 24;
  const x = (i) => L + ((W - L - R) * i) / span; const y = (v) => T + (H - T - B) * (1 - v / top);
  const ns = "http://www.w3.org/2000/svg";
  const s = (tag, attrs, text) => { const e = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v)); if (text !== undefined) e.textContent = text; return e; };
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img", "aria-label": "Cards seen against my schedule" });
  for (let k = 0; k <= 4; k++) {
    const v = Math.round((top / 1.08) * (k / 4));
    svg.append(s("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "grid" }), s("text", { x: L - 6, y: y(v) + 4, class: "tick", "text-anchor": "end" }, v.toLocaleString()));
  }
  svg.append(s("text", { x: L, y: H - 6, class: "tick" }, pretty(first)), s("text", { x: W - R, y: H - 6, class: "tick", "text-anchor": "end" }, pretty(last)));
  svg.append(s("polyline", { points: pts.map(([i, v]) => `${x(i)},${y(v)}`).join(" "), class: "ln plan" }));
  if (hist.length > 1) {
    const line = (k, cls) => s("polyline", { points: hist.map(([d, v]) => `${x(Sched.diff(d, first))},${y(v[k])}`).join(" "), class: cls });
    svg.append(line(0, "ln open"), line(1, "ln seen"));
  }
  const ti = Math.min(span, Math.max(0, Sched.diff(today(), first)));
  const dot = s("circle", { cx: x(ti), cy: y(seen), r: 4.5, class: "dot" });
  dot.append(s("title", {}, `You, ${pretty(today())}: ${seen.toLocaleString()} seen`));
  svg.append(dot, s("text", { x: x(ti) + 8, y: y(seen) + 4, class: "lab" }, `You ${seen.toLocaleString()}`));
  return h("div", {}, h("div", { class: "key" }, h("span", {}, h("i", { class: "k-you" }), "you"),
    hist.length > 1 ? [h("span", {}, h("i", { class: "k-seen" }), "seen"), h("span", {}, h("i", { class: "k-open" }), "opened for you")] : null,
    h("span", {}, h("i", { class: "k-plan" }), sched ? "your schedule" : "the plan’s sets")), svg);
}

function barChart(values, labels, cap, unit) {
  const W = 560; const H = 170; const L = 34; const R = 8; const T = 14; const B = 22;
  const top = Math.max(1, ...values, cap || 0) * 1.12;
  const ns = "http://www.w3.org/2000/svg";
  const s = (tag, attrs, text) => { const e = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v)); if (text !== undefined) e.textContent = text; return e; };
  const y = (v) => T + (H - T - B) * (1 - v / top);
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img", "aria-label": `${unit} by week` });
  for (let k = 0; k <= 3; k++) {
    const v = Math.round((top / 1.12) * (k / 3));
    svg.append(s("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "grid" }), s("text", { x: L - 6, y: y(v) + 4, class: "tick", "text-anchor": "end" }, v));
  }
  const slot = (W - L - R) / values.length; const bw = Math.max(6, slot - 6);
  values.forEach((v, i) => {
    const x0 = L + i * slot + (slot - bw) / 2;
    const r = s("rect", { x: x0, y: y(v), width: bw, height: Math.max(0, y(0) - y(v)), rx: 3, class: "barm" });
    r.append(s("title", {}, `${labels[i]}: ${v} ${unit}`));
    svg.append(r, s("text", { x: x0 + bw / 2, y: H - 6, class: "tick", "text-anchor": "middle" }, labels[i]));
  });
  if (cap) svg.append(s("line", { x1: L, x2: W - R, y1: y(cap), y2: y(cap), class: "cap" }), s("text", { x: W - R, y: y(cap) - 5, class: "capl", "text-anchor": "end" }, `your ${hm(cap)}`));
  return svg;
}

/** 3.5, L: this week and last, day by day, as pairs of bars (last week grey). */
function weekPairs(days, metric, unit) {
  const W = 560; const H = 180; const L = 34; const R = 8; const T = 14; const B = 22;
  const mon = Sched.monday(today()), prev = addDays(mon, -7);
  const val = (d) => { const r = days[d]; if (!r) return 0; return metric === 3 ? r[3] ?? 0 : r[metric] || 0; };
  const pairs = [0, 1, 2, 3, 4, 5, 6].map((k) => [val(addDays(prev, k)), addDays(mon, k) <= today() ? val(addDays(mon, k)) : null]);
  const top = Math.max(1, ...pairs.flat().filter((v) => v !== null)) * 1.12;
  const y = (v) => T + (H - T - B) * (1 - v / top);
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img", "aria-label": `${unit}, this week and last` });
  for (let k = 0; k <= 3; k++) {
    const v = Math.round((top / 1.12) * (k / 3));
    svg.append(svgEl("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "grid" }), svgEl("text", { x: L - 6, y: y(v) + 4, class: "tick", "text-anchor": "end" }, v));
  }
  const slot = (W - L - R) / 7, bw = Math.max(6, (slot - 14) / 2);
  pairs.forEach(([a, c], k) => {
    const x0 = L + k * slot + 4;
    const bar = (v, x, cls, when) => { const r = svgEl("rect", { x, y: y(v), width: bw, height: Math.max(0, y(0) - y(v)), rx: 3, class: cls }); r.append(svgEl("title", {}, `${pretty(when)}: ${v} ${unit}`)); svg.append(r); };
    bar(a, x0, "barp", addDays(prev, k));
    if (c !== null) bar(c, x0 + bw + 3, "barm", addDays(mon, k));
    svg.append(svgEl("text", { x: L + k * slot + slot / 2, y: H - 6, class: "tick", "text-anchor": "middle" }, ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][k]));
  });
  return svg;
}

async function logPage() {
  const [log, plansR] = await Promise.all([api("GET", "/log"), api("GET", "/plans/mine")]);
  const days = log.days || {};
  const t = today();
  const mon = Sched.monday(t);
  const dow = (parseIso(t).getUTCDay() + 6) % 7;  // Monday 0
  const range = (a, b) => Object.entries(days).filter(([d]) => d >= a && d <= b);
  const sum = (rows, i) => rows.reduce((n, [, r]) => n + (r[i] || 0), 0);
  const ret = (rows) => { const g = rows.filter(([, r]) => r[3] !== null && r[1]); return g.length ? g.reduce((n, [, r]) => n + r[3] * r[1], 0) / g.reduce((n, [, r]) => n + r[1], 0) : null; };
  const week = range(mon, t);
  const lastSoFar = range(addDays(mon, -7), addDays(mon, dow - 7));
  const byDay = DAYS[parseIso(t).getUTCDay()];
  const last30 = range(addDays(t, -29), t);
  const studied30 = last30.filter(([, r]) => r[0] || r[1]);
  const tile = (big, small, extra) => h("div", {}, h("b", {}, big), h("small", {}, small), extra ? h("small", { class: "muted" }, extra) : null);

  // this week and last, by a metric
  const metric = { i: 0, unit: "minutes" };
  const pairsBox = h("div");
  const pills = h("div", { class: "pills" });
  const pick = [["Minutes", 0, "minutes"], ["Reviews", 1, "reviews"], ["New", 2, "new cards"], ["Retention", 3, "% retention"]];
  const drawPairs = () => {
    pills.replaceChildren(...pick.map(([l, i, u]) => h("button", { class: metric.i === i ? "on" : "", onclick: () => { metric.i = i; metric.unit = u; drawPairs(); } }, l)));
    pairsBox.replaceChildren(weekPairs(days, metric.i, metric.unit),
      h("div", { class: "key" }, h("span", {}, h("i", { class: "k-prev" }), `${pretty(addDays(mon, -7))} – ${pretty(addDays(mon, -1))}`), h("span", {}, h("i", { class: "k-now" }), "This week")));
  };
  drawPairs();

  // by week, 12 weeks (3.2's chart), folded
  const weeks = h("div");
  const minutesPlan = plansR.plans.find((p) => p.following?.sched)?.following.sched.minutes || 0;
  const drawWeeks = () => {
    const vals = []; const labels = [];
    for (let w = 11; w >= 0; w--) {
      const m0 = addDays(mon, -7 * w);
      vals.push(Math.round(sum(range(m0, addDays(m0, 6)), 0) / 7));
      const d = parseIso(m0);
      labels.push(w % 3 === 0 || w === 11 ? `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}` : "");
    }
    weeks.replaceChildren(barChart(vals, labels, minutesPlan, "minutes a day"));
  };
  drawWeeks();

  // day by day, the last 30 days: by date only
  let newest = true, all = false;
  const table = h("div");
  const order = h("span", { class: "seg" });
  const drawTable = () => {
    order.replaceChildren(h("button", { class: newest ? "on" : "", onclick: () => { newest = true; drawTable(); } }, "Newest first"),
      h("button", { class: newest ? "" : "on", onclick: () => { newest = false; drawTable(); } }, "Oldest first"));
    const ds = []; for (let k = 0; k < 30; k++) ds.push(addDays(t, -k));
    if (!newest) ds.reverse();
    const shown = all ? ds : ds.slice(0, 10);
    table.replaceChildren(h("table", { class: "crew daytab" },
      h("thead", {}, h("tr", {}, h("th", { class: "nm" }, "Day"), ["Minutes", "Reviews", "New", "Retention"].map((x) => h("th", { class: "n" }, x)))),
      h("tbody", {}, shown.map((d) => {
        const r = days[d];
        return h("tr", { class: r ? "" : "off" }, h("td", { class: "nm" }, `${pretty(d)}${d === t ? " · today" : ""}`),
          r ? [h("td", { class: "n" }, r[0]), h("td", { class: "n" }, r[1].toLocaleString()), h("td", { class: "n" }, r[2].toLocaleString()), h("td", { class: "n" }, r[3] === null ? "—" : `${r[3].toFixed(1)}%`)]
            : [0, 1, 2, 3].map(() => h("td", { class: "n" }, "—")));
      }))),
    all ? null : h("button", { class: "linkish", onclick: () => { all = true; drawTable(); } }, "20 more days"));
  };
  drawTable();

  const csv = () => {
    const rows = Object.entries(days).sort(([a], [c]) => a.localeCompare(c)).map(([d, r]) => [d, ...r.map((x) => (x === null ? "" : x))].join(","));
    const url = URL.createObjectURL(new Blob([`date,minutes,reviews,new,retention\n${rows.join("\n")}\n`], { type: "text/csv" }));
    const a = h("a", { href: url, download: `due-crew-log-${t}.csv` });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const logged = Object.keys(days).sort();
  const followed = plansR.plans.filter((p) => p.following);
  const wret = ret(week);
  const allTime = allTimeData(days, log.cheers || {});

  const r30 = ret(studied30);
  page(
    phead("Your log", "Only you see this.", logged.length ? h("button", { class: "ghost", onclick: csv }, "Export CSV") : null),
    h("div", { class: "tiles" },
      tile(`${week.filter(([, r]) => r[0] || r[1]).length} of 7`, "days this week"),
      tile(hm(sum(week, 0)), "studied", `last week by ${byDay}: ${hm(sum(lastSoFar, 0))}`),
      tile(sum(week, 1).toLocaleString(), "reviews", `by ${byDay}: ${sum(lastSoFar, 1).toLocaleString()}`),
      tile(sum(week, 2).toLocaleString(), "new cards", `by ${byDay}: ${sum(lastSoFar, 2).toLocaleString()}`),
      tile(wret === null ? "—" : `${wret.toFixed(1)}%`, "retention"),
      tile(`${studied30.length} of 30`, "days studied, last 30")),
    allTime ? h("button", { class: "alltime", onclick: () => openYearCard(days, "all", log.cheers || {}) },
      h("small", {}, `All time · since ${allTime.since}`), h("b", {}, `${allTime.reviews.toLocaleString()} reviews`),
      h("span", { class: "muted" }, `${allTime.days.toLocaleString()} days · ${Math.round(allTime.minutes / 60).toLocaleString()}h · Share ›`)) : null,
    h("div", { style: "margin-top:14px" }, yearPanel(days, log.cheers || {}, "Your year", logged.length ? null : h("small", { class: "muted" }, "Nothing yet."))),
    logInsights(days),
    h("div", { class: "agrid2", style: "margin-top:12px" },
      h("section", { class: "panel" }, h("h4", {}, "This week and last", pills), pairsBox),
      h("section", { class: "panel" }, h("h4", {}, "On days you studied", h("span", { class: "muted" }, "last 30 days")),
        studied30.length ? h("div", { class: "mini2" },
          tile(`${Math.round(sum(studied30, 0) / studied30.length)}m`, "a day"),
          tile(Math.round(sum(studied30, 1) / studied30.length).toLocaleString(), "reviews a day"),
          tile(Math.round(sum(studied30, 2) / studied30.length).toLocaleString(), "new cards a day"),
          tile(r30 === null ? "—" : `${r30.toFixed(1)}%`, "retention")) : h("p", { class: "muted small" }, "No study days yet."),
        h("small", { class: "muted" }, "Average of days studied"),
        h("details", {}, h("summary", { class: "small" }, "By week, 12 weeks"), weeks))),
    h("section", { class: "panel", style: "margin-top:12px" }, h("h4", {}, h("span", {}, "Day by day ", h("span", { class: "muted" }, "last 30 days")), order), table),
    followed.length ? h("h2", {}, "Plans") : null,
    followed.map((p) => h("section", { class: "panel", style: "margin-bottom:12px" }, h("h4", {}, link(`/plans/${p.id}`, p.name)), onTrack(p, false), onTrackChart(p),
      me?.admin && !p.following?.paused ? planLoad(p) : null)));  // 3.8.0: from the board's Plans tab, room to be read
}

// ---- 3.5, X: the admin's page: counts and their history ----

const svgEl = (tag, attrs, text) => {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
  if (text !== undefined) e.textContent = text;
  return e;
};

/** A small line of a count over time; days not kept yet are left out. */
function sparkline(values, w = 150, h = 34) {
  const pts = values.map((v, i) => [i, v]).filter(([, v]) => v !== null && v !== undefined);
  const svg = svgEl("svg", { viewBox: `0 0 ${w} ${h}`, class: "spark", role: "img", "aria-label": "over time" });
  if (pts.length < 2) return svg;
  const lo = Math.min(...pts.map((p) => p[1])), hi = Math.max(...pts.map((p) => p[1]));
  const x = (i) => 2 + ((w - 6) * i) / Math.max(1, values.length - 1);
  const y = (v) => h - 3 - ((h - 6) * (v - lo)) / Math.max(1, hi - lo);
  svg.append(svgEl("polyline", { points: pts.map(([i, v]) => `${x(i)},${y(v)}`).join(" "), class: "sl" }));
  const [li, lv] = pts[pts.length - 1];
  svg.append(svgEl("circle", { cx: x(li), cy: y(lv), r: 2.5, class: "sd" }));
  return svg;
}

/** Bars of labelled counts, one row each, to one scale. */
function hbars(rows, grey) {
  const top = Math.max(1, ...rows.map((r) => r[1]));
  return h("div", { class: "hbars" }, rows.flatMap(([label, n], i) => [h("span", {}, label),
    h("span", { class: "hb" }, h("i", { class: grey && grey(label, i) ? "g" : "", style: `width:${Math.round((100 * n) / top)}%` })),
    h("b", {}, n.toLocaleString())]));
}

const ago = (t) => { const m = Math.round((Date.now() / 1000 - t) / 60); return m < 1 ? "just now" : m < 60 ? `${m}m ago` : m < 1440 ? `${Math.round(m / 60)}h ago` : `${Math.round(m / 1440)}d ago`; };

/** The admin's account lookup: one person at a time (never a list of
 *  everyone, never how anyone studies), with sign-in help, a note of mine
 *  and what I've done there. */
function peoplePanel(nav) {
  const when = (t) => (t ? new Date(t * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "never");
  const seen = (t) => (t ? new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }) : "not yet");
  const offset = (m) => (m === null || m === undefined ? "" : ` · UTC${m < 0 ? "−" : "+"}${Math.floor(Math.abs(m) / 60)}${Math.abs(m) % 60 ? `:${String(Math.abs(m) % 60).padStart(2, "0")}` : ""}`);
  const q = h("input", { type: "search", placeholder: "An email, a name, a friend code, a squad code or a uid", "aria-label": "Look up an account or a squad", style: "flex:1 1 220px" });
  const hits = h("div", { class: "hits" });
  const one = h("div");
  const status = h("p", { class: "muted small", role: "status" });
  const tile = (n, label) => h("div", {}, h("b", {}, String(n)), h("small", {}, label));
  async function open(uid) {
    one.replaceChildren(h("p", { class: "muted small" }, "Loading…"));
    let p;
    try { p = await api("GET", `/admin/people/${encodeURIComponent(uid)}`); } catch { one.replaceChildren(h("p", { class: "status bad" }, "Couldn’t open that account.")); return; }
    const base = `/admin/people/${encodeURIComponent(p.uid)}`;
    const copyBtn = h("button", { class: "quiet", onclick: () => copy(p.uid, copyBtn) }, "Copy uid");
    const outStatus = h("span", { class: "muted small", role: "status" });
    const act = (label, method, path, done, cls = "quiet") => {
      const b = h("button", { class: cls, onclick: async () => {
        b.disabled = true; outStatus.textContent = "…";
        try { const r = await api(method, path); outStatus.textContent = done(r); setTimeout(() => open(p.uid), 1200); }
        catch (e) { outStatus.textContent = e.status === 502 ? "The mail didn’t go. Try again." : "That didn’t work."; b.disabled = false; }
      } }, label);
      return b;
    };

    // sign-in help: Due Crew has no passwords; these are its resets
    const lim = p.limits;
    const limLine = lim.codesHour || lim.codesDay || lim.failsDay
      ? `${lim.codesHour} code${lim.codesHour === 1 ? "" : "s"} this hour, ${lim.codesDay} today, ${lim.failsDay} wrong today`
      : "No codes asked for today.";
    const newEmail = h("input", { type: "email", placeholder: "their new address", "aria-label": "New email", style: "flex:1 1 200px" });
    const emailStatus = h("span", { class: "muted small", role: "status" });
    const emailBox = h("div", { class: "stack", hidden: true },
      h("div", { class: "row" }, newEmail, h("button", { onclick: async (e) => {
        e.target.disabled = true; emailStatus.textContent = "…";
        try { await api("PUT", `${base}/email`, { email: newEmail.value }); open(p.uid); }
        catch (err) {
          e.target.disabled = false;
          emailStatus.textContent = err.body?.error === "taken" ? "Another account has that address." : err.body?.error === "same" ? "That’s their address now."
            : err.body?.error === "bad_email" ? "That isn’t an email address." : "That didn’t work.";
        }
      } }, "Move it"), emailStatus),
      h("small", { class: "muted" }, "Both addresses get a line. It moves the first time they sign in with the new one, within a week; until then nothing changes."));
    const help = h("section", { class: "box" }, h("h4", {}, "Sign-in help", h("small", { class: "muted" }, "no passwords: these are the resets")),
      h("div", { class: "stack" }, act("Email them a fresh code", "POST", `${base}/code`, () => "Sent. It works for 10 minutes.", ""),
        h("small", { class: "muted" }, "For someone at the code box whose code never came: a new one, past the limits. You never see it.")),
      h("div", { class: "sep" }, h("div", { class: "row", style: "justify-content:space-between" }, h("span", {}, "Limits"), h("span", { class: lim.codesHour >= 10 || lim.failsDay >= 20 ? "warn" : "muted" }, limLine)),
        act("Clear their sign-in limits", "POST", `${base}/limits`, () => "Cleared. They can ask for a code again.")),
      h("div", { class: "sep" },
        p.emailChange
          ? h("div", { class: "row", style: "justify-content:space-between" }, h("span", {}, "Moving to ", h("b", {}, p.emailChange.email), h("small", { class: "muted" }, ` · started ${when(p.emailChange.at)}`)),
            act("Stop", "DELETE", `${base}/email`, () => "Stopped."))
          : h("button", { class: "quiet", style: "justify-self:start", onclick: () => { emailBox.hidden = !emailBox.hidden; if (!emailBox.hidden) newEmail.focus(); } }, "Change their email…"),
        emailBox));

    // my note, and what's been done here
    const note = h("textarea", { rows: 4, maxlength: 2000, "aria-label": "Your note on this account", placeholder: "What you told them, what to check next time…" });
    note.value = p.note?.text || "";
    const noteStatus = h("small", { class: "muted", role: "status" }, p.note ? `Saved ${seen(p.note.at)}` : "Only you see it. It goes with the account.");
    let saved = note.value;
    note.addEventListener("blur", async () => {
      if (note.value === saved) return;
      try { await api("PUT", `${base}/note`, { text: note.value }); saved = note.value; noteStatus.textContent = "Saved."; }
      catch { noteStatus.textContent = "Couldn’t save the note."; }
    });
    const notes = h("section", { class: "box" }, h("h4", {}, "Your note"), note, noteStatus);
    const done = h("section", { class: "box" }, h("h4", {}, "What’s been done here"),
      p.actions.length ? h("div", { class: "alog" }, p.actions.map((a) => h("div", {}, h("span", {}, a.action, a.squadName ? h("span", { class: "muted" }, ` · ${a.squadName}`) : null), h("small", { class: "muted" }, seen(a.at)))))
        : h("p", { class: "muted small" }, "Nothing yet."));

    // F1-F3: who's on their crew, shut until asked for (each look is in the audit log);
    // one side of a friendship can go on their request, never one be made
    const crewList = h("div", { class: "alog" });
    const crewSay = h("small", { class: "muted", role: "status" }, "Names only, never how anyone studies. Opening it is logged.");
    const month = (t) => (t ? new Date(t * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "");
    async function showCrew(btn) {
      btn.disabled = true;
      let r;
      try { r = await api("GET", `${base}/crew`); } catch { btn.disabled = false; crewSay.textContent = "That didn’t load."; return; }
      btn.remove();
      crewSay.textContent = r.crew.length ? `${r.crew.length} ${r.crew.length === 1 ? "person" : "people"} · looked at now, in the audit log` : "No one on either side.";
      crewList.replaceChildren(...r.crew.map((c) => {
        const what = c.mine && c.theirs ? `crew since ${month(Math.max(c.mine, c.theirs))}`
          : c.mine ? `${p.name} added them ${month(c.mine)}; not added back` : `added ${p.name} ${month(c.theirs)}; ${p.name} hasn’t added back`;
        const conf = h("div", { class: "confirm", hidden: true });
        const ask = (side, label, says) => h("button", { class: "linkish warn", onclick: () => {
          conf.replaceChildren(h("b", {}, `${label}?`), h("span", {}, says),
            h("div", { class: "row" }, h("button", { class: "quiet", onclick: () => { conf.hidden = true; } }, "Cancel"),
              h("button", { class: "danger", onclick: async (e) => {
                e.target.disabled = true;
                try { await api("DELETE", `${base}/crew/${c.uid}?side=${side}`); crewSay.textContent = `Done. ${p.name} got one email saying so.`; conf.hidden = true; showCrew(h("button")); }
                catch { e.target.disabled = false; crewSay.textContent = "That didn’t work."; }
              } }, "Remove")));
          conf.hidden = false;
        } }, `${label}…`);
        return h("div", { class: "crow" },
          h("span", {}, c.emoji ? `${c.emoji} ` : "", h("b", {}, c.name), h("small", { class: "muted" }, ` · ${what}`)),
          h("span", { class: "row" }, h("button", { class: "linkish", onclick: () => nav.person(c.uid) }, "Open"),
            c.mine ? ask("mine", `Take ${c.name} off ${p.name}’s list`, `What ${p.name}’s own Remove does: ${c.name} stops showing up for them. ${p.name} gets one email saying so.`) : null,
            c.theirs ? ask("theirs", `Take ${p.name} off ${c.name}’s list`, `For someone who added ${p.name} and shouldn’t have: ${p.name} drops off ${c.name}’s list. ${c.name} isn’t emailed; ${p.name} gets one email saying so.`) : null),
          conf);
      }));
    }
    const crewBox = h("section", { class: "box" }, h("h4", {}, "Crew", h("button", { class: "quiet", onclick: (e) => showCrew(e.currentTarget) }, "Show who’s on their crew")),
      crewList, crewSay);

    const confirmBox = h("div", { class: "confirm", hidden: true });
    const typed = h("input", { type: "email", placeholder: p.email, "aria-label": "Type their email to confirm", style: "width:100%" });
    const delBtn = h("button", { class: "danger", onclick: async () => {
      delBtn.disabled = true;
      try { await api("DELETE", base, { email: typed.value }); one.replaceChildren(h("p", { class: "status" }, `${p.name}’s account is deleted.`)); hits.replaceChildren(); }
      catch (e) { delBtn.disabled = false; outStatus.textContent = e.body?.error === "confirm" ? "That isn’t their email." : "That didn’t work."; }
    } }, "Delete");
    confirmBox.append(h("b", {}, `Delete ${p.name}’s account?`),
      h("span", {}, "Everything of theirs goes, as when they delete it themselves. It can’t be undone, and they aren’t told."),
      h("label", {}, h("span", {}, "Type ", h("b", {}, p.email), " to confirm"), typed),
      h("div", { class: "row" }, h("button", { class: "quiet", onclick: () => { confirmBox.hidden = true; } }, "Cancel"), delBtn));
    const list = (title, rows) => h("div", { class: "plist" }, h("span", { class: "lbl" }, title),
      rows.length ? rows : h("span", { class: "muted small" }, "None"));
    one.replaceChildren(h("div", { class: "person" },
      h("div", { class: "who" }, h("span", { class: "em" }, p.emoji || "🙂"),
        h("div", {}, h("b", {}, p.name), h("small", { class: "muted" }, ` · last seen ${seen(p.lastSeen)}`))),
      h("div", { class: "agrid2" },
        h("dl", { class: "kv" },
          h("dt", {}, "Email"), h("dd", {}, p.email),
          h("dt", {}, "uid"), h("dd", { class: "mono" }, p.uid),
          h("dt", {}, "Friend code"), h("dd", { class: "mono" }, p.code ? spaced(p.code) : "none"),
          h("dt", {}, "Joined"), h("dd", {}, when(p.joined)),
          h("dt", {}, "Add-on"), h("dd", {}, `${p.version || "not yet"}${offset(p.tz)}`),
          h("dt", {}, "Signed in on"), h("dd", {}, `${p.signedIn.computers} computer${p.signedIn.computers === 1 ? "" : "s"}, ${p.signedIn.browsers} browser${p.signedIn.browsers === 1 ? "" : "s"}`)),
        h("div", { class: "tiles" }, tile(p.crew.mutual, "crew, mutual"), tile(p.crew.addedNotBack, "added, not back"),
          tile(p.crew.addedThem, "added them, not back"), tile(p.squads.length, "squads"), tile(p.following.length, "plans followed"),
          tile(p.made.length, "plans made"), tile(p.crew.muted, "muted"))),
      crewBox,
      h("div", { class: "agrid3" }, help, notes, done),
      h("div", { class: "agrid2" },
        list("Squads", p.squads.map((x) => h("div", {}, h("button", { class: "linkish", onclick: () => nav.squad(x.id) }, x.name),
          h("small", { class: "muted" }, `${x.members} member${x.members === 1 ? "" : "s"}${x.founder ? " · founder" : ""}`)))),
        list("Plans", [...p.made.map((x) => h("div", {}, h("span", {}, x.name, " ", h("span", { class: "madetag" }, "made")),
          h("small", { class: "muted" }, `${x.audience === "squad" ? "squad" : "code"} · ${x.followers} following${x.listed ? " · in the library" : ""}`))),
          ...p.following.map((x) => h("div", {}, h("span", {}, x.name), h("small", { class: "muted" }, `following · ${x.owner}’s${x.paused ? " · paused" : ""}${x.listed ? " · in the library" : ""}`)))])),
      h("div", { class: "row" },
        act("Sign out everywhere", "POST", `${base}/signout`, (r) => `Signed out of ${r.ended} place${r.ended === 1 ? "" : "s"}.`),
        copyBtn, h("span", { style: "flex:1" }),
        h("button", { class: "danger", onclick: () => { confirmBox.hidden = false; typed.focus(); } }, "Delete account…")),
      outStatus, confirmBox));
  }
  async function look() {
    const text = q.value.trim();
    one.replaceChildren();
    if (text.length < 3) { status.textContent = "At least 3 characters."; hits.replaceChildren(); return; }
    status.textContent = "Looking…";
    let r;
    try { r = await api("GET", `/admin/people?q=${encodeURIComponent(text)}`); } catch { status.textContent = "That didn’t work."; return; }
    const n = r.people.length + (r.squad ? 1 : 0);
    status.textContent = n ? `${n} match${n === 1 ? "" : "es"}` : "No one found.";
    const sq = r.squad ? [h("button", { class: "hit", onclick: () => nav.squad(r.squad.id) },
      h("span", {}, h("b", {}, r.squad.name), h("small", { class: "muted" }, ` · squad · ${r.squad.members} member${r.squad.members === 1 ? "" : "s"}`)), h("small", { class: "muted" }, "Open ›"))] : [];
    hits.replaceChildren(...sq, ...r.people.map((x) => h("button", { class: "hit", onclick: (e) => {
      for (const b of hits.children) b.classList.toggle("on", b === e.currentTarget); open(x.uid);
    } }, h("span", {}, `${x.emoji ? x.emoji + " " : ""}`, h("b", {}, x.name), h("small", { class: "muted" }, ` · ${x.email} · joined ${when(x.joined)}`)),
      h("small", { class: "muted" }, x.version || ""))));
    if (r.people.length === 1 && !r.squad) { hits.firstChild.classList.add("on"); open(r.people[0].uid); }
    else if (r.squad && !r.people.length) nav.squad(r.squad.id);
  }
  q.addEventListener("keydown", (e) => { if (e.key === "Enter") look(); });
  const el = h("section", { class: "panel people" }, h("h4", {}, "Look up an account", h("span", { class: "muted" }, "one at a time")),
    h("div", { class: "row" }, q, h("button", { onclick: look }, "Look up")), status, hits, one);
  return { el, open: (uid) => { q.value = uid; hits.replaceChildren(); status.textContent = ""; open(uid); } };
}

/** One squad at a time, by its code or from an account: its members by
 *  name, and the founder's tools done from here. The founder gets an email for each. */
function squadPanel(nav) {
  const el = h("section", { class: "panel people" });
  const when = (t) => new Date(t * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  const seen = (t) => new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  const q = h("input", { type: "search", placeholder: "A squad’s code", "aria-label": "A squad’s code", style: "flex:1 1 200px" });
  const status = h("p", { class: "muted small", role: "status" });
  const body = h("div");
  async function find() {
    status.textContent = "Looking…";
    try {
      const r = await api("GET", `/admin/people?q=${encodeURIComponent(q.value.trim())}`);
      if (r.squad) { status.textContent = ""; open(r.squad.id); } else status.textContent = "No squad has that code.";
    } catch { status.textContent = q.value.trim().length < 3 ? "That’s not a squad code." : "That didn’t work."; }
  }
  q.addEventListener("keydown", (e) => { if (e.key === "Enter") find(); });
  async function open(id) {
    body.replaceChildren(h("p", { class: "muted small" }, "Loading…"));
    let s;
    try { s = await api("GET", `/admin/squads/${encodeURIComponent(id)}`); } catch { body.replaceChildren(h("p", { class: "status bad" }, "Couldn’t open that squad.")); return; }
    const base = `/admin/squads/${encodeURIComponent(s.id)}`;
    const out = h("span", { class: "muted small", role: "status" });
    const fail = (e) => (e.body?.error === "not_member" ? "They aren’t in the squad." : e.body?.error === "confirm" ? "That isn’t its name." : e.body?.error === "bad_name" ? "Give it a name, up to 24 characters." : "That didn’t work.");
    const patch = async (b, btn) => {
      btn.disabled = true;
      try { await api("PATCH", base, b); open(s.id); } catch (e) { btn.disabled = false; out.textContent = fail(e); }
    };

    // a new code: asks once, shows the code once
    const codeBox = h("div", { class: "confirm", hidden: true },
      h("b", {}, `New code for ${s.name}?`),
      h("span", {}, "The old code stops working. Everyone in it stays; anyone with the old code can’t join. The founder gets the new one by email."),
      h("div", { class: "row" }, h("button", { class: "quiet", onclick: () => { codeBox.hidden = true; } }, "Cancel"),
        h("button", { onclick: async (e) => {
          e.target.disabled = true;
          try {
            const r = await api("POST", `${base}/code`);
            codeBox.replaceChildren(h("span", { class: "bigcode" }, `${r.code.slice(0, 4)} ${r.code.slice(4)}`),
              h("small", { class: "muted" }, r.told ? `Shown once. ${s.founderName} has it by email too.` : "Shown once, and the email to the founder didn’t go: send it yourself."));
          } catch (err) { e.target.disabled = false; out.textContent = fail(err); }
        } }, "Make a new code")));
    const nameIn = h("input", { value: s.name, maxlength: 24, "aria-label": "Squad name", style: "flex:1 1 200px" });
    const renameBox = h("div", { class: "row", hidden: true }, nameIn, h("button", { onclick: (e) => patch({ name: nameIn.value }, e.target) }, "Rename"));
    const founderSel = h("select", { "aria-label": "New founder" }, s.members.filter((m) => m.uid !== s.founder).map((m) => h("option", { value: m.uid }, m.name)));
    const founderBox = h("div", { class: "row", hidden: true }, founderSel, h("button", { onclick: (e) => patch({ founder: founderSel.value }, e.target) }, "Make founder"));
    const typed = h("input", { placeholder: s.name, "aria-label": "Type the squad’s name to confirm", style: "width:100%" });
    const delBox = h("div", { class: "confirm", hidden: true }, h("b", {}, `Delete ${s.name}?`),
      h("span", {}, "The squad goes for everyone. Friendships stay. The founder is told. It can’t be undone."),
      h("label", {}, h("span", {}, "Type ", h("b", {}, s.name), " to confirm"), typed),
      h("div", { class: "row" }, h("button", { class: "quiet", onclick: () => { delBox.hidden = true; } }, "Cancel"),
        h("button", { class: "danger", onclick: async (e) => {
          e.target.disabled = true;
          try { await api("DELETE", base, { name: typed.value }); body.replaceChildren(h("p", { class: "status" }, `${s.name} is deleted.`)); }
          catch (err) { e.target.disabled = false; out.textContent = fail(err); }
        } }, "Delete")));
    const shut = () => { for (const b of [codeBox, renameBox, founderBox, delBox]) b.hidden = true; };
    const toggle = (box, focus) => () => { const was = box.hidden; shut(); box.hidden = !was; if (!box.hidden && focus) focus.focus(); };

    const member = (m) => {
      const why = h("input", { placeholder: "Why (only the founder sees it; optional)", maxlength: 300, "aria-label": `Why remove ${m.name}`, style: "flex:1 1 200px" });
      const rm = h("div", { class: "confirm", hidden: true }, h("b", {}, `Remove ${m.name}?`),
        h("span", {}, "They leave the squad and can’t rejoin with its code. The founder is told."), why,
        h("div", { class: "row" }, h("button", { class: "quiet", onclick: () => { rm.hidden = true; } }, "Cancel"),
          h("button", { class: "danger", onclick: async (e) => {
            e.target.disabled = true;
            try { await api("POST", `${base}/remove/${encodeURIComponent(m.uid)}`, { why: why.value }); open(s.id); }
            catch (err) { e.target.disabled = false; out.textContent = fail(err); }
          } }, "Remove")));
      return h("div", { class: "mrow" },
        h("span", {}, m.emoji ? `${m.emoji} ` : "", h("b", {}, m.name), h("small", { class: "muted" }, m.uid === s.founder ? " · founder" : ` · joined ${when(m.joined)}`)),
        h("span", { class: "acts" }, h("button", { class: "linkish", onclick: () => nav.person(m.uid) }, "Open"),
          m.uid === s.founder ? null : h("button", { class: "linkish warn", onclick: () => { rm.hidden = !rm.hidden; } }, "Remove…")),
        rm);
    };
    body.replaceChildren(h("div", { class: "person" },
      h("div", { class: "who" }, h("div", {}, h("b", {}, s.name), h("small", { class: "muted" }, ` · ${s.open ? "open to join" : "closed to new members"}${s.newCode ? " · has a new code" : ""}`))),
      h("dl", { class: "kv" },
        h("dt", {}, "Founder"), h("dd", {}, h("button", { class: "linkish", onclick: () => nav.person(s.founder) }, s.founderName)),
        h("dt", {}, "Made"), h("dd", {}, `${when(s.created)} · ${s.members.length} member${s.members.length === 1 ? "" : "s"}${s.removed ? ` · ${s.removed} removed` : ""}`)),
      h("div", { class: "row" },
        h("button", { class: "quiet", onclick: toggle(codeBox) }, "New code…"),
        h("button", { class: "quiet", onclick: (e) => patch({ open: !s.open }, e.target) }, s.open ? "Close joins" : "Open joins"),
        h("button", { class: "quiet", onclick: toggle(renameBox, nameIn) }, "Rename…"),
        s.members.length > 1 ? h("button", { class: "quiet", onclick: toggle(founderBox, founderSel) }, "Make founder…") : null,
        h("span", { style: "flex:1" }),
        h("button", { class: "danger", onclick: toggle(delBox, typed) }, "Delete squad…")),
      codeBox, renameBox, founderBox, delBox, out,
      h("div", { class: "agrid2" },
        h("div", { class: "plist" }, h("span", { class: "lbl" }, `Members · ${s.members.length}`), s.members.map(member)),
        h("div", { class: "plist" }, h("span", { class: "lbl" }, "What’s been done here"),
          s.actions.length ? s.actions.map((a) => h("div", {}, h("span", {}, a.action, a.who ? h("span", { class: "muted" }, ` · ${a.who}`) : null), h("small", { class: "muted" }, seen(a.at))))
            : h("span", { class: "muted small" }, "Nothing yet.")))));
  }
  el.append(h("h4", {}, "A squad", h("span", { class: "muted" }, "by its code, or from an account")),
    h("div", { class: "row" }, q, h("button", { onclick: find }, "Find")), status, body);
  return { el, open };
}

/** Today's one list of what's waiting (A2): new feedback, email changes
 *  not yet finished. */
function needsYou(s, show) {
  const row = (tag, text, label, go, warn) => h("div", { class: "nrow2" }, h("span", { class: `pill${warn ? " w" : ""}` }, tag), h("span", {}, text),
    h("button", { class: "linkish", onclick: go }, label));
  const rows = [];
  if (s.reportsOpen) rows.push(row("Report", `${s.reportsOpen} new`, "Open", () => show("inbox"), true));  // 3.8.1
  if (s.feedbackOpen) rows.push(row("Feedback", `${s.feedbackOpen} new`, "Open", () => show("inbox")));
  for (const c of s.emailChanges || []) rows.push(row("Email", [h("b", {}, c.name), " is moving to a new address (waiting for their first sign-in there)"], "Open", () => show("people", c.uid)));
  // Q6: quiet accounts, as the daily job sees them (each deletion is in the audit log)
  const hk = s.housekeeping;
  const house = hk ? h("p", { class: "muted small" }, h("b", {}, "Housekeeping "),
    `${hk.folded.toLocaleString()} folded (90 days quiet) · ${hk.quiet.toLocaleString()} trimmed (6 months) · ${hk.dueSoon.toLocaleString()} due to be deleted in 30 days`,
    hk.dueSoon ? [" · ", h("button", { class: "linkish", onclick: () => show("log") }, "Audit log ›")] : null) : null;
  return h("section", { class: "panel" }, h("h4", {}, "Needs you", h("span", { class: "muted" }, "everything waiting, in one list")),
    rows.length ? h("div", { class: "nlist" }, rows) : h("p", { class: "muted small" }, "Nothing waiting."), house);
}

/** Everything done from this page, newest first, kept a year (A5). */
function auditPanel(nav) {
  const list = h("div", { class: "alog" });
  const more = h("button", { class: "quiet", hidden: true }, "Older");
  const seen = (t) => new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  async function load(before) {
    let r;
    try { r = await api("GET", `/admin/actions${before ? `?before=${before}` : ""}`); } catch { list.append(h("p", { class: "status bad" }, "Couldn’t load the log.")); return; }
    if (!before && !r.actions.length) list.replaceChildren(h("p", { class: "muted small" }, "Nothing yet. Everything you do from this page shows here."));
    for (const a of r.actions) {
      list.append(h("div", {}, h("span", {}, a.action,
        a.uid ? [" · ", a.who === "a deleted account" ? h("span", { class: "muted" }, a.who) : h("button", { class: "linkish", onclick: () => nav.person(a.uid) }, a.who)] : null,
        a.squad ? [" · ", a.squadName === "a deleted squad" ? h("span", { class: "muted" }, a.squadName) : h("button", { class: "linkish", onclick: () => nav.squad(a.squad) }, a.squadName)] : null,
        a.detail ? h("span", { class: "muted" }, ` · ${a.detail}`) : null), h("small", { class: "muted" }, seen(a.at))));
    }
    more.hidden = !r.more;
    more.onclick = () => load(r.more);
  }
  load("");
  return h("section", { class: "panel" }, h("h4", {}, "Audit log", h("span", { class: "muted" }, "everything done from this page · kept a year")), list, more);
}

/** 3.6: squad bingo's pool, the admin's to tune. This week's card with how
 *  many squads have each square done; every square and middle (on or off)
 *  with its rule, last week's rate, and an editor. A card already drawn
 *  keeps what it was drawn with: an edit shows from the next week. */
const BINGO_FAMS = { early: "Early", spread: "Spread out", focus: "Focus", volume: "Bigger day", fresh: "New cards", often: "Showing up", clean: "Keeping up", wild: "Wildcard" };
const BINGO_DIFF = { e: "easy", m: "medium", h: "hard" };
const BINGO_SQUARE_TYPES = ["window", "minute", "sittings", "parts", "focus", "beat", "rel", "best", "newdays", "newdone", "days", "zero", "samehour"];
const BINGO_MIDDLE_TYPES = ["people", "sum", "day", "emoji", "joined", "free"];
const BINGO_GROUPS = { study: "studying together", crew: "Due Crew", free: "free", season: "a season" };

function bingoPanel() {
  const box = h("section", { class: "panel" }, h("h4", {}, "Squad bingo", h("span", { class: "muted" }, "loading…")));
  let data = null;
  const status = h("p", { class: "status", role: "status" });
  const errText = (e) => ({ bad_rule: "The rule’s numbers don’t fit its type.", bad_icon: "The icon must be one emoji.", bad_season: "A season needs from and to as MM-DD.",
    bad_goal: "The goal is a number, all, half, third or quarter.", bad_entry: "Something in it isn’t allowed.", bad_title: "It needs a title.", bad_name: "It needs a name.", bad_detail: "Say exactly what counts.", kind: "That id is already the other kind." }[e] || "That didn’t save.");
  // last week's rate for an entry: the share of playing squads it was done in
  const rateOf = (id) => {
    for (const c of data.cards) {
      if (!c.stats || !c.stats.squads) continue;
      const i = c.card.squares.findIndex((q) => q.id === id);
      if (i >= 0) return `${Math.round((100 * c.stats.squares[i].squads) / c.stats.squads)}% of ${c.stats.squads} squads (${c.wk})`;
      if (c.card.middle.id === id) return `${Math.round((100 * c.stats.middle) / c.stats.squads)}% of ${c.stats.squads} squads (${c.wk})`;
    }
    return "";
  };
  function editor(item, isNew) {
    const e = item.entry, sq = item.kind === "square";
    const f = {};
    const inp = (k, v, attrs = {}) => (f[k] = h("input", { value: v ?? "", ...attrs }));
    const sel = (k, opts, v) => (f[k] = h("select", {}, Object.entries(opts).map(([val, label]) => h("option", { value: val, selected: val === v }, label))));
    const id = isNew ? h("input", { placeholder: "short id: a-z 0-9", maxlength: 12, style: "width:9em" }) : null;
    const en = h("input", { type: "checkbox", checked: item.enabled });
    const params = h("textarea", { rows: 2, style: "width:100%;font-family:monospace", title: "Add \"row\": true for days in a row" }, JSON.stringify(e.params || {}));
    const row = (label, el) => h("label", { class: "brow" }, h("span", {}, label), el);
    const fields = [
      isNew ? row("Id", id) : null,
      row("Icon", inp("icon", e.icon, { style: "width:4em" })),
      row(sq ? "Title" : "Name", inp(sq ? "title" : "name", sq ? e.title : e.name, { maxlength: 28 })),
      row("On the square", inp("rule", e.rule, { maxlength: 48, style: "width:100%" })),
      row("Exactly", inp("detail", e.detail, { maxlength: 160, style: "width:100%" })),
      sq ? row("Family", sel("fam", BINGO_FAMS, e.fam)) : row("Kind", sel("group", BINGO_GROUPS, e.group)),
      sq ? row("Difficulty", sel("diff", BINGO_DIFF, e.diff)) : row("Goal", inp("goal", e.goal, { placeholder: "3, all, half, third, quarter", style: "width:12em" })),
      sq ? row("Team square", (f.team = h("input", { type: "checkbox", checked: e.team }))) : row("Unit", inp("unit", e.unit, { maxlength: 20, style: "width:10em" })),
      !sq ? row("Season", h("span", { class: "row" }, inp("sfrom", e.season?.from, { placeholder: "10-26", style: "width:6em" }), "to", inp("sto", e.season?.to, { placeholder: "11-01", style: "width:6em" }))) : null,
      row("Rule", sel("type", Object.fromEntries((sq ? BINGO_SQUARE_TYPES : BINGO_MIDDLE_TYPES).map((t) => [t, t])), e.type)),
      row("Numbers", params),
      row("On", en),
    ].filter(Boolean);
    const msg = h("span", { class: "muted small" });
    const save = h("button", { onclick: async () => {
      let p;
      try { p = JSON.parse(params.value || "{}"); } catch { msg.textContent = "Numbers must be JSON, like {\"days\": 3}."; return; }
      const entry = sq
        ? { fam: f.fam.value, diff: f.diff.value, icon: f.icon.value.trim(), title: f.title.value, rule: f.rule.value, detail: f.detail.value, type: f.type.value, params: p, team: f.team.checked }
        : { group: f.group.value, icon: f.icon.value.trim(), name: f.name.value, rule: f.rule.value, detail: f.detail.value, type: f.type.value, params: p,
            goal: /^\d+$/.test(f.goal.value.trim()) ? Number(f.goal.value.trim()) : f.goal.value.trim(), unit: f.unit.value,
            ...(f.group.value === "season" ? { season: { from: f.sfrom.value.trim(), to: f.sto.value.trim() } } : {}) };
      const key = isNew ? id.value.trim() : item.id;
      if (!/^[a-z0-9]{1,12}$/.test(key)) { msg.textContent = "The id is 1 to 12 of a-z and 0-9."; return; }
      save.disabled = true;
      try {
        await api("PUT", `/admin/bingo/${key}`, { kind: item.kind, entry, enabled: en.checked });
        status.className = "status"; status.textContent = "Saved. It shows from next week’s card.";
        await load();
      } catch (err) { msg.textContent = errText(err.body?.error); save.disabled = false; }
    } }, "Save");
    return h("div", { class: "bedit" }, fields, h("div", { class: "row" }, save, h("button", { class: "quiet", onclick: () => draw() }, "Cancel"), msg));
  }
  function table(kind) {
    const items = data.pool.filter((p) => p.kind === kind);
    const order = kind === "square" ? Object.keys(BINGO_FAMS) : Object.keys(BINGO_GROUPS);
    items.sort((a, b) => order.indexOf(kind === "square" ? a.entry.fam : a.entry.group) - order.indexOf(kind === "square" ? b.entry.fam : b.entry.group)
      || (a.entry.diff || "").localeCompare(b.entry.diff || "") || a.id.localeCompare(b.id));
    const list = h("div", { class: "blist" });
    list.append(...items.map((item) => {
      const e = item.entry;
      const holder = h("div", { class: `bitem${item.enabled ? "" : " off"}` });
      const line = h("div", { class: "bline" },
        h("span", { class: "bic" }, e.icon),
        h("div", {}, h("b", {}, kind === "square" ? e.title : e.name), h("small", { class: "muted" }, ` ${e.rule}`),
          h("div", { class: "muted small" }, [kind === "square" ? `${BINGO_FAMS[e.fam]} · ${BINGO_DIFF[e.diff]}${e.team ? " · can be a team square" : ""}`
            : `${BINGO_GROUPS[e.group]} · goal ${e.goal}${e.season ? ` · ${e.season.from} to ${e.season.to}` : ""}`,
            `${e.type} ${JSON.stringify(e.params)}`, rateOf(item.id), item.enabled ? null : "off"].filter(Boolean).join(" · "))),
        h("button", { class: "linkish", onclick: () => holder.replaceChildren(editor(item, false)) }, "Edit"));
      holder.append(line);
      return holder;
    }));
    return list;
  }
  function draw() {
    const cur = data.cards.find((c) => c.wk === data.week);
    const st = cur?.stats;
    const cardView = cur ? h("div", { class: "bcard" }, [0, 1, 2, 3, 4, 5, 6, 7, 8].map((cell) => {
      if (cell === 4) return h("div", { class: "bcell mid" }, h("span", {}, cur.card.middle.icon), h("b", {}, cur.card.middle.name),
        h("small", {}, st && st.squads ? `${Math.round((100 * st.middle) / st.squads)}% unlocked` : cur.card.middle.rule));
      const i = [0, 1, 2, 3, null, 4, 5, 6, 7][cell], q = cur.card.squares[i];
      return h("div", { class: "bcell" }, h("span", {}, q.icon), h("b", {}, q.title),
        h("small", {}, [q.need !== 1 ? ({ half: "half of you", third: "a third of you", quarter: "a quarter of you" }[q.need] || `${q.need} of you`) : BINGO_DIFF[q.diff],
          st && st.squads ? `${Math.round((100 * st.squares[i].squads) / st.squads)}% done` : null].filter(Boolean).join(" · ")));
    })) : h("p", { class: "muted small" }, "No card yet this week.");
    const add = (kind) => h("button", { class: "quiet", onclick: (ev) => {
      const blank = kind === "square"
        ? { kind, enabled: true, entry: { fam: "wild", diff: "m", icon: "✨", title: "", rule: "", detail: "", type: "days", params: { days: 3 }, team: true } }
        : { kind, enabled: true, entry: { group: "crew", icon: "✨", name: "", rule: "", detail: "", type: "people", params: { key: "d" }, goal: 3, unit: "" } };
      ev.target.replaceWith(editor(blank, true));
    } }, kind === "square" ? "Add a square" : "Add a middle");
    box.replaceChildren(
      h("h4", {}, "Squad bingo", h("span", { class: "muted" }, st ? `${data.week} · ${st.players} playing in ${st.squads} squads · ${st.lines} with a line · ${st.whole} whole cards` : data.week)),
      cardView,
      h("small", { class: "muted" }, "Every squad plays this card. The counts are kept daily. Tune a square whose rate is far from its difficulty: easy ones should be done in most squads, hard ones in a few."),
      status,
      h("h3", {}, "Squares"), table("square"), add("square"),
      h("h3", {}, "The middle"), table("middle"), add("middle"),
      h("small", { class: "muted" }, "A card already drawn keeps what it was drawn with; an edit or a new entry shows from next week. A season’s middle comes first in any week its dates touch."));
  }
  async function load() {
    try { data = await api("GET", "/admin/bingo"); draw(); } catch { box.replaceChildren(h("h4", {}, "Squad bingo"), h("p", { class: "muted small" }, "Couldn’t load the pool.")); }
  }
  load();
  return box;
}

async function adminPage() {
  let range = 90;
  const [s, nl, out] = await Promise.all([api("GET", "/admin/stats"), api("GET", "/admin/notices?all=1"), api("GET", "/admin/library").catch(() => ({ plans: [] }))]);
  const tilesBox = h("div", { class: "atiles" });
  const rangeSeg = h("span", { class: "seg" });
  async function drawTiles() {
    rangeSeg.replaceChildren(...[30, 90, 365].map((d) => h("button", { class: range === d ? "on" : "", onclick: () => { range = d; drawTiles(); } }, d === 365 ? "A year" : `${d} days`)));
    let t = null;
    try { t = await api("GET", `/admin/trends?days=${range}`); } catch { t = null; }
    const ser = (k) => (t ? t.series[k] : []);
    const since = (k) => {
      const v = ser(k).filter((x) => x !== null && x !== undefined);
      if (v.length < 2) return "kept from today on";
      const d = v[v.length - 1] - v[0];
      return `${d >= 0 ? "+" : ""}${d.toLocaleString()} in ${ser(k).length - ser(k).findIndex((x) => x !== null && x !== undefined)} days`;
    };
    const tile = (label, value, key, note) => h("div", { class: "at" }, h("small", {}, label), h("b", {}, value),
      key ? sparkline(ser(key)) : h("span", { class: "spark" }), h("small", { class: "muted" }, note ?? (key ? since(key) : "")));
    const pct = s.accounts ? Math.round((100 * s.on3) / s.accounts) : 0;
    tilesBox.replaceChildren(
      tile("accounts", s.accounts.toLocaleString(), "accounts"),
      tile("on 3.x", h("span", {}, s.on3.toLocaleString(), h("small", { class: "muted" }, ` ${pct}%`)), "on3"),
      tile("seen today", s.seenDay.toLocaleString(), "seenDay"),
      tile("seen this week", s.seenWeek.toLocaleString(), "seenWeek"),
      tile("mutual friendships", s.mutualPairs.toLocaleString(), "mutualPairs"),
      tile("plans · following", `${s.plans.toLocaleString()} · ${s.follows.toLocaleString()}`, "follows"),
      tile("squads · in them", `${s.squads.toLocaleString()} · ${s.memberships.toLocaleString()}`, "memberships"),
      tile("tips on cards", s.tips.toLocaleString(), null, ""));
  }

  // sign-in codes, the last 7 days: counters only
  const c = s.codes;
  const codes = h("section", { class: "panel" }, h("h4", {}, "Sign-in codes", h("span", { class: "muted" }, "last 7 days")),
    hbars([["codes sent", c.sent], ["signed in", c.ok], ["wrong code tries", c.wrong], ["ran out of tries or time", c.out], ["held by the rate limit", c.limited]], (l, i) => i > 1),
    h("small", { class: "muted" }, c.sent ? `${Math.round((100 * c.ok) / c.sent)}% of codes end in a sign-in. Counters only: no address, no code.` : "Counters only: no address, no code."));

  // the library: what's taken out, to put back (Take out is on each card in the library)
  const libList = h("div", { class: "plans" });
  const drawLib = (plans) => libList.replaceChildren(...(plans.length ? plans.map((p) => {
    const back = h("button", { class: "quiet", onclick: async () => {
      back.disabled = true;
      try { await api("DELETE", `/admin/library/${p.id}`); drawLib((await api("GET", "/admin/library")).plans); } catch { back.disabled = false; back.textContent = "Try again"; }
    } }, "Put back");
    return h("div", { class: "plan-row" }, h("b", {}, p.name), back, h("small", {}, `${p.ownerName}’s · taken out: “${p.note}”`));
  }) : [h("p", { class: "muted small" }, "Nothing taken out.")]));
  drawLib(out.plans);
  const library = h("section", { class: "panel" }, h("h4", {}, "The library", h("span", { class: "muted" }, `${s.listed} listed · ${s.takenOut} taken out`)),
    libList, h("small", { class: "muted" }, "Take out is on each card in ", link("/library", "the library"), "; it asks for one line the author reads."));

  // notices: post one, and every recent one with what became of it
  const status = h("p", { class: "status", role: "status" });
  const text = h("input", { id: "ntext", maxlength: 200, style: "width:100%", placeholder: "Due Crew 3.5 is out: a library of plans." });
  const nlink = h("input", { id: "nlink", type: "url", style: "width:100%", placeholder: "https://duecrew.com (optional)" });
  const below = h("input", { id: "nbelow", style: "width:8em", placeholder: "3.5.0" });
  const days = h("input", { id: "ndays", type: "number", min: 1, max: 60, value: 14, style: "width:6em" });
  const count = h("small", { class: "muted" }, "0 / 200");
  text.addEventListener("input", () => { count.textContent = `${text.value.length} / 200`; });
  const form = h("div", { class: "stack", style: "max-width:600px", hidden: true },
    h("label", { for: "ntext" }, "Text"), text, count,
    h("label", { for: "nlink" }, "Link"), nlink,
    h("div", { class: "row" }, h("span", { class: "muted small" }, "Only to add-ons older than"), below, h("span", { class: "muted small" }, "for"), days, h("span", { class: "muted small" }, "days")),
    h("div", {}, h("button", { onclick: () => post() }, "Post notice")), status);
  const list = h("div", { class: "nlist" });
  const until = (t) => { const d = new Date(t * 1000); return `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}`; };
  const drawList = (notices) => list.replaceChildren(...(notices.length ? notices.map((n) => {
    const act = n.state === "showing"
      ? h("button", { class: "linkish", onclick: async () => { try { await api("DELETE", `/admin/notices/${n.id}`); drawList((await api("GET", "/admin/notices?all=1")).notices); } catch { /* next load */ } } }, "Take down")
      : h("button", { class: "linkish", onclick: () => { form.hidden = false; text.value = n.text; nlink.value = n.link || ""; below.value = n.below || ""; count.textContent = `${n.text.length} / 200`; text.focus(); } }, "Post again");
    return h("div", { class: "nrow" }, h("div", {}, h("b", {}, n.text),
      h("small", { class: "muted" }, [n.below ? `to add-ons before ${n.below}` : "everyone", n.state === "showing" ? `until ${until(n.until)}` : `from ${until(n.created_at)}`, n.link ? "with a link" : null].filter(Boolean).join(" · "))),
      h("span", { class: `state ${n.state.replace(" ", "")}` }, n.state), act);
  }) : [h("p", { class: "muted small" }, "No notices yet.")]));
  drawList(nl.notices);
  async function post() {
    if (!text.value.trim()) { status.className = "status bad"; status.textContent = "Write the notice first."; return; }
    status.className = "status"; status.textContent = "Posting…";
    try {
      await api("POST", "/admin/notices", { text: text.value, link: nlink.value.trim() || null, below: below.value.trim() || null, days: Number(days.value) || 14 });
      text.value = ""; nlink.value = ""; count.textContent = "0 / 200";
      status.textContent = "Posted. It shows at each board’s next refresh.";
      drawList((await api("GET", "/admin/notices?all=1")).notices);
    } catch (err) {
      status.className = "status bad";
      status.textContent = err.body?.error === "bad_link" ? "The link must start with https://."
        : err.body?.error === "bad_below" ? "The version looks like 3.2.1." : "That didn’t post. Try again.";
    }
  }
  const notices = h("section", { class: "panel" }, h("h4", {}, "Notices", h("button", { class: "linkish", onclick: () => { form.hidden = !form.hidden; } }, "New notice")),
    h("p", { class: "muted small" }, "One line at the top of everyone’s board in Anki (3.2.1 and later) until they dismiss it. The newest one shows."),
    form, list);

  const versions = h("section", { class: "panel" }, h("h4", {}, "Versions", h("span", { class: "muted" }, "accounts by the add-on they last used")),
    hbars(s.versions, (label) => !/^3\./.test(label)));

  // The admin: a sidebar of pages, one set of gaps
  const nav = {};
  const people = peoplePanel(nav);
  const squads = squadPanel(nav);
  const today = h("div", { class: "apage" },
    h("div", { class: "row", style: "justify-content:space-between" }, h("h2", {}, "Today"), rangeSeg),
    tilesBox, needsYou(s, (p, uid) => (uid ? nav.person(uid) : show(p))), versions);
  const pages = {
    today: ["Today", today],
    people: ["People", h("div", { class: "apage" }, people.el)],
    squads: ["Squads", h("div", { class: "apage" }, squads.el)],
    plans: ["Plans & library", h("div", { class: "apage" }, library)],
    inbox: ["Inbox", h("div", { class: "apage" }, fieldPanel(), usePanel(), reportsPanel(nav), feedbackPanel(nav))],  // 3.9.9: In the field, on top
    notices: ["Notices", h("div", { class: "apage" }, notices)],
    bingo: ["Bingo", h("div", { class: "apage" }, bingoPanel())],
    system: ["System", h("div", { class: "apage" }, h("div", { class: "agrid3" }, codes))],
    log: ["Audit log", h("div", { class: "apage" }, auditPanel(nav))],
  };
  const side = h("nav", { class: "aside", "aria-label": "Admin" });
  function show(key) {
    if (!pages[key]) key = "today";
    for (const [k, [, el]] of Object.entries(pages)) el.hidden = k !== key;
    side.replaceChildren(...Object.entries(pages).map(([k, [label]]) =>
      h("button", { class: k === key ? "on" : "", "aria-current": k === key ? "page" : null, onclick: () => show(k) },
        label, k === "inbox" && (s.feedbackOpen || s.reportsOpen) ? h("i", { class: "ct" }, String((s.feedbackOpen || 0) + (s.reportsOpen || 0))) : null)));
    history.replaceState(null, "", key === "today" ? "/admin" : `/admin?p=${key}`);
    window.scrollTo(0, 0);
  }
  nav.person = (uid) => { show("people"); people.open(uid); };
  nav.squad = (id) => { show("squads"); squads.open(id); };
  page(h("h1", {}, "Admin"),
    h("p", { class: "muted" }, "Counts, and one account or squad at a time when you look one up. Never how anyone studies."),
    h("div", { class: "ashell" }, side, h("div", { class: "amain" }, ...Object.values(pages).map(([, el]) => el))));
  show(new URLSearchParams(location.search).get("p") || "today");
  $app().classList.add("wide");
  await drawTiles();
}

/** 3.6.5, P6: Send feedback. The page it came from rides along; the
 *  admin sees the name and can write back by mail, never the address. */
function feedbackPage() {
  const from = (new URLSearchParams(location.search).get("from") || "").replace(/[^A-Za-z0-9/_-]/g, "").slice(0, 80);
  const box = h("textarea", { rows: 7, maxlength: 2000, "aria-label": "Your feedback", placeholder: "What’s working, what isn’t, what you’d add…", style: "font-family:inherit;font-size:15px" });
  const status = h("p", { class: "status", role: "status" });
  const send = h("button", { onclick: async () => {
    const text = box.value.trim();
    if (!text) { status.className = "status bad"; status.textContent = "Write something first."; return; }
    send.disabled = true; status.className = "status"; status.textContent = "Sending…";
    try {
      await api("POST", "/feedback", { text, ver: `duecrew.com${from ? ` ${from}` : ""}` });
      form.replaceChildren(h("p", { class: "status" }, "Sent. Thanks!"), h("button", { class: "ghost", onclick: () => go(`/feedback${from ? `?from=${encodeURIComponent(from)}` : ""}`) }, "Send another"));
      return;
    } catch (err) {
      status.className = "status bad";
      status.textContent = err.status === 429 ? "That’s five today. Send more tomorrow." : "That didn’t send. Try again.";
    }
    send.disabled = false;
  } }, "Send");
  const form = h("div", { class: "stack" }, box, h("div", { class: "row" }, send, h("span", { class: "muted small" }, from ? `Sent with the page you were on (${from}).` : "")), status);
  page(phead("Send feedback", "What’s working, what isn’t, what you’d add. Every one is read, with your name, and we can write back to your email. Nobody else sees it."), form);
  reading();
}

/** 3.9.9, Know when it breaks: what went wrong in the add-on yesterday, by
 *  code (never by content, never by person): each code's count, how many
 *  people sent it and from which versions, most first; and a line for the
 *  codes new since the day before. A day's counts come with each install's
 *  first sync after that day ends; kept 30 days. */
function fieldPanel() {
  const head = (note) => h("h4", {}, "In the field, yesterday", h("span", { class: "muted" }, note));
  const box = h("section", { class: "panel" }, head("loading…"));
  const day = (iso) => { const d = new Date(`${iso}T00:00:00Z`); return `${DAYS[d.getUTCDay()]} ${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`; };
  async function load() {
    let r;
    try { r = await api("GET", "/admin/field"); } catch { box.replaceChildren(head(""), h("p", { class: "status bad" }, "Couldn’t load the counts.")); return; }
    const fresh = !r.rows.length ? null
      : !r.beforeCodes ? h("p", { class: "muted small" }, `Nothing came in for ${day(r.before)}, so nothing to compare with.`)
      : r.new.length ? h("p", { class: "small" }, h("b", {}, `New since ${day(r.before)}: `), r.new.join(" · "))
      : h("p", { class: "muted small" }, `Nothing new since ${day(r.before)}.`);
    const n = (v) => h("span", { class: "n" }, v.toLocaleString());
    box.replaceChildren(...[head(`${day(r.day)}${r.rows.length ? ` · ${r.rows.length} code${r.rows.length === 1 ? "" : "s"}` : ""}`),
      r.rows.length
        ? h("div", { class: "field" },
          h("span", { class: "hd" }, "Code"), h("span", { class: "hd n" }, "Times"),
          h("span", { class: "hd n" }, "People"), h("span", { class: "hd ver" }, "Versions"),
          r.rows.flatMap((x) => [
            h("code", { class: r.new.includes(x.code) ? "new" : "" }, x.code), n(x.n), n(x.people),
            h("span", { class: "muted ver" }, x.versions.join(", "))]))
        : h("p", { class: "muted small" }, "Nothing went wrong, or nothing has come in yet."),
      fresh,
      h("small", { class: "muted" }, "Codes and counts only: no names, no cards. People: how many sent that code. Kept 30 days.")]
      .filter(Boolean));
  }
  load();
  return box;
}

/** 3.11.8: what gets used, four weeks together (GET /admin/use): of the days people had the board up, how many had
 *  each part in them, what was done apart from tabs that were only opened (see.plans), and, for the parts a person
 *  sets up, how many of everyone here this week have. The day's list this took the place of (in In the field) had
 *  about 20 people in it, too few to say anything. */
function usePanel() {
  const head = (note) => h("h4", {}, "What gets used", h("span", { class: "muted" }, note));
  const box = h("section", { class: "panel" }, head("loading…"));
  const pct = (a, b) => (b ? Math.min(100, Math.round(100 * a / b)) : 0);
  async function load() {
    let r;
    try { r = await api("GET", "/admin/use"); } catch { box.replaceChildren(head(""), h("p", { class: "status bad" }, "Couldn’t load what gets used.")); return; }
    const table = (title, rows, setUp) => !rows.length ? null : h("div", { class: "used" }, h("h4", {}, title),
      h("div", { class: "field" },
        h("span", { class: "hd" }, "Part"), h("span", { class: "hd n" }, "Days"), h("span", { class: "hd n" }, "Share"),
        h("span", { class: "hd ver" }, setUp ? "Have it set up" : ""),
        rows.flatMap((x) => [h("code", {}, x.name), h("span", { class: "n" }, x.people.toLocaleString()),
          h("span", { class: "n" }, `${pct(x.people, r.board)}%`),
          h("span", { class: "muted ver" }, setUp && x.has !== undefined ? `${x.has} of ${r.active}` : "")])));
    const did = r.parts.filter((x) => !x.part.startsWith("see.")).map((x) => ({ name: x.part, people: x.people, has: r.has[x.part] }));
    const had = new Set(did.map((x) => x.name));
    for (const [name, has] of Object.entries(r.has)) if (!had.has(name)) did.push({ name, people: 0, has });
    const saw = r.parts.filter((x) => x.part.startsWith("see.")).map((x) => ({ name: x.part.slice(4), people: x.people }));
    box.replaceChildren(...[head(`last ${r.days} days · ${r.board.toLocaleString()} days with the board up`),
      r.board ? null : h("p", { class: "muted small" }, "Nothing yet: these come from 3.11.8 on, a day’s with the first sync after it ends."),
      table("Done there", did, true), table("Tabs opened", saw, false),
      h("small", { class: "muted" }, `Days: a part counts once a day a person. Only from people who’ve put the note about it away, with the switch on: ${r.told} of the ${r.active} here this week. Set up is everyone’s.`)]
      .filter(Boolean));
  }
  load();
  return box;
}

/** 3.8.1 (the audit): reports, kept for the admin (they used to go only by
 *  mail). Newest first: who reported whom or which plan, why, the note, what
 *  came with it; each person's account a click away. Kept 180 days. */
function reportsPanel(nav) {
  let state = "new";
  const list = h("div", { class: "fb" });
  const seg = h("span", { class: "seg" });
  const ago = (t) => new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  const WHY = { cheers: "Unwanted cheers or knocks", name: "Their name or emoji", other: "Something else",
                spam: "Not a study plan", copied: "Copied without credit" };
  const who = (p) => [p.emoji ? `${p.emoji} ` : "", h("b", {}, p.name)];
  async function draw() {
    let r;
    try { r = await api("GET", `/admin/reports?state=${state}`); } catch { list.replaceChildren(h("p", { class: "status bad" }, "Couldn’t load reports.")); return; }
    seg.replaceChildren(...[["new", `New · ${r.open}`], ["done", "Done"], ["all", "All"]].map(([k, t]) =>
      h("button", { class: state === k ? "on" : "", "aria-pressed": String(state === k), onclick: () => { state = k; draw(); } }, t)));
    if (!r.reports.length) { list.replaceChildren(h("p", { class: "muted small" }, state === "new" ? "Nothing new." : "None.")); return; }
    list.replaceChildren(...r.reports.map((x) => h("div", { class: `item${x.done ? "" : " new"}` },
      h("span", {}, who(x.by), " reported ", x.kind === "plan" ? [h("b", {}, x.target.name), " (a plan)"] : who(x.target), ": ", WHY[x.reason] || x.reason),
      x.note ? h("span", { style: "white-space:pre-wrap" }, `“${x.note}”`) : null,
      x.detail ? h("small", { class: "muted" }, x.kind === "plan" ? x.detail : `Their last cheer: ${x.detail}`) : null,
      h("div", { class: "meta" }, h("span", {}, ago(x.at))),
      h("div", { class: "acts" },
        h("button", { class: "linkish", onclick: async () => { await api("PATCH", `/admin/reports/${x.id}`, { done: !x.done }).catch(() => null); draw(); } }, x.done ? "Mark new" : "Mark done"),
        x.kind === "person" ? h("button", { class: "linkish", onclick: () => nav.person(x.target.uid) }, `${x.target.name}’s account`) : null,
        x.kind === "plan" && x.target.code ? link(`/p/${x.target.code}`, "The plan") : null,
        h("button", { class: "linkish", onclick: () => nav.person(x.by.uid) }, "Reporter"),
        h("button", { class: "linkish", onclick: async () => { await api("DELETE", `/admin/reports/${x.id}`).catch(() => null); draw(); } }, "Delete")))));
  }
  draw();
  return h("section", { class: "panel" }, h("h4", {}, "Reports", seg), list);
}

/** 3.6.5, P6: the admin's Feedback: newest first, Reply by mail from Due
 *  Crew (the address is never shown), Done, and the sender's account. */
function feedbackPanel(nav) {
  let state = "new";
  const list = h("div", { class: "fb" });
  const seg = h("span", { class: "seg" });
  const ago = (t) => new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  async function draw() {
    let r;
    try { r = await api("GET", `/admin/feedback?state=${state}`); } catch { list.replaceChildren(h("p", { class: "status bad" }, "Couldn’t load feedback.")); return; }
    seg.replaceChildren(...[["new", `New · ${r.open}`], ["done", "Done"], ["all", "All"]].map(([k, t]) =>
      h("button", { class: state === k ? "on" : "", "aria-pressed": String(state === k), onclick: () => { state = k; draw(); } }, t)));
    if (!r.feedback.length) { list.replaceChildren(h("p", { class: "muted small" }, state === "new" ? "Nothing new." : "None.")); return; }
    list.replaceChildren(...r.feedback.map((f) => {
      const replyBox = h("div", { class: "stack", hidden: true });
      const ta = h("textarea", { rows: 3, maxlength: 2000, "aria-label": `Reply to ${f.name}` });
      const st = h("span", { class: "muted small", role: "status" });
      replyBox.append(ta, h("div", { class: "row" }, h("button", { onclick: async (e) => {
        if (!ta.value.trim()) return;
        e.target.disabled = true; st.textContent = "Sending…";
        try { await api("POST", `/admin/feedback/${f.id}/reply`, { text: ta.value }); st.textContent = "Sent."; setTimeout(draw, 800); }
        catch { st.textContent = "That didn’t send."; e.target.disabled = false; }
      } }, "Send reply"), st), h("small", { class: "muted" }, "It goes from Due Crew to their email, with what they wrote quoted."));
      return h("div", { class: `item${f.done ? "" : " new"}` },
        h("span", { style: "white-space:pre-wrap" }, f.text),
        h("div", { class: "meta" }, h("span", {}, f.emoji ? `${f.emoji} ` : "", h("b", {}, f.name)), f.ver ? h("span", {}, f.ver) : null,
          h("span", {}, ago(f.at)), f.replied ? h("span", {}, "replied") : null),
        h("div", { class: "acts" },
          h("button", { class: "linkish", onclick: () => { replyBox.hidden = !replyBox.hidden; if (!replyBox.hidden) ta.focus(); } }, "Reply…"),
          h("button", { class: "linkish", onclick: async () => { await api("PATCH", `/admin/feedback/${f.id}`, { done: !f.done }).catch(() => null); draw(); } }, f.done ? "Mark new" : "Mark done"),
          h("button", { class: "linkish", onclick: () => nav.person(f.uid) }, "Account")),
        replyBox);
    }));
  }
  draw();
  return h("section", { class: "panel" }, h("h4", {}, "Feedback", seg), list);
}

async function route() {
  here = location.pathname + location.search;
  window.onbeforeunload = null;  // the builder sets it again when it opens
  if (typeof PlanFace === "object") PlanFace.stop();  // off a plan page: its keys and clicks stop
  const path = location.pathname.replace(/\/+$/, "") || "/";
  try {
    if (path === "/sign-in") return signIn();
    // Your plans: the add-on's plan page (planface.js); the expired link's words are newPlan's
    if (path === "/plans/new") return me && typeof PlanFace === "object" ? await PlanFace.newPlan() : await newPlan();
    let m;
    if ((m = /^\/p\/([A-Za-z0-9]{1,16})$/.exec(path))) return await codePage(m[1].toUpperCase());
    if ((m = /^\/i\/([A-Za-z0-9]{1,12})$/.exec(path))) return await invitePage(m[1].toUpperCase());
    if (!me) return needSignIn();
    if (path === "/plans") return await plansList();
    if (path === "/library") return await libraryPage();
    if (path === "/home" || path === "/") return await home();
    if (path === "/log") return await logPage();
    if (path === "/admin") return await adminPage();
    if (path === "/account") return account();
    if (path === "/feedback") return feedbackPage();
    // an author's plan on the shared plan page; anyone else's on its own page (builder.js), as before;
    // ?page: its own page for its authors too (its followers' progress, the poster, the calendar menu)
    if ((m = /^\/plans\/([a-z0-9]{16})(?:\/edit)?$/.exec(path))) {
      return await (typeof PlanFace === "object" && !new URLSearchParams(location.search).has("page") ? PlanFace.open(m[1]) : builder(m[1]));
    }
    page(h("h1", {}, "Not here"), link("/plans", "Your plans"));
  } catch (err) {
    if (err.status === 401) { me = null; renderNav(); return needSignIn(); }
    if (!err.status) console.error(err);  // the page's own error, for the console (an API's says itself)
    page(h("h1", {}, err.status === 404 ? "Not found" : "Something went wrong"),
      h("p", { class: "muted" }, err.status === 404 ? "It may have been deleted, or it isn’t yours to see." : "Try again in a moment."));
  }
}

/** A link from Anki carries a one-time sign-in token after the # (never
 *  sent to any server log): any page trades it for a session first, and
 *  it leaves the address bar at once. */
async function start() {
  const token = /^#([A-Za-z0-9_-]{43})$/.exec(location.hash);
  if (token) history.replaceState(null, "", location.pathname + location.search);
  await whoami();
  // signed in already: the session here stands. A link someone else made
  // can't swap this browser onto their account (a login CSRF).
  if (token && !me) {
    try { await api("POST", "/auth/link/redeem", { token: token[1] }); await whoami(); }
    catch { /* expired or used */ }
  }
  await route();
}

start();

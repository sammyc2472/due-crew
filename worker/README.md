# Due Crew API (3.0)

One Cloudflare Worker with D1 underneath, served at `https://api.duecrew.com`.
Every consent rule lives in this code.
JSON in and out. Errors are `{error: "<code>"}` with a status, and 429s also
carry `retryAfter` (seconds) and a `retry-after` header. `GET /board` and
`POST /sync` take 60 a minute each from one sign-in (429 `slow_down`, 60 s),
counted by Cloudflare's rate limiter (`OFTEN` in `wrangler.toml`) before the
database is asked.

```
npm ci
npx vitest run      # real workerd, local D1, migrations applied per test
npx tsc --noEmit
npx wrangler dev    # local; with DEV_MAIL_LOG=1 in .dev.vars and no mail, codes are logged, not sent
```

**Trips.** Each `await` on the database is a wait of its own, and those waits are nearly all of a request's
time. A question that needs no other's answer is a `Query` (`src/util.ts`: its statements, and how to read
their rows) and goes with the rest in one `together(...)`; writes gather and go together at the end.
`test/trips.test.ts` counts the waits of a refresh and a sync, and fails when one is added. The Worker runs
beside the database (`[placement]` in `wrangler.toml`).

## Endpoints

Everything takes `Authorization: Bearer <token>` (or the site's session
cookie) except these, which need no sign-in: `GET /version`,
`POST /auth/code`, `POST /auth/verify`, `POST /auth/link/redeem`,
`GET /auth/gone`, `POST /links/email`, `GET /plans/ics`,
`GET /plans/public` and `GET /invites/{code}`.

### Sign-in and account

| | |
|---|---|
| `GET /version` | `{api, minClient}`, no auth. Replaces the rules-marker probe. |
| `POST /auth/code {email}` | Sends a code: six digits, ten minutes, plain text, no links. The answer is the same whether or not the address has an account. |
| `POST /auth/verify {email, code, device}` | `{token, uid, new, name}`. An unknown address becomes a new account (ULID uid); `new` says to ask for a name. |
| `GET /auth/me` | `{uid, email, name, emoji, accent, rollover?}` (3.5.0: the accent from my settings, else green; the site wears it. 3.8.0: `rollover`, the hour my Anki's day starts, once an add-on has synced it; the site's day follows it). |
| `POST /auth/signout`, `POST /auth/signout-all` | This session; every session of mine. |
| `POST /links/email {email, path}` | The site's "Email it" on a phone: one fixed message with `https://duecrew.com{path}`, where `path` is `/`, `/p/CODE` or `/i/CODE`. Only with `x-due-crew`; 5 an hour an address, 3 a day to one inbox. |
| `GET /account/data` | 3.7.1, D2: everything kept about me as one JSON file (profile, settings, week, decks, heatmap, log, cheers counted, crew by name, squad rows, plans made and followed, notes, tips, cards I have down, feedback, sign-ins; never a token or anyone else's email). 10 a day. |
| `DELETE /account/todos` | 3.7.1, D2: my Due to-dos and ticks, under a fresh save time; each add-on takes it at its next refresh (`settingsAt`). |
| `DELETE /log` | 3.7.1, D2: my log and my cheers counted. Days older than 8 days before the delete are never taken again (`cut`, first in the log's JSON), and every sync reply says `logCut` so the add-on's history import stops. |
| `DELETE /account` | Everything of mine, in one transaction. A squad I founded passes to its longest-standing member, or goes if I was the last one in it. |

**Sign-in details**
- Codes and tokens are stored as SHA-256 hashes; tokens are 32 random bytes, base64url.
- A code works once, and dies after 5 wrong tries.
- **Limits.** An address from one IP comes first, so someone who knows my
  address can't use up my codes or lock me out from where they are:
  - codes: 5 an hour and 8 a day to an address from one IP; 10 an hour and
    20 a day to an address from anywhere; 20 an hour from one IP;
  - 60 verifies an hour per IP;
  - the sixth wrong code in an hour locks the address from that IP; 20 wrong
    in a day, from anywhere, lock it for the day.
- **Other sites:** a request that changes anything (a POST, PUT, PATCH or
  DELETE, sign-in included) is refused (`403 csrf`) when its `Origin` is a
  page that isn't duecrew.com's. The add-on sends no `Origin`.
- **Sessions:** `last_used` is written at most daily, and a session idle for 180 days ends.
- Emails, codes and tokens are never logged.

### A refresh and a sync

| | |
|---|---|
| `GET /board[?decks=1][&keep=1]` | `{me: {uid, name, emoji, code, week, updatedAt}, friends: [...], cheers: [...], knocks: [...], decks?, settingsAt}`. `settingsAt` (3.7.1) is when my settings were last saved: an add-on pulls a save it hasn't seen. `errs: true` (3.9.9): a sync may carry error counts. One request is a whole refresh. A friend who added me back comes with `week` and `updatedAt`, and (3.8.1) `accent` when their settings hold one of ours (their Pip wears it in a study room; otherwise no `accent`); one who hasn't is `{uid, name, emoji, mutual: false}`. Cheers come from mutual friends only, and each is deleted as it's read, except with `keep=1` (3.2, the site's home: it shows them and leaves them for Anki). |
| `POST /sync` | `{profile?, week?, decks?, heatmap?, squads?: {row, ids}, settings?, plans?, knows?, stuck?, due?, log?, errs?}` → `{ok, gone, wrote, cards?}`. Every part is validated before anything is written, and a part the server already holds verbatim isn't written again. `heatmap: null` takes the heatmap down. Squad rows are UPDATEs only; `gone` lists the squads I'm no longer in. 3.2: `knows: {reset?, add, del}` (note guids I have down, in decks I share; at most 2,000 of each, 100,000 kept a person), `stuck: [guid]` (at most 300; answered in `cards: {guid: {knows: [uid], tips: [{from, text, at, helped}]}}`, mutual friends only, and nothing about the question is kept), 3.9.0: `due: [guid]` (the cards due today in decks I share, at most 1,000, sent by the day's first sync; answered in the same `cards`, the same way), `log: {days: {date: [minutes, reviews, new, retention]}}` (merged, 15 years kept since 3.7.1, mine only; the reply's `logAll` lets the add-on's history import move on). 3.9.9 (`field.ts`, migration 0030): `errs: {days: {"2026-11-07": {code: n}}, v: "3.9.9"}`, what went wrong in the add-on by code (`[a-z0-9_.:-]`, at most 80; never content), a finished day's counts once, with the first sync after it: at most 7 days, 50 codes a day, each count 1 to 9,999, else `bad_errs`. Only the days in the sender's last 7 (their Anki day) are kept; each code adds its count and one person to `field_errs (day, version, code, n, people)`, no uid, kept 30 days (housekeeping). An add-on sends `errs` only after `GET /board` has said `errs: true`: a Worker from before turns the whole sync away (`bad_sync`). |
| `PUT /hooks {guid, text}` | 3.9.11: my own hook on a card (the line that made it click), kept as my tip on it: mutual friends stuck on the card read it with their sync. No text takes it down. `GET /board` (not `keep=1`) then carries `thanks: [{guid, by}]`, each "This helped" on a hook of mine once. |
| `POST /tips/helped {guid, from, helped?}` | 3.2: "This helped" on a mutual friend's tip. It orders tips (the most helpful first); nobody sees a count. |
| `GET /log` | 3.2: my log, for the site, and since 3.7.1 `cheers: {year: n}` (cheers my crew sent me, a sender once a day, tips not counted). Mine only. `?summary=1`: how many days and the first; `?cheers=1` (3.8.0, the add-on's year and all-time pictures): `{cheers}` alone. |
| `GET` / `POST /admin/notices {text, link?, below?, days?}`, `DELETE /admin/notices/{id}` | 3.2.1: the admin's notice (at most 200 characters, an https link, only to add-ons older than `below`, 14 days unless said). `GET /board` carries the newest live one for the asking add-on's version as `notice: {id, text, link}`. |
| `GET /admin/stats` | 3.2: counts only (accounts, on 3.x, seen, friendships, squads, plans, tips, versions), for the admin (`ADMINS` in wrangler.toml, and the `ADMIN_UIDS` secret); 404 for everyone else. `GET /auth/me` says `admin: true` for them. |
| `GET /admin/people?q=` | The admin's account lookup: an exact email, uid or friend code, or up to 10 whose name starts with `q` (3+ characters), emails partly hidden; a squad's code gives `squad`. `GET /admin/people/{uid}`: one account (name, emoji, email, code, joined, last seen, version, tz, how many places signed in, squads with ids, plans made and followed, counts of crew, added-not-back and muted, the per-address sign-in limits, a pending email change, the admin's note and what the admin did there). Never their week, days, heatmap, decks, log, plan progress, settings, or who their crew are. `POST /admin/people/{uid}/signout` ends their sessions; `DELETE /admin/people/{uid} {email}` deletes the account as their own Delete does, with their email typed as confirmation (never the admin's own). 404 for everyone else. |
| `POST /admin/people/{uid}/code` | Sign-in help: a fresh code to their address past the limits, for someone at the code box; the admin never sees it. `POST /admin/people/{uid}/limits` clears the per-address code and wrong-code counts and any half-used code. `PUT /admin/people/{uid}/email {email}` starts moving the account (both addresses told); it moves at the first code sign-in at the new address within 7 days (`email_changes`), `DELETE` stops it. `PUT /admin/people/{uid}/note {text}` is the admin's own note (2,000 characters; empty takes it off). |
| `GET /auth/places` | Where I'm signed in, as counts: `{computers, browsers}` (S6, the site's Account). |
| `GET /auth/gone?uid=` | Signed out ("The next round", Q4): was this account deleted for being quiet? `{gone, after}`; the server keeps only a hash of such uids, a year. The daily job (`quiet.ts`) trims after 6 months without activity (shared decks, heatmap, plan trees, cards known: what a sync rebuilds) and deletes after 12 (24 when paused), 50 a day; a plan someone follows passes to its first co-author or stays ownerless ("a former member"). `GET /admin/stats` carries `housekeeping {folded, quiet, dueSoon}`. |
| `GET /admin/people/{uid}/crew` | An account's crew ("The next round", F1): everyone on either side of a friendship with them, by name and emoji, with when each side added the other (`mine`, `theirs`). Never how anyone studies. Each look goes in the audit log. `DELETE /admin/people/{uid}/crew/{other}?side=mine\|theirs` takes away one side on their request (F3): `mine` is what their own Remove does, `theirs` takes them off the other person's list. Never adds anyone; they get one email. |
| `GET /admin/actions[?before=id]` | The audit log (A5): everything done from the admin's page, 100 a page, names looked up as it's read; kept a year. Never an email, a code or a token. |
| `GET /admin/squads/{id}` | One squad (A4): name, founder, open, made, members by name and emoji (never their numbers), how many removed, and what the admin did there. `PATCH {open?, name?, founder?}` as its founder would (a founder must already be in it); `POST .../code` a new code, in the answer once and the founder's email, the old one opening nothing (`squad_codes`, the id unchanged); `POST .../remove/{uid} {why?}` removes and blocks (never the founder); `DELETE {name}` the squad, its name typed out. The founder is emailed for each. |
| `GET /decks` | Shared-deck progress: mine and my mutual friends'. |
| `GET /heatmap/{uid}` | Mine or a mutual friend's; `{counts: null}` when they don't share one. |
| `GET` / `PUT /settings` | `{v, at, settings, rev}`, mine only, up to 64 KB (Due's own to-dos ride it). 3.8.1 (migration 0028): each save that writes moves `rev`. A PUT with `base` (the rev it started from) is written only if nobody saved since, else 409 `conflict` with the current `{v, at, settings, rev}` for the client to merge and save over; the same doc again is no conflict. Without `base` (older add-ons, a sync's `settings`) the save wins as before. Answers `{ok, rev}`. |

**The week doc** is 2.9's `shared/week`:
- `{v, days: {label: {studied, reviews, studyTimeMs, accuracy, streak, newCards, status}}, paused, examDate, awayFrom, awayTo, liveUntil, tricky, room}`.
- At most 9 days.
- 3.11.0: a flag may carry `to` (one uid): the board hands it to that person alone, as `mine: true`. 3.11.3: or `sq` (one squad of mine, never with `to`): handed to that squad's members, who only get my week as mutual friends. `/board` says `askTo` (how many asks stay open) and `askSq: true`; its day's-first `squads[]` carry `crew`, the members who are my mutual friends.
- 3.11.3: a tip is at most 400 characters (`TIP_MAX`), one run of words: `PUT /hooks {guid, text}` and a cheer with a `guid` (its `note`). A cheer without one keeps its 80. `/board` says `tipMax`.
- A flagged card (`tricky`) is `{guid, deck, at}`. Any `text` is dropped on the way in; crewmates read the text from their own copy of the note.
- A flag with a tip still waiting for me is dropped on the way in, so a sync before I've read the tip doesn't put it back up.
- 3.2: a flag may carry `q`, my one line asking whoever has the card down (an ask). `recap: {name, n, day}` is my last plan week done. Neither goes to anyone else.

### People

| | |
|---|---|
| `GET /users/{uid}` | `{uid, name, emoji}`, and nothing more, and since 3.7.1 (D5) only to someone connected: a crew edge or a knock either way, or a squad or a plan in common. Anyone else gets `404 no_user`, as for no such account. |
| `PUT /friends/{uid}` | Add someone (an add-back, a knock's Add). Clears their knock. `{uid, name, emoji, mutual}`. |
| `DELETE /friends/{uid}` | Their reads of my numbers end with this request. |
| `POST /codes` | A new friend code; the old one stops working, and so do my invite links. 20 a day. |
| `GET /codes/{code}` | Whose code it is, before adding: `{uid, name, emoji, mine, added}`. Adds nobody; shares the add's 30 an hour. |
| `POST /invites` | 3.5.0: a one-time invite, `{code, expiresAt}`: 10 characters, returned once and kept as a hash; 14 days; 20 a day. A new friend code ends all of mine. |
| `GET /invites/{code}` | Signed out (the `/i/CODE` page): `{kind, name, emoji, state}` for an invite (`ok`, `used`, `expired`) or a friend code (`kind: "code"`). 300 an hour an address. |
| `POST /invites/{code}/redeem` | The first use within 14 days: I'm crew with its maker at once, both edges, knocks between us cleared. After that (used, or old) it works as their friend code: I add them and they're knocked (`{mutual, knocked}`). 400 `own_code`. The same person again writes nothing. Shares the add's 30 an hour; rows are kept a year. |
| `POST /codes/{code}/add` | Add the code's owner, and knock them unless they already added me. 30 tries an hour. |
| `POST /cheers/{to} {emoji, note?, luck?, guid?, doodle?}` | Only to someone who added me. 3.9.1: `doodle` is a drawing, `{k: "draw", s: [[pen 0-15, x, y, ...], ...]}` (pen: bit 0 thick, `pen >> 1` the colour: 0 the sender's accent, 1 black, 2-7 the six accents in `shapes.DOODLE_INKS` order) in whole points on the 300 x 170 pad (200 strokes, 2,000 points at most), or a sign, `{k: "sign", t}` (one line, 24 at most); kept as canonical JSON (migration 0029), on a plain cheer only (never with `luck` or `guid`), and it goes with the cheer: the next one without takes it away. `GET /board` returns it on the cheer. 3.8.1: from someone they muted (the `muted` list in their settings) it reads as sent and goes nowhere; one waiting from before the mute is dropped as read, on `GET /board` and the site's `keep=1` alike. One per sender; it overwrites the last. A cheer with a `guid` (a tip) from a mutual friend takes that flag off the recipient's week, for the whole crew (3.0.1). 3.2: a tip with words is also kept on its card (`tips`), one per author per card (5,000 a person), for mutual friends stuck on it. |
| `GET /knocks`, `DELETE /knocks/{from}` | Mine. Names come from profiles, never the knock. |
| `POST /knocks/{to} {squad}` | Only between two members of that squad. 3.8.1: 60 an hour a sender (429); one a day a pair, so a knock dismissed isn't back within the day; never from someone the recipient muted (both read as sent). A knock from someone muted isn't listed, and is again after an unmute. Adding by code or a used invite knocks nobody who muted me. |
| `GET /admin/field[?day=]` | 3.9.9, Know when it breaks: a day of `field_errs` (yesterday's, UTC, unless asked): `{day, before, beforeCodes, rows: [{code, n, people, versions}], new}`, most first (500 at most), `new` the codes that day has and the day before hadn't; the admin's Inbox shows it as In the field, yesterday. What gets used isn't in it (3.11.8: `/admin/use`). 404 for everyone else. |
| `GET /admin/use` | 3.11.8: what gets used, the last 28 whole days together: `{from, to, days, active, told, has, board, parts: [{part, people}]}`. `parts` are person-days (a person once a day a part, the add-on's `uses.py`) of `board`, from those told with the switch on (`told` of `active`, seen this week); `has` counts who has each thing set up, of everyone active. Counts only. 404 for everyone else. |
| `POST /reports {uid, reason, note?}` | `reason` is `cheers`, `name` or `other`; `note` at most 500. 3.8.1: kept for the admin's Inbox (`reports`, migration 0027: who, whom, the reason, the note, their cheer to me if one is still unread), and mailed to `REPORT_TO` when it's set; a mail that fails doesn't fail the report. Never the reporter's email. Kept 180 days; gone with either account; in the reporter's `GET /account/data` (`reportsYouMade`, without whom). 10 an hour. Muting is the reporter's own setting (the client mutes as it reports, and the server honours it); nobody is told. `GET /admin/reports?state=new\|done\|all` (newest first, 100, both names and emoji as they are now, `open`), `PATCH /admin/reports/{id} {done}`, `DELETE /admin/reports/{id}`; `GET /admin/stats` carries `reportsOpen`. 404 for everyone else. |
| `POST /feedback {text, ver?}` | 3.6.5, P6: feedback for the admin's page (3.10.1: and a copy mailed to `FEEDBACK_TO`, with the sender's name, never their address). `text` 1–2,000 characters, `ver` one line of at most 120 (the add-on's and Anki's versions, or the site page it came from). 5 a day a person (429 `too_many`). Kept a year (housekeeping) and deleted with the account. `GET /admin/feedback?state=new\|done\|all` (newest first, 100, with each sender's name and emoji, never an email, and `open`, the count not done), `PATCH /admin/feedback/{id} {done}`, `DELETE /admin/feedback/{id}`, `POST /admin/feedback/{id}/reply {text}` (mailed from Due Crew to the sender with what they wrote quoted, as "Sam from Due Crew", Reply-To `FEEDBACK_REPLY_TO`, the maintainer's mailbox; marks it replied and done). 404 for everyone else. |

### Plans (3.1)

`docs/plans.md` is how plans work now (the doc and a date's fields, who
writes each, the limits, a follow, the morning); `docs/plans-design.md`
has the 3.1–3.5 reasoning. The paragraphs below are the API, by version. `GET /board?decks=1` adds `plans` (the plans I
follow) and `planOffers` (plans offered to my squads); `POST /sync` takes
`plans: {id: {unitId: [opened, seen, total]}}`. 3.2: a plan's doc may have
`end`, `phases: {catchup, taper}` and a date's `check` (a checkpoint); a
follow may carry my `sched: {start?, days, minutes}`, and my own view of a
plan I follow carries my schedule and my progress. 3.3: a date may be
`even` (split evenly from its opens to its due date, which must be later),
and the doc may carry the builder's `pace: {mode: "end" | "daily" |
"placed", days: [7 of 0/1], daily?, cover?: ["tag:…" | "deck:…"]}`.
3.3 together: `role` and `editors` on a plan's view; `PUT /plans/{id}` for
the owner and co-authors (with an optional `summary` for the history);
`POST /plans/{id}/editors {uid}` and `DELETE /plans/{id}/editors/{uid}`;
`GET/POST /plans/{id}/notes` and `DELETE /plans/{id}/notes/{nid}` (on a
plan in the library only its authors post, `403 authors_only`, and the
list and the home feed show only theirs, plus my own from before);
`GET /plans/{id}/log` and `POST /plans/{id}/undo {version}` (the latest
save only). `PUT /plans/trees` takes `{v: 2}` nested trees up to 1.5 MB;
`GET /plans/trees?deck=` returns that deck's.

3.7.3 plan updates: `GET /board?pv=STAMP` (an add-on sends the stamp it last
saw on every refresh) answers `pv` (a short hash of the plans I follow, and since 3.8.1 the
plans I write or co-author and my squads' offers: their versions, my
follow's own days, their newest post; never my progress) and carries `plans`, `planOffers` and `authored` again only when
it moved, so a save reaches followers at their next refresh with no
request of its own. Each plan on the board has `posts` (its newest 3:
`{id, name, text, withSave, at}`), and the board marks the version as
reached (`plan_follows.seen_version`, written only when it changed).
3.8.1: an add-on that keeps the docs it has asks the day's first board with
`same=1`; when its `pv` is the stamp, each followed plan comes as
`{..., same: true}` without its `doc` (not read from D1 either), and the
add-on puts back the doc it kept for that version. Without `same=1`
(older add-ons) every doc comes as before.
`GET /plans/{id}/posts` (anyone in the plan), `POST /plans/{id}/posts
{text}` and `DELETE /plans/{id}/posts/{pid}` (authors; the owner removes
any): one line, 200 characters, 5 a day per plan (`429 too_many_posts`),
the newest 50 kept. `PUT /plans/{id}` takes `post` too: it rides the save
(`posted: {id, text}`, or `{error: "too_many_posts"}` while the save still
stands). An author's view has `reached: [n, of]`, the followers (not the
owner) whose Anki has this version. The home feed (`feed=1`) lists posts
as `kind: "post"`.
3.7.3 a plan's team (`team.ts`, migration 0020), opt-in, for anyone in the
plan (its authors and followers): `POST /plans/{id}/team` joins, `DELETE`
leaves (3.7.6: the team is sharing: joining sets my follow's `share`,
leaving clears it and `teamAsk`, which migration 0021 set for followers who
shared before; `POST /plans/follow {team: true}` follows onto it, `share`
alone does nothing now, and `PATCH .../follow {share}` joins or leaves;
progress is kept either way for my own views, and counts for authors and
the crew only while sharing), and `moved` {unit id: 1-365 days later} on
the follow (3.7.6, migration 0022), on top of `shift`; Reset to default
is one PATCH of shift, skipped, moved and the pause, `GET /plans/{id}/team[?wk=]` is the tab: `{on, count, shown,
streak, faces: [{uid, name, emoji, shown}] (24, then more), asks, bingo?}`,
or `{on: false, count}` off the team. Showed up: a member answered one of
the plan's cards on their own Anki day; it rides the sync as `team:
{planId: {days, play?}}` (the last 8 days with one, so a phone's arrive late; rows I hold only, written when changed; `play`
is the same as on my squad rows). The streak is days in a row
when more than half the team showed up. `asks`: the newest 30 threads by
activity, `{id, uid, name, emoji, text, at, act, topic, guid?, ord?, mine,
remove, author, replies: [...]}`. `POST /plans/{id}/asks
{text, parent? | guid, ord, topic?}` (team only; 280 characters; 10 new
questions a person a plan a day, `429 too_many_asks`; 50 replies a
thread; a plan keeps its newest 200), `DELETE /plans/{id}/asks/{aid}` (its
writer or an author; a question takes its replies), `POST
.../asks/{aid}/helped {on}` (the asker, on a reply). Muted people's words are left out. The bingo is the squads'
card (`cardFor`), evaluated the same, counts only. `GET /board` carries `teams: {planId: {shown, of, streak,
faces, act, last?}}` for an add-on (not `keep=1`), and the week's card
for a team member as for a squad member.
C1–C5: `PATCH /plans/{id}/follow {early}` (0–7); a date's `search`
(up to 10) and `sn` (their counts), `ids` (note ids, 50,000 a plan);
`reviews: [{day, from, to}]` on the doc; 50,000 single cards and 1.5 MB
docs; `POST /plans/{id}/cards {search, n}`; `PUT /plans/{id}/ids
{units: {unitId: [tags, decks, [guid]]}}` (kept only while the date's
tags are unchanged); `GET /board?decks=1` adds `authored` (the plans I
write, lean) and each plan's `early`.
3.4: `PUT /plans/{id}/ids` also takes `counts: {unitId: {search: n}}`;
the lean `authored` docs carry each date's searches. `GET
/plans/ics?code=` (no sign-in) is the plan as iCalendar; the site serves
it at `/p/CODE.ics` (1,000 an hour an address). `POST /plans/follow`
shares peek's 60 an hour. `GET /plans/mine` leaves each date's single
cards and note ids out (`cards`, `ids`; its `idr`, `notes` and the plan
tags' lists stay: Tag for a plan and the log page
read them); `GET /plans/{id}/progress` is for co-authors too.
The UI review: `GET /plans/public?code=` (no sign-in, code plans only) is
what a plan's link shows before signing in: `{name, ownerName, line,
deck, followers, units: [{name, opens, due?, n}]}`, days and counts, never
what's in them (300 an hour an address).
E1: a date may carry `nids` and `cids` (positive whole numbers, up to 5,000
each), counted into the plan's 50,000 single cards; `PUT /plans/{id}/ids`
takes `counts: {unitId: {"#ids": n}}`, kept as the date's `idn`, and the
lean `authored` docs carry them.
3.6.5: a date may carry `notes` (note guids, up to 5,000, every card of
each; they count into the 50,000 and `#ids`). `PUT /plans/{id}/ids` also
takes `refs: {unitId: [nids, cids, [[guid, ord]]]}`: the cards a date's
pasted ids are in the author's copy, kept as the date's `idr` (20,000 a
date, 50,000 a plan) only while its `nids` and `cids` are still the ones
sent. A site save never sets `idr`: it keeps the stored one while the ids
are unchanged and drops it when they change. P1: `counts` may carry
`{"#pn": [new, repeat, missing]}` per date (what it opens in the author's
copy, in date order); kept as `pn` the same way as `idr`, while the date's
`opens`, tags, subdecks, searches, ids and notes are unchanged. The lean
`authored` docs carry each date's `opens` for it.
Due: a date may carry `todo: [{k, t, url?}]` (up to 8): `k` watch, read
or do, `t` up to 140 characters, `url` an https link. Followers tick them
by hand in the add-on; the ticks are theirs (`due_ticks` in their settings).
3.8.0: the doc may carry `every: [{k, t, url?, r}]` (up to 6), the same
lines with `r`, their weekdays (Monday "0", kept sorted): on those days
from the plan's first date to its last, each follower ticks each day's.
3.8.0 plan tags: the doc may carry `tags: [{id, name, notes?, tags?,
decks?, search?, n?}]` (up to 100; a name up to 40 characters, unique as
an Anki tag part; `notes` are guids, 5,000 a tag, counted into the plan's
50,000; `tags`/`decks`/`search` make a tag from what they find in each
copy) and `tagroot`, the plan's own part (`tagRoot` of its name, set with
the first tag and never changed by a save; unique among plans, case aside,
in `plans.tagroot` (migration 0023): one another plan holds becomes `_2`,
`_3`, and the doc's dates, plan tags and pace picks naming it follow; a
copy gets a root of its own the same way). Each follower's Anki writes a
tag as `DueCrew::<tagroot>::<tagPart(name)>`. `POST /plans/{id}/tags
{name, add?, remove?, n?}` (the owner and co-authors; guids): puts notes on
a tag, made if new, or takes them off (`404 no_tag` taking off a tag that
isn't there; a tag left with nothing goes); `400 too_many` past 5,000; a
plan version like any save, with a line in the plan's history. The
board's `authored` (the plans I write or co-author) carries each plan's
`name`, and its doc `tagroot` and `tags`, so the author's Anki writes them
too.
3.8.1: a plan tag may carry `cards: [[guid, ord]]` (5,000 a tag, counted
with its notes into the plan's 50,000): Anki's tag goes on their notes,
Due Crew reads just those cards; `POST /plans/{id}/tags {remove}` takes a
note's single cards off with it. A date may carry `cut: [{tag, in, q}]`
(up to 10): `tag` a deck tag kept to the cards of the plan tag `in` (its
id), `q` the same as an Anki search and one of the date's `search`. A
cut whose plan tag isn't in the doc is dropped, its tag back in the
date's `tags` and its `q` out of `search` and `sn`; a copy's new root
rewrites `tag` and `q`. `PUT /plans/{id}/ids` takes a fourth item a
date, `[[tag, in]]`, its cuts as the author's Anki read them; the note
ids are kept only while they match.
3.8.1, the plans review: a plan's totals (`plans.totals`, `totals_at`;
migration 0025: followers, how many of them have the version, done per
date) are counted again when read over an hour old, so the board's
`followers`/`crewDone`, a plan's `followers`, `/plans/mine`, peek, the
library and `/plans/public` read one row; up to an hour old. An author's
`reached` and `GET /plans/{id}/progress` are counted live. `PUT
/plans/{id}` writes `post` even when nothing else changed (the reply's
`posted`: `{id, text}` or `{error: "too_many_posts"}`), ignores a date's
`ids` in the body (the stored ones stay while the date's tags, subdecks
and cuts are unchanged, and go otherwise until `PUT /ids` sends them
again). `POST /plans/follow`: 409 `too_many_plans` at 20 follows I can
see (a squad plan of a squad I left doesn't count) or 100 follow rows in
all. `POST /plans/{id}/cards`: the saves' daily limit (429 `slow_down`)
and room (409 `plans_full`); `POST /plans/{id}/tags` counts the doc kept
for Undo in its room. `PUT /plans/{id}/ids` has its own daily limit (500,
`planids`). `POST /plans/{id}/undo` shares the saves' limit and undoes
the newest logged save, even after an ids upload; `GET /plans/{id}/log`
marks it `undo: true`. A tag root past `_50` is `<root>_<plan id>`, then
the plan id.
3.8.1, plans round three (migration 0026: `plan_editors.accepted_at`,
`plans.handover`): `POST /plans/{id}/editors {uid}` (owner only, a mutual
friend, counting toward 10) is an invite: not a co-author anywhere until
a yes. A pending invitee may read the plan as `reader`. `POST
/plans/{id}/invite {yes, kind?}` answers a co-author invite or an offer of
the plan; `kind` (`coauthor` | `owner`, as the board showed it) keeps a
stale answer from answering the other question (400 `bad_invite` for any
other kind, 404 `no_invite` when there's no such question). A yes to an
offer swaps owner and co-author in one batch and drops the plan's pending
invites (409 `too_many_plans`/`plans_full`/`too_many_listed` for the new
owner's ceilings, its Undo copies counted). `POST /plans/{id}/owner
{uid|null}` offers the plan to a co-author who said yes (400
`not_coauthor`, 403 `not_author`) or takes it back. Invites and offers
share 30 a day an owner (429).
`DELETE /plans/{id}/editors/{uid}` also takes back an invite and ends an
offer. The view's `editors[]` carry `pending: true` and the view
`handover`, for the owner and accepted co-authors only. The board's
`planInvites: [{id, name, kind: coauthor|owner, by: {name, emoji}}]`
(at most 10) comes on `decks=1`, `keep=1` and a moved stamp; the stamp
counts them only when there are some, and names each followed plan's
owner, so a hand-over moves it. A `deckUrl` is printable ASCII: no
spaces, quotes or angle brackets. A plan's doc may carry `deckUrl`
(https, 300 characters, in `/plans/public` too) and `remarks: [{id, tag |
card, text}]` (300 a plan, 280 characters each, rerooted like any tag);
`POST /plans/{id}/remarks {add: {tag | card, text}} | {remove: id}` is a
save for the authors (a note on a card or tag that has one changes it,
keeping its id; 409 `too_many_remarks`). `PUT /plans/{id}/ids` counts
may carry `"#lbl": [[tagPath, n]]` a date (at most 3), kept as the
date's `pl` while its picks are unchanged; a malformed one is skipped.

A date's id fields, who writes each, and when it goes:

| Field | What | Written by | Kept while |
|---|---|---|---|
| `nids`, `cids` | numbers pasted from one Anki | the builder | the author keeps them |
| `notes` | note guids, every card of each | the builder | the author keeps them |
| `cards` | `[[guid, ord]]` single cards | the builder, the author's Anki | the author keeps them |
| `idr` | `nids`/`cids` as `[[guid, ord]]` | the author's Anki (`PUT /ids` `refs`) | `nids` and `cids` are unchanged |
| `ids` | the author's note guids behind the date's tags and subdecks | the author's Anki (`PUT /ids` `units`) | its tags, subdecks and cuts are unchanged |
| `idn` | how many cards the pasted ids found | the author's Anki (`counts` `#ids`) | its ids are unchanged |
| `sn` | how many cards each search found | the author's Anki (`counts`) | the search is there |
| `pn` | `[new, repeat, missing]` in the author's copy | the author's Anki (`counts` `#pn`) | `opens`, tags, subdecks, searches, ids and notes are unchanged |
| `n` | a total, from older builders | the builder | as saved |
F1: the doc may carry `events: [{id, day, name}]` (up to 200) and a date
`for` (an event's id; one naming no event is dropped). The calendar feed
has each event as its own day, with how many dates prep for it.
3.8.0, at my own pace (migration 0024): `POST /plans/follow` and `PATCH
/plans/{id}/follow` take `own`: null (the plan's dates open its cards, as
before), "ready" (nothing opens by itself) or "next" (the next date opens
once I've seen the last); mine only, on the board's plans, on the plan's
`following`, and in the refresh's plan stamp.
G3, G4 (migration 0007): `PATCH /plans/{id}/follow` also takes `shift`
(0-365 days my dates run later), `until` and `since` (a pause's last and
first day, or null) and `skipped` (unit ids, up to 200). They're mine
only, on the board's plans and on the plan's `following`.
3.5, A: `GET /plans/public` also carries `v` (the plan's version, which
keys its preview picture) and `events: [{day, name}]`.
3.5, B, the library (migration 0008): `PUT /plans/{id}/listed {listed}`
(the owner; a plan anyone with the code can follow, with dates; up to 20
listed a person); `GET /library?deck=&len=short|mid|long&q=&page=` (24 a
page, newest first, a search puts name matches first; never by
followers), each with its card (`deck, dates, from, to, days, n, perDay,
reviews, events, ids`, kept on the plan as `lib` at every save while
listed), `code`, `ownerName`, `followers`, `mine`, and `decks: [[deck,
n]]`. A listed plan reads like one shared by code (`GET /plans/{id}`
without it); a plan's view says `library` and, for its authors, `listed`
(1, 0, or -1 when the admin took it out, with `listedNote`), and a copy's
`basedOn: {id, name, owner}`. `POST /plans/{id}/copy {start}`: a plan of
my own from a listed one (or one I write), its first date on `start`,
without followers, notes or co-authors. `POST /plans/{id}/report {reason:
spam|copied|other, note?}` is kept for the admin's Inbox like a person's (3.8.1) and mailed to REPORT_TO when it's set. The admin:
`POST /admin/library/{id} {note}` takes one out, `DELETE` puts it back,
`GET /admin/library` lists those taken out.
3.5, H/L/X (migration 0009): `GET /board?keep=1&feed=1` (the site's home
only) adds `feed`: who added me back, notes on days of plans I'm in, and
others' saves to those plans (`summary`), the last 14 days, 20 at most,
none from someone I muted. My follow carries `hist` (`{date: [opened,
seen]}`, 120 days, kept with each progress write) on `following`.
`/admin/stats` adds `codes {sent, ok, wrong, out, limited}` (the last 7
days) and the library's `listed`/`takenOut`; `GET
/admin/trends?days=30|90|365` is each kept count by day (the daily cron
keeps them in `admin_days`; accounts come from `created_at`). `GET
/admin/notices?all=1` is the last 20 with their `state`; taking one down
keeps its row.
3.9.9: a save refused at one of a plan's ceilings says which, and the
numbers, beside the error it always had (an older client keeps its
words): 400 `bad_plan` with `limit` (`sets` 200, `events` 200, `reviews`
60, `tags` 100, `cards` 50,000 picked cards and IDs in all with the plan
tags' notes and cards, `ids` 50,000 of a date's note ids or of its pasted
ids' cards, `size` the doc as JSON, 1,536 KB), `have` (what this save
makes, counted as the check counts it, a repeat once) and `max`; 409
`plans_full` with `limit: "total"`, `have` (what the account's plans hold
now, in bytes) and `max` (24 MB); 413 `too_big` on `PUT /plans/{id}`
with `limit: "size"`, `have` (the body's content-length) and `max`
(1,536 KB). A doc whose shape is wrong is plain `bad_plan`; so are a
date's own ceilings (searches, sources, IDs of a kind).

### Squads

| | |
|---|---|
| `POST /squads {name}` | `{id, code, name, founder, open}`; I'm the founder and a member. |
| `GET /squads/peek?code=` | The join preview, with `founderName` since 3.7.1. 60 an hour. |
| `POST /squads/{id}/join {code}` | The only way in: the squad's code (since 3.6.2 always; an id alone is not a join), the door open, I mustn't be blocked, and it holds at most 500. |
| `GET /squads/{id}[?wk=2026-W40]` | Members only: `{id, name, founder, open, banned, rows}`. `banned` is the founder's to see. 3.6: each row has `joined` (a date) and `play`; with `wk`, `bingo` is that week's card. |
| `PUT /squads/{id}/row` | My numbers, as an update. Never a join. |
| `DELETE /squads/{id}/members/{uid}` | Leave, or (founder) remove. |
| `POST /squads/{id}/block/{uid}` | Founder: out, and can't rejoin. |
| `PATCH /squads/{id} {open?, founder?}` | Founder. A squad passes only to a member. |

Squad ids are `sha1("due-crew-squad:" + code)[:24]`, as in 2.x.

3.6, squad bingo (migration 0011, `src/bingo.ts`): every squad plays the
same 3×3 card each week. The server draws it the first time anyone asks
(`draw`: one square from each of eight families, 3 easy, 3 medium, 2 hard,
four of them team squares; a middle that's a season's, free every sixth
week, else study and crew weeks in turn) and keeps it in `bingo_cards`, so
an edit to the pool shows from the next week. `GET /board?decks=1&wk=` and
`GET /squads/{id}?wk=` (last week, this or next only) bring it to anyone in
a squad. A squad row's `play` is the member's own week as short ids and
whole numbers (which squares they passed as bits of `s`, days studied,
cheers sent, and so on); the Worker checks only its shape, and boards add
the rows up (`evaluate`, restated in `due_crew/bingo.py`). The daily cron
keeps counts per square in `bingo_cards.stats`. `GET /admin/bingo` is the
pool (off entries too) and the last few cards with their counts; `PUT
/admin/bingo/{id} {kind, entry, enabled}` adds or changes an entry, checked
against the rule types the add-on knows.

3.6.1 (migration 0012): a team square's `need` and a middle's `goal` can be
a share (`half`, `third`, `quarter`: at least 2, never more than there are
of you), so a bigger squad needs more of you. The draw makes every square
a team square except one hard one: easy ones half, medium a third, the
other hard one a quarter. A rule's `row: true` wants its days in a row;
a medium or hard square is a streak whenever its family has one at that
level (`isStreak`; migration 0013 gives every family one, and turns off
the "ask about a card" middle and the beat-the-day-before streak, which
paid for a small first day: `rel` takes `days`/`row` instead, against my
usual day). A share is of everyone studying this
week: members whose add-on plays (`active`) and those on an older add-on
(`older`, who can't stamp; the card says so). `GET
/board?decks=1` also returns `squads` (the squads I'm a member of), so an
add-on whose config lost them puts them back.

### Game night (3.9.5)

| Route | What it does |
|---|---|
| `POST /table` | Signed in (since 3.9.5's release; with `ADMINS_ONLY` an admin, anyone else 404 `not_found`): open a table. `{code, key, hours}`: four letters (no I or O) for the phones, and a key, kept only as a hash, that makes the page holding it the host. 10 an hour a person, 20 a day. |
| `GET /table/{code}` | Before a socket: `{open, full, door, crew}` (`door` is `ask`, `crew` or `open`; `crew`, whether this visitor, signed in, is the host's crew: mutual friends, or the host). 404 `no_table`. Shares 600 an hour a network and table with the socket; a network (an IPv4 address, an IPv6 /64) that asks for 60 codes in an hour that aren't a table gets 429 until the hour is out. |
| `GET /table/{code}/ws?c=&k=` | The socket, from a page of ours (its Origin). `c` is the tab's own id (16 to 64 of `A-Za-z0-9_-`): the table calls it by a hash of it, and the same id again keeps its seat. `k`, the key, makes it the host. Messages are JSON: `{t: "p", p}` sets my presence (a plain object, 4 KB); the table sends `hi` (who I am and who's sitting here, or `wait` at the door), `p` (someone's presence; the host also hears `crew` and `wait`), `bye`, `door`, `err`. Anyone may send `{t: "ping"}` and gets `{t: "pong"}` (a quiet socket stays open: the page pings every 25 s, and one unanswered a whole beat is opened again). The host alone sends `admit`, `away {peer}`, `door {door}`, `lock {on}`, and `w {to, p}`: a whisper, one seat's own part of a game (a plain object, 4 KB), passed to that seated phone alone as `{t: "w", p}` and never kept (`bad_whisper` otherwise). The host may send 120 messages a second, a phone 30. Twelve phones sit at once (the TV is no seat, and its own key doesn't count against its network's joins), six wait at the door, three of them at most from one network. Closes: 4000 the table closed, 4001 this seat opened elsewhere, 4002 another host, 4003 turned away, 4004 crew only, 4005 locked, 4006 full (the TV tries again). The table closes after four hours, or once its host has been gone 15 minutes (a TV back sooner keeps it). |

The table (`src/table.ts`, a Durable Object, SQLite) keeps the door and who sat down, and only while it's open: four hours, or 15 minutes after its host goes. Nothing goes to D1 but the rate limits. The games and their packs are the page's (`site/public/table.js`).

## Tests

- `test/consent.test.ts` restates every check of the 2.x rules test against the Worker, in its order and under its label.
- `test/auth.test.ts` and `test/account.test.ts` cover sign-in, sessions, limits and deletion.
- `test/board.test.ts` covers the board, sync, codes and squads.
- `test/field.test.ts` covers a sync's error counts: the shape, adding up, people, the window, the 30-day keep, the admin's day.
- `test/bingo.test.ts` covers squad bingo: weeks, the draw, the kept card, play on rows, a squad's card from its rows, the admin's pool and the daily counts.
- `test/table.test.ts` covers game night's tables: the door, presences, seats, the alarm, and the socket through the site's binding.

## Schema

See `migrations/0001_init.sql`. It has the tables from the 3.0 brief, with
three changes:
- **No extra indexes where a key already covers the lookup.** `users.email` has a UNIQUE constraint, and `members(squad)`, `cheers(to_uid)` and `knocks(to_uid)` lead their primary keys, so they need no index of their own. Each extra index costs a write per row.
- **Added:** `sessions(uid)`, for sign-out-everywhere and deletion.
- **Added:** `codes(uid)`, for deletion.

3.11.5, the heat map: `GET /board?decks=1&heat=1` adds `heat: {uid: {day: level}}`, my mutual friends who share a
heat map (`heatFor`, 200 at most): each day they studied as a shade from 1 to 4 (`HEAT_LEVELS`, the add-on's own
steps), never the count, and no day they didn't. Only on the day's first board, only when asked; the add-on asks
while its heat-map panel is on. `GET /heatmap/{uid}` is unchanged.
`heat=<YYYY-MM-DD>` in place of `heat=1` brings only the days from that day on (the add-on keeps the rest and
merges); a whole reply (`heat=1`) goes back `HEAT_DAYS` (130).

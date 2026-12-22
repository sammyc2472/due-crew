"""A plan's changes as an AI app writes them (round five, docs/planner.md):
every op a plan takes (ops.py), said for an AI (vocabulary), and what it
proposes checked into ops before anything changes (try_ops): only ops the
registry knows, with only their own fields, each tried on the plan as the
ones before it leave it; one that won't go on is said, never applied.

mcp.py (Your AI app) reads it. A person's own AI chat works from the
prompts instead (prompts.py). What a date or a deck is said to hold is
names, days and counts, never a card's text.

3.11.8: the jobs a plan's window could have asked an AI, and Claude's
stand-in for them, went: nothing had opened them since 3.9.9.

Pure: no Anki, no network."""

import copy
import json

from .. import plans as P
from ..words import t as _t
from . import build as B
from . import edits as E
from . import ops as O


# ---- the ops, as an AI is told them (vocabulary) ----

DATE = 'the date: its id, its day (YYYY-MM-DD), its name, or "YYYY-MM-DD name"'
EVENT = "the quiz or exam: its id, its day, its name, or both"
DAY = "YYYY-MM-DD"
TAGS = "[full tag paths, copied exactly]"
DECKS = "[full subdeck paths, copied exactly]"
WEEK = "[seven 1s and 0s, Monday first: the study days]"

# op -> (what it does, {field: what goes in it}, an example); `made`: worked out by Your plans, never written by an AI
VOCAB = {
    "add_cards": ("Puts every card under tags or subdecks on a date.",
                  {"date": DATE, "tags": TAGS, "decks": DECKS + " (optional)"},
                  {"date": "2026-10-22 Shock", "tags": ["Pharm::Pressors"]}),
    "take_cards": ("Takes one of a date's sources off it.",
                   {"date": DATE, "key": '["tag", path], ["deck", path], ["cut", tag path], ["search", the search], '
                                         '["questions", [question tags]] or ["picks"]'},
                   {"date": "2026-10-22 Shock", "key": ["tag", "Cardio::Shock"]}),
    "add_search": ("Puts what an Anki search finds on a date (never one about one person's own Anki: is:due, rated:, flag:).",
                   {"date": DATE, "q": "the search, 500 characters at most", "n": "its cards, if known (optional)"},
                   {"date": "2026-10-22 Shock", "q": "tag:Cardio::Shock -tag:Cardio::Shock::Extra"}),
    "add_ids": ("Puts notes or cards on a date by their numeric IDs (they work in my own Anki only).",
                {"date": DATE, "kind": '"nids" or "cids"', "ids": "[numbers]"},
                {"date": "2026-10-22 Shock", "kind": "nids", "ids": [1712345678901]}),
    "add_picks": ("Puts notes (every card of each) or single cards on a date by note ID, for everyone following.",
                  {"date": DATE, "notes": "[note IDs, as an export's #guid column has them]",
                   "cards": "[[note ID, the card's number, 0 the first]]"},
                  {"date": "2026-10-22 Shock", "notes": ["Ab3$kL9qZ1"]}),
    "rename": ("Names a date.", {"date": DATE, "name": "60 characters at most"},
               {"date": "2026-10-22", "name": "Shock and sepsis"}),
    "move": ("Moves one date to another day.", {"date": DATE, "to": DAY},
             {"date": "2026-10-22 Shock", "to": "2026-10-23"}),
    "move_from": ("Moves a date and every date after it some days later (or earlier); quizzes and exams stay.",
                  {"date": DATE, "days": "1 to 120 later, or -1 to -120 earlier"},
                  {"date": "2026-10-22 Shock", "days": 1}),
    "set_due": ("Gives a date a finish-by day, or none.", {"date": DATE, "due": DAY + ", or null"},
                {"date": "2026-10-22 Shock", "due": "2026-10-25"}),
    "set_for": ("Says which quiz or exam a date preps for, or none.", {"date": DATE, "event": EVENT + ", or null"},
                {"date": "2026-10-22 Shock", "event": "Cardio quiz"}),
    "set_even": ("Spreads a date's cards evenly to its finish-by day, or not.", {"date": DATE, "on": "true or false"},
                 {"date": "2026-10-22 Shock", "on": True}),
    "add_date": ("A new date on a day: a name, cards, or both.",
                 {"day": DAY + ', or "next": the next free study day after the plan\'s last date',
                  "name": "60 characters at most (optional with cards)", "tags": TAGS + " (optional)",
                  "decks": DECKS + " (optional)", "join": "true: onto that day's date when it has one (optional)",
                  "today": DAY + ', for "next" (optional)'},
                 {"day": "2026-10-27", "name": "Valve disease", "tags": ["Cardio::Valves"]}),
    "leave_out": ("Leaves the cards also tagged something out of one of a date's tags, subdecks, cuts or searches.",
                  {"date": DATE, "key": '["tag", path], ["deck", path], ["cut", tag path, plan tag id] or ["search", the search]',
                   "tag": "the tag whose cards stay out: a full tag path", "ptag": "or one of the plan's own tags, by id or name",
                   "n": "the cards it keeps, if known (optional)"},
                  {"date": "2026-10-22 Shock", "key": ["tag", "Cardio::Shock"], "tag": "Cardio::Shock::Pediatric"}),
    "move_source": ("Moves one of a date's tags, subdecks, cuts, searches or picked cards to another date or day.",
                    {"date": DATE, "key": '["tag", path], ["deck", path], ["cut", tag path, plan tag id], ["search", the search], '
                                          '["questions", [question tags]] or ["picks"]',
                     "to": DATE + " it goes onto", "day": DAY + ": or that day's date, a new one when it has none"},
                    {"date": "2026-10-22 Shock", "key": ["tag", "Cardio::Valves"], "to": "2026-10-26 Heart failure"}),
    "delete_date": ("Takes a date off the plan.", {"date": DATE}, {"date": "2026-10-22 Shock"}),
    "add_event": ("A quiz or exam on a day (no cards; dates prep for it).",
                  {"day": DAY, "name": "60 characters at most",
                   "exam": "true when it's the plan's exam (followers are asked once whether it's theirs); optional"},
                  {"day": "2026-10-30", "name": "Cardio quiz"}),
    "rename_event": ("Names a quiz or exam.", {"event": EVENT, "name": "60 characters at most"},
                     {"event": "Cardio quiz", "name": "Cardio quiz 1"}),
    "move_event": ("Moves a quiz or exam to another day.", {"event": EVENT, "to": DAY},
                   {"event": "Cardio quiz", "to": "2026-10-31"}),
    "take_event": ("Takes a quiz or exam off; the dates for it stay.", {"event": EVENT}, {"event": "Cardio quiz"}),
    "event_kind": ("Marks a quiz or exam the plan's exam, or not (followers are asked once whether it's theirs).",
                   {"event": EVENT, "exam": "true or false"}, {"event": "Cardio quiz", "exam": True}),
    "set_todo": ("A date's to-dos, ticked by hand (8 at most): the whole list.",
                 {"date": DATE, "lines": '[{"k": "watch", "read" or "do", "t": "140 characters at most", '
                                         '"url": "https://… (optional)"}]'},
                 {"date": "2026-10-22 Shock", "lines": [{"k": "watch", "t": "Lecture 14"}]}),
    "set_every": ("The plan's lines every week (6 at most): the whole list.",
                  {"lines": '[{"r": its weekdays as digits, Monday 0 ("01234" is weekdays), "k": "watch", "read" or "do", '
                            '"t": 140 characters at most}]'},
                  {"lines": [{"r": "01234", "k": "do", "t": "20 practice questions"}]}),
    "set_review": ("A review day: on its day, the dates from one to another come up again.",
                   {"day": DAY, "from": DATE, "to": DATE},
                   {"day": "2026-10-29", "from": "2026-10-22 Shock", "to": "2026-10-26 Heart failure"}),
    "take_review": ("Takes a review day off.", {"day": DAY}, {"day": "2026-10-29"}),
    "set_cut": ("Keeps a tag on a date to what one of the plan's own tags holds, or all of it again.",
                {"date": DATE, "tag": "the deck tag on the date", "ptag": "the plan tag's id, or null"},
                {"date": "2026-10-22 Shock", "tag": "Cardio::Shock", "ptag": "t1"}),
    "set_extras": ("A tag on a date with its extras (Extra, Bonus tags under it), or without them.",
                   {"date": DATE, "path": "the tag on the date", "without": "true or false",
                    "kids": "[the extra tags under it]"},
                   {"date": "2026-10-22 Shock", "path": "Cardio::Shock", "without": True, "kids": ["Cardio::Shock::Extra"]}),
    "set_tag_remark": ("A note for followers on a tag, shown when its cards come up; empty takes it off.",
                       {"tag": "a full tag path", "text": "one line, 280 characters at most, in your own words; never card text"},
                       {"tag": "Cardio::Shock", "text": "Lecture 9's slides cover this better than the book."}),
    "take_remark": ("Takes a note for followers off.", {"id": "the note's id"}, {"id": "r7Kd2pQa"}),
    "split_even": ("Spreads one of a date's tags or subdecks evenly over study days, a date of its own.",
                   {"date": DATE, "source": '["tags" or "decks", path]',
                    "days": "[the study days, YYYY-MM-DD, 2 or more, the date's own first]"},
                   {"date": "2026-10-22 Shock", "source": ["tags", "Cardio::Shock"],
                    "days": ["2026-10-22", "2026-10-23", "2026-10-26"]}),
    "split_tags": ("Your plans' Split by its tags (its parts worked out there, from the deck).",
                   {"date": DATE, "field": '"tags" or "decks"', "path": "the tag on the date",
                    "items": "[the parts, as Your plans works them out]", "cap": "cards a day", "days": WEEK},
                   {"date": "2026-10-22 Shock", "field": "tags", "path": "Cardio", "items": [], "cap": 40,
                    "days": [1, 1, 1, 1, 1, 0, 0]}),
    "place": ("Puts tags or subdecks on days, each onto that day's date (a new one when the day has none).",
              {"items": '[[YYYY-MM-DD, "tags" or "decks", path]]', "n": "their cards, if known (optional)"},
              {"items": [["2026-10-27", "tags", "Cardio::Valves"]]}),
    "lay_out": ("Lays out what the plan covers and no date has yet, at its pace, on its study days after its last date.",
                {"pace": '{"mode": "end", "daily" or "placed", "days": ' + WEEK + ', "daily": cards a day}',
                 "cover": '["tag:PATH" or "deck:PATH": what the plan covers]', "start": DAY + " (optional)",
                 "end": DAY + " (optional)", "aim": EVENT + " the new dates prep for (optional)",
                 "upto": EVENT + ": fit them by the day before it, the new dates prepping for it (optional)",
                 "week_ahead": "true: just next week (optional)"},
                {"pace": {"mode": "daily", "days": [1, 1, 1, 1, 1, 0, 0], "daily": 40}, "cover": ["tag:Cardio"]}),
    "set_pace": ("The plan's pace: up to a number of new cards a day, fit to the end, or each date set by hand.",
                 {"mode": '"daily", "end" or "placed"', "days": WEEK, "daily": "cards a day (optional)",
                  "cover": '["tag:PATH" or "deck:PATH"] (optional)'},
                 {"mode": "daily", "days": [1, 1, 1, 1, 1, 0, 0], "daily": 40}),
    "set_end": ("The plan's end date, or none.", {"end": DAY + ", or null"}, {"end": "2026-12-18"}),
    "set_phases": ("A catch-up week every so many weeks, and no new cards the last days before the end.",
                   {"catchup": "every this many weeks, 2 to 8, or null", "taper": "days, 1 to 60, or null"},
                   {"catchup": 4, "taper": 7}),
    "shift_all": ("Moves every date, quiz and review day some days later (or earlier).",
                  {"days": "days later, or earlier when negative"}, {"days": 7}),
    "breather": ("Every date still to come a study day later; quizzes stay (Give the class a day).",
                 {"today": DAY + " (optional: today)", "days": WEEK + " (optional: the plan's)"},
                 {"today": "2026-10-20", "days": [1, 1, 1, 1, 1, 0, 0]}),
    "rename_plan_tag": ("Renames one of the plan's own tags (SLG 12).", {"tag": "its id or name", "name": "40 characters at most"},
                        {"tag": "SLG 12", "name": "SLG 12a"}),
    "delete_plan_tag": ("Takes one of the plan's own tags off.", {"tag": "its id or name"}, {"tag": "SLG 12"}),
    "set_deck_url": ("Where to get the plan's deck: a link, or none.", {"url": "https://…, or null"},
                     {"url": "https://example.com/deck"}),
    "text": ("Plan lines in the plan's text format (https://duecrew.com/plan-text): added to the plan, or the whole plan in its place.",
             {"mode": '"add" or "replace"', "text": "the lines", "take_tags": "replace: tags the text leaves out come off the dates too"},
             {"mode": "add", "text": "2026-10-27 | Valve disease | tag:Cardio::Valves | for Cardio quiz"}),
}
MADE = {"split_tags"}  # worked out by Your plans from the deck, never an AI's to write


def vocabulary(for_ai=False):
    """[{op, does, fields, example}]: every change a plan takes (ops.REG), as
    docs, prompts and the AI app are told it. for_ai: the ones an AI writes."""
    return [{"op": name, "does": does, "fields": dict(fields), "example": dict({"op": name}, **ex)}
            for name, (does, fields, ex) in VOCAB.items() if name in O.REG and not (for_ai and name in MADE)]


def clean_op(o):
    """(op with only its own fields, "") or (None, why): an op the registry
    doesn't know, or that isn't an object, is never tried."""
    if not isinstance(o, dict):
        return None, _t("A change is an object with its op.")
    name = o.get("op")
    if not isinstance(name, str) or name not in O.REG:
        return None, _t("There's no change called {name}.", name=name) if name else _t("That change has no op.")
    fields = VOCAB.get(name, ("", {}, {}))[1]
    return {k: copy.deepcopy(v) for k, v in o.items() if k == "op" or k in fields}, ""


def _same(a, b):
    return json.dumps(E.lean(a), sort_keys=True) == json.dumps(E.lean(b), sort_keys=True)


def try_ops(ops_list, doc, ctx, most=O.OPS_MAX):
    """Each op checked and tried in order, on the doc the ones before it
    leave: ([(op as checked, entries with who)], [(op, words)], doc after).
    The doc itself never changes."""
    kept, refused, cur = [], [], doc
    for i, raw in enumerate(ops_list if isinstance(ops_list, list) else []):
        if i >= most:
            refused.append((raw, _t("More than {n} changes at once: this one wasn't tried.", n=f"{most:,}")))
            continue
        o, why = clean_op(raw)
        if o is None:
            refused.append((raw, why))
            continue
        try:
            c = O.check(cur, o)
            after, entries, _touched = O.apply(cur, c, ctx)
        except E.Refused as e:
            refused.append((o, str(e)))
            continue
        except Exception:  # an op whose fields aren't what its kind takes: said, never applied
            refused.append((o, _t("That change doesn't fit this plan.")))
            continue
        if _same(after, cur):
            refused.append((o, _t("Nothing to change: the plan has that already.")))
            continue
        for x in entries:
            x["who"] = O.who(x, ctx.today)
        kept.append((c, entries))
        cur = after
    return kept, refused, cur


# ---- what a date and a deck hold: names, days and counts ----

def sources(u, doc=None):
    """What's on a date, as a request says it: tag:, deck: and search: as
    written, a cut by its plan tag's name, picked notes and IDs by count."""
    tags = {t.get("id"): t for t in P.plan_tags(doc or {})}
    out = [f"tag:{t}" for t in u.get("tags") or []]
    out += [f"tag:{c.get('tag')} in {(tags.get(c.get('in')) or {}).get('name') or '?'}" for c in u.get("cut") or []
            if isinstance(c, dict)]
    out += [f"deck:{d}" for d in u.get("decks") or []]
    cut_q = {c.get("q") for c in u.get("cut") or [] if isinstance(c, dict)}
    out += [f"search:{q}" for q in u.get("search") or [] if q not in cut_q]
    for n, one, many in ((len(u.get("notes") or []), "picked note", "picked notes"),
                         (len(u.get("cards") or []), "single card", "single cards"),
                         (len(u.get("nids") or []) + len(u.get("cids") or []), "card by ID", "cards by ID")):
        if n:
            out.append(f"{n:,} {one if n == 1 else many}")
    return out


def _events(doc):
    return [e for e in (doc or {}).get("events") or [] if isinstance(e, dict) and e.get("id")]


def date_cards(u, tree=None, placed=None):
    """A date's cards: as this deck counts it (the builder's unitTotal), else the author's count."""
    if tree is not None:
        return B.unit_total(tree, u, placed if placed is not None else B.Placed())
    n = u.get("n")
    return n if isinstance(n, int) and not isinstance(n, bool) else None


def deck_rows(tree):
    """[(key, cards)]: the deck's tags then its subdecks, in its order, Due Crew's own tags left out."""
    if tree is None:
        return []
    return [(k, tree.n(k)) for k in sorted(tree.order, key=tree.order.get)
            if not B.path_of(k).lower().startswith("duecrew::")]

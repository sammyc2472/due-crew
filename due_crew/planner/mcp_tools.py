"""3.11.6 (Labs), Your AI app, wider: what the local MCP server (mcp.py) offers
past plans. Three switches, this computer's own (You › AI):

  numbers  my counts: today, the weeks ahead, when I'd finish, blocks, Insights,
           the cards I keep missing (ids and counts, never a card's words)
  cards    my cards' own words, read from this Anki when my AI app asks
  changes  things set up for me, each waiting in Anki for my yes

Never, at any setting: answering a review, deleting a note, editing a note
that's already there (but its tags), anything about my crew, sending a
plan, a cheer or a knock. Due Crew sends none of this anywhere: the AI app
reads it from this computer.

Pure: the tools' names and shapes, what an app is told about Due Crew
(start_here, the recipes, the prompts). mcp_host.Host does them in Anki
(ai_flow.py). Nothing here imports Anki."""

READ_MAX = 50
IDEAS_MAX = 40       # cards a read_cards call
FIND_MAX = 500      # card ids a find_cards call
NOTES_MAX = 50      # new notes a propose_cards call
FIELD_MAX = 5000    # a new note's field, characters
TEXT_MAX = 1500     # a field read back, characters
IDS_MAX = 2000      # cards a change names
WAITING_MAX = 20    # changes waiting at once
FILES_MAX = 20      # a change's pictures and sounds (ai_media.FILES_MAX)
FILE_MB = 5         # one of them (ai_media.FILE_BYTES)
BOXES_MAX = 20      # an image occlusion's boxes (ai_media.BOXES_MAX)
TIP_COUNT = 50      # tips a propose_tips call

DECK = {"type": "string", "description": "A deck's name or id. Left out: the deck picked in You › Insights."}
CARDS = {"type": "array", "maxItems": IDS_MAX, "items": {"type": "integer"}, "description": "Card ids (find_cards, stuck_cards)."}
EXAM = {"type": "string", "description": "The exam's name, or its day as YYYY-MM-DD. In a plan's text it's a line of its own: 2026-10-30 | exam | Block exam"}
WHY = {"type": "string", "maxLength": 200, "description": "One line the person reads beside it in Anki."}
FILE = {"type": "string", "description": "A picture or sound: the whole path of a file on this computer (~/Downloads/loop.png), "
                                          "or the bare name of a file this Anki's media already has (card_media and read_cards name them). "
                                          "Never a web address, never the file's bytes."}
MEDIA = {"type": "array", "maxItems": FILES_MAX, "description": "Pictures and sounds for this note, each put at the end of the field it names.",
         "items": {"type": "object", "required": ["file", "field"], "properties": {"file": FILE, "field": {"type": "string"}}}}
NOTE = {"type": "object", "required": ["fields"],
        "properties": {"fields": {"type": "object"}, "tags": {"type": "array", "items": {"type": "string"}}, "media": MEDIA}}

# how pictures and sound get onto a card: said once, in start_here and in every tool that takes them
MEDIA_HOW = (
    "Pictures and sound on a card. You name a file; Anki copies it into its media when the person says yes, never before. "
    "file is the whole path of a file on this computer (save or export the picture or clip to a file first, then give its "
    f"path), or the bare name of a file this Anki's media already has. Taken: PNG, JPEG, GIF, WebP; MP3, WAV, OGG, M4A; {FILE_MB} MB "
    f"a file, {FILES_MAX} files a change. A file is taken for what is in it, not its name. Not taken: a web address, base64, SVG, video. "
    "Don't write <img> or [sound:] into a field yourself: it is stripped. Give media: [{file, field}] and the file goes at "
    "the end of that field. If you can't write files to this computer, say so and ask the person to save the file and tell "
    "you its path. In Anki they see each picture and can play each sound before the yes, and can leave single cards out. "
    "Use a picture when it carries the fact (a diagram, a slide's figure, an ECG), not as decoration; only files the "
    "person gave you or you made for them.")
EDIT_HOW = (
    "A card the person already has. propose_edit changes one card and always waits for its own yes, with before and "
    "after shown; Yes to all never includes it. Adding media (a picture or sound at a field's end) you may propose when "
    "it helps. Changing a card's words you may propose ONLY when the person asked you for that change to that card: "
    "they_asked carries their own words asking, and they read it beside the change. Never reword on your own initiative, "
    "never to tidy, never many cards because one was asked: if you think a card should change, say why and ask first. "
    "A reword is find (the words there now, a stretch without formatting inside) and replace; everything else on the card "
    "stays. A shared deck's card may lose the change at that deck's next update: a tip or a new card lasts.")
OCCLUSION_HOW = (
    f"Image occlusion (Anki's own kind): propose_occlusion with one picture and up to {BOXES_MAX} boxes makes a card a box; while "
    "one is asked the others stay hidden. A box is {left, top, width, height, label}, each a fraction of the picture from 0 "
    "to 1: left and top are the box's top left corner (left 0.25 is a quarter of the way across from the left edge, top "
    "0.5 is halfway down). Cover the whole label's words and nothing else; boxes shouldn't overlap. Look at the picture "
    "itself before you place boxes: if you can't see it, or can't place them with confidence, say so instead of guessing. "
    "label says what the box hides (the person checks each box against it, and it goes on the card's back). They see every "
    "box drawn on the picture before the yes and can drop single boxes; one in the wrong place they move in Anki's editor.")

LEVEL = {}  # tool name -> the switch it needs ("" for none)


def _tool(level, name, description, props=None, required=()):
    LEVEL[name] = level
    schema = {"type": "object", "properties": dict(props or {})}
    if required:
        schema["required"] = list(required)
    # what an app goes by when it decides whether to ask before a call: a read is a read; a propose_ changes nothing
    # in the collection (it waits in Anki for the person's yes) and nothing here reaches outside this computer
    notes = {"readOnlyHint": level != "changes", "openWorldHint": False}
    if level == "changes":
        notes["destructiveHint"] = False
    return {"name": name, "description": description, "inputSchema": schema, "annotations": notes}


TOOLS = [
    _tool("", "start_here",
          "Call this first. What Due Crew is, what's switched on in this Anki, and the steps for the usual jobs "
          "(am I on track, make cards from my notes, a missed question, why do I keep missing these)."),
    # ---- numbers ----
    _tool("numbers", "on_track",
          "One call for 'am I on track?': today, the exam if set, the next 14 days, the finish line, the deck's blocks, "
          "the cards missed most, and each plan they follow set by set. Use it before the single tools below.", {"deck": DECK}),
    _tool("numbers", "plan_brief",
          "Call this before writing a new plan. Due Crew's own brief for planning on this deck: the exact line format, "
          "the rules, and this deck's tags with their card counts (names and counts, never a card's words). Then "
          "write the lines it asks for and give them to propose_plan as text.",
          {"deck": DECK, "name": {"type": "string", "maxLength": 60}, "start": {"type": "string", "description": "YYYY-MM-DD, next Monday unless said"},
           "finish_by": {"type": "string", "description": "YYYY-MM-DD"}, "exam": EXAM}),
    _tool("numbers", "plan_progress",
          "The plans this person follows, set by set, counted in this Anki: each set's day, its cards, how many are "
          "open (in their reviews) and how many they've seen, how many are young and mature, reviews due now, and "
          "how often they were right on its reviews these 30 days; and each plan's totals. A card on two sets counts "
          "in both: new_to_plan is a set's cards on no earlier set, and a plan's cards counts each once "
          "(cards_summed_over_sets and on_more_than_one_set say the difference). plan: a name or id, all unless said.",
          {"plan": {"type": "string"}}),
    _tool("numbers", "study_history",
          "This person's studying over time, from Anki's own log: answers, different cards, new cards started, minutes "
          "and right % on reviews. By day up to 60 days, by week beyond. days: 30 unless said (730 at most). "
          "deck: one deck; search: an Anki search (a tag, a plan set's tag) to count only those cards.",
          {"days": {"type": "integer", "minimum": 1, "maximum": 730}, "deck": DECK, "search": {"type": "string"}}),
    _tool("numbers", "today",
          "Today in Anki, a top deck a row with everything under it: due, new, answered and minutes so far; the exam "
          "date if one is set. decks says which subdeck the cards are in."),
    _tool("numbers", "decks",
          "This Anki's decks, a row each: its full path and id, whether it's a filtered deck, the cards in it "
          "directly and with its subdecks, and of those directly in it how many are new, learning, in review and "
          "suspended. A filtered deck: its searches, whether it reschedules, and the decks its cards came from. "
          "under: a deck to list below; find: words in the name. Counts only.",
          {"under": {"type": "string"}, "find": {"type": "string"}}),
    _tool("numbers", "week_ahead",
          "Reviews ahead for a deck, counted from this person's own log: each of the next 14 days' reviews, new "
          "cards and minutes.", {"deck": DECK}),
    _tool("numbers", "finish_line",
          "When this person finishes a deck, and each week's minutes till then, counted from their own log. Give a "
          "pace, a goal or a daily limit to try one; left out, their own choice in Anki. Returns the date, the "
          "ready-made paces (their last 4 and 12 weeks, what their exam needs, what a daily limit allows) and the "
          "numbers it was counted from.",
          {"deck": DECK, "pace": {"type": "integer", "minimum": 1, "maximum": 300, "description": "New cards a day."},
           "goal": {"type": "string", "enum": ["seen", "mature"]},
           "limit_minutes": {"type": "integer", "enum": [90, 120, 150, 180]},
           "high_yield_only": {"type": "boolean"}, "whole_deck": {"type": "boolean", "description": "Suspended cards too."}}),
    _tool("numbers", "simulate",
          "A what-if for finishing a deck on this person's real calendar, out to ten years: new_a_day (their own "
          "pace unless said), days_off (weekdays with no new cards), breaks (no new cards from a day to a day; reviews "
          "go on), pace_changes (a new pace from a day on) and blocks (a school block's cards started over its "
          "dates, on top of the pace; in_this_deck: they are among this deck's cards, so they count toward finishing). "
          "Returns the finish date, the busiest week and each week's new cards and minutes a day. Changes nothing: try "
          "two or three and compare.",
          {"deck": DECK, "new_a_day": {"type": "number", "minimum": 0, "maximum": 300},
           "goal": {"type": "string", "enum": ["seen", "mature"]}, "high_yield_only": {"type": "boolean"},
           "whole_deck": {"type": "boolean", "description": "Suspended cards too."},
           "days_off": {"type": "array", "items": {"type": "string", "enum": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]}},
           "breaks": {"type": "array", "maxItems": 40, "items": {"type": "object", "required": ["from", "to"], "properties": {
               "from": {"type": "string", "description": "YYYY-MM-DD"}, "to": {"type": "string"}}}},
           "pace_changes": {"type": "array", "maxItems": 40, "items": {"type": "object", "required": ["from", "new_a_day"], "properties": {
               "from": {"type": "string"}, "new_a_day": {"type": "number", "minimum": 0, "maximum": 300}}}},
           "blocks": {"type": "array", "maxItems": 40, "items": {"type": "object", "required": ["from", "cards"], "properties": {
               "name": {"type": "string"}, "from": {"type": "string"}, "to": {"type": "string"},
               "cards": {"type": "integer", "minimum": 1, "maximum": 50000}, "in_this_deck": {"type": "boolean"}}}}}),
    _tool("numbers", "blocks",
          "A deck by block (its own tags): cards, seen, left, hours left at this person's speed, and whether they "
          "are in it now, have been through it, or it is ahead.", {"deck": DECK}),
    _tool("numbers", "insights",
          "A deck's Insights: right % these two weeks and the two before, the topics not sticking, leeches.",
          {"deck": DECK}),
    _tool("numbers", "readiness",
          "Am I ready for my exam? The cards their next exam covers (their own exam date, or a plan's event, within "
          "three weeks), counted in this Anki: solid (started, and Anki shows them again before the day or has them "
          "at their target or better by then), slipping (started, not shown again before the day, and under their "
          "target by then: these are worth studying early), not seen (never answered), and, "
          "at their own pace, when the not-seen ones are all seen. Counts only, never a score: say cards, not a grade. "
          "Without FSRS it can only say seen and not seen.",
          {"deck": DECK}),
    _tool("numbers", "stuck_cards",
          "The cards this person misses most in a deck: id, lapses, interval, topic, suspended or not, and what kind "
          "of miss (never stuck: missed while learning; forgotten: was mature, missed lately; keeps lapsing; slow: "
          "right but long). Grouped by topic too, most missed first, so one weak idea shows as one row. Ids and "
          "counts only; read_cards has their words. search: an Anki search to look only there (a plan set's tag).",
          {"deck": DECK, "limit": {"type": "integer", "minimum": 1, "maximum": 200}, "search": {"type": "string"}}),
    _tool("numbers", "find_topics",
          "A deck's tags that hold these words, with card counts and how many are seen: where a lecture or a "
          "missed question lives.", {"deck": DECK, "words": {"type": "string"}}, ["words"]),
    _tool("numbers", "scheduled",
          "What's set up and waiting: lectures scheduled ahead (name, day, cards), the changes waiting for a yes, "
          "and what the person answered to the last ones (yes or no)."),
    _tool("numbers", "show_in_anki",
          "Opens Anki's browser on these cards (or a search) so the person sees them. Changes nothing.",
          {"cards": CARDS, "search": {"type": "string", "description": "An Anki search, in place of cards."}}),
    # ---- cards ----
    _tool("cards", "match_cards",
          f"One call for a whole lecture or set of notes: up to {IDEAS_MAX} ideas, each two to four key words, and for "
          "each the notes this deck already has, best first: a score, whether it's a direct match, a partial one or "
          "only mentions the words, the card of the note that tests the idea (a cloze note's other cards under "
          "same_note), its first field, suspended or not, seen or not. none_for: ideas with no direct match. Use it "
          "in place of find_cards and read_cards an idea at a time.",
          {"deck": DECK, "ideas": {"type": "array", "maxItems": IDEAS_MAX, "items": {"type": "string"}},
           "each": {"type": "integer", "minimum": 1, "maximum": 10, "description": "Cards an idea, 5 unless said."}}, ["ideas"]),
    _tool("cards", "find_cards",
          "An Anki search (Anki's own search words: deck:, tag:, is:suspended, rated:, prop:lapses>3, plain words). "
          f"Returns how many match and up to {FIND_MAX} card ids.",
          {"search": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": FIND_MAX}}, ["search"]),
    _tool("cards", "read_cards",
          f"Up to {READ_MAX} cards as this Anki has them: fields (plain text), tags, deck, note type, state, "
          "interval, lapses, reviews; and its ids: note_id, note_guid and card_number, and plan_pick, what a plan's "
          "add_picks op takes for this one card ([guid, number]: the same card in every follower's Anki, where "
          "a card id isn't).", {"cards": CARDS}, ["cards"]),
    _tool("cards", "card_media",
          "One card's pictures and sound, to look at or listen to: an ECG, a histology slide, a diagram, a heart "
          "sound. Up to 4 files a call, each as its own image or audio content; an image occlusion's hidden areas "
          "come as numbers (masks). For a card they keep missing whose words alone don't say why.",
          {"card": {"type": "integer"}}, ["card"]),
    _tool("cards", "card_history",
          "One card's reviews: day, answer (again, hard, good, easy), interval after, seconds.",
          {"card": {"type": "integer"}}, ["card"]),
    _tool("cards", "note_types",
          "This Anki's note types: name, fields, how many notes. What propose_cards writes into."),
    # ---- changes: each waits in Anki for a yes ----
    _tool("changes", "propose_open",
          "Unsuspend these cards. Waits in Anki (You › AI) for the person's yes; one undo takes it back.",
          {"cards": CARDS, "why": WHY}, ["cards"]),
    _tool("changes", "propose_tags",
          "Add tags to these cards' notes (and take off tags of the person's own). Waits for a yes.",
          {"cards": CARDS, "add": {"type": "array", "maxItems": 10, "items": {"type": "string"}},
           "remove": {"type": "array", "maxItems": 10, "items": {"type": "string"}}, "why": WHY}, ["cards"]),
    _tool("changes", "propose_study",
          "A filtered deck named `title`, the most missed first. Give cards, or a rule: missed_days (the cards "
          "answered Again in the last N days, 1 to 30) and/or search (an Anki search: a tag, a deck, prop:lapses>3), "
          "in `deck` when said. Only cards in their reviews. Waits for a yes.",
          {"cards": CARDS, "missed_days": {"type": "integer", "minimum": 1, "maximum": 30}, "search": {"type": "string"},
           "deck": DECK, "title": {"type": "string", "maxLength": 60}, "why": WHY}, ["title"]),
    _tool("changes", "propose_filtered_deck",
          "A change to a filtered deck they already have (decks lists them), waiting for their yes: do rebuild (fill "
          "it again from its search), empty (its cards go back to their decks; the deck stays), change (a new search, "
          f"limit up to {1000:,}, or whether answers reschedule; then rebuilt) or merge (from: another filtered deck, whose "
          "search this one takes on too and which is emptied). Never deletes a deck, a card or a review. A new one "
          "is propose_study.",
          {"deck": {"type": "string", "description": "The filtered deck's name or id."},
           "do": {"type": "string", "enum": ["rebuild", "empty", "change", "merge"]},
           "search": {"type": "string", "maxLength": 500}, "limit": {"type": "integer", "minimum": 1, "maximum": 1000},
           "reschedule": {"type": "boolean"}, "from": {"type": "string"}, "why": WHY}, ["deck", "do"]),
    _tool("changes", "propose_tips",
          "The person's own tip on a card they keep missing: one or two lines, theirs alone (not shared with "
          "their crew). Waits for a yes.",
          {"tips": {"type": "array", "maxItems": TIP_COUNT, "items": {
              "type": "object", "required": ["card", "text"],
              "properties": {"card": {"type": "integer"}, "text": {"type": "string", "maxLength": 280}}}}, "why": WHY}, ["tips"]),
    _tool("changes", "propose_cards",
          f"New notes, up to {NOTES_MAX}: a deck, a note type (note_types has them) and each note's fields by "
          "name. Look for one that exists first (find_cards). Waits for a yes; they are tagged from-ai. A note can carry "
          "pictures and sound: media: [{file, field}], file a path on this computer or the name of a file Anki's media "
          f"has, put at the end of that field ({FILE_MB} MB a file, {FILES_MAX} files a call; no web address, no <img> written "
          "by you). start_here's media_how has the whole of it.",
          {"deck": {"type": "string"}, "note_type": {"type": "string"},
           "notes": {"type": "array", "maxItems": NOTES_MAX, "items": NOTE},
           "why": WHY}, ["deck", "note_type", "notes"]),
    _tool("changes", "propose_edit",
          "A change to ONE card the person already has, waiting for its own yes with before and after shown. Two things "
          "it can do. (1) media: pictures or sound put at the end of a field. (2) A reword: find (the words on the card "
          "now, as read_cards shows them, with no formatting inside the stretch) and replace. A reword is ONLY for when "
          "the person asked you to change that card's words: they_asked is their own words asking for it, shown to them "
          "beside the change. If they didn't ask, don't call this with find: ask them, or use propose_tips or a new "
          "card. Never reword to tidy. One card a call. start_here's edit_how has the whole of it.",
          {"card": {"type": "integer", "description": "The card's id (find_cards, read_cards)."},
           "field": {"type": "string", "description": "The field that changes, by name (read_cards has them)."},
           "media": {"type": "array", "maxItems": FILES_MAX, "items": {"type": "object", "required": ["file"], "properties": {"file": FILE}}},
           "find": {"type": "string", "description": "Reword only: the words there now. It must be in the field exactly once."},
           "replace": {"type": "string", "description": "Reword only: what goes in find's place."},
           "they_asked": {"type": "string", "maxLength": 200, "description": "Reword only, required: the person's own words asking for this change."},
           "why": WHY}, ["card", "field"]),
    _tool("changes", "propose_occlusion",
          f"An image occlusion note of Anki's own kind: one picture (file) and up to {BOXES_MAX} boxes, a card a box. A box is "
          "{left, top, width, height, label} as fractions of the picture, 0 to 1, left and top its top left corner. Look "
          "at the picture before placing boxes and cover each label's words exactly; if you can't see the picture, say so "
          "instead of guessing. label: what the box hides. header: the picture's title. Waits for a yes, every box drawn "
          "on the picture first. start_here's occlusion_how has the whole of it.",
          {"deck": {"type": "string"}, "file": FILE, "header": {"type": "string", "maxLength": 120},
           "boxes": {"type": "array", "maxItems": BOXES_MAX, "items": {
               "type": "object", "required": ["left", "top", "width", "height"],
               "properties": {"left": {"type": "number", "minimum": 0, "maximum": 1}, "top": {"type": "number", "minimum": 0, "maximum": 1},
                              "width": {"type": "number", "minimum": 0, "maximum": 1}, "height": {"type": "number", "minimum": 0, "maximum": 1},
                              "label": {"type": "string", "maxLength": 80}}}},
           "extra": {"type": "string", "description": "Shown on the back, under the picture."},
           "tags": {"type": "array", "items": {"type": "string"}}, "why": WHY}, ["deck", "file", "boxes"]),
    _tool("changes", "propose_lecture",
          "A lecture, scheduled ahead, as one thing to say yes to: the cards the deck already has for it (cards), "
          f"new notes only for what's missing (deck, note_type, notes, up to {NOTES_MAX}), and its day. On a yes they "
          "are all tagged Lecture::<name>; the ones not in their reviews yet stay out until that morning, then open "
          "by themselves. date left out or today: they open at once. ideas: the lecture's ideas, each a few words of "
          "your own, with the cards of this lecture that test it (cards) or, where the deck had none, the new note you "
          "wrote for it (note: its place in notes, from 0). Always send ideas: the person opens it on what their deck has of the lecture, "
          "then the gaps with your new card for each, and can leave single cards out. An idea is covered or it's a gap: "
          "if the deck's cards miss part of one, write a card and it's a gap. covers: only the two counts, if you "
          "can't list the ideas.",
          {"name": {"type": "string", "maxLength": 60}, "date": {"type": "string", "description": "YYYY-MM-DD, the lecture's day"},
           "cards": CARDS, "deck": {"type": "string"}, "note_type": {"type": "string"},
           "notes": {"type": "array", "maxItems": NOTES_MAX, "items": NOTE},
           "ideas": {"type": "array", "maxItems": 60, "items": {"type": "object", "properties": {
               "idea": {"type": "string", "maxLength": 80}, "cards": CARDS, "note": {"type": "integer", "minimum": 0}}, "required": ["idea"]}},
           "covers": {"type": "object", "properties": {"have": {"type": "integer"}, "of": {"type": "integer"}}},
           "why": WHY}, ["name"]),
    _tool("changes", "propose_exam",
          "Set the person's exam date (their crew sees it the two weeks before). Waits for a yes.",
          {"date": {"type": "string", "description": "YYYY-MM-DD"}, "why": WHY}, ["date"]),
    _tool("changes", "propose_plan",
          "A new study plan, whole, as one thing to say yes to: name, deck, and text, the plan in the plan text format "
          "(plan_brief first: it has the format, the rules and this deck's tags. A line a set: '2026-10-05 | Heart failure | tag:Cardio::Heart_Failure | due 2026-10-09'; an exam: "
          "'2026-10-30 | exam | Block exam'; read_plan shows a plan this way, find_topics has this deck's tags). On a "
          "yes Due Crew makes it and starts it: each set's cards open on its morning. Nobody else sees it till they share it. check in the "
          "answer names tags that match no card. Tags and dates "
          "only, never a card's words. Without text: only finish_by, and Anki opens New plan with the date in for "
          "them to finish. To offer options, propose two or three, each named for what differs.",
          {"name": {"type": "string", "maxLength": 60}, "deck": DECK, "text": {"type": "string"},
           "finish_by": {"type": "string", "description": "YYYY-MM-DD"}, "exam": EXAM, "why": WHY}),
    _tool("changes", "take_back",
          "Take back one change of yours that still waits for their yes: a mistake in it, or a better one to propose in its "
          "place. id: what the propose_ call answered as waiting (scheduled lists them). It can't undo what they said yes to.",
          {"id": {"type": "string"}}, ["id"]),
]

NAMES = tuple(t["name"] for t in TOOLS)

OFF = {"numbers": "My numbers is off in Anki. They turn it on in You › AI.",
       "cards": "Reading cards is off in Anki. They turn it on in You › AI › My cards.",
       "changes": "Changes are off in Anki. They turn them on in You › AI › Changes, with my yes."}

WAITS = "Not done yet: it waits in Anki for their yes (You › AI). Tell them it's there."

ABOUT = (
    "Due Crew is an Anki add-on: a friends board, study plans, and each person's own numbers (Insights, Reviews "
    "ahead, when they would finish). This is their Anki, on their computer. You read it and set things up; they study. "
    "Words Due Crew uses: a plan (cards opened on dates), a set (a plan's date), a block (a part of a deck, by its "
    "tags), a tip (their own line on a card they keep missing), unsuspended (never unlocked), their crew (friends; "
    "nothing about them is here). Say numbers plainly and give the date first. Never answer reviews for them, never "
    "delete notes, and don't rewrite a shared deck's cards: make a new card or a tip instead. A card they have changes "
    "only through propose_edit, one card and one yes at a time, and its words only when they asked you to.")

RECIPES = [
    {"job": "Am I on track? When will I finish?",
     "steps": ["on_track once: it has today, the weeks ahead, the finish line, the blocks and the stuck cards",
               "finish_line again only to try another pace or a daily limit",
               "say the date, what a day costs, and the one change that helps most",
               "propose_plan or propose_exam if they want it set up"]},
    {"job": "Am I ready for my exam?",
     "steps": ["readiness once: solid, slipping and not seen",
               "say the counts and the day first, then the one thing to do: the slipping cards first",
               "suspended_not_counted, when it's there: say how many cards the counts leave out, and ask if the exam covers them",
               "studying the slipping ones is one press in Anki: You › Insights, Study",
               "insights for the topics not sticking; propose_study with one's search if they want it lined up; never call it a score or a grade"]},
    {"job": "Tomorrow's lecture (or any lecture ahead): slides or notes in, cards ready that morning",
     "steps": ["match_cards once, with every idea in the slides: a big deck usually has the card already",
               "look_at names the ideas with a likely card: read it, it usually is the card. none_for names the real gaps",
               "keep only the cards that really test each idea, with their same_note cards when the whole note fits",
               "note_types, then write new notes only for what's missing, one fact a card",
               "propose_lecture once, with the lecture's name and day, the cards found, the new notes, and ideas "
               "(each idea with its cards, or the new note written for it)",
               "say what waits in Anki and the day it opens; scheduled lists what's already set up"]},
    {"job": "My syllabus, calendar or block into a plan",
     "steps": ["plan_brief once, for the deck: the line format, the rules, and the deck's tags with their counts",
               "find_topics only for a lecture the brief's tags don't settle",
               "propose_plan with name, deck and text, a line a set (date | name | tag:...); two or three if they want options",
               "if it answers with check, a tag there matches no card: fix it, take_back the first and propose again",
               "say it waits in Anki: one yes makes it and starts it, and each set's cards open on its morning",
               "add_to_changes instead, when it belongs on a plan they already write (read_plan first)"]},
    {"job": "Make cards from my notes, no date",
     "steps": ["match_cards once, with every idea", "propose_open for the ones that exist and are suspended",
               "note_types, then propose_cards only for what's missing", "propose_tags so they share a tag"]},
    {"job": "Cards with a picture or a sound (a slide's figure, a diagram, a heart sound)",
     "steps": ["get the picture or clip into a file on this computer and know its whole path (if you can't write files, "
               "ask them to save it and tell you the path); card_media names the files a card of theirs already has",
               "note_types, then propose_cards with media: [{file, field}] on each note that needs one",
               "a labelled figure to learn label by label: propose_occlusion, one picture, a box a label",
               "say what waits in Anki: they see each picture and can play each sound before the yes"]},
    {"job": "Add a picture to this card / fix this card's wording (a card they have)",
     "steps": ["read_cards for its fields as they are",
               "a picture or sound: propose_edit with card, field and media",
               "its words: only if they asked for that change. propose_edit with find, replace and they_asked (their words)",
               "one card a call; each waits for its own yes with before and after shown"]},
    {"job": "I missed this practice question",
     "steps": ["find_cards on the concept", "read_cards to pick the cards that test it",
               "propose_open the suspended ones, propose_study the rest", "propose_tips with one line on why they missed it"]},
    {"job": "Why do I keep missing these?",
     "steps": ["insights", "stuck_cards", "read_cards and card_history on the worst few",
               "name the pattern (two look-alikes, a list too long, a card too wordy)",
               "propose_tips, and propose_cards for a split if a card is the problem"]},
    {"job": "Plan my week",
     "steps": ["today", "week_ahead", "list_plans and read_plan for a plan they follow",
               "say which days are heavy and what to move"]},
    {"job": "Change a plan I write",
     "steps": ["list_plans", "read_plan", "deck_tags", "ops_vocabulary", "preview_changes", "add_to_changes"]},
]

CAN = (
    "What you can do here, each in as few calls as it takes:\n"
    "- Am I on track? on_track, one call: today, the next two weeks, the finish date, the deck's blocks, the cards "
    "missed most, and each plan they follow set by set. study_history has the weeks behind them.\n"
    "- Am I ready for my exam? readiness, one call: the cards in their reviews as solid, slipping and not seen, and how many "
    "suspended ones those counts leave out. Say both.\n"
    "- What am I weak on? stuck_cards: each card's kind of miss, grouped by topic. read_cards has their words.\n"
    "- A lecture or notes into cards: match_cards once with every idea (the deck usually has the card), read the "
    "likely ones it names in look_at, write new ones only for the real gaps (none_for), then propose_lecture once with its day and ideas: each "
    "idea with its cards, or the new note written for it, so they see what their deck covers.\n"
    "- Drill my misses: propose_study with a rule (missed_days, a search), no card ids needed.\n"
    "- Their materials into a plan (a syllabus, a calendar, a block's lectures): plan_brief first (the format and "
    "the deck's tags), then a new one whole with propose_plan (name, deck, text: a line a set); onto one they write with add_to_changes, where they review and send. Offer "
    "options as two or three proposals. A yes starts the plan: each set's cards open on its morning. list_plans, read_plan and plan_progress read what's there. preview_changes "
    "warns of a tag that matches no card; read_cards gives a card's plan_pick for a set that names single cards.\n"
    "- When will I finish if...? simulate: their breaks, days off, a pace that changes, each school block's cards on its dates. "
    "finish_line is the quick answer at one pace.\n"
    "- A card that's a picture or a sound: card_media shows it to you. A filtered deck they have: propose_filtered_deck "
    "rebuilds, changes, merges or empties it.\n"
    "- Where are my cards? decks: every deck and filtered deck, the cards in it and below it.\n"
    "- A picture or sound on a new card: propose_cards with media (a file's path on this computer). A labelled figure, "
    "label by label: propose_occlusion. A card they have: propose_edit, to add media, or to reword only when they asked "
    "for that. start_here's media_how, edit_how and occlusion_how say exactly how.\n"
    "Rules: every propose_ changes nothing by itself. It waits in Anki (You \u203a AI) for their yes, so tell them "
    "it's there; take_back removes one of yours that was wrong before you propose it again. A tool whose switch is off says so: tell them where to turn it on, don't work around it. Never "
    "answer reviews, delete notes or rewrite a shared deck's cards. Nothing here is about their friends. "
    "Give the date or the number first, then one thing to do. start_here has what's switched on and every job's steps.")

# what a person pastes into an app that doesn't show a server's own briefing or prompts
FIRST_MESSAGE = ("Use the Due Crew tools for my Anki. Call start_here, then tell me in five short lines what you can "
                 "do for me with them, and what's switched off. Then check if I'm on track (on_track) and give me the "
                 "date first.")


PROMPTS = [
    {"name": "what_can_you_do", "description": "What can you do with my Anki?", "text": FIRST_MESSAGE},
    {"name": "on_track", "description": "Am I on track to finish before my exam?",
     "text": "Use Due Crew. Call on_track (it has today, finish_line, the blocks and my plans). Tell me the date I finish at my pace, "
             "what my exam would need, and the one change that helps most. Short."},
    {"name": "cards_from_notes", "description": "Turn my notes into cards, without doubling what my deck has",
     "arguments": [{"name": "notes", "description": "Your notes or slides, pasted", "required": True}],
     "text": "Use Due Crew. For each idea in the notes below, look for a card my deck already has (match_cards, "
             "once, with every idea). Propose opening the ones that exist, and new cards only for what's missing.\n\n{notes}"},
    {"name": "lecture", "description": "Get a lecture's cards ready for its day",
     "arguments": [{"name": "name", "description": "The lecture's name", "required": True},
                   {"name": "date", "description": "Its day, YYYY-MM-DD", "required": True},
                   {"name": "slides", "description": "The slides or notes, pasted (or attach them)", "required": False}],
     "text": "Use Due Crew. Lecture: {name}, on {date}. For each idea in the slides, find the cards my deck already has "
             "and write new ones only for the gaps. Then propose it as one lecture (propose_lecture, with ideas) so the cards open "
             "that morning. Tell me how much my deck already covered.\n\n{slides}"},
    {"name": "missed_question", "description": "I missed a practice question: line up the cards for it",
     "arguments": [{"name": "question", "description": "The question and what you picked", "required": True}],
     "text": "Use Due Crew. Find my cards on the concept behind this question, propose opening or studying them, and "
             "propose one tip on why I missed it.\n\n{question}"},
    {"name": "why_missing", "description": "Why do I keep missing these cards?",
     "text": "Use Due Crew. Call insights and stuck_cards, read the worst few and their history, name the pattern, "
             "and propose tips or better cards."},
]


def start_here(switches, version="", plans=True):
    """What an app is told first: Due Crew in a paragraph, what's on here, the tools by switch, the steps."""
    on = {k: bool(switches.get(k)) for k in ("numbers", "cards", "changes")}
    by = {k: [n for n in NAMES if LEVEL[n] == k] for k in on}
    return {"due_crew": ABOUT, "version": str(version or ""),
            "on_here": on,
            "tools": {"numbers": by["numbers"], "cards": by["cards"], "changes": by["changes"],
                      "plans": ["list_plans", "read_plan", "deck_tags", "ops_vocabulary", "preview_changes", "add_to_changes"] if plans else []},
            "off_means": "A tool whose switch is off says so. Tell the person where to turn it on (You › AI in Anki); don't work around it.",
            "changes": WAITS,
            "media_how": MEDIA_HOW, "edit_how": EDIT_HOW, "occlusion_how": OCCLUSION_HOW,
            "recipes": RECIPES}


def briefing():
    """What an app is told when it connects (the server's instructions) and what its `what_can_you_do` prompt says."""
    return ABOUT + "\n\n" + CAN


def instructions(base):
    return base + "\n\n" + briefing()


def prompt(name, args):
    """An MCP prompt's messages, or None."""
    p = next((x for x in PROMPTS if x["name"] == name), None)
    if p is None:
        return None
    text = p["text"]
    for a in p.get("arguments") or []:
        text = text.replace("{" + a["name"] + "}", str((args or {}).get(a["name"]) or "")[:20000])
    return {"description": p["description"], "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}


def prompt_list():
    return [{k: p[k] for k in ("name", "description", "arguments") if k in p} for p in PROMPTS]

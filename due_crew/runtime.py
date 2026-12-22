"""What Due Crew remembers while Anki is open: every name `app._state` may hold, in one place.

A module that wants to remember something says so here first, in the group that says how long it lasts
(test_every_shared_value_is_declared checks it). Nothing here is written to disk (store.py does that)
and nothing needs Anki.

- MINE: about this profile, its collection or its account. Emptied at every profile switch, sign-in and
  sign-out, so one person's numbers are never another's. There from the start, at its value here.
- WORKED_OUT: the same, but there only once it's been worked out (`.get(name)` is None till then).
- SCREEN: about what's drawn right now, or this sitting. A profile switch leaves it: the page, the
  window or the timer it describes ends by itself, or carries its own generation.
"""

# name: how to make its first value
MINE = {
    # the board, as last fetched
    "entries": lambda: None, "days": dict, "decks": dict, "labels": list, "tomorrow": str,
    "pending": list, "ts": float, "prev_label": str, "prev_counts": dict,
    "prev_streaks": dict, "streak_said": dict, "board_shown": bool,
    "my_friends": list,
    "squad": lambda: {"id": "", "data": None, "day": "", "ts": 0.0, "state": "loading"},
    "knocks": list,             # [(sender_uid, name, squad_id)] awaiting my add
    "sync_error": bool,         # the last upload/fetch failed; the footer says so
    "decks_day": str,           # the day shared-deck docs last rode a board fetch
    "decks_ts": float,          # when the Decks tab last fetched them itself
    "my_code": str,             # my friend code, for Copy invite on a solo board
    "milestones": list,         # [(uid, name, days)]: a crewmate's 100/365-day streak, today
    "anki_synced": bool,        # an AnkiWeb sync finished since the profile opened
    "notice": lambda: None,     # 3.2.1: the admin's notice, {id, text, link}
    "squads_left": set,         # 3.6: squads I left this session, which heal_squads never brings back
    # what's open in the board's place
    "settings_tab": lambda: None,     # 3.5.0: Settings open in the board, on this tab
    "bingo_open": bool,               # 3.6: the squad's bingo card
    "team_bingo_open": lambda: None,  # 3.7.3: the plan whose team bingo card is open
    "closet_open": lambda: None, "closet_new": lambda: None,  # 3.8.2: Pip's closet, and what just came for it
    "wrapped_open": lambda: None,     # 3.9.0: your Wrapped
    # my account's settings
    "settings_ready": bool,     # 2.13: they were pulled (or can't be)
    "settings_pulling": bool,
    "settings_failed_ts": float,  # when a pull last failed for want of a network
    # study rooms
    "room_dismissed": set,      # invites waved off this session
    "room_skip": lambda: None,  # (room key, round): the break I skipped
    "room_break": bool,         # the break is on screen (review shortcuts are off)
    "room_refreshed": lambda: None,  # (room key, round): that break's one refresh
    # plans, counted here
    "plan_progress": dict,      # 3.1: {plan id: {unit id: [opened, seen, total]}}
    "plan_load": dict,          # 3.7.81: {plan id: {unit id: [seen, open, locked]}}, my days
    "plan_session": dict,       # 3.2: {plan id: today's session}, for plans on my schedule
    "plan_updates": dict,       # 3.7.3: {plan id: {n, names, units}}: an update's cards, waiting for Open
    "plans_midday": bool,       # 3.7.3: an update came while reviewing; it waits for the Decks screen
    "plans_morning": lambda: None,  # 3.8.0: {awaiting, fresh}: the morning came off the Decks screen; it waits for it
    # a plan's squad, bingo
    "bingo_mine": lambda: None,  # 3.6: {wk, play, progress}: my week as worked out at the sync (progress never sent)
    "team_view": dict,          # 3.7.3: {plan id: {at, data, state}}: the team as its tab last fetched it
    "team_draft": dict,         # 3.7.3: {plan id: text}: Ask, filled in from Insights
    # Insights and Reviews ahead, worked out here and never sent. By deck id, and the Default deck is 1 in
    # every collection (3.9.2's audit)
    "insights": dict,           # 3.8.0: {deck id: {at, view, key}}
    "you_decks": lambda: None,  # 3.8.0: {at, list}: Insights' decks, as its picker shows them
    "map_at": dict, "leech_view": dict, "leech_open": dict, "leech_line": dict,
    "ahead_open": dict,         # 3.11.8: {deck id: open}: Reviews ahead's chart, opened with See six weeks
    "ahead_day": dict, "ahead_line": lambda: None, "ahead_asked": set,
    "ahead_log": lambda: None,  # 3.11.8: {did, day, first, log}: the day's read of the log, till the track record has used it
    # 3.11.6: the finish forecast's reads of this collection (for my AI app), and the AI tab
    "finish_cards": dict, "finish_day": dict, "finish_ex": dict,
    "ai_log": list, "ai_store": lambda: None, "ai_guide": str, "ai_met": bool, "ai_more": bool,
    "ai_making": lambda: None, "ai_sync": lambda: None,
}

WORKED_OUT = {
    "offline",          # 3.9.9: Due Crew couldn't be reached; the board says so on top
    "calm_days",        # (day, how many days since my first answer)
    "ai_open", "ai_ideas",  # the change that's open on the AI tab, and the one whose ideas are
    # Due: each (what it was read from, the answer)
    "due_reviews", "due_misses", "due_miss_topics", "due_suggest",
    # You › Plans, and today's dates in it
    "plan_parts", "plan_sibs", "plan_later", "plan_today", "plan_picks",
    "plan_pace",        # (day, my pace): 28 days of this collection's answers
    "plan_reviews",     # ((mod, day), {day: n})
    "plan_week",        # {plan id: weeks from this one} the tab is turned to
    "plan_focus",       # {plan id: day} jumped to
    "load_moved",       # (plan id, unit id): the load view's last Move, for Put it back
    # the fifteen: this collection's day
    "fifteen_studied", "fifteen_usual",
    "pic_log",          # {gen, days}: my days, for a picture I share
}

SCREEN = {
    "hook_drew", "board_loading", "tree_only", "dance_view",   # this page of the Decks screen (glue/render.py)
    "room_card", "share_card", "map_card",                     # a card or window that's out now
    "due_toast", "back_timer", "study_walk",                   # a line on Due, its timer, Study today's walk
    "ins_job", "ins_warm", "line_job", "ahead_warm",           # work in steps: each stops at its own generation
    "ai_thumbs",                                               # a picture made small, by what's in it
    "joy_moves", "hw_bats",                                    # what has played once
    "sev_banner", "sev_cheer", "sev_hello", "sev_last", "sev_peeked", "sev_rang", "sev_shown",  # Pip's moves
}


def whole(steps):
    """What a job in steps (a generator that stops between its parts) comes to, run here and now to its end."""
    while True:
        try:
            next(steps)
        except StopIteration as e:
            return e.value


class State(dict):
    """`app._state`: a plain dict to everyone who reads it."""

    def __init__(self):
        super().__init__()
        self.reset()

    def reset(self, **keep):
        """Another profile or account: everything of the last one's goes (MINE, WORKED_OUT), but for `keep`."""
        self.update({name: make() for name, make in MINE.items()})
        for name in WORKED_OUT:
            self.pop(name, None)
        self.update(keep)

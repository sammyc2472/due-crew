"""What gets used (3.9.9; its own table since 3.11.8): which part a press belongs to.

Pure. errs.py counts a part once a day a person ("did:<part>", with "did:any" for a day the board was up),
errs_flow.py says when it may. Until 3.11.8 a press was matched by its first letters ("plan" was Plans, "due" was
Due), so putting a line away, folding a box or saying OK counted as using the part, and a dozen presses had no part
at all. Now every command a page of ours can send is named here once, under the part it uses or under NOT, and
test_every_press_has_its_part fails on one that's in neither. The codes changed with it (use: until then), so the
old counts and these are never added together.

Two kinds of part: a look ("see.plans": a tab opened) and a deed ("plans", "planstudy": something done there), so
a tab people open and leave alone shows as that. What nobody presses (reading the board, a morning that opens
cards by itself) isn't here: the admin page has who has what set up from the server beside these."""

LOOKS = {  # a tab's command -> {its value: part}
    "period": {"today": "see.today", "week": "see.week", "decks": "see.decks", "squads": "see.squads"},
    "duetab": {"upcoming": "see.upcoming", "later": "see.later", "plans": "see.plans", "insights": "see.insights", "party": "see.party", "ai": "see.ai"},
}
LOOK_ELSE = {"duetab": "see.due"}  # You › Today

DEEDS = {  # part: the presses that use it
    # the day
    "study": "duestudy duego",  # Study what's next, a deck's row
    "due": "dueadd duetick dueitem duedo duetodo duelink",
    # plans: studying from one, running one, making one (the plan window counts itself: planwin)
    "planstudy": "planstudy planstudyday planstudydate planlinestudy planpacestudy planquiz plantopicstudy",
    "plans": "plannow planbrowse planleft plantopic planputback planmove planmoveback planmoveto planreset planskip "
             "planunskip plancatch plancatchstop planbehind planexam planunslide planjump planweek planpick planshift "
             "plansite planlibrary planresume planmenu planpaceopen planopened planleech planown planby planpaceundo "
             "planpaceback plantags planupdopen plandeck planlook plansched planlimit planspread planleave planpush "
             "planinvite planundo plannottoday plansync planfollowcode planopennew planmake planyours plannew planstart",
    "plansquad": "planteamjoin planteamask planteamreply planteamhelped planteamremove planteamreport planteamcard "
                 "planteamretry planteambingo squadplan",
    # my numbers
    "insights": "youins insdeck insstudy insbrowse insmap insmapup insmapall insmapby insmapshare insleeches insleech "
                "insaheadon insaheadsee exampick scopepick",
    "heatmap": "heatday hmday hmback hmcrew",
    # the crew
    "cheers": "cheersend cheerback roomcheer milestonecheer luckline luckthanks",
    "profile": "profile rowmenu",
    "friends": "friends copyinvite addcode addback",
    "status": "status emoji",
    "squads": "squad squadadd squadinvite squadlock squadkick squadblock squadfounder squadshare squaddrop "
              "ecard knock",
    "bingo": "bingo bingocopy",
    "crewdecks": "decks",
    "share": "sharetoday shareweek sharecrewweek sharemonth shareyear monthcopy wrapcopy planjoyshare scrapshare",
    "rooms": "roomopen roomjoin roomleave roomstudy roomshare roomcard",
    "fifteen": "room15 room15menu room15five room15now",
    "asks": "knowsask knowsanswer knowsasked knowsreply askedsee tricktip",
    "tips": "knowstip hookadd knowshelped",
    # for fun
    "songs": "songsearch songuse songkeep songlisten songapp songapple",
    "dance": "dancechip danceshow dancemotion",
    "fridge": "fridgemove fridgedown fridgeback",
    "closet": "closet closetwear closettab closetoff",
    "scrapbook": "scrapbook scrapyear scrappin scrapdel scrapempty",
    "party": "party",  # picking its cards; a table opened is partyhost
    # the rest
    "magic": "magic",
    "aiapp": "aiapp",
    "outloud": "outloud",  # hear one, get it; a session started counts itself here too
    "look": "look lookopen",
    "deckdetail": "deckdetail",
    "settings": "settings",
}

NOT = {  # why it's no part's: the presses
    "the page sends it by itself": "css typing veil veiltap onishow dancebar roomtick roombreakend",
    "putting a line, a card or a note away": "usetold usesee sharetold sharesee livetold livesee startx pastx calmx "
        "noticex evedismiss wrapdismiss monthdismiss wrappedx milestonex askedx askedagainx thankx duex knockmute "
        "planjoyx planofferx planok planpostok planidsok planasideok plantagsok planupdlater planteamno planlineoff "
        "roomx roomdonex room15x roomcardoff songaskoff closetnew closethw insaheadx insaheadoff magichow",
    "leaving, folding or closing": "duefold dancefold dancehide songclear roomtuck knowsbar roomskip room15stop "
        "bingoback planteambingoback planteamleave squadleave closetclose scrapclose emojipickeroff setclose unask",
    "a menu or picker: what's picked in it counts": "sharemenu cheerpick emojipicker",
    "how the board is set out": "sort calmall calmopen dueshow",
    "a step in Settings, or the board's own": "refresh setup privacypage errsee noticeopen sheet settab set settabs "
        "setlabel setprivacy setexam setscope setaway setreset setname setemoji setstatus setsquads setsignout "
        "setdelete setsignin setfeedback",
}

# values that make a part's press none: turned off, put away, folded
ARGS_NOT = {"aiapp": ("off", "no", "dis", "more"), "outloud": ("told", "later", "stop", "close", "remove", "start"), "party": ("find", "clear", "drop", "forget"), "deckdetail": ("0",),
            "hmcrew": ("0",)}
# a fold's press that opens it
OPENS = {("dancefold", "0"): "dance", ("knowsbar", "open"): "asks"}

# counted where they happen, not by a page's press: the board was up; the plan window opened; a party's table opened; an
# answer with two buttons; an AI app read or asked for something; one of ours in Browse's right-click menu
ELSEWHERE = ("any", "planwin", "partyhost", "twobuttons", "aiasked", "browse")

_PART = {cmd: part for part, cmds in DEEDS.items() for cmd in cmds.split()}
_NOT = {cmd for cmds in NOT.values() for cmd in cmds.split()}
PARTS = tuple(sorted(set(DEEDS) | set(ELSEWHERE) | set(LOOK_ELSE.values()) | {p for m in LOOKS.values() for p in m.values()}))


def part_of(cmd, arg=""):
    """The part a press uses, or None."""
    cmd, arg = str(cmd or ""), str(arg or "")
    if cmd in LOOKS:
        return LOOKS[cmd].get(arg, LOOK_ELSE.get(cmd))
    if (cmd, arg) in OPENS:
        return OPENS[(cmd, arg)]
    if arg in ARGS_NOT.get(cmd, ()):
        return None
    return _PART.get(cmd)


def known(cmd):
    """The table has this command, as a part's or as nobody's."""
    return cmd in LOOKS or cmd in _PART or cmd in _NOT


def twice():
    """Commands the table has in two places (none, by the test)."""
    seen, out = set(LOOKS), []
    for cmds in list(DEEDS.values()) + list(NOT.values()):
        for c in cmds.split():
            if c in seen:
                out.append(c)
            seen.add(c)
    return out

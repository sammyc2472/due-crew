"""3.11.6 (Labs), You › AI: my AI app's switch on this computer, what it may do (my numbers, my cards, changes
with my yes), the changes waiting for that yes, how to connect an app, and what it did lately
(ai_flow.tab_view; planner/mcp_tools.py has what an app is offered).

A part of the board (due_crew/board/, 3.9.8): see its __init__. Its words are English only while it's in
Labs (docs/languages.md: not wrapped yet)."""

import html as _html
import re

from .base import _pycmd, button_reset

AI_TAB = ("ai", "AI")

AI_CSS = """
    #due-crew .dc-ai { display: grid; gap: 12px; text-align: left; font-size: 12.5px; color: var(--dc-ink); }
    #due-crew .dc-ai a { color: var(--dc-accent); font-weight: 700; text-decoration: none; }
    /* the board's own controls: one pill for the thing to do, words for the rest (Party's Start, Settings' switch) */
    #due-crew .dc-ai a.bt { background: var(--dc-accent); color: var(--dc-accent-ink); border-radius: 99px; padding: 4px 16px; white-space: nowrap; }
    #due-crew .dc-ai a.b2 { color: var(--dc-muted); }
    #due-crew .ai-off { display: grid; gap: 8px; justify-items: start; padding: 4px 0; }
    #due-crew .ai-off b { font-size: 14px; }
    #due-crew .ai-off span { color: var(--dc-muted); max-width: 46em; }
    #due-crew .ai-h { font-size: 11px; font-weight: 700; letter-spacing: .05em; text-transform: uppercase; color: var(--dc-muted); margin-bottom: 5px; }
    #due-crew .ai-box { border: 1px solid var(--dc-line); border-radius: 9px; overflow: hidden; }
    #due-crew .ai-row { display: flex; align-items: center; justify-content: space-between; gap: 6px 14px; padding: 7px 11px; }
    #due-crew .ai-row + .ai-row { border-top: 1px solid var(--dc-line); }
    #due-crew .ai-l { display: grid; gap: 1px; min-width: 0; }
    #due-crew .ai-l small, #due-crew .ai-note { color: var(--dc-muted); font-size: 11.5px; }
    #due-crew .ai-l small.ln { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--dc-ink); }
    #due-crew .ai-note { margin-top: 6px; }
    #due-crew .ai-r { display: flex; align-items: center; gap: 14px; flex: none; }
    #due-crew .ai-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: var(--dc-accent); margin-right: 6px; vertical-align: 1px; }
    #due-crew .ai-dot.no { background: var(--dc-faded); }
    #due-crew .ai-dot.wait { background: var(--dc-hours); }
    #due-crew .ai-apps .ai-l small { margin-left: 13px; }
    __TG__
    #due-crew .ai-tg::after { content: ""; position: absolute; top: 2px; left: 2px; width: 13px; height: 13px; border-radius: 50%; background: var(--dc-bg); }
    #due-crew .ai-tg.on { background: var(--dc-accent); }
    #due-crew .ai-tg.on::after { left: 15px; }
    #due-crew .ai-tg:focus-visible { outline: 2px solid var(--dc-accent) !important; outline-offset: 2px; }
    #due-crew .ai-g { margin-top: 7px; }
    #due-crew .ai-g code { font: inherit; color: var(--dc-muted); overflow-wrap: anywhere; }
    #due-crew .ai-log { color: var(--dc-muted); font-size: 11.5px; display: grid; gap: 2px; }
    #due-crew .ai-log i { font-style: normal; display: inline-block; min-width: 74px; }
    /* 3.11.7: a change's pictures and sound before the yes (the strip; Look opened in place; before and after; an occlusion's boxes) */
    #due-crew .ai-strip { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-top: 5px; }
    #due-crew .ai-th { width: 44px; height: 34px; border-radius: 5px; border: 1px solid var(--dc-line); background: var(--dc-well); object-fit: cover; flex: none; display: block; }
    #due-crew .dc-ai a.ai-snd { display: inline-flex; align-items: center; gap: 5px; height: 22px; padding: 0 9px; border-radius: 99px; background: var(--dc-well);
        color: var(--dc-muted); font-size: 11.5px; font-weight: 400; max-width: 170px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
    #due-crew .dc-ai a.ai-snd::before { content: ""; flex: none; border-left: 7px solid var(--dc-accent); border-top: 4.5px solid transparent; border-bottom: 4.5px solid transparent; }
    #due-crew .ai-open { border-top: 1px solid var(--dc-line); }
    #due-crew .ai-nc { display: grid; grid-template-columns: 132px minmax(0, 1fr) auto; gap: 12px; padding: 10px 11px; align-items: start; }
    #due-crew .ai-nc.plain { grid-template-columns: minmax(0, 1fr) auto; padding-top: 8px; padding-bottom: 8px; }
    #due-crew .ai-nc u, #due-crew .ai-l .ln u { text-decoration-color: var(--dc-accent); text-decoration-thickness: 2px; text-underline-offset: 2px; }
    #due-crew .ai-nc + .ai-nc { border-top: 1px solid var(--dc-line); }
    #due-crew .ai-pic { width: 132px; height: 96px; border-radius: 7px; border: 1px solid var(--dc-line); background: var(--dc-well); object-fit: contain; display: block; }
    #due-crew .ai-pic.none { display: flex; align-items: center; justify-content: center; color: var(--dc-faded); font-size: 11.5px; border-style: dashed; background: none; }
    #due-crew .ai-tx { display: grid; gap: 4px; min-width: 0; overflow-wrap: anywhere; }
    #due-crew .ai-tx small { color: var(--dc-muted); font-size: 11.5px; }
    #due-crew .dc-ai a.ai-x { color: var(--dc-muted); font-size: 15px; line-height: 1; padding: 2px 4px; }
    /* 3.11.8, lecture coverage: what the deck has of the lecture's ideas, the gaps, the rest folded */
    #due-crew .ai-cv { display: grid; gap: 7px; padding: 11px 11px 4px; }
    #due-crew .ai-cv b { font-size: 14px; }
    #due-crew .ai-cvb { display: block; height: 9px; border-radius: 5px; overflow: hidden; background: var(--dc-hours); }
    #due-crew .ai-cvb i { display: block; height: 100%; background: var(--dc-accent); }
    #due-crew .ai-cvh { font-size: 11px; font-weight: 700; letter-spacing: .05em; text-transform: uppercase; color: var(--dc-muted); padding: 8px 11px 6px; }
    #due-crew .ai-open .ai-cvh + .ai-nc, #due-crew .ai-open .ai-cvh + .ai-row, #due-crew .ai-open .ai-nc + .ai-row,
    #due-crew .ai-open .ai-cv + .ai-row { border-top: 1px solid var(--dc-line); }
    #due-crew .ai-cvi { padding-left: 24px; }
    #due-crew .ai-ba { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 6px; }
    #due-crew .ai-ba > span { display: grid; gap: 3px; align-content: start; border: 1px solid var(--dc-line); border-radius: 7px; padding: 7px 9px; min-width: 0;
        overflow-wrap: anywhere; white-space: pre-line; }
    #due-crew .ai-ba > span + span { border-color: var(--dc-accent); }
    #due-crew .ai-ba small { white-space: normal; }
    #due-crew .ai-warn { color: var(--dc-hours); font-size: 11.5px; margin-top: 4px; }
    #due-crew .ai-io { display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr); gap: 14px; padding: 11px; align-items: start; }
    #due-crew .ai-iop { position: relative; border: 1px solid var(--dc-line); border-radius: 7px; overflow: hidden; line-height: 0; background: var(--dc-well); min-height: 60px; }
    #due-crew .ai-iop img { width: 100%; display: block; }
    #due-crew .ai-iop i { position: absolute; box-sizing: border-box; background: color-mix(in srgb, var(--dc-accent) 86%, transparent); border: 1px solid var(--dc-accent);
        border-radius: 3px; color: var(--dc-accent-ink); font: 700 11px/1 inherit; font-style: normal; display: flex; align-items: center; justify-content: center; overflow: hidden; }
    #due-crew .ai-iol { display: grid; gap: 5px; }
    #due-crew .ai-iol > span { display: flex; justify-content: space-between; gap: 8px; }
    @media (max-width: 520px) { #due-crew .ai-row { flex-wrap: wrap; } #due-crew .ai-io, #due-crew .ai-ba { grid-template-columns: 1fr; }
        #due-crew .ai-nc { grid-template-columns: 88px minmax(0, 1fr) auto; } #due-crew .ai-pic { width: 88px; height: 64px; } }
""".replace("__TG__", button_reset("#due-crew .ai-tg", "width: 30px; height: 17px; border-radius: 99px; border: 0; padding: 0; "
                                                        "background: var(--dc-line); position: relative; flex: none; cursor: pointer;"))

_SWITCHES = (("numbers", "My numbers", "Today, the weeks ahead, when you'd finish, what you keep missing. Never a card's words."),
             ("cards", "My cards", "It reads the cards you ask it about, from this Anki."),
             ("changes", "Changes, each with my yes", "Unsuspend, tag, study decks, tips, new cards (with pictures and sound), lectures, an exam date, a plan, "
              "and a change to a card you have. Each waits here first."))
_APP_SUB = {"claude": "", "gemini": "The command line app", "codex": "The command line app", "chatgpt": "It takes a short form"}


def _ai_first(v, cmd):
    """Off: turning on and connecting are one press when this computer has one AI app Due Crew can add itself to."""
    apps = v.get("apps") if isinstance(v.get("apps"), dict) else {}
    first = str(apps.get("first") or "")
    names = {str(r.get("key")): str(r.get("name") or "") for r in apps.get("rows") or []}
    if first in ("claude", "gemini", "codex") and names.get(first):
        return f'<a class="bt" href="#" onclick="{cmd("go", first)}">Connect {_html.escape(names[first])}</a>'
    return f'<a class="bt" href="#" onclick="{cmd("on")}">{"Connect" if apps.get("rows") else "Turn on"}</a>'


def _ai_toggle(on, cmd, label):
    return (f'<button class="ai-tg{" on" if on else ""}" role="switch" aria-checked="{"true" if on else "false"}" '
            f'aria-label="{_html.escape(label)}" onclick="{cmd}"></button>')


def _ai_strip(files, wid, cmd, more=0, px=""):
    """A change's files at a glance: each picture small, each sound a pill that plays it. What an app named is escaped;
    a picture's address is Due Crew's own (ai_flow._thumb)."""
    e = _html.escape
    out = ""
    for f in files or []:
        if f.get("kind") == "audio":
            out += f'<a class="ai-snd" href="#" title="Play" onclick="{cmd("play", wid, int(f.get("k", -1)))}">{e(str(f.get("name") or ""))}</a>'
        elif str(f.get("pic") or "").startswith("data:image/"):
            out += f'<img class="ai-th" alt="{e(str(f.get("name") or ""))}" title="{e(str(f.get("name") or ""))}" src="{e(f["pic"])}"{px}>'
    if more:
        out += f'<small>+{int(more)}</small>'
    return f'<span class="ai-strip">{out}</span>' if out else ""


def _ai_cloze(text):
    """A new card's words, escaped, each cloze's answer underlined in place of its braces."""
    return re.sub(r"\{\{c\d+::(.*?)(?:::[^{}]*)?\}\}", r"<u>\1</u>", _html.escape(str(text or "")))


def _ai_named(files):
    e = _html.escape
    return " · ".join(f'{e(str(f.get("name") or ""))} · {e(str(f.get("size") or ""))}' for f in files or [])


def _ai_cover(op, wid, cmd):
    """3.11.8, lecture coverage (mock "Due Crew next four"): what my deck has of the lecture's ideas, then only the
    gaps, each with the new card written for it; (below the cards) the ideas the deck has, folded, an idea a row
    with its cards in Browse. The ideas are my AI app's words: escaped."""
    e = _html.escape
    c = op["cover"]
    of, have, gaps = (max(0, int(c.get(k) or 0)) for k in ("of", "have", "gaps"))
    new = int(c.get("new") or 0)
    head = (f'<div class="ai-cv"><b>Your deck has {have:,} of this lecture\'s {of:,} ideas</b>'
            f'<span class="ai-cvb" role="img" aria-label="{have} of {of}"><i style="width:{100.0 * have / max(1, of):.1f}%"></i></span></div>')
    sub = ("" if not gaps else f'{gaps:,} gap{"" if gaps == 1 else "s"} · a new card for each' if new >= gaps
           else f'{gaps:,} gap{"" if gaps == 1 else "s"} · {new:,} new card{"" if new == 1 else "s"}')
    bare = "".join(f'<div class="ai-row"><span class="ai-l"><span>{e(str(x))}</span><small>No card written</small></span></div>'
                   for x in c.get("open") or [])
    return head + (f'<div class="ai-cvh">{sub}</div>' if sub else ""), bare


def _ai_cover_foot(op, wid, cmd):
    e = _html.escape
    c = op["cover"]
    have, cards, new = int(c.get("have") or 0), int(c.get("cards") or 0), int(c.get("new") or 0)
    out = ""
    if have:
        out += (f'<div class="ai-row"><span class="ai-l"><b>{have:,} covered</b><small>{cards:,} card{"" if cards == 1 else "s"} you have, by idea</small></span>'
                f'<span class="ai-r"><a href="#" onclick="{cmd("ideas", wid)}">{"Hide" if c.get("seen") else "See"}</a></span></div>')
        out += "".join(f'<div class="ai-row ai-cvi"><span class="ai-l"><span>{e(str(x.get("idea") or ""))}</span></span><span class="ai-r">'
                       f'<a href="#" title="Browse them" onclick="{cmd("idea", wid, int(x.get("k", -1)))}">{int(x.get("n") or 0):,} card{"" if int(x.get("n") or 0) == 1 else "s"}</a></span></div>'
                       for x in c.get("ideas") or [])
    said = f'One yes tags all {cards + int(c.get("made") or new):,}. ' + (f'They open {e(str(c["when"]))}.' if c.get("when") else "They open now.")
    out += (f'<div class="ai-row"><span class="ai-l"><small>{said}</small></span><span class="ai-r">'
            + (f'<a href="#" onclick="{cmd("nonew", wid)}">Leave out new cards</a>' if new else "") + '</span></div>')
    return out


def _ai_cards(op, wid, cmd):
    """Look, opened: every new card as it will be, its picture, its sounds, its files, and × to leave it out.
    3.11.8: a lecture whose app listed its ideas opens on what the deck has of them, the gaps, then the rest folded."""
    e = _html.escape
    out = ""
    cover = isinstance(op.get("cover"), dict)
    if cover:
        out, bare = _ai_cover(op, wid, cmd)
    plain = not any(it.get("files") for it in op.get("items") or [])  # words alone: no picture's place, nothing said of it
    for it in op.get("items") or []:
        files = it.get("files") or []
        pic = next((f for f in files if str(f.get("pic") or "").startswith("data:image/")), None)
        box = (f'<img class="ai-pic" alt="{e(str(pic.get("name") or ""))}" src="{e(pic["pic"])}">' if pic
               else f'<span class="ai-pic none">{"picture" if any(f.get("kind") == "image" for f in files) else "no picture"}</span>')
        rest = [f for f in files if f is not pic]
        x = (f'<a class="ai-x" href="#" title="Leave this card out" aria-label="Leave this card out" onclick="{cmd("drop", wid, int(it.get("i", -1)))}">×</a>'
             if op.get("x") else "<span></span>")
        idea = f'<b>{e(str(it["idea"]))}</b>' if it.get("idea") else ""
        said = "" if plain else f'<small>{_ai_named(files) or "Text only"}</small>'
        more = f'<span style="white-space: pre-line; opacity: .75">{_ai_cloze(it["rest"])}</span>' if it.get("rest") else ""  # its other fields
        out += (f'<div class="ai-nc{" plain" if plain else ""}">{"" if plain else box}<span class="ai-tx">{idea}<span>{_ai_cloze(it.get("text"))}</span>'
                f'{more}{_ai_strip(rest, wid, cmd)}{said}</span>{x}</div>')
    if cover:
        out += bare + _ai_cover_foot(op, wid, cmd)
    return out


def _ai_edit(op, wid, cmd):
    """A card I have, before and after: the field as it is, and as it would be, with what's added under it."""
    e = _html.escape
    field = e(str(op.get("field") or ""))
    files = op.get("files") or []
    asked = f'<small>You asked: “{e(str(op.get("asked") or ""))}”</small>' if op.get("asked") else ""
    warn = ('<div class="ai-warn">From a shared deck: its next update may undo this.</div>' if op.get("shared") else "")
    after = e(str(op.get("after") or "")) + _ai_strip(files, wid, cmd, px=' style="width: 96px; height: 64px"')
    return (f'{asked}<span class="ai-ba"><span><small>Now · {field}</small>{e(str(op.get("before") or "")) or "<small>empty</small>"}</span>'
            f'<span><small>After · {field}</small>{after}{f"<small>{_ai_named(files)}</small>" if files else ""}</span></span>{warn}')


def _ai_occlusion(op, wid, cmd):
    """An image occlusion before the yes: the picture with every box drawn and numbered, each label with its ×."""
    e = _html.escape
    files = op.get("files") or []
    pic = next((f for f in files if str(f.get("pic") or "").startswith("data:image/")), None)
    marks = rows = ""
    for n, b in enumerate(op.get("boxes") or [], 1):
        try:
            at = "left:{:.2f}%;top:{:.2f}%;width:{:.2f}%;height:{:.2f}%".format(*(100 * float(b.get(k) or 0) for k in ("left", "top", "width", "height")))
        except (TypeError, ValueError):
            continue
        marks += f'<i style="{at}">{n}</i>'
        rows += (f'<span><span>{n} · {e(str(b.get("label") or "")) or "no label"}</span><a class="ai-x" href="#" title="Leave this box out" '
                 f'aria-label="Leave this box out" onclick="{cmd("dropbox", wid, int(b.get("i", -1)))}">×</a></span>')
    img = f'<img alt="" src="{e(pic["pic"])}">' if pic else ""
    return (f'<div class="ai-io"><div class="ai-iop">{img}{marks}</div><div class="ai-iol">{rows}<small class="ai-note">{_ai_named(files)}</small>'
            '<small class="ai-note">A box in the wrong place? Say yes, then move it in Anki\'s own editor.</small></div></div>')


def ai_tab_label(n=0):
    """The tab's word, with how many changes wait."""
    return f"AI <i>{int(n)}</i>" if n else "AI"


def ai_html(v):
    """You › AI. v: ai_flow.tab_view. What an app wrote (a change's title, why and lines) is escaped."""
    e = _html.escape
    v = v if isinstance(v, dict) else {}
    css = f"<style>{AI_CSS}</style>"

    def cmd(act, *more):
        return _pycmd(":".join(("aiapp", act) + tuple(str(x) for x in more)))
    if not v.get("on"):
        return (f'{css}<div class="dc-ai"><div class="ai-off"><b>Your AI app, in your Anki</b>'
                '<span>Claude, ChatGPT or another AI app can read your numbers and set things up, on this computer only.</span>'
                + _ai_first(v, cmd) + '</div></div>')
    sw = v.get("switches") or {}
    run = bool(v.get("running"))

    def row(name, sub, right, lines="", tip=""):
        return ('<div class="ai-row"' + (f' title="{e(tip)}"' if tip else "") + f'><span class="ai-l"><span>{name}</span>'
                + (f"<small>{sub}</small>" if sub else "") + lines + f'</span><span class="ai-r">{right}</span></div>')

    def sec(head, inner):
        return f'<div><div class="ai-h">{head}</div>{inner}</div>'
    waiting = v.get("waiting") or []
    wait = ""
    if waiting:
        rows = ""
        for w in waiting:
            wid = e(str(w.get("id") or ""))
            lines = "".join(f'<small class="ln">{_ai_cloze(x)}</small>' for x in (w.get("lines") or [])[:3])
            op = w.get("open") if isinstance(w.get("open"), dict) else None
            if w.get("own"):
                lines = ""  # a card I have: its before and after say it
            look = (f'<a href="#" onclick="{cmd("look", wid)}">{"Close" if op and not w.get("own") else "Look"}</a>'
                    if w.get("look") else "")
            under = ""
            if op and op.get("kind") == "edit":
                lines += _ai_edit(op, wid, cmd)
            elif op:
                under = f'<div class="ai-open">{_ai_occlusion(op, wid, cmd) if op.get("kind") == "occlusion" else _ai_cards(op, wid, cmd)}</div>'
            elif w.get("strip"):
                lines += _ai_strip(w["strip"], wid, cmd, int(w.get("more") or 0))
            rows += row(f'<b>{e(str(w.get("title") or ""))}</b>', e(str(w.get("why") or "")),
                        f'{look}<a class="b2" href="#" onclick="{cmd("no", wid)}">No</a>'
                        f'<a class="bt" href="#" onclick="{cmd("yes", wid)}">Yes</a>', lines) + under
        many = sum(1 for w in waiting if w.get("all", not w.get("own")))  # a card I have, and plans offered as options, take their own (ai_flow.in_all)
        wait = sec("Waiting for your yes", f'<div class="ai-box">{rows}</div>'
                   + (f'<div class="ai-note" style="text-align: right"><a href="#" onclick="{cmd("yesall")}">Yes to all {many}</a></div>'
                      if many > 1 else ""))
    lecs = v.get("lectures") or []
    sched = ""
    if lecs:
        rows = ""
        for x in lecs:
            lid = e(str(x.get("id") or ""))
            n, new = int(x.get("n") or 0), int(x.get("new") or 0)
            rows += row(e(str(x.get("name") or "")),
                        e(str(x.get("when") or "")) + f' · {n:,} card{"" if n == 1 else "s"}' + (f", {new:,} new" if new else ""),
                        f'<a href="#" onclick="{cmd("lec", "look", lid)}">Browse</a>'
                        f'<a href="#" onclick="{cmd("lec", "open", lid)}">Open now</a>'
                        f'<a class="b2" href="#" onclick="{cmd("lec", "x", lid)}">Cancel</a>')
        sched = sec("Scheduled", f'<div class="ai-box">{rows}</div>')
    top = row(f'<span class="ai-dot{"" if run else " no"}"></span>{"On, this computer only" if run else "Not running"}',
              (("Your AI app last asked " + e(str(v["heard"])) if v.get("heard") else "No app has connected yet") if run
               else e(str(v.get("said") or ""))), _ai_toggle(True, cmd("off"), "Your AI app"))
    switches = "".join(row(name, "", _ai_toggle(bool(sw.get(key)), cmd("sw", key, "0" if sw.get(key) else "1"), name), tip=sub)
                       for key, name, sub in _SWITCHES)
    may = (f'<div><div class="ai-box">{top}{switches}</div>'
           '<div class="ai-note">It never answers a review, deletes, or sends anything.</div></div>')
    g = v.get("guide") if isinstance(v.get("guide"), dict) else {}
    apps = v.get("apps") if isinstance(v.get("apps"), dict) else {}
    arows = ""
    for r in apps.get("rows") or []:
        key, name, state = str(r.get("key") or ""), e(str(r.get("name") or "")), r.get("state")
        if key not in _APP_SUB:
            continue
        if key == "chatgpt":
            sub, right, dot = _APP_SUB[key], f'<a href="#" onclick="{cmd("app", key)}">{"Hide" if g.get("app") == key else "Show me"}</a>', " no"
        elif state == "on":
            asked = e(str(r.get("asked") or ""))  # 3.11.6: this app's own last ask (one time for all was on every row)
            sub, dot = "Connected" + (f" · last asked {asked}" if asked else ""), ""
            right = (f'<a class="b2" href="#" onclick="{cmd("dis", key)}">Disconnect</a>' if r.get("file")
                     else f'<a class="b2" href="#" title="Sends the file to Claude again" onclick="{cmd("app", key)}">Again</a>')
        elif state == "added":
            sub, dot = (f"Added. Open {name} and ask it about your Anki." if r.get("file") else "Opened in Claude. Say yes there, then ask it about your Anki."), " wait"
            right = (f'<a href="#" title="Copies a first message that has your AI app say what it can do here" onclick="{cmd("first")}">Copy a first message</a>'
                     + (f'<a class="b2" href="#" onclick="{cmd("dis", key)}">Disconnect</a>' if r.get("file")
                        else f'<a class="b2" href="#" onclick="{cmd("app", key)}">Again</a>'))
        else:
            sub, dot, right = _APP_SUB[key], " no", f'<a class="bt" href="#" onclick="{cmd("app", key)}">Connect</a>'
        arows += row(f'<span class="ai-dot{dot}"></span>{name}', sub, right)
    more = (f'<a href="#" onclick="{cmd("more")}">More apps</a> · ' if apps.get("more") else "")
    connect = (sec("Connect", (f'<div class="ai-box ai-apps">{arows}</div>' if arows else "")
                   + f'<div class="ai-note">{more}<a href="#" title="Copies the setup any app that takes an MCP server can read" '
                   f'onclick="{cmd("app", "other")}">Another app</a> · '
                   f'<a class="b2" href="#" title="The old key stops working at once" onclick="{cmd("key")}">New key</a></div>'))
    if g.get("rows"):
        connect += ('<div class="ai-box ai-g">' + "".join(
            row(e(str(r.get("label") or "")), "", f'<code>{e(str(r.get("shows") or ""))}</code>'
                + (f'<a href="#" onclick="{cmd("cp", r["copy"])}">Copy</a>' if r.get("copy") in ("url", "name", "value", "key") else ""))
            for r in g["rows"]) + f'</div><div class="ai-note">{e(str(g.get("says") or ""))}</div>')
    tries = (f'<div class="ai-note">New chat? <a href="#" title="Copies a first message that has your AI app say what it can do here" '
             f'onclick="{cmd("first")}">Copy a first message</a></div>')
    log = v.get("log") or []
    lately = sec("Lately", '<div class="ai-log">'
                 + "".join(f'<div><i>{e(str(x.get("when") or ""))}</i>{e(str(x.get("what") or ""))}</div>' for x in log) + "</div>") if log else ""
    return f'{css}<div class="dc-ai">{wait}{sched}{may}{connect}{tries}{lately}</div>'

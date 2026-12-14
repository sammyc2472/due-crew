"""3.12 (Labs), You › AI: my AI app's switch on this computer, what it may do (my numbers, my cards, changes
with my yes), the changes waiting for that yes, how to connect an app, and what it did lately
(ai_flow.tab_view; planner/mcp_tools.py has what an app is offered).

A part of the board (due_crew/board/, 3.9.8): see its __init__. Its words are English only while it's in
Labs (docs/languages.md: not wrapped yet)."""

import html as _html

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
    __TG__
    #due-crew .ai-tg::after { content: ""; position: absolute; top: 2px; left: 2px; width: 13px; height: 13px; border-radius: 50%; background: var(--dc-bg); }
    #due-crew .ai-tg.on { background: var(--dc-accent); }
    #due-crew .ai-tg.on::after { left: 15px; }
    #due-crew .ai-tg:focus-visible { outline: 2px solid var(--dc-accent) !important; outline-offset: 2px; }
    #due-crew .ai-con { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
    #due-crew .ai-con .ai-h { margin: 0 4px 0 0; }
    #due-crew .dc-ai a.pl { border: 1px solid var(--dc-line); border-radius: 99px; padding: 2px 11px; color: var(--dc-ink); font-size: 11.5px; }
    #due-crew .dc-ai a.pl.on { background: var(--dc-accent); border-color: var(--dc-accent); color: var(--dc-accent-ink); }
    #due-crew .ai-g { margin-top: 7px; }
    #due-crew .ai-g code { font: inherit; color: var(--dc-muted); overflow-wrap: anywhere; }
    #due-crew .dc-ai a.pl:hover:not(.on) { border-color: var(--dc-accent); color: var(--dc-accent); }
    #due-crew .ai-con a.b2 { margin-left: auto; font-size: 11.5px; }
    #due-crew .ai-log { color: var(--dc-muted); font-size: 11.5px; display: grid; gap: 2px; }
    #due-crew .ai-log i { font-style: normal; display: inline-block; min-width: 74px; }
    @media (max-width: 520px) { #due-crew .ai-row { flex-wrap: wrap; } }
""".replace("__TG__", button_reset("#due-crew .ai-tg", "width: 30px; height: 17px; border-radius: 99px; border: 0; padding: 0; "
                                                        "background: var(--dc-line); position: relative; flex: none; cursor: pointer;"))

_SWITCHES = (("numbers", "My numbers", "Today, the weeks ahead, Finish line, what you keep missing. Never a card's words."),
             ("cards", "My cards", "It reads the cards you ask it about, from this Anki."),
             ("changes", "Changes, each with my yes", "Unsuspend, tag, study decks, tips, new cards, lectures, an exam date, a plan. Each waits here first."))
_APPS = (("claude", "Claude", "Opens in Claude's desktop app"),
         ("chatgpt", "ChatGPT", "What to type into ChatGPT's desktop app"),
         ("gemini", "Gemini", "Copies the setup for Gemini's command line app"),
         ("other", "Other", "Copies the setup any app that takes an MCP server can read"))


def _ai_toggle(on, cmd, label):
    return (f'<button class="ai-tg{" on" if on else ""}" role="switch" aria-checked="{"true" if on else "false"}" '
            f'aria-label="{_html.escape(label)}" onclick="{cmd}"></button>')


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
                f'<a class="bt" href="#" onclick="{cmd("on")}">Turn on</a></div></div>')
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
            lines = "".join(f'<small class="ln">{e(str(x))}</small>' for x in (w.get("lines") or [])[:3])
            look = f'<a href="#" onclick="{cmd("look", wid)}">Look</a>' if w.get("look") else ""
            rows += row(f'<b>{e(str(w.get("title") or ""))}</b>', e(str(w.get("why") or "")),
                        f'{look}<a class="b2" href="#" onclick="{cmd("no", wid)}">No</a>'
                        f'<a class="bt" href="#" onclick="{cmd("yes", wid)}">Yes</a>', lines)
        wait = sec("Waiting for your yes", f'<div class="ai-box">{rows}</div>'
                   + (f'<div class="ai-note" style="text-align: right"><a href="#" onclick="{cmd("yesall")}">Yes to all {len(waiting)}</a></div>'
                      if len(waiting) > 1 else ""))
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
    connect = ('<div class="ai-con"><span class="ai-h">Connect</span>'
               + "".join(f'<a class="pl{" on" if key == g.get("app") else ""}" href="#" title="{e(tip)}" onclick="{cmd("app", key)}">{name}</a>'
                         for key, name, tip in _APPS)
               + f'<a class="b2" href="#" title="A new one disconnects the apps you added" onclick="{cmd("key")}">New key</a></div>')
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

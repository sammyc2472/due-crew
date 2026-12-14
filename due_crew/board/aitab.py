"""3.12 (Labs), You › AI: my AI app's switch on this computer, what it may do (my numbers, my cards, changes
with my yes), the changes waiting for that yes, how to connect an app, and what it did lately
(ai_flow.tab_view; planner/mcp_tools.py has what an app is offered).

A part of the board (due_crew/board/, 3.9.8): see its __init__. Its words are English only while it's in
Labs (docs/languages.md: not wrapped yet)."""

import html as _html

from .base import _pycmd, button_reset

AI_TAB = ("ai", "AI")

AI_CSS = """
    #due-crew .dc-ai { display: grid; gap: 14px; text-align: left; font-size: 12px; color: var(--dc-ink); }
    #due-crew .dc-ai a { color: var(--dc-accent); font-weight: 700; text-decoration: none; }
    #due-crew .ai-off { background: var(--dc-you-bg); border-radius: 10px; padding: 14px; display: grid; gap: 6px; justify-items: start; }
    #due-crew .ai-off b { font-size: 15px; }
    #due-crew .ai-off span { color: var(--dc-muted); max-width: 46em; }
    #due-crew .dc-ai a.bt { background: var(--dc-accent); color: var(--dc-accent-ink); border-radius: 7px; padding: 6px 14px; display: inline-block; }
    #due-crew .dc-ai a.b2 { border: 1px solid var(--dc-line); color: var(--dc-ink); border-radius: 7px; padding: 5px 12px; display: inline-block; font-weight: 600; }
    #due-crew .ai-top { display: flex; align-items: center; gap: 8px; }
    #due-crew .ai-top b { font-size: 13.5px; }
    #due-crew .ai-top .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--dc-accent); }
    #due-crew .ai-top .dot.no { background: var(--dc-faded); }
    #due-crew .ai-top span.m { color: var(--dc-muted); }
    #due-crew .ai-top .ai-tg { margin-left: auto; }
    __TG__
    #due-crew .ai-tg::after { content: ""; position: absolute; top: 2px; left: 2px; width: 13px; height: 13px; border-radius: 50%; background: var(--dc-bg); }
    #due-crew .ai-tg.on { background: var(--dc-accent); }
    #due-crew .ai-tg.on::after { left: 15px; }
    #due-crew .ai-tg:focus-visible { outline: 2px solid var(--dc-accent) !important; outline-offset: 2px; }
    #due-crew .ai-h { font-size: 10.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--dc-muted); }
    #due-crew .ai-sec { display: grid; gap: 7px; border-top: 1px solid var(--dc-line); padding-top: 11px; }
    #due-crew .ai-w { background: var(--dc-you-bg); border-radius: 9px; padding: 9px 11px; display: grid; grid-template-columns: 1fr max-content; gap: 4px 12px; align-items: center; }
    #due-crew .ai-w b { font-size: 13px; }
    #due-crew .ai-w .y { color: var(--dc-muted); grid-column: 1; }
    #due-crew .ai-w .ln { grid-column: 1; color: var(--dc-ink); border-left: 2px solid var(--dc-line); padding-left: 8px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
    #due-crew .ai-w .go { grid-column: 2; grid-row: 1 / span 3; display: flex; gap: 8px; align-items: center; }
    #due-crew .ai-sw { display: grid; grid-template-columns: 1fr max-content; gap: 2px 12px; align-items: center; padding: 2px 0; }
    #due-crew .ai-sw b { font-size: 12.5px; }
    #due-crew .ai-sw span { grid-column: 1; color: var(--dc-muted); }
    #due-crew .ai-sw .ai-tg { grid-column: 2; grid-row: 1 / span 2; }
    #due-crew .ai-go { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; }
    #due-crew .ai-try { display: flex; flex-wrap: wrap; gap: 6px; }
    #due-crew .ai-try span { background: var(--dc-well); border-radius: 999px; padding: 3px 11px; }
    #due-crew .ai-log { color: var(--dc-muted); display: grid; gap: 2px; }
    #due-crew .ai-log i { font-style: normal; display: inline-block; min-width: 74px; }
    #due-crew .ai-never { color: var(--dc-muted); }
    @media (max-width: 520px) { #due-crew .ai-w { grid-template-columns: 1fr; } #due-crew .ai-w .go { grid-column: 1; grid-row: auto; } }
""".replace("__TG__", button_reset("#due-crew .ai-tg", "width: 30px; height: 17px; border-radius: 99px; background: var(--dc-line); "
                                                        "position: relative; flex: none; cursor: pointer;"))

_SWITCHES = (("numbers", "My numbers", "Today, the weeks ahead, Finish line, what you keep missing. Never a card's words."),
             ("cards", "My cards", "It reads the cards you ask it about, from this Anki."),
             ("changes", "Changes, with my yes", "Unsuspend, tag, study decks, tips, new cards, an exam date, a plan. Each waits here first."))
_TRY = ("Am I on track for my exam?", "Make cards from these notes, without doubling my deck", "I missed this question. Line up the cards",
        "Why do I keep missing these?")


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
                '<span>Ask Claude or another AI app about your studying and have it set things up. '
                'It talks to Anki on this computer; Due Crew sends nothing.</span>'
                f'<a class="bt" href="#" onclick="{cmd("on")}">Turn on</a></div></div>')
    sw = v.get("switches") or {}
    run = bool(v.get("running"))
    top = (f'<div class="ai-top"><span class="dot{"" if run else " no"}"></span><b>{"On" if run else "Not running"}</b>'
           f'<span class="m">{e(str(v.get("said") or "")) if not run else "This computer only"}</span>'
           + _ai_toggle(True, cmd("off"), "Your AI app") + "</div>")
    waiting = v.get("waiting") or []
    wait = ""
    if waiting:
        rows = ""
        for w in waiting:
            wid = e(str(w.get("id") or ""))
            lines = "".join(f'<span class="ln">{e(str(x))}</span>' for x in (w.get("lines") or [])[:3])
            look = f'<a href="#" onclick="{cmd("look", wid)}">Look</a>' if w.get("look") else ""
            rows += (f'<div class="ai-w"><b>{e(str(w.get("title") or ""))}</b>'
                     + (f'<span class="y">{e(str(w["why"]))}</span>' if w.get("why") else "") + lines
                     + f'<span class="go">{look}<a class="b2" href="#" onclick="{cmd("no", wid)}">No</a>'
                       f'<a class="bt" href="#" onclick="{cmd("yes", wid)}">Yes</a></span></div>')
        wait = f'<div class="ai-sec"><div class="ai-h">Waiting for your yes</div>{rows}</div>'
    switches = "".join(
        f'<div class="ai-sw"><b>{name}</b><span>{sub}</span>'
        + _ai_toggle(bool(sw.get(key)), cmd("sw", key, "0" if sw.get(key) else "1"), name) + "</div>"
        for key, name, sub in _SWITCHES)
    may = (f'<div class="ai-sec"><div class="ai-h">What it may do</div>{switches}'
           '<div class="ai-never">Never: answer a review, delete a note, rewrite a card, see your crew, send anything.</div></div>')
    connect = ('<div class="ai-sec"><div class="ai-h">Connect an app</div><div class="ai-go">'
               f'<a class="bt" href="#" title="Opens a one-click file in Claude&rsquo;s desktop app" onclick="{cmd("claude")}">Add to Claude</a>'
               f'<a href="#" title="For any other app that takes an MCP server: paste it into its settings" onclick="{cmd("copy")}">Copy setup</a>'
               f'<a href="#" title="The apps you connected stop working until you add them again" onclick="{cmd("key")}">New key</a></div></div>')
    tries = ('<div class="ai-sec"><div class="ai-h">Try asking</div><div class="ai-try">'
             + "".join(f"<span>{e(t)}</span>" for t in _TRY) + "</div></div>")
    log = v.get("log") or []
    lately = ('<div class="ai-sec"><div class="ai-h">Lately</div><div class="ai-log">'
              + "".join(f'<div><i>{e(str(x.get("when") or ""))}</i>{e(str(x.get("what") or ""))}</div>' for x in log) + "</div></div>") if log else ""
    return f'{css}<div class="dc-ai">{top}{wait}{may}{connect}{tries}{lately}</div>'

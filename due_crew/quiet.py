"""3.11.3, Quiet review: the review screen with less on it. Pure: what's injected, and the sums.

A switch, off by default (Settings › Study). On, while I review: Anki's top bar is put away by Anki's own
means (it comes back when the pointer leaves the card for the window's edge, as its "hide the top bar"
setting does); the bottom bar loses its ground, and its answer buttons are plain words, each with its
interval in brackets beside it, the one Anki would press on Space marked; Edit, More and the counts are
there when the pointer is over the bar; and one thin line across the top of the card's page says how far
through this sitting I am. The card itself is never touched: its template, its fonts,
its layout are its own. Pips come up from the corner as they always do.

Nothing here answers a card: the buttons are Anki's own, restyled where they stand, so every key, the
type-in-the-answer box and other add-ons' buttons work as they did. `quiet_flow.py` is the glue."""

import json

# Anki's bottom bar (reviewer._bottomHTML): #outer > #innertable: td.stat (Edit), td#middle (the answer
# buttons; .nobold their intervals, .stattxt the counts and the timer), td.stat (More).
BAR_CSS = """
body.dc-quiet, body.dc-quiet #outer { background: var(--dc-quiet-bg, var(--canvas, transparent)) !important; border-top: 0 !important; box-shadow: none !important; }
body.dc-quiet .stat > button { opacity: 0; transition: opacity .15s; }
body.dc-quiet:hover .stat > button, body.dc-quiet .stat > button:focus-visible { opacity: 1; }
body.dc-quiet #middle button { appearance: none; -webkit-appearance: none; background: transparent !important; border: 0 !important;
  border-bottom: 2px solid transparent !important; border-radius: 0 !important; box-shadow: none !important; min-width: 0 !important;
  margin: 0 8px !important; padding: 4px 2px !important; font-weight: 500; color: var(--fg-subtle, #68685f) !important; cursor: pointer; }
body.dc-quiet #middle button:hover { color: var(--fg, #2b2b28) !important; }
body.dc-quiet #middle button#defease, body.dc-quiet #middle button#ansbut { color: __ACC__ !important; font-weight: 700; border-bottom-color: __ACC__ !important; }
body.dc-quiet #middle button:focus-visible { outline: 2px solid __ACC__ !important; outline-offset: 3px; }
body.dc-quiet #middle .nobold { position: static !important; display: inline !important; margin: 0 0 0 5px !important; padding: 0 !important;
  font-weight: 400 !important; opacity: .75; color: inherit !important; }
body.dc-quiet #middle .nobold::before { content: "("; }
body.dc-quiet #middle .nobold::after { content: ")"; }
body.dc-quiet #middle .stattxt { opacity: 0; transition: opacity .15s; }
body.dc-quiet:hover #middle .stattxt { opacity: 1; }
"""


def bar_js(on, accent=("#2e7d32", "#7cc47f")):
    """Put the quiet look on Anki's bottom bar, or take it off. It can be run again and again: one style
    sheet, one class. accent: (light, dark)."""
    if not on:
        return "(function(){var s=document.getElementById('dc-quiet-css');if(s){s.remove();}document.body.classList.remove('dc-quiet');})();"
    return ("(function(A){var n=/night/i.test(document.body.className)||document.documentElement.classList.contains('night-mode')?1:0,"
            "s=document.getElementById('dc-quiet-css');if(!s){s=document.createElement('style');s.id='dc-quiet-css';document.head.appendChild(s);}"
            "var css=%s.split('__ACC__').join(A[n]);if(s.textContent!==css){s.textContent=css;}document.body.classList.add('dc-quiet');})(%s);"
            % (json.dumps(BAR_CSS), json.dumps(list(accent))))


def ground_js(colour):
    """The bottom bar takes the card's own ground, so the two read as one page. colour: what the card's
    page says its body is (an rgb()/rgba() it computed), checked before it's used; anything else, Anki's."""
    import re
    ok = isinstance(colour, str) and re.fullmatch(r"rgba?\([0-9., ]{5,40}\)", colour) and not colour.replace(" ", "").endswith(",0)")
    return "document.body.style.setProperty('--dc-quiet-bg', %s);" % json.dumps(colour if ok else "")


def progress(done, left):
    """How far through the sitting: cards answered since I sat down, of those and what's left. 0..1."""
    done, left = max(0, int(done or 0)), max(0, int(left or 0))
    return round(done / (done + left), 4) if done + left else 0.0


def card_js(frac, accent=("#2e7d32", "#7cc47f")):
    """The card's page: the thin line across its top (decoration: it takes no clicks, sends nothing and
    covers three pixels). frac None takes it off."""
    if frac is None:
        return "(function(){var l=document.getElementById('dc-quiet-line');if(l){l.remove();}})();"
    return ("(function(F,A){var n=/night/i.test(document.body.className)||document.documentElement.classList.contains('night-mode')?1:0,"
            "l=document.getElementById('dc-quiet-line');"
            "if(!l){l=document.createElement('div');l.id='dc-quiet-line';l.setAttribute('aria-hidden','true');"
            "l.style.cssText='position:fixed;left:0;top:0;right:0;height:3px;z-index:2147483000;pointer-events:none;';"
            "var i=document.createElement('i');i.style.cssText='display:block;height:100%;width:0;transition:width .3s ease;';l.appendChild(i);"
            "document.body.appendChild(l);}"
            "l.firstChild.style.background=A[n];l.firstChild.style.width=(Math.max(0,Math.min(1,F))*100).toFixed(2)+'%';"
            "})(" + json.dumps(float(frac)) + "," + json.dumps(list(accent)) + ");")

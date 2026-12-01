"""3.11.0, messages while two people study. Pure.

Two crewmates who are both studying can say something to each other. The server passes a message from
one Anki to the other and keeps none (worker/src/chat.ts); here a conversation lives in memory only, and
goes when I stop studying (`WINDOW_S` after my last answered card, or my last message): each side's copy
clears by itself.

The socket is the top bar's page's (`SOCKET_JS`: Anki keeps that page through review), opened with a
one-use ticket and only ever read. What arrives is checked here (`incoming`) before anything is shown:
it must come from someone on my board, and its words are text, never markup.

`chat_flow.py` is the glue: when to connect, the top bar's pill, the windows."""

import json

WINDOW_S = 300     # studying: a card answered (or a message sent) in the last five minutes
TEXT_MAX = 300     # a message's characters (chat.ts)
KEEP = 200         # a conversation's newest messages, in memory
WHO_MAX = 30       # crewmates asked about at once (chat.ts)


def clean(text):
    """A message as it's sent: one line, trimmed, at most TEXT_MAX; "" for nothing."""
    return " ".join(str(text or "").split())[:TEXT_MAX]


def within(last, now):
    """Whether I'm studying: something of mine happened in the last WINDOW_S."""
    return last is not None and 0 <= now - last <= WINDOW_S


def incoming(raw, known, muted=()):
    """What the socket handed over, as {from, text, guid} or None: a message from someone on my board
    (`known`: their uids) I haven't muted, with words. Anything else is dropped."""
    try:
        m = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        return None
    if not isinstance(m, dict) or m.get("t") != "m":
        return None
    frm, text = m.get("from"), clean(m.get("text"))
    if not isinstance(frm, str) or frm not in set(known) or frm in set(muted or ()) or not text:
        return None
    guid = m.get("guid")
    return {"from": frm, "text": text, "guid": guid[:64] if isinstance(guid, str) and guid else ""}


class Threads:
    """My conversations, by the other person's uid: [{me, text, guid}] and how many I haven't read."""

    def __init__(self):
        self.by, self.new = {}, {}

    def add(self, uid, text, me=False, guid="", note=False):
        row = {"me": bool(me), "text": str(text), "guid": str(guid or "")}
        if note:
            row["note"] = True  # a line of ours ("stopped studying"), not anyone's words
        self.by[uid] = (self.by.get(uid) or [])[-(KEEP - 1):] + [row]
        if not me and not note:
            self.new[uid] = self.new.get(uid, 0) + 1

    def of(self, uid):
        return list(self.by.get(uid) or [])

    def read(self, uid):
        self.new.pop(uid, None)

    def unread(self):
        """[(uid, how many)] with something new, the fullest first."""
        return sorted(((u, n) for u, n in self.new.items() if n), key=lambda p: -p[1])

    def last_new(self):
        """(uid, text) of the newest message I haven't read, or None."""
        for uid, _n in self.unread():
            theirs = [r for r in self.by.get(uid) or [] if not r["me"] and not r.get("note")]
            if theirs:
                return uid, theirs[-1]["text"]
        return None

    def card(self, uid):
        """The card this conversation is about (the newest message that names one), or ""."""
        return next((r["guid"] for r in reversed(self.by.get(uid) or []) if r["guid"]), "")

    def clear(self):
        self.by, self.new = {}, {}


def pill(studying, unread, last, answer_side):
    """What the top bar's pill says: None (nothing to show), or {text, dot, uid}: on the question side a
    count and at most a dot; a message's words only once the card is answered. uid: whose conversation a
    click opens ("" for the list)."""
    if last and answer_side:
        return {"text": f"{last[1]}: {last[2]}"[:60], "dot": True, "uid": last[0]}
    if not studying and not unread:
        return None
    return {"n": int(studying), "dot": bool(unread), "uid": ""}


# The top bar's page: one socket, read only. It tells the add-on when it opens, when it closes and what
# arrives; the add-on decides everything else. A second open replaces the first.
SOCKET_JS = r"""
(function () {
  if (window.dcChat) { return; }
  var C = window.dcChat = {ws: null};
  function say(what) { if (typeof pycmd !== 'undefined') { pycmd('duecrew:' + what); } }
  C.close = function () { var w = C.ws; C.ws = null; if (w) { try { w.onclose = null; w.close(); } catch (e) {} } };
  C.open = function (url) {
    C.close();
    var w;
    try { w = new WebSocket(url); } catch (e) { say('chatdown'); return; }
    C.ws = w;
    w.onopen = function () { if (C.ws === w) { say('chatup'); } };
    w.onmessage = function (e) { if (C.ws === w && typeof e.data === 'string' && e.data !== 'pong') { say('chatin:' + encodeURIComponent(e.data)); } };
    w.onclose = function () { if (C.ws === w) { C.ws = null; say('chatdown'); } };
  };
  setInterval(function () { if (C.ws && C.ws.readyState === 1) { try { C.ws.send('ping'); } catch (e) {} } }, 50000);
})();
"""


def open_js(url):
    return SOCKET_JS + "window.dcChat.open(%s);" % json.dumps(str(url))


CLOSE_JS = "window.dcChat && window.dcChat.close();"

# The pill: a small button at the top bar's free end. Its words are set as text.
PILL_JS = r"""
(function (V) {
  var el = document.getElementById('dc-chat-pill');
  if (!V) { if (el) { el.remove(); } return; }
  if (!el) {
    el = document.createElement('button');
    el.id = 'dc-chat-pill';
    el.type = 'button';
    el.style.cssText = 'all:unset;position:fixed;top:6px;z-index:5;box-sizing:border-box;max-width:38vw;height:24px;line-height:22px;'
      + 'padding:0 10px;border-radius:12px;font:600 12px system-ui,-apple-system,"Segoe UI",sans-serif;cursor:pointer;'
      + 'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;border:1px solid;';
    document.body.appendChild(el);
  }
  el.style.left = V.side === 'left' ? '10px' : '';
  el.style.right = V.side === 'left' ? '' : '10px';
  var n = /night/i.test(document.body.className) || document.documentElement.classList.contains('night-mode') ? 1 : 0;
  el.style.color = V.ink[n]; el.style.borderColor = V.line[n]; el.style.background = V.bg[n];
  el.textContent = (V.dot ? '● ' : '') + V.text;
  el.title = V.title;
  el.onclick = function () { if (typeof pycmd !== 'undefined') { pycmd('duecrew:' + (V.uid ? 'chatopen:' + V.uid : 'chatlist')); } return false; };
})(__VIEW__);
"""


def pill_js(view):
    return PILL_JS.replace("__VIEW__", json.dumps(view))

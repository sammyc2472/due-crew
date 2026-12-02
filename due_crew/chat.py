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

    def clear(self):
        self.by, self.new = {}, {}


PIPS = 3  # Pips in the chip at most


def pill(studying, unread, last, answer_side):
    """The chip's crew part: None (nothing to show), or {who, n, text, dot, uid}. studying: uids there now;
    last: (uid, text) of the newest message I haven't read. With a message: its sender's Pip and a dot, and
    its words only once the card is answered (uid: whose conversation a click opens). Without: who is
    studying, as Pips and a count (uid "": a click lists them)."""
    if last:
        return {"who": [last[0]], "n": 0, "text": str(last[1])[:60] if answer_side else "", "dot": True, "uid": last[0]}
    studying = list(studying or [])
    if not studying and not unread:
        return None
    return {"who": studying[:PIPS], "n": len(studying), "text": "", "dot": bool(unread), "uid": ""}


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

# The chip's crew part: a button that joins the Fifteen chip (room_widget.js: #dc-room-chip, #dc-room-start)
# on its inner side, in its height, type and line, so the two read as one chip; with no Fifteen chip, it
# stands where that would. Pips are our own drawings, as images; words are set as text.
PILL_JS = r"""
(function (V) {
  var el = document.getElementById('dc-chat-pill');
  if (window.dcChatDock) { window.dcChatDock.disconnect(); window.dcChatDock = null; }
  function chip() { return document.getElementById('dc-room-chip') || document.getElementById('dc-room-start'); }
  function free(c) { if (c && c.dataset.dcJoined) { c.style.borderRadius = '14px'; delete c.dataset.dcJoined; } }
  if (!V) { if (el) { el.remove(); } free(chip()); return; }
  if (!el) {
    el = document.createElement('button');
    el.id = 'dc-chat-pill';
    el.type = 'button';
    document.body.appendChild(el);
  }
  var n = /night/i.test(document.body.className) || document.documentElement.classList.contains('night-mode') ? 1 : 0;
  var L = V.side === 'left';
  el.style.cssText = 'all:unset;position:fixed;top:50%;transform:translateY(-50%);z-index:99;box-sizing:border-box;height:28px;'
    + 'display:flex;align-items:center;gap:5px;padding:0 9px 0 7px;'
    + 'font:600 12px -apple-system,Segoe UI,sans-serif;cursor:pointer;white-space:nowrap;border:1px solid ' + V.line[n]
    + ';background:' + V.bg[n] + ';color:' + V.ink[n] + ';';
  el.onfocus = function () { el.style.outline = '2px solid ' + V.ink[n]; el.style.outlineOffset = '1px'; };
  el.onblur = function () { el.style.outline = 'none'; };
  el.textContent = '';
  var faces = document.createElement('span');
  faces.style.cssText = 'display:flex;position:relative;flex:none;';
  (V.pips || []).forEach(function (pair, i) {
    var slot = document.createElement('span'), img = document.createElement('img'), s = Math.round(V.size / V.slot[0]);
    slot.style.cssText = 'position:relative;display:block;flex:none;width:' + V.size + 'px;height:' + V.size + 'px;' + (i ? 'margin-left:2px;' : '');
    img.alt = '';
    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(pair[n]);
    img.style.cssText = 'position:absolute;width:' + s + 'px;height:' + s + 'px;max-width:none;left:' + Math.round(V.slot[1] * s) + 'px;top:' + Math.round(V.slot[2] * s) + 'px;';
    slot.appendChild(img); faces.appendChild(slot);
  });
  if (V.dot) {
    var dot = document.createElement('span');
    dot.style.cssText = 'position:absolute;right:-3px;top:-2px;width:7px;height:7px;border-radius:50%;background:' + V.ink[n] + ';border:1.5px solid ' + V.bg[n] + ';';
    faces.appendChild(dot);
  }
  el.appendChild(faces);
  var say = V.text || (V.n ? String(V.n) : '');
  if (say) {
    var tx = document.createElement('span');
    tx.style.cssText = 'overflow:hidden;text-overflow:ellipsis;min-width:0;';
    tx.textContent = say;
    el.appendChild(tx);
  }
  el.setAttribute('aria-label', V.label);
  el.onclick = function () { if (typeof pycmd !== 'undefined') { pycmd('duecrew:' + (V.uid ? 'chatopen:' + V.uid : 'chatlist')); } return false; };
  function dock() {
    var c = chip(), out = '14px', inn = '0', cw = c ? Math.round(c.getBoundingClientRect().width) : 0;
    el.style.left = el.style.right = '';
    // clear of the bar's links in its middle, however narrow the window
    el.style.maxWidth = Math.max(44, Math.round(window.innerWidth / 2) - 175 - cw) + 'px';
    if (!c) { el.style[L ? 'left' : 'right'] = '10px'; el.style.borderRadius = out; el.style.height = '28px'; return; }
    el.style.height = c.getBoundingClientRect().height + 'px';  // the chip's own height, to the pixel
    // beside the chip, on its inner side, sharing one edge: one chip in two parts
    el.style[L ? 'left' : 'right'] = (10 + cw - 1) + 'px';
    el.style.borderColor = getComputedStyle(c).borderTopColor;
    el.style.borderRadius = L ? inn + ' ' + out + ' ' + out + ' ' + inn : out + ' ' + inn + ' ' + inn + ' ' + out;
    c.style.borderRadius = L ? out + ' ' + inn + ' ' + inn + ' ' + out : inn + ' ' + out + ' ' + out + ' ' + inn;
    c.dataset.dcJoined = '1';
  }
  dock();
  // the Fifteen chip redraws by itself (a round, a break, a room): follow it. No timer.
  window.dcChatDock = new MutationObserver(function () { dock(); });
  window.dcChatDock.observe(document.body, {childList: true});
})(__VIEW__);
"""


def pill_js(view):
    return PILL_JS.replace("__VIEW__", json.dumps(view))

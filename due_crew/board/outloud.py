"""Out loud's window over the board: what it is, a card to hear first, what it downloads and how far that is, then how to start.

outloud/offer.py makes the view and answers its presses (duecrew:outloud:<what>); here it's only drawn. The same window
follows the download: dcOutLoud.set(view) draws the new state in the open one."""

import json as _json

from ..words import later as _later, t as _t
from .base import _pycmd
from .page import js_words
from .windows import POP_JS

OUTLOUD_WORDS = (
    _later("Out loud"), _later("Beta"), _later("Close"),
    _later("Pip reads you the card. You say the answer. It’s graded on the spot."),
    _later("Hear one"), _later("Stop the sample"), _later("Pip"), _later("You"),
    _later("Say it your way"), _later("Close answers count. “Make that hard” and “undo” work too. English only, for now."),
    _later("Nothing you say leaves this computer"), _later("Your cards don’t either. Once it’s here, it works with no internet."),
    _later("One download, about {mb} MB"),
    _later("Pip’s voice, by hexgrad"), _later("hears your answers, by OpenAI"), _later("runs those two, apart from Anki’s own"),
    _later("All free and open, from GitHub, Hugging Face and Python’s own library site. It takes about {disk} GB of disk, and Settings › Study takes it off again."),
    _later("Not now"), _later("Download {mb} MB"), _later("{mb} MB"), _later("Only {free} GB is free on this computer, and Out loud needs {disk} GB."),
    _later("Pip is learning to talk"), _later("{done} of {mb} MB"), _later("about {n} min left"), _later("less than a minute left"),
    _later("Putting it together. Another minute or so."),
    _later("Close this and keep studying. Pip will say when it’s ready."), _later("Stop"), _later("Keep studying"),
    _later("The download stopped"), _later("What’s here already is kept, so it carries on from there."), _later("Try again"),
    _later("Pip’s ready"),
    _later("Your computer will ask if Anki may use the microphone. Say yes, or Pip can’t hear you."),
    _later("Find a quiet spot, or put headphones on."),
    _later("Next time: {keys} in any deck, or Tools › Due Crew › Out loud."), _later("Done"), _later("Start now"),
)
# The sample: who says what, and when (seconds into outloud/sample.ogg)
SAMPLE = (("Pip", "Which nerve is damaged in wrist drop?", 0, 2.0), ("You", "Um, the radial nerve.", 2.56, 4.14),
          ("Pip", "Yes! The radial nerve.", 4.49, 5.92), ("You", "Make that hard.", 6.67, 7.71),
          ("Pip", "Okay, hard. Next one.", 8.06, 9.7))

OUTLOUD_JS = r"""
(function () {
    var V = __VIEW__, LINES = __LINES__;
    if (window.dcOutLoud && window.dcOutLoud.up()) { window.dcOutLoud.set(V); return; }
    function W(s, m) {
        s = (V.w && V.w[s]) || s;
        return s.replace(/\{(\w+)\}/g, function (all, k) { return m && m[k] != null ? m[k] : all; });
    }
    var T = window.dcPop.theme(), tok = T.tok;
    var bg = tok('bg', '#ffffff', '#1c1c1c'), ink = tok('ink', '#333333', '#dfe1dc'), line = tok('line', '#e2e2da', '#3d403b'),
        well = tok('well', '#f2f2ec', '#2b2d29'), muted = tok('muted', '#6f736b', '#9a9e94'),
        accent = tok('accent', '#2e7d32', '#7cc47f'), you = tok('you-bg', '#e9f2e9', '#2c372b');
    function el(tag, cls, text) {
        var e = document.createElement(tag);
        if (cls) { e.className = cls; }
        if (text != null) { e.textContent = text; }
        return e;
    }
    function icon(d) {
        var s = el('span', 'ic');
        s.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + '</svg>';
        return s;
    }
    var ICONS = {
        say: '<path d="M4 5h16v11H11l-5 4v-4H4z"/><path d="M8 10.5h8"/>',
        here: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
        get: '<path d="M12 4v11M7.5 11l4.5 4.5L16.500 11M4 20h16"/>'
    };
    var pop = window.dcPop.make({ id: 'dc-outloud', label: W('Out loud'), z: 82, pad: '7vh 16px 16px' }), back = pop.back;
    var css = el('style');
    css.textContent = pop.css(
        '#dc-outloud *{box-sizing:border-box;}' +
        '#dc-outloud .cw{width:480px;max-width:100%;border-radius:16px;padding:18px 20px 16px;text-align:left;font-family:' + T.font + ';' +
          'box-shadow:0 16px 60px rgba(0,0,0,.35);background:' + bg + ';color:' + ink + ';border:1px solid ' + line + ';font-size:13px;line-height:1.45;}' +
        '#dc-outloud button{font-family:inherit;color:inherit;line-height:normal;font-weight:400;cursor:pointer;}' +
        '#dc-outloud .in{display:flex;flex-direction:column;gap:14px;}#dc-outloud p{margin:0;}' +
        '#dc-outloud .t{display:flex;align-items:center;gap:12px;}' +
        '#dc-outloud .t svg{display:block;width:58px;height:69px;flex:none;}#dc-outloud .t>div{min-width:0;}' +
        '#dc-outloud .t b{font-size:19px;}#dc-outloud .t p{font-size:14px;margin-top:2px;}' +
        '#dc-outloud .beta{margin-left:8px;font-size:11px;font-weight:700;border-radius:999px;padding:1px 8px;background:' + you + ';color:' + accent + ';vertical-align:2px;}' +
        '#dc-outloud .smp{border-radius:12px;background:' + well + ';padding:12px;display:grid;gap:5px;}' +
        '#dc-outloud .ln{justify-self:start;max-width:86%;padding:5px 11px;border-radius:12px;background:' + bg + ';opacity:.62;transition:opacity .15s;}' +
        '#dc-outloud .ln.me{justify-self:end;background:' + you + ';}#dc-outloud .ln.now{opacity:1;}#dc-outloud .ln.now{font-weight:600;}' +
        '#dc-outloud .ln small{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);}' +
        '#dc-outloud .hear{display:inline-flex;align-items:center;gap:8px;justify-self:start;border:1px solid ' + line + ';background:' + bg + ';border-radius:99px;padding:5px 14px 5px 11px;font-size:13px;font-weight:600;margin-bottom:4px;}' +
        '#dc-outloud .hear:hover{border-color:' + accent + ';}#dc-outloud .hear svg{color:' + accent + ';}' +
        '#dc-outloud .why{display:grid;gap:11px;}#dc-outloud .why>div{display:grid;grid-template-columns:20px 1fr;gap:11px;}' +
        '#dc-outloud .why b{display:block;}#dc-outloud .why span span{color:' + muted + ';font-size:12.5px;}#dc-outloud .ic{color:' + accent + ';}' +
        '#dc-outloud .what{list-style:none;margin:6px 0 7px;padding:0;border:1px solid ' + line + ';border-radius:10px;font-size:12.5px;}' +
        '#dc-outloud .what li{display:flex;justify-content:space-between;gap:12px;margin:0;padding:6px 10px;}#dc-outloud .what li+li{border-top:1px solid ' + line + ';}' +
        '#dc-outloud .what b{display:inline;}#dc-outloud .what small{display:block;color:' + muted + ';font-size:11.5px;overflow-wrap:anywhere;}' +
        '#dc-outloud .what em{font-style:normal;white-space:nowrap;color:' + muted + ';font-variant-numeric:tabular-nums;}' +
        '#dc-outloud .pb{height:10px;border-radius:99px;background:' + well + ';overflow:hidden;}' +
        '#dc-outloud .pb i{display:block;height:100%;border-radius:99px;background:' + accent + ';transition:width .4s;}' +
        '#dc-outloud .cnt{display:flex;justify-content:space-between;gap:12px;font-size:12.5px;color:' + muted + ';font-variant-numeric:tabular-nums;margin-top:6px;}' +
        '#dc-outloud .foot{position:sticky;bottom:-16px;margin:-8px 0 -8px;padding:8px 0;background:' + bg + ';}' +  // in sight on a short screen
        '#dc-outloud .say{color:' + muted + ';}#dc-outloud .err{border-left:3px solid #d32f2f;padding:2px 0 2px 10px;overflow-wrap:anywhere;}' +
        '#dc-outloud button:focus-visible{outline:2px solid ' + accent + ' !important;outline-offset:2px;}' +
        '@media (prefers-reduced-motion: reduce){#dc-outloud .pb i,#dc-outloud .ln{transition:none;}}');
    back.appendChild(css);
    var card = el('div', 'cw'), box = null, sound = null, rows = [];
    back.appendChild(card);

    function say(what) { if (typeof pycmd !== 'undefined') { pycmd('duecrew:outloud:' + what + '|' + window.dcBK); } }
    function hush() { if (sound) { sound.pause(); sound = null; } rows.forEach(function (r) { r.classList.remove('now'); }); playing(false); }
    function out(what) { hush(); pop.close(); say(what); }
    var hear = null;
    function playing(on) {
        if (!hear) { return; }
        hear.innerHTML = '<svg width="13" height="13" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">' +
            (on ? '<rect x="3" y="3" width="14" height="14" rx="2"/>' : '<path d="M5 2.500v15l12-7.500z"/>') + '</svg>';
        hear.appendChild(el('span', null, W(on ? 'Stop the sample' : 'Hear one')));
    }
    function play() {
        if (sound) { hush(); return; }
        var s = sound = new Audio(V.sample);
        playing(true);
        (function tick() {
            if (sound !== s) { return; }
            LINES.forEach(function (l, i) { rows[i].classList.toggle('now', s.currentTime >= l[2] && s.currentTime < l[3] + .15); });
            requestAnimationFrame(tick);
        })();
        s.onended = s.onerror = function () { if (sound === s) { hush(); } };
        var p = s.play();
        if (p && p.catch) { p.catch(function () { if (sound === s) { hush(); } }); }
    }
    function top(title, words) {
        var t = el('div', 't'), d = el('div');
        t.innerHTML = V.pip || '';
        d.appendChild(el('b', null, title));
        d.appendChild(el('span', 'beta', W('Beta')));
        d.appendChild(el('p', null, words));
        t.appendChild(d);
        box.appendChild(t);
    }
    function foot(no, noDoes, go, goDoes, off) {
        var f = el('div', 'foot'), a = el('button', 'no', no), b = el('button', 'go', go);
        a.type = b.type = 'button';
        a.addEventListener('click', noDoes);
        b.addEventListener('click', goDoes);
        b.disabled = !!off;
        f.appendChild(a);
        f.appendChild(b);
        box.appendChild(f);
        return off ? a : b;
    }
    function row(kind, head, words) {
        var d = el('div'), s = el('span');
        d.appendChild(icon(ICONS[kind]));
        s.appendChild(el('b', null, head));
        s.appendChild(el('span', null, words));
        d.appendChild(s);
        return d;
    }
    var DRAW = {
        offer: function () {
            top(W('Out loud'), W('Pip reads you the card. You say the answer. It’s graded on the spot.'));
            var s = el('div', 'smp');
            hear = el('button', 'hear');
            hear.type = 'button';
            hear.addEventListener('click', play);
            playing(false);
            s.appendChild(hear);
            rows = LINES.map(function (l) {
                var r = el('div', l[0] === 'You' ? 'ln me' : 'ln');
                r.appendChild(el('small', null, W(l[0]) + ': '));
                r.appendChild(document.createTextNode(l[1]));
                s.appendChild(r);
                return r;
            });
            box.appendChild(s);
            var y = el('div', 'why');
            y.appendChild(row('say', W('Say it your way'), W('Close answers count. “Make that hard” and “undo” work too. English only, for now.')));
            y.appendChild(row('here', W('Nothing you say leaves this computer'), W('Your cards don’t either. Once it’s here, it works with no internet.')));
            y.appendChild(row('get', W('One download, about {mb} MB', V),
                W('All free and open, from GitHub, Hugging Face and Python’s own library site. It takes about {disk} GB of disk, and Settings › Study takes it off again.', V)));
            var list = el('ul', 'what'), at = y.lastChild.lastChild;
            (V.parts || []).forEach(function (p) {
                var i = el('li'), t = el('div');
                t.appendChild(el('b', null, p[0]));
                t.appendChild(document.createTextNode(' ' + W(p[1])));
                if (p[3]) { t.appendChild(el('small', null, p[3])); }
                i.appendChild(t);
                i.appendChild(el('em', null, W('{mb} MB', { mb: p[2] })));
                list.appendChild(i);
            });
            at.insertBefore(list, at.lastChild);
            box.appendChild(y);
            if (V.tight) { box.appendChild(el('p', 'err', W('Only {free} GB is free on this computer, and Out loud needs {disk} GB.', V))); }
            return foot(W('Not now'), function () { out('later'); }, W('Download {mb} MB', V), function () { hush(); say('get'); }, V.tight);
        },
        working: function () {
            top(W('Pip is learning to talk'), W('Close this and keep studying. Pip will say when it’s ready.'));
            var d = el('div'), b = el('div', 'pb'), i = el('i'), c = el('div', 'cnt');
            b.setAttribute('role', 'progressbar');
            b.setAttribute('aria-valuemin', 0);
            b.setAttribute('aria-valuemax', 100);
            b.appendChild(i);
            d.appendChild(b);
            d.appendChild(c);
            box.appendChild(d);
            fill = function () {
                var p = V.last ? 100 : Math.min(100, Math.round(100 * V.done / V.mb));
                i.style.width = p + '%';
                b.setAttribute('aria-valuenow', p);
                c.textContent = '';
                c.appendChild(el('span', null, V.last ? W('Putting it together. Another minute or so.') : W('{done} of {mb} MB', V)));
                if (!V.last && V.left != null) { c.appendChild(el('span', null, V.left > 1 ? W('about {n} min left', { n: V.left }) : W('less than a minute left'))); }
            };
            fill();
            return foot(W('Stop'), function () { out('stop'); }, W('Keep studying'), function () { out('close'); });
        },
        failed: function () {
            top(W('The download stopped'), W('What’s here already is kept, so it carries on from there.'));
            box.appendChild(el('p', 'err', V.error || ''));
            return foot(W('Not now'), function () { out('close'); }, W('Try again'), function () { say('get'); });
        },
        ready: function () {
            top(W('Pip’s ready'), W('Find a quiet spot, or put headphones on.'));
            box.appendChild(el('p', null, W('Your computer will ask if Anki may use the microphone. Say yes, or Pip can’t hear you.')));
            box.appendChild(el('p', 'say', W('Next time: {keys} in any deck, or Tools › Due Crew › Out loud.', V)));
            return foot(W('Done'), function () { out('close'); }, W('Start now'), function () { out('start'); });
        }
    };
    var fill = null, state = '';
    function draw() {
        if (state === V.state && fill) { fill(); return; }
        hush();
        hear = fill = null;
        state = V.state;
        if (box) { box.remove(); }
        box = el('div', 'in');
        box.setAttribute('aria-live', 'polite');
        card.appendChild(box);
        var b = DRAW[state]();
        try { b.focus({ preventScroll: true }); } catch (x) { b.focus(); }
    }
    window.dcOutLoud = {
        up: function () { return !!document.getElementById('dc-outloud'); },
        set: function (v) { V = v; draw(); }
    };
    pop.show(card, { esc: function () { out(state === 'offer' ? 'later' : 'close'); }, closing: hush });
    draw();
})();
"""


def outloud_line(view):
    """Told once, in a line at the board's foot: what it is, the way to hear it, and away."""
    return (f'<div class="dc-calm"><span>{_t("<b>New:</b> Pip can quiz you out loud. You say the answer, Pip grades it.")}</span><span class="sp"></span>'
            f'<a href="#" onclick="{_pycmd("outloud:see")}">{_t("Hear one")}</a>'
            f'<a href="#" onclick="{_pycmd("outloud:told")}">{_t("Not now")}</a></div>') if (view or {}).get("tell") else ""


def outloud_row_js(view):
    """Settings' row, open while the download goes on: how far it is."""
    words = _t("{done} of {mb} MB", done=int(view.get("done") or 0), mb=int(view.get("mb") or 0))
    return ("(function(){var a=document.querySelector('#due-crew [data-f=\"outloudsee\"]');if(a&&%s){a.textContent=%s;}})();"
            % ("true" if view.get("state") == "working" else "false", _json.dumps(words).replace("</", "<\\/")))


def _script(view):
    said = js_words(OUTLOUD_WORDS)
    return _json.dumps(dict(view, w=said) if said else view).replace("</", "<\\/")


def outloud_js(view):
    """Opens the window. view: {state: offer, working, failed or ready; mb: what's to come down; parts: [[name, its job, MB, what else is in it]]; disk, free: GB; tight;
    done, left: MB and minutes; last: everything is here; error; keys; pip: my own Pip's markup; sample: its address}."""
    return POP_JS + OUTLOUD_JS.replace("__VIEW__", _script(view)).replace("__LINES__", _json.dumps(SAMPLE))


def outloud_set_js(view):
    """The same window, if it's still open, in its new state."""
    return f"window.dcOutLoud && dcOutLoud.up() && dcOutLoud.set({_script(view)});"

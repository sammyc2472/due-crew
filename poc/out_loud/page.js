// On the review screen: the word being read lights up, or the card is covered so it has to be listened to.
// The card's own page is never changed: the light is a CSS highlight over its text, the cover a layer over it.
(() => {
  if (window.outLoud) return;
  const NAME = "out-loud", BLOCK = /^(block|flex|grid|table|table-cell|list-item)$/;
  let spots = [], timers = [];
  const style = document.createElement("style");
  style.textContent = `::highlight(${NAME}) { background-color: rgba(255, 158, 122, .55); }
    #out-loud-cover { position: fixed; inset: 0; z-index: 2147483000; display: grid; align-content: center; justify-items: center; padding: 28px 40px;
      box-sizing: border-box; overflow: auto; background: #12382b; color: #f3f8ee; transition: background .35s; cursor: default; text-align: center;
      font: 800 clamp(26px, 4.6vw, 44px)/1.2 system-ui, sans-serif; letter-spacing: -.012em; text-wrap: balance; }
    #out-loud-cover.yours { background: #7a2f18; } #out-loud-cover.had { background: #1f6b2a; } #out-loud-cover.not { background: #3a2c4e; }
    #out-loud-cover.long { font-size: clamp(20px, 2.8vw, 28px); font-weight: 600; line-height: 1.35; }
    #out-loud-cover[hidden] { display: none; }
    #out-loud-cover span { opacity: 0; transition: opacity .12s; } #out-loud-cover span.out { opacity: 1; }
    #out-loud-cover button { all: unset; position: fixed; top: 12px; right: 16px; font: 400 13px system-ui, sans-serif; letter-spacing: 0; opacity: .75; text-decoration: underline;
      cursor: pointer; padding: 6px 8px; }
    #out-loud-cover button:hover { opacity: 1; }
    @media (prefers-reduced-motion: reduce) { #out-loud-cover, #out-loud-cover span { transition: none; } }
    #out-loud-pair { position: fixed; inset: 0; z-index: 2147483001; display: flex; flex-wrap: wrap; align-content: center; justify-content: center;
      gap: 16px; padding: 24px; overflow: auto; font: 17px/1.45 system-ui, sans-serif; text-align: center; box-sizing: border-box; }
    #out-loud-pair[hidden] { display: none; }
    #out-loud-pair section { flex: 1 1 240px; max-width: 380px; padding: 20px 18px; border: 1px solid; border-radius: 12px; opacity: .55; border-color: rgba(128, 128, 128, .5); }
    #out-loud-pair section.now, #out-loud-pair section.said { opacity: 1; }
    #out-loud-pair section.now { border-color: #ff9e7a; box-shadow: 0 0 0 2px #ff9e7a; }
    #out-loud-pair b { display: block; margin-top: 12px; font-size: 23px; min-height: 1.45em; }`;
  document.head.append(style);
  const cover = document.createElement("div");
  cover.id = "out-loud-cover";
  cover.hidden = true;
  const line = document.createElement("div"), peek = document.createElement("button");
  peek.tabIndex = -1;
  peek.onclick = () => { cover.hidden = true; };
  cover.append(line, peek);
  document.body.append(cover);
  const pair = document.createElement("div");
  pair.id = "out-loud-pair";
  pair.hidden = true;
  document.body.append(pair);

  const bare = (s) => s.toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N}]/gu, "");

  // The card's words in reading order, each with where it is. A word can be in two styles ("<b>hyper</b>kalemia").
  function onCard() {
    let text = "", last = null;
    const parts = [], walk = document.createTreeWalker(document.getElementById("qa") || document.body, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      if (n.nodeType === 1) { if (n.tagName === "BR" || n.tagName === "HR") text += "\n"; continue; }
      let up = n.parentElement;
      if (!up || up.closest("script, style, mjx-container") || !up.getClientRects().length) continue;
      while (up.parentElement && !BLOCK.test(getComputedStyle(up).display)) up = up.parentElement;
      if (up !== last) text += "\n";
      last = up;
      parts.push([text.length, n]);
      text += n.data;
    }
    const place = (at, end) => {
      let i = parts.length - 1;
      while (i > 0 && parts[i][0] > at - (end ? 1 : 0)) i--;
      return [parts[i][1], Math.min(at - parts[i][0], parts[i][1].data.length)];
    };
    return [...text.matchAll(/\[[^\]\n]*\]|[^\s/–—-]+/g)].map((m) => ({
      word: bare(m[0]), gap: m[0][0] === "[",
      range: () => {
        const r = document.createRange();
        r.setStart(...place(m.index));
        r.setEnd(...place(m.index + m[0].length, true));
        return r;
      },
    }));
  }

  function quiet() {
    timers.forEach(clearTimeout);
    timers = [];
    if (CSS.highlights) CSS.highlights.delete(NAME);
    if (!cover.hidden && cover.className !== "had" && cover.className !== "not") { cover.className = "yours"; line.textContent = ""; }
  }

  function dark(text) {
    const words = text.split(/\s+/).filter(Boolean);
    if (cover.className === "yours" || cover.className === "long") cover.className = "";
    cover.classList.toggle("long", words.length > 22);
    line.replaceChildren(...words.flatMap((w) => {
      const s = document.createElement("span");
      s.textContent = w.replace(/^blank\b/, "_____");
      return [s, " "];
    }));
    // No word timing from this voice: all of it, a little late.
    timers.push(setTimeout(() => { if (!line.querySelector(".out")) line.querySelectorAll("span").forEach((s) => s.classList.add("out")); }, 1600));
  }

  window.outLoud = {
    quiet,
    // What is about to be read: each of its words is looked for on the card, in order. One that isn't there (a symbol said
    // in full) leaves the light where it was.
    read(text) {
      quiet();
      if (!cover.hidden) dark(text);
      const card = onCard();
      let next = 0;
      spots = text.split(/\s+/).filter(Boolean).map((w) => {
        const said = w.split(/[/–—-]/).map(bare).filter(Boolean), first = said[0];
        if (!first) return null;
        const is = (i) => card[i].word === first || (first === "blank" && card[i].gap);
        const far = Math.min(card.length, next + (first.length < 4 ? 5 : 14));
        let from = next;
        while (from < far && !is(from)) from++;
        // A question and its answer said as one sentence start at the answer, then go back up to the question.
        if (from >= far && first.length > 4) from = card.findIndex((_, i) => is(i));
        for (let i = from; i >= 0 && i < card.length && (i < far || i === from); i++) {
          if (is(i)) {
            let end = i;
            while (end - i + 1 < said.length && card[end + 1]?.word === said[end - i + 1]) end++;
            next = end + 1;
            const r = card[i].range();
            if (end > i) { const e = card[end].range(); r.setEnd(e.endContainer, e.endOffset); }
            return r;
          }
        }
        return null;
      });
    },
    // [[which word, seconds from now], ...]
    at(times) {
      const said = [...line.querySelectorAll("span")];
      for (const [i, s] of times) if (said[i]) timers.push(setTimeout(() => said[i].classList.add("out"), s * 1000));
      if (!CSS.highlights) return;
      for (const [i, s] of times) if (spots[i]) timers.push(setTimeout(() => {
        CSS.highlights.set(NAME, new Highlight(spots[i]));
        const box = spots[i].getBoundingClientRect();
        if (box.height && (box.top < 0 || box.bottom > innerHeight)) spots[i].startContainer.parentElement.scrollIntoView({ block: "center" });
      }, s * 1000));
    },
    // The two they mix up: [[question, answer or ""], ...], and which is being asked. An empty list takes them away.
    pair(cards, now) {
      pair.hidden = !cards.length;
      const seen = getComputedStyle(document.body);
      pair.style.background = seen.getPropertyValue("--canvas") || "Canvas";
      pair.style.color = seen.getPropertyValue("--fg") || "CanvasText";
      pair.replaceChildren(...cards.map(([q, a], i) => {
        const card = document.createElement("section"), text = document.createElement("div"), answer = document.createElement("b");
        text.textContent = q.replace(/\bblank\b/g, "[...]");
        answer.textContent = a;
        card.className = a ? "said" : i === now ? "now" : "";
        card.append(text, answer);
        return card;
      }));
    },
    // Their own words, big, as they say them.
    heard(text) {
      if (cover.hidden) return;
      cover.className = "yours";
      line.textContent = text;
    },
    // How it went (1: right, 2: not), with the answer.
    mood(how, answer) {
      if (cover.hidden) return;
      cover.className = how === 1 ? "had" : "not";
      line.textContent = answer;
    },
    // The lights go down: the card is covered, and each word is there once it's been said.
    lights(on, show) {
      line.textContent = "";
      cover.className = "";
      cover.hidden = !on;
      if (show) peek.textContent = show;
    },
  };
})();

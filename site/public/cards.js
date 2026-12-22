"use strict";
// Share cards: pictures of my own studying,
// drawn here in the browser from numbers the page already has. Nothing is
// sent or kept: the picture goes out through the phone's share sheet, or
// downloads. One person's own numbers, no names, no ranks. The cards wear
// their own green, light or dark, whatever the site's theme or accent,
// because they leave the site.

const Cards = (() => {
  const FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif, "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji"';
  const LOOKS = {
    light: { bg: "#fbfbf6", ink: "#1f2a1f", mut: "#6a7568", g: "#2e7d32", g3: "#e3efe3", line: "#e3efe3", on: "#ffffff" },
    dark: { bg: "#141813", ink: "#eef2ea", mut: "#9fae9b", g: "#7cc47f", g3: "#243223", line: "#2c3a2b", on: "#122912" },
  };
  const SIZES = { story: [1080, 1350], link: [1200, 630], square: [1080, 1080] };
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  // "#rrggbb" mixed: k of a, the rest b (the Log's heat levels: 28/52/76/100%)
  const mix = (a, b, k) => {
    const p = (s) => [1, 3, 5].map((i) => parseInt(s.slice(i, i + 2), 16));
    const [x, y] = [p(a), p(b)];
    return `#${x.map((v, i) => Math.round(v * k + y[i] * (1 - k)).toString(16).padStart(2, "0")).join("")}`;
  };
  const level = (pal, l) => (l <= 0 ? pal.g3 : mix(pal.g, pal.g3, [0, 0.28, 0.52, 0.76, 1][Math.min(4, l)]));

  // the logo is final artwork: drawn from its own file, never re-typeset
  const logos = {};
  const logo = (look) => (logos[look] ||= new Promise((ok) => {
    const img = new Image();
    img.onload = () => ok(img); img.onerror = () => ok(null);
    img.src = look === "dark" ? "/logo-line-dark.svg" : "/logo-line.svg";
  }));

  function rr(c, x, y, w, h, r) {
    c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
    c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
  }
  function text(c, s, x, y, size, color, o = {}) {
    c.font = `${o.weight || 400} ${size}px ${FONT}`;
    c.fillStyle = color; c.textAlign = o.align || "left"; c.textBaseline = o.base || "alphabetic";
    if ("letterSpacing" in c) c.letterSpacing = o.track ? `${o.track}px` : "0px";
    c.fillText(s, x, y);
    const w = c.measureText(s).width;
    if ("letterSpacing" in c) c.letterSpacing = "0px";
    return w;
  }
  // a line that fits: shrinks to min, then ends in …
  function fit(c, s, max, size, min, weight) {
    let z = size;
    for (; z > min; z -= 2) { c.font = `${weight} ${z}px ${FONT}`; if (c.measureText(s).width <= max) return [s, z]; }
    c.font = `${weight} ${min}px ${FONT}`;
    let t = s;
    while (t.length > 1 && c.measureText(`${t}…`).width > max) t = t.slice(0, -1);
    return [t === s ? s : `${t.trimEnd()}…`, min];
  }
  const eyebrow = (c, s, x, y, size, pal, align) => text(c, s.toUpperCase(), x, y, size, pal.mut, { weight: 700, track: size * 0.12, align });
  async function head(c, pal, look, x, y, hgt) {
    const img = await logo(look);
    if (img) c.drawImage(img, x, y, (hgt * 910) / 76, hgt);
  }
  const hm = (ms) => { const m = Math.round(ms / 60000); return m >= 60 ? `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m` : `${m}m`; };
  const n = (v) => Number(v).toLocaleString("en-US");

  // ---- 3.8.1: Pip hops across my week (sharecard.py's landings and hops: change one, change both) ----
  // sev.still("hop", "%A%") from due_crew/sev.py, the one drawing; the suite checks this copy is it
  const SEV = '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80" viewBox="0 0 80 80"><g><g transform="translate(21.5 47) rotate(155)"><g><rect x="-2.6" y="-1" width="5.2" height="12.5" rx="2.6" style="fill:%A%"/></g></g><g transform="translate(58.5 47) rotate(-155)"><g><rect x="-2.6" y="-1" width="5.2" height="12.5" rx="2.6" style="fill:%A%"/></g></g><rect x="28.5" y="63" width="9" height="9.5" rx="3" style="fill:%A%"/><rect x="42.5" y="63" width="9" height="9.5" rx="3" style="fill:%A%"/><rect x="20" y="27" width="40" height="39" rx="12.5" style="fill:%A%"/><rect x="25" y="31" width="11" height="5" rx="2.5" style="fill:#fff" opacity=".22"/><g><path d="M28.8 44.4 q4.2 -4.6 8.4 0" fill="none" style="stroke:#1f2a1f" stroke-width="2.2" stroke-linecap="round"/><path d="M42.8 44.4 q4.2 -4.6 8.4 0" fill="none" style="stroke:#1f2a1f" stroke-width="2.2" stroke-linecap="round"/></g><path d="M35 50.5 q5 7 10 0 z" style="fill:#1f2a1f"/></g></svg>';
  // 3.9.6: sev.still("hop", "%A%", look=["gradcap"]), a finished plan's Pip in its grad cap (the suite checks it too)
  const SEV_CAP = '<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80" viewBox="0 0 80 80"><g><g transform="translate(21.5 47) rotate(155)"><g><rect x="-2.6" y="-1" width="5.2" height="12.5" rx="2.6" style="fill:%A%"/></g></g><g transform="translate(58.5 47) rotate(-155)"><g><rect x="-2.6" y="-1" width="5.2" height="12.5" rx="2.6" style="fill:%A%"/></g></g><rect x="28.5" y="63" width="9" height="9.5" rx="3" style="fill:%A%"/><rect x="42.5" y="63" width="9" height="9.5" rx="3" style="fill:%A%"/><rect x="20" y="27" width="40" height="39" rx="12.5" style="fill:%A%"/><rect x="25" y="31" width="11" height="5" rx="2.5" style="fill:#fff" opacity=".22"/><g><path d="M28.8 44.4 q4.2 -4.6 8.4 0" fill="none" style="stroke:#1f2a1f" stroke-width="2.2" stroke-linecap="round"/><path d="M42.8 44.4 q4.2 -4.6 8.4 0" fill="none" style="stroke:#1f2a1f" stroke-width="2.2" stroke-linecap="round"/></g><path d="M35 50.5 q5 7 10 0 z" style="fill:#1f2a1f"/><rect x="30" y="20" width="20" height="9" rx="2" style="fill:#30343b"/><path d="M21.5 20.5 L40 12.8 L58.5 20.5 L40 28.2 Z" style="fill:#454b55"/><path d="M40 20.5 L53 22 L53.6 30" stroke="#f2b33d" stroke-width="1.4" fill="none"/><rect x="51.8" y="29" width="3.6" height="5.4" rx="1.2" style="fill:#f2b33d"/><circle cx="40" cy="20.5" r="1.5" style="fill:#f2b33d"/></g></svg>';
  // 3.11.8: icons.still(CHEER_IC, "%A%") from due_crew/icons.py, a cheer's own drawing (the suite checks it too)
  const CHEER = '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="%A%" aria-hidden="true"><path d="M7.2 9.6c.5-1.2 1.6-1 2.7-.1l4.6 4.6c.9 1.1 1.1 2.2-.1 2.7L3.6 21.8c-.9.4-1.8-.5-1.4-1.4Z"/><rect x="11.2" y="4.2" width="3.6" height="3.6" rx="1" transform="rotate(18 13 6)"/><rect x="16.5" y="9" width="3.6" height="3.6" rx="1" transform="rotate(-14 18.3 10.8)"/><rect x="17.5" y="2.6" width="3.6" height="3.6" rx="1" transform="rotate(30 19.3 4.4)"/><rect x="10.9" y="1" width="2.6" height="2.6" rx="1" opacity="0.55" transform="rotate(-10 12.2 2.3)"/><rect x="20.3" y="14.1" width="2.6" height="2.6" rx="1" opacity="0.55" transform="rotate(12 21.6 15.4)"/></svg>';
  const SEV_SIZE = 1.8, SEV_FEET = 72.5 / 80, HOP = 0.45, DOT = 0.035, STEP = 0.16, ROOM = 100, YEAR_SEV = 220;
  const sevs = {};
  const svgImg = (key, svg, col) => (sevs[`${col}:${key}`] ||= new Promise((ok) => {
    const img = new Image();
    img.onload = () => ok(img); img.onerror = () => ok(null);
    img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg.split("%A%").join(col))}`;
  }));
  const sevImg = (col, cap) => svgImg(cap ? "cap" : "", cap ? SEV_CAP : SEV, col);
  // the days Pip lands on: the days studied so far, or today alone on today's card
  const landings = (d) => (d.sev ? d.days.map((c, i) => (c.studied && !c.future && (c.today || !d.one) ? i : -1)).filter((i) => i >= 0) : []);
  // a dotted arc from each day it landed on to the next (a day off under a long one), Pip standing on the last
  function hops(d, x0, top, s, gap, ring) {
    const land = landings(d), out = { arcs: [], dots: [], r: s * DOT, sev: null };
    if (!land.length) return out;
    const foot = (i) => [x0 + i * (s + gap) + s / 2, top - (d.days[i].today ? ring * 1.375 : 0)];
    for (let j = 0; j + 1 < land.length; j++) {
      const a = land[j], b = land[j + 1];
      out.arcs.push([a, b]);
      out.dots.push(...trail(foot(a), foot(b), s * HOP * Math.sqrt(b - a), s * STEP));
    }
    const [x, y] = foot(land[land.length - 1]), z = s * SEV_SIZE;
    out.sev = [x - z / 2, y - z * SEV_FEET, z];
    return out;
  }
  function trail(a, b, h, step) {
    const N = 48, pts = [], run = [0], dots = [];
    for (let k = 0; k <= N; k++) { const t = k / N; pts.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t - 4 * h * t * (1 - t)]); }
    for (let k = 0; k < N; k++) { const dx = pts[k + 1][0] - pts[k][0], dy = pts[k + 1][1] - pts[k][1]; run.push(run[k] + Math.sqrt(dx * dx + dy * dy)); }
    const m = Math.max(2, Math.floor(run[N] / step + 0.5));
    for (let i = 1, k = 0; i < m; i++) {
      const want = run[N] * i / m;
      while (run[k + 1] < want) k++;
      const f = (want - run[k]) / (run[k + 1] - run[k]);
      dots.push([pts[k][0] + (pts[k + 1][0] - pts[k][0]) * f, pts[k][1] + (pts[k + 1][1] - pts[k][1]) * f]);
    }
    return dots;
  }
  async function hop(c, hp, pal, pip) {
    if (!hp.sev) return;
    c.fillStyle = pal.g;
    hp.dots.forEach(([x, y]) => { c.beginPath(); c.arc(x, y, hp.r, 0, Math.PI * 2); c.fill(); });
    const img = await sevImg(pip || pal.g);
    if (img) c.drawImage(img, hp.sev[0], hp.sev[1], hp.sev[2], hp.sev[2]);
  }

  // ---- K1: my week ----
  async function week(c, W, H, size, d, on, pal, look) {
    const time = on.time && d.time ? hm(d.time) : null;
    const rev = on.reviews && d.reviews != null ? d.reviews : null;
    const big = time || (rev != null ? `${n(rev)} reviews` : d.one ? (d.studied ? "Studied" : "Not yet") : `${d.studied} day${d.studied === 1 ? "" : "s"}`);
    const days = d.one ? "today" : `${d.studied} of ${d.elapsed} day${d.elapsed === 1 ? "" : "s"}${d.elapsed < 7 ? " so far" : ""}`;
    const crew = on.crew && d.crew ? `with ${d.crew} crew ${d.one ? "today" : "this week"}` : "";
    const brow = d.one ? `Today · ${d.range}` : `My week · ${d.range}`;
    const streak = on.streak && d.streak ? d.streak : null;
    if (size === "link") {
      const P = 64;
      await head(c, pal, look, P, P, 34);
      eyebrow(c, brow, P, 214, 24, pal);
      text(c, big, P, 330, 104, pal.ink, { weight: 700 });
      const bits = [time && rev != null ? `${n(rev)} reviews` : null, on.reviews && d.newCards ? `${n(d.newCards)} new` : null, d.one ? null : days, streak ? `🔥 ${streak}` : null].filter(Boolean);
      text(c, fit(c, bits.join(" · "), 600, 30, 24, 400)[0], P, 392, 30, pal.mut);
      const x0 = 720, w = W - P - x0, gap = 12, s = (w - 6 * gap) / 7;
      d.days.forEach((x, i) => dayCell(c, x0 + i * (s + gap), 230, s, x, pal, 12, 4));
      d.days.forEach((x, i) => text(c, x.label, x0 + i * (s + gap) + s / 2, 230 + s + 38, 22, pal.mut, { weight: 700, align: "center" }));
      await hop(c, hops(d, x0, 230, s, gap, 4), pal, d.pip);  // the room above the squares is free
      text(c, [crew, "duecrew.com"].filter(Boolean).join(" · "), P, H - P, 26, pal.mut);
      return;
    }
    const P = 78;
    await head(c, pal, look, P, P, 40);
    eyebrow(c, brow, P, 236, 30, pal);
    text(c, big, P, 396, 150, pal.ink, { weight: 700 });
    text(c, d.one ? (d.studied || time || rev ? "studied today" : "nothing yet today") : `studied, ${days}`, P, 462, 38, pal.mut);
    const w = W - 2 * P, gap = 20, s = (w - 6 * gap) / 7, dy = landings(d).length ? ROOM : 0;
    d.days.forEach((x, i) => {
      dayCell(c, P + i * (s + gap), 560 + dy, s, x, pal, 26, 8);
      text(c, x.label, P + i * (s + gap) + s / 2, 560 + dy + s + 54, 30, pal.mut, { weight: 700, align: "center" });
    });
    await hop(c, hops(d, P, 560 + dy, s, gap, 8), pal, d.pip);
    c.fillStyle = pal.line; c.fillRect(P, 812 + dy, w, 3);
    const stats = [
      rev != null && time ? [n(rev), "reviews"] : null,
      on.reviews && d.newCards != null ? [n(d.newCards), "new cards"] : null,
      streak ? [`🔥 ${streak}`, "day streak"] : null,
    ].filter(Boolean);
    stats.forEach(([v, l], i) => {
      const x = P + (i * w) / 3;
      text(c, v, x, 912 + dy, 64, pal.ink, { weight: 700 });
      text(c, l, x, 962 + dy, 32, pal.mut);
    });
    if (crew) text(c, crew, P, H - P, 34, pal.mut);
    text(c, "duecrew.com", W - P, H - P, 34, pal.mut, { align: "right" });
  }
  function dayCell(c, x, y, s, d, pal, r, ring) {
    if (d.future) { c.strokeStyle = pal.g3; c.lineWidth = 3; rr(c, x + 1.5, y + 1.5, s - 3, s - 3, r); c.stroke(); return; }
    c.fillStyle = level(pal, d.lvl); rr(c, x, y, s, s, r); c.fill();
    if (d.today) { c.strokeStyle = pal.ink; c.lineWidth = ring * 0.75; rr(c, x - ring, y - ring, s + 2 * ring, s + 2 * ring, r + ring); c.stroke(); }
  }

  // ---- K2: my year in Anki ----
  async function year(c, W, H, size, d, on, pal, look) {
    const P = 72;
    await head(c, pal, look, P, P, 40);
    eyebrow(c, `My year in Anki · ${d.year}`, P, 236, 30, pal);
    text(c, `${n(d.studied)} day${d.studied === 1 ? "" : "s"}`, P, 380, 132, pal.ink, { weight: 700 });
    text(c, d.since ? `studied, since ${d.since}` : `studied in ${d.year}`, P, 446, 38, pal.mut);
    if (d.sev) { const img = await sevImg(d.pip || pal.g); if (img) c.drawImage(img, W - P - YEAR_SEV, 446 - YEAR_SEV * SEV_FEET, YEAR_SEV, YEAR_SEV); }  // 3.9.0: as sharecard's
    const w = W - 2 * P, cols = d.cols, gap = 4, s = (w - (cols - 1) * gap) / cols;
    d.cells.forEach((x, i) => {
      const cx = P + Math.floor(i / 7) * (s + gap), cy = 520 + (i % 7) * (s + gap);
      if (x.pre) { c.strokeStyle = pal.g3; c.lineWidth = 2; c.setLineDash([4, 3]); rr(c, cx + 1, cy + 1, s - 2, s - 2, 3); c.stroke(); c.setLineDash([]); return; }
      if (x.out) return;
      c.fillStyle = x.fut ? mix(pal.g3, pal.bg, 0.5) : level(pal, x.lvl); rr(c, cx, cy, s, s, 3); c.fill();
    });
    const top = 520 + 7 * (s + gap) + 40;
    c.fillStyle = pal.line; c.fillRect(P, top, w, 3);
    const stats = [
      on.time && d.minutes ? [`${n(Math.round(d.minutes / 60))}h`, "studied"] : null,
      on.reviews && d.reviews != null ? [n(d.reviews), "reviews"] : null,
      on.streak && d.streak ? [`${n(d.streak)} day${d.streak === 1 ? "" : "s"}`, "longest streak"] : null,
      on.best && d.best ? [n(d.best.n), `biggest day · ${d.best.day}`] : null,
    ].filter(Boolean);
    stats.forEach(([v, l], i) => {
      const x = P + (i % 2) * (w / 2), y = top + 110 + Math.floor(i / 2) * 150;
      text(c, v, x, y, 64, pal.ink, { weight: 700 });
      text(c, l, x, y + 48, 32, pal.mut);
    });
    await cheered(c, d, on, P, H - P - 64, pal);
    text(c, "duecrew.com", P, H - P, 34, pal.mut);
  }
  // 3.7.1: cheers my crew sent me (received only, never sent; only on my own cards)
  async function cheered(c, d, on, x, y, pal, px = 34) {
    if (!on.cheers || !d.cheers) return;
    const img = await svgImg("cheer", CHEER, pal.g);
    if (img) c.drawImage(img, x, y - px * 0.9, px * 1.1, px * 1.1);
    text(c, `Cheered on ${n(d.cheers)} time${d.cheers === 1 ? "" : "s"} by my crew`, x + px * 1.45, y, px, pal.ink, { weight: 600 });
  }

  // ---- 3.7.1: my Anki, all time: a bar a year ----
  function bars(c, x, y, w, h, years, pal, label) {
    const most = Math.max(1, ...years.map((r) => r.days));
    const best = years.reduce((b, r) => (r.days > (b?.days ?? -1) ? r : b), null);
    const gap = Math.min(24, w / years.length / 4), bw = Math.min(140, (w - gap * (years.length - 1)) / years.length);
    years.forEach((r, i) => {
      const bh = Math.max(r.days ? 6 : 0, Math.round((r.days / most) * h));
      const bx = x + i * (bw + gap);
      c.fillStyle = r === best ? pal.g : mix(pal.g, pal.g3, 0.5);
      if (bh) { rr(c, bx, y + h - bh, bw, bh, Math.min(10, bw / 4)); c.fill(); }
      text(c, `’${String(r.year).slice(2)}`, bx + bw / 2, y + h + label, label * 0.75, pal.mut, { weight: 700, align: "center" });
    });
  }
  async function alltime(c, W, H, size, d, on, pal, look) {
    const brow = `My Anki, all time · since ${d.since}`;
    const big = n(d.reviews);
    const stats = [
      [`${n(d.days)} day${d.days === 1 ? "" : "s"}`, "studied"],
      on.time && d.minutes ? [`${n(Math.round(d.minutes / 60))}h`, "in Anki"] : null,
      on.streak && d.streak ? [`${n(d.streak)} day${d.streak === 1 ? "" : "s"}`, `longest streak${d.streakYear ? ` · ${d.streakYear}` : ""}`] : null,
      on.best && d.bestYear ? [String(d.bestYear.year), `best year · ${n(d.bestYear.days)} days`] : null,
    ].filter(Boolean);
    if (size === "link") {
      const P = 64;
      await head(c, pal, look, P, P, 34);
      eyebrow(c, brow, P, 200, 22, pal);
      text(c, big, P, 316, 104, pal.ink, { weight: 700 });
      text(c, fit(c, ["reviews", ...stats.slice(0, 2).map(([v, l]) => `${v} ${l}`)].join(" · "), 560, 28, 22, 400)[0], P, 374, 28, pal.mut);
      bars(c, 700, 150, W - P - 700, 300, d.years, pal, 34);
      await cheered(c, d, on, P, H - P - 46, pal, 26);
      text(c, "duecrew.com", P, H - P, 26, pal.mut);
      return;
    }
    const P = 72;
    await head(c, pal, look, P, P, 40);
    eyebrow(c, brow, P, 236, 30, pal);
    text(c, big, P, 380, 132, pal.ink, { weight: 700 });
    text(c, "reviews", P, 446, 38, pal.mut);
    const w = W - 2 * P;
    bars(c, P, 510, w, 200, d.years, pal, 40);
    text(c, "days studied, a bar a year", P, 800, 28, pal.mut);
    const top = 836;
    c.fillStyle = pal.line; c.fillRect(P, top, w, 3);
    stats.forEach(([v, l], i) => {
      const x = P + (i % 2) * (w / 2), y = top + 96 + Math.floor(i / 2) * 136;
      text(c, v, x, y, 60, pal.ink, { weight: 700 });
      text(c, l, x, y + 46, 30, pal.mut);
    });
    await cheered(c, d, on, P, H - P - 64, pal);
    text(c, "duecrew.com", W - P, H - P, 34, pal.mut, { align: "right" });
  }

  // ---- K3: our squad's bingo ----
  async function bingo(c, W, H, size, d, on, pal, look) {
    const P = 66;
    eyebrow(c, fit(c, `${d.name} · week ${d.week}`.toUpperCase(), 560, 28, 22, 700)[0], P, P + 26, 28, pal);
    text(c, d.shout, P, P + 112, 76, pal.g, { weight: 800, track: d.shout === "BINGO" ? 6 : 0 });
    await head(c, pal, look, W - P - (30 * 910) / 76, P, 30);
    const top = 230, bot = H - 120, gap = 22, w = W - 2 * P;
    const cw = (w - 2 * gap) / 3, ch = (bot - top - 2 * gap) / 3;
    for (let i = 0; i < 9; i++) {
      const x = P + (i % 3) * (cw + gap), y = top + Math.floor(i / 3) * (ch + gap);
      if (i === 4 && !d.done[4]) { c.strokeStyle = pal.g; c.lineWidth = 8; rr(c, x + 4, y + 4, cw - 8, ch - 8, 30); c.stroke(); }
      else { c.fillStyle = d.done[i] ? pal.g : pal.g3; rr(c, x, y, cw, ch, 30); c.fill(); }
      if (d.inLine[i]) { c.strokeStyle = pal.ink; c.lineWidth = 8; rr(c, x - 9, y - 9, cw + 18, ch + 18, 38); c.stroke(); }
      text(c, d.icons[i] || "", x + cw / 2, y + ch / 2 + 4, 104, pal.ink, { align: "center", base: "middle" });
      if (d.done[i]) text(c, "✓", x + cw - 26, y + ch - 22, 40, pal.on, { weight: 800, align: "right" });
    }
    text(c, `${d.stamps} of 9 · ${d.state}`, P, H - P + 6, 32, pal.mut);
    text(c, "duecrew.com", W - P, H - P + 6, 32, pal.mut, { align: "right" });
  }

  // ---- K4: a plan (3.9.6, the mock's redrawn: sharecard.py's plan card, change one, change both): its path a
  // segment a set, Pip hopping each one done and standing on the last, in its grad cap when it's finished;
  // "FINISHED", its name, "19 sets · 2,046 cards · 6 weeks" (on its way: "Halfway", "10 of 19 sets · 1,033 cards").
  // d: {name, sets, done, cards, weeks, brow, cap, last, sev, code}; without sets (the builder's), one segment, done
  const PLAN_TOP = 640, PLAN_H = 30, PLAN_SEV = [340, 280], PLAN_HOP = 0.78, PLAN_STEP = 15, PLAN_DOT = 3.2, PLAN_TRAIL = 20;
  const planGap = (sets) => (sets <= 30 ? 8 : sets <= 60 ? 4 : sets <= 120 ? 2 : 0);
  const plural = (k, w) => `${n(k)} ${w}${k === 1 ? "" : "s"}`;
  function planHops(d, x0, w, gap, W) {
    const segs = Math.max(1, d.sets || 0), done = !d.sets ? segs : Math.max(0, Math.min(segs, d.done || 0));
    const out = { dots: [], r: PLAN_DOT, sev: null };
    if (d.sev === false || !done) return out;
    const pitch = w + gap, foot = (i) => [x0 + i * pitch + w / 2, PLAN_TOP], h = Math.min(38, PLAN_HOP * pitch);
    for (let i = 0; i + 1 < (pitch >= PLAN_TRAIL ? done : 0); i++) out.dots.push(...trail(foot(i), foot(i + 1), h, PLAN_STEP));  // too close: Pip alone
    const z = done >= segs ? PLAN_SEV[0] : PLAN_SEV[1], [fx, fy] = foot(done - 1);
    out.sev = [Math.min(fx - z / 2, W - z + 8), fy - z * SEV_FEET, z];
    return out;
  }
  function planSub(d, on) {
    const cards = on.cards !== false, sets = d.sets || 0, done = d.done || 0;
    if (d.last) return `${d.last}, today`;
    if (sets && done < sets) return `${n(done)} of ${plural(sets, "set")}${cards ? ` · ${plural(d.cards || 0, "card")}` : ""}`;
    return [...(sets ? [plural(sets, "set")] : []), ...(cards ? [plural(d.cards || 0, "card")] : []), ...(d.weeks ? [plural(d.weeks, "week")] : [])].join(" · ");
  }
  async function plan(c, W, H, size, d, on, pal, look) {
    const P = 78;
    await head(c, pal, look, P, P, 40);
    const segs = Math.max(1, d.sets || 0), done = !d.sets ? segs : Math.max(0, Math.min(segs, d.done || 0));
    const gap = planGap(segs), w = (W - 2 * P - (segs - 1) * gap) / segs;
    for (let i = 0; i < segs; i++) { c.fillStyle = i < done ? pal.g : pal.g3; rr(c, P + i * (w + gap), PLAN_TOP, w, PLAN_H, Math.min(9, w / 3)); c.fill(); }
    const hp = planHops(d, P, w, gap, W);
    if (hp.sev) {
      c.fillStyle = pal.g;
      hp.dots.forEach(([x, y]) => { c.beginPath(); c.arc(x, y, hp.r, 0, Math.PI * 2); c.fill(); });
      const img = await sevImg(d.pip || pal.g, "cap" in d ? !!d.cap : (d.brow || "Finished") === "Finished");  // the builder's says nothing: finished
      if (img) c.drawImage(img, hp.sev[0], hp.sev[1], hp.sev[2], hp.sev[2]);
    }
    eyebrow(c, d.brow || "Finished", P, 790, 30, pal);
    const [nm, z] = fit(c, d.name || "", W - 2 * P, 96, 60, 700);
    text(c, nm, P, 902, z, pal.ink, { weight: 700 });
    text(c, planSub(d, on), P, 980, 40, pal.mut);
    if (on.code && d.code) text(c, `Follow it: ${d.code.slice(0, 4)} ${d.code.slice(4)}`, P, H - P, 34, pal.mut);
    text(c, "duecrew.com", W - P, H - P, 34, pal.mut, { align: "right" });
  }

  const DRAW = { week, today: week, year, alltime, bingo, plan };

  /** The sheet (K5): the card, switches for each number, size and look,
   *  then Share… (the phone's own sheet) or Download. Nothing is posted. */
  function open({ kind, title, data, file, sizes, switches, picker }) {
    const st = { size: sizes[0], look: (() => { try { return localStorage.getItem("dc-card-look") || "light"; } catch { return "light"; } })(),
      on: Object.fromEntries(switches.map((s) => [s.k, s.on !== false && !s.off])) };
    const cv = document.createElement("canvas");
    cv.className = "sc-canvas";
    let seq = 0, painting = Promise.resolve();
    // 3.8.1: what leaves the sheet waits for the picture on screen, Pip and the logo drawn in it
    const paint = () => (painting = draw());
    const drawn = async () => { for (let p; p !== painting;) { p = painting; await p.catch(() => {}); } };
    async function draw() {
      const mine = ++seq;
      const [W, H] = SIZES[st.size];
      const off = document.createElement("canvas"); off.width = W; off.height = H;
      const c = off.getContext("2d");
      const pal = LOOKS[st.look];
      c.fillStyle = pal.bg; c.fillRect(0, 0, W, H);
      await DRAW[kind](c, W, H, st.size === "link" && !sizes.includes("link") ? sizes[0] : st.size, data, st.on, pal, st.look);
      if (mine !== seq) return;  // a later switch drew over this one
      cv.width = W; cv.height = H; cv.getContext("2d").drawImage(off, 0, 0);
      cv.style.aspectRatio = `${W} / ${H}`;
    }
    const seg = (key, opts, label) => h("div", { class: "sc-row" }, h("span", {}, label), h("span", { class: "seg" }, opts.map(([v, l]) =>
      h("button", { class: st[key] === v ? "on" : "", "aria-pressed": String(st[key] === v), onclick: (e) => {
        st[key] = v; if (key === "look") { try { localStorage.setItem("dc-card-look", v); } catch { /* fine */ } }
        e.currentTarget.parentNode.querySelectorAll("button").forEach((b) => { const me = b === e.currentTarget; b.className = me ? "on" : ""; b.setAttribute("aria-pressed", String(me)); });
        paint();
      } }, l))));
    const rows = switches.map((s) => h("label", { class: `sc-row${s.off ? " off" : ""}`, title: s.off || "" },
      h("span", {}, s.label, s.off ? h("small", { class: "muted" }, ` · ${s.off}`) : null),
      h("input", { type: "checkbox", role: "switch", ...(st.on[s.k] ? { checked: "" } : {}), ...(s.off ? { disabled: "" } : {}),
        onchange: (e) => { st.on[s.k] = e.target.checked; paint(); } })));
    const say = h("small", { class: "muted", role: "status" }, "Made here, from your own numbers. Nothing is posted or kept.");
    // 3.7.1: which year (or All time), when the card has a choice; the sheet
    // keeps its switches and look, and the size row follows what the card takes
    let sizeRow = null;
    const pick = picker ? h("div", { class: "sc-years", role: "group", "aria-label": "Which" }, picker.options.map(([k, l]) =>
      h("button", { class: `${k === picker.value ? "on" : ""}${k === "all" ? " all" : ""}`, "aria-pressed": String(k === picker.value), onclick: (e) => {
        const next = picker.choose(k);
        ({ kind, data, file, sizes } = next);
        if (!sizes.includes(st.size)) st.size = sizes[0];
        e.currentTarget.parentNode.querySelectorAll("button").forEach((b) => { const me = b === e.currentTarget; b.classList.toggle("on", me); b.setAttribute("aria-pressed", String(me)); });
        dlg.querySelector(".sc-head b").textContent = next.title;
        const fresh = sizes.length > 1 ? seg("size", sizes.map((z) => [z, z === "story" ? "Story" : z === "link" ? "Link" : "Square"]), "Size") : h("span");
        sizeRow.replaceWith(fresh); sizeRow = fresh;
        paint();
      } }, l))) : null;
    const blob = () => drawn().then(() => new Promise((ok) => cv.toBlob(ok, "image/png")));
    const name = () => `${file}-${st.size}.png`;
    const download = async () => {
      const b = await blob(); if (!b) return;
      const url = URL.createObjectURL(b);
      const a = h("a", { href: url, download: name() }); document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      say.textContent = "Downloaded.";
    };
    const canShare = (() => { try { return !!navigator.canShare && navigator.canShare({ files: [new File([""], "x.png", { type: "image/png" })] }); } catch { return false; } })();
    // K8: on a computer, most chats take a pasted picture (Safari wants the promise at once)
    const canCopy = !canShare && !!(navigator.clipboard && navigator.clipboard.write && window.ClipboardItem);
    const copyPic = async () => {
      try { await navigator.clipboard.write([new ClipboardItem({ "image/png": blob() })]); say.textContent = "Copied. Paste it into a chat."; }
      catch { say.textContent = "Couldn’t copy here. Download works."; }
    };
    const share = async () => {
      const b = await blob(); if (!b) return;
      try { await navigator.share({ files: [new File([b], name(), { type: "image/png" })] }); }
      catch (err) { if (err && err.name !== "AbortError") say.textContent = "Couldn’t open sharing here. Download works."; }
    };
    const dlg = h("dialog", { class: "sc-dlg", "aria-label": title },
      h("div", { class: "sc-head" }, h("b", {}, title), h("button", { class: "linkish", "aria-label": "Close", onclick: () => dlg.close() }, "✕")),
      h("div", { class: "sc-body" }, h("div", { class: "sc-pic" }, cv),
        h("div", { class: "sc-side" }, pick, rows,
          (sizeRow = sizes.length > 1 ? seg("size", sizes.map((s) => [s, s === "story" ? "Story" : s === "link" ? "Link" : "Square"]), "Size") : h("span")),
          seg("look", [["light", "Light"], ["dark", "Dark"]], "Look"),
          h("div", { class: "row" }, canShare ? h("button", { onclick: share }, "Share…") : null,
            canCopy ? h("button", { onclick: copyPic }, "Copy picture") : null,
            h("button", { class: canShare || canCopy ? "ghost" : "", onclick: download }, "Download")),
          say)));
    dlg.addEventListener("close", () => dlg.remove());
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });  // a click outside the sheet
    document.body.append(dlg);
    dlg.showModal();
    paint();
    return dlg;
  }

  /** A date as the cards say it: "28 Sep". */
  const short = (iso) => { const [y, m, d] = iso.split("-").map(Number); return `${d} ${MONTHS[m - 1]}`; };
  return { open, short, SIZES, MONTHS };
})();

// selection-fragility live demo (vanilla). Two independent board instances share one
// examples dataset + one Pyodide engine: a hero showcase, and a sandbox in "See it on
// your data" that renders in place (examples + CSV drive the board right beside them).
import * as engine from "./engine.js";

const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
let EXAMPLES = null;
let heroBoard = null, dataBoard = null;
let allowHash = false; // suppress URL-hash writes during initial load (else readHash self-triggers a scroll)

// ---------- helpers ----------
const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
const svgEsc = (s) => String(s).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const flipPoint = (d) => { for (const s of d.curve) if (s.winner !== d.pooled_winner) return s.n; return null; };

function classify(d) {
  const flipN = flipPoint(d);
  const hasFlip = flipN != null;
  const thresh = Math.ceil(0.15 * d.T);
  let cls;
  if (hasFlip) cls = d.kstar <= thresh ? "fragile" : "borderline";
  else cls = (d.mcs_size || 1) >= 2 ? "borderline" : "robust";
  return { flipN, hasFlip, cls };
}

function flashBtn(b, txt) {
  if (!b) return; const o = b.textContent; b.textContent = txt;
  setTimeout(() => (b.textContent = o), 1500);
}

// ---------- a single interactive board, scoped to `root` ----------
function makeBoard(root, opts = {}) {
  const q = (s) => root.querySelector(s);
  const st = { key: null, N: 0, data: null, userMode: false, rows: {} };
  let lastAnnounced = null;

  function buildRows() {
    const board = q(".board");
    board.querySelectorAll(".bar-row").forEach((n) => n.remove());
    st.rows = {};
    for (const m of st.data.models) {
      const row = document.createElement("div");
      row.className = "bar-row";
      row.dataset.model = m;
      row.innerHTML =
        `<div class="bar-name"><span class="rank num"></span><span class="label"></span></div>` +
        `<div class="bar-track"><div class="bar-fill"></div><span class="win-pill hidden">WINNER</span></div>` +
        `<div class="bar-val num"></div>`;
      board.appendChild(row);
      st.rows[m] = row;
    }
  }

  function render(animate) {
    root.classList.remove("board-stale");
    if (!st.data) return;
    const d = st.data, step = d.curve[st.N];
    const board = q(".board");
    const models = [...d.models].sort((a, b) => step.means[a] - step.means[b]);
    const vals = models.map((m) => step.means[m]);
    const lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = (hi - lo) * 0.25 || 0.01;
    const { flipN } = classify(d);

    const oldTop = {};
    for (const m of models) oldTop[m] = st.rows[m].getBoundingClientRect().top;

    models.forEach((m, i) => {
      const row = st.rows[m];
      board.appendChild(row);
      const v = step.means[m];
      const goodness = (hi - v + pad) / (hi - lo + 2 * pad);
      const isWin = m === step.winner;
      const isRival = !isWin && m === (step.winner === d.pooled_winner ? d.rival : d.pooled_winner);
      row.dataset.role = isWin ? "winner" : isRival ? "rival" : "other";
      q(".rank") && (row.querySelector(".rank").textContent = i + 1);
      const lbl = row.querySelector(".label"); lbl.textContent = m; lbl.title = m;
      row.querySelector(".bar-fill").style.width = (10 + 88 * goodness).toFixed(1) + "%";
      row.querySelector(".bar-val").textContent = v.toFixed(4);
      row.querySelector(".win-pill").classList.toggle("hidden", !isWin);
    });

    if (animate && !reduced) {
      for (const m of models) {
        const row = st.rows[m];
        const dy = oldTop[m] - row.getBoundingClientRect().top;
        if (Math.abs(dy) > 0.5) {
          row.style.transition = "none";
          row.style.transform = `translateY(${dy}px)`;
          requestAnimationFrame(() => {
            row.style.transition = "transform var(--d-slow) var(--ease-emphatic)";
            row.style.transform = "";
          });
        }
      }
    }

    moveCrown(step.winner, animate);
    renderVerdict(step, flipN);
    renderSlider(flipN);
    announce(step);

    const sn = q(".source-note");
    if (sn) {
      if (d.source) {
        sn.innerHTML = d.sourceUrl
          ? `${esc(d.source)} <a href="${esc(d.sourceUrl)}" target="_blank" rel="noopener">source ↗</a>`
          : esc(d.source);
        sn.classList.remove("hidden");
      } else sn.classList.add("hidden");
    }
    if (opts.report) {
      const rep = document.querySelector("#report");
      if (rep && d.report) rep.textContent = d.report;
    }
  }

  function moveCrown(winner, animate) {
    const crown = q(".crown-float");
    const row = st.rows[winner];
    if (!crown) return;
    if (!row) { crown.classList.add("hidden"); return; }
    crown.classList.remove("hidden");
    const top = row.offsetTop + row.offsetHeight / 2 - 11;
    crown.style.transition = (!animate || reduced) ? "none" : "transform var(--d-slow) var(--ease-emphatic)";
    crown.style.transform = `translateY(${top}px)`;
    if (animate && !reduced) {
      crown.animate(
        [{ transform: `translateY(${top}px) scale(1)` },
         { transform: `translateY(${top}px) scale(1.18)`, offset: 0.5 },
         { transform: `translateY(${top}px) scale(1)` }],
        { duration: 460, easing: "cubic-bezier(0.34,1.56,0.64,1)" });
    }
  }

  function renderVerdict(step, flipN) {
    const d = st.data, T = d.T, unit = d.unit || "period";
    const { cls, hasFlip } = classify(d);
    const cur = step.winner, pooled = d.pooled_winner;
    q(".verdict").dataset.class = cls;
    const icon = cls === "fragile" ? "⚑" : cls === "robust" ? "✓" : "◑";
    q(".verdict-badge").innerHTML = `${icon} ${cls[0].toUpperCase() + cls.slice(1)}`;
    q(".verdict-kstar").innerHTML = hasFlip
      ? `k*=${d.kstar}<small>${unit}s to flip</small>`
      : `holds<small>no flip found</small>`;

    let text;
    if (cur !== pooled) {
      text = `Removing <b>${st.N} of ${T}</b> ${unit}s changes the winner — from <b>${esc(pooled)}</b> to <b>${esc(cur)}</b>.`;
    } else if (hasFlip && st.N < flipN) {
      const more = flipN - st.N;
      text = `Winner: <b>${esc(pooled)}</b>. Remove <b>${more} more</b> ${unit}${more > 1 ? "s" : ""} and the ranking flips.`;
    } else {
      const atMax = st.N >= d.curve.length - 1;
      text = `<b>${esc(pooled)}</b> stays #1 after removing ${st.N > 0 ? `the ${st.N} worst ` : ""}${unit}${st.N === 1 ? "" : "s"}${atMax ? " — the ranking holds" : ""}.`;
    }
    q(".verdict-text").innerHTML = text;

    let sub;
    if ((d.mcs_size || 1) >= 2) sub = `The top ${d.mcs_size} models fall within the 95% model-confidence set — statistically tied.`;
    else if (cls === "fragile") sub = `${esc(pooled)} is statistically identified, but its lead rests on a handful of ${unit}s.`;
    else sub = `No other model enters ${esc(pooled)}'s 95% model-confidence set.`;
    q(".verdict-sub").textContent = sub;

    const pos = hasFlip ? Math.min(95, (d.kstar / (0.3 * T)) * 100) : 96;
    q(".meter-marker").style.left = pos.toFixed(1) + "%";
    q(".meter-caption").textContent = hasFlip
      ? `k* = ${d.kstar} · MCS size ${d.mcs_size ?? "?"} · ${Math.round((d.kstar / T) * 100)}% of ${unit}s`
      : `holds through all ${d.curve.length - 1} removals · MCS size ${d.mcs_size ?? "?"}`;
    const tf = q(".try-flip");
    if (tf) tf.innerHTML = hasFlip ? "▶&nbsp; Watch it flip" : "▶&nbsp; Play the sweep";
  }

  function renderSlider(flipN) {
    const d = st.data, maxN = d.curve.length - 1, unit = d.unit || "period";
    const sl = q(".slider");
    sl.max = maxN; sl.value = st.N;
    sl.setAttribute("aria-valuemax", maxN);
    sl.setAttribute("aria-valuenow", st.N);
    sl.setAttribute("aria-valuetext", `Removing ${st.N} of ${d.T} worst ${unit}s. Current winner ${d.curve[st.N].winner}.`);
    const tick = q(".kstar-tick");
    if (tick) {
      if (flipN != null && maxN > 0) { tick.classList.remove("hidden"); tick.style.left = (flipN / maxN) * 100 + "%"; }
      else tick.classList.add("hidden");
    }
    q(".slider-readout") && (q(".slider-readout").textContent = `Remove ${st.N} of ${d.T} worst ${unit}s`);
    q(".slider-max-label") && (q(".slider-max-label").textContent = `remove ${maxN}`);
    const chips = d.curve[st.N].deleted.map((p) => `<span class="chip">${esc(p)}</span>`).join("");
    q(".deleted-chips") && (q(".deleted-chips").innerHTML = chips);
  }

  function announce(step) {
    const lr = q(".live-region"); if (!lr) return;
    const cur = step.winner;
    const msg = cur !== st.data.pooled_winner
      ? `Winner changed to ${cur} after removing ${st.N} of ${st.data.T}.`
      : `Removing ${st.N} of ${st.data.T}. Winner ${cur}.`;
    if (msg !== lastAnnounced) { lr.textContent = msg; lastAnnounced = msg; }
  }

  function setN(n, animate = true) {
    const maxN = st.data.curve.length - 1;
    st.N = Math.max(0, Math.min(maxN, n));
    render(animate);
    // NB: we deliberately do NOT write the URL hash on interaction — that would make
    // every reload deep-scroll past the hero. The hash is written only on "Copy link".
  }

  function load(key, animate = false) {
    st.key = key; st.userMode = false; st.data = EXAMPLES[key];
    const { flipN, hasFlip } = classify(st.data);
    st.N = hasFlip ? Math.max(0, flipN - 1) : Math.floor((st.data.curve.length - 1) / 2);
    buildRows(); render(animate);
    opts.onLoad && opts.onLoad(key);
  }

  function setUserData(result) {
    st.data = result; st.userMode = true; st.key = "custom";
    const { flipN, hasFlip } = classify(result);
    st.N = hasFlip ? Math.max(0, flipN - 1) : 0;
    buildRows(); render(false);
    opts.onLoad && opts.onLoad("custom");
  }

  // Guided demo: animate the slider from 0 up to k* so users who miss the slider
  // still see the winner flip (or, when robust, watch the ranking hold).
  let playing = false;
  function playFlip() {
    if (!st.data || playing) return;
    playing = true;
    const { flipN, hasFlip } = classify(st.data);
    const target = Math.min(st.data.curve.length - 1, hasFlip ? flipN : st.data.curve.length - 1);
    const btn = q(".try-flip");
    btn && (btn.disabled = true);
    const done = () => { playing = false; btn && (btn.disabled = false); };
    if (reduced) { setN(target, false); done(); return; }
    setN(0, false);
    let i = 0;
    const tick = () => {
      i += 1; setN(i, true);
      if (i < target) setTimeout(tick, 430); else done();
    };
    setTimeout(tick, 350);
  }

  function wire() {
    const sl = q(".slider");
    sl && sl.addEventListener("input", (e) => setN(+e.target.value, true));
    q('.stepper[data-dir="down"]')?.addEventListener("click", () => setN(st.N - 1));
    q('.stepper[data-dir="up"]')?.addEventListener("click", () => setN(st.N + 1));
    q('[data-share="link"]')?.addEventListener("click", (e) => {
      updateHash(st); navigator.clipboard?.writeText(location.href); flashBtn(e.currentTarget, "✓ Copied");
    });
    q('[data-share="badge"]')?.addEventListener("click", (e) => copyBadge(st, e.currentTarget));
    q('[data-share="png"]')?.addEventListener("click", (e) => exportPng(st, e.currentTarget));
    q(".try-flip")?.addEventListener("click", playFlip);
    const nudge = q(".nudge");
    if (nudge && !reduced) {
      setTimeout(() => nudge.classList.add("show"), 900);
      sl?.addEventListener("input", () => nudge.classList.remove("show"), { once: true });
      setTimeout(() => nudge.classList.remove("show"), 7000);
    }
  }

  return { load, setUserData, setN, render, wire, state: st, root };
}

// ---------- share ----------
function updateHash(st) {
  if (!allowHash) return; // don't write a hash during initial load
  history.replaceState(null, "", `#ex=${st.key}&n=${st.N}`);
}
function copyBadge(st, btn) {
  const d = st.data, { cls, hasFlip } = classify(d);
  const color = cls === "fragile" ? "orange" : cls === "robust" ? "brightgreen" : "yellow";
  const label = hasFlip ? `k*%3D${d.kstar}%20${cls}` : `robust`;
  const md = `![selection-fragility](https://img.shields.io/badge/selection--fragility-${label}-${color})`;
  navigator.clipboard?.writeText(md);
  flashBtn(btn, "✓ Copied");
}

// ---------- PNG share card (owned SVG → canvas, no deps) ----------
function cardSvg(st) {
  const cs = getComputedStyle(document.documentElement);
  const c = (n, fb) => cs.getPropertyValue(n).trim() || fb;
  const bg = c("--bg", "#fff"), surf = c("--surface", "#f7f8fa"), ink = c("--ink", "#0f1117"),
    t2 = c("--text-2", "#434a58"), muted = c("--muted", "#6b7280"), border = c("--border", "#e3e6ec"),
    accent = c("--accent", "#2f6bff"),
    rival = c("--series-rival", "#e69f00"), other = c("--series-other", "#c2c7d0"),
    robust = c("--robust", "#0f9d6b"), fragile = c("--fragile", "#b4420a"), warn = c("--warn", "#b8780a");

  const d = st.data, step = d.curve[st.N], T = d.T, unit = d.unit || "period";
  const { cls, hasFlip, flipN } = classify(d);
  const clsColor = cls === "fragile" ? fragile : cls === "robust" ? robust : warn;
  const clsLabel = (cls[0].toUpperCase() + cls.slice(1));
  const icon = cls === "fragile" ? "⚑" : cls === "robust" ? "✓" : "◑";
  const models = [...d.models].sort((a, b) => step.means[a] - step.means[b]);
  const vals = models.map((m) => step.means[m]);
  const lo = Math.min(...vals), hi = Math.max(...vals), pad = (hi - lo) * 0.25 || 0.01;
  const DISP = "'Space Grotesk','Inter',system-ui,sans-serif";
  const MONO = "'JetBrains Mono',ui-monospace,Menlo,monospace";
  const W = 1200, H = 630;

  const title = st.userMode ? "Your leaderboard" : (d.title || "Leaderboard");
  const headline = hasFlip
    ? (st.N >= flipN
        ? `Removing ${st.N} of ${T} ${unit}s flips the winner`
        : `The lead rests on ${d.kstar} ${unit}${d.kstar > 1 ? "s" : ""}`)
    : `Robust: the ranking holds through every removal`;

  const bx = 60, bLabelW = 214, trackX = bx + bLabelW + 14, trackW = 400;
  const n = models.length, rowH = Math.min(58, Math.floor(286 / n)), gap = Math.min(14, rowH * 0.22);
  const top0 = 232;
  let bars = "";
  models.forEach((m, i) => {
    const y = top0 + i * (rowH + gap);
    const v = step.means[m];
    const goodness = (hi - v + pad) / (hi - lo + 2 * pad);
    const w = Math.max(28, trackW * (0.1 + 0.88 * goodness));
    const isWin = m === step.winner;
    const isRival = !isWin && m === (step.winner === d.pooled_winner ? d.rival : d.pooled_winner);
    const fill = isWin ? accent : isRival ? rival : other;
    const cy = y + rowH / 2;
    bars +=
      (isWin ? `<text x="${bx - 30}" y="${cy + 9}" font-family="${MONO}" font-size="26" fill="${accent}">♔</text>` : "") +
      `<text x="${bx}" y="${cy + 5}" font-family="${DISP}" font-size="15" font-weight="600" fill="${ink}">${svgEsc(m.length > 26 ? m.slice(0, 25) + "…" : m)}</text>` +
      `<rect x="${trackX}" y="${y + 6}" width="${trackW}" height="${rowH - 12}" rx="7" fill="${surf}"/>` +
      `<rect x="${trackX}" y="${y + 6}" width="${w.toFixed(1)}" height="${rowH - 12}" rx="7" fill="${fill}"/>` +
      (isWin ? `<rect x="${trackX}" y="${y + 6}" width="${w.toFixed(1)}" height="${rowH - 12}" rx="7" fill="none" stroke="${ink}" stroke-opacity="0.25" stroke-width="2"/>` : "") +
      `<text x="${trackX + trackW}" y="${cy + 5}" text-anchor="end" font-family="${MONO}" font-size="15" fill="${t2}">${v.toFixed(4)}</text>`;
  });

  const px = 744, py = 200, pw = 396, ph = 300;
  const kstarNum = hasFlip ? `${d.kstar}` : "✓";
  const kstarSub = hasFlip ? `${unit}s to flip the winner` : "ranking holds";
  const mcs = (d.mcs_size || 1) >= 2
    ? `Top ${d.mcs_size} models statistically tied (95% MCS)`
    : (hasFlip ? `${svgEsc(d.pooled_winner)} identified but thin` : `No rival enters the 95% MCS`);
  const mpos = hasFlip ? Math.min(95, (d.kstar / (0.3 * T)) * 100) : 96;
  const meterX = px + 28, meterW = pw - 56, meterY = py + ph - 52;

  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
<defs><linearGradient id="meter" x1="0" x2="1">
  <stop offset="0" stop-color="${fragile}"/><stop offset="0.5" stop-color="${warn}"/><stop offset="1" stop-color="${robust}"/>
</linearGradient></defs>
<rect width="${W}" height="${H}" fill="${bg}"/>
<rect x="0" y="0" width="${W}" height="6" fill="${clsColor}"/>
<text x="60" y="78" font-family="${MONO}" font-size="16" fill="${accent}">♔ selection-fragility</text>
<text x="60" y="138" font-family="${DISP}" font-size="40" font-weight="700" fill="${ink}">${svgEsc(title)}</text>
<text x="60" y="180" font-family="${DISP}" font-size="22" font-weight="500" fill="${t2}">${svgEsc(headline)}</text>
${bars}
<rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="18" fill="${surf}" stroke="${border}" stroke-width="1.5"/>
<rect x="${px + 24}" y="${py + 22}" width="${(clsLabel.length) * 11 + 46}" height="30" rx="15" fill="${clsColor}" fill-opacity="0.14"/>
<text x="${px + 38}" y="${py + 42}" font-family="${MONO}" font-size="15" font-weight="700" fill="${clsColor}">${icon} ${clsLabel.toUpperCase()}</text>
<text x="${px + pw / 2}" y="${py + 146}" text-anchor="middle" font-family="${MONO}" font-size="112" font-weight="700" fill="${clsColor}">${kstarNum}</text>
<text x="${px + pw / 2}" y="${py + 176}" text-anchor="middle" font-family="${DISP}" font-size="15" fill="${muted}">${svgEsc(kstarSub)}</text>
<rect x="${meterX}" y="${meterY}" width="${meterW}" height="10" rx="5" fill="url(#meter)"/>
<circle cx="${meterX + meterW * mpos / 100}" cy="${meterY + 5}" r="9" fill="${bg}" stroke="${clsColor}" stroke-width="3"/>
<text x="60" y="586" font-family="${MONO}" font-size="15" fill="${muted}">pip install selection-fragility  ·  R == Python  ·  MIT</text>
<text x="${px + pw / 2}" y="${py + ph + 54}" text-anchor="middle" font-family="${DISP}" font-size="14" fill="${t2}">${mcs}</text>
</svg>`;
}

async function exportPng(st, btn) {
  try {
    const svg = cardSvg(st);
    const scale = 2, W = 1200, H = 630;
    const img = new Image();
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    await new Promise((res, rej) => { img.onload = res; img.onerror = rej; });
    const canvas = document.createElement("canvas");
    canvas.width = W * scale; canvas.height = H * scale;
    const ctx = canvas.getContext("2d");
    ctx.scale(scale, scale);
    ctx.drawImage(img, 0, 0, W, H);
    const blob = await new Promise((res) => canvas.toBlob(res, "image/png"));
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `selection-fragility-${st.key}-n${st.N}.png`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    flashBtn(btn, "✓ Saved");
  } catch (e) {
    flashBtn(btn, "× Failed");
  }
}

// ---------- engine status (single shared chip) ----------
function wireEngine() {
  const chip = document.querySelector("#engine-chip");
  if (!chip) return;
  engine.onStatus((status, detail) => {
    chip.className = "engine-chip " + (status === "ready" ? "ready" : status === "unavailable" ? "" : "busy");
    const txt = {
      downloading: "downloading engine…",
      init: detail.step ? detail.step + "…" : "starting…",
      ready: "live engine ready",
      unavailable: "live engine unavailable — examples still work",
    }[status] || "";
    const t = document.querySelector("#engine-chip-text"); if (t) t.textContent = txt;
  });
}

// Count a genuine demonstrated-use event (a live engine run on the user's own
// data), not a pageview. No-op unless GoatCounter is configured in index.html.
function track(event, engine) {
  try {
    if (window.goatcounter && typeof window.goatcounter.count === "function") {
      window.goatcounter.count({ path: engine ? `${event}-${engine}` : event, title: event, event: true });
    }
  } catch (e) { /* analytics must never break the demo */ }
}

// ---------- the "See it on your data" controls drive the data board ----------
function markCards(key) {
  document.querySelectorAll(".ex-card").forEach((c) =>
    c.setAttribute("aria-pressed", String(c.dataset.key === key)));
}

async function runUserCsv(source = "paste") {
  const csv = document.querySelector("#csv").value;
  const errEl = document.querySelector("#csv-error");
  errEl.classList.add("hidden");
  const btn = document.querySelector("#run");
  btn.disabled = true; btn.textContent = "Running…";
  try {
    const res = await engine.analyze(csv);
    dataBoard.setUserData(res);
    markCards("custom");
    track("report_generated", source); // source = "paste" | "upload"
  } catch (e) {
    errEl.textContent = e.message || "Couldn't read this as a leaderboard.";
    errEl.classList.remove("hidden");
    // Don't leave the previous result on screen masquerading as the failed input's.
    document.querySelector("#demo-data")?.classList.add("board-stale");
  } finally {
    btn.disabled = false; btn.textContent = "Analyze";
  }
}

function readCsvFile(file) {
  if (!file) return;
  const errEl = document.querySelector("#csv-error");
  if (file.size > 8 * 1024 * 1024) {
    errEl.textContent = "That file is larger than 8 MB — paste a smaller leaderboard.";
    errEl.classList.remove("hidden"); return;
  }
  const reader = new FileReader();
  reader.onload = () => { document.querySelector("#csv").value = String(reader.result || ""); runUserCsv("upload"); };
  reader.onerror = () => { errEl.textContent = "Couldn't read that file."; errEl.classList.remove("hidden"); };
  reader.readAsText(file);
}

function wirePopovers() {
  document.querySelectorAll(".ex-card .ex-info").forEach((info) => {
    const card = info.closest(".ex-card");
    const pop = card.querySelector(".ex-pop");
    if (!pop) return;
    info.addEventListener("mouseenter", () => pop.classList.add("open"));
    info.addEventListener("focus", () => pop.classList.add("open"));
    info.addEventListener("blur", () => pop.classList.remove("open"));
    info.addEventListener("click", (e) => { e.stopPropagation(); pop.classList.toggle("open"); });
    card.addEventListener("mouseleave", () => pop.classList.remove("open"));
    pop.addEventListener("click", (e) => e.stopPropagation()); // don't load the example
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") document.querySelectorAll(".ex-pop.open").forEach((p) => p.classList.remove("open"));
  });
}

function wireControls() {
  document.querySelectorAll(".ex-card").forEach((c) => {
    const open = () => { track("example_explored", c.dataset.key); dataBoard.load(c.dataset.key, true); };
    c.addEventListener("click", open);
    c.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); }
    });
  });
  wirePopovers();
  const input = document.querySelector("#csv-file"), upBtn = document.querySelector("#csv-upload-btn"),
    ta = document.querySelector("#csv");
  upBtn?.addEventListener("click", () => input?.click());
  input?.addEventListener("change", () => { readCsvFile(input.files?.[0]); input.value = ""; });
  if (ta) {
    ["dragenter", "dragover"].forEach((ev) =>
      ta.addEventListener(ev, (e) => { e.preventDefault(); ta.classList.add("drag"); }));
    ["dragleave", "drop"].forEach((ev) =>
      ta.addEventListener(ev, (e) => { e.preventDefault(); ta.classList.remove("drag"); }));
    ta.addEventListener("drop", (e) => { const f = e.dataTransfer?.files?.[0]; if (f) readCsvFile(f); });
  }
  document.querySelector("#run")?.addEventListener("click", () => runUserCsv("paste"));
  // example filter (All / Real data)
  document.querySelectorAll(".ex-filter button").forEach((b) =>
    b.addEventListener("click", () => applyExFilter(b.dataset.filter)));
  // language tabs (quickstart) — cosmetic
  document.querySelectorAll(".seg button[data-engine]").forEach((b) =>
    b.addEventListener("click", () => setEngineTab(b.dataset.engine)));
}

function applyExFilter(mode) {
  document.querySelectorAll(".ex-filter button").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.filter === mode)));
  const cards = [...document.querySelectorAll(".ex-card")];
  cards.forEach((c) => c.classList.toggle("hidden", mode === "real" && c.dataset.real !== "true"));
  const hint = document.querySelector("#ex-filter-hint");
  if (hint) hint.textContent = mode === "real" ? "Published datasets you can verify — the others are illustrative." : "";
  if (mode === "real") {
    const active = document.querySelector(`.ex-card[data-key="${dataBoard.state.key}"]`);
    if (!active || active.dataset.real !== "true") {
      const firstReal = cards.find((c) => c.dataset.real === "true");
      if (firstReal) dataBoard.load(firstReal.dataset.key, true);
    }
  }
}

function setEngineTab(which) {
  document.querySelectorAll(".seg button[data-engine]").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.engine === which)));
  document.querySelectorAll("[data-lang]").forEach((el) =>
    el.classList.toggle("hidden", el.dataset.lang !== which));
}

function readHash() {
  const m = new URLSearchParams(location.hash.slice(1));
  const key = m.get("ex"); const n = parseInt(m.get("n"), 10);
  if (key && EXAMPLES[key]) {
    dataBoard.load(key, false);
    markCards(key);
    if (!isNaN(n)) dataBoard.setN(n, false);
    document.querySelector("#your-data")?.scrollIntoView({ behavior: "auto", block: "start" });
  }
}

// ---------- boot ----------
export async function init() {
  wireEngine();
  EXAMPLES = await (await fetch(new URL("../data/examples.json", import.meta.url))).json();
  heroBoard = makeBoard(document.querySelector("#demo"), { hash: false, report: false });
  dataBoard = makeBoard(document.querySelector("#demo-data"), { hash: true, report: true, onLoad: markCards });
  heroBoard.wire();
  dataBoard.wire();
  const initialHash = location.hash; // captured before any load writes one
  heroBoard.load("forecast");  // hero keeps the clean, simple showcase
  dataBoard.load("helm");      // the explorer opens on the hot, real LLM leaderboard
  markCards("helm");
  wireControls();
  if (initialHash) readHash(); // only a real shared link scrolls to the result
  allowHash = true;            // from here on, interactions update the URL hash
  requestIdleCallback ? requestIdleCallback(() => engine.boot().catch(() => {})) :
    setTimeout(() => engine.boot().catch(() => {}), 1500);
  addEventListener("resize", () => { heroBoard.render(false); dataBoard.render(false); });
}

init();

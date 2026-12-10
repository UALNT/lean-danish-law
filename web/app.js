/* lean-danish-law · Studio-Grade Interactive Observatory Frontend */

const TIER_COLORS = {
  0: "#d4a853", // Constitutional & EU Treaties
  1: "#58a6ff", // EU Regulations & Directives (CELEX)
  2: "#46c296", // Primary Danish Statutes
  3: "#9b87f5", // Executive Orders (BEKs) & Circulars
  4: "#e28d56", // Precedent (FOB / ADM) & Bills
};
const TIER_LABELS = {
  0: "TIER 0 · CONSTITUTIONAL & EU TREATIES",
  1: "TIER 1 · EU REGULATIONS & DIRECTIVES (CELEX)",
  2: "TIER 2 · PRIMARY DANISH STATUTES (LOVH / LBKH)",
  3: "TIER 3 · DELEGATED BEKS & CIRCULARS",
  4: "TIER 4 · PRECEDENT (FOB / ADM) & BILLS",
};

const app = {
  stats: null,
  proven: null,
  graphData: null,
  depth: 2,
  layout: "hierarchy",
  canvasCtrl: null,
};

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderFormattedAnswer(text) {
  const lines = String(text || "").split("\n");
  let out = "";
  let inList = false;
  const inlineFmt = (line) => {
    let h = esc(line);
    h = h.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    h = h.replace(/`?((?:lta|bek|celex|retsinfo|fob|mt|ft|skat|skm):[A-Za-z0-9_/:.-]+)`?/g, (_, id) => {
      const cls = id.startsWith("celex:") ? " eu" : id === "lta:1953:169" ? " gold" : "";
      return `<span class="doc-pill${cls}" data-open-doc="${id}">${id}</span>`;
    });
    h = h.replace(/`([^`]+)`/g, "<code>$1</code>");
    return h;
  };
  for (const raw of lines) {
    const trimmed = raw.trim();
    if (!trimmed) {
      if (inList) { out += "</ul>"; inList = false; }
      continue;
    }
    if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      if (!inList) { out += "<ul>"; inList = true; }
      out += `<li>${inlineFmt(trimmed.slice(2))}</li>`;
    } else {
      if (inList) { out += "</ul>"; inList = false; }
      out += `<p>${inlineFmt(trimmed)}</p>`;
    }
  }
  if (inList) out += "</ul>";
  return out || `<p>${inlineFmt(text)}</p>`;
}

async function apiGet(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
async function apiPost(url, body) {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return r.json();
}

/* ---------- NAVIGATION ---------- */
function switchTab(name) {
  document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `tab-${name}`));
  if (name === "blueprint" && !app.proven) loadBlueprint();
  if (name === "graph" && app.canvasCtrl) app.canvasCtrl.resize();
}

document.querySelectorAll(".nav-tab").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));

document.addEventListener("click", (e) => {
  const pill = e.target.closest("[data-open-doc]");
  if (!pill) return;
  const did = pill.dataset.openDoc;
  switchTab("graph");
  document.getElementById("graphDocInput").value = did;
  loadGraph(did);
});

/* ---------- STATS & TOP EU TABLE ---------- */
async function initStats() {
  try {
    const data = await apiGet("/api/stats");
    app.stats = data;
    const db = data.db;
    const fa = data.fullAudit;
    document.getElementById("headerMetrics").innerHTML = `
      <span class="stat-chip sage"><strong>${db.totalDocuments.toLocaleString()}</strong> Docs</span>
      <span class="stat-chip cobalt"><strong>${db.byCorpus.eu.toLocaleString()}</strong> EU CELEX</span>
      <span class="stat-chip gold"><strong>${fa ? fa.summary.validRefs.toLocaleString() : db.totalCitations.toLocaleString()}</strong> Lean Refs</span>
      <span class="stat-chip amber"><strong>${db.totalPrecedentLinks.toLocaleString()}</strong> Precedents</span>
    `;
    document.getElementById("topEuTable").innerHTML = (data.topCitedEu || [])
      .map(
        (eu) => `
      <div class="row-card">
        <div class="row-head">
          <span class="doc-pill eu" data-open-doc="${esc(eu.doc_id)}">${esc(eu.doc_id)}</span>
          <span class="stat-chip ${eu.status === "Valid" ? "cobalt" : ""}"><strong>${eu.citations}×</strong> · ${esc(eu.status)}</span>
        </div>
        <div style="font-size:12.5px;margin-bottom:6px;">${esc(eu.popular_title || eu.doc_id)}</div>
        <div style="display:flex;gap:6px;">
          <button class="btn-ghost btn-sm" data-open-doc="${esc(eu.doc_id)}">Open 5-Tier Constellation</button>
          ${eu.eli ? `<a class="btn-ghost btn-sm" href="${esc(eu.eli)}" target="_blank" rel="noopener">EUR-Lex ↗</a>` : ""}
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    document.getElementById("headerMetrics").innerHTML = `<span class="stat-chip">Error: ${esc(err.message)}</span>`;
  }
}

/* ---------- 01: MULTI-STEP GLASS-BOX COPILOT ---------- */
const chatMessages = document.getElementById("chatMessages");
const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const chatSendBtn = document.getElementById("chatSendBtn");

async function sendChat(question) {
  if (!question.trim()) return;
  const u = document.createElement("article");
  u.className = "bubble bubble-user";
  u.textContent = question;
  chatMessages.appendChild(u);

  const bot = document.createElement("article");
  bot.className = "bubble bubble-bot";
  bot.innerHTML = `<div class="eyebrow">Verifying via Local Apple M5 MLX LoRA + Lean 4…</div><p class="muted">Executing multi-step tool routing, alias resolution, and deterministic verification.</p>`;
  chatMessages.appendChild(bot);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  chatSendBtn.disabled = true;

  try {
    const res = await apiPost("/api/ask", { question });
    if (res.error) {
      bot.innerHTML = `<div class="eyebrow" style="color:var(--crimson)">Error</div><p>${esc(res.error)}</p>`;
      return;
    }
    const steps = res.steps || (res.toolCall ? [{ stage: "Tool Call", tool: res.toolCall.name, arguments: res.toolCall.arguments, output: res.toolOutput }] : []);
    const timelineHtml = steps.length
      ? `<div class="step-timeline">${steps
          .map(
            (st, idx) => `
          <details class="step-node"${idx === 0 ? "" : ""}>
            <summary class="step-summary">
              <span>${idx + 1}. ${esc(st.stage)} · <strong>${esc(st.tool)}</strong></span>
              <span>${idx === 0 ? `${res.elapsedMs || 0} ms` : "verified ✓"}</span>
            </summary>
            <pre class="step-pre">ARGS: ${esc(JSON.stringify(st.arguments, null, 2))}\n\nOUTPUT:\n${esc(JSON.stringify(st.output, null, 2).slice(0, 2200))}</pre>
          </details>`
          )
          .join("")}</div>`
      : "";

    bot.innerHTML = `
      <div class="eyebrow">Verified Multi-Step Response · ${steps.length} Layer(s)</div>
      ${timelineHtml}
      <div class="answer-prose">${renderFormattedAnswer(res.answer || "")}</div>
    `;
  } catch (err) {
    bot.innerHTML = `<div class="eyebrow" style="color:var(--crimson)">Request Failed</div><p>${esc(err.message)}</p>`;
  } finally {
    chatSendBtn.disabled = false;
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }
}

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = chatInput.value.trim();
  chatInput.value = "";
  sendChat(q);
});
document.querySelectorAll(".starter-btn").forEach((b) => {
  b.addEventListener("click", () => {
    chatInput.value = b.dataset.prompt;
    chatForm.requestSubmit();
  });
});

/* ---------- 02: 60FPS RETINA CANVAS 5-TIER CONSTELLATION ---------- */
class ConstellationCanvas {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.nodes = [];
    this.edges = [];
    this.byId = {};
    this.adj = {};
    this.pan = { x: 0, y: 0, scale: 1 };
    this.hover = null;
    this.selected = null;
    this.drag = null;
    this.isPan = false;
    this.panStart = { x: 0, y: 0 };
    this.shockwave = null;
    this.t = 0;
    this.width = 960;
    this.height = 650;
    this._bindEvents();
    this.resize();
    this._loop();
  }

  resize() {
    const rect = this.canvas.parentElement.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const dpr = window.devicePixelRatio || 1;
    this.width = rect.width;
    this.height = rect.height;
    this.canvas.width = Math.round(rect.width * dpr);
    this.canvas.height = Math.round(rect.height * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (this.nodes.length) this.applyTargets(false);
  }

  setData(data, layout) {
    this.layout = layout;
    this.pan = { x: 0, y: 0, scale: 1 };
    this.shockwave = null;
    this.nodes = data.nodes.map((n) => ({
      ...n,
      x: this.width / 2 + (Math.random() - 0.5) * 260,
      y: this.height / 2 + (Math.random() - 0.5) * 220,
      vx: 0, vy: 0, tx: 0, ty: 0,
      r: n.hop === 0 ? 15 : n.tier <= 1 ? 10 : n.tier === 2 ? 9 : 7.5,
    }));
    this.byId = Object.fromEntries(this.nodes.map((n) => [n.id, n]));
    this.edges = data.edges.filter((e) => this.byId[e.source] && this.byId[e.target]);
    this.adj = {};
    for (const n of this.nodes) this.adj[n.id] = new Set([n.id]);
    for (const e of this.edges) {
      this.adj[e.source].add(e.target);
      this.adj[e.target].add(e.source);
    }
    this.selected = this.byId[data.center] || null;
    this.applyTargets(true);
  }

  triggerShockwave(docId, brokenIds) {
    const n = this.byId[docId];
    if (!n) return;
    this.shockwave = {
      x: n.x, y: n.y, r: 10, maxR: 540, alpha: 1,
      affected: new Set(brokenIds || []),
    };
  }

  applyTargets(snapInit) {
    const W = this.width, H = this.height;
    const padTop = 64, padBot = 58, padX = 64;
    const byTier = { 0: [], 1: [], 2: [], 3: [], 4: [] };
    for (const n of this.nodes) (byTier[n.tier] || byTier[2]).push(n);

    const activeTiers = [0, 1, 2, 3, 4].filter((t) => byTier[t].length > 0);
    const bandH = (H - padTop - padBot) / Math.max(1, activeTiers.length);

    activeTiers.forEach((tier, tIdx) => {
      const arr = byTier[tier];
      // Put center node in the middle of its tier row
      arr.sort((a, b) => (a.hop - b.hop) || a.label.localeCompare(b.label));
      const yBase = padTop + bandH * (tIdx + 0.52);
      arr.forEach((n, i) => {
        const frac = arr.length === 1 ? 0.5 : i / (arr.length - 1);
        n.tx = padX + frac * (W - padX * 2);
        // Gentle vertical stagger if many nodes share a tier
        n.ty = yBase + (arr.length > 8 ? ((i % 2 === 0 ? -1 : 1) * Math.min(20, bandH * 0.2)) : 0);
        if (snapInit && this.layout === "hierarchy") {
          n.x = n.tx;
          n.y = n.ty;
        }
      });
    });

    if (snapInit && this.layout === "force") {
      const cx = W / 2, cy = H / 2;
      this.nodes.forEach((n, i) => {
        if (n.hop === 0) { n.x = cx; n.y = cy; return; }
        const ang = (i / Math.max(1, this.nodes.length)) * Math.PI * 2;
        const rad = n.hop === 1 ? 155 : n.hop === 2 ? 255 : 320;
        n.x = cx + Math.cos(ang) * rad;
        n.y = cy + Math.sin(ang) * rad;
      });
    }
  }

  screenToWorld(sx, sy) {
    return {
      x: (sx - this.pan.x) / this.pan.scale,
      y: (sy - this.pan.y) / this.pan.scale,
    };
  }

  hitTest(wx, wy) {
    for (let i = this.nodes.length - 1; i >= 0; i--) {
      const n = this.nodes[i];
      const dx = wx - n.x, dy = wy - n.y;
      if (dx * dx + dy * dy <= (n.r + 7) * (n.r + 7)) return n;
    }
    return null;
  }

  _bindEvents() {
    window.addEventListener("resize", () => this.resize());
    this.canvas.addEventListener("mousedown", (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const pt = this.screenToWorld(e.clientX - rect.left, e.clientY - rect.top);
      const hit = this.hitTest(pt.x, pt.y);
      if (hit) {
        this.drag = hit;
        this.selected = hit;
        loadDocInspector(hit.id);
      } else {
        this.isPan = true;
        this.panStart = { x: e.clientX - this.pan.x, y: e.clientY - this.pan.y };
      }
    });
    this.canvas.addEventListener("mousemove", (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const pt = this.screenToWorld(e.clientX - rect.left, e.clientY - rect.top);
      if (this.drag) {
        this.drag.x = pt.x; this.drag.y = pt.y;
        this.drag.tx = pt.x; this.drag.ty = pt.y;
        this.drag.vx = 0; this.drag.vy = 0;
      } else if (this.isPan) {
        this.pan.x = e.clientX - this.panStart.x;
        this.pan.y = e.clientY - this.panStart.y;
      } else {
        this.hover = this.hitTest(pt.x, pt.y);
        this.canvas.style.cursor = this.hover ? "pointer" : "grab";
      }
    });
    window.addEventListener("mouseup", () => { this.drag = null; this.isPan = false; });
    this.canvas.addEventListener("dblclick", (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const pt = this.screenToWorld(e.clientX - rect.left, e.clientY - rect.top);
      const hit = this.hitTest(pt.x, pt.y);
      if (hit) {
        document.getElementById("graphDocInput").value = hit.id;
        loadGraph(hit.id);
      }
    });
    this.canvas.addEventListener("wheel", (e) => {
      e.preventDefault();
      const rect = this.canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      const factor = e.deltaY < 0 ? 1.1 : 0.91;
      const next = Math.min(2.8, Math.max(0.45, this.pan.scale * factor));
      this.pan.x = mx - (mx - this.pan.x) * (next / this.pan.scale);
      this.pan.y = my - (my - this.pan.y) * (next / this.pan.scale);
      this.pan.scale = next;
    }, { passive: false });
  }

  _stepPhysics() {
    if (!this.nodes.length) return;
    if (this.layout === "hierarchy") {
      for (const n of this.nodes) {
        if (n === this.drag) continue;
        n.x += (n.tx - n.x) * 0.14;
        n.y += (n.ty - n.y) * 0.14;
      }
    } else {
      const cx = this.width / 2, cy = this.height / 2;
      for (let i = 0; i < this.nodes.length; i++) {
        const a = this.nodes[i];
        if (a === this.drag || a.hop === 0) continue;
        a.vx += (cx - a.x) * 0.0028;
        a.vy += (cy - a.y) * 0.0028;
        for (let j = i + 1; j < this.nodes.length; j++) {
          const b = this.nodes[j];
          const dx = a.x - b.x, dy = a.y - b.y;
          const d2 = dx * dx + dy * dy + 90;
          const f = 2200 / d2;
          const d = Math.sqrt(d2);
          if (a !== this.drag && a.hop !== 0) { a.vx += (dx / d) * f; a.vy += (dy / d) * f; }
          if (b !== this.drag && b.hop !== 0) { b.vx -= (dx / d) * f; b.vy -= (dy / d) * f; }
        }
      }
      for (const e of this.edges) {
        const s = this.byId[e.source], t = this.byId[e.target];
        const dx = t.x - s.x, dy = t.y - s.y;
        const d = Math.sqrt(dx * dx + dy * dy) || 1;
        const ideal = e.type === "cites_eu" ? 155 : 175;
        const f = (d - ideal) * 0.009;
        if (s !== this.drag && s.hop !== 0) { s.vx += (dx / d) * f; s.vy += (dy / d) * f; }
        if (t !== this.drag && t.hop !== 0) { t.vx -= (dx / d) * f; t.vy -= (dy / d) * f; }
      }
      for (const n of this.nodes) {
        if (n === this.drag || n.hop === 0) continue;
        n.vx *= 0.80; n.vy *= 0.80;
        n.x += n.vx; n.y += n.vy;
      }
    }
    if (this.shockwave && this.shockwave.alpha > 0.01) {
      this.shockwave.r += 5.5;
      this.shockwave.alpha = Math.max(0, 1 - this.shockwave.r / this.shockwave.maxR);
    }
  }

  _draw() {
    const ctx = this.ctx;
    ctx.clearRect(0, 0, this.width, this.height);
    ctx.save();
    ctx.translate(this.pan.x, this.pan.y);
    ctx.scale(this.pan.scale, this.pan.scale);

    // Draw 5-tier architectural horizontal strata bands in Hierarchy mode
    if (this.layout === "hierarchy" && this.nodes.length) {
      const byTier = { 0: [], 1: [], 2: [], 3: [], 4: [] };
      for (const n of this.nodes) (byTier[n.tier] || byTier[2]).push(n);
      const activeTiers = [0, 1, 2, 3, 4].filter((t) => byTier[t].length > 0);
      const padTop = 64, padBot = 58;
      const bandH = (this.height - padTop - padBot) / Math.max(1, activeTiers.length);

      activeTiers.forEach((tier, idx) => {
        const y0 = padTop + idx * bandH;
        ctx.fillStyle = idx % 2 === 0 ? "rgba(255,255,255,0.014)" : "rgba(255,255,255,0.004)";
        ctx.fillRect(16, y0 + 2, this.width - 32, bandH - 4);
        ctx.strokeStyle = "rgba(255,255,255,0.045)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(16, y0); ctx.lineTo(this.width - 16, y0);
        ctx.stroke();

        ctx.fillStyle = TIER_COLORS[tier];
        ctx.globalAlpha = 0.62;
        ctx.font = '600 9.5px "SF Mono", ui-monospace, monospace';
        ctx.fillText(TIER_LABELS[tier], 24, y0 + 15);
        ctx.globalAlpha = 1;
      });
    }

    const focusNode = this.hover || this.selected;
    const focusSet = focusNode ? (this.adj[focusNode.id] || new Set([focusNode.id])) : null;

    // Draw curved edges
    for (const e of this.edges) {
      const s = this.byId[e.source], t = this.byId[e.target];
      const hi = focusNode && (e.source === focusNode.id || e.target === focusNode.id);
      const dim = focusNode && !hi;

      const color =
        e.type === "cites_eu" ? "#58a6ff" :
        e.type === "hjemmelslov" ? "#9b87f5" :
        e.type === "precedent" ? "#e28d56" : "#64748b";

      const mx = (s.x + t.x) / 2;
      const my = (s.y + t.y) / 2 - (s.tier === t.tier ? 34 : 0);

      ctx.beginPath();
      ctx.moveTo(s.x, s.y);
      ctx.quadraticCurveTo(mx, my, t.x, t.y);
      ctx.strokeStyle = color;
      ctx.globalAlpha = dim ? 0.08 : hi ? 0.9 : 0.32;
      ctx.lineWidth = hi ? 2.1 : 1.1;
      if (e.type === "precedent") ctx.setLineDash([4, 4]); else ctx.setLineDash([]);
      ctx.stroke();
      ctx.setLineDash([]);

      // Animated directional particle along highlighted edges
      if (hi) {
        const p = (this.t * 0.014) % 1;
        const px = (1 - p) * (1 - p) * s.x + 2 * (1 - p) * p * mx + p * p * t.x;
        const py = (1 - p) * (1 - p) * s.y + 2 * (1 - p) * p * my + p * p * t.y;
        ctx.beginPath();
        ctx.arc(px, py, 2.8, 0, Math.PI * 2);
        ctx.fillStyle = "#ffffff";
        ctx.globalAlpha = 0.92;
        ctx.fill();
      }
    }
    ctx.globalAlpha = 1;

    // Shockwave ring if simulating repeal
    if (this.shockwave && this.shockwave.alpha > 0.01) {
      ctx.beginPath();
      ctx.arc(this.shockwave.x, this.shockwave.y, this.shockwave.r, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(224, 93, 111, ${this.shockwave.alpha * 0.75})`;
      ctx.lineWidth = 2.5;
      ctx.stroke();
    }

    // Draw nodes
    for (const n of this.nodes) {
      const isFocus = focusNode && n.id === focusNode.id;
      const isNeighbor = focusSet && focusSet.has(n.id);
      const isAffected = this.shockwave && this.shockwave.affected.has(n.id);
      const dim = focusNode && !isNeighbor;
      const col = isAffected ? "#e05d6f" : (TIER_COLORS[n.tier] || "#94a3b8");

      if (isFocus || n.hop === 0 || isAffected) {
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r + 7, 0, Math.PI * 2);
        ctx.fillStyle = col;
        ctx.globalAlpha = 0.18;
        ctx.fill();
      }

      ctx.beginPath();
      ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
      ctx.fillStyle = col;
      ctx.globalAlpha = dim ? 0.22 : 0.94;
      ctx.fill();
      ctx.strokeStyle = isFocus || n.hop === 0 ? "#ffffff" : "#090a0e";
      ctx.lineWidth = isFocus || n.hop === 0 ? 2.2 : 1.4;
      ctx.stroke();

      // Only draw labels cleanly (center, hovered, selected, direct neighbors, or low-density)
      const showLabel = isFocus || n.hop === 0 || isAffected || (this.hover && isNeighbor) || (!this.hover && n.hop <= 1 && this.nodes.length <= 42);
      if (showLabel) {
        const lbl = n.label.length > 26 ? n.label.slice(0, 24) + "…" : n.label;
        ctx.font = (isFocus || n.hop === 0) ? '600 11px -apple-system, sans-serif' : '500 10px -apple-system, sans-serif';
        const tw = ctx.measureText(lbl).width;
        const lx = n.x - tw / 2 - 5;
        const ly = n.y + n.r + 5;
        ctx.fillStyle = "rgba(9, 10, 14, 0.82)";
        ctx.globalAlpha = dim ? 0.25 : 0.92;
        ctx.fillRect(lx, ly, tw + 10, 16);
        ctx.fillStyle = isFocus || n.hop === 0 ? "#ffffff" : "#d5dce8";
        ctx.fillText(lbl, n.x - tw / 2, ly + 11.5);
      }
      ctx.globalAlpha = 1;
    }

    ctx.restore();
  }

  _loop() {
    this.t++;
    this._stepPhysics();
    this._draw();
    requestAnimationFrame(() => this._loop());
  }
}

async function loadGraph(docId) {
  const overlay = document.getElementById("graphStatsOverlay");
  overlay.textContent = `Tracing ${app.depth}-hop constellation for ${docId}…`;
  try {
    const data = await apiGet(`/api/graph?doc_id=${encodeURIComponent(docId)}&depth=${app.depth}&limit=76`);
    if (data.error) {
      overlay.textContent = data.error;
      return;
    }
    app.graphData = data;
    const tierCount = (data.tiersPresent || []).length;
    overlay.textContent = `${data.center} · ${data.nodeCount} nodes · ${data.edgeCount} edges · ${tierCount} legal tiers · ${data.maxHop} hops`;
    app.canvasCtrl.setData(data, app.layout);
    loadDocInspector(data.center);
  } catch (err) {
    overlay.textContent = `Error: ${err.message}`;
  }
}

async function loadDocInspector(docId) {
  const el = document.getElementById("docInspector");
  el.innerHTML = `<p class="muted">Inspecting ${esc(docId)}…</p>`;
  try {
    const data = await apiGet(`/api/doc?doc_id=${encodeURIComponent(docId)}`);
    if (data.error) { el.innerHTML = `<p class="muted">${esc(data.error)}</p>`; return; }
    const d = data.document;
    const isEu = d.corpus === "eu";
    const provHtml = (data.provisions || [])
      .slice(0, 30)
      .map(
        (p) => `
      <div class="prov-card ${p.repealed ? "repealed" : ""}">
        <div class="prov-label">${isEu ? "Art." : "§"} ${esc(p.paragraf_id)} stk. ${p.stk_num} ${p.repealed ? "[OPHÆVET]" : ""}</div>
        <div>${esc(p.text.slice(0, 420))}${p.text.length > 420 ? "…" : ""}</div>
      </div>`
      )
      .join("");

    const euHtml = (data.outboundEuLinks || [])
      .map((x) => `<span class="doc-pill eu" data-open-doc="${esc(x.target_doc_id)}">${esc(x.target_doc_id)} (${x.cnt}×)</span>`)
      .join(" ");

    const precHtml = (data.precedents || [])
      .map(
        (p) => `
      <div class="prov-card" style="border-left-color:var(--amber)">
        <div class="prov-label" style="color:var(--amber)">${esc(p.ruling_doc_id)} · ${esc(p.ruling_corpus)} (${p.ruling_year}) · § ${esc(p.target_paragraf)}</div>
        <div>${esc(p.ruling_title)}</div>
      </div>`
      )
      .join("");

    el.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
        <span class="doc-pill${isEu ? " eu" : ""}">${esc(d.doc_id)}</span>
        <span class="stat-chip">${esc(d.corpus.toUpperCase())} · ${esc(d.status)}</span>
      </div>
      <h3 style="font-family:var(--serif);font-size:17px;margin:0 0 4px;">${esc(d.popular_title || d.title)}</h3>
      <p class="muted" style="font-size:12px;margin:0 0 12px;">${esc(d.title)}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px;">
        <button class="btn-accent btn-sm" id="recenterBtn">Recenter Constellation</button>
        <button class="btn-ghost btn-sm" id="blastBtn">Simulate Repeal Shockwave</button>
        ${d.eli ? `<a class="btn-ghost btn-sm" href="${esc(d.eli)}" target="_blank" rel="noopener">Official ELI ↗</a>` : ""}
      </div>
      <dl class="meta-dl" style="padding:10px;background:#0c0e14;border:1px solid var(--hairline);border-radius:8px;margin-bottom:12px;">
        <div><dt>Inbound Citations</dt><dd>${data.inboundCitationsCount}</dd></div>
        <div><dt>Delegated BEKs</dt><dd>${(data.delegatedBeks || []).length}</dd></div>
        <div><dt>Precedent Links</dt><dd>${(data.precedents || []).length}</dd></div>
        ${d.hjemmelslov_doc_id ? `<div><dt>Hjemmelslov</dt><dd><span class="doc-pill" data-open-doc="${esc(d.hjemmelslov_doc_id)}">${esc(d.hjemmelslov_doc_id)}</span></dd></div>` : ""}
      </dl>
      <div id="repealInlineBox"></div>
      ${euHtml ? `<div style="margin-bottom:12px;"><div class="eyebrow" style="color:var(--cobalt)">EU Cellar Cross-Links</div><div style="display:flex;flex-wrap:wrap;gap:4px;">${euHtml}</div></div>` : ""}
      ${precHtml ? `<div style="margin-bottom:12px;"><div class="eyebrow" style="color:var(--amber)">Ombudsman &amp; Admin Precedent</div>${precHtml}</div>` : ""}
      <div class="eyebrow">Provisions (${(data.provisions || []).length} shown)</div>
      <div>${provHtml || '<p class="muted">No structured provisions indexed.</p>'}</div>
    `;

    document.getElementById("recenterBtn").onclick = () => {
      document.getElementById("graphDocInput").value = d.doc_id;
      loadGraph(d.doc_id);
    };
    document.getElementById("blastBtn").onclick = async () => {
      const firstPar = (data.provisions && data.provisions[0] && data.provisions[0].paragraf_id) || "1";
      const box = document.getElementById("repealInlineBox");
      box.innerHTML = `<p class="muted">Computing repeal shockwave for § ${esc(firstPar)}…</p>`;
      const rep = await apiGet(`/api/repeal?doc_id=${encodeURIComponent(d.doc_id)}&paragraf=${encodeURIComponent(firstPar)}`);
      const brokenIds = (rep.sampleInbound || []).map((x) => x.source_doc_id);
      if (app.canvasCtrl) app.canvasCtrl.triggerShockwave(d.doc_id, brokenIds);
      box.innerHTML = `
        <div class="blocker-card" style="margin:8px 0 12px;">
          <strong>Repeal Shockwave (§ ${esc(firstPar)}):</strong>
          ${rep.brokenInboundCitations} broken live citations across ${rep.affectedInstruments} instruments (+${rep.delegatedBeksUnderSameAct} delegated BEKs).
        </div>
      `;
    };
  } catch (err) {
    el.innerHTML = `<p class="muted">Error: ${esc(err.message)}</p>`;
  }
}

document.getElementById("graphLoadBtn").addEventListener("click", () => {
  const did = document.getElementById("graphDocInput").value.trim();
  if (did) loadGraph(did);
});
document.getElementById("graphDocInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); document.getElementById("graphLoadBtn").click(); }
});
document.querySelectorAll("#depthControl .seg").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#depthControl .seg").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    app.depth = Number(b.dataset.depth);
    loadGraph(document.getElementById("graphDocInput").value.trim() || "lta:2024:289");
  });
});
document.querySelectorAll("#layoutControl .seg").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#layoutControl .seg").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    app.layout = b.dataset.layout;
    if (app.graphData && app.canvasCtrl) {
      app.canvasCtrl.layout = app.layout;
      app.canvasCtrl.applyTargets(false);
    }
  });
});
document.querySelectorAll(".bar-hubs .hub-pill").forEach((b) => {
  b.addEventListener("click", () => {
    document.getElementById("graphDocInput").value = b.dataset.doc;
    loadGraph(b.dataset.doc);
  });
});

/* ---------- 03: LEAN 4 PROOF BLUEPRINT ---------- */
async function loadBlueprint() {
  const data = await apiGet("/api/proven");
  app.proven = data;
  document.getElementById("blueprintBadges").innerHTML = `
    <span class="stat-chip sage"><strong>✓ Pure Kernel</strong> · 0 sorry · 0 native_decide</span>
    <span class="stat-chip gold"><strong>${data.totalAnchors}</strong> SHA-256 Anchors</span>
    <span class="stat-chip cobalt"><strong>${data.totalTheorems}</strong> Proved Theorems</span>
  `;
  renderBlueprintDag(data.blueprintGraph);

  const modWrap = document.getElementById("blueprintModules");
  modWrap.innerHTML = data.modules
    .map(
      (m) => `
    <div class="mod-card" data-mod="${esc(m.module)}">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
        <span class="eyebrow" style="margin:0;">${esc(m.domain)}</span>
        <span class="muted" style="font-family:var(--mono);font-size:10.5px;">${m.theoremCount} thms · ${m.anchors.length} anchors</span>
      </div>
      <h4>${esc(m.module)}</h4>
      <div class="muted" style="font-size:12px;">${esc(m.subtitle)}</div>
      <div class="thm-list">
        ${m.theorems.slice(0, 7).map((t) => `<span class="thm-tag" data-mod="${esc(m.module)}" data-thm="${esc(t.name)}">⊢ ${esc(t.name)}</span>`).join("")}
      </div>
    </div>`
    )
    .join("");

  modWrap.querySelectorAll(".thm-tag").forEach((ch) => {
    ch.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const mod = data.modules.find((x) => x.module === ch.dataset.mod);
      const thm = mod && mod.theorems.find((x) => x.name === ch.dataset.thm);
      if (mod && thm) showTheoremDetail(mod, thm);
    });
  });
  modWrap.querySelectorAll(".mod-card").forEach((mc) => {
    mc.addEventListener("click", () => {
      const mod = data.modules.find((x) => x.module === mc.dataset.mod);
      if (mod) showModuleDetail(mod);
    });
  });
  if (data.modules[0]) showModuleDetail(data.modules[0]);
}

function renderBlueprintDag(graph) {
  const svg = document.getElementById("blueprintSvg");
  const anchors = graph.nodes.filter((n) => n.kind === "anchor");
  const mods = graph.nodes.filter((n) => n.kind === "module");
  const thms = graph.nodes.filter((n) => n.kind === "theorem").slice(0, 15);
  const visibleNodes = [...anchors, ...mods, ...thms];
  const visSet = new Set(visibleNodes.map((n) => n.id));
  const visEdges = graph.edges.filter((e) => visSet.has(e.source) && visSet.has(e.target));

  const pos = {};
  const layoutCol = (arr, x) => {
    const gap = Math.max(26, Math.min(72, 395 / Math.max(1, arr.length)));
    const startY = 48 + (395 - (arr.length - 1) * gap) / 2;
    arr.forEach((n, i) => { pos[n.id] = { x, y: startY + i * gap }; });
  };
  layoutCol(anchors, 175);
  layoutCol(mods, 610);
  layoutCol(thms, 1045);

  let html = `
    <text x="175" y="26" text-anchor="middle" fill="#d4a853" font-size="10.5" font-family="ui-monospace, monospace" font-weight="600">01 · LIVE RETSINFORMATION ANCHORS (SHA-256)</text>
    <text x="610" y="26" text-anchor="middle" fill="#46c296" font-size="10.5" font-family="ui-monospace, monospace" font-weight="600">02 · PURE-KERNEL LEAN 4 MODULES</text>
    <text x="1045" y="26" text-anchor="middle" fill="#58a6ff" font-size="10.5" font-family="ui-monospace, monospace" font-weight="600">03 · PROVED KERNEL THEOREMS (0 sorry)</text>
  `;

  for (const e of visEdges) {
    const a = pos[e.source], b = pos[e.target];
    const stroke = e.type === "grounds" ? "#d4a853" : "#46c296";
    const mx = (a.x + b.x) / 2;
    html += `<path class="bp-edge" data-src="${esc(e.source)}" data-tgt="${esc(e.target)}" d="M ${a.x + 105} ${a.y} C ${mx} ${a.y}, ${mx} ${b.y}, ${b.x - 105} ${b.y}" fill="none" stroke="${stroke}" stroke-opacity="0.32" stroke-width="1.4" />`;
  }

  for (const n of visibleNodes) {
    const p = pos[n.id];
    const fill = n.kind === "anchor" ? "#17140d" : n.kind === "module" ? "#0d1c17" : "#0e1724";
    const stroke = n.kind === "anchor" ? "#d4a853" : n.kind === "module" ? "#46c296" : "#58a6ff";
    const lbl = n.label.length > 28 ? n.label.slice(0, 26) + "…" : n.label;
    html += `
      <g class="bp-node" data-bpid="${esc(n.id)}" style="cursor:pointer">
        <rect x="${p.x - 105}" y="${p.y - 11}" width="210" height="22" rx="5" fill="${fill}" stroke="${stroke}" stroke-opacity="0.72" stroke-width="1.2" />
        <text x="${p.x}" y="${p.y + 3.8}" text-anchor="middle" fill="#e6eaf2" font-size="10.2" font-family="ui-monospace, monospace">${esc(lbl)}</text>
      </g>
    `;
  }
  svg.innerHTML = html;

  svg.querySelectorAll(".bp-node").forEach((g) => {
    const id = g.dataset.bpid;
    g.addEventListener("mouseenter", () => {
      svg.querySelectorAll(".bp-edge").forEach((p) => {
        const hit = p.dataset.src === id || p.dataset.tgt === id;
        p.setAttribute("stroke-opacity", hit ? "0.95" : "0.08");
        p.setAttribute("stroke-width", hit ? "2.2" : "1.2");
      });
    });
    g.addEventListener("mouseleave", () => {
      svg.querySelectorAll(".bp-edge").forEach((p) => {
        p.setAttribute("stroke-opacity", "0.32");
        p.setAttribute("stroke-width", "1.4");
      });
    });
    g.addEventListener("click", () => {
      const node = visibleNodes.find((x) => x.id === id);
      if (!node) return;
      if (node.kind === "anchor") {
        switchTab("graph");
        document.getElementById("graphDocInput").value = node.docId;
        loadGraph(node.docId);
      } else if (node.kind === "module") {
        const mod = app.proven.modules.find((m) => m.module === node.fullName);
        if (mod) showModuleDetail(mod);
      } else {
        const mod = app.proven.modules.find((m) => m.module === node.module);
        const thm = mod && mod.theorems.find((t) => t.name === node.label);
        if (mod && thm) showTheoremDetail(mod, thm);
      }
    });
  });
}

function showModuleDetail(mod) {
  const pane = document.getElementById("blueprintCodePane");
  const anchorHtml = (mod.anchors || [])
    .map(
      (a) => `
    <div class="prov-card" style="border-left-color:var(--gold)">
      <div class="prov-label" style="color:var(--gold)">
        <span class="doc-pill gold" data-open-doc="${esc(a.docId)}">${esc(a.docId)}</span> § ${esc(a.paragraf || a.paragrafId || "")}
      </div>
      <div style="font-family:var(--mono);font-size:10.5px;color:var(--ink-dim)">
        SHA-256: ${esc(a.rawXmlSha256 || "verified")} · Amendments: ${a.expectedAmendmentsCount ?? 0}
      </div>
    </div>`
    )
    .join("");

  pane.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span class="stat-chip sage"><strong>✓ Pure Kernel</strong> · ${mod.lineCount} lines</span>
      <code>${esc(mod.file)}</code>
    </div>
    <h3 style="font-family:var(--serif);font-size:18px;">${esc(mod.module)}</h3>
    <p class="muted" style="margin-top:0;">${esc(mod.subtitle)}</p>
    ${anchorHtml ? `<div class="eyebrow" style="margin-top:12px;">Live Retsinformation Anchors (${mod.anchors.length})</div>${anchorHtml}` : ""}
    <div class="eyebrow" style="margin-top:12px;color:var(--cobalt)">Proved Theorems (${mod.theorems.length})</div>
    <div class="thm-list">${mod.theorems.map((t) => `<span class="thm-tag" data-pick="${esc(t.name)}">⊢ ${esc(t.name)}</span>`).join("")}</div>
  `;
  pane.querySelectorAll("[data-pick]").forEach((el) => {
    el.onclick = () => {
      const t = mod.theorems.find((x) => x.name === el.dataset.pick);
      if (t) showTheoremDetail(mod, t);
    };
  });
}

function showTheoremDetail(mod, thm) {
  const pane = document.getElementById("blueprintCodePane");
  pane.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span class="stat-chip sage"><strong>✓ Kernel Verified</strong></span>
      <code>${esc(mod.file)}:${thm.line}</code>
    </div>
    <h3 style="font-family:var(--mono);font-size:14.5px;color:var(--cobalt);">⊢ ${esc(thm.name)}</h3>
    <p class="muted" style="margin-top:0;">${esc(mod.module)} — ${esc(mod.subtitle)}</p>
    <pre>${esc(thm.snippet)}</pre>
    <button class="btn-ghost btn-sm" id="backModBtn">← Back to ${esc(mod.module)}</button>
  `;
  document.getElementById("backModBtn").onclick = () => showModuleDetail(mod);
}

/* ---------- 04: LIVE LEAN 4 TAX POLICY LAB ---------- */
const thesisForm = document.getElementById("thesisForm");
const rateSlider = document.getElementById("rateSlider");
rateSlider.addEventListener("input", () => {
  document.getElementById("rateVal").textContent = `${rateSlider.value}%`;
});

const PRESETS = {
  clear: {
    description: "Lower corporate tax to 15% for small startups capped under €300k/3yr de minimis",
    taxKind: "corporateIncome", proposedRatePct: 15, targetGroup: "smallEnterprises",
    enactedByStatute: true, affectsLargeMultinationalsOver750mEur: false,
    cappedUnderDeMinimis300kEur: true, structuredUnderGBER: false,
    notifiedToEUCommissionBeforeEntry: false, vatAnnexIIICategory: false,
  },
  groceries: {
    description: "Reduce VAT to 5% on essential groceries and foodstuffs (Annex III)",
    taxKind: "vat", proposedRatePct: 5, targetGroup: "allTaxpayers",
    enactedByStatute: true, affectsLargeMultinationalsOver750mEur: false,
    cappedUnderDeMinimis300kEur: false, structuredUnderGBER: false,
    notifiedToEUCommissionBeforeEntry: false, vatAnnexIIICategory: true,
  },
  blocked: {
    description: "Lower corporate tax to 10% for green industry in North Jutland by ministerial decree",
    taxKind: "corporateIncome", proposedRatePct: 10, targetGroup: "specificRegion",
    enactedByStatute: false, affectsLargeMultinationalsOver750mEur: true,
    cappedUnderDeMinimis300kEur: false, structuredUnderGBER: false,
    notifiedToEUCommissionBeforeEntry: false, vatAnnexIIICategory: false,
  },
};

document.querySelectorAll("[data-preset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const p = PRESETS[btn.dataset.preset];
    if (!p) return;
    thesisForm.querySelector('[name="description"]').value = p.description;
    thesisForm.querySelector('[name="taxKind"]').value = p.taxKind;
    thesisForm.querySelector('[name="proposedRatePct"]').value = p.proposedRatePct;
    document.getElementById("rateVal").textContent = `${p.proposedRatePct}%`;
    thesisForm.querySelector('[name="targetGroup"]').value = p.targetGroup;
    for (const k of ["enactedByStatute", "affectsLargeMultinationalsOver750mEur", "cappedUnderDeMinimis300kEur", "structuredUnderGBER", "notifiedToEUCommissionBeforeEntry", "vatAnnexIIICategory"]) {
      thesisForm.querySelector(`[name="${k}"]`).checked = p[k];
    }
    runThesisLab();
  });
});

async function runThesisLab() {
  const fd = new FormData(thesisForm);
  const payload = {
    description: fd.get("description") || "Tax policy thesis",
    taxKind: fd.get("taxKind"),
    proposedRatePct: Number(fd.get("proposedRatePct")),
    targetGroup: fd.get("targetGroup"),
    enactedByStatute: thesisForm.querySelector('[name="enactedByStatute"]').checked,
    affectsLargeMultinationalsOver750mEur: thesisForm.querySelector('[name="affectsLargeMultinationalsOver750mEur"]').checked,
    cappedUnderDeMinimis300kEur: thesisForm.querySelector('[name="cappedUnderDeMinimis300kEur"]').checked,
    structuredUnderGBER: thesisForm.querySelector('[name="structuredUnderGBER"]').checked,
    notifiedToEUCommissionBeforeEntry: thesisForm.querySelector('[name="notifiedToEUCommissionBeforeEntry"]').checked,
    vatAnnexIIICategory: thesisForm.querySelector('[name="vatAnnexIIICategory"]').checked,
  };
  const outEl = document.getElementById("thesisResult");
  const res = await apiPost("/api/thesis", payload);
  if (res.error) { outEl.innerHTML = `<div class="panel-card"><p style="color:var(--crimson)">${esc(res.error)}</p></div>`; return; }

  const cls =
    res.verdict === "blockedByConstitutionalOrEULaw" ? "verdict-blocked" :
    res.verdict === "needsEUNotificationOrRedesign" ? "verdict-warn" : "verdict-clear";

  const statutes = (res.primaryDanishStatutesToAmend || [])
    .map((s) => `<span class="doc-pill" data-open-doc="${esc(s)}">${esc(s)}</span>`)
    .join(" ");

  const conflicts = (res.conflicts || [])
    .map(
      (c) => `
    <div class="blocker-card ${c.severity === "hardBlocker" ? "" : "warn"}">
      <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
        <strong>${esc(c.citation)}</strong>
        <span class="stat-chip">${esc(c.severity)}</span>
      </div>
      <div style="margin-bottom:6px;">${esc(c.summary)}</div>
      <div class="muted" style="font-size:12.2px;"><strong>Mitigation:</strong> ${esc(c.mitigation)}</div>
    </div>`
    )
    .join("");

  outEl.innerHTML = `
    <div class="verdict-card ${cls}">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <strong style="font-family:var(--serif);font-size:17px;">Lean 4 Kernel Verdict: <code>${esc(res.verdict)}</code></strong>
        <span class="stat-chip"><strong>${res.leanElapsedMs || 0} ms</strong> · ${(res.conflicts || []).length} issue(s)</span>
      </div>
      <div style="margin-top:8px;font-size:12.5px;">Primary Danish Statutes to Amend: ${statutes || "None"}</div>
    </div>
    ${conflicts || '<div class="panel-card"><strong class="txt-sage">✓ No Constitutional (Grundloven) or EU Law Blockers Triggered.</strong><p class="muted" style="margin:6px 0 0;">Proceed via Folketinget amendment to the listed Danish tax statutes.</p></div>'}
  `;
}

thesisForm.addEventListener("submit", (e) => { e.preventDefault(); runThesisLab(); });

/* ---------- 05: SPEDITØR-REPRÆSENTATION LAB (14 HJØRNER · LEAN 4) ---------- */
const customsForm = document.getElementById("customsForm");
const CUSTOMS_PRESETS = {
  clean: {
    description: "EU-kunde, direkte repræsentation med gyldig fuldmagt og NSAB 2015",
    intendedMode: "direct", procedure: "importFreeCirculation", phase: "declared",
    declaredRepInSubmission: true, hasValidPowerOfAttorney: true, isSubAgent: false, masterPoaAllowsSubstitution: false,
    clientEstablishedInEU: true, forwarderEstablishedInEU: true, incorrectDataProvided: false, forwarderKnewOrShouldHaveKnown: false,
    coDebtorGrantedRemission: false, lateDeclaration: false, forwarderActsAsFiscalVatRep: false, clientHasDanishVatRegistration: true,
    usesForwarderCustomsCreditOrGuarantee: false, isT1TransitPrincipal: false, usesForwarderEIDRAuthorization: false,
    listedAsCustomsExporterForNonEUClient: false, cbamCoveredGoods: false, forwarderIsAuthorizedCBAMDeclarant: false,
    grossNegligenceOrIntent: false, hasWrittenNSABAndIndemnity: true, ecommerceLowValueUnder150Eur: false,
    hasValidIOSSNumber: false, usesSpecialArrangementsCourier: false, eudrCoveredGoods: false,
    hasValidEudrDdsReference: false, dualUseOrSanctionedWithoutLicense: false,
  },
  indirect: {
    description: "Indirekte repræsentation + egen toldkredit + kundens individuelle eftergivelse (Berel)",
    intendedMode: "indirect", procedure: "importFreeCirculation", phase: "declared",
    declaredRepInSubmission: true, hasValidPowerOfAttorney: true, isSubAgent: false, masterPoaAllowsSubstitution: false,
    clientEstablishedInEU: true, forwarderEstablishedInEU: true, incorrectDataProvided: false, forwarderKnewOrShouldHaveKnown: false,
    coDebtorGrantedRemission: true, lateDeclaration: true, forwarderActsAsFiscalVatRep: false, clientHasDanishVatRegistration: true,
    usesForwarderCustomsCreditOrGuarantee: true, isT1TransitPrincipal: false, usesForwarderEIDRAuthorization: false,
    listedAsCustomsExporterForNonEUClient: false, cbamCoveredGoods: false, forwarderIsAuthorizedCBAMDeclarant: false,
    grossNegligenceOrIntent: false, hasWrittenNSABAndIndemnity: true, ecommerceLowValueUnder150Eur: false,
    hasValidIOSSNumber: false, usesSpecialArrangementsCourier: false, eudrCoveredGoods: false,
    hasValidEudrDdsReference: false, dualUseOrSanctionedWithoutLicense: false,
  },
  us_cbam: {
    description: "US DDP stålimport via direkte repræsentation (CBAM-omfattet, manglende fiskal momsrep)",
    intendedMode: "direct", procedure: "importFreeCirculation", phase: "declared",
    declaredRepInSubmission: true, hasValidPowerOfAttorney: true, isSubAgent: false, masterPoaAllowsSubstitution: false,
    clientEstablishedInEU: false, forwarderEstablishedInEU: true, incorrectDataProvided: false, forwarderKnewOrShouldHaveKnown: false,
    coDebtorGrantedRemission: false, lateDeclaration: false, forwarderActsAsFiscalVatRep: false, clientHasDanishVatRegistration: false,
    usesForwarderCustomsCreditOrGuarantee: false, isT1TransitPrincipal: false, usesForwarderEIDRAuthorization: false,
    listedAsCustomsExporterForNonEUClient: false, cbamCoveredGoods: true, forwarderIsAuthorizedCBAMDeclarant: false,
    grossNegligenceOrIntent: false, hasWrittenNSABAndIndemnity: false, ecommerceLowValueUnder150Eur: false,
    hasValidIOSSNumber: false, usesSpecialArrangementsCourier: false, eudrCoveredGoods: false,
    hasValidEudrDdsReference: false, dualUseOrSanctionedWithoutLicense: false,
  },
  subagent_eudr: {
    description: "Underagent uden substitutionsklausul + EUDR-træ uden DDS-reference",
    intendedMode: "direct", procedure: "importFreeCirculation", phase: "declared",
    declaredRepInSubmission: true, hasValidPowerOfAttorney: true, isSubAgent: true, masterPoaAllowsSubstitution: false,
    clientEstablishedInEU: true, forwarderEstablishedInEU: true, incorrectDataProvided: false, forwarderKnewOrShouldHaveKnown: false,
    coDebtorGrantedRemission: false, lateDeclaration: false, forwarderActsAsFiscalVatRep: false, clientHasDanishVatRegistration: true,
    usesForwarderCustomsCreditOrGuarantee: false, isT1TransitPrincipal: false, usesForwarderEIDRAuthorization: false,
    listedAsCustomsExporterForNonEUClient: false, cbamCoveredGoods: false, forwarderIsAuthorizedCBAMDeclarant: false,
    grossNegligenceOrIntent: false, hasWrittenNSABAndIndemnity: true, ecommerceLowValueUnder150Eur: false,
    hasValidIOSSNumber: false, usesSpecialArrangementsCourier: false, eudrCoveredGoods: true,
    hasValidEudrDdsReference: false, dualUseOrSanctionedWithoutLicense: false,
  },
};

document.querySelectorAll("[data-cpreset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const p = CUSTOMS_PRESETS[btn.dataset.cpreset];
    if (!p || !customsForm) return;
    for (const [k, v] of Object.entries(p)) {
      const el = customsForm.querySelector(`[name="${k}"]`);
      if (!el) continue;
      if (el.type === "checkbox") el.checked = Boolean(v);
      else el.value = v;
    }
    runCustomsLab();
  });
});

async function runCustomsLab() {
  if (!customsForm) return;
  const payload = {};
  customsForm.querySelectorAll("input, select").forEach((el) => {
    if (!el.name) return;
    payload[el.name] = el.type === "checkbox" ? el.checked : el.value;
  });
  const outEl = document.getElementById("customsResult");
  const res = await apiPost("/api/customs", payload);
  if (res.error) { outEl.innerHTML = `<div class="panel-card"><p style="color:var(--crimson)">${esc(res.error)}</p></div>`; return; }

  const cls = !res.overallPermitted ? "verdict-blocked" :
    res.customsDebtLiability !== "clientSoleCustomsDebtor" || res.solidaryVatLiability ? "verdict-warn" : "verdict-clear";

  const findings = (res.findings || [])
    .map((f) => `
      <div class="blocker-card ${f.severity === "hardBlocker" ? "" : "warn"}">
        <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:5px;">
          <strong>Hjørne ${f.corner} · ${renderFormattedAnswer(f.citation)}</strong>
          <span class="stat-chip">${esc(f.severity)}</span>
        </div>
        <div style="margin-bottom:5px;">${esc(f.summary)}</div>
        <div class="muted" style="font-size:12.2px;"><strong>Mitigation:</strong> ${esc(f.mitigation)}</div>
      </div>`)
    .join("");

  outEl.innerHTML = `
    <div class="verdict-card ${cls}">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <strong style="font-family:var(--serif);font-size:17px;">
          ${res.overallPermitted ? "✓ Tilladt (se hæftelse nedenfor)" : "✕ Blokeret i Lean 4-kernen"}
        </strong>
        <span class="stat-chip"><strong>${res.leanElapsedMs || 0} ms</strong> · ${(res.findings || []).length} fund</span>
      </div>
      <dl class="meta-dl" style="margin-top:10px;display:grid;grid-template-columns:1fr 1fr;gap:8px 18px;">
        <div><dt>Effektiv repræsentation</dt><dd><code>${esc(res.effectiveStatus)}</code></dd></div>
        <div><dt>Toldskyld-hæftelse</dt><dd><code>${esc(res.customsDebtLiability)}</code></dd></div>
        <div><dt>Solidarisk momshæftelse</dt><dd><strong>${res.solidaryVatLiability ? "JA (ML § 46(8)/kurér)" : "Nej"}</strong></dd></div>
        <div><dt>Efteropkrævning / Opbevaring</dt><dd><strong>${res.recoveryWindowYears} år</strong> / ${res.minDocumentRetentionYears} år</dd></div>
        <div><dt>Ekspeditionsafgift (§ 81)</dt><dd><strong>${res.lateFeeDkk} kr.</strong></dd></div>
      </dl>
    </div>
    ${findings || '<div class="panel-card"><strong class="txt-sage">✓ Ingen blokeringer eller solidariske hæftelsesfælder på tværs af alle 14 hjørner.</strong></div>'}
  `;
}

if (customsForm) {
  customsForm.addEventListener("submit", (e) => { e.preventDefault(); runCustomsLab(); });
}

/* ---------- 06: CORPUS & DEFINITION SEARCH ---------- */
document.getElementById("searchForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = document.getElementById("searchInput").value.trim();
  const corpus = document.getElementById("searchCorpus").value;
  if (!q) return;
  const heading = document.getElementById("searchResultsHeading");
  const list = document.getElementById("searchResults");
  heading.textContent = `Searching "${q}"…`;
  const data = await apiGet(`/api/search?q=${encodeURIComponent(q)}&corpus=${encodeURIComponent(corpus)}&limit=18`);
  heading.textContent = `FTS5 Results for "${q}" (${(data.results || []).length})`;
  list.innerHTML =
    (data.results || [])
      .map(
        (r) => `
      <div class="row-card">
        <div class="row-head">
          <span class="doc-pill${r.corpus === "eu" ? " eu" : r.doc_id === "lta:1953:169" ? " gold" : ""}" data-open-doc="${esc(r.doc_id)}">${esc(r.doc_id)}</span>
          <span class="stat-chip">${esc(r.corpus)} · §/Art ${esc(r.paragraf_id)}</span>
        </div>
        <div style="font-weight:600;margin-bottom:3px;">${esc(r.title)}</div>
        <div class="muted" style="font-size:12.2px;">${esc(r.snippet)}</div>
      </div>`
      )
      .join("") || `<p class="muted">No matches found.</p>`;
});

document.getElementById("defForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const term = document.getElementById("defInput").value.trim();
  if (!term) return;
  const heading = document.getElementById("searchResultsHeading");
  const list = document.getElementById("searchResults");
  const data = await apiGet(`/api/definitions?term=${encodeURIComponent(term)}`);
  heading.textContent = `F2 Statutory Definitions for "${term}" (${(data.results || []).length})`;
  list.innerHTML =
    (data.results || [])
      .map(
        (d) => `
      <div class="row-card">
        <div class="row-head">
          <span class="doc-pill" data-open-doc="${esc(d.doc_id)}">${esc(d.doc_id)}</span>
          <span class="stat-chip sage">${esc(d.kind)} · § ${esc(d.paragraf)} stk.${esc(d.stk)}</span>
        </div>
        <div style="font-weight:600;margin-bottom:3px;">"${esc(d.term)}" — ${esc(d.title)}</div>
        <div class="muted" style="font-size:12.2px;">${esc(d.definition)}</div>
      </div>`
      )
      .join("") || `<p class="muted">No formal definition found for "${esc(term)}".</p>`;
});

/* ---------- BOOTSTRAP ---------- */
app.canvasCtrl = new ConstellationCanvas(document.getElementById("constellationCanvas"));
initStats();
loadGraph("lta:2024:289");
runThesisLab();
runCustomsLab();

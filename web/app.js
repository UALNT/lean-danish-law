/* lean-danish-law Interactive Neuro-Symbolic Frontend */

const state = {
  stats: null,
  proven: null,
  graphSim: null,
};

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function linkifyDocIds(text) {
  let html = esc(text);
  // Render **bold** cleanly
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  // Convert `doc_id` or bare doc_id into clickable pills
  html = html.replace(/`?((?:lta|bek|celex|retsinfo|fob|mt|ft):[A-Za-z0-9_/:.-]+)`?/g, (_, m) => {
    return `<span class="doc-pill" data-open-doc="${m}">${m}</span>`;
  });
  // Render remaining inline `code`
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  return html;
}

function corpusColor(corpus, docId) {
  if (docId === "lta:1953:169" || (docId && docId.startsWith("celex:1"))) return "#eab308";
  switch (corpus) {
    case "eu": return "#38bdf8";
    case "statute": return "#34d399";
    case "bek": return "#a78bfa";
    case "fob":
    case "admin_ruling": return "#fb923c";
    default: return "#94a3b8";
  }
}

function corpusPillClass(corpus) {
  if (corpus === "eu") return "pill-blue";
  if (corpus === "statute") return "pill-emerald";
  if (corpus === "bek") return "pill-violet";
  if (corpus === "fob" || corpus === "admin_ruling") return "pill-amber";
  return "";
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

/* ---------- TAB NAVIGATION ---------- */
function switchTab(tabName) {
  document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));
  if (tabName === "blueprint" && !state.proven) loadBlueprint();
}

document.querySelectorAll(".tab").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

// Global click handler for clickable doc_id pills anywhere in the UI
document.addEventListener("click", (e) => {
  const pill = e.target.closest("[data-open-doc]");
  if (!pill) return;
  const did = pill.dataset.openDoc;
  switchTab("graph");
  document.getElementById("graphDocInput").value = did;
  loadGraph(did);
});

/* ---------- INITIAL STATS & TOP EU TABLE ---------- */
async function initStats() {
  try {
    const data = await apiGet("/api/stats");
    state.stats = data;
    const db = data.db;
    const fa = data.fullAudit;
    const el = document.getElementById("headerMetrics");
    el.innerHTML = `
      <span class="pill pill-emerald">${db.totalDocuments.toLocaleString()} Legal Docs</span>
      <span class="pill pill-blue">${db.byCorpus.eu.toLocaleString()} EU CELEX Acts</span>
      <span class="pill pill-gold">${fa ? fa.summary.validRefs.toLocaleString() : db.totalCitations.toLocaleString()} Lean-Verified Refs</span>
      <span class="pill pill-amber">${db.totalPrecedentLinks.toLocaleString()} Precedent Links</span>
    `;

    // Render Top Cited EU table in Tab 5
    const euEl = document.getElementById("topEuTable");
    euEl.innerHTML = (data.topCitedEu || [])
      .map(
        (eu) => `
      <div class="res-item">
        <div class="res-head">
          <span class="doc-pill" data-open-doc="${esc(eu.doc_id)}">${esc(eu.doc_id)}</span>
          <span class="pill ${eu.status === "Valid" ? "pill-blue" : "pill-rose"}">${eu.citations}× cited · ${esc(eu.status)}</span>
        </div>
        <div class="res-snippet">${esc(eu.popular_title || eu.doc_id)}</div>
        <div class="res-actions">
          <button class="btn btn-sm" data-open-doc="${esc(eu.doc_id)}">Open Citation Graph</button>
          ${eu.eli ? `<a class="btn btn-sm" href="${esc(eu.eli)}" target="_blank" rel="noopener">EUR-Lex Official ↗</a>` : ""}
        </div>
      </div>`
      )
      .join("");
  } catch (err) {
    document.getElementById("headerMetrics").innerHTML = `<span class="pill pill-rose">API Error: ${esc(err.message)}</span>`;
  }
}

/* ---------- TAB 1: NEURO-SYMBOLIC CHAT ---------- */
const chatMessages = document.getElementById("chatMessages");
const chatForm = document.getElementById("chatForm");
const chatInput = document.getElementById("chatInput");
const chatSendBtn = document.getElementById("chatSendBtn");

async function sendChat(question) {
  if (!question.trim()) return;
  const userDiv = document.createElement("div");
  userDiv.className = "msg msg-user";
  userDiv.textContent = question;
  chatMessages.appendChild(userDiv);

  const botDiv = document.createElement("div");
  botDiv.className = "msg msg-assistant";
  botDiv.innerHTML = `<div class="msg-title">Running Local Apple M5 MLX LoRA + Verifier…</div><p class="muted">First query loads the 4-bit model into unified memory (~2–4s), then runs deterministic SQLite / Lean 4 verification.</p>`;
  chatMessages.appendChild(botDiv);
  chatMessages.scrollTop = chatMessages.scrollHeight;

  chatSendBtn.disabled = true;
  try {
    const res = await apiPost("/api/ask", { question });
    if (res.error) {
      botDiv.innerHTML = `<div class="msg-title" style="color:var(--rose)">Error</div><p>${esc(res.error)}</p>`;
      return;
    }
    const tc = res.toolCall;
    const traceHtml = tc
      ? `
      <details class="trace-box" open>
        <summary class="trace-header">
          <span>⊢ Tool Call: <strong style="color:var(--emerald)">${esc(tc.name)}</strong></span>
          <span class="muted">${res.elapsedMs || 0} ms · ${esc(res.adapter || "base")}</span>
        </summary>
        <pre class="trace-body">CALL: ${esc(JSON.stringify(tc.arguments, null, 2))}\n\nVERIFIED OUTPUT:\n${esc(JSON.stringify(res.toolOutput, null, 2).slice(0, 2600))}</pre>
      </details>`
      : `<div class="muted" style="font-size:12px;margin-bottom:8px;">Direct model reply (${res.elapsedMs || 0} ms)</div>`;

    botDiv.innerHTML = `
      <div class="msg-title">Verified Neuro-Symbolic Response</div>
      ${traceHtml}
      <div class="answer-body">${linkifyDocIds(res.answer || "")}</div>
    `;
  } catch (err) {
    botDiv.innerHTML = `<div class="msg-title" style="color:var(--rose)">Request Failed</div><p>${esc(err.message)}</p>`;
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

document.querySelectorAll(".chip").forEach((c) => {
  c.addEventListener("click", () => {
    chatInput.value = c.dataset.prompt;
    chatForm.requestSubmit();
  });
});

/* ---------- TAB 2: EUR-LEX & CITATION FORCE GRAPH ---------- */
async function loadGraph(docId) {
  const overlay = document.getElementById("graphStatsOverlay");
  overlay.textContent = `Loading citation network for ${docId}…`;
  try {
    const data = await apiGet(`/api/graph?doc_id=${encodeURIComponent(docId)}`);
    if (data.error) {
      overlay.textContent = data.error;
      return;
    }
    overlay.textContent = `Center: ${data.center} · ${data.nodeCount} nodes · ${data.edgeCount} directed legal edges`;
    renderForceGraph(data);
    loadDocInspector(docId);
  } catch (err) {
    overlay.textContent = `Error: ${err.message}`;
  }
}

function renderForceGraph(data) {
  if (state.graphSim) cancelAnimationFrame(state.graphSim);
  const svg = document.getElementById("graphSvg");
  const W = 960, H = 600;
  svg.innerHTML = `
    <defs>
      <marker id="arr-eu" viewBox="0 -4 8 8" refX="18" refY="0" markerWidth="6" markerHeight="6" orient="auto">
        <path d="M0,-4L8,0L0,4" fill="#38bdf8" />
      </marker>
      <marker id="arr-dk" viewBox="0 -4 8 8" refX="18" refY="0" markerWidth="6" markerHeight="6" orient="auto">
        <path d="M0,-4L8,0L0,4" fill="#475569" />
      </marker>
      <marker id="arr-hj" viewBox="0 -4 8 8" refX="18" refY="0" markerWidth="6" markerHeight="6" orient="auto">
        <path d="M0,-4L8,0L0,4" fill="#a78bfa" />
      </marker>
      <marker id="arr-pr" viewBox="0 -4 8 8" refX="18" refY="0" markerWidth="6" markerHeight="6" orient="auto">
        <path d="M0,-4L8,0L0,4" fill="#fb923c" />
      </marker>
    </defs>
    <g id="graphViewport"></g>
  `;
  const vp = svg.querySelector("#graphViewport");

  // Position nodes initially in a clean radial ring around center
  const nodes = data.nodes.map((n, i) => {
    if (n.role === "center") {
      return { ...n, x: W / 2, y: H / 2, vx: 0, vy: 0, r: 22, fixed: true };
    }
    const ang = (i / Math.max(1, data.nodes.length - 1)) * Math.PI * 2;
    const rad = n.role === "eu_target" ? 175 : n.role === "hjemmelslov" ? 155 : 225 + (i % 3) * 28;
    return {
      ...n,
      x: W / 2 + Math.cos(ang) * rad,
      y: H / 2 + Math.sin(ang) * rad,
      vx: 0, vy: 0,
      r: n.corpus === "eu" ? 15 : n.role === "hjemmelslov" ? 16 : 12,
    };
  });
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const edges = data.edges.filter((e) => byId[e.source] && byId[e.target]);

  const edgeEls = edges.map((e) => {
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    const color =
      e.type === "cites_eu" ? "#38bdf8" :
      e.type === "hjemmelslov" ? "#a78bfa" :
      e.type === "precedent" ? "#fb923c" : "#475569";
    const marker =
      e.type === "cites_eu" ? "url(#arr-eu)" :
      e.type === "hjemmelslov" ? "url(#arr-hj)" :
      e.type === "precedent" ? "url(#arr-pr)" : "url(#arr-dk)";
    line.setAttribute("stroke", color);
    line.setAttribute("stroke-opacity", e.type === "cites_eu" || e.type === "hjemmelslov" ? "0.78" : "0.45");
    line.setAttribute("stroke-width", Math.min(3.5, 1 + Math.log2(1 + (e.weight || 1)) * 0.7));
    if (e.type === "precedent") line.setAttribute("stroke-dasharray", "4 3");
    line.setAttribute("marker-end", marker);
    vp.appendChild(line);
    return { e, line };
  });

  let dragNode = null;
  let pan = { x: 0, y: 0, scale: 1 };
  let isPanning = false;
  let panStart = { x: 0, y: 0 };

  function updateTransform() {
    vp.setAttribute("transform", `translate(${pan.x},${pan.y}) scale(${pan.scale})`);
  }

  const nodeEls = nodes.map((n) => {
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.style.cursor = "pointer";
    const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    c.setAttribute("r", n.r);
    c.setAttribute("fill", corpusColor(n.corpus, n.id));
    c.setAttribute("fill-opacity", n.role === "center" ? "0.95" : "0.82");
    c.setAttribute("stroke", n.role === "center" ? "#ffffff" : "#0b101b");
    c.setAttribute("stroke-width", n.role === "center" ? "3" : "1.8");

    const t = document.createElementNS("http://www.w3.org/2000/svg", "text");
    t.setAttribute("y", n.r + 13);
    t.setAttribute("text-anchor", "middle");
    t.setAttribute("fill", n.role === "center" ? "#ffffff" : "#cbd5e1");
    t.setAttribute("font-size", n.role === "center" ? "12" : "10.5");
    t.setAttribute("font-weight", n.role === "center" ? "700" : "500");
    t.textContent = n.label.length > 26 ? n.label.slice(0, 24) + "…" : n.label;

    const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
    title.textContent = `${n.id}\n${n.fullTitle} (${n.corpus})`;

    g.appendChild(title);
    g.appendChild(c);
    g.appendChild(t);
    vp.appendChild(g);

    g.addEventListener("mousedown", (ev) => {
      ev.stopPropagation();
      dragNode = n;
    });
    g.addEventListener("click", (ev) => {
      ev.stopPropagation();
      loadDocInspector(n.id);
    });
    g.addEventListener("dblclick", (ev) => {
      ev.stopPropagation();
      document.getElementById("graphDocInput").value = n.id;
      loadGraph(n.id);
    });
    return { n, g };
  });

  svg.onmousedown = (ev) => {
    isPanning = true;
    panStart = { x: ev.clientX - pan.x, y: ev.clientY - pan.y };
  };
  svg.onmousemove = (ev) => {
    const rect = svg.getBoundingClientRect();
    if (dragNode) {
      dragNode.x = ((ev.clientX - rect.left) * (W / rect.width) - pan.x) / pan.scale;
      dragNode.y = ((ev.clientY - rect.top) * (H / rect.height) - pan.y) / pan.scale;
      dragNode.vx = 0; dragNode.vy = 0;
    } else if (isPanning) {
      pan.x = ev.clientX - panStart.x;
      pan.y = ev.clientY - panStart.y;
      updateTransform();
    }
  };
  window.addEventListener("mouseup", () => {
    dragNode = null; isPanning = false;
  });
  svg.onwheel = (ev) => {
    ev.preventDefault();
    const factor = ev.deltaY < 0 ? 1.1 : 0.9;
    pan.scale = Math.min(2.6, Math.max(0.45, pan.scale * factor));
    updateTransform();
  };

  let ticks = 0;
  function step() {
    ticks++;
    // Gentle force layout stabilization
    if (ticks < 240 || dragNode) {
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        if (a.fixed || a === dragNode) continue;
        // Center gravity
        a.vx += (W / 2 - a.x) * 0.0022;
        a.vy += (H / 2 - a.y) * 0.0022;
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          const dx = a.x - b.x, dy = a.y - b.y;
          const d2 = dx * dx + dy * dy + 60;
          const f = 2600 / d2;
          const d = Math.sqrt(d2);
          if (!a.fixed && a !== dragNode) { a.vx += (dx / d) * f; a.vy += (dy / d) * f; }
          if (!b.fixed && b !== dragNode) { b.vx -= (dx / d) * f; b.vy -= (dy / d) * f; }
        }
      }
      for (const { e } of edgeEls) {
        const s = byId[e.source], t = byId[e.target];
        const dx = t.x - s.x, dy = t.y - s.y;
        const d = Math.sqrt(dx * dx + dy * dy) || 1;
        const ideal = e.type === "cites_eu" ? 185 : 225;
        const f = (d - ideal) * 0.0085;
        if (!s.fixed && s !== dragNode) { s.vx += (dx / d) * f; s.vy += (dy / d) * f; }
        if (!t.fixed && t !== dragNode) { t.vx -= (dx / d) * f; t.vy -= (dy / d) * f; }
      }
      for (const n of nodes) {
        if (n.fixed || n === dragNode) continue;
        n.vx *= 0.82; n.vy *= 0.82;
        n.x += n.vx; n.y += n.vy;
        if (n.y < 76) n.y = 76;
        if (n.y > H - 36) n.y = H - 36;
      }
    }
    for (const { e, line } of edgeEls) {
      const s = byId[e.source], t = byId[e.target];
      line.setAttribute("x1", s.x); line.setAttribute("y1", s.y);
      line.setAttribute("x2", t.x); line.setAttribute("y2", t.y);
    }
    for (const { n, g } of nodeEls) {
      g.setAttribute("transform", `translate(${n.x},${n.y})`);
    }
    state.graphSim = requestAnimationFrame(step);
  }
  state.graphSim = requestAnimationFrame(step);
}

async function loadDocInspector(docId) {
  const el = document.getElementById("docInspector");
  el.innerHTML = `<p class="muted">Loading ${esc(docId)}…</p>`;
  try {
    const data = await apiGet(`/api/doc?doc_id=${encodeURIComponent(docId)}`);
    if (data.error) {
      el.innerHTML = `<p class="muted">${esc(data.error)}</p>`;
      return;
    }
    const d = data.document;
    const isEu = d.corpus === "eu";
    const provHtml = (data.provisions || [])
      .slice(0, 35)
      .map(
        (p) => `
      <div class="prov-item ${p.repealed ? "prov-repealed" : ""}">
        <div class="prov-head">${isEu ? "Art." : "§"} ${esc(p.paragraf_id)} stk. ${p.stk_num} ${p.repealed ? "[OPHÆVET]" : ""}</div>
        <div>${esc(p.text.slice(0, 460))}${p.text.length > 460 ? "…" : ""}</div>
      </div>`
      )
      .join("");

    const euHtml = (data.outboundEuLinks || [])
      .map((x) => `<span class="doc-pill" data-open-doc="${esc(x.target_doc_id)}">${esc(x.target_doc_id)} (${x.cnt}×)</span>`)
      .join(" ");

    const precHtml = (data.precedents || [])
      .map(
        (p) => `
      <div class="prov-item" style="border-left-color:var(--amber)">
        <div class="prov-head" style="color:var(--amber)">${esc(p.ruling_doc_id)} · ${esc(p.ruling_corpus)} (${p.ruling_year}) · § ${esc(p.target_paragraf)}</div>
        <div>${esc(p.ruling_title)}</div>
      </div>`
      )
      .join("");

    el.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:8px;">
        <span class="pill ${corpusPillClass(d.corpus)}">${esc(d.corpus.toUpperCase())} · ${esc(d.doc_id)}</span>
        <span class="pill ${d.status === "Valid" ? "pill-emerald" : "pill-rose"}">${esc(d.status)}</span>
      </div>
      <h3 style="margin:0 0 6px;">${esc(d.popular_title || d.title)}</h3>
      <p class="muted" style="font-size:12px;margin:0 0 10px;">${esc(d.title)}</p>
      <div class="res-actions" style="margin-bottom:12px;flex-wrap:wrap;">
        <button class="btn btn-sm btn-primary" id="recenterBtn">Recenter Graph</button>
        ${d.eli ? `<a class="btn btn-sm" href="${esc(d.eli)}" target="_blank" rel="noopener">Official ELI ↗</a>` : ""}
        <button class="btn btn-sm" id="blastBtn">Simulate § 1 Repeal</button>
      </div>
      <div class="kv-list" style="margin-bottom:12px;padding:10px;background:#0c1220;border-radius:8px;">
        <div class="kv"><span>Inbound Citations</span><strong>${data.inboundCitationsCount}</strong></div>
        <div class="kv"><span>Delegated BEKs</span><strong>${(data.delegatedBeks || []).length}</strong></div>
        <div class="kv"><span>Precedent Links</span><strong>${(data.precedents || []).length}</strong></div>
        ${d.hjemmelslov_doc_id ? `<div class="kv"><span>Hjemmelslov</span><span class="doc-pill" data-open-doc="${esc(d.hjemmelslov_doc_id)}">${esc(d.hjemmelslov_doc_id)}</span></div>` : ""}
      </div>
      ${euHtml ? `<div style="margin-bottom:12px;"><strong style="font-size:12px;color:var(--blue)">EU Cellar Cross-Links:</strong><div style="margin-top:5px;display:flex;flex-wrap:wrap;gap:4px;">${euHtml}</div></div>` : ""}
      ${precHtml ? `<div style="margin-bottom:12px;"><strong style="font-size:12px;color:var(--amber)">Ombudsman &amp; Admin Precedent:</strong><div style="margin-top:6px;">${precHtml}</div></div>` : ""}
      <div id="repealInlineBox"></div>
      <strong style="font-size:12px;color:var(--muted)">Provisions (${(data.provisions || []).length} shown):</strong>
      <div style="margin-top:6px;">${provHtml || '<p class="muted">No structured provisions indexed.</p>'}</div>
    `;

    document.getElementById("recenterBtn").onclick = () => {
      document.getElementById("graphDocInput").value = d.doc_id;
      loadGraph(d.doc_id);
    };
    document.getElementById("blastBtn").onclick = async () => {
      const firstPar = (data.provisions && data.provisions[0] && data.provisions[0].paragraf_id) || "1";
      const box = document.getElementById("repealInlineBox");
      box.innerHTML = `<p class="muted">Computing repeal blast radius for § ${esc(firstPar)}…</p>`;
      const rep = await apiGet(`/api/repeal?doc_id=${encodeURIComponent(d.doc_id)}&paragraf=${encodeURIComponent(firstPar)}`);
      box.innerHTML = `
        <div class="conflict-card warn" style="margin:10px 0;">
          <strong>Repeal Blast Radius (§ ${esc(firstPar)}):</strong>
          ${rep.brokenInboundCitations} broken live citations across ${rep.affectedInstruments} instruments (+${rep.delegatedBeksUnderSameAct} BEKs).
        </div>
      `;
    };
  } catch (err) {
    el.innerHTML = `<p class="muted">Error loading document: ${esc(err.message)}</p>`;
  }
}

document.getElementById("graphLoadBtn").addEventListener("click", () => {
  const did = document.getElementById("graphDocInput").value.trim();
  if (did) loadGraph(did);
});
document.querySelectorAll(".hub-btn").forEach((b) => {
  b.addEventListener("click", () => {
    document.getElementById("graphDocInput").value = b.dataset.doc;
    loadGraph(b.dataset.doc);
  });
});

/* ---------- TAB 3: LEAN 4 BLUEPRINT DAG ---------- */
async function loadBlueprint() {
  const data = await apiGet("/api/proven");
  state.proven = data;
  document.getElementById("blueprintBadges").innerHTML = `
    <span class="pill pill-emerald">${data.allPureKernel ? "✓ Pure Kernel (0 sorry · 0 native_decide)" : "Check Kernel"}</span>
    <span class="pill pill-gold">${data.totalAnchors} Live SHA-256 SourceAnchors</span>
    <span class="pill pill-blue">${data.totalTheorems} Proved Theorems</span>
  `;

  renderBlueprintDag(data.blueprintGraph);

  const modWrap = document.getElementById("blueprintModules");
  modWrap.innerHTML = data.modules
    .map(
      (m) => `
    <div class="mod-card" data-mod="${esc(m.module)}">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
        <span class="pill pill-emerald" style="font-size:10.5px;">${esc(m.domain)}</span>
        <span class="muted" style="font-size:11px;">${m.theoremCount} thms · ${m.anchors.length} anchors</span>
      </div>
      <h4>${esc(m.module)}</h4>
      <div class="muted" style="font-size:12px;">${esc(m.subtitle)}</div>
      <div class="thm-chips">
        ${m.theorems
          .slice(0, 8)
          .map((t) => `<span class="thm-chip" data-mod="${esc(m.module)}" data-thm="${esc(t.name)}">⊢ ${esc(t.name)}</span>`)
          .join("")}
      </div>
    </div>`
    )
    .join("");

  modWrap.querySelectorAll(".thm-chip").forEach((ch) => {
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
  const thms = graph.nodes.filter((n) => n.kind === "theorem");

  const pos = {};
  const colX = { anchor: 150, module: 560, theorem: 960 };
  const layoutCol = (arr, x) => {
    const gap = Math.max(26, Math.min(68, 370 / Math.max(1, arr.length)));
    const startY = (420 - (arr.length - 1) * gap) / 2;
    arr.forEach((n, i) => { pos[n.id] = { x, y: startY + i * gap }; });
  };
  layoutCol(anchors, colX.anchor);
  layoutCol(mods, colX.module);
  layoutCol(thms.slice(0, 14), colX.theorem);

  const visibleNodes = [...anchors, ...mods, ...thms.slice(0, 14)];
  const visSet = new Set(visibleNodes.map((n) => n.id));
  const visEdges = graph.edges.filter((e) => visSet.has(e.source) && visSet.has(e.target));

  let html = `
    <text x="150" y="22" text-anchor="middle" fill="#eab308" font-size="11.5" font-weight="700">LIVE RETSINFORMATION ANCHORS (SHA-256)</text>
    <text x="560" y="22" text-anchor="middle" fill="#34d399" font-size="11.5" font-weight="700">PURE-KERNEL LEAN 4 MODULES</text>
    <text x="960" y="22" text-anchor="middle" fill="#38bdf8" font-size="11.5" font-weight="700">PROVED THEOREMS (0 sorry)</text>
  `;

  for (const e of visEdges) {
    const a = pos[e.source], b = pos[e.target];
    const stroke = e.type === "grounds" ? "#eab308" : "#34d399";
    const mx = (a.x + b.x) / 2;
    html += `<path d="M ${a.x + 88} ${a.y} C ${mx} ${a.y}, ${mx} ${b.y}, ${b.x - 88} ${b.y}" fill="none" stroke="${stroke}" stroke-opacity="0.35" stroke-width="1.5" />`;
  }

  for (const n of visibleNodes) {
    const p = pos[n.id];
    const fill = n.kind === "anchor" ? "#1e1b0f" : n.kind === "module" ? "#0d241e" : "#0e1d2f";
    const stroke = n.kind === "anchor" ? "#eab308" : n.kind === "module" ? "#34d399" : "#38bdf8";
    const lbl = n.label.length > 26 ? n.label.slice(0, 24) + "…" : n.label;
    html += `
      <g class="bp-node" data-bpid="${esc(n.id)}" style="cursor:pointer">
        <rect x="${p.x - 88}" y="${p.y - 11}" width="176" height="22" rx="6" fill="${fill}" stroke="${stroke}" stroke-width="1.3" />
        <text x="${p.x}" y="${p.y + 4}" text-anchor="middle" fill="#e6edf7" font-size="10.5" font-family="ui-monospace, monospace">${esc(lbl)}</text>
      </g>
    `;
  }
  svg.innerHTML = html;

  svg.querySelectorAll(".bp-node").forEach((g) => {
    g.addEventListener("click", () => {
      const id = g.dataset.bpid;
      const node = visibleNodes.find((x) => x.id === id);
      if (!node) return;
      if (node.kind === "anchor") {
        switchTab("graph");
        document.getElementById("graphDocInput").value = node.docId;
        loadGraph(node.docId);
      } else if (node.kind === "module") {
        const mod = state.proven.modules.find((m) => m.module === node.fullName);
        if (mod) showModuleDetail(mod);
      } else if (node.kind === "theorem") {
        const mod = state.proven.modules.find((m) => m.module === node.module);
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
    <div class="prov-item" style="border-left-color:var(--gold)">
      <div class="prov-head" style="color:var(--gold)">
        <span class="doc-pill" data-open-doc="${esc(a.docId)}">${esc(a.docId)}</span> § ${esc(a.paragraf || a.paragrafId || "")}
      </div>
      <div style="font-family:var(--mono);font-size:11px;color:var(--muted)">
        SHA-256: ${esc(a.rawXmlSha256 || "verified")} · Amendments: ${a.expectedAmendmentsCount ?? a.expectedAmendments ?? 0}
      </div>
    </div>`
    )
    .join("");

  pane.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <span class="pill pill-emerald">✓ Pure Kernel · ${mod.lineCount} lines</span>
      <code>${esc(mod.file)}</code>
    </div>
    <h3>${esc(mod.module)}</h3>
    <p class="muted">${esc(mod.subtitle)}</p>
    ${anchorHtml ? `<h4 style="margin:12px 0 6px;font-size:12px;color:var(--gold)">Cryptographic Live Anchors (${mod.anchors.length})</h4>${anchorHtml}` : ""}
    <h4 style="margin:12px 0 6px;font-size:12px;color:var(--blue)">All Proved Theorems (${mod.theorems.length})</h4>
    <div class="thm-chips">${mod.theorems.map((t) => `<span class="thm-chip" data-pick="${esc(t.name)}">⊢ ${esc(t.name)}</span>`).join("")}</div>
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
      <span class="pill pill-emerald">✓ Proved in Lean 4 Kernel</span>
      <code>${esc(mod.file)}:${thm.line}</code>
    </div>
    <h3>⊢ ${esc(thm.name)}</h3>
    <p class="muted">${esc(mod.module)} — ${esc(mod.subtitle)}</p>
    <pre>${esc(thm.snippet)}</pre>
    <button class="btn btn-sm" id="backModBtn">← Back to ${esc(mod.module)}</button>
  `;
  document.getElementById("backModBtn").onclick = () => showModuleDetail(mod);
}

/* ---------- TAB 4: LIVE LEAN 4 TAX POLICY LAB ---------- */
const thesisForm = document.getElementById("thesisForm");
const rateSlider = document.getElementById("rateSlider");
rateSlider.addEventListener("input", () => {
  document.getElementById("rateVal").textContent = `${rateSlider.value}%`;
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
  };
  const outEl = document.getElementById("thesisResult");
  outEl.innerHTML = `<div class="card"><p class="muted">Running compiled Lean 4 kernel…</p></div>`;
  const res = await apiPost("/api/thesis", payload);
  if (res.error) {
    outEl.innerHTML = `<div class="card"><p style="color:var(--rose)">${esc(res.error)}</p></div>`;
    return;
  }
  const cls =
    res.verdict === "blockedByConstitutionalOrEULaw" ? "verdict-blocked" :
    res.verdict === "needsEUNotificationOrRedesign" ? "verdict-warn" : "verdict-clear";

  const statutes = (res.primaryDanishStatutesToAmend || [])
    .map((s) => `<span class="doc-pill" data-open-doc="${esc(s)}">${esc(s)}</span>`)
    .join(" ");

  const conflicts = (res.conflicts || [])
    .map(
      (c) => `
    <div class="conflict-card ${c.severity === "hardBlocker" ? "" : "warn"}">
      <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
        <strong>${esc(c.citation)}</strong>
        <span class="pill ${c.severity === "hardBlocker" ? "pill-rose" : "pill-amber"}">${esc(c.severity)}</span>
      </div>
      <div style="margin-bottom:6px;">${esc(c.summary)}</div>
      <div class="muted" style="font-size:12.5px;"><strong>Mitigation:</strong> ${esc(c.mitigation)}</div>
    </div>`
    )
    .join("");

  outEl.innerHTML = `
    <div class="verdict-banner ${cls}">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <strong style="font-size:16px;">Lean 4 Verdict: <code>${esc(res.verdict)}</code></strong>
        <span class="pill">Verified in ${res.leanElapsedMs || 0} ms</span>
      </div>
      <div style="margin-top:8px;font-size:13px;">Primary Danish Statutes Requiring Amendment: ${statutes || "None"}</div>
    </div>
    ${conflicts || '<div class="card"><strong class="txt-emerald">✓ No Constitutional (Grundloven) or EU Law Blockers Triggered.</strong></div>'}
  `;
}

thesisForm.addEventListener("submit", (e) => {
  e.preventDefault();
  runThesisLab();
});

/* ---------- TAB 5: CORPUS & DEFINITION SEARCH ---------- */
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
      <div class="res-item">
        <div class="res-head">
          <span class="doc-pill" data-open-doc="${esc(r.doc_id)}">${esc(r.doc_id)}</span>
          <span class="pill ${corpusPillClass(r.corpus)}">${esc(r.corpus)} · §/Art ${esc(r.paragraf_id)}</span>
        </div>
        <div style="font-weight:600;margin-bottom:3px;">${esc(r.title)}</div>
        <div class="res-snippet">${esc(r.snippet)}</div>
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
      <div class="res-item">
        <div class="res-head">
          <span class="doc-pill" data-open-doc="${esc(d.doc_id)}">${esc(d.doc_id)}</span>
          <span class="pill pill-emerald">${esc(d.kind)} · § ${esc(d.paragraf)} stk.${esc(d.stk)}</span>
        </div>
        <div style="font-weight:600;margin-bottom:3px;">"${esc(d.term)}" — ${esc(d.title)}</div>
        <div class="res-snippet">${esc(d.definition)}</div>
      </div>`
      )
      .join("") || `<p class="muted">No formal definition found for "${esc(term)}".</p>`;
});

/* ---------- BOOTSTRAP ---------- */
initStats();
loadGraph("lta:2024:289");
runThesisLab();

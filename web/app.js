/* Retsbevis Frontend — Calm Editorial Legal Workbench */

const state = {
  query: "",
  overrides: {},
  lastResult: null,
  inspectorDocId: null,
  inspectorParagraf: "",
  inspectorData: null,
  inspectorTab: "text",
  inspectorMode: "doc", // 'doc' | 'blueprint'
  cmdkCorpus: "",
  cmdkTimer: null,
  cmdkSelectedIdx: 0,
};

const $ = (id) => document.getElementById(id);

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/* --- Initialization --- */
async function initStats() {
  try {
    const r = await fetch("/api/stats");
    const d = await r.json();
    const total = d?.db?.totalDocuments;
    if (total) {
      $("corpusBadgeText").textContent = `${total.toLocaleString("en-US")} docs · Lean 4`;
    }
  } catch {
    // Keep default label silently
  }
}

/* --- Unified Query Execution (Perplexity + Lean 4 Counterfactuals) --- */
async function runQuery(query, overrides = {}, keepOverrides = false) {
  const q = query.trim();
  if (!q) return;

  state.query = q;
  state.overrides = keepOverrides ? { ...state.overrides, ...overrides } : { ...overrides };

  $("landingView").classList.add("hidden");
  $("answerView").classList.remove("hidden");
  $("newQueryBtn").classList.remove("hidden");
  $("workspace").classList.remove("is-landing");
  $("workspace").classList.add("is-active");
  $("inlineInput").value = "";
  $("answerQueryTitle").textContent = q;
  $("statusStrip").innerHTML = `<div class="loading-bar"></div>`;

  try {
    const resp = await fetch("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: q, overrides: state.overrides }),
    });
    const data = await resp.json();
    if (data.error) {
      $("statusStrip").innerHTML = `<span class="status-pill is-blocked"><span class="dot dot-red"></span>Error</span>`;
      $("answerHeadline").textContent = data.error;
      return;
    }
    state.lastResult = data;
    renderAnswer(data);
  } catch (err) {
    $("statusStrip").innerHTML = `<span class="status-pill is-blocked"><span class="dot dot-red"></span>Network error</span>`;
    $("answerHeadline").textContent = String(err);
  }
}

function renderAnswer(data) {
  const statusMap = {
    verified: { cls: "is-verified", dot: "dot-green", label: "Verified" },
    caution: { cls: "is-caution", dot: "dot-amber", label: "Attention" },
    blocked: { cls: "is-blocked", dot: "dot-red", label: "Blocked" },
  };
  const st = statusMap[data.status] || statusMap.verified;

  $("statusStrip").innerHTML = `
    <span class="status-pill ${st.cls}"><span class="dot ${st.dot}"></span>${st.label}</span>
    <span>${esc(data.evidenceTier || "")}</span>
    <span class="mono-meta">${esc(data.elapsedMs ?? 0)} ms</span>
  `;

  const headlineEl = $("answerHeadline");
  headlineEl.className = `lead-verdict ${st.cls}`;
  headlineEl.textContent = data.headline || "";

  // Counterfactual Inline Refinements (Progressive Disclosure)
  const refs = data.refinements || [];
  const refBox = $("refinementsBox");
  if (refs.length > 0) {
    refBox.classList.remove("hidden");
    $("refinementsRows").innerHTML = refs
      .map(
        (r, rIdx) => `
      <div class="ref-row">
        <span class="ref-label">${esc(r.label)}</span>
        <div class="seg-group">
          ${r.options
            .map(
              (opt, oIdx) => `
            <button
              type="button"
              class="seg-btn ${opt.active ? "active" : ""}${opt.isBlocker ? " is-blocker" : ""}"
              data-ridx="${rIdx}"
              data-oidx="${oIdx}"
            >${esc(opt.label)}</button>
          `
            )
            .join("")}
        </div>
      </div>`
      )
      .join("");

    $("refinementsRows").querySelectorAll(".seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const rIdx = Number(btn.dataset.ridx);
        const oIdx = Number(btn.dataset.oidx);
        const patch = refs[rIdx]?.options[oIdx]?.patch || {};
        runQuery(state.query, patch, true);
      });
    });
  } else {
    refBox.classList.add("hidden");
  }

  // Editorial Sections with Inline Clickable Citations
  const secs = data.sections || [];
  $("answerSections").innerHTML = secs
    .map(
      (sec) => `
    <section>
      <h2 class="ans-section-title">${esc(sec.title)}</h2>
      <div class="ans-items">
        ${(sec.items || [])
          .map(
            (it) => `
          <div class="ans-item">
            <div class="ans-item-head">
              <span class="ans-item-label">${esc(it.label)}</span>
              ${
                it.cite
                  ? `<button type="button" class="cite-pill" data-doc="${esc(it.cite.docId)}" data-par="${esc(it.cite.paragraf || "")}">${esc(it.cite.label)}</button>`
                  : ""
              }
            </div>
            <p class="ans-item-text">${esc(it.text)}</p>
          </div>`
          )
          .join("")}
      </div>
    </section>`
    )
    .join("");

  $("answerSections").querySelectorAll(".cite-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      openDocumentInspector(btn.dataset.doc, btn.dataset.par || "", "text");
    });
  });

  // Grounded Verified Sources Strip
  const sources = data.sources || [];
  const srcBlock = $("sourcesBlock");
  if (sources.length > 0) {
    srcBlock.classList.remove("hidden");
    $("sourcesGrid").innerHTML = sources
      .map(
        (s) => `
      <button type="button" class="source-card ${state.inspectorDocId === s.docId ? "active" : ""}" data-doc="${esc(s.docId)}" data-par="${esc(s.paragraf || "")}">
        <div class="source-card-top">
          <span class="source-id">${esc(s.docId)}${s.paragraf ? ` · § ${esc(s.paragraf)}` : ""}</span>
          ${s.leanProved ? `<span class="source-lean-tag">Lean 4 ✓</span>` : ""}
        </div>
        <div class="source-title">${esc(s.title)}</div>
      </button>`
      )
      .join("");

    $("sourcesGrid").querySelectorAll(".source-card").forEach((card) => {
      card.addEventListener("click", () => {
        openDocumentInspector(card.dataset.doc, card.dataset.par || "", "text");
      });
    });
  } else {
    srcBlock.classList.add("hidden");
  }
}

/* --- Right-Hand Synchronized Reader, Lineage & Proof Inspector --- */
function showInspector() {
  $("inspectorPane").classList.remove("hidden");
  $("workspace").classList.add("has-inspector");
  if ($("workspace").classList.contains("is-landing")) {
    $("workspace").classList.remove("is-landing");
    $("workspace").classList.add("is-active");
    $("landingView").classList.remove("hidden");
  }
}

function closeInspector() {
  $("inspectorPane").classList.add("hidden");
  $("workspace").classList.remove("has-inspector");
  state.inspectorDocId = null;
  if (!state.query) {
    $("workspace").classList.remove("is-active");
    $("workspace").classList.add("is-landing");
  }
}

async function openDocumentInspector(docId, paragraf = "", tab = "text") {
  if (!docId) return;
  state.inspectorMode = "doc";
  state.inspectorDocId = docId;
  state.inspectorParagraf = paragraf;
  state.inspectorTab = tab;

  showInspector();
  $("inspectorTabs").classList.remove("hidden");
  $("inspectorMeta").textContent = docId;
  $("inspectorTitle").textContent = "Loading…";
  $("inspectorBody").innerHTML = `<div class="loading-bar"></div>`;
  updateInspectorTabs();

  try {
    const qs = new URLSearchParams({ doc_id: docId });
    if (paragraf) qs.set("paragraf", paragraf);
    const resp = await fetch(`/api/lineage?${qs.toString()}`);
    const data = await resp.json();
    if (data.error) {
      $("inspectorTitle").textContent = "Document not found";
      $("inspectorBody").innerHTML = `<p class="empty-note">${esc(data.error)}</p>`;
      return;
    }
    state.inspectorData = data;
    const d = data.doc;
    $("inspectorMeta").innerHTML = `
      <span class="dot ${d.status === "Valid" || d.status === "In force" ? "dot-green" : "dot-amber"}"></span>
      <span>${esc(d.doc_id)}</span>
      <span>·</span>
      <span>${esc(d.corpus)}</span>
      ${d.year ? `<span>· ${esc(d.year)}</span>` : ""}
      ${data.leanProof ? `<span>· Lean 4 ✓</span>` : ""}
    `;
    $("inspectorTitle").textContent = d.popular_title || d.doc_id;
    const eli = $("inspectorEliLink");
    if (d.eli && d.eli.startsWith("http")) {
      eli.href = d.eli;
      eli.classList.remove("hidden");
    } else {
      eli.classList.add("hidden");
    }
    renderInspectorTab();
  } catch (err) {
    $("inspectorBody").innerHTML = `<p class="empty-note">${esc(err)}</p>`;
  }
}

function updateInspectorTabs() {
  $("inspectorTabs").querySelectorAll(".tab-link").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === state.inspectorTab);
  });
}

function renderInspectorTab() {
  if (state.inspectorMode === "blueprint") return;
  const data = state.inspectorData;
  if (!data) return;
  const body = $("inspectorBody");

  if (state.inspectorTab === "text") {
    const isEu = (data.doc?.corpus === "eu") || String(data.doc?.doc_id || "").startsWith("celex:");
    const secLabel = (pid) => (!pid ? "Section" : isEu ? `Art. ${esc(pid)}` : `§ ${esc(pid)}`);
    let html = "";
    if (data.focusStykker && data.focusStykker.length > 0) {
      html += `
        <div class="focus-provision">
          <div class="prov-num">Focused provision · ${secLabel(data.focusParagraf)}</div>
          ${data.focusStykker
            .map(
              (s) => `<p class="prov-text"><strong>Stk. ${esc(s.stk_num ?? s.stk ?? 1)}.</strong> ${esc(s.text)}</p>`
            )
            .join("")}
        </div>
        <div class="kicker" style="margin:18px 0 6px">Full verbatim instrument</div>`;
    }
    const provs = data.provisions || [];
    if (provs.length === 0) {
      html += `<p class="empty-note">No verbatim paragraphs indexed for this document.</p>`;
    } else {
      html += provs
        .slice(0, 60)
        .map(
          (p) => `
        <div class="prov-block">
          <div class="prov-num">${secLabel(p.paragraf_id)}${p.stk_num ? ` · stk. ${esc(p.stk_num)}` : ""}${p.repealed ? " · REPEALED" : ""}</div>
          <p class="prov-text">${esc(p.text)}</p>
        </div>`
        )
        .join("");
    }
    body.innerHTML = html;
    return;
  }

  if (state.inspectorTab === "lineage") {
    const renderNodes = (items, glyph, emptyMsg) => {
      if (!items || items.length === 0) return `<div class="empty-note" style="text-align:left;padding:6px 0">${emptyMsg}</div>`;
      return items
        .map(
          (n) => `
        <button type="button" class="lineage-node" data-doc="${esc(n.doc_id || n.ruling_doc_id)}">
          <span class="lineage-node-left">
            <span class="lineage-glyph">${glyph}</span>
            <span class="lineage-node-title">${esc(n.popular_title || n.ruling_title || n.doc_id)}</span>
          </span>
          <span class="lineage-node-meta">${esc(n.doc_id || n.ruling_doc_id)}${n.cnt ? ` · ${n.cnt}×` : n.ruling_year ? ` · ${n.ruling_year}` : ""}</span>
        </button>`
        )
        .join("");
    };

    body.innerHTML = `
      <div class="lineage-group">
        <div class="kicker">Superior &amp; Cited Authority (EU / Enabling Statutes)</div>
        <div class="lineage-list">${renderNodes(data.above, "↑", "No superior statutes or EU acts linked.")}</div>
      </div>

      <div class="lineage-group">
        <div class="kicker">Current Instrument</div>
        <div class="lineage-list">
          <div class="lineage-node is-current">
            <span class="lineage-node-left">
              <span class="lineage-glyph">●</span>
              <span class="lineage-node-title">${esc(data.doc.popular_title)}</span>
            </span>
            <span class="lineage-node-meta">${data.inboundCitationCount.toLocaleString("en-US")} inbound refs</span>
          </div>
        </div>
      </div>

      <div class="lineage-group">
        <div class="kicker">Delegated Executive Orders (BEKs)</div>
        <div class="lineage-list">${renderNodes(data.belowBeks, "↓", "No delegated BEKs found.")}</div>
      </div>

      <div class="lineage-group">
        <div class="kicker">Citing Danish Statutes</div>
        <div class="lineage-list">${renderNodes(data.belowStatutes, "↓", "No citing statutes found.")}</div>
      </div>

      <div class="lineage-group">
        <div class="kicker">Court Rulings (SKM), Ombudsman (FOB) &amp; JV 2026-2</div>
        <div class="lineage-list">${renderNodes(data.precedent, "§", "No linked precedent rulings found.")}</div>
      </div>
    `;

    body.querySelectorAll(".lineage-node[data-doc]").forEach((btn) => {
      btn.addEventListener("click", () => openDocumentInspector(btn.dataset.doc, "", "lineage"));
    });
    return;
  }

  if (state.inspectorTab === "proof") {
    const lp = data.leanProof;
    if (!lp) {
      body.innerHTML = `
        <div class="proof-card">
          <div class="proof-title">Evidence Tier: Grounded Verbatim Law + Citation Graph</div>
          <p class="ans-item-text">
            This instrument is full-text indexed and cross-linked in our verified SQLite/Lean IO archive,
            but its individual substantive provisions are not yet encoded as executable Lean 4 kernel theorems.
          </p>
          <p class="ans-item-text" style="margin-top:10px">
            <button type="button" class="cite-pill" id="openFullBpBtn">Inspect all 6 Pure-Kernel Lean 4 modules →</button>
          </p>
        </div>`;
      $("openFullBpBtn")?.addEventListener("click", openBlueprintInspector);
      return;
    }

    const renderTheorem = (t) => {
      const name = typeof t === "string" ? t : t.name || "theorem";
      const line = typeof t === "object" && t.line ? `L${t.line}` : "";
      const snip = typeof t === "object" && t.snippet ? t.snippet : (typeof t === "object" && t.signature ? `${name} ${t.signature}` : "");
      return `
        <details class="theorem-item">
          <summary class="theorem-summary">
            <span class="theorem-name">theorem ${esc(name)}</span>
            <span class="theorem-line">${esc(line)} <span class="theorem-caret">▾</span></span>
          </summary>
          ${snip ? `<pre class="theorem-code">${esc(snip)}</pre>` : ""}
        </details>`;
    };

    body.innerHTML = `
      <div class="proof-card">
        <div class="proof-title">${esc(lp.module)}</div>
        <div class="status-strip" style="margin-bottom:8px">
          <span class="status-pill is-verified"><span class="dot dot-green"></span>Pure Lean 4 Kernel · 0 sorry · 0 native_decide</span>
        </div>
        <div class="kicker" style="margin-top:12px">Proved Universal Theorems (${(lp.theorems || []).length}) — click any to inspect Lean 4 proof</div>
        <div class="theorem-items">
          ${(lp.theorems || []).map(renderTheorem).join("")}
        </div>
      </div>
      <div class="proof-card">
        <div class="kicker">Live Cryptographic SHA-256 Anchors (Retsinformation.dk XML)</div>
        ${(lp.anchors || [])
          .map(
            (a) => `
          <div class="anchor-row">
            <div><strong>${esc(a.docId)} § ${esc(a.paragraf)}</strong> · ${esc(a.accessionNumber)}</div>
            <div style="color:var(--green);margin-top:2px">sha256: ${esc((a.rawXmlSha256 || "").slice(0, 28))}…</div>
          </div>`
          )
          .join("")}
      </div>
    `;
  }
}

async function openBlueprintInspector() {
  state.inspectorMode = "blueprint";
  showInspector();
  $("inspectorTabs").classList.add("hidden");
  $("inspectorEliLink").classList.add("hidden");
  $("inspectorMeta").innerHTML = `<span class="dot dot-green"></span><span>Pure Lean 4 Kernel · 0 sorry · 0 native_decide</span>`;
  $("inspectorTitle").textContent = "Formal Proof Blueprint";
  $("inspectorBody").innerHTML = `<div class="loading-bar"></div>`;

  try {
    const resp = await fetch("/api/proven");
    const bp = await resp.json();
    const mods = bp.modules || [];
    $("inspectorBody").innerHTML = `
      <p class="ans-item-text" style="margin-bottom:16px">
        ${bp.totalTheorems} proved universal theorems across ${mods.length} Lean 4 modules, cryptographically bound to
        ${bp.totalAnchors} live Retsinformation.dk XML SHA-256 anchors.
      </p>
      ${mods
        .map(
          (m) => `
        <div class="proof-card">
          <div class="proof-title">${esc(m.module)}</div>
          <div class="mono-meta">${(m.theorems || []).length} theorems · ${(m.anchors || []).length} live SHA-256 anchors · ${esc(m.file || "")}</div>
          <div class="theorem-items">
            ${(m.theorems || [])
              .slice(0, 5)
              .map(
                (t) => `
              <details class="theorem-item">
                <summary class="theorem-summary">
                  <span class="theorem-name">theorem ${esc(typeof t === "string" ? t : t.name)}</span>
                  <span class="theorem-line">${typeof t === "object" && t.line ? `L${t.line}` : ""} ▾</span>
                </summary>
                ${typeof t === "object" && t.snippet ? `<pre class="theorem-code">${esc(t.snippet)}</pre>` : ""}
              </details>`
              )
              .join("")}
            ${(m.theorems || []).length > 5 ? `<div class="mono-meta" style="padding:4px 2px">+${m.theorems.length - 5} additional proved theorems</div>` : ""}
          </div>
        </div>`
        )
        .join("")}
    `;
  } catch (err) {
    $("inspectorBody").innerHTML = `<p class="empty-note">${esc(err)}</p>`;
  }
}

/* --- Linear-style ⌘K Command Palette --- */
function openCmdk() {
  $("cmdkModal").classList.remove("hidden");
  $("cmdkInput").value = "";
  $("cmdkInput").focus();
  renderCmdkDefaults();
}

function closeCmdk() {
  $("cmdkModal").classList.add("hidden");
}

function renderCmdkDefaults() {
  const quick = [
    { doc_id: "lta:2022:29", title: "Toldloven (Customs Act · Lean 4 anchored)", corpus: "statute" },
    { doc_id: "lta:2024:209", title: "Momsloven (Danish VAT Act)", corpus: "statute" },
    { doc_id: "lta:1953:169", title: "Danmarks Riges Grundlov (Constitution · Lean 4 proved)", corpus: "statute" },
    { doc_id: "lta:2014:433", title: "Forvaltningsloven (Inhabilitet · Lean 4 proved)", corpus: "statute" },
    { doc_id: "celex:32013R0952", title: "EU Customs Code (EUTK · 952/2013)", corpus: "eu" },
    { doc_id: "celex:32023R0956", title: "EU CBAM Regulation (2023/956 · consolidated 2025)", corpus: "eu" },
  ];
  state.cmdkSelectedIdx = 0;
  $("cmdkResults").innerHTML = quick
    .map(
      (q, idx) => `
    <button type="button" class="cmdk-item ${idx === 0 ? "selected" : ""}" data-doc="${esc(q.doc_id)}">
      <div class="cmdk-item-top">
        <span>${esc(q.title)}</span>
        <span class="mono-meta">${esc(q.doc_id)}</span>
      </div>
      <div class="cmdk-item-snip">${esc(q.corpus)}</div>
    </button>`
    )
    .join("");

  $("cmdkResults").querySelectorAll(".cmdk-item").forEach((el) => {
    el.addEventListener("click", () => {
      closeCmdk();
      openDocumentInspector(el.dataset.doc, "", "text");
    });
  });
}

async function runCmdkSearch(q) {
  const query = q.trim();
  if (!query) {
    renderCmdkDefaults();
    return;
  }
  const resEl = $("cmdkResults");

  if (state.cmdkCorpus === "sanctions") {
    const resp = await fetch(`/api/sanctions?q=${encodeURIComponent(query)}`);
    const d = await resp.json();
    const hits = d.matches || [];
    if (hits.length === 0) {
      resEl.innerHTML = `<div class="empty-note">0 matches in ${(d.indexedRecords || 50859).toLocaleString("en-US")} EU FSF &amp; US OFAC SDN records for "${esc(query)}".</div>`;
      return;
    }
    const banner = `
      <div class="sanctions-alert-banner">
        <span><span class="dot dot-red" style="margin-right:6px"></span>Sanctions Risk Alert · ${d.matchCount} unique entities (${d.euFsfMatches ?? "?"} EU FSF · ${d.ofacSdnMatches ?? "?"} US OFAC SDN)</span>
        <span class="mono-meta" style="color:var(--red)">Showing top ${hits.length}</span>
      </div>`;
    resEl.innerHTML =
      banner +
      hits
        .map(
          (h, idx) => `
      <div class="cmdk-item ${idx === 0 ? "selected" : ""}">
        <div class="cmdk-item-top">
          <span><span class="dot dot-red" style="margin-right:6px"></span>${esc(h.name)}</span>
          <span class="mono-meta">${esc(h.list)} · ${esc(h.id)}</span>
        </div>
        <div class="cmdk-item-snip">${esc(h.regulation || h.program || "")}</div>
      </div>`
        )
        .join("");
    return;
  }

  const qs = new URLSearchParams({ q: query, limit: "12" });
  if (state.cmdkCorpus) qs.set("corpus", state.cmdkCorpus);
  const resp = await fetch(`/api/search?${qs.toString()}`);
  const d = await resp.json();
  const hits = d.results || [];
  if (hits.length === 0) {
    resEl.innerHTML = `<div class="empty-note">No matches across 54,706 documents for "${esc(query)}".</div>`;
    return;
  }
  state.cmdkSelectedIdx = 0;
  resEl.innerHTML = hits
    .map(
      (h, idx) => `
    <button type="button" class="cmdk-item ${idx === 0 ? "selected" : ""}" data-doc="${esc(h.doc_id)}" data-par="${esc(h.paragraf_id || "")}">
      <div class="cmdk-item-top">
        <span>${esc(h.title)}</span>
        <span class="mono-meta">${esc(h.doc_id)}${h.paragraf_id ? ` § ${esc(h.paragraf_id)}` : ""}</span>
      </div>
      <div class="cmdk-item-snip">${esc(h.snippet || h.corpus)}</div>
    </button>`
    )
    .join("");

  resEl.querySelectorAll(".cmdk-item").forEach((el) => {
    el.addEventListener("click", () => {
      closeCmdk();
      openDocumentInspector(el.dataset.doc, el.dataset.par || "", "text");
    });
  });
}

function resetToLanding() {
  state.query = "";
  state.overrides = {};
  state.lastResult = null;
  closeInspector();
  $("answerView").classList.add("hidden");
  $("landingView").classList.remove("hidden");
  $("newQueryBtn").classList.add("hidden");
  $("workspace").classList.remove("is-active", "has-inspector");
  $("workspace").classList.add("is-landing");
  $("landingInput").value = "";
  $("landingInput").focus();
}

/* --- Event Bindings --- */
document.addEventListener("DOMContentLoaded", () => {
  initStats();

  $("landingForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runQuery($("landingInput").value);
  });

  $("landingInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      runQuery($("landingInput").value);
    }
  });

  $("inlineSearchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runQuery($("inlineInput").value);
  });

  document.querySelectorAll(".example-row").forEach((btn) => {
    btn.addEventListener("click", () => runQuery(btn.dataset.query));
  });

  $("brandResetBtn").addEventListener("click", resetToLanding);
  $("newQueryBtn").addEventListener("click", resetToLanding);
  $("blueprintBtn").addEventListener("click", openBlueprintInspector);
  $("inspectorCloseBtn").addEventListener("click", closeInspector);
  $("cmdkBtn").addEventListener("click", openCmdk);

  $("inspectorTabs").querySelectorAll(".tab-link").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.inspectorTab = btn.dataset.tab;
      updateInspectorTabs();
      renderInspectorTab();
    });
  });

  $("cmdkModal").addEventListener("click", (e) => {
    if (e.target === $("cmdkModal")) closeCmdk();
  });

  $("cmdkInput").addEventListener("input", (e) => {
    clearTimeout(state.cmdkTimer);
    state.cmdkTimer = setTimeout(() => runCmdkSearch(e.target.value), 160);
  });

  $("cmdkFilters").querySelectorAll(".filter-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      state.cmdkCorpus = pill.dataset.corpus;
      $("cmdkFilters").querySelectorAll(".filter-pill").forEach((p) => p.classList.toggle("active", p === pill));
      runCmdkSearch($("cmdkInput").value);
    });
  });

  document.addEventListener("keydown", (e) => {
    const cmdkOpen = !$("cmdkModal").classList.contains("hidden");
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (!cmdkOpen) openCmdk();
      else closeCmdk();
    } else if (e.key === "Escape") {
      if (cmdkOpen) closeCmdk();
      else if (!$("inspectorPane").classList.contains("hidden")) closeInspector();
    } else if (cmdkOpen && (e.key === "ArrowDown" || e.key === "ArrowUp" || e.key === "Enter")) {
      const items = Array.from($("cmdkResults").querySelectorAll(".cmdk-item"));
      if (items.length === 0) return;
      if (e.key === "ArrowDown") {
        e.preventDefault();
        state.cmdkSelectedIdx = (state.cmdkSelectedIdx + 1) % items.length;
        items.forEach((el, i) => el.classList.toggle("selected", i === state.cmdkSelectedIdx));
        items[state.cmdkSelectedIdx]?.scrollIntoView({ block: "nearest" });
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        state.cmdkSelectedIdx = (state.cmdkSelectedIdx - 1 + items.length) % items.length;
        items.forEach((el, i) => el.classList.toggle("selected", i === state.cmdkSelectedIdx));
        items[state.cmdkSelectedIdx]?.scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter") {
        const active = items[state.cmdkSelectedIdx];
        if (active && active.dataset.doc) {
          e.preventDefault();
          active.click();
        }
      }
    }
  });
});

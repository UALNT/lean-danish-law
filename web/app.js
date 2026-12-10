/* Retsbevis Frontend — Plain-Language Legal Workbench (Zero Jargon on Surface) */

const state = {
  query: "",
  overrides: {},
  lastResult: null,
  checkedIds: {},
  calcDraft: null,
  inspectorDocId: null,
  inspectorParagraf: "",
  inspectorData: null,
  inspectorTab: "text",
  inspectorMode: "doc", // 'doc' | 'coverage'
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

const CORPUS_LABELS = {
  statute: "Dansk lov",
  eu: "EU-regel",
  bek: "Bekendtgørelse",
  skm_case: "Dansk dom",
  skat_jv: "Skats vejledning",
  fob: "Ombudsmanden",
  admin_ruling: "Afgørelse",
  bill: "Lovforslag",
  extra_danish: "Dansk forskrift",
};

const RULE_CHECK_SUMMARIES = {
  "DanishLaw.Rules.Told": {
    title: "Told, import & speditør-ansvar",
    desc: "Alle 14 centrale regler om fortoldning, skriftlig fuldmagt, ansvar ved udlæg, EU's CO₂-told, skovrydningsregler og sanktioner er indbygget direkte efter gældende lovtekst.",
    checks: [
      "Uden skriftlig fuldmagt hæfter speditøren altid personligt for told og afgifter.",
      "Købere uden for EU kan ikke få fortoldet direkte i eget navn ved almindelig import.",
      "Trævarer kræver gyldig dokumentation mod skovrydning, før de må frigives.",
      "Råstål over bagatelgrænsen (eller for ikke-EU-købere) kræver CO₂-toldregistrering.",
      "Sanktionerede parter eller varer uden tilladelse blokeres automatisk.",
    ],
  },
  "DanishLaw.Rules.Grundloven": {
    title: "Danmarks Riges Grundlov",
    desc: "Grundlovens kernebestemmelser om magtdeling, folkeafstemning, skatteudskrivning ved lov, lighed og fuldstændig erstatning ved ekspropriation er kontrolleret direkte mod lovteksten.",
    checks: [
      "Ingen skat kan pålægges, forandres eller ophæves uden lov fra Folketinget (§ 43).",
      "Skattelove kan ikke sendes til folkeafstemning efter § 42.",
      "Ekspropriation kræver både lovhjemmel, almenvellet og fuldstændig erstatning (§ 73).",
    ],
  },
  "DanishLaw.Rules.Inhabilitet": {
    title: "Inhabilitet i forvaltningen (Forvaltningsloven)",
    desc: "Reglerne om hvornår en politiker eller embedsmand ikke må deltage i en afgørelse er kontrolleret mod Forvaltningslovens §§ 2–6.",
    checks: [
      "Personlig eller familiær interesse gør som udgangspunkt medlemmet inhabilt (§ 3).",
      "Et byrådsmedlem er ikke automatisk inhabilt ved fastsættelse af generelle vederlag (§ 4, stk. 3).",
      "Inhabilitet skal meddeles straks til udvalget eller ledelsen (§ 6).",
    ],
  },
  "DanishLaw.Rules.Straffeloven": {
    title: "Kriminel lavalder & forældelse (Straffeloven)",
    desc: "Reglerne om den kriminelle lavalder (15 år) og forældelsesfrister for strafbare forhold er kontrolleret mod Straffeloven §§ 15 og 93–93 b.",
    checks: [
      "Børn under 15 år kan ikke straffes (§ 15).",
      "Alvorlige forbrydelser med fængsel på livstid (bl.a. manddrab) forældes aldrig (§ 93).",
    ],
  },
};

/* --- Unified Query Execution --- */
async function runQuery(query, overrides = {}, keepOverrides = false) {
  const q = query.trim();
  if (!q) return;

  state.query = q;
  state.overrides = keepOverrides ? { ...state.overrides, ...overrides } : { ...overrides };
  if (!keepOverrides) {
    state.checkedIds = {};
    state.calcDraft = null;
  }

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
      $("statusStrip").innerHTML = `<span class="status-pill is-blocked"><span class="dot dot-red"></span>Kunne ikke slå op</span>`;
      $("answerHeadline").textContent = data.error;
      return;
    }
    state.lastResult = data;
    renderAnswer(data);
  } catch (err) {
    $("statusStrip").innerHTML = `<span class="status-pill is-blocked"><span class="dot dot-red"></span>Forbindelsesfejl</span>`;
    $("answerHeadline").textContent = String(err);
  }
}

function renderAnswer(data) {
  const isDa = data.lang === "da";
  const statusMap = {
    verified: { cls: "is-verified", dot: "dot-green", label: isDa ? "Klar til brug" : "Clear to proceed" },
    caution: { cls: "is-caution", dot: "dot-amber", label: isDa ? "Vær opmærksom" : "Important note" },
    blocked: { cls: "is-blocked", dot: "dot-red", label: isDa ? "Kræver handling før start" : "Action required first" },
  };
  const st = statusMap[data.status] || statusMap.verified;

  const auditBtnHtml = data.auditRecordText
    ? `<button type="button" id="copyAuditBtn" class="copy-audit-btn">${isDa ? "Kopiér kontrolnotat" : "Copy audit record"}</button>`
    : "";

  $("statusStrip").innerHTML = `
    <span class="status-pill ${st.cls}"><span class="dot ${st.dot}"></span>${st.label}</span>
    ${auditBtnHtml}
  `;
  $("copyAuditBtn")?.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(data.auditRecordText || "");
      $("copyAuditBtn").textContent = isDa ? "Kopieret ✓" : "Copied ✓";
      setTimeout(() => {
        if ($("copyAuditBtn")) $("copyAuditBtn").textContent = isDa ? "Kopiér kontrolnotat" : "Copy audit record";
      }, 1800);
    } catch {
      $("copyAuditBtn").textContent = isDa ? "Klar" : "Ready";
    }
  });
  $("inlineInput").placeholder = isDa ? "Stil et nyt eller opfølgende spørgsmål…" : "Ask a follow-up or paste another shipment…";
  document.querySelector(".inline-submit").textContent = isDa ? "Tjek →" : "Check →";

  const headlineEl = $("answerHeadline");
  headlineEl.className = `lead-verdict ${st.cls}`;
  headlineEl.textContent = data.headline || "";

  // Plain-language refinements
  const refs = data.refinements || [];
  const refBox = $("refinementsBox");
  if (refs.length > 0) {
    refBox.classList.remove("hidden");
    $("refinementsTitle").textContent = isDa ? "Tilpas" : "Parameters";
    // Inline Supplier / Party Sanctions Screening right inside the situation card!
    const sanc = data.sanctionsSummary;
    let partyHtml = "";
    if (sanc) {
      const prefill = (sanc.parties && sanc.parties[0]) || "";
      const badgeHtml =
        sanc.state === "hit"
          ? `<span class="party-badge is-hit"><span class="dot dot-red"></span>${isDa ? `${sanc.matchCount} sanktionstræf` : `${sanc.matchCount} sanctions matches`}</span>`
          : sanc.state === "clear"
          ? `<span class="party-badge is-clear"><span class="dot dot-green"></span>${isDa ? "Ingen sanktioner fundet" : "No sanctions hits"}</span>`
          : "";
      partyHtml = `
        <div class="party-check-row">
          <span class="ref-label">${isDa ? "Leverandør" : "Supplier"}</span>
          <form id="inlinePartyForm" class="party-check-form">
            <input
              id="inlinePartyInput"
              class="party-input"
              type="text"
              value="${esc(prefill)}"
              placeholder="${isDa ? "Tjek firmanavn mod EU & USA sanktionslister…" : "Check supplier name against EU & US sanctions…"}"
            />
            <button type="submit" class="party-btn">${isDa ? "Tjek" : "Screen"}</button>
          </form>
          ${badgeHtml}
        </div>`;
    }

    $("refinementsRows").innerHTML =
      refs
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
        .join("") + partyHtml;

    $("refinementsRows").querySelectorAll(".seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const rIdx = Number(btn.dataset.ridx);
        const oIdx = Number(btn.dataset.oidx);
        const patch = refs[rIdx]?.options[oIdx]?.patch || {};
        runQuery(state.query, patch, true);
      });
    });

    $("inlinePartyForm")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const name = ($("inlinePartyInput")?.value || "").trim();
      if (name) {
        runQuery(state.query, { partyName: name }, true);
      } else {
        runQuery(state.query, { partyName: "", parties: [] }, true);
      }
    });
  } else {
    refBox.classList.add("hidden");
  }

  // Sections with inline clickable citations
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

  // Prefilled Interactive Checklist + 1-Click Supplier Email / Broker Brief / CSV
  renderChecklist(data, isDa);

  // Live Editable Tax & Duty Calculation + Expandable Rule Logic & Legal References
  renderCalculationAndLogic(data, isDa);

  // Sources strip (human labels, no raw internal codes!)
  const sources = data.sources || [];
  const srcBlock = $("sourcesBlock");
  if (sources.length > 0) {
    srcBlock.classList.remove("hidden");
    $("sourcesHeading").textContent = isDa ? "Kilder" : "Sources";
    $("sourcesGrid").innerHTML = sources
      .map(
        (s) => `
      <button type="button" class="source-card ${state.inspectorDocId === s.docId ? "active" : ""}" data-doc="${esc(s.docId)}" data-par="${esc(s.paragraf || "")}">
        <div class="source-card-top">
          <span class="source-id">${esc(s.displayRef || "")}</span>
          ${s.verifiedRule ? `<span class="source-lean-tag">${isDa ? "Kontrolleret ✓" : "Verified ✓"}</span>` : ""}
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

/* --- Prefilled Checklist, Ready-to-Send Drafts & CSV Export --- */
function renderChecklist(data, isDa) {
  const items = data.checklist || [];
  const box = $("checklistBlock");
  if (items.length === 0) {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");

  // Initialize default checked states once per item id
  items.forEach((it) => {
    if (state.checkedIds[it.id] === undefined) {
      state.checkedIds[it.id] = Boolean(it.doneByDefault);
    }
  });
  const doneCnt = items.filter((it) => state.checkedIds[it.id]).length;

  box.innerHTML = `
    <div class="action-card-head">
      <span class="kicker">${isDa ? `Forudfyldt tjekliste (${doneCnt}/${items.length})` : `Prefilled checklist (${doneCnt}/${items.length})`}</span>
      <div class="action-btn-group">
        ${data.supplierEmailText ? `<button type="button" id="copySupplierBtn" class="mini-btn">${isDa ? "Kopiér leverandørmail" : "Copy supplier email"}</button>` : ""}
        ${data.brokerBriefText ? `<button type="button" id="copyBrokerBtn" class="mini-btn">${isDa ? "Kopiér speditørinstruks" : "Copy broker brief"}</button>` : ""}
        <button type="button" id="downloadCsvBtn" class="mini-btn">${isDa ? "Download CSV" : "Download CSV"}</button>
      </div>
    </div>
    <div class="checklist-items">
      ${items
        .map((it) => {
          const checked = Boolean(state.checkedIds[it.id]);
          const isBlocker = it.priority === "blocker";
          return `
        <div class="check-row ${checked ? "is-done" : ""} ${isBlocker ? "is-blocker" : ""}">
          <input type="checkbox" class="check-box" data-cid="${esc(it.id)}" ${checked ? "checked" : ""} />
          <div class="check-body">
            <div class="check-top">
              <span class="check-title">${esc(it.title)}</span>
              ${
                it.cite
                  ? `<button type="button" class="cite-pill" data-doc="${esc(it.cite.docId)}" data-par="${esc(it.cite.paragraf || "")}">${esc(it.cite.label)}</button>`
                  : ""
              }
            </div>
            <div class="check-prefill">${esc(it.prefilled)}</div>
          </div>
        </div>`;
        })
        .join("")}
    </div>
  `;

  box.querySelectorAll(".check-box").forEach((cb) => {
    cb.addEventListener("change", () => {
      state.checkedIds[cb.dataset.cid] = cb.checked;
      renderChecklist(data, isDa);
    });
  });

  box.querySelectorAll(".cite-pill").forEach((btn) => {
    btn.addEventListener("click", () => openDocumentInspector(btn.dataset.doc, btn.dataset.par || "", "text"));
  });

  const flashCopy = (btnId, text, defaultLbl) => {
    const el = $(btnId);
    if (!el) return;
    el.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(text);
        el.textContent = isDa ? "Kopieret ✓" : "Copied ✓";
        setTimeout(() => {
          if ($(btnId)) $(btnId).textContent = defaultLbl;
        }, 1800);
      } catch {
        el.textContent = "OK";
      }
    });
  };
  flashCopy("copySupplierBtn", data.supplierEmailText || "", isDa ? "Kopiér leverandørmail" : "Copy supplier email");
  flashCopy("copyBrokerBtn", data.brokerBriefText || "", isDa ? "Kopiér speditørinstruks" : "Copy broker brief");

  $("downloadCsvBtn")?.addEventListener("click", () => {
    const csvEsc = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const rows = [["Status", "Item", "Prefilled Detail", "Priority", "Legal Reference"]];
    items.forEach((it) => {
      rows.push([
        state.checkedIds[it.id] ? "DONE" : "OPEN",
        it.title,
        it.prefilled,
        it.priority,
        it.cite ? `${it.cite.label} (${it.cite.docId})` : "",
      ]);
    });
    const logic = data.ruleLogic || [];
    if (logic.length > 0) {
      rows.push([]);
      rows.push(["Rule", "Input Used", "Outcome", "Level", "Legal Reference"]);
      logic.forEach((r) => rows.push([r.rule, r.inputUsed, r.outcome, r.level, `${r.cite.label} (${r.cite.docId})`]));
    }
    const csv = rows.map((r) => r.map(csvEsc).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "retsbevis-shipment-checklist.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  });
}

/* --- Live Editable Calculation & Full Rule Logic / Legal References Trace --- */
function renderCalculationAndLogic(data, isDa) {
  const calc = data.calculation;
  const logic = data.ruleLogic || [];
  const box = $("calcBlock");
  if (!calc && logic.length === 0) {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");

  if (calc && !state.calcDraft) {
    state.calcDraft = {
      goodsValue: Number(calc.goodsValue || 0),
      freightValue: Number(calc.freightValue || 0),
      dutyRatePct: Number(calc.dutyRatePct || 0),
    };
  }
  // Keep duty/VAT rate aligned if user switched between Import/Export or HS
  const vatPct = calc ? Number(calc.vatRatePct ?? 25) : 25;
  const gVal = state.calcDraft ? state.calcDraft.goodsValue : 0;
  const fVal = state.calcDraft ? state.calcDraft.freightValue : 0;
  const dPct = state.calcDraft ? state.calcDraft.dutyRatePct : 0;

  const fmtEur = (n) => `€${Math.round(n).toLocaleString("en-US")}`;
  const customsVal = Math.max(0, gVal) + Math.max(0, fVal);
  const dutyAmt = customsVal * (Math.max(0, dPct) / 100);
  const vatBase = customsVal + dutyAmt;
  const vatAmt = vatBase * (vatPct / 100);
  const totalTaxes = dutyAmt + vatAmt;

  const amountByKey = {
    customsValue: fmtEur(customsVal),
    duty: `${fmtEur(dutyAmt)} (${dPct}%)`,
    vatBase: fmtEur(vatBase),
    vat: `${fmtEur(vatAmt)} (${vatPct}%)`,
  };

  const calcHtml = calc
    ? `
      <div class="action-card-head">
        <span class="kicker">${isDa ? "Beregningsgrundlag & satser" : "Tax & duty calculation"}</span>
        <span class="mono-meta">${calc.hsCode ? `HS ${esc(calc.hsCode)}` : ""}</span>
      </div>
      <div class="calc-inputs">
        <div class="calc-field">
          <label for="calcGoods">${isDa ? "Varepris (€)" : "Invoice value (€)"}</label>
          <input id="calcGoods" type="number" min="0" step="100" value="${esc(gVal)}" />
        </div>
        <div class="calc-field">
          <label for="calcFreight">${isDa ? "Fragt & forsikring (€)" : "Shipping & insurance (€)"}</label>
          <input id="calcFreight" type="number" min="0" step="50" value="${esc(fVal)}" />
        </div>
        <div class="calc-field">
          <label for="calcDuty">${isDa ? "Toldsats (%)" : "Duty rate (%)"}</label>
          <input id="calcDuty" type="number" min="0" max="100" step="0.1" value="${esc(dPct)}" />
        </div>
      </div>
      <table class="calc-table">
        <tbody>
          ${(calc.steps || [])
            .map(
              (s) => `
            <tr>
              <td>
                <div class="calc-step-name">${esc(s.label)}</div>
                <div class="calc-step-formula">${esc(s.formula)}</div>
              </td>
              <td style="text-align:right;padding-right:10px">
                ${
                  s.cite
                    ? `<button type="button" class="cite-pill" data-doc="${esc(s.cite.docId)}" data-par="${esc(s.cite.paragraf || "")}">${esc(s.cite.label)}</button>`
                    : ""
                }
              </td>
              <td class="calc-amount">${esc(amountByKey[s.key] || "")}</td>
            </tr>`
            )
            .join("")}
          <tr class="calc-total-row">
            <td colspan="2">${isDa ? "Skønnet samlet told & dansk moms (ekskl. speditørgebyr)" : "Estimated total duty & Danish VAT (excl. broker fee)"}</td>
            <td class="calc-amount">${esc(fmtEur(totalTaxes))}</td>
          </tr>
        </tbody>
      </table>`
    : "";

  const logicHtml =
    logic.length > 0
      ? `
      <details class="logic-details">
        <summary class="logic-summary">
          <span>${isDa ? `Vis alle regellogikker & lovreferencer (${logic.length} regler)` : `Show all calculation logic & legal references (${logic.length} rules)`}</span>
          <span class="mono-meta logic-caret">▾</span>
        </summary>
        <div class="logic-list">
          ${logic
            .map(
              (r) => `
            <div class="logic-row">
              <div class="logic-row-top">
                <span class="logic-rule">${esc(r.rule)}</span>
                ${
                  r.cite
                    ? `<button type="button" class="cite-pill" data-doc="${esc(r.cite.docId)}" data-par="${esc(r.cite.paragraf || "")}">${esc(r.cite.label)}</button>`
                    : ""
                }
              </div>
              <div class="logic-meta">
                <span>${esc(r.inputUsed)}</span>
                <span class="logic-outcome is-${esc(r.level || "ok")}">${esc(r.outcome)}</span>
              </div>
            </div>`
            )
            .join("")}
        </div>
      </details>`
      : "";

  box.innerHTML = calcHtml + logicHtml;

  const bindNum = (id, field) => {
    const inp = $(id);
    if (!inp) return;
    inp.addEventListener("input", () => {
      const n = parseFloat(inp.value);
      if (!Number.isNaN(n) && state.calcDraft) {
        state.calcDraft[field] = n;
        // Update amounts smoothly without losing input focus!
        const cVal = Math.max(0, state.calcDraft.goodsValue) + Math.max(0, state.calcDraft.freightValue);
        const dAmt = cVal * (Math.max(0, state.calcDraft.dutyRatePct) / 100);
        const vBase = cVal + dAmt;
        const vAmt = vBase * (vatPct / 100);
        const cells = box.querySelectorAll(".calc-amount");
        if (cells.length >= 5) {
          cells[0].textContent = fmtEur(cVal);
          cells[1].textContent = `${fmtEur(dAmt)} (${state.calcDraft.dutyRatePct}%)`;
          cells[2].textContent = fmtEur(vBase);
          cells[3].textContent = `${fmtEur(vAmt)} (${vatPct}%)`;
          cells[4].textContent = fmtEur(dAmt + vAmt);
        }
      }
    });
  };
  bindNum("calcGoods", "goodsValue");
  bindNum("calcFreight", "freightValue");
  bindNum("calcDuty", "dutyRatePct");

  box.querySelectorAll(".cite-pill").forEach((btn) => {
    btn.addEventListener("click", () => openDocumentInspector(btn.dataset.doc, btn.dataset.par || "", "text"));
  });
}

/* --- Right-Hand Reader, Context & Rule Check Drawer --- */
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
  $("inspectorMeta").textContent = "Henter lovtekst…";
  $("inspectorTitle").textContent = "";
  $("inspectorBody").innerHTML = `<div class="loading-bar"></div>`;
  updateInspectorTabs();

  try {
    const qs = new URLSearchParams({ doc_id: docId });
    if (paragraf) qs.set("paragraf", paragraf);
    const resp = await fetch(`/api/lineage?${qs.toString()}`);
    const data = await resp.json();
    if (data.error) {
      $("inspectorTitle").textContent = "Dokumentet blev ikke fundet";
      $("inspectorBody").innerHTML = `<p class="empty-note">${esc(data.error)}</p>`;
      return;
    }
    state.inspectorData = data;
    const d = data.doc;
    const isValid = d.status === "Valid" || d.status === "In force";
    const statusWord = isValid ? "Gældende" : "Historisk / ændret";
    $("inspectorMeta").innerHTML = `
      <span class="dot ${isValid ? "dot-green" : "dot-amber"}"></span>
      <span>${esc(statusWord)}</span>
      <span>·</span>
      <span>${esc(d.corpusLabel || CORPUS_LABELS[d.corpus] || "Lov")}</span>
      ${d.year ? `<span>· ${esc(d.year)}</span>` : ""}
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
  if (state.inspectorMode === "coverage") return;
  const data = state.inspectorData;
  if (!data) return;
  const body = $("inspectorBody");

  if (state.inspectorTab === "text") {
    const isEu = data.doc?.corpus === "eu" || String(data.doc?.doc_id || "").startsWith("celex:");
    const secLabel = (pid) => (!pid ? "Afsnit" : isEu ? `Artikel ${esc(pid)}` : `§ ${esc(pid)}`);
    let html = "";
    if (data.focusStykker && data.focusStykker.length > 0) {
      html += `
        <div class="focus-provision">
          <div class="prov-num">Fremhævet bestemmelse · ${secLabel(data.focusParagraf)}</div>
          ${data.focusStykker
            .map(
              (s) => `<p class="prov-text"><strong>Stk. ${esc(s.stk_num ?? s.stk ?? 1)}.</strong> ${esc(s.text)}</p>`
            )
            .join("")}
        </div>
        <div class="kicker" style="margin:18px 0 6px">Hele lovteksten</div>`;
    }
    const provs = data.provisions || [];
    if (provs.length === 0) {
      html += `<p class="empty-note">Ingen paragraffer er indekseret for dette dokument.</p>`;
    } else {
      html += provs
        .slice(0, 60)
        .map(
          (p) => `
        <div class="prov-block">
          <div class="prov-num">${secLabel(p.paragraf_id)}${p.stk_num ? ` · stk. ${esc(p.stk_num)}` : ""}${p.repealed ? " · OPHÆVET" : ""}</div>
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
        .map((n) => {
          const id = n.doc_id || n.ruling_doc_id;
          const title = n.popular_title || n.ruling_title || id;
          const yr = n.year || n.ruling_year || "";
          const badge = n.cnt ? `${n.cnt} henv.` : yr ? String(yr) : "";
          return `
        <button type="button" class="lineage-node" data-doc="${esc(id)}">
          <span class="lineage-node-left">
            <span class="lineage-glyph">${glyph}</span>
            <span class="lineage-node-title">${esc(title)}</span>
          </span>
          <span class="lineage-node-meta">${esc(badge)}</span>
        </button>`;
        })
        .join("");
    };

    body.innerHTML = `
      <div class="lineage-group">
        <div class="kicker">Bygger på (EU-regler &amp; hovedlove)</div>
        <div class="lineage-list">${renderNodes(data.above, "↑", "Ingen overordnede love fundet.")}</div>
      </div>

      <div class="lineage-group">
        <div class="kicker">Denne lov</div>
        <div class="lineage-list">
          <div class="lineage-node is-current">
            <span class="lineage-node-left">
              <span class="lineage-glyph">●</span>
              <span class="lineage-node-title">${esc(data.doc.popular_title)}</span>
            </span>
            <span class="lineage-node-meta">Bruges af ${data.inboundCitationCount.toLocaleString("da-DK")} regler</span>
          </div>
        </div>
      </div>

      <div class="lineage-group">
        <div class="kicker">Uddybende bekendtgørelser</div>
        <div class="lineage-list">${renderNodes(data.belowBeks, "↓", "Ingen tilknyttede bekendtgørelser.")}</div>
      </div>

      <div class="lineage-group">
        <div class="kicker">Andre love der henviser hertil</div>
        <div class="lineage-list">${renderNodes(data.belowStatutes, "↓", "Ingen andre love henviser direkte hertil.")}</div>
      </div>

      <div class="lineage-group">
        <div class="kicker">Domme, ombudsmanden &amp; Skats vejledning</div>
        <div class="lineage-list">${renderNodes(data.precedent, "§", "Ingen domme eller afgørelser fundet.")}</div>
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
          <div class="proof-title">Hentet direkte fra officiel lovtekst</div>
          <p class="ans-item-text">
            Teksten, henvisningerne og dommene for denne lov hentes direkte fra Retsinformation.dk, EUR-Lex og danske domstole.
            Selve lovens enkeltregler er endnu ikke lagt ind i det automatiske regeltjek — læs derfor altid den fulde lovtekst i fanen <strong>Lovtekst</strong>.
          </p>
          <p class="ans-item-text" style="margin-top:12px">
            <button type="button" class="cite-pill" id="openFullBpBtn">Se hvilke lovområder der har fuldt regeltjek →</button>
          </p>
        </div>`;
      $("openFullBpBtn")?.addEventListener("click", openCoverageInspector);
      return;
    }

    const summary = RULE_CHECK_SUMMARIES[lp.module] || {
      title: lp.domain || "Automatisk regeltjek",
      desc: "Lovens centrale regler er kontrolleret direkte mod gældende lovtekst på Retsinformation.dk.",
      checks: [],
    };

    const renderTechTheorem = (t) => {
      const name = typeof t === "string" ? t : t.name || "theorem";
      const line = typeof t === "object" && t.line ? `L${t.line}` : "";
      const snip = typeof t === "object" && t.snippet ? t.snippet : "";
      return `
        <details class="theorem-item">
          <summary class="theorem-summary">
            <span class="theorem-name">${esc(name)}</span>
            <span class="theorem-line">${esc(line)} <span class="theorem-caret">▾</span></span>
          </summary>
          ${snip ? `<pre class="theorem-code">${esc(snip)}</pre>` : ""}
        </details>`;
    };

    body.innerHTML = `
      <div class="proof-card">
        <div class="proof-title" style="font-family:var(--font-sans);font-size:15px">${esc(summary.title)}</div>
        ${
          summary.checks.length > 0
            ? `<ul style="margin:10px 0 0;padding-left:18px;color:var(--ink-secondary);font-size:13.5px;line-height:1.65">
                 ${summary.checks.map((c) => `<li style="margin-bottom:4px">${esc(c)}</li>`).join("")}
               </ul>`
            : ""
        }
      </div>

      <details class="proof-card" style="cursor:pointer">
        <summary style="font-size:12.5px;font-weight:500;color:var(--ink-secondary);list-style:none;display:flex;justify-content:space-between;align-items:center">
          <span>Teknisk dokumentation</span>
          <span class="mono-meta">${(lp.theorems || []).length} regler ▾</span>
        </summary>
        <div style="margin-top:14px">
          <div class="kicker">Formelle regelbeviser (${esc(lp.module)})</div>
          <div class="theorem-items">
            ${(lp.theorems || []).map(renderTechTheorem).join("")}
          </div>
          ${
            (lp.anchors || []).length > 0
              ? `<div class="kicker" style="margin-top:16px">Kryptografisk match mod Retsinformation.dk</div>
                 ${(lp.anchors || [])
                   .map(
                     (a) => `
                   <div class="anchor-row">
                     <div><strong>${esc(a.docId)} § ${esc(a.paragraf)}</strong> · ${esc(a.accessionNumber)}</div>
                     <div style="color:var(--green);margin-top:2px">Verificeret fingeraftryk: ${esc((a.rawXmlSha256 || "").slice(0, 24))}…</div>
                   </div>`
                   )
                   .join("")}`
              : ""
          }
        </div>
      </details>
    `;
  }
}

async function openCoverageInspector() {
  state.inspectorMode = "coverage";
  showInspector();
  $("inspectorTabs").classList.add("hidden");
  $("inspectorEliLink").classList.add("hidden");
  $("inspectorMeta").innerHTML = `<span class="dot dot-green"></span><span>Opdateret mod officielle danske &amp; EU-kilder</span>`;
  $("inspectorTitle").textContent = "Hvad der er dækket";
  $("inspectorBody").innerHTML = `<div class="loading-bar"></div>`;

  try {
    const resp = await fetch("/api/stats");
    const st = await resp.json();
    const by = st?.db?.byCorpus || {};
    $("inspectorBody").innerHTML = `
      <p class="ans-item-text" style="margin-bottom:16px">
        Alle svar bygger direkte på officielle lovtekster, EU-forordninger, Skattestyrelsens juridiske vejledning, danske domme og officielle sanktionslister — uden gæt.
      </p>
      <div class="proof-card">
        <div class="kicker">Officielle kilder i arkivet</div>
        <ul style="margin:10px 0 0;padding-left:18px;font-size:13.5px;color:var(--ink-secondary);line-height:1.75">
          <li><strong>${(by.statute || 1545).toLocaleString("da-DK")}</strong> gældende danske love (inkl. Grundloven)</li>
          <li><strong>${(by.bek || 8601).toLocaleString("da-DK")}</strong> bekendtgørelser og anordninger</li>
          <li><strong>${(by.eu || 2874).toLocaleString("da-DK")}</strong> EU-forordninger og direktiver</li>
          <li><strong>${(by.skm_case || 5485).toLocaleString("da-DK")}</strong> danske domme og afgørelser (Højesteret, Landsretter, Byretter m.fl.)</li>
          <li><strong>${(by.skat_jv || 9250).toLocaleString("da-DK")}</strong> afsnit fra Skattestyrelsens Juridiske Vejledning</li>
          <li><strong>${((by.fob || 2551) + (by.admin_ruling || 10000)).toLocaleString("da-DK")}</strong> ombudsmandsudtalelser og nævnsafgørelser</li>
          <li><strong>50.859</strong> poster fra EU's og USA's officielle sanktionslister</li>
        </ul>
      </div>
      <div class="proof-card">
        <div class="kicker">Områder med fuldt automatisk regeltjek</div>
        <ul style="margin:10px 0 0;padding-left:18px;font-size:13.5px;color:var(--ink-secondary);line-height:1.75">
          <li><strong>Told, import &amp; speditør-ansvar</strong> (Toldloven, EU's toldregler, CO₂-told, skovrydningsregler, importmoms &amp; sanktioner)</li>
          <li><strong>Skatteforslag &amp; statsstøtte</strong> (Grundloven, EU-statsstøtte, moms &amp; minimumsbeskatning)</li>
          <li><strong>Grundloven</strong> (magtdeling, folkeafstemning, skat &amp; ekspropriation)</li>
          <li><strong>Inhabilitet i forvaltningen</strong> (Forvaltningsloven §§ 2–6)</li>
          <li><strong>Kriminel lavalder &amp; forældelse</strong> (Straffeloven §§ 15 &amp; 93)</li>
        </ul>
      </div>
    `;
  } catch (err) {
    $("inspectorBody").innerHTML = `<p class="empty-note">${esc(err)}</p>`;
  }
}

/* --- Command Palette (⌘K) --- */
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
    { doc_id: "lta:2022:29", title: "Toldloven", tag: "Dansk lov · Fuldt regeltjek" },
    { doc_id: "lta:2024:209", title: "Momsloven", tag: "Dansk lov" },
    { doc_id: "lta:1953:169", title: "Danmarks Riges Grundlov", tag: "Grundloven · Fuldt regeltjek" },
    { doc_id: "lta:2014:433", title: "Forvaltningsloven (Inhabilitet)", tag: "Dansk lov · Fuldt regeltjek" },
    { doc_id: "celex:32013R0952", title: "EU's toldregler (EU-toldkodeksen)", tag: "EU-forordning" },
    { doc_id: "celex:32023R0956", title: "EU's CO₂-toldregler (CBAM)", tag: "EU-forordning" },
  ];
  state.cmdkSelectedIdx = 0;
  $("cmdkResults").innerHTML = quick
    .map(
      (q, idx) => `
    <button type="button" class="cmdk-item ${idx === 0 ? "selected" : ""}" data-doc="${esc(q.doc_id)}">
      <div class="cmdk-item-top">
        <span>${esc(q.title)}</span>
        <span class="mono-meta">${esc(q.tag)}</span>
      </div>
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
      resEl.innerHTML = `<div class="empty-note">Ingen træffere på EU's og USA's officielle sanktionslister for "${esc(query)}".</div>`;
      return;
    }
    const banner = `
      <div class="sanctions-alert-banner">
        <span><span class="dot dot-red" style="margin-right:6px"></span>Advarsel · ${d.matchCount} match på sanktionslister (${d.euFsfMatches ?? 0} EU · ${d.ofacSdnMatches ?? 0} USA)</span>
        <span class="mono-meta" style="color:var(--red)">Viser top ${hits.length}</span>
      </div>`;
    resEl.innerHTML =
      banner +
      hits
        .map((h, idx) => {
          const listLabel = h.list === "US_OFAC_SDN" ? "USA's sanktionsliste" : "EU's sanktionsliste";
          return `
      <div class="cmdk-item ${idx === 0 ? "selected" : ""}">
        <div class="cmdk-item-top">
          <span><span class="dot dot-red" style="margin-right:6px"></span>${esc(h.name)}</span>
          <span class="mono-meta">${esc(listLabel)}</span>
        </div>
        <div class="cmdk-item-snip">${esc(h.regulation || h.program || "")}</div>
      </div>`;
        })
        .join("");
    return;
  }

  const qs = new URLSearchParams({ q: query, limit: "12" });
  if (state.cmdkCorpus) qs.set("corpus", state.cmdkCorpus);
  const resp = await fetch(`/api/search?${qs.toString()}`);
  const d = await resp.json();
  const hits = d.results || [];
  if (hits.length === 0) {
    resEl.innerHTML = `<div class="empty-note">Ingen love eller domme matchede "${esc(query)}".</div>`;
    return;
  }
  state.cmdkSelectedIdx = 0;
  resEl.innerHTML = hits
    .map((h, idx) => {
      const tag = CORPUS_LABELS[h.corpus] || "Lov";
      const par = h.paragraf_id ? (h.corpus === "eu" ? ` · Art. ${h.paragraf_id}` : ` · § ${h.paragraf_id}`) : "";
      return `
    <button type="button" class="cmdk-item ${idx === 0 ? "selected" : ""}" data-doc="${esc(h.doc_id)}" data-par="${esc(h.paragraf_id || "")}">
      <div class="cmdk-item-top">
        <span>${esc(h.title)}</span>
        <span class="mono-meta">${esc(tag)}${esc(par)}</span>
      </div>
      <div class="cmdk-item-snip">${esc(h.snippet || "")}</div>
    </button>`;
    })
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
  $("blueprintBtn")?.addEventListener("click", openCoverageInspector);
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

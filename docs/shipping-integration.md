# Shipping, Customs & Trade Compliance Integration Guide (`Retsbevis`)

Deterministic EU + Danish customs compliance engine designed for freight forwarders (*speditører*), customs brokers, TMS/ERP pipelines (CargoWise, Descartes, SAP, Dynamics, n8n), and AI agents (Claude, ChatGPT, Cursor, Antigravity).

Every decision combines:
- **Pure-kernel Lean 4 customs & trade logic** (`DanishLaw/Rules/Told.lean` — all 14 speditør-repræsentation corners, 12 universal theorems, live SHA-256 anchored to *Toldloven* `lta:2022:29`)
- **Official Sanctions Screening** (`50,859` EU Financial Sanctions File + US Treasury OFAC SDN records, SHA-256 stamped)
- **Live Destination Tariffs & HS Triggers** (UK Gov Trade Tariff API v2, USITC HTS REST API, EU Access2Markets, CBAM Annex I + Art. 2a 50-tonne exemption, EUDR wood/coffee/cocoa Annex I)
- **54,706 Official Legal Documents** (Danish statutes, BEKs, consolidated EU CELEX acts, 9,250 sections of *Den Juridiske Vejledning 2026-2*, and 5,485 Danish `SKM` court/tribunal rulings)

---

## Option 1: REST API for TMS / ERP / CargoWise (`POST /api/v1/shipment/check`)

Start the server:
```bash
.venv-mlx/bin/python tools/web_server.py --host 127.0.0.1 --port 8765
```

### A. Structured Shipment Check (returns `AUTO_CLEAR` | `BLOCKED` | `NEEDS_CLARIFICATION`)
```bash
curl -s -X POST http://127.0.0.1:8765/api/v1/shipment/check \
  -H "Content-Type: application/json" \
  -d '{
    "intendedMode": "direct",
    "clientCountry": "US",
    "hsCode": "7208100000",
    "parties": ["Midwest Metals Inc"]
  }' | python3 -m json.tool
```

### B. Raw Shipment Email / POA Triage (unstructured text → Lean 4 + Sanctions)
```bash
curl -s -X POST http://127.0.0.1:8765/api/v1/shipment/check \
  -H "Content-Type: application/json" \
  -d '{
    "document_text": "Shipper: Gazprom Export. Importer: Aarhus Valves ApS (Denmark). Direct representation, signed POA, declared in submission, HS 84818000."
  }' | python3 -m json.tool
```

---

## Option 2: Agent-to-Agent MCP Server (Claude Desktop / Cursor / Antigravity)

Add to your MCP client config (`stdio` transport, 13 read-only proof-carrying tools):
```json
{
  "mcpServers": {
    "retsbevis-trade": {
      "command": "python3",
      "args": ["/Users/uffealler/.gemini/antigravity/scratch/lean-danish-law/tools/mcp_server.py"]
    }
  }
}
```
Or expose Streamable HTTP for remote connectors:
```bash
python3 tools/mcp_server.py --http --host 127.0.0.1 --port 8766
```

### Primary A2A Tools
1. **`assess_customs_case`** — Structured shipment check + counterfactual `missingCriticalFacts` (tells the calling agent exactly which omitted facts flip the verdict) + clean `out_of_scope` abstention outside DK/EU.
2. **`triage_customs_document`** — Unstructured shipment email / POA / invoice → `AUTO_CLEAR` vs. `ESCALATE_BLOCKED` vs. `ESCALATE_NEEDS_CLARIFICATION`.
3. **`research_danish_law`** — 4-hop legal researcher & Context Firewall (`74%` context compression, `100%` SQLite-verified citations across all 54,706 docs).
4. **`screen_sanctions`** & **`lookup_destination_tariff`** — Direct EU FSF/OFAC SDN screening and live UK/US/EU destination tariff lookups.

---

## Expanding Beyond Denmark (EU-27 Modular Architecture)
~85% of customs & trade compliance lives in the shared **EU Core** (`celex:32013R0952` EUTK, `celex:32023R0956` CBAM, `celex:32023R1115` EUDR, `celex:32021R0821` Dual-Use, `celex:32014R0833` Sanctions, `EU FSF`). Adding **Sweden (`SE`)**, **Germany (`DE`)**, or **the Netherlands (`NL`)** only requires snapping in the thin national customs act & national case-law pack on top of the exact same EU core.

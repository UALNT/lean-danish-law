#!/usr/bin/env python3
"""Pakke 1: Verifiable Legal Logic & Live Regulatory Grounding MCP Server (`lean-danish-law`).

Zero-dependency standards-compliant Model Context Protocol (MCP 2025-03-26, JSON-RPC 2.0) server
supporting BOTH:
  - `stdio` transport (default — plug straight into Claude Desktop, Claude Code, Cursor, Antigravity)
  - Streamable HTTP transport (`--http --host 127.0.0.1 --port 8766` — ready for OpenAI/Anthropic
    connectors & `registry.modelcontextprotocol.io`)

Architecture is jurisdiction-modular (`EU` Core + pluggable national packs starting with `DK`).
Every tool carries `readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`
annotations and attaches verifiable provenance (ELI URLs, SHA-256 digests, Lean 4 kernel status).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from a2a_specialist import assess_customs_case  # noqa: E402
from law_db import LawQueryEngine  # noqa: E402
from legal_researcher import research_danish_law, triage_customs_document  # noqa: E402
from trade_intel import lookup_destination_tariff, screen_sanctions  # noqa: E402
from web_server import build_doc_graph, build_proven_blueprint  # noqa: E402

SERVER_INFO = {
    "name": "lean-danish-law-mcp",
    "version": "1.0.0",
    "title": "Verifiable EU & Danish Legal Logic MCP (Text + Citation Graph + Pure-Kernel Lean 4)",
    "jurisdictions": ["EU", "DK"],
}
PROTOCOL_VERSION = "2025-03-26"

READONLY_LOCAL_ANNOTATIONS = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
READONLY_LIVE_ANNOTATIONS = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "assess_customs_case",
        "description": "RECOMMENDED Agent-to-Agent (A2A) composite customs & trade specialist. Accepts partial shipment/party facts from a calling agent (ISO-2 clientCountry, HS code, party names, representation flags), auto-enriches EU27/CBAM/EUDR triggers, runs pure-kernel Lean 4 (`DanishLaw.Rules.Told`, all 14 corners), performs counterfactual Lean 4 sensitivity analysis to report exact `missingCriticalFacts` that flip the verdict, screens EU FSF + US OFAC SDN sanctions, checks destination tariffs, attaches DB-verified Danish SKM court rulings + Den Juridiske Vejledning 2026-2, and cleanly abstains (`status: out_of_scope`) outside DK/EU jurisdiction.",
        "annotations": READONLY_LIVE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "jurisdiction": {"type": "string", "description": "Target legal jurisdiction (supported: DK, EU, DK/EU). Non-DK/EU requests abstain cleanly.", "default": "DK/EU"},
                "domain": {"type": "string", "description": "Optional domain check (e.g. customs, export, sanctions, cbam, eudr)"},
                "intendedMode": {"type": "string", "enum": ["direct", "indirect"], "description": "Omit if unknown — specialist will evaluate both modes and flag the difference"},
                "clientCountry": {"type": "string", "description": "ISO-2 country code where the client/importer is legally established (e.g. DK, DE, US, GB, NO, CH, CN)"},
                "destinationCountry": {"type": "string", "description": "Optional ISO-2 export destination country code (e.g. GB, US, NO) for live tariff lookup"},
                "hsCode": {"type": "string", "description": "Optional 4-to-10 digit HS/CN commodity code for automatic CBAM/EUDR & tariff checks"},
                "parties": {"type": "array", "items": {"type": "string"}, "description": "Legal names of shipper, consignee, or client for EU FSF + OFAC SDN screening"},
                "hasSanctionsLicense": {"type": "boolean", "default": False},
                "liveTariffLookup": {"type": "boolean", "default": True, "description": "Set false for strictly offline evaluation"},
                "procedure": {"type": "string", "enum": ["importFreeCirculation", "exportProcedure", "transitT1", "temporaryAdmission", "occasionalDeclaration", "inwardProcessingNoDrawback", "customsWarehouse"]},
                "phase": {"type": "string", "enum": ["preDeclarationCarrier", "temporaryStorageFacility", "declared", "postRelease"]},
                "declaredRepInSubmission": {"type": "boolean"},
                "hasValidPowerOfAttorney": {"type": "boolean"},
                "isSubAgent": {"type": "boolean"},
                "masterPoaAllowsSubstitution": {"type": "boolean"},
                "clientEstablishedInEU": {"type": "boolean"},
                "incorrectDataProvided": {"type": "boolean"},
                "forwarderKnewOrShouldHaveKnown": {"type": "boolean"},
                "coDebtorGrantedRemission": {"type": "boolean"},
                "lateDeclaration": {"type": "boolean"},
                "grossNegligenceOrIntent": {"type": "boolean"},
                "clientHasDanishVatRegistration": {"type": "boolean"},
                "forwarderActsAsFiscalVatRep": {"type": "boolean"},
                "usesForwarderCustomsCreditOrGuarantee": {"type": "boolean"},
                "isT1TransitPrincipal": {"type": "boolean"},
                "usesForwarderEIDRAuthorization": {"type": "boolean"},
                "listedAsCustomsExporterForNonEUClient": {"type": "boolean"},
                "cbamCoveredGoods": {"type": "boolean"},
                "forwarderIsAuthorizedCBAMDeclarant": {"type": "boolean"},
                "ecommerceLowValueUnder150Eur": {"type": "boolean"},
                "hasValidIOSSNumber": {"type": "boolean"},
                "usesSpecialArrangementsCourier": {"type": "boolean"},
                "eudrCoveredGoods": {"type": "boolean"},
                "hasValidEudrDdsReference": {"type": "boolean"},
                "dualUseOrSanctionedWithoutLicense": {"type": "boolean"},
                "hasWrittenNSABAndIndemnity": {"type": "boolean"},
            },
        },
    },
    {
        "name": "research_danish_law",
        "description": "Behind-the-MCP 4-hop legal researcher & Context Firewall across all 54,706 official Danish & EU documents (statutes, BEKs, EU CELEX, 5,485 SKM court rulings, 9,250 Den Juridiske Vejledning 2026-2 sections). Expands Danish legal unknown-unknowns, traverses the citation graph (statute -> delegated BEKs -> linked EU acts -> SKM precedent), reads the large raw binder locally (with optional compact 1.5B MLX distillation), and returns a tightly compressed, 100% SQLite-verified brief to the calling frontier agent.",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "Legal research question in Danish or English"},
                "focus_corpus": {"type": "string", "description": "Optional corpus filter (statute, bek, eu, skm_case, skat_jv, fob, bill)"},
                "max_sources": {"type": "integer", "minimum": 2, "maximum": 8, "default": 5},
                "use_local_llm": {"type": "boolean", "default": False, "description": "Enable local 1.5B MLX LoRA query expansion & brief distillation (requires Apple Silicon MLX runtime)"},
            },
            "required": ["question"],
        },
    },
    {
        "name": "triage_customs_document",
        "description": "On-prem bulk shipment/POA/invoice document triage -> pure-kernel Lean 4 (`DanishLaw.Rules.Told`) + EU FSF/OFAC SDN screening. Extracts structured customs facts locally (deterministic + optional 1.5B MLX refinement) and returns `AUTO_CLEAR`, `ESCALATE_BLOCKED`, or `ESCALATE_NEEDS_CLARIFICATION` so routine shipments clear locally at ~$0 and only edge cases escalate to frontier agents.",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_text": {"type": "string", "description": "Raw unstructured shipment email, POA excerpt, commercial invoice, or broker note"},
                "use_local_llm": {"type": "boolean", "default": False, "description": "Enable local 1.5B MLX extraction fallback for ambiguous fields"},
                "live_tariff_lookup": {"type": "boolean", "default": False},
            },
            "required": ["document_text"],
        },
    },
    {
        "name": "search_law",
        "description": "BM25 full-text search across 50,000+ official EU & Danish legal documents (statutes, BEKs, consolidated EU CELEX acts, Skatteministeriet Den Juridiske Vejledning 2026-2, Danish SKM court judgments, FOB Ombudsman rulings, administrative rulings & Folketinget bills). Supports bilingual English/Danish legal queries.",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Legal query in Danish or English"},
                "corpus": {
                    "type": "string",
                    "description": "Optional corpus filter: statute, bek, eu, skat_jv, skm_case, extra_danish, fob, admin_ruling, bill",
                },
                "jurisdiction": {"type": "string", "enum": ["ALL", "EU", "DK"], "default": "ALL"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 8},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_provision",
        "description": "Fetch exact verbatim text, in-force status, amendment count, and official ELI URI of a specific Danish § or EU Article. Resolves popular names like 'grundloven', 'straffeloven', 'toldloven', 'gdpr', 'crr'.",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Canonical ID (e.g. lta:2022:29, celex:32013R0952) or popular name (e.g. toldloven, gdpr)"},
                "paragraf": {"type": "string", "description": "Paragraph or EU Article number (e.g. '39', '18', '73')"},
                "stk": {"type": "integer", "description": "Optional subsection number"},
            },
            "required": ["doc_id", "paragraf"],
        },
    },
    {
        "name": "what_breaks_if_repealed",
        "description": "Compute exact live citation-graph blast radius if a Danish § or EU Article is repealed or amended: broken inbound citations across statutes & BEKs plus delegated executive orders.",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string"},
                "paragraf": {"type": "string"},
                "stk": {"type": "integer"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 15},
            },
            "required": ["doc_id", "paragraf"],
        },
    },
    {
        "name": "get_precedent",
        "description": "Retrieve Danish Supreme/High Court SKM judgments, Ombudsman (FOB) rulings, administrative rulings, and Skatteministeriet Den Juridiske Vejledning 2026-2 sections interpreting a specific statute or §.",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string"},
                "paragraf": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 25, "default": 10},
            },
            "required": ["doc_id"],
        },
    },
    {
        "name": "lookup_definition",
        "description": "Look up formal statutory & regulatory legal definitions (F2 database: 10,828 formal Danish definitions across statutes and executive orders).",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "term": {"type": "string", "description": "Danish legal term (e.g. personoplysninger, forbruger, virksomhed)"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 10},
            },
            "required": ["term"],
        },
    },
    {
        "name": "get_legal_graph",
        "description": "Traverse the 5-tier multi-hop EU & Danish legal hierarchy graph around any document (Tier 0 Constitutional/Treaties -> Tier 1 EU CELEX -> Tier 2 Danish Statutes -> Tier 3 BEKs -> Tier 4 Court/Ombudsman Precedent).",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string"},
                "depth": {"type": "integer", "minimum": 1, "maximum": 3, "default": 2},
                "limit": {"type": "integer", "minimum": 10, "maximum": 90, "default": 50},
            },
            "required": ["doc_id"],
        },
    },
    {
        "name": "run_lean_customs_rep",
        "description": "Deterministic pure-kernel Lean 4 verifier (DanishLaw.Rules.Told — 12 proved theorems, live SHA-256 anchored to Toldloven) evaluating all 14 legal corners of customs representation / speditør-repræsentation: EUTK art. 15/18/19/51/77–84/103/170/182, sub-agent substitution, CBAM 2026, EUDR, IOSS/H7, fiscal VAT rep (Momsloven §§ 46–47), Toldloven §§ 30a/39/81, Dual-Use & EU Sanctions.",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "description": {"type": "string"},
                "intendedMode": {"type": "string", "enum": ["direct", "indirect"], "default": "direct"},
                "declaredRepInSubmission": {"type": "boolean", "default": True},
                "hasValidPowerOfAttorney": {"type": "boolean", "default": True},
                "isSubAgent": {"type": "boolean", "default": False},
                "masterPoaAllowsSubstitution": {"type": "boolean", "default": False},
                "clientEstablishedInEU": {"type": "boolean", "default": True},
                "forwarderEstablishedInEU": {"type": "boolean", "default": True},
                "forwarderHasAEOC": {"type": "boolean", "default": False},
                "operatingInOtherMemberState": {"type": "boolean", "default": False},
                "procedure": {
                    "type": "string",
                    "enum": ["importFreeCirculation", "exportProcedure", "transitT1", "temporaryAdmission", "occasionalDeclaration", "inwardProcessingNoDrawback", "customsWarehouse"],
                    "default": "importFreeCirculation",
                },
                "phase": {
                    "type": "string",
                    "enum": ["preDeclarationCarrier", "temporaryStorageFacility", "declared", "postRelease"],
                    "default": "declared",
                },
                "incorrectDataProvided": {"type": "boolean", "default": False},
                "forwarderKnewOrShouldHaveKnown": {"type": "boolean", "default": False},
                "nonComplianceEvent": {"type": "boolean", "default": False},
                "coDebtorGrantedRemission": {"type": "boolean", "default": False},
                "lateDeclaration": {"type": "boolean", "default": False},
                "grossNegligenceOrIntent": {"type": "boolean", "default": False},
                "nonEUCountryHasMutualAssistance": {"type": "boolean", "default": False},
                "clientHasDanishVatRegistration": {"type": "boolean", "default": True},
                "forwarderActsAsFiscalVatRep": {"type": "boolean", "default": False},
                "usesForwarderCustomsCreditOrGuarantee": {"type": "boolean", "default": False},
                "isT1TransitPrincipal": {"type": "boolean", "default": False},
                "usesForwarderEIDRAuthorization": {"type": "boolean", "default": False},
                "listedAsCustomsExporterForNonEUClient": {"type": "boolean", "default": False},
                "cbamCoveredGoods": {"type": "boolean", "default": False},
                "forwarderIsAuthorizedCBAMDeclarant": {"type": "boolean", "default": False},
                "ecommerceLowValueUnder150Eur": {"type": "boolean", "default": False},
                "hasValidIOSSNumber": {"type": "boolean", "default": False},
                "usesSpecialArrangementsCourier": {"type": "boolean", "default": False},
                "eudrCoveredGoods": {"type": "boolean", "default": False},
                "hasValidEudrDdsReference": {"type": "boolean", "default": False},
                "dualUseOrSanctionedWithoutLicense": {"type": "boolean", "default": False},
                "hasWrittenNSABAndIndemnity": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "run_lean_tax_thesis",
        "description": "Deterministic pure-kernel Lean 4 tax policy verifier checking Danish Grundloven §§ 3/43/70, ECHR Art. 14, TFEU Art. 107/108 State Aid, Fundamental Freedoms, EU Pillar Two (15%), VAT Directive Annex III, and Energy Tax floors.",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "description": {"type": "string"},
                "taxKind": {"type": "string", "enum": ["corporateIncome", "personalIncome", "vat", "energyExcise", "property", "capitalGains", "payrollAmBidrag"]},
                "proposedRatePct": {"type": "integer", "minimum": 0, "maximum": 100},
                "enactedByStatute": {"type": "boolean", "default": True},
                "targetGroup": {
                    "type": "string",
                    "enum": ["allTaxpayers", "specificSector", "specificRegion", "smallEnterprises", "nationalityOrResidency", "religionOrDescent", "individualNamedEntity"],
                    "default": "allTaxpayers",
                },
                "affectsLargeMultinationalsOver750mEur": {"type": "boolean", "default": False},
                "cappedUnderDeMinimis300kEur": {"type": "boolean", "default": False},
                "structuredUnderGBER": {"type": "boolean", "default": False},
                "notifiedToEUCommissionBeforeEntry": {"type": "boolean", "default": False},
                "vatAnnexIIICategory": {"type": "boolean", "default": False},
            },
            "required": ["taxKind", "proposedRatePct"],
        },
    },
    {
        "name": "screen_sanctions",
        "description": "Deterministic screening against locally cached, SHA-256-stamped official European Commission Financial Sanctions File (EU FSF) and US Treasury OFAC SDN lists.",
        "annotations": READONLY_LOCAL_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Company, vessel, or individual name to screen"},
                "country": {"type": "string", "description": "Optional ISO2 country filter (e.g. RU, BY, IR)"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 12},
            },
            "required": ["query"],
        },
    },
    {
        "name": "lookup_destination_tariff",
        "description": "Live export-destination tariff & HS-code compliance lookup: queries official UK Gov Trade Tariff API v2 (GB), USITC HTS REST API (US), and builds EU Access2Markets/TARIC links for 120+ destinations alongside automatic CBAM & EUDR HS-chapter flags.",
        "annotations": READONLY_LIVE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "hs_code": {"type": "string", "description": "4-to-10 digit HS/CN/TARIC code (e.g. '7208100000' or '7208.10')"},
                "destination": {"type": "string", "description": "ISO2 destination country code (e.g. GB, US, NO, CH, CN)", "default": "GB"},
            },
            "required": ["hs_code"],
        },
    },
]


def execute_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    t0 = time.time()
    eng = LawQueryEngine()
    try:
        if name == "assess_customs_case":
            allow_live = bool(args.get("liveTariffLookup", True))
            data = assess_customs_case(eng, args, allow_live_tariff=allow_live)
            return {"tool": name, **data}
        if name == "research_danish_law":
            data = research_danish_law(
                eng,
                question=str(args.get("question", "")),
                focus_corpus=args.get("focus_corpus"),
                max_sources=int(args.get("max_sources", 5)),
                use_local_llm=bool(args.get("use_local_llm", False)),
            )
            return {"tool": name, **data}
        if name == "triage_customs_document":
            data = triage_customs_document(
                eng,
                document_text=str(args.get("document_text", "")),
                use_local_llm=bool(args.get("use_local_llm", False)),
                allow_live_tariff=bool(args.get("live_tariff_lookup", False)),
            )
            return {"tool": name, **data}
        if name == "search_law":
            corpus = args.get("corpus")
            jur = str(args.get("jurisdiction", "ALL")).upper()
            if not corpus and jur == "EU":
                corpus = "eu"
            data = eng.search_law(str(args.get("query", "")), corpus=corpus, limit=int(args.get("limit", 8)))
            return {"tool": name, "jurisdiction": jur, "elapsedMs": int((time.time() - t0) * 1000), "results": data}
        if name == "get_provision":
            stk = args.get("stk")
            data = eng.get_provision(str(args.get("doc_id", "")), str(args.get("paragraf", "")), stk=int(stk) if stk is not None else None)
            return {"tool": name, "elapsedMs": int((time.time() - t0) * 1000), "result": data}
        if name == "what_breaks_if_repealed":
            stk = args.get("stk")
            data = eng.what_breaks_if_repealed(
                str(args.get("doc_id", "")), str(args.get("paragraf", "")),
                stk=int(stk) if stk is not None else None, limit=int(args.get("limit", 15)),
            )
            return {"tool": name, "elapsedMs": int((time.time() - t0) * 1000), "result": data}
        if name == "get_precedent":
            data = eng.get_precedent(str(args.get("doc_id", "")), args.get("paragraf"), limit=int(args.get("limit", 10)))
            return {"tool": name, "elapsedMs": int((time.time() - t0) * 1000), "results": data}
        if name == "lookup_definition":
            data = eng.lookup_definition(str(args.get("term", "")), limit=int(args.get("limit", 10)))
            return {"tool": name, "elapsedMs": int((time.time() - t0) * 1000), "results": data}
        if name == "get_legal_graph":
            data = build_doc_graph(eng, str(args.get("doc_id", "lta:2022:29")), depth=int(args.get("depth", 2)), limit=int(args.get("limit", 50)))
            return {"tool": name, "elapsedMs": int((time.time() - t0) * 1000), "result": data}
        if name == "run_lean_customs_rep":
            data = eng.run_lean_customs_rep(args)
            return {
                "tool": name,
                "provenance": {
                    "leanModule": "DanishLaw.Rules.Told",
                    "pureKernel": True,
                    "anchoredStatute": "lta:2022:29 (Toldloven §§ 30a, 39, 81 · SHA-256 live-verified)",
                    "euBasis": ["celex:32013R0952", "celex:32015R2446", "celex:32023R0956", "celex:32023R1115", "celex:32021R0821", "celex:32014R0833"],
                },
                "elapsedMs": int((time.time() - t0) * 1000),
                "result": data,
            }
        if name == "run_lean_tax_thesis":
            data = eng.run_lean_tax_thesis(args)
            return {
                "tool": name,
                "provenance": {
                    "leanModule": "DanishLaw.Policy.ThesisTester",
                    "pureKernel": True,
                    "anchoredConstitution": "lta:1953:169 (Grundloven §§ 3, 42, 43, 70, 73 · SHA-256 live-verified)",
                },
                "elapsedMs": int((time.time() - t0) * 1000),
                "result": data,
            }
        if name == "screen_sanctions":
            data = screen_sanctions(str(args.get("query", "")), country=args.get("country"), limit=int(args.get("limit", 12)))
            return {"tool": name, "elapsedMs": int((time.time() - t0) * 1000), "result": data}
        if name == "lookup_destination_tariff":
            data = lookup_destination_tariff(str(args.get("hs_code", "")), str(args.get("destination", "GB")))
            return {"tool": name, "elapsedMs": int((time.time() - t0) * 1000), "result": data}
        return {"error": f"Unknown tool: {name}"}
    finally:
        eng.close()


def handle_jsonrpc(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Process one MCP JSON-RPC 2.0 request. Returns None for notifications (no `id`)."""
    rid = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}

    if method == "notifications/initialized" or (rid is None and str(method).startswith("notifications/")):
        return None

    def ok(result: Any) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    def err(code: int, message: str) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}

    if method == "initialize":
        return ok({
            "protocolVersion": PROTOCOL_VERSION,
            "serverInfo": SERVER_INFO,
            "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False}},
            "instructions": (
                "Verifiable EU & Danish Legal Logic Specialist MCP (Agent-to-Agent contract). "
                "1) For structured customs/speditør/CBAM/EUDR/sanctions cases, call `assess_customs_case` (Lean 4 + counterfactual missing-facts + SKM/JV). "
                "2) For broad legal questions across the 54,706-doc Danish/EU archive, call `research_danish_law` (4-hop graph researcher & Context Firewall). "
                "3) For raw unstructured shipment/POA texts, call `triage_customs_document` (on-prem AUTO_CLEAR vs ESCALATE_* triage)."
            ),
        })

    if method == "ping":
        return ok({})

    if method == "tools/list":
        return ok({"tools": TOOLS})

    if method == "resources/list":
        return ok({
            "resources": [
                {
                    "uri": "lean://danish-law/blueprint",
                    "name": "Pure-Kernel Lean 4 Proof Blueprint & Live SHA-256 Anchors",
                    "mimeType": "application/json",
                }
            ]
        })

    if method == "resources/read":
        uri = params.get("uri")
        if uri == "lean://danish-law/blueprint":
            bp = build_proven_blueprint()
            return ok({"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(bp, ensure_ascii=False)}]})
        return err(-32602, f"Unknown resource URI: {uri}")

    if method == "tools/call":
        tname = params.get("name")
        targs = params.get("arguments") or {}
        if not isinstance(tname, str) or not isinstance(targs, dict):
            return err(-32602, "Invalid tool call params")
        try:
            payload = execute_tool(tname, targs)
            is_err = "error" in payload
            return ok({
                "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                "structuredContent": payload,
                "isError": is_err,
            })
        except Exception as exc:
            return ok({"content": [{"type": "text", "text": f"Tool error: {exc}"}], "isError": True})

    return err(-32601, f"Method not found: {method}")


def run_stdio() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_jsonrpc(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


def run_http(host: str, port: int) -> int:
    class MCPHTTPHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write(f"[mcp-http] {self.address_string()} - {fmt % args}\n")

        def _send_json(self, payload: Any, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, Mcp-Session-Id")
            self.end_headers()

        def do_GET(self) -> None:
            if self.path in ("/", "/health"):
                self._send_json({"status": "ok", "server": SERVER_INFO, "protocol": PROTOCOL_VERSION, "tools": [t["name"] for t in TOOLS]})
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            if self.path not in ("/mcp", "/"):
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            n = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(n) if n > 0 else b"{}"
            try:
                req = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                self._send_json({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}, status=400)
                return
            resp = handle_jsonrpc(req)
            if resp is None:
                self.send_response(202)
                self.end_headers()
                return
            self._send_json(resp)

    srv = ThreadingHTTPServer((host, port), MCPHTTPHandler)
    print(f"[mcp] Streamable HTTP MCP server listening on http://{host}:{port}/mcp ({len(TOOLS)} tools)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="lean-danish-law Verifiable Legal Logic MCP Server (stdio & Streamable HTTP)")
    ap.add_argument("--http", action="store_true", help="Serve Streamable HTTP on /mcp instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8766)
    args = ap.parse_args()
    return run_http(args.host, args.port) if args.http else run_stdio()


if __name__ == "__main__":
    raise SystemExit(main())

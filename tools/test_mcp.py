#!/usr/bin/env python3
"""Integration tests for the `lean-danish-law` MCP Server (JSON-RPC 2.0 over stdio)."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MCP_SCRIPT = ROOT / "tools" / "mcp_server.py"
DB_PATH = ROOT / "data" / "danish_law.sqlite"
LEAN_EXE = ROOT / ".lake" / "build" / "bin" / "danish-law"


class TestMCPServerProtocol(unittest.TestCase):
    def _send_stdio(self, messages: list[dict]) -> list[dict]:
        inp = "\n".join(json.dumps(m) for m in messages) + "\n"
        proc = subprocess.run(
            [sys.executable, str(MCP_SCRIPT)],
            input=inp,
            capture_output=True,
            text=True,
            timeout=25,
            check=True,
        )
        return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]

    def test_initialize_and_list_all_13_tools_with_readonly_annotations(self) -> None:
        resps = self._send_stdio([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "resources/list"},
        ])
        self.assertEqual(len(resps), 3)
        self.assertEqual(resps[0]["result"]["serverInfo"]["name"], "lean-danish-law-mcp")
        tools = resps[1]["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertEqual(len(tools), 13)
        for req_tool in (
            "assess_customs_case", "research_danish_law", "triage_customs_document",
            "search_law", "get_provision", "what_breaks_if_repealed", "get_precedent",
            "lookup_definition", "get_legal_graph", "run_lean_customs_rep",
            "run_lean_tax_thesis", "screen_sanctions", "lookup_destination_tariff",
        ):
            self.assertIn(req_tool, names)
        for t in tools:
            self.assertTrue(t["annotations"]["readOnlyHint"], f"{t['name']} missing readOnlyHint")
            self.assertFalse(t["annotations"]["destructiveHint"])

    @unittest.skipUnless(DB_PATH.exists() and LEAN_EXE.exists(), "Requires local SQLite DB & compiled Lean binary")
    def test_live_lean_customs_and_a2a_specialist_over_stdio(self) -> None:
        resps = self._send_stdio([
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {
                    "name": "assess_customs_case",
                    "arguments": {
                        "intendedMode": "direct",
                        "clientCountry": "US",
                        "hsCode": "7208100000",
                        "liveTariffLookup": False,
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "assess_customs_case",
                    "arguments": {
                        "jurisdiction": "US_domestic",
                        "intendedMode": "direct",
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "research_danish_law",
                    "arguments": {
                        "question": "Can a Danish freight forwarder be held liable for import VAT if the importer defaults?",
                        "use_local_llm": False,
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 13,
                "method": "tools/call",
                "params": {
                    "name": "triage_customs_document",
                    "arguments": {
                        "document_text": "Shipper: Gazprom Export. Client: Copenhagen Valves ApS (Denmark). Direct representation, signed POA, declared in submission, HS 84818000.",
                        "use_local_llm": False,
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 14,
                "method": "tools/call",
                "params": {
                    "name": "get_provision",
                    "arguments": {"doc_id": "toldloven", "paragraf": "39"},
                },
            },
        ])
        self.assertEqual(len(resps), 5)
        a2a_res = resps[0]["result"]["structuredContent"]
        self.assertEqual(a2a_res["status"], "blocked")
        self.assertFalse(a2a_res["lean4Verdict"]["overallPermitted"])
        missing_fields = {m["field"] for m in a2a_res["missingCriticalFacts"]}
        self.assertIn("forwarderIsAuthorizedCBAMDeclarant", missing_fields)
        self.assertIn("hasValidPowerOfAttorney", missing_fields)
        self.assertTrue(len(a2a_res["verifiedCitationDocIds"]) >= 3)

        abstain_res = resps[1]["result"]["structuredContent"]
        self.assertEqual(abstain_res["status"], "out_of_scope")
        self.assertTrue(abstain_res["abstained"])

        res_res = resps[2]["result"]["structuredContent"]
        self.assertEqual(res_res["hopsExecuted"], 4)
        self.assertTrue(len(res_res["primaryProvisions"]) >= 2)
        self.assertTrue(len(res_res["verifiedCitationDocIds"]) >= 4)

        tri_res = resps[3]["result"]["structuredContent"]
        self.assertEqual(tri_res["triageDecision"], "ESCALATE_BLOCKED")
        self.assertTrue(tri_res["assessment"]["sanctionsAlert"])

        p_res = resps[4]["result"]["structuredContent"]["result"]
        self.assertEqual(p_res["docId"], "lta:2022:29")
        self.assertTrue(len(p_res["stykker"]) >= 1)


if __name__ == "__main__":
    unittest.main()

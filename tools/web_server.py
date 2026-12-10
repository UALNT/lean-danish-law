#!/usr/bin/env python3
"""Local Web Server for the `lean-danish-law` Neuro-Symbolic Legal Workbench.

Zero external Python dependencies beyond the standard library (and optional `mlx_lm`
when launched via `.venv-mlx/bin/python` for live Apple Silicon LoRA chat).

Endpoints:
  GET  /                         -> web/index.html
  GET  /api/stats                -> DB stats + full-corpus Lean 4 audit + Base vs. LoRA evals
  GET  /api/search?q=...         -> FTS5 search across 39,971 Danish & EU legal documents
  GET  /api/doc?doc_id=...       -> Full document viewer (provisions, refs, BEKs, precedent)
  GET  /api/graph?doc_id=...     -> EUR-Lex / ELI-inspired typed citation & precedent graph
  GET  /api/repeal?doc_id=...    -> Live repeal blast-radius analysis
  GET  /api/proven               -> Live Lean 4 Blueprint DAG (modules, theorems, SHA-256 anchors)
  POST /api/thesis               -> Live compiled Lean 4 `--test-thesis -` tax policy verifier
  POST /api/ask                  -> Live Apple Silicon MLX LoRA copilot + visible proof trace
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import queue
import re
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from law_db import DB_PATH, LEAN_EXE, LawQueryEngine  # noqa: E402

ROOT = TOOLS_DIR.parent
WEB_DIR = ROOT / "web"
DEFAULT_MODEL = "mlx-community/Qwen2.5-3B-Instruct-4bit"
DEFAULT_ADAPTER = ROOT / "adapters" / "danish-law-lora"


class MLXState:
    """Dedicated single-thread MLX worker (avoids per-thread Metal/CPU stream errors under ThreadingHTTPServer)."""

    def __init__(self, model_name: str, adapter_path: Optional[Path]) -> None:
        self.model_name = model_name
        self.adapter_path = adapter_path.resolve() if adapter_path else None
        self.model = None
        self.tokenizer = None
        self.load_error: Optional[str] = None
        self.loaded = False
        self._jobs: "queue.Queue[Tuple[str, Any, queue.Queue[Tuple[bool, Any]]]]" = queue.Queue()
        self._worker = threading.Thread(target=self._run_loop, name="mlx-worker", daemon=True)
        self._worker.start()

    def _load_on_worker(self) -> None:
        if self.loaded:
            return
        from mlx_lm import load

        adp = str(self.adapter_path) if (self.adapter_path and self.adapter_path.exists()) else None
        t0 = time.time()
        print(f"[web] loading MLX model {self.model_name} (adapter={adp}) ...", flush=True)
        self.model, self.tokenizer = load(self.model_name, adapter_path=adp)
        self.loaded = True
        self.load_error = None
        print(f"[web] MLX model ready in {time.time() - t0:.2f}s", flush=True)

    def _run_loop(self) -> None:
        from ask_law import answer_question

        while True:
            op, payload, reply_q = self._jobs.get()
            try:
                self._load_on_worker()
                if op == "preload":
                    reply_q.put((True, True))
                elif op == "ask":
                    t0 = time.time()
                    eng = LawQueryEngine()
                    try:
                        res = answer_question(self.model, self.tokenizer, eng, str(payload))
                    finally:
                        eng.close()
                    res["elapsedMs"] = int((time.time() - t0) * 1000)
                    res["model"] = self.model_name
                    if self.adapter_path and self.adapter_path.exists():
                        try:
                            res["adapter"] = str(self.adapter_path.relative_to(ROOT.resolve()))
                        except ValueError:
                            res["adapter"] = str(self.adapter_path)
                    else:
                        res["adapter"] = None
                    reply_q.put((True, res))
            except Exception as exc:
                self.load_error = str(exc)
                reply_q.put((False, exc))

    def ensure_loaded(self) -> None:
        if self.loaded:
            return
        rq: "queue.Queue[Tuple[bool, Any]]" = queue.Queue(maxsize=1)
        self._jobs.put(("preload", None, rq))
        ok, val = rq.get()
        if not ok:
            raise val

    def ask(self, question: str) -> Dict[str, Any]:
        rq: "queue.Queue[Tuple[bool, Any]]" = queue.Queue(maxsize=1)
        self._jobs.put(("ask", question, rq))
        ok, val = rq.get()
        if not ok:
            raise val
        return val


_PROVEN_CACHE: Optional[Dict[str, Any]] = None


def build_proven_blueprint() -> Dict[str, Any]:
    """Build the live Lean 4 Blueprint DAG directly from `.lean` source files and `--dump-anchors`."""
    global _PROVEN_CACHE
    if _PROVEN_CACHE is not None:
        return _PROVEN_CACHE

    anchors: List[Dict[str, Any]] = []
    if LEAN_EXE.exists():
        proc = subprocess.run([str(LEAN_EXE), "--dump-anchors"], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            anchors = json.loads(proc.stdout)

    anchor_by_mod: Dict[str, List[Dict[str, Any]]] = {}
    for a in anchors:
        mod_key = a.get("ruleModule") or a.get("moduleName") or ""
        anchor_by_mod.setdefault(mod_key, []).append(a)

    lean_files = [
        ("DanishLaw.Rules.Grundloven", ROOT / "DanishLaw" / "Rules" / "Grundloven.lean", "Constitutional Law", "Danmarks Riges Grundlov (1953) §§ 3, 42, 43, 70, 73"),
        ("DanishLaw.Rules.Inhabilitet", ROOT / "DanishLaw" / "Rules" / "Inhabilitet.lean", "Administrative Law", "Forvaltningsloven §§ 2–4 & § 6 (Disqualification / Inhabilitet)"),
        ("DanishLaw.Rules.Straffeloven", ROOT / "DanishLaw" / "Rules" / "Straffeloven.lean", "Criminal Law", "Straffeloven § 15 & §§ 93–93 b (Age of Responsibility & Limitation)"),
        ("DanishLaw.Rules.Told", ROOT / "DanishLaw" / "Rules" / "Told.lean", "Customs & Trade Law", "Speditør-repræsentation (14 corners: EUTK 18–19/77–84/170, Toldloven §§ 30a/39/81, CBAM, EUDR, IOSS)"),
        ("DanishLaw.Policy.ThesisTester", ROOT / "DanishLaw" / "Policy" / "ThesisTester.lean", "Tax & EU Policy Oracle", "Constitutional + EU State Aid + Pillar Two + VAT + Energy Tax Checker"),
        ("DanishLaw.VerifyProofs", ROOT / "DanishLaw" / "VerifyProofs.lean", "Meta-Verification", "Universal Target-Existence & Soundness Theorems for the Verifier"),
    ]

    decl_re = re.compile(
        r"^(?:private\s+|protected\s+)?(theorem|lemma|def|structure|inductive)\s+([A-Za-z0-9_']+)(.*)$"
    )
    modules: List[Dict[str, Any]] = []
    blueprint_nodes: List[Dict[str, Any]] = []
    blueprint_edges: List[Dict[str, Any]] = []

    for mod_name, path, domain, subtitle in lean_files:
        if not path.exists():
            continue
        raw = path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        code_only = re.sub(r"/-.*?-/", "", raw, flags=re.S)
        code_only = re.sub(r"--[^\n]*", "", code_only)
        has_sorry = bool(re.search(r"\bsorry\b", code_only))
        has_native_decide = bool(re.search(r"\bnative_decide\b", code_only))

        decls: List[Dict[str, Any]] = []
        for idx, line in enumerate(lines, 1):
            m = decl_re.match(line.strip())
            if m:
                kind, name, sig = m.group(1), m.group(2), m.group(3).strip()
                # Grab snippet of up to 8 lines for interactive inspection
                snippet = "\n".join(lines[idx - 1 : min(len(lines), idx + 7)])
                decls.append({
                    "kind": kind,
                    "name": name,
                    "line": idx,
                    "signature": sig[:180],
                    "snippet": snippet,
                })

        theorems = [d for d in decls if d["kind"] in ("theorem", "lemma")]
        defs = [d for d in decls if d["kind"] in ("def", "structure", "inductive")]
        mod_anchors = anchor_by_mod.get(mod_name, [])

        modules.append({
            "module": mod_name,
            "file": str(path.relative_to(ROOT)),
            "domain": domain,
            "subtitle": subtitle,
            "lineCount": len(lines),
            "theoremCount": len(theorems),
            "defCount": len(defs),
            "pureKernel": (not has_sorry) and (not has_native_decide),
            "hasSorry": has_sorry,
            "hasNativeDecide": has_native_decide,
            "anchors": mod_anchors,
            "theorems": theorems,
            "defs": defs[:18],
        })

        # Blueprint DAG nodes: SourceAnchors -> Module -> Key Theorems
        mod_node_id = f"mod:{mod_name}"
        blueprint_nodes.append({
            "id": mod_node_id,
            "label": mod_name.split(".")[-1],
            "fullName": mod_name,
            "kind": "module",
            "domain": domain,
            "proved": (not has_sorry) and (not has_native_decide),
            "theoremCount": len(theorems),
            "file": str(path.relative_to(ROOT)),
        })
        for a in mod_anchors:
            par_id = a.get("paragraf") or a.get("paragrafId") or ""
            aid = f"anchor:{a['docId']}:{par_id}"
            blueprint_nodes.append({
                "id": aid,
                "label": f"{a['docId']} § {par_id}",
                "kind": "anchor",
                "docId": a["docId"],
                "paragrafId": par_id,
                "sha256": a.get("rawXmlSha256", "")[:16],
                "proved": True,
            })
            blueprint_edges.append({"source": aid, "target": mod_node_id, "type": "grounds"})

        for th in theorems[:6]:
            tid = f"thm:{mod_name}.{th['name']}"
            blueprint_nodes.append({
                "id": tid,
                "label": th["name"],
                "kind": "theorem",
                "module": mod_name,
                "line": th["line"],
                "snippet": th["snippet"],
                "proved": not has_sorry,
            })
            blueprint_edges.append({"source": mod_node_id, "target": tid, "type": "proves"})

    # Deduplicate blueprint nodes
    seen_n: set[str] = set()
    uniq_nodes: List[Dict[str, Any]] = []
    for n in blueprint_nodes:
        if n["id"] not in seen_n:
            seen_n.add(n["id"])
            uniq_nodes.append(n)

    _PROVEN_CACHE = {
        "totalModules": len(modules),
        "totalAnchors": len(anchors),
        "totalTheorems": sum(m["theoremCount"] for m in modules),
        "allPureKernel": all(m["pureKernel"] for m in modules),
        "modules": modules,
        "blueprintGraph": {"nodes": uniq_nodes, "edges": blueprint_edges},
    }
    return _PROVEN_CACHE


def classify_tier(corpus: str, doc_id: str) -> Tuple[int, str]:
    """Assign each legal instrument to its 5-tier constitutional/EU hierarchy level (0=highest)."""
    if doc_id == "lta:1953:169" or doc_id.startswith("celex:1"):
        return (0, "Constitutional & EU Treaties")
    if corpus == "eu" or doc_id.startswith("celex:"):
        return (1, "EU Regulations & Directives")
    if corpus == "statute":
        return (2, "Primary Danish Statutes")
    if corpus in ("bek", "extra_danish"):
        return (3, "Executive Orders, Treaties & Circulars")
    return (4, "Precedent & Legislative Intent")


def build_doc_graph(eng: LawQueryEngine, doc_id: str, depth: int = 2, limit: int = 58) -> Dict[str, Any]:
    """Build a multi-hop, 5-tier EUR-Lex & Danish Legal Hierarchy graph centered on `doc_id`."""
    doc_id = eng.resolve_doc_id(doc_id)
    center = eng.conn.execute(
        "SELECT doc_id, corpus, doc_type, title, popular_title, year, ministry, status, eli, hjemmelslov_doc_id "
        "FROM documents WHERE doc_id = ?",
        (doc_id,),
    ).fetchone()
    if not center:
        return {"error": f"Document not found: {doc_id}", "nodes": [], "edges": []}

    depth = min(max(1, depth), 3)
    nodes: Dict[str, Dict[str, Any]] = {}
    edge_map: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

    def add_node(row: Any, hop: int, role: str = "neighbor") -> bool:
        did = row["doc_id"]
        if did in nodes:
            if hop < nodes[did]["hop"]:
                nodes[did]["hop"] = hop
            return False
        if len(nodes) >= limit:
            return False
        label = row["popular_title"] or row["title"] or did
        tier, tier_name = classify_tier(row["corpus"], did)
        nodes[did] = {
            "id": did,
            "label": label[:46] + ("…" if len(label) > 46 else ""),
            "fullTitle": row["title"] or label,
            "corpus": row["corpus"],
            "docType": row["doc_type"] or "",
            "year": row["year"] or 0,
            "status": row["status"] or "Valid",
            "eli": row["eli"] or "",
            "tier": tier,
            "tierName": tier_name,
            "hop": hop,
            "role": role,
        }
        return True

    def add_edge(src: str, tgt: str, etype: str, weight: int, label: str) -> None:
        if src == tgt or src not in nodes or tgt not in nodes:
            return
        key = (src, tgt, etype)
        if key not in edge_map:
            edge_map[key] = {"source": src, "target": tgt, "type": etype, "weight": weight, "label": label}

    add_node(center, hop=0, role="center")
    frontier: List[str] = [doc_id]
    expanded: set[str] = set()

    for current_hop in range(1, depth + 1):
        next_frontier: List[str] = []
        # Budget per node shrinks cleanly with hop depth so graph stays crisp and legible
        per_out = 10 if current_hop == 1 else 3
        per_in = 8 if current_hop == 1 else 2
        per_bek = 6 if current_hop == 1 else 2
        per_prec = 6 if current_hop == 1 else 2

        for cur_id in frontier:
            if cur_id in expanded or len(nodes) >= limit:
                continue
            expanded.add(cur_id)
            cur_row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (cur_id,)).fetchone()
            if not cur_row:
                continue

            # 1. Legal basis (hjemmelslov)
            if cur_row["hjemmelslov_doc_id"]:
                h_row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (cur_row["hjemmelslov_doc_id"],)).fetchone()
                if h_row:
                    if add_node(h_row, current_hop, "hjemmelslov"):
                        next_frontier.append(h_row["doc_id"])
                    add_edge(cur_id, h_row["doc_id"], "hjemmelslov", 3, "hjemmelslov")

            # 2. Outbound cross-act citations (prioritize Constitutional + EU CELEX + top Danish acts)
            out_rows = eng.conn.execute(
                "SELECT c.target_doc_id, COUNT(*) AS cnt, GROUP_CONCAT(DISTINCT c.target_paragraf) AS pars "
                "FROM citations c "
                "WHERE c.source_doc_id = ? AND c.target_doc_id IS NOT NULL AND c.target_doc_id != ? "
                "GROUP BY c.target_doc_id "
                "ORDER BY (c.target_doc_id = 'lta:1953:169' OR c.target_doc_id LIKE 'celex:1%') DESC, "
                "(c.target_doc_id LIKE 'celex:%') DESC, cnt DESC LIMIT ?",
                (cur_id, cur_id, per_out),
            ).fetchall()
            for r in out_rows:
                t_row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (r["target_doc_id"],)).fetchone()
                if not t_row:
                    continue
                is_eu = t_row["corpus"] == "eu"
                if add_node(t_row, current_hop, "eu_target" if is_eu else "outbound"):
                    if t_row["corpus"] in ("statute", "eu"):
                        next_frontier.append(t_row["doc_id"])
                add_edge(
                    cur_id,
                    t_row["doc_id"],
                    "cites_eu" if is_eu else "cites_dk",
                    int(r["cnt"]),
                    f"{r['cnt']}×" + (f" ({str(r['pars'])[:14]})" if r["pars"] else ""),
                )

            # 3. Inbound citations (what relies on this Act / EU Regulation)
            in_rows = eng.conn.execute(
                "SELECT c.source_doc_id, COUNT(*) AS cnt "
                "FROM citations c "
                "WHERE c.target_doc_id = ? AND c.source_doc_id != ? "
                "GROUP BY c.source_doc_id ORDER BY cnt DESC LIMIT ?",
                (cur_id, cur_id, per_in),
            ).fetchall()
            for r in in_rows:
                s_row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (r["source_doc_id"],)).fetchone()
                if not s_row:
                    continue
                if add_node(s_row, current_hop, "inbound"):
                    if s_row["corpus"] in ("statute", "eu", "bek"):
                        next_frontier.append(s_row["doc_id"])
                add_edge(s_row["doc_id"], cur_id, "cited_by", int(r["cnt"]), f"{r['cnt']}×")

            # 4. Delegated executive orders (BEKs under this statute)
            bek_rows = eng.conn.execute(
                "SELECT * FROM documents WHERE hjemmelslov_doc_id = ? ORDER BY year DESC LIMIT ?",
                (cur_id, per_bek),
            ).fetchall()
            for b in bek_rows:
                if add_node(b, current_hop, "delegated_bek"):
                    next_frontier.append(b["doc_id"])
                add_edge(b["doc_id"], cur_id, "hjemmelslov", 2, "delegated BEK")

            # 5. FOB Ombudsman & Admin rulings interpreting this Act
            prec_rows = eng.conn.execute(
                "SELECT ruling_doc_id, ruling_corpus, ruling_title, ruling_year, ruling_eli, target_paragraf "
                "FROM precedent_links WHERE target_doc_id = ? "
                "ORDER BY (ruling_corpus = 'fob') DESC, ruling_year DESC LIMIT ?",
                (cur_id, per_prec),
            ).fetchall()
            for pr in prec_rows:
                rid = pr["ruling_doc_id"]
                if rid not in nodes and len(nodes) < limit:
                    lbl = pr["ruling_title"] or rid
                    tier, tier_name = classify_tier(pr["ruling_corpus"], rid)
                    nodes[rid] = {
                        "id": rid,
                        "label": lbl[:42] + ("…" if len(lbl) > 42 else ""),
                        "fullTitle": lbl,
                        "corpus": pr["ruling_corpus"],
                        "docType": pr["ruling_corpus"].upper(),
                        "year": pr["ruling_year"] or 0,
                        "status": "Ruling",
                        "eli": pr["ruling_eli"] or "",
                        "tier": tier,
                        "tierName": tier_name,
                        "hop": current_hop,
                        "role": "precedent",
                    }
                add_edge(rid, cur_id, "precedent", 1, f"§ {pr['target_paragraf']}" if pr["target_paragraf"] else "interprets")

        # Prioritize expanding high-authority nodes on next hop (EU + Statutes first)
        next_frontier.sort(key=lambda nid: (nodes[nid]["tier"], nid))
        frontier = next_frontier[:10]

    # Compute tier distribution for UI legend/summary
    tiers_present = sorted({n["tier"] for n in nodes.values()})
    max_hop = max((n["hop"] for n in nodes.values()), default=0)
    return {
        "center": doc_id,
        "centerMeta": dict(center),
        "depth": depth,
        "maxHop": max_hop,
        "tiersPresent": tiers_present,
        "nodeCount": len(nodes),
        "edgeCount": len(edge_map),
        "nodes": list(nodes.values()),
        "edges": list(edge_map.values()),
    }


def get_full_doc(eng: LawQueryEngine, doc_id: str, limit_provs: int = 80) -> Dict[str, Any]:
    doc_id = eng.resolve_doc_id(doc_id)
    row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
    if not row:
        return {"error": f"Document not found: {doc_id}"}
    provs = [
        dict(r)
        for r in eng.conn.execute(
            "SELECT kapitel_id, paragraf_id, stk_num, repealed, text FROM provisions "
            "WHERE doc_id = ? ORDER BY id LIMIT ?",
            (doc_id, limit_provs),
        ).fetchall()
    ]
    inbound_cnt = eng.conn.execute(
        "SELECT COUNT(*) FROM citations WHERE target_doc_id = ? AND source_doc_id != ?",
        (doc_id, doc_id),
    ).fetchone()[0]
    outbound_eu = [
        dict(r)
        for r in eng.conn.execute(
            "SELECT c.target_doc_id, d.popular_title, COUNT(*) AS cnt "
            "FROM citations c LEFT JOIN documents d ON d.doc_id = c.target_doc_id "
            "WHERE c.source_doc_id = ? AND c.target_doc_id LIKE 'celex:%' "
            "GROUP BY c.target_doc_id ORDER BY cnt DESC LIMIT 20",
            (doc_id,),
        ).fetchall()
    ]
    beks = [
        dict(r)
        for r in eng.conn.execute(
            "SELECT doc_id, popular_title, year, eli FROM documents WHERE hjemmelslov_doc_id = ? ORDER BY year DESC LIMIT 12",
            (doc_id,),
        ).fetchall()
    ]
    precedents = eng.get_precedent(doc_id, limit=8)
    return {
        "document": dict(row),
        "inboundCitationsCount": inbound_cnt,
        "outboundEuLinks": outbound_eu,
        "delegatedBeks": beks,
        "precedents": precedents,
        "provisions": provs,
    }


def make_handler(mlx_state: MLXState):
    class LawWebHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write(f"[web] {self.address_string()} - {fmt % args}\n")

        def _send_json(self, payload: Any, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path) -> None:
            if not path.exists() or not path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            ctype, _ = mimetypes.guess_type(str(path))
            data = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", f"{ctype or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            if path == "/" or path == "/index.html":
                self._send_file(WEB_DIR / "index.html")
                return
            if path.startswith("/assets/"):
                rel = path.removeprefix("/assets/")
                if ".." in rel or "/" in rel:
                    self.send_error(HTTPStatus.BAD_REQUEST)
                    return
                self._send_file(WEB_DIR / rel)
                return

            try:
                if path == "/api/stats":
                    eng = LawQueryEngine()
                    try:
                        db_stats = eng.corpus_stats()
                        top_eu = [
                            dict(r)
                            for r in eng.conn.execute(
                                "SELECT c.target_doc_id AS doc_id, d.popular_title, d.status, d.eli, COUNT(*) AS citations "
                                "FROM citations c JOIN documents d ON d.doc_id = c.target_doc_id "
                                "WHERE d.corpus = 'eu' AND c.source_doc_id NOT LIKE 'celex:%' "
                                "GROUP BY c.target_doc_id ORDER BY citations DESC LIMIT 20"
                            ).fetchall()
                        ]
                    finally:
                        eng.close()
                    full_audit_p = ROOT / "reports" / "audit_full_corpus.json"
                    eval_base_p = ROOT / "results" / "llm_eval_base.json"
                    eval_lora_p = ROOT / "results" / "llm_eval_lora.json"
                    self._send_json({
                        "db": db_stats,
                        "fullAudit": json.loads(full_audit_p.read_text(encoding="utf-8")) if full_audit_p.exists() else None,
                        "evalBase": json.loads(eval_base_p.read_text(encoding="utf-8")) if eval_base_p.exists() else None,
                        "evalLora": json.loads(eval_lora_p.read_text(encoding="utf-8")) if eval_lora_p.exists() else None,
                        "topCitedEu": top_eu,
                        "llmStatus": {
                            "model": mlx_state.model_name,
                            "adapter": str(mlx_state.adapter_path.relative_to(ROOT)) if (mlx_state.adapter_path and mlx_state.adapter_path.exists()) else None,
                            "loaded": mlx_state.loaded,
                            "error": mlx_state.load_error,
                        },
                    })
                    return

                if path == "/api/proven":
                    self._send_json(build_proven_blueprint())
                    return

                if path == "/api/search":
                    q = (qs.get("q") or [""])[0].strip()
                    corpus = (qs.get("corpus") or [""])[0].strip() or None
                    limit = int((qs.get("limit") or ["12"])[0])
                    if not q:
                        self._send_json({"results": []})
                        return
                    eng = LawQueryEngine()
                    try:
                        res = eng.search_law(q, corpus=corpus, limit=min(max(1, limit), 30))
                    finally:
                        eng.close()
                    self._send_json({"query": q, "corpus": corpus, "results": res})
                    return

                if path == "/api/doc":
                    did = (qs.get("doc_id") or [""])[0].strip()
                    eng = LawQueryEngine()
                    try:
                        self._send_json(get_full_doc(eng, did))
                    finally:
                        eng.close()
                    return

                if path == "/api/graph":
                    did = (qs.get("doc_id") or ["lta:2024:289"])[0].strip()
                    depth = int((qs.get("depth") or ["2"])[0])
                    limit = int((qs.get("limit") or ["64"])[0])
                    eng = LawQueryEngine()
                    try:
                        self._send_json(build_doc_graph(eng, did, depth=depth, limit=min(max(12, limit), 110)))
                    finally:
                        eng.close()
                    return

                if path == "/api/repeal":
                    did = (qs.get("doc_id") or ["lta:2014:433"])[0].strip()
                    par = (qs.get("paragraf") or ["19"])[0].strip()
                    eng = LawQueryEngine()
                    try:
                        self._send_json(eng.what_breaks_if_repealed(did, par, limit=25))
                    finally:
                        eng.close()
                    return

                if path == "/api/definitions":
                    term = (qs.get("term") or [""])[0].strip()
                    eng = LawQueryEngine()
                    try:
                        self._send_json({"term": term, "results": eng.lookup_definition(term, limit=15)})
                    finally:
                        eng.close()
                    return

                if path == "/api/lineage":
                    from ui_query import build_vertical_lineage

                    did = (qs.get("doc_id") or [""])[0].strip()
                    par = (qs.get("paragraf") or [""])[0].strip() or None
                    eng = LawQueryEngine()
                    try:
                        self._send_json(build_vertical_lineage(eng, did, focus_paragraf=par))
                    finally:
                        eng.close()
                    return

                if path == "/api/sanctions":
                    from trade_intel import screen_sanctions

                    q = (qs.get("q") or [""])[0].strip()
                    self._send_json(screen_sanctions(q, limit=12) if q else {"matches": [], "matchCount": 0})
                    return

                self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                self._send_json({"error": f"Invalid JSON: {exc}"}, status=400)
                return

            try:
                if parsed.path == "/api/thesis":
                    eng = LawQueryEngine()
                    try:
                        t0 = time.time()
                        verdict = eng.run_lean_tax_thesis(body)
                        verdict["leanElapsedMs"] = int((time.time() - t0) * 1000)
                    finally:
                        eng.close()
                    self._send_json(verdict)
                    return

                if parsed.path == "/api/customs":
                    eng = LawQueryEngine()
                    try:
                        t0 = time.time()
                        res = eng.run_lean_customs_rep(body)
                        res["leanElapsedMs"] = int((time.time() - t0) * 1000)
                    finally:
                        eng.close()
                    self._send_json(res)
                    return

                if parsed.path == "/api/v1/shipment/check":
                    from datetime import datetime, timezone
                    from a2a_specialist import assess_customs_case
                    from legal_researcher import triage_customs_document

                    eng = LawQueryEngine()
                    try:
                        if body.get("document_text"):
                            res = triage_customs_document(
                                eng,
                                str(body["document_text"]),
                                use_local_llm=bool(body.get("use_local_llm", False)),
                                allow_live_tariff=bool(body.get("live_tariff_lookup", False)),
                            )
                            res["auditTimestampUtc"] = datetime.now(timezone.utc).isoformat()
                            self._send_json(res)
                            return
                        a2a = assess_customs_case(eng, body, allow_live_tariff=bool(body.get("liveTariffLookup", True)))
                        st = a2a.get("status")
                        dec = (
                            "BLOCKED" if st == "blocked"
                            else ("NEEDS_CLARIFICATION" if st == "needs_clarification"
                                  else ("OUT_OF_SCOPE" if st == "out_of_scope" else "AUTO_CLEAR"))
                        )
                        self._send_json({
                            "decision": dec,
                            "auditTimestampUtc": datetime.now(timezone.utc).isoformat(),
                            **a2a,
                        })
                    finally:
                        eng.close()
                    return

                if parsed.path == "/api/query":
                    from ui_query import handle_unified_query

                    q = str(body.get("query", "")).strip()
                    if not q:
                        self._send_json({"error": "Missing query"}, status=400)
                        return
                    overrides = body.get("overrides") if isinstance(body.get("overrides"), dict) else {}
                    eng = LawQueryEngine()
                    try:
                        self._send_json(handle_unified_query(eng, q, overrides=overrides))
                    finally:
                        eng.close()
                    return

                if parsed.path == "/api/ask":
                    q = str(body.get("question", "")).strip()
                    if not q:
                        self._send_json({"error": "Missing question"}, status=400)
                        return
                    self._send_json(mlx_state.ask(q))
                    return

                self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=500)

    return LawWebHandler


def main() -> int:
    ap = argparse.ArgumentParser(description="Run the lean-danish-law interactive Neuro-Symbolic Legal GUI server.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--adapter", type=Path, default=DEFAULT_ADAPTER)
    ap.add_argument("--preload-llm", action="store_true", help="Preload the MLX LoRA model on startup")
    args = ap.parse_args()

    if not DB_PATH.exists():
        print(f"ERROR: Missing {DB_PATH}. Run `python3 tools/law_db.py --build` first.", file=sys.stderr)
        return 1

    mlx_state = MLXState(args.model, args.adapter)
    if args.preload_llm:
        mlx_state.ensure_loaded()

    server = ThreadingHTTPServer((args.host, args.port), make_handler(mlx_state))
    print(f"[web] lean-danish-law GUI running at http://{args.host}:{args.port} (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

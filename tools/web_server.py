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
import re
import subprocess
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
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
    """Thread-safe lazy loader for the local Apple Silicon MLX LoRA model."""

    def __init__(self, model_name: str, adapter_path: Optional[Path]) -> None:
        self.model_name = model_name
        self.adapter_path = adapter_path
        self.lock = threading.Lock()
        self.model = None
        self.tokenizer = None
        self.load_error: Optional[str] = None
        self.loaded = False

    def ensure_loaded(self) -> None:
        if self.loaded:
            return
        with self.lock:
            if self.loaded:
                return
            try:
                from mlx_lm import load

                adp = str(self.adapter_path) if (self.adapter_path and self.adapter_path.exists()) else None
                t0 = time.time()
                print(f"[web] loading MLX model {self.model_name} (adapter={adp}) ...", flush=True)
                self.model, self.tokenizer = load(self.model_name, adapter_path=adp)
                self.loaded = True
                self.load_error = None
                print(f"[web] MLX model ready in {time.time() - t0:.2f}s", flush=True)
            except Exception as exc:
                self.load_error = str(exc)
                raise

    def ask(self, question: str) -> Dict[str, Any]:
        from ask_law import answer_question

        self.ensure_loaded()
        t0 = time.time()
        with self.lock:
            eng = LawQueryEngine()
            try:
                res = answer_question(self.model, self.tokenizer, eng, question)
            finally:
                eng.close()
        res["elapsedMs"] = int((time.time() - t0) * 1000)
        res["model"] = self.model_name
        res["adapter"] = str(self.adapter_path.relative_to(ROOT)) if (self.adapter_path and self.adapter_path.exists()) else None
        return res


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
        has_sorry = bool(re.search(r"\bsorry\b", raw))
        has_native_decide = bool(re.search(r"\bnative_decide\b", raw))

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


def build_doc_graph(eng: LawQueryEngine, doc_id: str, limit: int = 38) -> Dict[str, Any]:
    """Build an EUR-Lex / ELI-inspired typed legal relationship graph centered on `doc_id`."""
    center = eng.conn.execute(
        "SELECT doc_id, corpus, doc_type, title, popular_title, year, ministry, status, eli, hjemmelslov_doc_id "
        "FROM documents WHERE doc_id = ?",
        (doc_id,),
    ).fetchone()
    if not center:
        return {"error": f"Document not found: {doc_id}", "nodes": [], "edges": []}

    nodes: Dict[str, Dict[str, Any]] = {}
    edges: List[Dict[str, Any]] = []

    def add_node(row: Any, role: str = "neighbor") -> None:
        did = row["doc_id"]
        if did in nodes:
            return
        label = (row["popular_title"] or row["title"] or did)
        if len(label) > 48:
            label = label[:45] + "..."
        nodes[did] = {
            "id": did,
            "label": label,
            "fullTitle": row["title"] or label,
            "corpus": row["corpus"],
            "docType": row["doc_type"] or "",
            "year": row["year"] or 0,
            "status": row["status"] or "Valid",
            "eli": row["eli"] or "",
            "role": role,
        }

    add_node(center, role="center")

    # 1. Legal basis (hjemmelslov) if BEK
    if center["hjemmelslov_doc_id"]:
        h_row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (center["hjemmelslov_doc_id"],)).fetchone()
        if h_row:
            add_node(h_row, role="hjemmelslov")
            edges.append({"source": doc_id, "target": h_row["doc_id"], "type": "hjemmelslov", "weight": 3, "label": "hjemmelslov"})

    # 2. Outbound cross-act citations (prioritize EU celex: links + top cited Danish acts)
    out_rows = eng.conn.execute(
        "SELECT c.target_doc_id, COUNT(*) AS cnt, "
        "GROUP_CONCAT(DISTINCT c.target_paragraf) AS pars "
        "FROM citations c "
        "WHERE c.source_doc_id = ? AND c.target_doc_id IS NOT NULL AND c.target_doc_id != ? "
        "GROUP BY c.target_doc_id "
        "ORDER BY (c.target_doc_id LIKE 'celex:%') DESC, cnt DESC LIMIT ?",
        (doc_id, doc_id, max(10, limit // 2)),
    ).fetchall()

    for r in out_rows:
        t_row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (r["target_doc_id"],)).fetchone()
        if not t_row:
            continue
        is_eu = t_row["corpus"] == "eu"
        add_node(t_row, role="eu_target" if is_eu else "outbound")
        edges.append({
            "source": doc_id,
            "target": t_row["doc_id"],
            "type": "cites_eu" if is_eu else "cites_dk",
            "weight": int(r["cnt"]),
            "label": f"{r['cnt']}×" + (f" (§/Art {str(r['pars'])[:18]})" if r["pars"] else ""),
        })

    # 3. Inbound citations (what depends on this Act / EU Regulation!)
    in_rows = eng.conn.execute(
        "SELECT c.source_doc_id, COUNT(*) AS cnt "
        "FROM citations c "
        "WHERE c.target_doc_id = ? AND c.source_doc_id != ? "
        "GROUP BY c.source_doc_id "
        "ORDER BY cnt DESC LIMIT ?",
        (doc_id, doc_id, max(10, limit // 2)),
    ).fetchall()
    for r in in_rows:
        s_row = eng.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (r["source_doc_id"],)).fetchone()
        if not s_row:
            continue
        add_node(s_row, role="inbound")
        edges.append({
            "source": s_row["doc_id"],
            "target": doc_id,
            "type": "cited_by",
            "weight": int(r["cnt"]),
            "label": f"{r['cnt']}× cites",
        })

    # 4. Delegated executive orders (BEKs under this statute)
    bek_rows = eng.conn.execute(
        "SELECT * FROM documents WHERE hjemmelslov_doc_id = ? ORDER BY year DESC LIMIT 8",
        (doc_id,),
    ).fetchall()
    for b in bek_rows:
        add_node(b, role="delegated_bek")
        edges.append({"source": b["doc_id"], "target": doc_id, "type": "hjemmelslov", "weight": 2, "label": "delegated BEK"})

    # 5. FOB Ombudsman & Admin rulings interpreting this Act
    prec_rows = eng.conn.execute(
        "SELECT ruling_doc_id, ruling_corpus, ruling_title, ruling_year, ruling_eli, target_paragraf "
        "FROM precedent_links WHERE target_doc_id = ? "
        "ORDER BY (ruling_corpus = 'fob') DESC, ruling_year DESC LIMIT 8",
        (doc_id,),
    ).fetchall()
    for pr in prec_rows:
        rid = pr["ruling_doc_id"]
        if rid not in nodes:
            lbl = pr["ruling_title"] or rid
            nodes[rid] = {
                "id": rid,
                "label": lbl[:42] + ("..." if len(lbl) > 42 else ""),
                "fullTitle": lbl,
                "corpus": pr["ruling_corpus"],
                "docType": pr["ruling_corpus"].upper(),
                "year": pr["ruling_year"] or 0,
                "status": "Ruling",
                "eli": pr["ruling_eli"] or "",
                "role": "precedent",
            }
        edges.append({
            "source": rid,
            "target": doc_id,
            "type": "precedent",
            "weight": 1,
            "label": f"§ {pr['target_paragraf']}" if pr["target_paragraf"] else "interprets",
        })

    return {
        "center": doc_id,
        "centerMeta": dict(center),
        "nodeCount": len(nodes),
        "edgeCount": len(edges),
        "nodes": list(nodes.values()),
        "edges": edges,
    }


def get_full_doc(eng: LawQueryEngine, doc_id: str, limit_provs: int = 80) -> Dict[str, Any]:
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
                    limit = int((qs.get("limit") or ["36"])[0])
                    eng = LawQueryEngine()
                    try:
                        self._send_json(build_doc_graph(eng, did, limit=min(max(8, limit), 60)))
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

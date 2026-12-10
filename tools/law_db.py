#!/usr/bin/env python3
"""Stage 5: Unified Neuro-Symbolic Query Engine (SQLite + FTS5 + Citation Graph + Lean 4 Oracle).

Indexes the complete scraped Danish + EU legal corpus into `data/danish_law.sqlite`:
  - Primary Statutes (`LOVH`/`LBKH`, incl. pre-2007 HTML & Grundloven)
  - Executive Orders & Royal Decrees (`BEKH`/`ANDH`, incl. pre-2007 HTML & hjemmelslov)
  - Extra Binding Danish Law, Amending Acts, Treaties, Circulars & Skat Guidelines (`LOVC`, `DSKH`, `CIR`, `VEJ`, `BKI`, `SKAT`)
  - Consolidated EU Regulations, Directives & Treaties (`celex:`)
  - Official Danish Precedent & Administrative Rulings (`FOB` Ombudsman + `ADM` Landsskatteretten/Ankestyrelsen/Datatilsynet)
  - Legislative Preparatory Works (`LFF` recent Folketinget bills + bemærkninger)
  - Formal `F2` statutory definitions (`results/f2-definitions.csv`)

Exposes deterministic <150ms JSON tools for both CLI users and our local Apple M5 fine-tuned LLM.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import os
import re
import sqlite3
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from export_faults import build_lookup, classify_ref
from lex_dania import (
    DEFAULT_ACT_ALIASES,
    build_alias_table,
    clean_ws,
    extract_references,
    extract_text_without_footnotes,
    parse_lexdania_xml,
    set_eu_celex_index,
    slug_to_doc_id,
)

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "danish_law.sqlite"
LEAN_EXE = ROOT / ".lake" / "build" / "bin" / "danish-law"

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    corpus TEXT NOT NULL,
    doc_type TEXT,
    title TEXT,
    popular_title TEXT,
    year INTEGER DEFAULT 0,
    ministry TEXT,
    status TEXT,
    eli TEXT,
    hjemmelslov_doc_id TEXT,
    has_body INTEGER DEFAULT 0,
    amendments_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS provisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id TEXT NOT NULL,
    kapitel_id TEXT,
    paragraf_id TEXT,
    stk_num INTEGER DEFAULT 1,
    repealed INTEGER DEFAULT 0,
    text TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS provisions_fts USING fts5(
    doc_id,
    corpus,
    title,
    paragraf_id,
    text,
    tokenize = 'unicode61'
);

CREATE TABLE IF NOT EXISTS citations (
    source_doc_id TEXT NOT NULL,
    source_paragraf TEXT,
    source_stk INTEGER DEFAULT 1,
    raw TEXT,
    scope TEXT,
    target_doc_id TEXT,
    target_kind TEXT,
    target_paragraf TEXT,
    target_stk INTEGER,
    target_nummer TEXT,
    status TEXT
);

CREATE TABLE IF NOT EXISTS definitions (
    doc_id TEXT NOT NULL,
    title TEXT,
    kind TEXT,
    paragraf TEXT,
    stk TEXT,
    term TEXT NOT NULL,
    definition TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS precedent_links (
    ruling_doc_id TEXT NOT NULL,
    ruling_corpus TEXT NOT NULL,
    ruling_title TEXT,
    ruling_year INTEGER DEFAULT 0,
    ruling_eli TEXT,
    target_doc_id TEXT NOT NULL,
    target_paragraf TEXT,
    snippet TEXT
);

CREATE INDEX IF NOT EXISTS idx_prov_doc_par ON provisions(doc_id, paragraf_id, stk_num);
CREATE INDEX IF NOT EXISTS idx_cit_target ON citations(target_doc_id, target_paragraf);
CREATE INDEX IF NOT EXISTS idx_cit_source ON citations(source_doc_id);
CREATE INDEX IF NOT EXISTS idx_def_term ON definitions(term);
CREATE INDEX IF NOT EXISTS idx_prec_target ON precedent_links(target_doc_id, target_paragraf);
CREATE INDEX IF NOT EXISTS idx_docs_corpus ON documents(corpus);
"""

# Worker globals for fast parallel XML text + citation extraction
_W_ALIASES: Dict[str, str] = {}


def _init_xml_worker(aliases: Dict[str, str]) -> None:
    global _W_ALIASES
    _W_ALIASES = aliases
    eu_full_idx = ROOT / "data" / "eu_full_index.json"
    if eu_full_idx.exists():
        set_eu_celex_index(eu_full_idx)


def _extract_generic_xml_doc(
    task: Tuple[str, Dict[str, Any], str]
) -> Optional[Tuple[Tuple, List[Tuple], List[Tuple], List[Tuple]]]:
    """Parse ANY Retsinformation LexDania XML (extra Danish law, treaty, circular, FOB, admin ruling, bill)
    into `(doc_row, prov_rows, fts_rows, prec_rows)`."""
    xml_path_str, entry, corpus = task
    xml_path = Path(xml_path_str)
    if not xml_path.exists():
        return None
    slug = entry["slug"]
    doc_id = slug_to_doc_id(slug) if "_" in slug else slug
    eli = entry.get("eli") or ""
    title = clean_ws(entry.get("title") or slug)
    pop = clean_ws(entry.get("popularTitle") or "") or title
    doc_type = clean_ws(entry.get("documentType") or "")
    ministry = clean_ws(entry.get("ressortName") or "")
    dt_str = entry.get("offentliggoerelsesDato") or ""
    m_yr = re.search(r"(1[6-9]\d\d|20\d\d)", dt_str) or re.search(r"_(1[6-9]\d\d|20\d\d)_", slug)
    year = int(m_yr.group(1)) if m_yr else 0

    try:
        root = ET.parse(xml_path).getroot()
    except Exception:
        return None

    meta = root.find("Meta")
    status = clean_ws(meta.findtext("Status") or "Valid") if meta is not None else "Valid"
    amends = len(meta.findall("Change")) if meta is not None else 0
    ind = root.find("DokumentIndhold")

    prov_rows: List[Tuple] = []
    fts_rows: List[Tuple] = []
    prec_rows: List[Tuple] = []

    if ind is not None:
        # Try structured <Paragraf> extraction first (for LOVC, CIR, BKI, VEJ)
        pars = ind.findall(".//Paragraf")
        if pars and corpus not in ("fob", "admin_ruling"):
            for p_idx, par in enumerate(pars[:400], start=1):
                pid = clean_ws(par.attrib.get("localId") or par.findtext("Explicatus") or str(p_idx)).lstrip("§ ").rstrip(".").lower()
                stks = par.findall("Stk")
                if stks:
                    for s_idx, stk in enumerate(stks, start=1):
                        txt = extract_text_without_footnotes(stk)
                        if not txt:
                            continue
                        prov_rows.append((doc_id, "", pid, s_idx, 1 if txt.lower() in ("(ophævet)", "ophævet") else 0, txt[:4000]))
                        fts_rows.append((doc_id, corpus, pop[:160], pid, txt[:4000]))
                else:
                    txt = extract_text_without_footnotes(par)
                    if txt:
                        prov_rows.append((doc_id, "", pid, 1, 0, txt[:4000]))
                        fts_rows.append((doc_id, corpus, pop[:160], pid, txt[:4000]))
        else:
            # Prose-structured document (FOB Ombudsman ruling, Admin ruling, Skat guide, Bill, Treaty)
            full_txt = clean_ws(" ".join(t for t in ind.itertext()))
            # Also include <Bemaerkninger> summary for legislative bills
            bem = root.find("Bemaerkninger")
            if bem is not None and corpus == "bill":
                bem_txt = clean_ws(" ".join(t for t in bem.itertext()))[:6000]
                if bem_txt:
                    full_txt = (full_txt + " [BEMÆRKNINGER] " + bem_txt).strip()
            if full_txt:
                # Chunk into ~2,500-char segments for crisp FTS5 retrieval
                chunk_sz = 2500
                for c_idx in range(0, min(len(full_txt), 25000), chunk_sz):
                    seg = full_txt[c_idx : c_idx + chunk_sz]
                    sec_num = (c_idx // chunk_sz) + 1
                    prov_rows.append((doc_id, "", f"sec{sec_num}", sec_num, 0, seg))
                    fts_rows.append((doc_id, corpus, pop[:160], f"sec{sec_num}", seg))

                # Extract statute/EU citations from rulings, Skat guides & bills to populate precedent_links!
                if corpus in ("fob", "admin_ruling", "extra_danish", "bill"):
                    refs = extract_references(full_txt[:15000], doc_id, "1", _W_ALIASES, is_bek=False)
                    seen_links: set[Tuple[str, str]] = set()
                    for r in refs:
                        if r.scope == "crossAct" and r.target_doc_id:
                            key = (r.target_doc_id, r.paragraf or "")
                            if key not in seen_links:
                                seen_links.add(key)
                                # Find brief snippet around raw citation
                                pos = full_txt.lower().find(r.raw.lower())
                                snip = full_txt[max(0, pos - 90) : pos + 180] if pos >= 0 else full_txt[:220]
                                prec_rows.append((doc_id, corpus, pop[:160], year, eli, r.target_doc_id, r.paragraf or "", clean_ws(snip)))

    has_body = 1 if prov_rows else 0
    doc_row = (doc_id, corpus, doc_type, title[:240], pop[:160], year, ministry, status, eli, None, has_body, amends)
    return (doc_row, prov_rows, fts_rows, prec_rows)


def _extract_statute_or_bek_fulltext(
    task: Tuple[str, Dict[str, Any], str]
) -> Optional[Tuple[Tuple, List[Tuple], List[Tuple], List[Tuple]]]:
    """Parse primary statute or BEK XML (+ pre-2007 HTML fallback) with full verbatim stykke text for SQLite."""
    xml_path_str, entry, corpus = task
    xml_path = Path(xml_path_str)
    if not xml_path.exists():
        return None
    try:
        act = parse_lexdania_xml(
            xml_path=xml_path,
            slug=entry["slug"],
            module_name=entry.get("module", entry["slug"]),
            eli=entry["eli"],
            aliases=_W_ALIASES,
        )
    except Exception:
        return None

    doc_row = (
        act.doc_id,
        corpus,
        act.doc_type,
        act.title[:240],
        (act.popular_title or act.title)[:160],
        act.year,
        act.ministry,
        act.status,
        act.eli,
        act.hjemmelslov_doc_id,
        1 if act.has_body else 0,
        len(act.amendments),
    )
    prov_rows: List[Tuple] = []
    fts_rows: List[Tuple] = []
    cit_rows: List[Tuple] = []
    pop = (act.popular_title or act.title)[:160]
    for p in act.paragraffer:
        for s in p.stykker:
            txt = s.text[:4000]
            prov_rows.append((act.doc_id, p.kapitel_id, p.id, s.num, 1 if (p.repealed or s.repealed) else 0, txt))
            if txt:
                fts_rows.append((act.doc_id, corpus, pop, p.id, txt))
            for r in s.refs:
                cit_rows.append((
                    act.doc_id, p.id, s.num, r.raw, r.scope,
                    r.target_doc_id, r.target_kind, r.paragraf or "", r.stk, r.nummer or "", ""
                ))
    return (doc_row, prov_rows, fts_rows, cit_rows)


def build_database() -> None:
    t0 = time.time()
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(str(DB_PATH))
    conn.executescript(SCHEMA_SQL)

    stat_idx = json.loads((ROOT / "data" / "statutes_index.json").read_text(encoding="utf-8"))
    aliases, _ = build_alias_table(stat_idx)
    workers = min(8, os.cpu_count() or 4)

    def flush_batch(doc_b, prov_b, fts_b, cit_b, prec_b):
        if doc_b:
            conn.executemany("INSERT OR REPLACE INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", doc_b)
        if prov_b:
            conn.executemany("INSERT INTO provisions(doc_id,kapitel_id,paragraf_id,stk_num,repealed,text) VALUES (?,?,?,?,?,?)", prov_b)
        if fts_b:
            conn.executemany("INSERT INTO provisions_fts(doc_id,corpus,title,paragraf_id,text) VALUES (?,?,?,?,?)", fts_b)
        if cit_b:
            conn.executemany("INSERT INTO citations VALUES (?,?,?,?,?,?,?,?,?,?,?)", cit_b)
        if prec_b:
            conn.executemany("INSERT INTO precedent_links VALUES (?,?,?,?,?,?,?,?)", prec_b)
        conn.commit()

    # 1. Primary Statutes + BEKs (with verbatim text + pre-2007 HTML!)
    core_tasks: List[Tuple[str, Dict[str, Any], str]] = []
    for e in stat_idx:
        core_tasks.append((str(ROOT / "data" / "xml_statutes" / f"{e['slug']}.xml"), e, "statute"))
    bek_idx_p = ROOT / "data" / "bekendtgorelser_index.json"
    if bek_idx_p.exists():
        for e in json.loads(bek_idx_p.read_text(encoding="utf-8")):
            core_tasks.append((str(ROOT / "data" / "xml_bekendtgorelser" / f"{e['slug']}.xml"), e, "bek"))

    print(f"[db] indexing {len(core_tasks):,} statutes + BEKs with verbatim text ({workers} workers) ...", flush=True)
    doc_b, prov_b, fts_b, cit_b = [], [], [], []
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers, initializer=_init_xml_worker, initargs=(aliases,)) as pool:
        for i, res in enumerate(pool.map(_extract_statute_or_bek_fulltext, core_tasks, chunksize=32), 1):
            if res is None:
                continue
            d, pr, ft, ct = res
            doc_b.append(d); prov_b.extend(pr); fts_b.extend(ft); cit_b.extend(ct)
            if i % 1000 == 0:
                flush_batch(doc_b, prov_b, fts_b, cit_b, [])
                doc_b, prov_b, fts_b, cit_b = [], [], [], []
                print(f"  [db] core {i:,}/{len(core_tasks):,} ({time.time() - t0:.1f}s)", flush=True)
    flush_batch(doc_b, prov_b, fts_b, cit_b, [])

    # 2. EU Consolidated Corpus (prefer full 2,874 if built, else core 133)
    eu_full_idx = ROOT / "data" / "eu_full_index.json"
    eu_idx_path = eu_full_idx if eu_full_idx.exists() else (ROOT / "data" / "eu_index.json")
    if eu_idx_path.exists():
        from parse_eu_law import parse_eu_xhtml

        set_eu_celex_index(eu_idx_path)
        eu_entries = json.loads(eu_idx_path.read_text(encoding="utf-8"))
        print(f"[db] indexing {len(eu_entries):,} EU instruments from {eu_idx_path.name} ...", flush=True)
        doc_b, prov_b, fts_b, cit_b = [], [], [], []
        for i, e in enumerate(eu_entries, 1):
            if not (ROOT / "data" / "xml_eu" / e["filename"]).exists():
                continue
            try:
                a = parse_eu_xhtml(e)
            except Exception:
                continue
            pop = (a.popular_title or a.title)[:160]
            doc_b.append((a.doc_id, "eu", a.doc_type, a.title[:240], pop, a.year, "European Union", a.status, a.eli, None, 1 if a.has_body else 0, 0))
            for p in a.paragraffer:
                for s in p.stykker:
                    txt = s.text[:4000]
                    prov_b.append((a.doc_id, p.kapitel_id, p.id, s.num, 0, txt))
                    if txt:
                        fts_b.append((a.doc_id, "eu", pop, p.id, txt))
                    for r in s.refs:
                        cit_b.append((a.doc_id, p.id, s.num, r.raw, r.scope, r.target_doc_id, r.target_kind, r.paragraf or "", r.stk, r.nummer or "", ""))
            if i % 250 == 0:
                flush_batch(doc_b, prov_b, fts_b, cit_b, [])
                doc_b, prov_b, fts_b, cit_b = [], [], [], []
                print(f"  [db] eu {i:,}/{len(eu_entries):,} ({time.time() - t0:.1f}s)", flush=True)
        flush_batch(doc_b, prov_b, fts_b, cit_b, [])

    # 3. Extra Danish Binding Law, Treaties, Circulars, Skat Guidelines, FOB, Admin Rulings, Bills
    extra_bundles = [
        ("data/extra_danish_index.json", "data/xml_extra", "extra_danish"),
        ("data/fob_index.json", "data/xml_rulings", "fob"),
        ("data/admin_rulings_index.json", "data/xml_rulings", "admin_ruling"),
        ("data/bills_index.json", "data/xml_bills", "bill"),
    ]
    for idx_rel, dir_rel, corpus_name in extra_bundles:
        idx_p = ROOT / idx_rel
        if not idx_p.exists():
            continue
        entries = json.loads(idx_p.read_text(encoding="utf-8"))
        tasks = [(str(ROOT / dir_rel / f"{e['slug']}.xml"), e, corpus_name) for e in entries]
        print(f"[db] indexing {len(tasks):,} `{corpus_name}` XMLs ({workers} workers) ...", flush=True)
        doc_b, prov_b, fts_b, prec_b = [], [], [], []
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers, initializer=_init_xml_worker, initargs=(aliases,)) as pool:
            for i, res in enumerate(pool.map(_extract_generic_xml_doc, tasks, chunksize=64), 1):
                if res is None:
                    continue
                d, pr, ft, pc = res
                doc_b.append(d); prov_b.extend(pr); fts_b.extend(ft); prec_b.extend(pc)
                if i % 1500 == 0:
                    flush_batch(doc_b, prov_b, fts_b, [], prec_b)
                    doc_b, prov_b, fts_b, prec_b = [], [], [], []
                    print(f"  [db] {corpus_name} {i:,}/{len(tasks):,} ({time.time() - t0:.1f}s)", flush=True)
        flush_batch(doc_b, prov_b, fts_b, [], prec_b)

    # 3b. Docling-recovered pre-2007 / annex-only meta-only Danish documents
    rec_idx_p = ROOT / "data" / "recovered_meta_index.json"
    rec_dir = ROOT / "data" / "html_extra_pre2007"
    if rec_idx_p.exists() and rec_dir.exists():
        rec_entries = json.loads(rec_idx_p.read_text(encoding="utf-8"))
        print(f"[db] integrating {len(rec_entries):,} Docling-recovered pre-2007/annex Danish docs ...", flush=True)
        prov_b, fts_b, prec_b, upd_ids = [], [], [], []
        doc_meta_map = {
            r[0]: (r[1], r[2], r[3], r[4])
            for r in conn.execute("SELECT doc_id, corpus, popular_title, year, eli FROM documents WHERE has_body = 0").fetchall()
        }
        for i, entry in enumerate(rec_entries, 1):
            did = entry["doc_id"]
            if did not in doc_meta_map:
                continue
            md_p = rec_dir / entry["md_file"]
            if not md_p.exists():
                continue
            md_txt = md_p.read_text(encoding="utf-8", errors="replace").strip()
            if not md_txt:
                continue
            corpus_name, pop_title, yr, eli = doc_meta_map[did]
            pop = (pop_title or did)[:160]
            chunk_sz = 2500
            for c_idx in range(0, min(len(md_txt), 30000), chunk_sz):
                seg = md_txt[c_idx : c_idx + chunk_sz]
                sec_num = (c_idx // chunk_sz) + 1
                prov_b.append((did, "", f"sec{sec_num}", sec_num, 0, seg))
                fts_b.append((did, corpus_name, pop, f"sec{sec_num}", seg))
            upd_ids.append((did,))
            if i % 1000 == 0:
                flush_batch([], prov_b, fts_b, [], prec_b)
                conn.executemany("UPDATE documents SET has_body = 1 WHERE doc_id = ?", upd_ids)
                conn.commit()
                prov_b, fts_b, prec_b, upd_ids = [], [], [], []
        flush_batch([], prov_b, fts_b, [], prec_b)
        if upd_ids:
            conn.executemany("UPDATE documents SET has_body = 1 WHERE doc_id = ?", upd_ids)
            conn.commit()
        print(f"  [db] upgraded {len(rec_entries):,} meta-only docs with Docling Markdown ({time.time() - t0:.1f}s)", flush=True)

    # 3c. Skatteministeriet's live Den Juridiske Vejledning (Docling Markdown + ELI cross-links)
    skat_idx_p = ROOT / "data" / "skat_index.json"
    skat_dir = ROOT / "data" / "skat_jv"
    if skat_idx_p.exists() and skat_dir.exists():
        skat_entries = json.loads(skat_idx_p.read_text(encoding="utf-8"))
        print(f"[db] indexing {len(skat_entries):,} Skatteministeriet Den Juridiske Vejledning sections ...", flush=True)
        eli_link_re = re.compile(r"retsinformation\.dk/eli/(lta|ltc|mt|retsinfo)/(\d{4})/(\d+)", re.I)
        doc_b, prov_b, fts_b, prec_b = [], [], [], []
        for i, e in enumerate(skat_entries, 1):
            md_p = skat_dir / e["md_file"]
            if not md_p.exists():
                continue
            md_txt = md_p.read_text(encoding="utf-8", errors="replace").strip()
            if not md_txt:
                continue
            did = e["doc_id"]
            title = e.get("title") or did
            url = e.get("url") or ""
            sec_code = e.get("section_code") or "sec1"
            doc_b.append((did, "skat_jv", "Den juridiske vejledning", title[:240], title[:160], 2026, "Skatteministeriet", "Valid", url, None, 1, 0))
            chunk_sz = 2500
            for c_idx in range(0, min(len(md_txt), 25000), chunk_sz):
                seg = md_txt[c_idx : c_idx + chunk_sz]
                s_idx = (c_idx // chunk_sz) + 1
                pid = sec_code if s_idx == 1 else f"{sec_code}.{s_idx}"
                prov_b.append((did, sec_code[:3], pid, s_idx, 0, seg))
                fts_b.append((did, "skat_jv", title[:160], pid, seg))
            # Extract direct ELI hyperlinks embedded inside Docling Markdown -> precedent_links!
            seen_targets: set[str] = set()
            for m in eli_link_re.finditer(md_txt):
                tdid = f"{m.group(1).lower()}:{m.group(2)}:{m.group(3)}"
                if tdid not in seen_targets:
                    seen_targets.add(tdid)
                    pos = m.start()
                    snip = clean_ws(md_txt[max(0, pos - 90) : pos + 160])
                    prec_b.append((did, "skat_jv", title[:160], 2026, url, tdid, "", snip))
            if i % 1000 == 0:
                flush_batch(doc_b, prov_b, fts_b, [], prec_b)
                doc_b, prov_b, fts_b, prec_b = [], [], [], []
                print(f"  [db] skat_jv {i:,}/{len(skat_entries):,} ({time.time() - t0:.1f}s)", flush=True)
        flush_batch(doc_b, prov_b, fts_b, [], prec_b)

    # 3d. Danish SKM Court Judgments & Customs/VAT Tribunal Rulings (Docling Markdown + ELI cross-links)
    skm_idx_p = ROOT / "data" / "skm_cases_index.json"
    skm_dir = ROOT / "data" / "skm_cases"
    if skm_idx_p.exists() and skm_dir.exists():
        skm_entries = json.loads(skm_idx_p.read_text(encoding="utf-8"))
        print(f"[db] indexing {len(skm_entries):,} Danish SKM court & tribunal rulings ...", flush=True)
        eli_link_re = re.compile(r"retsinformation\.dk/eli/(lta|ltc|mt|retsinfo)/(\d{4})/(\d+)", re.I)
        doc_b, prov_b, fts_b, prec_b = [], [], [], []
        for i, e in enumerate(skm_entries, 1):
            md_p = skm_dir / e["md_file"]
            if not md_p.exists():
                continue
            md_txt = md_p.read_text(encoding="utf-8", errors="replace").strip()
            if not md_txt:
                continue
            did = e["doc_id"]
            title = e.get("title") or e.get("skm_code") or did
            url = e.get("url") or ""
            court = e.get("court") or "SKM"
            yr = int(e.get("year") or 0)
            doc_b.append((did, "skm_case", f"Dom/Afgørelse ({court})", title[:240], title[:160], yr, f"Domstol/Skat ({court})", "Valid", url, None, 1, 0))
            chunk_sz = 2500
            for c_idx in range(0, min(len(md_txt), 25000), chunk_sz):
                seg = md_txt[c_idx : c_idx + chunk_sz]
                s_idx = (c_idx // chunk_sz) + 1
                pid = f"sec{s_idx}"
                prov_b.append((did, court, pid, s_idx, 0, seg))
                fts_b.append((did, "skm_case", title[:160], pid, seg))
            # Extract statute citations & direct ELI hyperlinks -> precedent_links!
            seen_targets: set[Tuple[str, str]] = set()
            for m in eli_link_re.finditer(md_txt):
                tdid = f"{m.group(1).lower()}:{m.group(2)}:{m.group(3)}"
                key = (tdid, "")
                if key not in seen_targets:
                    seen_targets.add(key)
                    pos = m.start()
                    snip = clean_ws(md_txt[max(0, pos - 90) : pos + 160])
                    prec_b.append((did, "skm_case", title[:160], yr, url, tdid, "", snip))
            refs = extract_references(md_txt[:12000], did, "1", aliases, is_bek=False)
            for r in refs:
                if r.scope == "crossAct" and r.target_doc_id:
                    key = (r.target_doc_id, r.paragraf or "")
                    if key not in seen_targets:
                        seen_targets.add(key)
                        pos = md_txt.lower().find(r.raw.lower())
                        snip = clean_ws(md_txt[max(0, pos - 90) : pos + 170]) if pos >= 0 else clean_ws(md_txt[:200])
                        prec_b.append((did, "skm_case", title[:160], yr, url, r.target_doc_id, r.paragraf or "", snip))
            if i % 800 == 0:
                flush_batch(doc_b, prov_b, fts_b, [], prec_b)
                doc_b, prov_b, fts_b, prec_b = [], [], [], []
                print(f"  [db] skm_case {i:,}/{len(skm_entries):,} ({time.time() - t0:.1f}s)", flush=True)
        flush_batch(doc_b, prov_b, fts_b, [], prec_b)

    # 4. Formal F2 definitions
    f2_csv = ROOT / "results" / "f2-definitions.csv"
    if f2_csv.exists():
        with f2_csv.open("r", encoding="utf-8") as fh:
            rows = [(r["doc_id"], r["title"], r["kind"], r["paragraf"], r["stk"], r["term"], r["definition"]) for r in csv.DictReader(fh)]
        conn.executemany("INSERT INTO definitions VALUES (?,?,?,?,?,?,?)", rows)
        conn.commit()
        print(f"[db] loaded {len(rows):,} F2 statutory definitions", flush=True)

    conn.execute("ANALYZE;")
    conn.close()
    sz_mb = DB_PATH.stat().st_size / 1e6
    print(f"[db] DONE! Built {DB_PATH.relative_to(ROOT)} ({sz_mb:.1f} MB) in {time.time() - t0:.1f}s")


# --- Clean Deterministic JSON Tool API (used by CLI & Fine-Tuned Local M5 LLM) ---

# --- Bilingual Legal Bridge & Canonical Alias Resolution ---

_STOPWORDS = frozenset({
    "what", "does", "do", "can", "could", "would", "should", "will", "the", "a", "an",
    "of", "in", "on", "to", "for", "with", "by", "from", "about", "under", "into",
    "how", "why", "when", "where", "which", "who", "is", "are", "was", "were", "be",
    "been", "being", "if", "we", "i", "you", "they", "it", "this", "that", "there",
    "pass", "law", "laws", "act", "statute", "danish", "denmark", "say", "says",
    "work", "works", "happen", "happens", "removing", "remove", "change", "lower",
    "hvad", "hvis", "kan", "man", "vi", "jeg", "det", "den", "der", "som", "til",
    "for", "med", "fra", "om", "ved", "på", "af", "er", "var", "bliver", "hvordan",
    "hvilke", "lov", "love", "lovgivning", "dansk", "danske", "danmark", "siger",
    "støder", "imod", "findes", "regler", "bestemmelser", "paragraf", "paragraffer",
})

_EN_TO_DA_PHRASES: List[Tuple[str, str]] = [
    ("freedom of speech", "ytringsfrihed censur grundloven"),
    ("free speech", "ytringsfrihed censur grundloven"),
    ("freedom of expression", "ytringsfrihed grundloven"),
    ("freedom of assembly", "forsamlingsfrihed grundloven"),
    ("freedom of association", "foreningsfrihed grundloven"),
    ("freedom of religion", "religionsfrihed trossamfund grundloven"),
    ("municipal council", "kommunalbestyrelse vederlag"),
    ("city council", "kommunalbestyrelse"),
    ("statute of limitations", "forældelse forældelsesfrist"),
    ("criminal responsibility", "kriminel lavalder straffeloven"),
    ("age of criminal", "kriminel lavalder 15"),
    ("public access", "aktindsigt offentlighedsloven"),
    ("data protection", "databeskyttelse personoplysninger"),
    ("personal data", "personoplysninger databeskyttelse"),
    ("state aid", "statsstøtte gruppefritagelse"),
    ("corporate tax", "selskabsskat selskabsskatteloven"),
    ("income tax", "indkomstskat personskat"),
    ("property tax", "ejendomsskat ejendomsvurdering"),
    ("minimum tax", "minimumsbeskatning 15 procent"),
    ("money laundering", "hvidvask kundekendskab"),
    ("tax evasion", "skatteunddragelse skattesvig"),
    ("artificial intelligence", "kunstig intelligens højrisiko"),
]

_EN_TO_DA_WORDS: Dict[str, str] = {
    "expropriation": "ekspropriation ejendomsretten afstå erstatning",
    "expropriate": "ekspropriation ejendomsretten afstå",
    "constitution": "grundloven",
    "constitutional": "grundloven",
    "disqualification": "inhabilitet forvaltningsloven",
    "recusal": "inhabilitet forvaltningsloven",
    "conflict": "inhabilitet",
    "municipal": "kommunalbestyrelse kommune",
    "municipality": "kommune kommunalbestyrelse",
    "council": "kommunalbestyrelse regionsråd",
    "remuneration": "vederlag",
    "murder": "manddrab straffeloven",
    "homicide": "manddrab",
    "privacy": "personoplysninger databeskyttelse",
    "consent": "samtykke",
    "vat": "moms merværdiafgift",
    "groceries": "fødevarer moms",
    "food": "fødevarer",
    "tax": "skat skattelov",
    "taxes": "skat skatter",
    "taxation": "beskatning skat",
    "referendum": "folkeafstemning grundloven",
    "parliament": "folketinget",
    "citizenship": "indfødsret statsborgerskab",
    "immigration": "udlændingeloven opholdstilladelse",
    "environment": "miljøbeskyttelse forurening",
    "employment": "ansættelse arbejdsmiljø",
    "rent": "husleje lejeloven",
    "tenant": "lejer lejeloven",
    "landlord": "udlejer lejeloven",
    "confidentiality": "tavshedspligt",
    "hearing": "partshøring forvaltningsloven",
    "ombudsman": "ombudsmand forvaltningsloven",
    "bank": "kreditinstitut kapitalkrav",
    "banking": "kreditinstitut kapitalkrav",
    "speech": "ytringsfrihed",
    "censorship": "censur ytringsfrihed",
    "religion": "trossamfund grundloven",
    "property": "ejendomsret ekspropriation",
    "subsidy": "statsstøtte tilskud",
    "subsidies": "statsstøtte",
    "startup": "iværksætter virksomhed",
    "startups": "iværksætter virksomhed",
}

_EXTRA_DOC_ALIASES: Dict[str, str] = {
    "gdpr": "celex:32016R0679",
    "crr": "celex:32013R0575",
    "crd": "celex:32013L0036",
    "gber": "celex:32014R0651",
    "pillar two": "celex:32022L2523",
    "ai act": "celex:32024R1689",
    "tfeu": "celex:12016E/TXT",
    "teuf": "celex:12016E/TXT",
    "teu": "celex:12016M/TXT",
    "constitution": "lta:1953:169",
    "danish constitution": "lta:1953:169",
    "danmarks riges grundlov": "lta:1953:169",
    "penal code": "lta:2025:1294",
    "criminal code": "lta:2025:1294",
    "administrative procedure act": "lta:2014:433",
    "momsloven": "lta:2024:209",
    "selskabsskatteloven": "lta:2026:984",
    "minimumsbeskatningsloven": "lta:2025:1089",
    "skatteforvaltningsloven": "lta:2025:1500",
    "kildeskatteloven": "lta:2024:460",
    "personskatteloven": "lta:2021:1284",
    "retsplejeloven": "lta:2025:1298",
    "statsskatteloven": "lta:1922:149",
}

_ANNEX_III_RE = re.compile(
    r"\b(?:grocer(?:y|ies)|food(?:stuff)?s?|fødevarer|mad(?:varer)?|dagligvarer|"
    r"books?|bøger|medicine|medicin|pharmaceuticals?|lægemidler|"
    r"public\s+transport|kollektiv\s+trafik|water\s+supply|vandforsyning|newspaper|aviser)\b",
    re.IGNORECASE,
)


class LawQueryEngine:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        if not db_path.exists():
            raise FileNotFoundError(f"SQLite DB missing at {db_path}. Run `python3 tools/law_db.py --build` first.")
        self.conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        self.conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self.conn.close()

    def resolve_doc_id(self, raw_id: str) -> str:
        """Resolve a canonical `doc_id` OR popular Danish/English statute/EU name to its exact DB `doc_id`."""
        s = raw_id.strip().strip("`\"' ")
        if not s:
            return s
        # Fast exact check
        row = self.conn.execute("SELECT doc_id FROM documents WHERE doc_id = ?", (s,)).fetchone()
        if row:
            return row["doc_id"]
        low = s.lower()
        if low in DEFAULT_ACT_ALIASES:
            return DEFAULT_ACT_ALIASES[low]
        if low in _EXTRA_DOC_ALIASES:
            return _EXTRA_DOC_ALIASES[low]
        # Strip trailing Danish genitive -s (e.g. "straffelovens")
        if low.endswith("s") and low[:-1] in DEFAULT_ACT_ALIASES:
            return DEFAULT_ACT_ALIASES[low[:-1]]
        if low.endswith("s") and low[:-1] in _EXTRA_DOC_ALIASES:
            return _EXTRA_DOC_ALIASES[low[:-1]]
        # Dynamic title lookup prioritizing primary statutes & EU acts
        row = self.conn.execute(
            "SELECT doc_id FROM documents "
            "WHERE lower(popular_title) = ? OR lower(popular_title) LIKE ? OR lower(title) LIKE ? "
            "ORDER BY (lower(popular_title) = ?) DESC, "
            "CASE corpus WHEN 'statute' THEN 1 WHEN 'eu' THEN 2 WHEN 'bek' THEN 3 ELSE 4 END, "
            "year DESC LIMIT 1",
            (low, f"%{low}%", f"%{low}%", low),
        ).fetchone()
        return row["doc_id"] if row else s

    def corpus_stats(self) -> Dict[str, Any]:
        c = self.conn.cursor()
        by_corpus = {r[0]: r[1] for r in c.execute("SELECT corpus, COUNT(*) FROM documents GROUP BY corpus")}
        n_prov = c.execute("SELECT COUNT(*) FROM provisions").fetchone()[0]
        n_cit = c.execute("SELECT COUNT(*) FROM citations").fetchone()[0]
        n_def = c.execute("SELECT COUNT(*) FROM definitions").fetchone()[0]
        n_prec = c.execute("SELECT COUNT(*) FROM precedent_links").fetchone()[0]
        return {
            "totalDocuments": sum(by_corpus.values()),
            "byCorpus": by_corpus,
            "totalProvisions": n_prov,
            "totalCitations": n_cit,
            "totalDefinitions": n_def,
            "totalPrecedentLinks": n_prec,
        }

    def _expand_query_tokens(self, query: str) -> Tuple[List[str], List[str]]:
        """Return `(primary_tokens, expanded_danish_tokens)` with stopwords removed."""
        q_low = query.lower()
        added: List[str] = []
        for phrase, da_exp in _EN_TO_DA_PHRASES:
            if phrase in q_low:
                added.extend(da_exp.split())
        raw_toks = [t.lower() for t in re.findall(r"[A-Za-zÆØÅæøå0-9]+", query) if len(t) >= 2]
        content_toks: List[str] = []
        for t in raw_toks:
            if t in _STOPWORDS:
                continue
            if t in _EN_TO_DA_WORDS:
                added.extend(_EN_TO_DA_WORDS[t].split())
            else:
                content_toks.append(t)
        # Deduplicate while preserving order
        seen: set[str] = set()
        da_toks: List[str] = []
        for t in added + content_toks:
            if t not in seen and len(t) >= 2:
                seen.add(t)
                da_toks.append(t)
        return (content_toks[:8], da_toks[:10])

    def search_law(self, query: str, corpus: Optional[str] = None, limit: int = 8) -> List[Dict[str, Any]]:
        limit = min(max(1, limit), 20)
        # Detect if user explicitly named an iconic statute (e.g. "grundloven", "forvaltningsloven", "straffeloven", "gdpr")
        target_doc_filter: Optional[str] = None
        q_low = query.lower()
        for alias, did in (
            ("grundloven", "lta:1953:169"),
            ("forvaltningsloven", "lta:2014:433"),
            ("straffeloven", "lta:2025:1294"),
            ("offentlighedsloven", "lta:2020:145"),
            ("databeskyttelsesloven", "lta:2024:289"),
            ("momsloven", "lta:2024:209"),
            ("gdpr", "celex:32016R0679"),
        ):
            if re.search(rf"\b{alias}s?\b", q_low):
                target_doc_filter = did
                break

        content_toks, toks = self._expand_query_tokens(query)
        # Drop the matched act name from text tokens when filtering by doc_id so we match the topic inside that act!
        if target_doc_filter:
            act_words = {"grundloven", "grundlovens", "forvaltningsloven", "straffeloven", "offentlighedsloven", "databeskyttelsesloven", "momsloven", "gdpr"}
            toks = [t for t in toks if t not in act_words]
            content_toks = [t for t in content_toks if t not in act_words]
        if not toks:
            toks = [t for t in re.findall(r"[A-Za-zÆØÅæøå0-9]+", query) if len(t) >= 2][:8]
        if not toks:
            return []

        def run_match(fts_expr: str, doc_filter: Optional[str] = None) -> List[Dict[str, Any]]:
            # Rank by BM25 with authority boost for Grundloven, primary statutes, and EU acts
            sql = (
                "SELECT f.doc_id, f.corpus, f.title, f.paragraf_id, "
                "snippet(provisions_fts, 4, '[', ']', '…', 28) AS snippet, d.eli, d.year, d.status, "
                "(bm25(provisions_fts) "
                "  - CASE WHEN f.doc_id = 'lta:1953:169' THEN 6.0 "
                "         WHEN f.corpus = 'statute' THEN 3.5 "
                "         WHEN f.corpus = 'eu' THEN 2.0 "
                "         WHEN f.corpus IN ('fob', 'admin_ruling') THEN 1.0 "
                "         ELSE 0.0 END) AS adj_score "
                "FROM provisions_fts f JOIN documents d ON d.doc_id = f.doc_id "
                "WHERE provisions_fts MATCH ? "
            )
            params: List[Any] = [fts_expr]
            if doc_filter:
                sql += "AND f.doc_id = ? "
                params.append(doc_filter)
            elif corpus:
                sql += "AND f.corpus = ? "
                params.append(corpus)
            sql += "ORDER BY adj_score LIMIT ?"
            params.append(limit)
            rows = self.conn.execute(sql, params).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d.pop("adj_score", None)
                out.append(d)
            return out

        hits: List[Dict[str, Any]] = []
        # 1. If a specific iconic act was named, search inside it first (AND then OR)
        if target_doc_filter:
            hits = run_match(" ".join(f'"{t}"' for t in toks[:3]), doc_filter=target_doc_filter)
            if not hits:
                hits = run_match(" OR ".join(f'"{t}"' for t in toks[:8]), doc_filter=target_doc_filter)

        # 2. Global precision AND search
        if len(hits) < min(3, limit):
            tight = " ".join(f'"{t}"' for t in toks[:4])
            seen_keys = {(h["doc_id"], h["paragraf_id"]) for h in hits}
            for m in run_match(tight):
                k = (m["doc_id"], m["paragraf_id"])
                if k not in seen_keys:
                    seen_keys.add(k)
                    hits.append(m)

        # 3. Anchored AND+OR fallback (e.g., `"inhabilitet" AND ("kommunalbestyrelse" OR "kommune")`)
        if len(hits) < min(3, limit) and len(toks) > 1:
            seen_keys = {(h["doc_id"], h["paragraf_id"]) for h in hits}
            other = [t for t in toks[:8] if not content_toks or t != content_toks[0]]
            if content_toks and other:
                anchored = f'"{content_toks[0]}" AND (' + " OR ".join(f'"{t}"' for t in other) + ")"
                for m in run_match(anchored):
                    k = (m["doc_id"], m["paragraf_id"])
                    if k not in seen_keys:
                        seen_keys.add(k)
                        hits.append(m)
            if len(hits) < min(3, limit):
                relaxed = " OR ".join(f'"{t}"' for t in toks[:8])
                for m in run_match(relaxed):
                    k = (m["doc_id"], m["paragraf_id"])
                    if k not in seen_keys:
                        seen_keys.add(k)
                        hits.append(m)
                        if len(hits) >= limit:
                            break
        return hits[:limit]

    def get_provision(self, doc_id: str, paragraf: str, stk: Optional[int] = None) -> Dict[str, Any]:
        doc_id = self.resolve_doc_id(doc_id)
        doc = self.conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        if not doc:
            return {"error": f"Document {doc_id} not found"}
        pid = re.sub(r"^(?:§+|artikel|art\.?)\s*", "", paragraf.strip().lower()).rstrip(".").replace(" ", "")
        if stk is not None:
            rows = self.conn.execute(
                "SELECT kapitel_id, paragraf_id, stk_num, repealed, text FROM provisions WHERE doc_id=? AND paragraf_id=? AND stk_num=?",
                (doc_id, pid, stk),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT kapitel_id, paragraf_id, stk_num, repealed, text FROM provisions WHERE doc_id=? AND paragraf_id=? ORDER BY stk_num",
                (doc_id, pid),
            ).fetchall()
        return {
            "docId": doc["doc_id"],
            "title": doc["popular_title"] or doc["title"],
            "corpus": doc["corpus"],
            "status": doc["status"],
            "eli": doc["eli"],
            "hjemmelslovDocId": doc["hjemmelslov_doc_id"],
            "amendmentsCount": doc["amendments_count"],
            "paragraf": pid,
            "stykker": [dict(r) for r in rows],
        }

    def what_breaks_if_repealed(self, doc_id: str, paragraf: str, stk: Optional[int] = None, limit: int = 15) -> Dict[str, Any]:
        doc_id = self.resolve_doc_id(doc_id)
        pid = re.sub(r"^(?:§+|artikel|art\.?)\s*", "", paragraf.strip().lower()).rstrip(".").replace(" ", "")
        sql = (
            "SELECT c.source_doc_id, d.popular_title, d.corpus, c.source_paragraf, c.source_stk, c.raw "
            "FROM citations c JOIN documents d ON d.doc_id = c.source_doc_id "
            "WHERE c.target_doc_id = ? AND c.target_paragraf = ? "
            "AND NOT (c.source_doc_id = ? AND c.source_paragraf = ?) "
        )
        params: List[Any] = [doc_id, pid, doc_id, pid]
        if stk is not None:
            sql += "AND (c.target_stk IS NULL OR c.target_stk = ?) "
            params.append(stk)
        all_rows = [dict(r) for r in self.conn.execute(sql, params).fetchall()]
        beks = self.conn.execute(
            "SELECT COUNT(*) FROM documents WHERE hjemmelslov_doc_id = ?", (doc_id,)
        ).fetchone()[0]
        doc = self.conn.execute("SELECT popular_title, title FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        return {
            "targetDocId": doc_id,
            "targetTitle": (doc["popular_title"] or doc["title"]) if doc else doc_id,
            "targetParagraf": pid,
            "targetStk": stk,
            "brokenInboundCitations": len(all_rows),
            "affectedInstruments": len({r["source_doc_id"] for r in all_rows}),
            "delegatedBeksUnderSameAct": beks,
            "sampleInbound": all_rows[:limit],
        }

    def get_precedent(self, doc_id: str, paragraf: Optional[str] = None, limit: int = 10) -> List[Dict[str, Any]]:
        doc_id = self.resolve_doc_id(doc_id)
        sql = (
            "SELECT ruling_doc_id, ruling_corpus, ruling_title, ruling_year, ruling_eli, target_paragraf, snippet "
            "FROM precedent_links WHERE target_doc_id = ? "
        )
        params: List[Any] = [doc_id]
        if paragraf:
            pid = re.sub(r"^(?:§+|artikel|art\.?)\s*", "", paragraf.strip().lower()).rstrip(".").replace(" ", "")
            sql += "AND target_paragraf = ? "
            params.append(pid)
        sql += "ORDER BY ruling_year DESC LIMIT ?"
        params.append(min(max(1, limit), 25))
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def lookup_definition(self, term: str, limit: int = 10) -> List[Dict[str, Any]]:
        t = term.strip().lower()
        rows = self.conn.execute(
            "SELECT doc_id, title, kind, paragraf, stk, term, definition FROM definitions "
            "WHERE term = ? OR term LIKE ? ORDER BY (term = ?) DESC, kind = 'statute' DESC LIMIT ?",
            (t, f"%{t}%", t, min(max(1, limit), 20)),
        ).fetchall()
        return [dict(r) for r in rows]

    def run_lean_tax_thesis(self, thesis_json: Dict[str, Any]) -> Dict[str, Any]:
        # Accept either native Lean TaxPolicyThesis JSON or flat LLM tool schema
        if "title" in thesis_json and "targetRateBps" in thesis_json:
            payload = thesis_json
        else:
            tk = str(thesis_json.get("taxKind", "corporateIncome"))
            if tk not in ("personalIncome", "corporateIncome", "capitalGains", "vat", "payrollAmBidrag", "property", "energyExcise"):
                tk = "corporateIncome"
            tg = str(thesis_json.get("targetGroup", "allTaxpayers"))
            rate_pct = int(thesis_json.get("proposedRatePct", 15))
            desc = str(thesis_json.get("description") or "Tax policy thesis")
            recipient = "individuals" if tk == "personalIncome" else "undertakings"
            targeting_map: Dict[str, Any] = {
                "allTaxpayers": ["universal"],
                "specificSector": [{"sectorOrIndustry": {"name": "targeted sector"}}],
                "specificRegion": [{"geographicRegion": {"region": "targeted region"}}],
                "smallEnterprises": ["companySizeOrAge"],
                "nationalityOrResidency": ["danishCitizenshipOnly"],
                "religionOrDescent": [{"protectedClass": {"trait": "religion or descent"}}],
                "individualNamedEntity": ["namedTaxpayers"],
            }
            targeting = targeting_map.get(tg, ["universal"])
            if tg == "individualNamedEntity":
                recipient = "undertakings"
            elif tg == "religionOrDescent":
                recipient = "individuals"
            # Detect EU VAT Directive Annex III goods (groceries/food, books, medicine, etc.)
            annex_iii = bool(thesis_json.get("vatAnnexIIICategory", False)) or (
                tk == "vat" and bool(_ANNEX_III_RE.search(desc))
            )
            payload = {
                "title": desc,
                "instrument": "actOfFolketing" if bool(thesis_json.get("enactedByStatute", True)) else "executiveOrder",
                "taxKind": tk,
                "targetRateBps": max(0, rate_pct) * 100,
                "recipient": recipient,
                "targeting": targeting,
                "maxBenefitPerUndertakingEur3Yr": 300000 if bool(thesis_json.get("cappedUnderDeMinimis300kEur", False)) else None,
                "coveredByGBER": bool(thesis_json.get("structuredUnderGBER", False)),
                "notifiedToEUCommission": bool(thesis_json.get("notifiedToEUCommissionBeforeEntry", False)),
                "appliesToLargeMNEsOver750mEur": bool(thesis_json.get("affectsLargeMultinationalsOver750mEur", False)),
                "vatAnnexIIICategory": annex_iii,
                "meetsEUEnergyMinima": not (tk == "energyExcise" and rate_pct < 5),
            }
        proc = subprocess.run(
            [str(LEAN_EXE), "--test-thesis", "-"],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)

    def run_lean_customs_rep(self, scenario_json: Dict[str, Any]) -> Dict[str, Any]:
        """Run compiled Lean 4 pure-kernel Speditør-repræsentation verifier (`--test-customs -`)."""
        defaults: Dict[str, Any] = {
            "description": "Speditør-repræsentation (14 hjørner)",
            "intendedMode": "direct",
            "declaredRepInSubmission": True,
            "hasValidPowerOfAttorney": True,
            "isSubAgent": False,
            "masterPoaAllowsSubstitution": False,
            "clientEstablishedInEU": True,
            "forwarderEstablishedInEU": True,
            "forwarderHasAEOC": False,
            "operatingInOtherMemberState": False,
            "procedure": "importFreeCirculation",
            "phase": "declared",
            "incorrectDataProvided": False,
            "forwarderKnewOrShouldHaveKnown": False,
            "nonComplianceEvent": False,
            "coDebtorGrantedRemission": False,
            "lateDeclaration": False,
            "grossNegligenceOrIntent": False,
            "nonEUCountryHasMutualAssistance": False,
            "clientHasDanishVatRegistration": True,
            "forwarderActsAsFiscalVatRep": False,
            "usesForwarderCustomsCreditOrGuarantee": False,
            "isT1TransitPrincipal": False,
            "usesForwarderEIDRAuthorization": False,
            "listedAsCustomsExporterForNonEUClient": False,
            "cbamCoveredGoods": False,
            "forwarderIsAuthorizedCBAMDeclarant": False,
            "ecommerceLowValueUnder150Eur": False,
            "hasValidIOSSNumber": False,
            "usesSpecialArrangementsCourier": False,
            "eudrCoveredGoods": False,
            "hasValidEudrDdsReference": False,
            "dualUseOrSanctionedWithoutLicense": False,
            "hasWrittenNSABAndIndemnity": True,
        }
        payload = {**defaults, **{k: v for k, v in scenario_json.items() if k in defaults}}
        proc = subprocess.run(
            [str(LEAN_EXE), "--test-customs", "-"],
            input=json.dumps(payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)


def main() -> int:
    ap = argparse.ArgumentParser(description="Build or query the unified Danish + EU SQLite/Lean legal database.")
    ap.add_argument("--build", action="store_true", help="Build data/danish_law.sqlite from all scraped corpora")
    ap.add_argument("--stats", action="store_true", help="Print DB statistics")
    ap.add_argument("--search", type=str, help="Run BM25 FTS5 query")
    ap.add_argument("--corpus", type=str, default=None, help="Filter search by corpus (statute/bek/eu/extra_danish/fob/admin_ruling/bill)")
    ap.add_argument("--repeal", nargs=2, metavar=("DOC_ID", "PARAGRAF"), help="Check repeal blast radius")
    ap.add_argument("--precedent", nargs="+", metavar="ARG", help="Lookup FOB/Admin rulings: DOC_ID [PARAGRAF]")
    ap.add_argument("--define", type=str, help="Lookup F2 statutory definition")
    args = ap.parse_args()

    if args.build:
        build_database()
        return 0

    eng = LawQueryEngine()
    try:
        if args.stats:
            print(json.dumps(eng.corpus_stats(), indent=2, ensure_ascii=False))
        elif args.search:
            print(json.dumps(eng.search_law(args.search, corpus=args.corpus), indent=2, ensure_ascii=False))
        elif args.repeal:
            print(json.dumps(eng.what_breaks_if_repealed(args.repeal[0], args.repeal[1]), indent=2, ensure_ascii=False))
        elif args.precedent:
            did = args.precedent[0]
            par = args.precedent[1] if len(args.precedent) > 1 else None
            print(json.dumps(eng.get_precedent(did, par), indent=2, ensure_ascii=False))
        elif args.define:
            print(json.dumps(eng.lookup_definition(args.define), indent=2, ensure_ascii=False))
        else:
            ap.print_help()
    finally:
        eng.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

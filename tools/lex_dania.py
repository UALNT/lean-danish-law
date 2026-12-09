#!/usr/bin/env python3
"""LexDania 2.1 XML parser and Danish legal cross-reference extractor.

Parses official Retsinformation.dk XML documents into a normalized structural AST:
  Act -> Kapitel -> Paragraf (§) -> Stk -> Underpunkt (nr. / litra)
and extracts internal, cross-act, and external references using Danish statutory
citation grammar.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# Popular titles / genitives mapped to canonical corpus slugs for cross-act linking.
KNOWN_ACT_ALIASES: Dict[str, str] = {
    "forvaltningsloven": "forvaltningsloven",
    "forvaltningslovens": "forvaltningsloven",
    "offentlighedsloven": "offentlighedsloven",
    "offentlighedslovens": "offentlighedsloven",
    "lov om offentlighed i forvaltningen": "offentlighedsloven",
    "straffeloven": "straffeloven",
    "straffelovens": "straffeloven",
    "databeskyttelsesloven": "databeskyttelsesloven",
    "databeskyttelseslovens": "databeskyttelsesloven",
    "grundloven": "grundloven",
    "grundlovens": "grundloven",
}

# Common Danish statutes outside the starter corpus (tagged as external, not dangling internal).
EXTERNAL_STATUTE_CUES = (
    "retsplejeloven",
    "retsplejelovens",
    "databeskyttelsesforordningen",
    "databeskyttelsesforordningens",
    "persondataloven",
    "persondatalovens",
    "færdselsloven",
    "færdselslovens",
    "udlændingeloven",
    "udlændingelovens",
    "konkursloven",
    "konkurslovens",
    "selskabsloven",
    "selskabslovens",
    "markedsføringsloven",
    "markedsføringslovens",
    "ophavsretsloven",
    "ophavsretslovens",
    "våbenloven",
    "våbenlovens",
    "militær straffelov",
    "skatteforvaltningsloven",
    "kildeskatteloven",
    "tjenestemandsloven",
    "kommunestyrelsesloven",
    "folkeskoleloven",
    "sundhedsloven",
    "serviceloven",
    "barnets lov",
    "retssikkerhedsloven",
    "miljøoplysningsloven",
    "arkivloven",
    "medieansvarsloven",
    "lov om ",
    "lov nr.",
    "lovbekendtgørelse nr.",
    "bekendtgørelse nr.",
    "forordning ",
    "direktiv ",
)


@dataclass
class AmendmentRef:
    accn: str
    date: str
    title: str


@dataclass
class Underpunkt:
    kind: str  # "nummer" | "litra"
    label: str  # e.g. "1", "2", "a"
    text: str


@dataclass
class Reference:
    raw: str
    scope: str  # "internal" | "cross_act" | "external"
    target_act: str  # canonical slug or external label
    target_kind: str  # "paragraf" | "stk" | "nummer" | "kapitel" | "act"
    kapitel: Optional[str] = None
    paragraf: Optional[str] = None
    stk: Optional[int] = None
    nummer: Optional[str] = None


@dataclass
class Stk:
    num: int
    text: str
    repealed: bool
    underpunkter: List[Underpunkt] = field(default_factory=list)
    refs: List[Reference] = field(default_factory=list)


@dataclass
class Paragraf:
    id: str  # normalized canonical id, e.g. "1", "9a", "28-30"
    display: str  # e.g. "§ 9 a"
    kapitel_id: str
    repealed: bool
    stykker: List[Stk] = field(default_factory=list)


@dataclass
class Kapitel:
    id: str  # normalized canonical id, e.g. "1", "8a", "8b"
    display: str  # e.g. "Kapitel 8 b" or "1. kapitel"
    title: str
    afsnit: str = ""
    paragraf_ids: List[str] = field(default_factory=list)


@dataclass
class Act:
    slug: str
    module_name: str
    title: str
    popular_title: str
    doc_type: str
    accession_number: str
    eli: str
    year: int
    number: str
    dies_signi: str
    ministry: str
    status: str
    has_body: bool
    ikraft_count: int
    amendments: List[AmendmentRef] = field(default_factory=list)
    kapitler: List[Kapitel] = field(default_factory=list)
    paragraffer: List[Paragraf] = field(default_factory=list)


def clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def normalize_kapitel_id(explicatus: str) -> str:
    s = clean_ws(explicatus).lower()
    # "kapitel 8 b" -> "8b"
    m = re.match(r"kapitel\s+(\d+)\s*([a-z])?\.?$", s)
    if m:
        return m.group(1) + (m.group(2) or "")
    # "1. kapitel" / "12. kapitel" -> "1", "12"
    m = re.match(r"(\d+)\.?\s*([a-z])?\.?\s*kapitel$", s)
    if m:
        return m.group(1) + (m.group(2) or "")
    # fallback: digits + optional letter
    m = re.search(r"(\d+)\s*([a-z])?", s)
    if m:
        return m.group(1) + (m.group(2) or "")
    return s


def normalize_paragraf_id(raw_id: str) -> str:
    s = clean_ws(raw_id).lower()
    s = re.sub(r"^§+\s*", "", s).rstrip(".")
    # "9 a" -> "9a", "28 - 30" -> "28-30"
    s = re.sub(r"\s*-\s*", "-", s)
    s = re.sub(r"\s+", "", s)
    return s


def normalize_label(explicatus: str) -> str:
    s = clean_ws(explicatus)
    return s.rstrip(".)").strip()


def extract_text_without_footnotes(elem: ET.Element) -> str:
    parts: List[str] = []

    def walk(node: ET.Element) -> None:
        if node.tag in ("Footnote", "Explicatus"):
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(elem)
    return clean_ws(" ".join(parts))


def is_repealed_text(text: str) -> bool:
    t = clean_ws(text).lower().rstrip(".")
    return t in ("(ophævet)", "ophævet")


def expand_paragraf_range(start_str: str, end_str: str) -> List[str]:
    """Expand numeric range like ('19', '21') -> ['19', '20', '21'] when sane."""
    if start_str.isdigit() and end_str.isdigit():
        a, b = int(start_str), int(end_str)
        if 0 < a <= b and (b - a) <= 25:
            return [str(n) for n in range(a, b + 1)]
    # Letter range like 9a-9c
    m1 = re.match(r"^(\d+)([a-z])$", start_str)
    m2 = re.match(r"^(\d+)([a-z])$", end_str)
    if m1 and m2 and m1.group(1) == m2.group(1):
        c1, c2 = ord(m1.group(2)), ord(m2.group(2))
        if c1 <= c2 and (c2 - c1) <= 15:
            return [f"{m1.group(1)}{chr(c)}" for c in range(c1, c2 + 1)]
    return [start_str, end_str]


def _detect_trailing_act(after_text: str) -> Optional[Tuple[str, str]]:
    """Check if text immediately following a § citation specifies another Act.

    Handles trailing coordinated items such as `, 3 og 5, i lov nr. 429 ...`,
    `og kapitel 5 i barnets lov`, or `, jf. § 94, stk. 2, i lov om ...`.
    Returns (scope, target_act_slug_or_label) or None if it appears internal.
    """
    # Strip trailing coordinated list/sub-item suffixes before checking for `i <lov>`
    stripped = re.sub(
        r"^(?:(?:\s*,\s*|\s+og\s+|\s+eller\s+|\s*-\s*|\s*,?\s*jf\.\s+)(?:§§?\s*\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?|kapitel\s+\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?|stk\.\s*\d+(?:\s*-\s*\d+)?|nr\.\s*\d+(?:\s*-\s*\d+)?|\d+\.?\s*pkt\.|litra\s*[a-z]|\d+))*",
        "",
        after_text,
        flags=re.IGNORECASE,
    )
    tail = stripped.lstrip(" ,;:")
    low = tail.lower()
    if low.startswith("i denne lov"):
        return None
    # Put multi-char dot tokens (`nr.`, `stk.`, `31.`) BEFORE `[^,.;:()]` so `.` isn't split.
    m_in = re.match(r"^i\s+((?:nr\.|stk\.|\d+\.|[^,.;:()])+)", low)
    if not m_in:
        return None
    phrase = clean_ws(m_in.group(1))[:80]
    if phrase.startswith("denne lov") or phrase.startswith("loven"):
        return None
    for alias, slug in KNOWN_ACT_ALIASES.items():
        if phrase == alias or phrase.startswith(alias + " "):
            return ("cross_act", slug)
    for cue in EXTERNAL_STATUTE_CUES:
        if phrase.startswith(cue) or cue in phrase:
            return ("external", phrase[:60])
    return None


def _detect_preceding_act(before_text: str) -> Optional[Tuple[str, str]]:
    """Check if text immediately preceding `§` names another Act in genitive form.

    Handles coordinated chains like `straffelovens § 152 og §§ 152 c-152 f`
    as well as direct forms like `forvaltningslovens § 27` or `retsplejelovens § 781`.
    """
    # Strip preceding coordinated `§ ... og ` / `, ` clauses inside the same citation chain
    stripped = re.sub(
        r"(?:(?:§§?\s*\d+(?:\s*[a-z](?![a-zæøå]))?(?:\s*-\s*\d+(?:\s*[a-z](?![a-zæøå]))?)?(?:,\s*(?:stk\.|nr\.|litra|\d+\.?\s*pkt\.)[^,.;:]*)*)(?:\s*,\s*|\s+og\s+|\s+eller\s+))+$",
        "",
        before_text,
        flags=re.IGNORECASE,
    )
    head = stripped.rstrip(" ")
    low = head.lower()
    for alias, slug in KNOWN_ACT_ALIASES.items():
        if alias.endswith("s") and re.search(rf"(?:^|\W){re.escape(alias)}$", low):
            return ("cross_act", slug)
    for cue in EXTERNAL_STATUTE_CUES:
        if re.search(rf"(?:^|\W){re.escape(cue.strip())}$", low):
            return ("external", cue.strip())
    # Generic "...lovens §" pattern for other Danish statutes (not bare "lovens §", which means this act!)
    m_gen = re.search(r"\b([a-zæøå]{3,}lovens)$", low)
    if m_gen:
        word = m_gen.group(1)
        if word in KNOWN_ACT_ALIASES:
            return ("cross_act", KNOWN_ACT_ALIASES[word])
        return ("external", word)
    return None


# Regex patterns for Danish statutory citations.
# Note: letter suffix `[a-z]` requires a non-letter boundary ahead and excludes standalone
# Danish preposition `i` followed by a word (e.g. `§ 12 i forvaltningsloven`).
_PAR_NUM = r"\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?"

PAR_REF_RE = re.compile(
    rf"(?P<sym>§§?)\s*"
    rf"(?P<p1>{_PAR_NUM})"
    rf"(?:\s*-\s*(?P<p2>{_PAR_NUM}))?"
    r"(?:,\s*stk\.\s*(?P<stk>\d+))?"
    r"(?:,\s*nr\.\s*(?P<nr>\d+))?",
    re.IGNORECASE,
)

# Standalone `stk. N` reference (not preceded by `§ ... , `).
SELF_STK_RE = re.compile(
    r"(?<![§\d,])\bstk\.\s*(?P<stk>\d+)(?:,\s*nr\.\s*(?P<nr>\d+))?",
    re.IGNORECASE,
)

# Chapter references: `kapitel 2`, `kapitel 8 a`, `2. kapitel`.
KAP_REF_RE = re.compile(
    r"(?:\bkapitel\s+(?P<k1>\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?)\b|\b(?P<k2>\d+)\.\s*kapitel\b)",
    re.IGNORECASE,
)


def extract_references(text: str, current_act_slug: str, current_par_id: str) -> List[Reference]:
    """Extract Danish statutory cross-references from a provision's text."""
    refs: List[Reference] = []
    seen = set()
    par_spans: List[Tuple[int, int]] = []

    def add_ref(ref: Reference) -> None:
        key = (ref.scope, ref.target_act, ref.target_kind, ref.kapitel, ref.paragraf, ref.stk, ref.nummer)
        if key not in seen:
            seen.add(key)
            refs.append(ref)

    # 1. Explicit § / §§ references
    for m in PAR_REF_RE.finditer(text):
        par_spans.append((m.start(), m.end()))
        before = text[max(0, m.start() - 80) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 180)]

        # Check if this § belongs to another Act (preceding genitive or trailing "i <lov>")
        ext = _detect_preceding_act(before) or _detect_trailing_act(after)
        if ext is not None:
            scope, target_act = ext
            if scope == "cross_act" and target_act == current_act_slug:
                scope = "internal"
        else:
            scope = "internal"
            target_act = current_act_slug

        p1 = normalize_paragraf_id(m.group("p1"))
        p2 = normalize_paragraf_id(m.group("p2")) if m.group("p2") else None
        stk_val = int(m.group("stk")) if m.group("stk") else None
        nr_val = m.group("nr") if m.group("nr") else None

        targets = expand_paragraf_range(p1, p2) if p2 else [p1]
        for pid in targets:
            if nr_val is not None and stk_val is not None:
                tkind = "nummer"
            elif stk_val is not None:
                tkind = "stk"
            else:
                tkind = "paragraf"
            add_ref(
                Reference(
                    raw=clean_ws(m.group(0)),
                    scope=scope,
                    target_act=target_act,
                    target_kind=tkind,
                    paragraf=pid,
                    stk=stk_val,
                    nummer=nr_val,
                )
            )

    # 2. Standalone `stk. N` references (referring to another stk in the *current* §)
    for m in SELF_STK_RE.finditer(text):
        # Skip if overlapping or immediately following an explicit § match (e.g. `§ 12, stk. 1 og stk. 2`)
        if any(s <= m.start() < e for s, e in par_spans):
            continue
        before = text[max(0, m.start() - 40) : m.start()]
        # Skip constructs like "§ 12, stk. 1 og stk. 2" or "§ 12, stk. 1, 2. pkt., og stk. 3"
        if re.search(r"§\s*\d+[a-z]?[^.;:]{0,30}$", before):
            continue
        # Skip "artikel 6, stk. 1" (EU GDPR / treaty articles)
        if re.search(r"\bartikel\s+\d+[^.;:]{0,20}$", before, re.IGNORECASE):
            continue
        stk_val = int(m.group("stk"))
        nr_val = m.group("nr") if m.group("nr") else None
        add_ref(
            Reference(
                raw=clean_ws(m.group(0)),
                scope="internal",
                target_act=current_act_slug,
                target_kind="nummer" if nr_val else "stk",
                paragraf=current_par_id,
                stk=stk_val,
                nummer=nr_val,
            )
        )

    # 3. Chapter references (`kapitel 2`, `kapitel 8 a`, `5. kapitel`)
    for m in KAP_REF_RE.finditer(text):
        before = text[max(0, m.start() - 45) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 70)]
        ext = _detect_preceding_act(before) or _detect_trailing_act(after)
        # Skip EU regulation chapter citations ("forordningens kapitel IV", "databeskyttelsesforordningens kapitel")
        if re.search(r"forordning(?:en|ens)\s*$", before, re.IGNORECASE):
            continue
        if ext is not None:
            scope, target_act = ext
            if scope == "cross_act" and target_act == current_act_slug:
                scope = "internal"
        else:
            scope = "internal"
            target_act = current_act_slug

        raw_k = m.group("k1") or m.group("k2") or ""
        kid = re.sub(r"\s+", "", raw_k.lower())
        add_ref(
            Reference(
                raw=clean_ws(m.group(0)),
                scope=scope,
                target_act=target_act,
                target_kind="kapitel",
                kapitel=kid,
            )
        )

    return refs


def parse_amendments(meta: ET.Element) -> List[AmendmentRef]:
    by_id: Dict[str, Dict[str, str]] = {}
    for child in meta:
        if child.tag == "Change":
            cid = child.attrib.get("id", "")
            by_id.setdefault(cid, {"accn": "", "date": "", "title": ""})
        elif child.tag in ("Ref_Accn", "Ref_Af", "Ref_Text"):
            ref_id = child.attrib.get("REFid", "")
            entry = by_id.setdefault(ref_id, {"accn": "", "date": "", "title": ""})
            val = clean_ws(child.text or "")
            if child.tag == "Ref_Accn":
                entry["accn"] = val
            elif child.tag == "Ref_Af":
                entry["date"] = val
            elif child.tag == "Ref_Text":
                entry["title"] = val
    return [
        AmendmentRef(accn=v["accn"], date=v["date"], title=v["title"])
        for v in by_id.values()
        if v["accn"] or v["title"]
    ]


def parse_lexdania_xml(xml_path: Path, slug: str, module_name: str, eli: str) -> Act:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    meta = root.find("Meta")
    if meta is None:
        raise ValueError(f"Missing <Meta> in {xml_path}")

    title = clean_ws(meta.findtext("DocumentTitle") or slug)
    popular_title = clean_ws(meta.findtext("PopularTitle") or module_name)
    doc_type = clean_ws(meta.findtext("DocumentType") or "")
    accn = clean_ws(meta.findtext("AccessionNumber") or "")
    year_txt = clean_ws(meta.findtext("Year") or "0")
    year = int(year_txt) if year_txt.isdigit() else 0
    number = clean_ws(meta.findtext("Number") or "")
    dies_signi = clean_ws(meta.findtext("DiesSigni") or "")
    ministry = clean_ws(meta.findtext("Ministry") or "")
    status = clean_ws(meta.findtext("Status") or "")
    amendments = parse_amendments(meta)

    indhold = root.find("DokumentIndhold")
    if indhold is None:
        return Act(
            slug=slug,
            module_name=module_name,
            title=title,
            popular_title=popular_title,
            doc_type=doc_type,
            accession_number=accn,
            eli=eli,
            year=year,
            number=number,
            dies_signi=dies_signi,
            ministry=ministry,
            status=status,
            has_body=False,
            ikraft_count=0,
            amendments=amendments,
        )

    ikraft_count = len(indhold.findall("Ikraft"))
    bog = indhold.find("Bog")
    body_root = bog if bog is not None else indhold

    kapitler: List[Kapitel] = []
    paragraffer: List[Paragraf] = []

    def parse_paragraf(par_elem: ET.Element, kap_id: str) -> Paragraf:
        explicatus = clean_ws(par_elem.findtext("Explicatus") or "")
        local_id = par_elem.attrib.get("localId") or explicatus
        pid = normalize_paragraf_id(local_id)
        display = explicatus.rstrip(".") if explicatus else f"§ {pid}"

        stykker: List[Stk] = []
        stk_elems = par_elem.findall("Stk")
        for idx, stk_elem in enumerate(stk_elems, start=1):
            stk_expl = clean_ws(stk_elem.findtext("Explicatus") or "")
            m_stk = re.search(r"(\d+)", stk_expl)
            stk_num = int(m_stk.group(1)) if m_stk else idx

            # Extract underpunkter (Nummer / Litra)
            underpunkter: List[Underpunkt] = []
            for ind in stk_elem.iter("Indentatio"):
                forma = (ind.attrib.get("formaInd") or "").lower()
                if forma in ("nummer", "litra"):
                    lbl = normalize_label(ind.findtext("Explicatus") or "")
                    utext = extract_text_without_footnotes(ind)
                    underpunkter.append(Underpunkt(kind=forma, label=lbl, text=utext))

            full_stk_text = extract_text_without_footnotes(stk_elem)
            stk_repealed = is_repealed_text(full_stk_text)
            refs = extract_references(full_stk_text, slug, pid)
            stykker.append(
                Stk(
                    num=stk_num,
                    text=full_stk_text,
                    repealed=stk_repealed,
                    underpunkter=underpunkter,
                    refs=refs,
                )
            )

        # Handle repealed paragraphs without <Stk> or where all stykker are (Ophævet)
        raw_par_text = extract_text_without_footnotes(par_elem)
        par_repealed = (
            (len(stykker) > 0 and all(s.repealed for s in stykker))
            or (len(stykker) == 0 and is_repealed_text(raw_par_text))
        )
        return Paragraf(
            id=pid,
            display=display,
            kapitel_id=kap_id,
            repealed=par_repealed,
            stykker=stykker,
        )

    for afs in body_root.findall("Afsnit"):
        afs_rubrica = clean_ws("".join(afs.find("Rubrica").itertext())) if afs.find("Rubrica") is not None else ""
        kaps = afs.findall("Kapitel")
        if kaps:
            for kap_elem in kaps:
                kap_expl = clean_ws(kap_elem.findtext("Explicatus") or "")
                kid = normalize_kapitel_id(kap_expl)
                rub_elem = kap_elem.find("Rubrica")
                ktitle = clean_ws("".join(rub_elem.itertext())) if rub_elem is not None else ""
                p_ids: List[str] = []
                for par_elem in kap_elem.iter("Paragraf"):
                    par = parse_paragraf(par_elem, kid)
                    p_ids.append(par.id)
                    paragraffer.append(par)
                kapitler.append(
                    Kapitel(
                        id=kid,
                        display=kap_expl or f"Kapitel {kid}",
                        title=ktitle,
                        afsnit=afs_rubrica,
                        paragraf_ids=p_ids,
                    )
                )
        else:
            # Acts without chapters directly have ParagrafGruppe under Afsnit
            p_ids = []
            for par_elem in afs.iter("Paragraf"):
                par = parse_paragraf(par_elem, "")
                p_ids.append(par.id)
                paragraffer.append(par)
            if p_ids:
                kapitler.append(Kapitel(id="", display="", title=afs_rubrica, afsnit=afs_rubrica, paragraf_ids=p_ids))

    return Act(
        slug=slug,
        module_name=module_name,
        title=title,
        popular_title=popular_title,
        doc_type=doc_type,
        accession_number=accn,
        eli=eli,
        year=year,
        number=number,
        dies_signi=dies_signi,
        ministry=ministry,
        status=status,
        has_body=True,
        ikraft_count=ikraft_count,
        amendments=amendments,
        kapitler=kapitler,
        paragraffer=paragraffer,
    )

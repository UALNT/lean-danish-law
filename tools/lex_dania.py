#!/usr/bin/env python3
"""LexDania 2.1 XML parser and Danish legal cross-reference extractor.

Supports the full corpus of Danish primary statutes (LOVH + LBKH) and
executive orders (BEKH) from Retsinformation.dk:
  - Multi-<Bog> documents
  - Exclusion of <Ikraft> transitional blocks and embedded <Aendring> paragraphs
  - Dynamic cross-act alias resolution across all in-force Danish statutes
  - Danish statutory citation grammar (Kapitel, §, stk., nr./litra, ranges, genitives)
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# Default fallback aliases when running on a small subset without a full index.
DEFAULT_ACT_ALIASES: Dict[str, str] = {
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

# External / EU / repealed statute cues outside the current corpus.
EXTERNAL_STATUTE_CUES = (
    "databeskyttelsesforordningen",
    "databeskyttelsesforordningens",
    "persondataloven",
    "persondatalovens",
    "forordning ",
    "direktiv ",
    "traktat",
    "konvention",
    "lov nr.",
    "lovbekendtgørelse nr.",
    "bekendtgørelse nr.",
    "anordning nr.",
    "cirkulære nr.",
    "lov om ",
)

# XML container tags whose nested <Paragraf> elements belong to OTHER acts
# (consequential amendments / commencement clauses) rather than this statute.
EXCLUDED_PARAGRAF_CONTAINERS = frozenset(
    {
        "Aendring",
        "AendringCentreretParagraf",
        "AendringNyTekst",
        "AendringAktion",
        "AendringDefinition",
        "Ikraft",
        "IkraftCentreretParagraf",
        "Bilag",
    }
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
    # Strip soft hyphens (\xad) that occasionally appear in LexDania XML
    return re.sub(r"\s+", " ", text.replace("\xa0", " ").replace("\xad", "")).strip()


def normalize_kapitel_id(explicatus: str) -> str:
    s = clean_ws(explicatus).lower()
    m = re.match(r"kapitel\s+(\d+)\s*([a-z])?\.?$", s)
    if m:
        return m.group(1) + (m.group(2) or "")
    m = re.match(r"(\d+)\.?\s*([a-z])?\.?\s*kapitel$", s)
    if m:
        return m.group(1) + (m.group(2) or "")
    m = re.search(r"(\d+)\s*([a-z])?", s)
    if m:
        return m.group(1) + (m.group(2) or "")
    return s


def normalize_paragraf_id(raw_id: str) -> str:
    s = clean_ws(raw_id).lower()
    s = re.sub(r"^§+\s*", "", s).rstrip(".")
    s = re.sub(r"\s*-\s*", "-", s)
    s = re.sub(r"\s+", "", s)
    return s


def normalize_label(explicatus: str) -> str:
    s = clean_ws(explicatus)
    return s.rstrip(".)").strip()


def extract_text_without_footnotes(elem: ET.Element) -> str:
    parts: List[str] = []

    def walk(node: ET.Element) -> None:
        if node.tag in ("Footnote", "Nota", "Notatus", "Explicatus"):
            return
        if node.tag in EXCLUDED_PARAGRAF_CONTAINERS:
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
    return t in ("(ophævet)", "ophævet", "(bortfaldet)", "(udgået)")


def expand_paragraf_range(start_str: str, end_str: str) -> List[str]:
    """Expand numeric or letter range like ('19', '21') or ('152c', '152f')."""
    if start_str.isdigit() and end_str.isdigit():
        a, b = int(start_str), int(end_str)
        if 0 < a <= b and (b - a) <= 25:
            return [str(n) for n in range(a, b + 1)]
    m1 = re.match(r"^(\d+)([a-z])$", start_str)
    m2 = re.match(r"^(\d+)([a-z])$", end_str)
    if m1 and m2 and m1.group(1) == m2.group(1):
        c1, c2 = ord(m1.group(2)), ord(m2.group(2))
        if c1 <= c2 and (c2 - c1) <= 15:
            return [f"{m1.group(1)}{chr(c)}" for c in range(c1, c2 + 1)]
    return [start_str, end_str]


def build_alias_table(index_entries: List[Dict]) -> Dict[str, str]:
    """Build a canonical Danish title -> slug lookup table from all in-force statutes.

    Prefers consolidated Lovbekendtgørelser (LBKH) over older Lov (LOVH), and newer
    publication years over older ones when aliases collide.
    """
    scored: Dict[str, Tuple[int, str]] = {}

    def register(name: str, slug: str, score: int) -> None:
        key = clean_ws(name).lower().rstrip(".")
        if len(key) < 4 or key in ("loven", "lov", "denne lov"):
            return
        prev = scored.get(key)
        if prev is None or score > prev[0]:
            scored[key] = (score, slug)
        # Register Danish genitive ("...lovens") if applicable
        if key.endswith("loven"):
            gen = key + "s"
            prev_g = scored.get(gen)
            if prev_g is None or score > prev_g[0]:
                scored[gen] = (score, slug)

    for entry in index_entries:
        slug = entry["slug"]
        eli_code = entry.get("documentTypeEliCode", "")
        # Extract year from slug `lta_YYYY_NNN`
        m_yr = re.search(r"_(\d{4})_", slug)
        year = int(m_yr.group(1)) if m_yr else 0
        # Prefer LBKH (consolidated act) + newer year
        score = (10000 if eli_code == "LBKH" else 0) + year

        pop = clean_ws(entry.get("popularTitle") or "")
        if pop:
            register(pop, slug, score + 500)

        title = clean_ws(entry.get("title") or "")
        # Extract parenthesized short title e.g. "Bekendtgørelse af lov om ... (databeskyttelsesloven)"
        m_paren = re.search(r"\(([^()]{4,60})\)\s*$", title)
        if m_paren:
            inner = clean_ws(m_paren.group(1))
            if not inner.startswith("*"):
                register(inner, slug, score + 300)

        # Strip "Bekendtgørelse af " prefix to register "lov om ..." and short names like "straffeloven"
        base = re.sub(r"^bekendtgørelse af\s+", "", title, flags=re.IGNORECASE)
        base = re.sub(r"\s*\([^()]*\)\s*$", "", base).strip()
        if base:
            register(base, slug, score)

    return {k: v[1] for k, v in scored.items()}


def _is_historical_or_territorial_override(before: str, after: str) -> bool:
    """Detect explicit citations to repealed/prior statutory versions or Faroese/Greenlandic
    royal decrees whose section numbering differs from current mainland Danish LBKs."""
    b_low = before.lower()
    a_low = after.lower()
    if re.search(r"\b(?:den|de|det)\s+(?:tidligere|hidtidige|ophævede|ældre)\b[^.;:]{0,45}$", b_low):
        return True
    if re.search(r"^[^.;:]{0,60}\bi\s+den\s+(?:før|indtil|tidligere|hidtil)\b", a_low):
        return True
    if re.search(r"^[^.;:]{0,90}\bsom\s+sat\s+i\s+kraft\s+for\s+(?:færøerne|grønland)\b", a_low):
        return True
    if re.search(r"^[^.;:]{0,90}\bfor\s+(?:færøerne|grønland)\s+ved\s+kongelig\s+anordning\b", a_low):
        return True
    return False


def _detect_trailing_act(after_text: str, aliases: Dict[str, str]) -> Optional[Tuple[str, str]]:
    """Check if text immediately following a § citation specifies another Act."""
    # Strip trailing coordinated items including `eller inddrages efter § 19, stk. 1,`
    stripped = re.sub(
        r"^(?:(?:\s*,\s*|\s+og\s+|\s+eller\s+|\s*-\s*|\s*,?\s*jf\.\s+|\s+om\s+[a-zæøå\s]{2,35}?(?=,|\s+og\s+|\s+i\s+))(?:§§?\s*\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?|kapitel\s+\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?|stk\.\s*\d+(?:\s*-\s*\d+)?|nr\.\s*\d+(?:\s*-\s*\d+)?|\d+\.?\s*pkt\.|litra\s*[a-z]|\d+))*",
        "",
        after_text,
        flags=re.IGNORECASE,
    )
    tail = stripped.lstrip(" ,;:")
    low = tail.lower()
    if low.startswith("i denne lov"):
        return None
    m_in = re.match(r"^i\s+((?:nr\.|stk\.|\d+\.|[^,.;:()])+)", low)
    if not m_in:
        return None
    phrase = clean_ws(m_in.group(1))[:100]
    if phrase.startswith("denne lov") or phrase.startswith("loven ") or phrase == "loven":
        return None

    # Territorial override: `i udlændingeloven som sat i kraft for Færøerne` -> external decree
    if re.search(r"\bsom\s+sat\s+i\s+kraft\s+for\s+(?:færøerne|grønland)\b", phrase):
        return ("external", phrase[:60])

    # Exact or longest-prefix match against known in-force Danish statutes
    if phrase in aliases:
        return ("cross_act", aliases[phrase])
    words = phrase.split()
    for n in range(min(len(words), 8), 0, -1):
        cand = " ".join(words[:n])
        if cand in aliases:
            return ("cross_act", aliases[cand])

    for cue in EXTERNAL_STATUTE_CUES:
        if phrase.startswith(cue) or cue in phrase:
            return ("external", phrase[:60])
    if words and words[0].endswith("loven") and len(words[0]) > 6:
        return ("external", words[0])
    return None


def _detect_preceding_act(before_text: str, aliases: Dict[str, str]) -> Optional[Tuple[str, str]]:
    """Check if text immediately preceding `§` or `kapitel` names another Act."""
    # Strip preceding coordinated citation chains, including short topic glosses like
    # `skatteforvaltningslovens § 13 om Landsskatterettens virke og `
    stripped = re.sub(
        r"(?:(?:(?:§§?\s*\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?(?:\s*-\s*\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?)?|kapitel\s+\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?)(?:,\s*(?:stk\.|nr\.|litra|\d+\.?\s*pkt\.)[^,.;:]*)*(?:\s+om\s+[^,.;:]{2,45})?)(?:\s*,\s*|\s+og\s+|\s+eller\s+))+$",
        "",
        before_text,
        flags=re.IGNORECASE,
    )
    head = stripped.rstrip(" ")
    low = head.lower()

    # 1. Anaphoric references to a previously named external statute (`samme lovs § 28`, `nævnte lovs §§ 57`)
    if re.search(r"\b(?:samme|nævnte|ovennævnte|sidstnævnte|førstnævnte|denne\s+sidstnævnte)\s+lovs$", low):
        return ("external", "anaphoric_external_act")

    # 1b. Classic Danish alias `borgerlig straffelov(s)` -> straffeloven
    if re.search(r"\bborgerlig\s+straffelovs$", low):
        if "straffelovens" in aliases:
            return ("cross_act", aliases["straffelovens"])
        return ("external", "borgerlig straffelov")

    # 1c. Single-word genitive (`straffelovens`, `retsplejelovens`, `sølovens`, etc.)
    m_gen = re.search(r"\b([a-zæøå]{2,}lovens)$", low)
    if m_gen:
        word = m_gen.group(1)
        if word in aliases:
            return ("cross_act", aliases[word])
        if word != "lovens":
            return ("external", word)

    # 2. Historical numbered act before `§`: `lov nr. 156 af 27. maj 1908 § 1`
    m_num = re.search(r"\b((?:lov|lovbekendtgørelse|bekendtgørelse|anordning)\s+nr\.\s*\d+\s+af\s+\d+\.\s*[a-zæøå]+\s+\d{4})$", low)
    if m_num:
        return ("external", m_num.group(1)[:60])

    # 3. Non-genitive `lov om <Title> § X` (e.g. `lov om Arbejdsmarkedets Tillægspension § 2 a`)
    m_lov_om = re.search(r"\b(lov\s+om\s+[a-zæøå0-9\s\-]{3,70})$", low)
    if m_lov_om:
        phrase = clean_ws(m_lov_om.group(1))
        if phrase in aliases:
            return ("cross_act", aliases[phrase])
        words = phrase.split()
        for n in range(min(len(words), 10), 2, -1):
            cand = " ".join(words[:n])
            if cand in aliases:
                return ("cross_act", aliases[cand])
        return ("external", phrase[:60])

    for cue in EXTERNAL_STATUTE_CUES:
        c = cue.strip()
        if c and re.search(rf"(?:^|\W){re.escape(c)}$", low):
            return ("external", c)
    return None


# Regex patterns for Danish statutory citations.
_PAR_NUM = r"\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?"

PAR_REF_RE = re.compile(
    rf"(?P<sym>§§?)\s*"
    rf"(?P<p1>{_PAR_NUM})"
    rf"(?:\s*-\s*(?P<p2>{_PAR_NUM}))?"
    r"(?:,\s*stk\.\s*(?P<stk>\d+))?"
    r"(?:,\s*nr\.\s*(?P<nr>\d+))?",
    re.IGNORECASE,
)

SELF_STK_RE = re.compile(
    r"(?<![§\d,])\bstk\.\s*(?P<stk>\d+)(?:,\s*nr\.\s*(?P<nr>\d+))?",
    re.IGNORECASE,
)

KAP_REF_RE = re.compile(
    r"(?:\bkapitel\s+(?P<k1>\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?)\b|\b(?P<k2>\d+)\.\s*kapitel\b)",
    re.IGNORECASE,
)


def extract_references(
    text: str,
    current_act_slug: str,
    current_par_id: str,
    aliases: Optional[Dict[str, str]] = None,
) -> List[Reference]:
    """Extract Danish statutory cross-references from a provision's text."""
    act_aliases = aliases if aliases is not None else DEFAULT_ACT_ALIASES
    refs: List[Reference] = []
    seen = set()
    par_spans: List[Tuple[int, int]] = []

    def add_ref(ref: Reference) -> None:
        key = (ref.scope, ref.target_act, ref.target_kind, ref.kapitel, ref.paragraf, ref.stk, ref.nummer)
        if key not in seen:
            seen.add(key)
            refs.append(ref)

    # Skip pure amending clauses inside a LOVH ("I lov om ..., foretages følgende ændringer:")
    if re.match(r"^I\s+(?:lov|lovbekendtgørelse|bekendtgørelse|anordning)\b", text):
        return refs

    # Track explicit § matches (end_pos, scope, target_act, paragraf_id) so coordinated
    # follow-up `stk. N` items (e.g. `§ 10, stk. 3, 2. pkt., og stk. 10`) bind to `§ 10`
    # instead of wrongly binding to `current_par_id`.
    par_contexts: List[Tuple[int, str, str, str]] = []

    # 1. Explicit § / §§ references
    for m in PAR_REF_RE.finditer(text):
        par_spans.append((m.start(), m.end()))
        before = text[max(0, m.start() - 110) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 200)]

        if _is_historical_or_territorial_override(before, after):
            scope, target_act = ("external", "historical_or_territorial")
        else:
            ext = _detect_preceding_act(before, act_aliases) or _detect_trailing_act(after, act_aliases)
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
        par_contexts.append((m.end(), scope, target_act, targets[-1]))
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

    # 2. Standalone or coordinated `stk. N` references
    _COORD_BRIDGE_RE = re.compile(
        r"^(?:[\s,;-]|og|eller|jf\.?|dog|samt|henholdsvis|stk\.?\s*\d+(?:\s*-\s*\d+)?|nr\.?\s*\d+(?:\s*-\s*\d+)?|\d+\.?\s*(?:og\s*\d+\.?\s*)?pkt\.?|litra\s*[a-z](?:\s*-\s*[a-z])?|\d+(?:\s*-\s*\d+)?|[a-z]\))+?$",
        re.IGNORECASE,
    )
    for m in SELF_STK_RE.finditer(text):
        if any(s <= m.start() < e for s, e in par_spans):
            continue
        before = text[max(0, m.start() - 80) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 140)]
        # Skip EU article / pkt / historical subsections
        if re.search(r"\b(?:artikel|art\.)\s+\d+[^.;:]{0,40}$", before, re.IGNORECASE):
            continue
        if _is_historical_or_territorial_override(before, after):
            continue

        stk_val = int(m.group("stk"))
        nr_val = m.group("nr") if m.group("nr") else None

        # Check if this `stk.` directly continues a preceding explicit `§` citation chain
        bound_ctx = None
        for end_pos, c_scope, c_act, c_pid in reversed(par_contexts):
            if end_pos <= m.start():
                between = text[end_pos : m.start()]
                if len(between) <= 80 and _COORD_BRIDGE_RE.match(between):
                    bound_ctx = (c_scope, c_act, c_pid)
                break

        if bound_ctx is not None:
            c_scope, c_act, c_pid = bound_ctx
            add_ref(
                Reference(
                    raw=clean_ws(m.group(0)),
                    scope=c_scope,
                    target_act=c_act,
                    target_kind="nummer" if nr_val else "stk",
                    paragraf=c_pid,
                    stk=stk_val,
                    nummer=nr_val,
                )
            )
        else:
            # Skip if trailing text clearly binds this stk to an external/other act
            ext = _detect_trailing_act(after, act_aliases)
            if ext is not None and ext[0] == "external":
                continue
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
        before = text[max(0, m.start() - 100) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 100)]
        if re.search(r"(?:forordning(?:en|ens)|direktiv(?:et|ets)|traktat(?:en|ens)|bilag\s+\w+)\s*$", before, re.IGNORECASE):
            continue
        if _is_historical_or_territorial_override(before, after):
            scope, target_act = ("external", "historical_or_territorial")
        else:
            ext = _detect_preceding_act(before, act_aliases) or _detect_trailing_act(after, act_aliases)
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


def _iter_own_paragraffer(node: ET.Element) -> List[ET.Element]:
    """Collect `<Paragraf>` elements inside `node`, skipping embedded amendment/ikraft blocks."""
    out: List[ET.Element] = []

    def walk(el: ET.Element) -> None:
        if el.tag in EXCLUDED_PARAGRAF_CONTAINERS:
            return
        if el.tag == "Paragraf":
            out.append(el)
            return  # Never descend into nested <Paragraf> inside an amending <Paragraf>
        for child in el:
            walk(child)

    walk(node)
    return out


def parse_lexdania_xml(
    xml_path: Path,
    slug: str,
    module_name: str,
    eli: str,
    aliases: Optional[Dict[str, str]] = None,
) -> Act:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    meta = root.find("Meta")
    if meta is None:
        raise ValueError(f"Missing <Meta> in {xml_path}")

    title = clean_ws(meta.findtext("DocumentTitle") or slug)
    popular_title = clean_ws(meta.findtext("PopularTitle") or "") or title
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
    bogs = indhold.findall("Bog")
    containers = bogs if bogs else [indhold]

    kapitler: List[Kapitel] = []
    paragraffer: List[Paragraf] = []
    seen_par_ids: Dict[str, int] = {}

    def parse_paragraf(par_elem: ET.Element, kap_id: str) -> Optional[Paragraf]:
        explicatus = clean_ws(par_elem.findtext("Explicatus") or "")
        local_id = par_elem.attrib.get("localId") or explicatus
        pid = normalize_paragraf_id(local_id)
        # Skip legacy pre-LexDania royal preambles stuffed into <Paragraf> (e.g. `vichristiandentiende`)
        if not pid or not pid[0].isdigit():
            return None
        # Deduplicate rare malformed/repeated § ids deterministically
        if pid in seen_par_ids:
            seen_par_ids[pid] += 1
            pid = f"{pid}#{seen_par_ids[pid]}"
        else:
            seen_par_ids[pid] = 1

        display = explicatus.rstrip(".") if explicatus else f"§ {pid}"
        stykker: List[Stk] = []
        stk_elems = par_elem.findall("Stk")
        for idx, stk_elem in enumerate(stk_elems, start=1):
            stk_expl = clean_ws(stk_elem.findtext("Explicatus") or "")
            m_range = re.match(r"^stk\.?\s*(\d+)\s*-\s*(\d+)\.?$", stk_expl, re.IGNORECASE)
            if m_range:
                lo_s, hi_s = int(m_range.group(1)), int(m_range.group(2))
                full_stk_text = extract_text_without_footnotes(stk_elem)
                stk_repealed = is_repealed_text(full_stk_text) or "(udelades)" in full_stk_text.lower()
                if lo_s <= hi_s and (hi_s - lo_s) <= 30:
                    for snum in range(lo_s, hi_s + 1):
                        stykker.append(
                            Stk(num=snum, text=full_stk_text, repealed=stk_repealed, underpunkter=[], refs=[])
                        )
                    continue

            m_stk = re.search(r"(\d+)", stk_expl)
            stk_num = int(m_stk.group(1)) if m_stk else idx

            underpunkter: List[Underpunkt] = []
            for ind in stk_elem.iter("Indentatio"):
                forma = (ind.attrib.get("formaInd") or "").lower()
                if forma in ("nummer", "litra"):
                    lbl = normalize_label(ind.findtext("Explicatus") or "")
                    utext = extract_text_without_footnotes(ind)
                    underpunkter.append(Underpunkt(kind=forma, label=lbl, text=utext))

            full_stk_text = extract_text_without_footnotes(stk_elem)
            stk_repealed = is_repealed_text(full_stk_text)
            refs = extract_references(full_stk_text, slug, pid, aliases)
            stykker.append(
                Stk(
                    num=stk_num,
                    text=full_stk_text,
                    repealed=stk_repealed,
                    underpunkter=underpunkter,
                    refs=refs,
                )
            )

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

    def handle_afsnit(afs: ET.Element) -> None:
        afs_rub = afs.find("Rubrica")
        afs_rubrica = clean_ws("".join(afs_rub.itertext())) if afs_rub is not None else ""
        kaps = afs.findall("Kapitel")
        if kaps:
            for kap_elem in kaps:
                kap_expl = clean_ws(kap_elem.findtext("Explicatus") or "")
                kid = normalize_kapitel_id(kap_expl)
                rub_elem = kap_elem.find("Rubrica")
                ktitle = clean_ws("".join(rub_elem.itertext())) if rub_elem is not None else ""
                p_ids: List[str] = []
                for par_elem in _iter_own_paragraffer(kap_elem):
                    par = parse_paragraf(par_elem, kid)
                    if par is not None:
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
            p_ids = []
            for par_elem in _iter_own_paragraffer(afs):
                par = parse_paragraf(par_elem, "")
                if par is not None:
                    p_ids.append(par.id)
                    paragraffer.append(par)
            if p_ids:
                kapitler.append(Kapitel(id="", display="", title=afs_rubrica, afsnit=afs_rubrica, paragraf_ids=p_ids))

    for cont in containers:
        afsnits = cont.findall("Afsnit")
        if afsnits:
            for afs in afsnits:
                handle_afsnit(afs)
        else:
            # Handle statutes whose <Kapitel> or <ParagrafGruppe> sit directly under <Bog>
            kaps = cont.findall("Kapitel")
            if kaps:
                for kap_elem in kaps:
                    kap_expl = clean_ws(kap_elem.findtext("Explicatus") or "")
                    kid = normalize_kapitel_id(kap_expl)
                    rub_elem = kap_elem.find("Rubrica")
                    ktitle = clean_ws("".join(rub_elem.itertext())) if rub_elem is not None else ""
                    p_ids = []
                    for par_elem in _iter_own_paragraffer(kap_elem):
                        par = parse_paragraf(par_elem, kid)
                        if par is not None:
                            p_ids.append(par.id)
                            paragraffer.append(par)
                    kapitler.append(
                        Kapitel(
                            id=kid,
                            display=kap_expl or f"Kapitel {kid}",
                            title=ktitle,
                            afsnit="",
                            paragraf_ids=p_ids,
                        )
                    )
            else:
                p_ids = []
                for par_elem in _iter_own_paragraffer(cont):
                    par = parse_paragraf(par_elem, "")
                    if par is not None:
                        p_ids.append(par.id)
                        paragraffer.append(par)
                if p_ids:
                    kapitler.append(Kapitel(id="", display="", title="", afsnit="", paragraf_ids=p_ids))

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
        has_body=len(paragraffer) > 0,
        ikraft_count=ikraft_count,
        amendments=amendments,
        kapitler=kapitler,
        paragraffer=paragraffer,
    )

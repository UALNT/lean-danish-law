#!/usr/bin/env python3
"""LexDania 2.1 XML parser and Danish legal cross-reference extractor.

Honest, non-gameable citation classification aligned with `DanishLaw.Model.RefScope`:
  - `internal`                : citation within the current Act
  - `crossAct`                : resolved citation to another Act in the corpus
  - `externalExplicit`        : explicit EU regulation/directive, numbered statute (`lov nr.`),
                                treaty, or known repealed statute (`persondataloven`)
  - `unresolvedAlias`         : unknown `lov om ...` or `...lovens` (transparent error bucket!)
  - `anaphoric`               : `samme lovs` / `nævnte lovs` whose antecedent wasn't resolved
  - `historicalOrTerritorial` : explicit prior-version or Faroese/Greenlandic royal decree

Source-namespaced document IDs (`lta:2025:1294`, `bek:2025:100`, `celex:32016R0679`).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


DEFAULT_ACT_ALIASES: Dict[str, str] = {
    "forvaltningsloven": "lta:2014:433",
    "forvaltningslovens": "lta:2014:433",
    "offentlighedsloven": "lta:2020:145",
    "offentlighedslovens": "lta:2020:145",
    "lov om offentlighed i forvaltningen": "lta:2020:145",
    "straffeloven": "lta:2025:1294",
    "straffelovens": "lta:2025:1294",
    "databeskyttelsesloven": "lta:2024:289",
    "databeskyttelseslovens": "lta:2024:289",
    "grundloven": "lta:1953:169",
    "grundlovens": "lta:1953:169",
}

# Named EU instruments frequently cited by popular Danish title (Phase 4)
EU_NAMED_ALIASES: Dict[str, str] = {
    "databeskyttelsesforordningen": "32016R0679",
    "databeskyttelsesforordningens": "32016R0679",
    "persondataforordningen": "32016R0679",
    "persondataforordningens": "32016R0679",
    "minimumsbeskatningsdirektivet": "32022L2523",
    "minimumsbeskatningsdirektivets": "32022L2523",
    "momsdirektivet": "32006L0112",
    "momsdirektivets": "32006L0112",
    "energibeskatningsdirektivet": "32003L0096",
    "energibeskatningsdirektivets": "32003L0096",
    "gruppefritagelsesforordningen": "32014R0651",
    "gruppefritagelsesforordningens": "32014R0651",
    "de minimis-forordningen": "32023R2831",
    "de minimis-forordningens": "32023R2831",
    "kapitalkravsforordningen": "32013R0575",
    "kapitalkravsforordningens": "32013R0575",
    "kapitalkravsdirektivet": "32013L0036",
    "kapitalkravsdirektivets": "32013L0036",
    "hvidvaskdirektivet": "32015L0849",
    "hvidvaskdirektivets": "32015L0849",
    "eu-toldkodeksen": "32013R0952",
    "eu-toldkodeksens": "32013R0952",
    "toldkodeksen": "32013R0952",
    "toldkodeksens": "32013R0952",
    "teuf": "12016E/TXT",
    "traktaten om den europæiske unions funktionsmåde": "12016E/TXT",
    "teu": "12016M/TXT",
    "traktaten om den europæiske union": "12016M/TXT",
    "chartret om grundlæggende rettigheder": "12016P/TXT",
    "eu's charter om grundlæggende rettigheder": "12016P/TXT",
}

_EU_CELEX_CACHE: Optional[frozenset[str]] = None
_EU_CELEX_INDEX_OVERRIDE: Optional[Path] = None


def set_eu_celex_index(index_path: Optional[Path]) -> None:
    """Override which EU index JSON `get_eu_celex_set()` loads (e.g. `data/eu_full_index.json`)."""
    global _EU_CELEX_CACHE, _EU_CELEX_INDEX_OVERRIDE
    _EU_CELEX_INDEX_OVERRIDE = index_path
    _EU_CELEX_CACHE = None


def get_eu_celex_set() -> frozenset[str]:
    """Load the set of CELEX IDs present in `data/eu_index.json` (or override path, cached)."""
    global _EU_CELEX_CACHE
    if _EU_CELEX_CACHE is None:
        idx_p = _EU_CELEX_INDEX_OVERRIDE or (Path(__file__).resolve().parent.parent / "data" / "eu_index.json")
        if idx_p.exists():
            import json as _json
            entries = _json.loads(idx_p.read_text(encoding="utf-8"))
            _EU_CELEX_CACHE = frozenset(e["celex"] for e in entries if e.get("celex"))
        else:
            _EU_CELEX_CACHE = frozenset()
    return _EU_CELEX_CACHE


_EU_REG_NUM_RE = re.compile(
    r"forordning\s*\((?P<org>EU|EF|EØF|Euratom)(?:,\s*Euratom)?\)\s*(?P<nr>nr\.\s*)?(?P<a>\d{1,4})/(?P<b>\d{2,4})",
    re.IGNORECASE,
)
_EU_DIR_NUM_RE = re.compile(
    r"direktiv\s*(?:\((?:EU|EF|EØF)\)\s*)?(?P<a>\d{2,4})/(?P<b>\d{1,4})(?:/(?:EU|EF|EØF))?",
    re.IGNORECASE,
)
_EU_ART_REF_RE = re.compile(
    r"\b(?:artikel|art\.)\s*(?P<art>\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?)"
    r"(?:\s*,\s*stk\.\s*(?P<stk>\d+))?"
    r"(?:\s*,\s*(?:litra\s*(?P<litra>[a-z])(?![a-zæøå])|nr\.\s*(?P<nr>\d+)))?",
    re.IGNORECASE,
)


def _norm_eu_year(val: int) -> Optional[int]:
    if 1957 <= val <= 2030:
        return val
    if 57 <= val <= 99:
        return 1900 + val
    if 0 <= val <= 30:
        return 2000 + val
    return None


def _pair_to_celex(
    kind: str, a: str, b: str, *, has_nr: bool = False, org: str = "EU"
) -> Optional[str]:
    """Convert EU Regulation/Directive `(a, b)` pair to CELEX without swapping year & number (Opus R3 #3).

    Official EU numbering rules:
      - Directives (`L`): ALWAYS `YYYY/N` (or `YY/N`), so `a` = year, `b` = number.
      - Regulations (`R`):
        * Old / `nr.` form: `(EF) nr. N/YYYY`, `(EØF) nr. N/YY`, `(EU) nr. N/YYYY` -> `a` = number, `b` = year!
          (Fixes `(EF) nr. 1998/2006` -> `32006R1998` and `(EØF) nr. 95/93` -> `31993R0095`!)
        * Post-2015 form (no `nr.`): `(EU) YYYY/N` -> `a` = year, `b` = number!
    """
    ai, bi = int(a), int(b)
    if kind == "L":
        yr = _norm_eu_year(ai)
        num = bi
    else:
        org_up = org.upper()
        if has_nr or org_up in ("EF", "EØF"):
            # `nr. N/YYYY` or `(EF)/(EØF) N/YY` -> second is year, first is number
            yr = _norm_eu_year(bi)
            num = ai
        else:
            # Modern `(EU) YYYY/N` -> first is year (4-digit 2015..2030), second is number
            if 1957 <= ai <= 2030:
                yr, num = ai, bi
            elif 1957 <= bi <= 2030:
                yr, num = bi, ai
            else:
                yr = _norm_eu_year(ai)
                num = bi
    if yr is None or num <= 0 or num > 9999:
        return None
    return f"3{yr}{kind}{num:04d}"


def detect_eu_celex_in_context(before: str, after: str) -> Optional[str]:
    """Identify an EU CELEX ID named immediately before or after an `artikel` citation.

    Opus R3 #4 fix: An explicit trailing `i <instrument>` is AUTHORITATIVE:
      - `i denne forordning` / `i dette direktiv` / `i nærværende ...` returns `"__SELF__"` (never hijacked by look-back!).
      - `i <non-EU instrument>` (e.g. `i Den Europæiske Menneskerettighedskonvention`, `i bilag`) returns `None`
        immediately without falling back to preceding text!
    """
    b_low = before.lower()
    a_low = after.lower()

    # 1. Check immediate following `i <instrument>` (AUTHORITATIVE when present!)
    m_after = re.match(
        r"^(?:\s*,\s*(?:stk\.|litra|nr\.|pkt\.|afsnit|led)[^,;:.]*|\s+og\s+artikel\s+\d+)*\s*,?\s*i\s+((?:nr\.|\([^)]{1,20}\)|[^.;:])+)",
        a_low,
    )
    if m_after:
        seg = clean_ws(m_after.group(1))[:150]
        if re.match(r"^(?:denne|dette|nærværende)\s+(?:forordning|direktiv|traktat|afgørelse|beslutning)\b", seg):
            return "__SELF__"
        if re.match(r"^(?:den\s+europæiske\s+menneskerettighedskonvention|emrk|konvention|overenskomst|aftale|dobbeltbeskatning|bilag|lov\b)", seg):
            return None
        m_r = _EU_REG_NUM_RE.search(seg)
        if m_r:
            c = _pair_to_celex("R", m_r.group("a"), m_r.group("b"), has_nr=bool(m_r.group("nr")), org=m_r.group("org"))
            if c:
                return c
        m_d = _EU_DIR_NUM_RE.search(seg)
        if m_d:
            c = _pair_to_celex("L", m_d.group("a"), m_d.group("b"))
            if c:
                return c
        # Pick the EARLIEST named EU alias in `seg`
        earliest_hit: Optional[Tuple[int, str]] = None
        for name, celex in EU_NAMED_ALIASES.items():
            m_n = re.search(rf"\b{re.escape(name)}\b", seg[:90])
            if m_n and (earliest_hit is None or m_n.start() < earliest_hit[0]):
                earliest_hit = (m_n.start(), celex)
        if earliest_hit is not None:
            return earliest_hit[1]
        # Explicit `i <unrecognized instrument>` -> DO NOT fall back to preceding look-back! (Opus R3 #4)
        if re.match(r"^(?:forordning|direktiv|traktat|charter|protokol|kommissionens|rådets|europa-parlamentets)", seg):
            return None
        return None

    # 2. Check immediate preceding named EU instrument or numbered regulation/directive (within ~90 chars)
    b_tail = b_low[-95:]
    if "." in b_tail:
        parts = re.split(r"(?<!\bnr)(?<!\bjf)(?<!\bstk)(?<!\bart)(?<!\bpkt)\.\s+", b_tail)
        b_tail = parts[-1]

    best: Optional[Tuple[int, str]] = None
    for m_r in _EU_REG_NUM_RE.finditer(b_tail):
        c = _pair_to_celex("R", m_r.group("a"), m_r.group("b"), has_nr=bool(m_r.group("nr")), org=m_r.group("org"))
        if c and (best is None or m_r.end() > best[0]):
            best = (m_r.end(), c)
    for m_d in _EU_DIR_NUM_RE.finditer(b_tail):
        c = _pair_to_celex("L", m_d.group("a"), m_d.group("b"))
        if c and (best is None or m_d.end() > best[0]):
            best = (m_d.end(), c)
    for name, celex in EU_NAMED_ALIASES.items():
        for m_n in re.finditer(rf"\b{re.escape(name)}\b", b_tail):
            if best is None or m_n.end() > best[0]:
                best = (m_n.end(), celex)
    if best is not None:
        return best[1]
    return None


# Only genuinely explicit external legal sources (EU law, numbered acts, treaties, known repealed acts).
# Note: `"lov om "` is intentionally NOT here — unresolved `lov om X` goes to `unresolvedAlias`!
EXPLICIT_EXTERNAL_CUES = (
    "databeskyttelsesforordningen",
    "databeskyttelsesforordningens",
    "persondataloven",
    "persondatalovens",
    "lov om behandling af personoplysninger",
    "forordning ",
    "direktiv ",
    "traktat",
    "konvention",
    "lov nr.",
    "lovbekendtgørelse nr.",
    "bekendtgørelse nr.",
    "anordning nr.",
    "cirkulære nr.",
)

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
    label: str
    text: str
    repealed: bool = False


@dataclass
class Reference:
    raw: str
    scope: str  # Lean RefScope camelCase: internal | crossAct | externalExplicit | unresolvedAlias | anaphoric | historicalOrTerritorial
    target_doc_id: str
    target_kind: str  # paragraf | stk | nummer | litra | kapitel | act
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
    id: str
    display: str
    kapitel_id: str
    repealed: bool
    stykker: List[Stk] = field(default_factory=list)


@dataclass
class Kapitel:
    id: str
    display: str
    title: str
    afsnit: str = ""
    paragraf_ids: List[str] = field(default_factory=list)


@dataclass
class Act:
    doc_id: str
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
    hjemmelslov_doc_id: Optional[str] = None
    duplicate_paragraf_ids: List[str] = field(default_factory=list)
    amendments: List[AmendmentRef] = field(default_factory=list)
    kapitler: List[Kapitel] = field(default_factory=list)
    paragraffer: List[Paragraf] = field(default_factory=list)


def slug_to_doc_id(slug: str) -> str:
    """Convert `lta_2025_1294` -> `lta:2025:1294`."""
    m = re.match(r"^([a-z0-9]+)_(\d{4})_(.+)$", slug)
    if m:
        return f"{m.group(1)}:{m.group(2)}:{m.group(3)}"
    return slug


def clean_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ").replace("\xad", "")).strip()


_ROMAN_MAP = {
    "i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5",
    "vi": "6", "vii": "7", "viii": "8", "ix": "9", "x": "10",
    "xi": "11", "xii": "12", "xiii": "13", "xiv": "14", "xv": "15",
    "xvi": "16", "xvii": "17", "xviii": "18", "xix": "19", "xx": "20",
}


def normalize_kapitel_id(explicatus: str) -> str:
    s = clean_ws(explicatus).lower()
    m = re.match(r"kapitel\s+(\d+)\s*([a-z])?\.?$", s)
    if m:
        return m.group(1) + (m.group(2) or "")
    m = re.match(r"(\d+)\.?\s*([a-z])?\.?\s*kapitel$", s)
    if m:
        return m.group(1) + (m.group(2) or "")
    m_rom = re.match(r"kapitel\s+([ivx]+)\.?$", s)
    if m_rom and m_rom.group(1) in _ROMAN_MAP:
        return _ROMAN_MAP[m_rom.group(1)]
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
    if start_str.isdigit() and end_str.isdigit():
        a, b = int(start_str), int(end_str)
        if 0 < a <= b and (b - a) <= 50:
            return [str(n) for n in range(a, b + 1)]
    m1 = re.match(r"^(\d+)([a-z])$", start_str)
    m2 = re.match(r"^(\d+)([a-z])$", end_str)
    if m1 and m2 and m1.group(1) == m2.group(1):
        c1, c2 = ord(m1.group(2)), ord(m2.group(2))
        if c1 <= c2 and (c2 - c1) <= 20:
            return [f"{m1.group(1)}{chr(c)}" for c in range(c1, c2 + 1)]
    return [start_str, end_str]


def build_alias_table(index_entries: List[Dict]) -> Tuple[Dict[str, str], Dict[str, List[str]]]:
    """Build canonical Danish title -> `docId` map AND record any alias collisions explicitly."""
    scored: Dict[str, Tuple[int, str]] = {}
    all_candidates: Dict[str, List[str]] = {}

    def register(name: str, doc_id: str, score: int) -> None:
        key = clean_ws(name).lower().rstrip(".")
        if len(key) < 4 or key in ("loven", "lov", "denne lov"):
            return
        cands = all_candidates.setdefault(key, [])
        if doc_id not in cands:
            cands.append(doc_id)
        prev = scored.get(key)
        if prev is None or score > prev[0]:
            scored[key] = (score, doc_id)
        if key.endswith("loven"):
            gen = key + "s"
            gcands = all_candidates.setdefault(gen, [])
            if doc_id not in gcands:
                gcands.append(doc_id)
            prev_g = scored.get(gen)
            if prev_g is None or score > prev_g[0]:
                scored[gen] = (score, doc_id)

    for entry in index_entries:
        slug = entry["slug"]
        doc_id = slug_to_doc_id(slug)
        eli_code = entry.get("documentTypeEliCode", "")
        m_yr = re.search(r"_(\d{4})_", slug)
        year = int(m_yr.group(1)) if m_yr else 0
        score = (10000 if eli_code == "LBKH" else 0) + year

        pop = clean_ws(entry.get("popularTitle") or "")
        if pop:
            register(pop, doc_id, score + 500)

        title = clean_ws(entry.get("title") or "")
        m_paren = re.search(r"\(([^()]{4,60})\)\s*$", title)
        if m_paren:
            inner = clean_ws(m_paren.group(1))
            if not inner.startswith("*"):
                register(inner, doc_id, score + 300)

        base = re.sub(r"^bekendtgørelse af\s+", "", title, flags=re.IGNORECASE)
        base = re.sub(r"\s*\([^()]*\)\s*$", "", base).strip()
        if base:
            register(base, doc_id, score)
            # Also register without trailing `m.v.` / `mv.` / `m.m.` at strictly lower tier than exact titles
            # (Opus R3 #18 fix: -50000 ensures an exact title ALWAYS beats a stripped m.v. title even across LBKH/LOVH!)
            stripped_mv = re.sub(r"\s+(?:m\.?\s*v\.?|m\.?\s*m\.?)\s*$", "", base, flags=re.IGNORECASE).strip()
            if stripped_mv and stripped_mv != base:
                register(stripped_mv, doc_id, score - 50000)
                register(stripped_mv + " mv.", doc_id, score - 50000)
                register(stripped_mv + " m.v.", doc_id, score - 50000)
            # Dynamic canonical statutory synonyms (stay fresh as LBKs update!)
            low_base = stripped_mv.lower()
            if low_base == "lov om merværdiafgift":
                register("merværdiafgiftsloven", doc_id, score - 5)
            elif low_base == "kriminallov for grønland":
                register("kriminalloven", doc_id, score - 5)

    aliases = {k: v[1] for k, v in scored.items()}
    collisions = {k: v for k, v in all_candidates.items() if len(v) > 1}
    return aliases, collisions


def _is_historical_or_territorial_override(before: str, after: str) -> bool:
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


def extract_hjemmelslov_from_text(
    txt: str, aliases: Dict[str, str]
) -> Optional[str]:
    """Extract the primary enabling statute (*hjemmelslov*) from a BEK's `<Indledning>` text.
    Handles:
      - `i lov om <Title>` / `i <Name>loven`
      - `lov nr. <N> af <D>. <Month> <YYYY> om <Title>` -> matches `lov om <Title>`
      - parenthesized short titles like `(kildeskatteloven)`
      - genitive `<Name>lovens § ...`
    """
    if not txt:
        return None
    low = txt.lower()

    def match_phrase(phrase: str) -> Optional[str]:
        p = clean_ws(phrase).rstrip(".,;:")
        if p in aliases:
            return aliases[p]
        words = p.split()
        for n in range(min(len(words), 14), 0, -1):
            cand = " ".join(words[:n]).rstrip(".,;:")
            if cand in aliases:
                return aliases[cand]
        return None

    # 1. Parenthesized popular title e.g. `(... (kildeskatteloven))`
    for m in re.finditer(r"\(([a-zæøå0-9\-\s]{4,45}loven)\)", low):
        hit = match_phrase(m.group(1))
        if hit:
            return hit

    # 2. `i lov om <Title>` or `i <Name>loven`
    for m in re.finditer(r"\bi\s+((?:lov\s+om\s+[a-zæøå0-9\s\-,]{3,120}(?:m\.v\.|m\.m\.|mv\.)?|[a-zæøå]{3,}loven))\b", low):
        hit = match_phrase(m.group(1))
        if hit:
            return hit

    # 3. `lov nr. 451 af 22. maj 2006 om <Title>` -> `lov om <Title>`
    for m in re.finditer(
        r"\blov\s+nr\.\s*\d+\s+af\s+\d+\.\s*[a-zæøå]+\s+\d{4}\s+om\s+([a-zæøå0-9\s\-,]{3,120}(?:m\.v\.|m\.m\.|mv\.)?)",
        low,
    ):
        hit = match_phrase("lov om " + m.group(1))
        if hit:
            return hit

    # 4. Genitive `i medfør af forvaltningslovens § ...`
    for m in re.finditer(r"\b([a-zæøå]{3,}lovens)\b", low):
        w = m.group(1)
        if w in aliases:
            return aliases[w]
    return None


def extract_hjemmelslov_from_indledning(
    indledning: Optional[ET.Element], aliases: Dict[str, str]
) -> Optional[str]:
    if indledning is None:
        return None
    return extract_hjemmelslov_from_text(extract_text_without_footnotes(indledning), aliases)


def _detect_trailing_act(
    after_text: str,
    aliases: Dict[str, str],
    is_bek: bool = False,
    hjemmelslov_doc_id: Optional[str] = None,
) -> Optional[Tuple[str, str]]:
    """Check if text immediately following a § citation specifies another Act or regulation.
    Distinguishes `crossAct`, `externalExplicit`, `historicalOrTerritorial`, and `unresolvedAlias`.
    Fixes Opus N1: in a BEK, `i loven` resolves to `hjemmelslov_doc_id` or `unresolvedAlias`,
    never `internal`; and `i bekendtgørelsen/anordningen/regulativet` in a LOV goes to `unresolvedAlias`.
    """
    stripped = re.sub(
        r"^(?:(?:\s*,\s*|\s+og\s+|\s+eller\s+|\s*-\s*|\s*,?\s*jf\.\s+|\s+om\s+[a-zæøå\s]{2,35}?(?=,|\s+og\s+|\s+i\s+))(?:§§?\s*\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?|kapitel\s+\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?|stk\.\s*\d+(?:\s*-\s*\d+)?|nr\.\s*\d+(?:\s*-\s*\d+)?|\d+\.?\s*pkt\.|litra\s*[a-z]|\d+))*",
        "",
        after_text,
        flags=re.IGNORECASE,
    )
    tail = stripped.lstrip(" ,;:")
    low = tail.lower()
    if not is_bek and low.startswith("i denne lov"):
        return None
    if is_bek and low.startswith("i denne bekendtgørelse"):
        return None
    m_in = re.match(r"^i\s+((?:m\.v\.|m\.m\.|mv\.|mm\.|nr\.|stk\.|\d+\.|[^,.;:()])+)", low)
    if not m_in:
        return None
    phrase = clean_ws(m_in.group(1))[:150]

    # Handle `i loven` depending on whether current doc is a LOV or a BEK (N1!)
    if phrase == "loven" or phrase.startswith("loven "):
        if is_bek:
            if hjemmelslov_doc_id:
                return ("crossAct", hjemmelslov_doc_id)
            return ("unresolvedAlias", "hjemmelslov_unresolved")
        return None
    if phrase.startswith("denne lov"):
        if is_bek:
            return ("unresolvedAlias", "denne_lov_in_bek")
        return None

    # Handle `i bekendtgørelsen` / `i anordningen` / `i regulativet` / `i bekendtgørelse om ...` (N1!)
    if phrase == "bekendtgørelsen" or phrase.startswith("bekendtgørelsen "):
        return None if is_bek else ("unresolvedAlias", "bekendtgørelsen")
    if phrase.startswith("bekendtgørelse om ") or phrase.startswith("anordning om ") or phrase in ("anordningen", "regulativet") or phrase.startswith(("anordningen ", "regulativet ")):
        return ("unresolvedAlias", phrase[:60])

    if re.search(r"\bsom\s+sat\s+i\s+kraft\s+for\s+(?:færøerne|grønland)\b", phrase):
        return ("historicalOrTerritorial", phrase[:60])

    for cue in EXPLICIT_EXTERNAL_CUES:
        if phrase.startswith(cue) or cue in phrase:
            return ("externalExplicit", phrase[:60])

    if phrase in aliases:
        return ("crossAct", aliases[phrase])
    words = phrase.split()
    for n in range(min(len(words), 14), 0, -1):
        cand = " ".join(words[:n]).rstrip(".")
        if cand in aliases:
            return ("crossAct", aliases[cand])
        if cand + "." in aliases:
            return ("crossAct", aliases[cand + "."])

    if phrase.startswith("lov om "):
        return ("unresolvedAlias", phrase[:60])
    if words and words[0].endswith("loven") and len(words[0]) > 6:
        return ("unresolvedAlias", words[0])
    return None


def _detect_preceding_act(
    before_text: str,
    aliases: Dict[str, str],
    last_named_act: Optional[Tuple[str, str]] = None,
    is_bek: bool = False,
    hjemmelslov_doc_id: Optional[str] = None,
) -> Optional[Tuple[str, str]]:
    """Check if text immediately preceding `§` or `kapitel` names another Act or regulation."""
    stripped = re.sub(
        r"(?:(?:(?:§§?\s*\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?(?:\s*-\s*\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?)?|kapitel\s+\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?)(?:,\s*(?:stk\.|nr\.|litra|\d+\.?\s*pkt\.)[^,.;:]*)*(?:\s+om\s+[^,.;:]{2,45})?)(?:\s*,\s*|\s+og\s+|\s+eller\s+))+$",
        "",
        before_text,
        flags=re.IGNORECASE,
    )
    head = stripped.rstrip(" ")
    low = head.lower()

    # 1. Anaphoric reference (`samme lovs § 28`, `nævnte lovs §§ 57`)
    if re.search(r"\b(?:samme|nævnte|ovennævnte|sidstnævnte|førstnævnte|denne\s+sidstnævnte)\s+(?:lovs|bekendtgørelses|anordnings)$", low):
        if last_named_act is not None:
            return last_named_act
        return ("anaphoric", "anaphoric_unresolved")

    # 2. Classic Danish alias `borgerlig straffelov(s)` -> straffeloven
    if re.search(r"\bborgerlig\s+straffelovs$", low):
        if "straffelovens" in aliases:
            return ("crossAct", aliases["straffelovens"])
        return ("unresolvedAlias", "borgerlig straffelov")

    # 3. Bare `lovens § X` inside a BEK -> enabling act (hjemmelslov), NEVER internal! (N1!)
    if re.search(r"(?:^|\W)lovens$", low):
        if is_bek:
            if hjemmelslov_doc_id:
                return ("crossAct", hjemmelslov_doc_id)
            return ("unresolvedAlias", "hjemmelslov_unresolved")
        return None

    # 4. Non-statute genitives (`bekendtgørelsens § X`, `anordningens § X`, `regulativets § X`) (N1!)
    if re.search(r"(?:^|\W)bekendtgørelsens$", low):
        return None if is_bek else ("unresolvedAlias", "bekendtgørelsens")
    if re.search(r"(?:^|\W)(?:anordningens|regulativets)$", low):
        return ("unresolvedAlias", low.split()[-1])

    # 5. Single-word genitive (`straffelovens`, `retsplejelovens`, etc.)
    m_gen = re.search(r"\b([a-zæøå]{2,}lovens)$", low)
    if m_gen:
        word = m_gen.group(1)
        if word in aliases:
            return ("crossAct", aliases[word])
        if word in ("persondatalovens",):
            return ("externalExplicit", word)
        if word != "lovens":
            return ("unresolvedAlias", word)

    # 6. Numbered act before `§`: `lov nr. 156 af 27. maj 1908 § 1`
    m_num = re.search(r"\b((?:lov|lovbekendtgørelse|bekendtgørelse|anordning)\s+nr\.\s*\d+\s+af\s+\d+\.\s*[a-zæøå]+\s+\d{4})$", low)
    if m_num:
        return ("externalExplicit", m_num.group(1)[:60])

    # 7. Non-genitive `lov om <Title> § X` or `bekendtgørelse om <Title> § X`
    m_lov_om = re.search(r"\b((?:lov|bekendtgørelse)\s+om\s+[a-zæøå0-9\s\-,]{3,120}(?:m\.v\.|m\.m\.|mv\.)?)$", low)
    if m_lov_om:
        phrase = clean_ws(m_lov_om.group(1)).rstrip(".")
        for cue in EXPLICIT_EXTERNAL_CUES:
            if phrase.startswith(cue) or cue in phrase:
                return ("externalExplicit", phrase[:60])
        if phrase in aliases:
            return ("crossAct", aliases[phrase])
        words = phrase.split()
        for n in range(min(len(words), 14), 2, -1):
            cand = " ".join(words[:n]).rstrip(".,")
            if cand in aliases:
                return ("crossAct", aliases[cand])
        return ("unresolvedAlias", phrase[:60])

    for cue in EXPLICIT_EXTERNAL_CUES:
        c = cue.strip()
        if c and re.search(rf"(?:^|\W){re.escape(c)}$", low):
            return ("externalExplicit", c)
    return None


def _parse_nr_list(nr_tail: str) -> List[str]:
    """Expand `nr. 2, 3 og 5` or `nr. 1-3` into `['2', '3', '5']` / `['1', '2', '3']`."""
    out: List[str] = []
    # Match ranges `a-b` or standalone numbers
    for tok in re.finditer(r"(\d+)\s*-\s*(\d+)|(\d+)", nr_tail):
        if tok.group(1) and tok.group(2):
            a, b = int(tok.group(1)), int(tok.group(2))
            if a <= b and b - a <= 25:
                out.extend(str(x) for x in range(a, b + 1))
            else:
                out.extend([tok.group(1), tok.group(2)])
        elif tok.group(3):
            out.append(tok.group(3))
    return out


_PAR_NUM = r"\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?"
_NR_LIST = r"\d+(?:\s*-\s*\d+)?(?:(?:\s*,\s*|\s+og\s+|\s+eller\s+)\d+(?:\s*-\s*\d+)?)*"

PAR_REF_RE = re.compile(
    rf"(?P<sym>§§?)\s*"
    rf"(?P<p1>{_PAR_NUM})"
    rf"(?:\s*-\s*(?P<p2>{_PAR_NUM}))?"
    r"(?:,\s*stk\.\s*(?P<stk>\d+))?"
    rf"(?:,\s*nr\.\s*(?P<nr>{_NR_LIST}))?",
    re.IGNORECASE,
)

SELF_STK_RE = re.compile(
    rf"(?<![§\d,])\bstk\.\s*(?P<stk>\d+)(?:,\s*nr\.\s*(?P<nr>{_NR_LIST}))?",
    re.IGNORECASE,
)

KAP_REF_RE = re.compile(
    r"(?:\bkapitel\s+(?P<k1>\d+(?:\s*(?!i\s+[a-zæøå])[a-z](?![a-zæøå]))?)\b|\b(?P<k2>\d+)\.\s*kapitel\b)",
    re.IGNORECASE,
)


def extract_references(
    text: str,
    current_doc_id: str,
    current_par_id: str,
    aliases: Optional[Dict[str, str]] = None,
    is_bek: bool = False,
    hjemmelslov_doc_id: Optional[str] = None,
) -> List[Reference]:
    """Extract Danish statutory cross-references without silently dropping any citation."""
    act_aliases = aliases if aliases is not None else DEFAULT_ACT_ALIASES
    refs: List[Reference] = []
    seen = set()
    par_spans: List[Tuple[int, int]] = []

    def add_ref(ref: Reference) -> None:
        key = (ref.scope, ref.target_doc_id, ref.target_kind, ref.kapitel, ref.paragraf, ref.stk, ref.nummer)
        if key not in seen:
            seen.add(key)
            refs.append(ref)

    if re.match(r"^I\s+(?:lov|lovbekendtgørelse|bekendtgørelse|anordning)\b", text):
        return refs

    par_contexts: List[Tuple[int, str, str, str]] = []
    last_named_act: Optional[Tuple[str, str]] = None

    # 1. Explicit § / §§ references
    for m in PAR_REF_RE.finditer(text):
        par_spans.append((m.start(), m.end()))
        before = text[max(0, m.start() - 110) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 200)]

        if _is_historical_or_territorial_override(before, after):
            scope, target_doc = ("historicalOrTerritorial", "historical_or_territorial")
        else:
            ext = _detect_preceding_act(
                before, act_aliases, last_named_act, is_bek=is_bek, hjemmelslov_doc_id=hjemmelslov_doc_id
            ) or _detect_trailing_act(
                after, act_aliases, is_bek=is_bek, hjemmelslov_doc_id=hjemmelslov_doc_id
            )
            if ext is not None:
                scope, target_doc = ext
                if scope == "crossAct" and target_doc == current_doc_id:
                    scope = "internal"
                elif scope in ("crossAct", "externalExplicit", "unresolvedAlias"):
                    last_named_act = (scope, target_doc)
            else:
                scope = "internal"
                target_doc = current_doc_id

        p1 = normalize_paragraf_id(m.group("p1"))
        p2 = normalize_paragraf_id(m.group("p2")) if m.group("p2") else None
        stk_val = int(m.group("stk")) if m.group("stk") else None
        nr_list = _parse_nr_list(m.group("nr")) if m.group("nr") else []

        targets = expand_paragraf_range(p1, p2) if p2 else [p1]
        par_contexts.append((m.end(), scope, target_doc, targets[-1]))
        for pid in targets:
            if nr_list and stk_val is not None:
                for nr in nr_list:
                    add_ref(
                        Reference(
                            raw=clean_ws(m.group(0)),
                            scope=scope,
                            target_doc_id=target_doc,
                            target_kind="nummer",
                            paragraf=pid,
                            stk=stk_val,
                            nummer=nr,
                        )
                    )
            elif stk_val is not None:
                add_ref(
                    Reference(
                        raw=clean_ws(m.group(0)),
                        scope=scope,
                        target_doc_id=target_doc,
                        target_kind="stk",
                        paragraf=pid,
                        stk=stk_val,
                    )
                )
            else:
                add_ref(
                    Reference(
                        raw=clean_ws(m.group(0)),
                        scope=scope,
                        target_doc_id=target_doc,
                        target_kind="paragraf",
                        paragraf=pid,
                    )
                )

    # 2. Standalone or coordinated `stk. N` references (NEVER silently dropped!)
    _COORD_BRIDGE_RE = re.compile(
        r"^(?:[\s,;-]|og|eller|jf\.?|dog|samt|henholdsvis|stk\.?\s*\d+(?:\s*-\s*\d+)?|nr\.?\s*\d+(?:\s*-\s*\d+)?|\d+\.?\s*(?:og\s*\d+\.?\s*)?pkt\.?|litra\s*[a-z](?:\s*-\s*[a-z])?|\d+(?:\s*-\s*\d+)?|[a-z]\))+?$",
        re.IGNORECASE,
    )
    for m in SELF_STK_RE.finditer(text):
        if any(s <= m.start() < e for s, e in par_spans):
            continue
        before = text[max(0, m.start() - 80) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 140)]
        # EU Regulation / GDPR / Treaty `artikel 6, stk. 1, og stk. 2` is handled by Section 4 (not Danish § stk.)
        # Opus R3 #17: allow `stk.` inside the lookback so `artikel 6, stk. 1, og stk. 2` doesn't leak `stk. 2` as Danish internal!
        if re.search(r"\b(?:artikel|art\.)\s+\d+(?:[^;:]{0,55})$", before, re.IGNORECASE) and not re.search(r"§\s*\d+", before[-55:]):
            continue

        stk_val = int(m.group("stk"))
        nr_list = _parse_nr_list(m.group("nr")) if m.group("nr") else []

        bound_ctx = None
        for end_pos, c_scope, c_act, c_pid in reversed(par_contexts):
            if end_pos <= m.start():
                between = text[end_pos : m.start()]
                if len(between) <= 80 and _COORD_BRIDGE_RE.match(between):
                    bound_ctx = (c_scope, c_act, c_pid)
                break

        if bound_ctx is not None:
            c_scope, c_act, c_pid = bound_ctx
        elif _is_historical_or_territorial_override(before, after):
            c_scope, c_act, c_pid = ("historicalOrTerritorial", "historical_or_territorial", current_par_id)
        else:
            ext = _detect_trailing_act(after, act_aliases, is_bek=is_bek, hjemmelslov_doc_id=hjemmelslov_doc_id)
            if ext is not None and ext[0] != "internal":
                c_scope, c_act, c_pid = (ext[0], ext[1], current_par_id)
            else:
                c_scope, c_act, c_pid = ("internal", current_doc_id, current_par_id)

        if nr_list:
            for nr in nr_list:
                add_ref(
                    Reference(
                        raw=clean_ws(m.group(0)),
                        scope=c_scope,
                        target_doc_id=c_act,
                        target_kind="nummer",
                        paragraf=c_pid,
                        stk=stk_val,
                        nummer=nr,
                    )
                )
        else:
            add_ref(
                Reference(
                    raw=clean_ws(m.group(0)),
                    scope=c_scope,
                    target_doc_id=c_act,
                    target_kind="stk",
                    paragraf=c_pid,
                    stk=stk_val,
                )
            )

    # 3. Chapter references
    for m in KAP_REF_RE.finditer(text):
        before = text[max(0, m.start() - 100) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 100)]
        if re.search(r"(?:forordning(?:en|ens)|direktiv(?:et|ets)|traktat(?:en|ens)|bilag\s+\w+)\s*$", before, re.IGNORECASE):
            continue
        if _is_historical_or_territorial_override(before, after):
            scope, target_doc = ("historicalOrTerritorial", "historical_or_territorial")
        else:
            ext = _detect_preceding_act(
                before, act_aliases, last_named_act, is_bek=is_bek, hjemmelslov_doc_id=hjemmelslov_doc_id
            ) or _detect_trailing_act(
                after, act_aliases, is_bek=is_bek, hjemmelslov_doc_id=hjemmelslov_doc_id
            )
            if ext is not None:
                scope, target_doc = ext
                if scope == "crossAct" and target_doc == current_doc_id:
                    scope = "internal"
            else:
                scope = "internal"
                target_doc = current_doc_id

        raw_k = m.group("k1") or m.group("k2") or ""
        kid = re.sub(r"\s+", "", raw_k.lower())
        add_ref(
            Reference(
                raw=clean_ws(m.group(0)),
                scope=scope,
                target_doc_id=target_doc,
                target_kind="kapitel",
                kapitel=kid,
            )
        )

    # 4. EU Law `artikel X, stk. Y, litra Z` citations (Phase 4 — celex: namespace, fixes Opus N3 & R3 #3/#4!)
    eu_celex_set = get_eu_celex_set()
    for m in _EU_ART_REF_RE.finditer(text):
        before = text[max(0, m.start() - 120) : m.start()]
        after = text[m.end() : min(len(text), m.end() + 140)]
        celex = detect_eu_celex_in_context(before, after)
        if not celex or celex == "__SELF__":
            continue
        art_id = re.sub(r"\s+", "", m.group("art")).lower()
        stk_val = int(m.group("stk")) if m.group("stk") else None
        litra = m.group("litra").lower() if m.group("litra") else None
        nr = m.group("nr") if m.group("nr") else None

        target_doc = f"celex:{celex}"
        scope = "crossAct" if celex in eu_celex_set else "externalExplicit"
        if litra and stk_val is not None:
            tkind, num_val = "litra", litra
        elif nr and stk_val is not None:
            tkind, num_val = "nummer", nr
        elif stk_val is not None:
            tkind, num_val = "stk", None
        else:
            tkind, num_val = "paragraf", None

        add_ref(
            Reference(
                raw=clean_ws(m.group(0)),
                scope=scope,
                target_doc_id=target_doc,
                target_kind=tkind,
                paragraf=art_id,
                stk=stk_val,
                nummer=num_val,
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
    out: List[ET.Element] = []

    def walk(el: ET.Element) -> None:
        if el.tag in EXCLUDED_PARAGRAF_CONTAINERS:
            return
        if el.tag == "Paragraf":
            out.append(el)
            return
        for child in el:
            walk(child)

    walk(node)
    return out


def _iter_own_indentatio(stk_elem: ET.Element) -> List[ET.Element]:
    """Collect direct/non-amendment `<Indentatio>` elements inside `stk_elem` (fixes M4)."""
    out: List[ET.Element] = []

    def walk(el: ET.Element) -> None:
        if el.tag in EXCLUDED_PARAGRAF_CONTAINERS or el.tag in ("Footnote", "Nota", "Notatus"):
            return
        if el.tag == "Indentatio":
            out.append(el)
            # Only collect top-level nummer/litra directly; don't flatten nested sub-lists into parent nr.
            return
        for child in el:
            walk(child)

    walk(stk_elem)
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

    doc_id = slug_to_doc_id(slug)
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
        # Phase 3: Check pre-2007 full-text HTML fallback cache (`data/html_pre2007/<slug>.html`)
        html_dir = Path(__file__).resolve().parent.parent / "data" / "html_pre2007"
        html_path = html_dir / f"{doc_id.replace(':', '_')}.html"
        if html_path.exists() and html_path.stat().st_size > 100:
            from pre2007_html import parse_pre2007_html

            is_bek_doc = any(
                k in doc_type.lower() for k in ("bekendtgørelse", "anordning", "cirkulære")
            ) and "lovbekendtgørelse" not in doc_type.lower()
            h_kaps, h_pars, h_hjemmel, h_dups, h_has_body = parse_pre2007_html(
                html_path.read_text(encoding="utf-8", errors="replace"),
                doc_id=doc_id,
                aliases=aliases or DEFAULT_ACT_ALIASES,
                is_bek=is_bek_doc,
            )
            return Act(
                doc_id=doc_id,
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
                has_body=h_has_body,
                ikraft_count=0,
                hjemmelslov_doc_id=h_hjemmel,
                duplicate_paragraf_ids=h_dups,
                amendments=amendments,
                kapitler=h_kaps,
                paragraffer=h_pars,
            )
        return Act(
            doc_id=doc_id,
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
    is_bek = doc_type.upper().startswith(("BEK", "AND"))
    hjemmelslov_doc_id = (
        extract_hjemmelslov_from_indledning(indhold.find("Indledning"), aliases or DEFAULT_ACT_ALIASES)
        if is_bek
        else None
    )
    bogs = indhold.findall("Bog")
    containers = bogs if bogs else [indhold]

    kapitler: List[Kapitel] = []
    paragraffer: List[Paragraf] = []
    seen_par_ids: Dict[str, int] = {}
    duplicate_par_ids: List[str] = []

    def parse_paragraf(par_elem: ET.Element, kap_id: str) -> Optional[Paragraf]:
        explicatus = clean_ws(par_elem.findtext("Explicatus") or "")
        local_id = par_elem.attrib.get("localId") or explicatus
        pid = normalize_paragraf_id(local_id)
        if not pid:
            return None
        # Skip multi-word royal preamble mistakenly placed in <Paragraf> (e.g. `vichristiandentiende`)
        # while keeping short typo IDs like `lta_2009_285`'s `§ l.` visible!
        if not pid[0].isdigit() and len(pid) > 3:
            return None
        if pid in seen_par_ids:
            duplicate_par_ids.append(pid)
            seen_par_ids[pid] += 1
            pid = f"{pid}#{seen_par_ids[pid]}"
        else:
            seen_par_ids[pid] = 1

        display = explicatus.rstrip(".") if explicatus else f"§ {pid}"
        stykker: List[Stk] = []
        stk_elems = par_elem.findall("Stk")
        for idx, stk_elem in enumerate(stk_elems, start=1):
            stk_expl = clean_ws(stk_elem.findtext("Explicatus") or "")
            full_stk_text = extract_text_without_footnotes(stk_elem)
            m_range = re.match(r"^stk\.?\s*(\d+)\s*-\s*(\d+)\.?$", stk_expl, re.IGNORECASE)
            if m_range:
                lo_s, hi_s = int(m_range.group(1)), int(m_range.group(2))
                stk_repealed = is_repealed_text(full_stk_text) or "(udelades)" in full_stk_text.lower()
                # Preserve any references even inside range stykker (fixes H1!)
                range_refs = extract_references(
                    full_stk_text, doc_id, pid, aliases, is_bek=is_bek, hjemmelslov_doc_id=hjemmelslov_doc_id
                )
                if lo_s <= hi_s and (hi_s - lo_s) <= 30:
                    for offset, snum in enumerate(range(lo_s, hi_s + 1)):
                        stykker.append(
                            Stk(
                                num=snum,
                                text=full_stk_text,
                                repealed=stk_repealed,
                                underpunkter=[],
                                refs=range_refs if offset == 0 else [],
                            )
                        )
                    continue

            m_stk = re.search(r"(\d+)", stk_expl)
            stk_num = int(m_stk.group(1)) if m_stk else idx

            underpunkter: List[Underpunkt] = []
            for ind in _iter_own_indentatio(stk_elem):
                forma = (ind.attrib.get("formaInd") or "").lower()
                if forma in ("nummer", "litra"):
                    lbl = normalize_label(ind.findtext("Explicatus") or "")
                    utext = extract_text_without_footnotes(ind)
                    underpunkter.append(
                        Underpunkt(
                            kind=forma,
                            label=lbl,
                            text=utext,
                            repealed=is_repealed_text(utext),
                        )
                    )

            stk_repealed = is_repealed_text(full_stk_text)
            refs = extract_references(
                full_stk_text, doc_id, pid, aliases, is_bek=is_bek, hjemmelslov_doc_id=hjemmelslov_doc_id
            )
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
        doc_id=doc_id,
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
        hjemmelslov_doc_id=hjemmelslov_doc_id,
        duplicate_paragraf_ids=duplicate_par_ids,
        amendments=amendments,
        kapitler=kapitler,
        paragraffer=paragraffer,
    )

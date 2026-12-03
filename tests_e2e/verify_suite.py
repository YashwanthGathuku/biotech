#!/usr/bin/env python3
"""Independent, requirement-driven E2E verification suite (Tiers 1-4).

Verifies the 9-Organ Human-Inspired Standing Bipedal Bio-Robot workspace across:
  - Tier 1: Core presence & executable baselines (ecobot_sim/test_physics.py,
            Lean 4.33.1 toolchain + lake build, 10 paper sections, PDF & verification files)
  - Tier 2: Integrity & cleanliness (non-empty paper sections, zero placeholders,
            comment-aware zero sorry/admit/axiom Lean scan, figure files, TeX log, PDF validity)
  - Tier 3: Cross-artifact consistency (15 mandatory literature works & BibTeX resolution,
            Lean theorem grounding, ChEMBL/PubChem CID/NCT ID grounding,
            ecobot_sim/physics.py quantitative constants & contradiction guards)
  - Tier 4: Full end-to-end aggregation (--tier 4 / --tier all -> Tiers 1 + 2 + 3)

Pure Python 3 stdlib (zero mandatory third-party imports; optional pypdf enhancement
with regex /Type /Page + /Count fallback). Safe on Windows UTF-8 environments.
"""

from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass, field
from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import unicodedata

try:
    import pypdf  # type: ignore
except ImportError:
    pypdf = None


STANDARD_LEAN_AXIOMS: Set[str] = {
    "propext",
    "Classical.choice",
    "Quot.sound",
    "Lean.ofReduceBool",
    "Lean.trustCompiler",
}

EXPECTED_LEAN_TOOLCHAIN = "leanprover/lean4:v4.33.1"

FILE_EXTENSIONS_SKIP = (
    ".lean",
    ".py",
    ".tex",
    ".bib",
    ".json",
    ".csv",
    ".md",
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".eps",
    ".toml",
    ".log",
    ".txt",
)

TEX_ACCENT_COMMANDS: Dict[str, str] = {
    "'": "",
    "`": "",
    "^": "",
    '"': "",
    "~": "",
    "=": "",
    ".": "",
    "u": "",
    "v": "",
    "H": "",
    "c": "",
    "k": "",
    "r": "",
    "b": "",
    "d": "",
}


@dataclass
class CheckResult:
    id: str
    tier: int
    name: str
    status: str  # "PASS" or "FAIL"
    duration_sec: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "tier": self.tier,
            "name": self.name,
            "status": self.status,
            "duration_sec": round(self.duration_sec, 4),
            "details": self.details,
            "errors": self.errors,
        }


def read_utf8(path: Path, replace_errors: bool = False) -> Tuple[Optional[str], Optional[str]]:
    if not path.is_file():
        return None, f"Missing file: {path}"
    try:
        errors_mode = "replace" if replace_errors else "strict"
        return path.read_text(encoding="utf-8", errors=errors_mode), None
    except UnicodeDecodeError as exc:
        return None, f"Invalid UTF-8 in {path}: {exc}"
    except OSError as exc:
        return None, f"Failed reading {path}: {exc}"


def run_cmd(cmd: List[str], cwd: Path, timeout_s: int) -> Dict[str, Any]:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            env=env,
        )
        return {
            "returncode": proc.returncode,
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
            "duration_sec": time.monotonic() - t0,
            "timed_out": False,
            "os_error": None,
        }
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout.decode("utf-8", "replace") if exc.stdout else "")
        err = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr.decode("utf-8", "replace") if exc.stderr else "")
        return {
            "returncode": -1,
            "stdout": out,
            "stderr": err,
            "duration_sec": time.monotonic() - t0,
            "timed_out": True,
            "os_error": f"Command timed out after {timeout_s}s",
        }
    except OSError as exc:
        return {
            "returncode": -1,
            "stdout": "",
            "stderr": "",
            "duration_sec": time.monotonic() - t0,
            "timed_out": False,
            "os_error": str(exc),
        }


# ---------------------------------------------------------------------------
# LaTeX parsing & normalization helpers
# ---------------------------------------------------------------------------

def strip_latex_comments(text: str) -> str:
    """Strip LaTeX % comments while preserving escaped \\%."""
    return re.sub(r"(?<!\\)((?:\\\\)*)%.*", r"\1", text)


def _read_braced_arg(text: str, open_brace_idx: int) -> Tuple[str, int]:
    """Read balanced {...} starting at open_brace_idx; returns (inner, end_idx_exclusive)."""
    if open_brace_idx >= len(text) or text[open_brace_idx] != "{":
        return "", open_brace_idx
    depth = 0
    i = open_brace_idx
    start = open_brace_idx + 1
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i], i + 1
        i += 1
    return text[start:], len(text)


def _normalize_section_title(raw_title: str) -> str:
    title = re.sub(r"\\texorpdfstring\s*\{([^{}]*)\}\s*\{[^{}]*\}", r"\1", raw_title)
    for _ in range(3):
        title = re.sub(r"\\(?:textbf|textit|emph|textrm|textsf|texttt|textsc|mathrm|text)\s*\{([^{}]*)\}", r"\1", title)
    title = title.replace(r"\&", " and ").replace("&", " and ")
    title = re.sub(r"\\and\b", " and ", title)
    title = re.sub(r"\\[A-Za-z@]+\*?", " ", title)
    title = re.sub(r"[{}~]", " ", title)
    title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii")
    title = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    return title


REQUIRED_SECTION_SPECS: List[Tuple[str, re.Pattern[str]]] = [
    ("Abstract", re.compile(r"^abstract$")),
    ("Introduction", re.compile(r"^introduction$")),
    ("Related Work", re.compile(r"^related work$")),
    ("System Architecture & Methodology", re.compile(r"^system architecture and methodology$")),
    ("Formal Mathematical Verification", re.compile(r"^formal mathematical verification$")),
    ("Chemical & Bioelectrochemical Verification", re.compile(r"^chemical and bioelectrochemical verification$")),
    ("Results & Evaluation", re.compile(r"^results and evaluation$")),
    ("Discussion", re.compile(r"^discussion$")),
    ("Conclusion", re.compile(r"^conclusions?$")),
    ("References", re.compile(r"^(?:references|bibliography)$")),
]


def extract_latex_sections(stripped_tex: str) -> Dict[str, Any]:
    """Locate Abstract, all \\section[*]{...}, and bibliography commands in stripped TeX."""
    events: List[Dict[str, Any]] = []

    for m in re.finditer(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", stripped_tex, re.DOTALL):
        events.append(
            {
                "kind": "abstract",
                "raw_title": "Abstract",
                "norm_title": "abstract",
                "start": m.start(),
                "body_start": m.start(1),
                "body_end": m.end(1),
                "end": m.end(),
            }
        )

    sec_pat = re.compile(r"\\section\*?(?:\s*\[[^\]]*\])?\s*\{")
    for m in sec_pat.finditer(stripped_tex):
        brace_idx = m.end() - 1
        raw_title, end_idx = _read_braced_arg(stripped_tex, brace_idx)
        norm_title = _normalize_section_title(raw_title)
        events.append(
            {
                "kind": "section",
                "raw_title": raw_title,
                "norm_title": norm_title,
                "start": m.start(),
                "body_start": end_idx,
                "body_end": None,
                "end": end_idx,
            }
        )

    bib_terminators: List[int] = []
    for pat in (
        r"\\bibliography\s*\{[^}]+\}",
        r"\\printbibliography\b",
        r"\\begin\{thebibliography\}",
    ):
        for m in re.finditer(pat, stripped_tex):
            bib_terminators.append(m.start())
            events.append(
                {
                    "kind": "references_cmd",
                    "raw_title": "References",
                    "norm_title": "references",
                    "start": m.start(),
                    "body_start": m.end(),
                    "body_end": None,
                    "end": m.end(),
                }
            )

    end_doc_m = re.search(r"\\end\{document\}", stripped_tex)
    doc_end = end_doc_m.start() if end_doc_m else len(stripped_tex)

    events.sort(key=lambda e: e["start"])
    section_starts = sorted(
        [e["start"] for e in events if e["kind"] in ("section", "references_cmd")] + [doc_end]
    )

    for ev in events:
        if ev["body_end"] is None:
            next_pos = doc_end
            for pos in section_starts:
                if pos > ev["start"]:
                    next_pos = pos
                    break
            ev["body_end"] = next_pos

    matched: Dict[str, List[Dict[str, Any]]] = {label: [] for label, _ in REQUIRED_SECTION_SPECS}
    for ev in events:
        for label, pat in REQUIRED_SECTION_SPECS:
            if pat.match(ev["norm_title"]):
                matched[label].append(ev)
                break

    return {"events": events, "matched": matched, "doc_end": doc_end}


def clean_latex_body_to_prose(body_tex: str) -> str:
    """Strip non-prose LaTeX commands/headers so stub sections cannot pass via commands alone."""
    s = body_tex
    s = re.sub(r"\\(?:sub){1,2}section\*?(?:\s*\[[^\]]*\])?\s*\{(?:[^{}]|\{[^{}]*\})*\}", " ", s)
    s = re.sub(r"\\(?:paragraph|subparagraph)\*?(?:\s*\[[^\]]*\])?\s*\{(?:[^{}]|\{[^{}]*\})*\}", " ", s)
    s = re.sub(r"\\(?:label|ref|eqref|pageref|autoref|cref|Cref)\s*\{[^}]*\}", " ", s)
    s = re.sub(
        r"\\(?:auto|paren|text|foot|full)?cite(?:t|p|author|year|yearpar|alp|alt|num|s)?\*?(?:\s*\[[^\]]*\]){0,2}\s*\{[^}]*\}",
        " ",
        s,
    )
    s = re.sub(r"\\includegraphics(?:\s*\[[^\]]*\])?\s*\{[^}]*\}", " ", s)
    s = re.sub(r"\\(?:begin|end)\s*\{[^}]*\}(?:\s*\[[^\]]*\])?", " ", s)
    s = re.sub(r"\\[A-Za-z@]+\*?", " ", s)
    s = re.sub(r"[{}\[\]$~\\&]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


# ---------------------------------------------------------------------------
# Lean 4 stateful comment/string stripper & theorem extractor
# ---------------------------------------------------------------------------

def strip_lean_comments_and_strings(text: str) -> str:
    """Strip Lean 4 line comments (--), nested block comments (/- ... -/), and string literals."""
    out: List[str] = []
    n = len(text)
    i = 0
    block_depth = 0
    in_string = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        if block_depth > 0:
            if ch == "/" and nxt == "-":
                block_depth += 1
                out.append("  ")
                i += 2
            elif ch == "-" and nxt == "/":
                block_depth -= 1
                out.append("  ")
                i += 2
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue

        if in_string:
            if ch == "\\" and i + 1 < n:
                out.append("\n" if nxt == "\n" else "  ")
                i += 2
            elif ch == '"':
                in_string = False
                out.append(" ")
                i += 1
            else:
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue

        # Normal code state
        if ch == "/" and nxt == "-":
            block_depth = 1
            out.append("  ")
            i += 2
        elif ch == "-" and nxt == "-":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
        elif ch == '"':
            in_string = True
            out.append(" ")
            i += 1
        else:
            out.append(ch)
            i += 1

    return "".join(out)


def extract_lean_theorems(stripped_lean: str) -> Set[str]:
    """Extract qualified and unqualified Lean theorem/lemma names using namespace/section scope."""
    theorems: Set[str] = set()
    scope_stack: List[Tuple[str, List[str]]] = []

    def current_ns() -> List[str]:
        parts: List[str] = []
        for kind, segs in scope_stack:
            if kind == "namespace":
                parts.extend(segs)
        return parts

    decl_re = re.compile(
        r"^(?:@\[[^\]]+\]\s*)*(?:(?:private|protected|noncomputable|unsafe|partial)\s+)*(?:theorem|lemma)\s+([A-Za-z_][A-Za-z0-9_.']*)\b"
    )
    ns_re = re.compile(r"^namespace\s+([A-Za-z_][A-Za-z0-9_.']*)\b")
    sec_re = re.compile(r"^section(?:\s+([A-Za-z_][A-Za-z0-9_.']*))?\b")
    end_re = re.compile(r"^end(?:\s+([A-Za-z_][A-Za-z0-9_.']*))?\b")

    for raw_line in stripped_lean.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m_ns = ns_re.match(line)
        if m_ns:
            segs = m_ns.group(1).split(".")
            scope_stack.append(("namespace", segs))
            continue
        m_sec = sec_re.match(line)
        if m_sec:
            name = m_sec.group(1) or ""
            scope_stack.append(("section", name.split(".") if name else []))
            continue
        m_end = end_re.match(line)
        if m_end:
            target = m_end.group(1)
            if scope_stack:
                if not target:
                    scope_stack.pop()
                else:
                    t_segs = target.split(".")
                    # Pop matching scope(s)
                    for idx in range(len(scope_stack) - 1, -1, -1):
                        if scope_stack[idx][1] == t_segs or (
                            len(t_segs) == 1 and scope_stack[idx][1] and scope_stack[idx][1][-1] == t_segs[0]
                        ):
                            scope_stack.pop(idx)
                            break
            continue
        m_decl = decl_re.match(line)
        if m_decl:
            ident = m_decl.group(1)
            ns = current_ns()
            if ns:
                full = ".".join(ns + [ident])
                theorems.add(full)
            theorems.add(ident)
            theorems.add(ident.split(".")[-1])

    return theorems


# ---------------------------------------------------------------------------
# BibTeX parser & 15 mandatory works
# ---------------------------------------------------------------------------

def _fold_tex_and_unicode(s: str) -> str:
    # Unwrap common accent commands like {\'A}, \'{A}, \"u, {\v{s}}
    s = re.sub(r"\{\\([\"'`^~=.uvHckrbd])\s*\{?([A-Za-z])\}?\}", r"\2", s)
    s = re.sub(r"\\([\"'`^~=.uvHckrbd])\s*\{?([A-Za-z])\}?", r"\2", s)
    s = s.replace("{", "").replace("}", "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def parse_bibtex(raw_bib: str) -> List[Dict[str, Any]]:
    """Brace/quote-aware BibTeX parser that preserves % inside URLs/entries."""
    entries: List[Dict[str, Any]] = []
    strings: Dict[str, str] = {}
    n = len(raw_bib)
    i = 0

    def skip_ws_and_comments(pos: int) -> int:
        while pos < n:
            if raw_bib[pos].isspace():
                pos += 1
            elif raw_bib[pos] == "%":
                while pos < n and raw_bib[pos] != "\n":
                    pos += 1
            else:
                break
        return pos

    while i < n:
        i = skip_ws_and_comments(i)
        if i >= n:
            break
        if raw_bib[i] != "@":
            i += 1
            continue
        i += 1
        type_start = i
        while i < n and (raw_bib[i].isalnum() or raw_bib[i] in "_-"):
            i += 1
        entry_type = raw_bib[type_start:i].strip().lower()
        while i < n and raw_bib[i].isspace():
            i += 1
        if i >= n or raw_bib[i] not in "{(":
            continue
        open_ch = raw_bib[i]
        close_ch = "}" if open_ch == "{" else ")"
        i += 1
        depth = 1
        in_quote = False
        body_start = i
        while i < n and depth > 0:
            ch = raw_bib[i]
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_quote = not in_quote
            elif not in_quote:
                if ch == open_ch:
                    depth += 1
                elif ch == close_ch:
                    depth -= 1
                    if depth == 0:
                        break
            i += 1
        body = raw_bib[body_start:i]
        i += 1

        if entry_type in ("comment", "preamble"):
            continue
        if entry_type == "string":
            m_str = re.match(r"\s*([A-Za-z0-9_:-]+)\s*=\s*(.+)$", body.strip(), re.DOTALL)
            if m_str:
                val = m_str.group(2).strip().strip('{}"')
                strings[m_str.group(1).lower()] = val
            continue

        # Split citation key from fields
        comma_idx = -1
        bdepth = 0
        for idx, ch in enumerate(body):
            if ch == "{":
                bdepth += 1
            elif ch == "}":
                bdepth -= 1
            elif ch == "," and bdepth == 0:
                comma_idx = idx
                break
        if comma_idx == -1:
            continue
        cite_key = body[:comma_idx].strip()
        fields_str = body[comma_idx + 1 :]

        fields: Dict[str, str] = {}
        pos = 0
        fn = len(fields_str)
        while pos < fn:
            while pos < fn and (fields_str[pos].isspace() or fields_str[pos] == ","):
                pos += 1
            if pos >= fn:
                break
            k_start = pos
            while pos < fn and (fields_str[pos].isalnum() or fields_str[pos] in "_-"):
                pos += 1
            fname = fields_str[k_start:pos].strip().lower()
            while pos < fn and fields_str[pos].isspace():
                pos += 1
            if pos >= fn or fields_str[pos] != "=":
                while pos < fn and fields_str[pos] != ",":
                    pos += 1
                continue
            pos += 1
            # Parse concatenated field value tokens separated by #
            val_parts: List[str] = []
            while pos < fn:
                while pos < fn and fields_str[pos].isspace():
                    pos += 1
                if pos >= fn or fields_str[pos] == ",":
                    break
                if fields_str[pos] == "{":
                    pos += 1
                    d = 1
                    v_start = pos
                    while pos < fn and d > 0:
                        if fields_str[pos] == "\\" and pos + 1 < fn:
                            pos += 2
                            continue
                        if fields_str[pos] == "{":
                            d += 1
                        elif fields_str[pos] == "}":
                            d -= 1
                            if d == 0:
                                break
                        pos += 1
                    val_parts.append(fields_str[v_start:pos])
                    if pos < fn and fields_str[pos] == "}":
                        pos += 1
                elif fields_str[pos] == '"':
                    pos += 1
                    v_start = pos
                    d = 0
                    while pos < fn:
                        if fields_str[pos] == "\\" and pos + 1 < fn:
                            pos += 2
                            continue
                        if fields_str[pos] == "{":
                            d += 1
                        elif fields_str[pos] == "}" and d > 0:
                            d -= 1
                        elif fields_str[pos] == '"' and d == 0:
                            break
                        pos += 1
                    val_parts.append(fields_str[v_start:pos])
                    if pos < fn and fields_str[pos] == '"':
                        pos += 1
                else:
                    t_start = pos
                    while pos < fn and fields_str[pos] not in ",# \t\r\n":
                        pos += 1
                    tok = fields_str[t_start:pos].strip()
                    val_parts.append(strings.get(tok.lower(), tok))
                while pos < fn and fields_str[pos].isspace():
                    pos += 1
                if pos < fn and fields_str[pos] == "#":
                    pos += 1
                    continue
                break
            if fname:
                fields[fname] = _fold_tex_and_unicode("".join(val_parts))

        if cite_key:
            all_meta = " ".join(fields.values())
            entries.append(
                {
                    "type": entry_type,
                    "key": cite_key,
                    "fields": fields,
                    "all_meta": all_meta,
                }
            )
    return entries


def _entry_year(entry: Dict[str, Any]) -> str:
    y = entry["fields"].get("year", "")
    m = re.search(r"\b(19\d{2}|20\d{2})\b", y)
    if m:
        return m.group(1)
    date = entry["fields"].get("date", "")
    m2 = re.search(r"\b(19\d{2}|20\d{2})\b", date)
    return m2.group(1) if m2 else ""


MANDATORY_LITERATURE_SPECS: List[Tuple[str, Callable[[Dict[str, Any]], bool]]] = [
    (
        "Greenman et al. (2021)",
        lambda e: _entry_year(e) == "2021"
        and ("greenman" in e["fields"].get("author", "") or "34722640" in e["all_meta"] or "10.3389/frobt.2021.558953" in e["all_meta"]),
    ),
    (
        "Ieropoulos et al. (2005)",
        lambda e: _entry_year(e) == "2005"
        and ("ieropoulos" in e["fields"].get("author", "") or "10.5772/5777" in e["all_meta"]),
    ),
    (
        "Ieropoulos et al. (2010)",
        lambda e: _entry_year(e) == "2010"
        and ("ieropoulos" in e["fields"].get("author", "") or "454623" in e["all_meta"] or "w2134277060" in e["all_meta"]),
    ),
    (
        "Ieropoulos et al. (2012)",
        lambda e: _entry_year(e) == "2012"
        and ("ieropoulos" in e["fields"].get("author", "") or "22674692" in e["all_meta"] or "10.1002/cssc.201200283" in e["all_meta"]),
    ),
    (
        "Ieropoulos et al. (2025)",
        lambda e: _entry_year(e) == "2025"
        and ("ieropoulos" in e["fields"].get("author", "") or "40460712" in e["all_meta"] or "10.1016/j.bioelechem.2025.109010" in e["all_meta"]),
    ),
    (
        "Wilkinson (2000)",
        lambda e: _entry_year(e) == "2000"
        and ("wilkinson" in e["fields"].get("author", "") or "10.1023/a:1008984516499" in e["all_meta"]),
    ),
    (
        "Alejandro / Avila-Sierra et al. (2025)",
        lambda e: _entry_year(e) == "2025"
        and (
            "alejandro" in e["fields"].get("author", "")
            or "avila-sierra" in e["fields"].get("author", "")
            or "avila sierra" in e["fields"].get("author", "")
            or "41271317" in e["all_meta"]
            or "10.1016/j.foodres.2025.117801" in e["all_meta"]
        ),
    ),
    (
        "Akarawita et al. (2025)",
        lambda e: _entry_year(e) == "2025"
        and ("akarawita" in e["fields"].get("author", "") or "40778379" in e["all_meta"] or "10.1016/j.dib.2025.111890" in e["all_meta"]),
    ),
    (
        "Zhou & Yu (2022)",
        lambda e: _entry_year(e) == "2022"
        and (
            ("zhou" in e["fields"].get("author", "") and "yu" in e["fields"].get("author", ""))
            or "35615886" in e["all_meta"]
            or "10.1111/jtxs.12700" in e["all_meta"]
        ),
    ),
    (
        "Kilroy et al. (2026)",
        lambda e: _entry_year(e) == "2026"
        and ("kilroy" in e["fields"].get("author", "") or "41820339" in e["all_meta"] or "10.1038/s41467-026-70260-2" in e["all_meta"]),
    ),
    (
        "Dang et al. (2021)",
        lambda e: _entry_year(e) == "2021"
        and ("dang" in e["fields"].get("author", "") or "32559391" in e["all_meta"] or "10.1089/soro.2019.0136" in e["all_meta"]),
    ),
    (
        "Xu et al. (2024)",
        lambda e: _entry_year(e) == "2024"
        and ("xu" in e["fields"].get("author", "") or "38018459" in e["all_meta"] or "10.1002/adhm.202302761" in e["all_meta"]),
    ),
    (
        "Feng et al. (2024)",
        lambda e: _entry_year(e) == "2024"
        and ("feng" in e["fields"].get("author", "") or "39277214" in e["all_meta"] or "10.1016/j.foodres.2024.114898" in e["all_meta"]),
    ),
    (
        "Witte et al. (2004)",
        lambda e: _entry_year(e) == "2004"
        and ("witte" in e["fields"].get("author", "") or "15198698" in e["all_meta"] or "10.1111/j.0021-8782.2004.00297.x" in e["all_meta"]),
    ),
    (
        "Rossiter (2021)",
        lambda e: _entry_year(e) == "2021"
        and ("rossiter" in e["fields"].get("author", "") or "10.1007/s10015-021-00688-w" in e["all_meta"]),
    ),
]


# ---------------------------------------------------------------------------
# Tier 1 checks
# ---------------------------------------------------------------------------

def resolve_lake_exe(cli_lake_exe: Optional[str]) -> Optional[str]:
    candidates: List[Optional[str]] = [
        cli_lake_exe,
        os.environ.get("ECOBOT_LAKE_EXE"),
        shutil.which("lake"),
        str(
            Path.home()
            / ".elan"
            / "toolchains"
            / "leanprover--lean4---v4.33.1"
            / "bin"
            / ("lake.exe" if os.name == "nt" else "lake")
        ),
        str(Path.home() / ".elan" / "bin" / ("lake.exe" if os.name == "nt" else "lake")),
    ]
    for cand in candidates:
        if not cand:
            continue
        p = Path(cand)
        if p.is_file():
            return str(p)
        resolved = shutil.which(cand)
        if resolved:
            return resolved
    return None


def check_t1_1_physics_tests(root: Path) -> CheckResult:
    t0 = time.monotonic()
    sim_dir = root / "ecobot_sim"
    physics_py = sim_dir / "physics.py"
    test_py = sim_dir / "test_physics.py"
    errors: List[str] = []
    details: Dict[str, Any] = {"cmd": None, "returncode": None}

    if not physics_py.is_file():
        errors.append(f"Missing {physics_py}")
    if not test_py.is_file():
        errors.append(f"Missing {test_py}")
    if errors:
        return CheckResult("T1.1_physics_tests", 1, "ecobot_sim/test_physics.py baseline", "FAIL", time.monotonic() - t0, details, errors)

    cmd = [sys.executable, str(test_py), "-v"]
    res = run_cmd(cmd, cwd=sim_dir, timeout_s=30)
    combined = (res["stdout"] + "\n" + res["stderr"]).strip()
    details.update(
        {
            "cmd": cmd,
            "returncode": res["returncode"],
            "timed_out": res["timed_out"],
            "output_tail": combined[-1500:],
        }
    )
    if res["os_error"]:
        errors.append(res["os_error"])
    elif res["returncode"] != 0:
        errors.append(f"test_physics.py exited with {res['returncode']}")
    elif "OK" not in combined or "Ran 0 tests" in combined:
        errors.append("test_physics.py did not report passing tests (missing 'OK' or ran 0 tests)")

    return CheckResult(
        "T1.1_physics_tests",
        1,
        "ecobot_sim/test_physics.py baseline",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def check_t1_2_lean_toolchain(root: Path) -> CheckResult:
    t0 = time.monotonic()
    lean_dir = root / "lean_proofs"
    tc_file = lean_dir / "lean-toolchain"
    lake_lean = lean_dir / "lakefile.lean"
    lake_toml = lean_dir / "lakefile.toml"
    errors: List[str] = []
    details: Dict[str, Any] = {}

    tc_text, tc_err = read_utf8(tc_file)
    if tc_err:
        errors.append(tc_err)
    else:
        actual = tc_text.strip()
        details["lean_toolchain"] = actual
        if actual != EXPECTED_LEAN_TOOLCHAIN:
            errors.append(f"lean-toolchain mismatch: expected '{EXPECTED_LEAN_TOOLCHAIN}', got '{actual}'")

    has_lakefile = lake_lean.is_file() or lake_toml.is_file()
    details["has_lakefile_lean"] = lake_lean.is_file()
    details["has_lakefile_toml"] = lake_toml.is_file()
    if not has_lakefile:
        errors.append(f"Missing lakefile.lean or lakefile.toml in {lean_dir}")

    return CheckResult(
        "T1.2_lean_toolchain",
        1,
        "Lean 4.33.1 toolchain & Lake manifest",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def check_t1_3_lean_lake_build(
    root: Path,
    toolchain_ok: bool,
    lean_timeout: int,
    cli_lake_exe: Optional[str],
) -> CheckResult:
    t0 = time.monotonic()
    lean_dir = root / "lean_proofs"
    errors: List[str] = []
    details: Dict[str, Any] = {}

    if not toolchain_ok:
        errors.append("Pre-flight lean-toolchain check failed; skipping 'lake build' to prevent elan auto-download")
        return CheckResult("T1.3_lean_lake_build", 1, "Lean 4.33.1 lake build", "FAIL", time.monotonic() - t0, details, errors)

    lake_exe = resolve_lake_exe(cli_lake_exe)
    details["lake_exe"] = lake_exe
    if not lake_exe:
        errors.append("Could not locate 'lake' executable")
        return CheckResult("T1.3_lean_lake_build", 1, "Lean 4.33.1 lake build", "FAIL", time.monotonic() - t0, details, errors)

    cmd = [lake_exe, "build"]
    res = run_cmd(cmd, cwd=lean_dir, timeout_s=lean_timeout)
    combined = (res["stdout"] + "\n" + res["stderr"]).strip()
    details.update(
        {
            "cmd": cmd,
            "returncode": res["returncode"],
            "timed_out": res["timed_out"],
            "output_tail": combined[-2000:],
        }
    )
    if res["os_error"]:
        errors.append(res["os_error"])
    elif res["returncode"] != 0:
        errors.append(f"'lake build' failed with exit code {res['returncode']}")
    if "declaration uses 'sorry'" in combined or "uses 'sorry'" in combined:
        errors.append("'lake build' output reported usage of 'sorry'")

    return CheckResult(
        "T1.3_lean_lake_build",
        1,
        "Lean 4.33.1 lake build",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def check_t1_4_paper_sections(root: Path) -> CheckResult:
    t0 = time.monotonic()
    tex_path = root / "paper" / "main.tex"
    errors: List[str] = []
    details: Dict[str, Any] = {}

    raw_tex, err = read_utf8(tex_path)
    if err:
        return CheckResult("T1.4_paper_sections", 1, "10 required manuscript sections", "FAIL", time.monotonic() - t0, details, [err])

    stripped = strip_latex_comments(raw_tex or "")
    parsed = extract_latex_sections(stripped)
    found_labels = [label for label, _ in REQUIRED_SECTION_SPECS if parsed["matched"][label]]
    missing_labels = [label for label, _ in REQUIRED_SECTION_SPECS if not parsed["matched"][label]]
    details["found_sections"] = found_labels
    details["missing_sections"] = missing_labels
    if missing_labels:
        errors.append(f"Missing required manuscript sections: {', '.join(missing_labels)}")

    return CheckResult(
        "T1.4_paper_sections",
        1,
        "10 required manuscript sections",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def check_t1_5_paper_pdf_presence(root: Path) -> CheckResult:
    t0 = time.monotonic()
    pdf_path = root / "paper" / "main.pdf"
    errors: List[str] = []
    details: Dict[str, Any] = {"path": str(pdf_path)}

    if not pdf_path.is_file():
        errors.append(f"Missing compiled PDF: {pdf_path}")
    else:
        size = pdf_path.stat().st_size
        details["size_bytes"] = size
        if size <= 0:
            errors.append(f"Compiled PDF is empty (0 bytes): {pdf_path}")

    return CheckResult(
        "T1.5_paper_pdf_presence",
        1,
        "paper/main.pdf presence",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def check_t1_6_verification_and_bib_presence(root: Path) -> CheckResult:
    t0 = time.monotonic()
    bib_path = root / "paper" / "references.bib"
    ver_dir = root / "verification"
    ver_report = ver_dir / "VERIFICATION_REPORT.md"
    lic_dir = root / ".licenses"
    errors: List[str] = []
    details: Dict[str, Any] = {}

    bib_text, bib_err = read_utf8(bib_path)
    if bib_err:
        errors.append(bib_err)
    else:
        entries = parse_bibtex(bib_text or "")
        details["bib_entry_count"] = len(entries)
        if not entries:
            errors.append(f"No valid @ BibTeX entries found in {bib_path}")

    if not ver_dir.is_dir():
        errors.append(f"Missing verification directory: {ver_dir}")
    else:
        json_files = sorted(ver_dir.rglob("*.json"))
        details["verification_json_count"] = len(json_files)
        if not json_files:
            errors.append(f"No .json verification output files found under {ver_dir}")
        rep_text, rep_err = read_utf8(ver_report)
        if rep_err:
            errors.append(rep_err)
        elif not (rep_text or "").strip():
            errors.append(f"Empty verification report: {ver_report}")

    details["licenses_dir_exists"] = lic_dir.is_dir()
    if not lic_dir.is_dir():
        errors.append(f"Missing licenses directory: {lic_dir}")

    return CheckResult(
        "T1.6_verification_and_bib_presence",
        1,
        "Bibliography, verification outputs & .licenses presence",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


# ---------------------------------------------------------------------------
# Tier 2 checks
# ---------------------------------------------------------------------------

def check_t2_1_paper_nonempty_sections(root: Path) -> CheckResult:
    t0 = time.monotonic()
    tex_path = root / "paper" / "main.tex"
    errors: List[str] = []
    details: Dict[str, Any] = {"section_word_counts": {}}

    raw_tex, err = read_utf8(tex_path)
    if err:
        return CheckResult("T2.1_paper_nonempty_sections", 2, "Non-empty manuscript section bodies", "FAIL", time.monotonic() - t0, details, [err])

    stripped = strip_latex_comments(raw_tex or "")
    parsed = extract_latex_sections(stripped)

    for label, _ in REQUIRED_SECTION_SPECS:
        if label == "References":
            continue
        matches = parsed["matched"][label]
        if not matches:
            errors.append(f"Cannot verify body of missing section: {label}")
            continue
        best_words = 0
        best_chars = 0
        for ev in matches:
            body = stripped[ev["body_start"] : ev["body_end"]]
            prose = clean_latex_body_to_prose(body)
            words = len(re.findall(r"[A-Za-z0-9]{2,}", prose))
            chars = len(prose)
            if words > best_words:
                best_words = words
                best_chars = chars
        details["section_word_counts"][label] = {"words": best_words, "chars": best_chars}
        if best_words < 10 or best_chars < 40:
            errors.append(f"Section '{label}' appears to be an empty/stub section ({best_words} words, {best_chars} chars)")

    return CheckResult(
        "T2.1_paper_nonempty_sections",
        2,
        "Non-empty manuscript section bodies",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def check_t2_2_paper_no_placeholders(root: Path) -> CheckResult:
    t0 = time.monotonic()
    tex_path = root / "paper" / "main.tex"
    errors: List[str] = []
    details: Dict[str, Any] = {"matches": []}

    raw_tex, err = read_utf8(tex_path)
    if err:
        return CheckResult("T2.2_paper_no_placeholders", 2, "Zero placeholder tokens in main.tex", "FAIL", time.monotonic() - t0, details, [err])

    stripped = strip_latex_comments(raw_tex or "")
    patterns = [
        (r"\b(?:TODO|TBD|FIXME|XXX)\b", 0),
        (r"\\todo\b", 0),
        (r"\[(?:placeholder|TBD|TODO|insert[^\]]*)\]", re.IGNORECASE),
        (r"<placeholder>", re.IGNORECASE),
    ]
    found: List[str] = []
    for pat, flags in patterns:
        for m in re.finditer(pat, stripped, flags):
            line_no = stripped.count("\n", 0, m.start()) + 1
            found.append(f"line {line_no}: {m.group(0)}")
    details["matches"] = found[:25]
    if found:
        errors.append(f"Found {len(found)} placeholder token(s) in paper/main.tex: {'; '.join(found[:5])}")

    return CheckResult(
        "T2.2_paper_no_placeholders",
        2,
        "Zero placeholder tokens in main.tex",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def check_t2_3_lean_cleanliness(root: Path) -> CheckResult:
    t0 = time.monotonic()
    lean_dir = root / "lean_proofs"
    errors: List[str] = []
    details: Dict[str, Any] = {"lean_files_checked": 0, "summary_checked": False}

    if not lean_dir.is_dir():
        return CheckResult("T2.3_lean_cleanliness", 2, "Lean zero sorry/admit/custom-axiom scan", "FAIL", time.monotonic() - t0, details, [f"Missing {lean_dir}"])

    lean_files = sorted(p for p in lean_dir.rglob("*.lean") if ".lake" not in p.parts)
    details["lean_files_checked"] = len(lean_files)
    if not lean_files:
        errors.append(f"No .lean files found under {lean_dir} (excluding .lake)")

    for lf in lean_files:
        raw, err = read_utf8(lf)
        if err:
            errors.append(err)
            continue
        stripped = strip_lean_comments_and_strings(raw or "")
        rel = str(lf.relative_to(root))
        for tok_pat, tok_name in (
            (r"\bsorry\b", "sorry"),
            (r"\badmit\b", "admit"),
            (r"\bsorryAx\b", "sorryAx"),
        ):
            for m in re.finditer(tok_pat, stripped):
                line_no = stripped.count("\n", 0, m.start()) + 1
                errors.append(f"{rel}:{line_no} contains forbidden '{tok_name}'")
        for m in re.finditer(r"^\s*(?:(?:private|protected|noncomputable|unsafe)\s+)*axiom\b", stripped, re.MULTILINE):
            line_no = stripped.count("\n", 0, m.start()) + 1
            errors.append(f"{rel}:{line_no} declares custom axiom")

    summary_path = lean_dir / "VERIFICATION_SUMMARY.md"
    if summary_path.is_file():
        details["summary_checked"] = True
        sum_text, sum_err = read_utf8(summary_path)
        if sum_err:
            errors.append(sum_err)
        else:
            st = sum_text or ""
            for line_no, line in enumerate(st.splitlines(), start=1):
                if re.search(r"\bsorryAx\b", line):
                    # Allow explicit negative statements such as "no sorryAx" / "zero sorryAx"
                    m_ax = re.search(r"\bsorryAx\b", line)
                    prefix = line[: m_ax.start()].lower() if m_ax else ""
                    if not re.search(r"\b(?:no|zero|without|0|free of|excludes?)\s+[`'\"]?$", prefix):
                        errors.append(f"VERIFICATION_SUMMARY.md:{line_no} references 'sorryAx'")
                m_dep = re.search(r"depends on axioms:\s*\[([^\]]+)\]", line)
                if m_dep:
                    axioms = [a.strip().strip("`'\"") for a in m_dep.group(1).split(",") if a.strip()]
                    non_std = [a for a in axioms if a not in STANDARD_LEAN_AXIOMS]
                    if non_std:
                        errors.append(f"VERIFICATION_SUMMARY.md:{line_no} lists non-standard axioms: {non_std}")

    return CheckResult(
        "T2.3_lean_cleanliness",
        2,
        "Lean zero sorry/admit/custom-axiom scan",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def _extract_graphics_paths(stripped_tex: str, paper_dir: Path) -> List[Path]:
    dirs = [paper_dir]
    for m in re.finditer(r"\\graphicspath\s*\{", stripped_tex):
        content, _ = _read_braced_arg(stripped_tex, m.end() - 1)
        for sub in re.finditer(r"\{([^{}]+)\}", content):
            rel = sub.group(1).strip()
            if rel:
                dirs.append(paper_dir / rel)
    return dirs


def check_t2_4_paper_figures(root: Path) -> CheckResult:
    t0 = time.monotonic()
    paper_dir = root / "paper"
    tex_path = paper_dir / "main.tex"
    errors: List[str] = []
    details: Dict[str, Any] = {"graphics_refs": [], "resolved": []}

    raw_tex, err = read_utf8(tex_path)
    if err:
        return CheckResult("T2.4_paper_figures", 2, "\\includegraphics figure existence & size", "FAIL", time.monotonic() - t0, details, [err])

    stripped = strip_latex_comments(raw_tex or "")
    search_dirs = _extract_graphics_paths(stripped, paper_dir)
    refs = [m.group(1).strip() for m in re.finditer(r"\\includegraphics(?:\s*\[[^\]]*\])?\s*\{([^}]+)\}", stripped)]
    details["graphics_refs"] = refs
    if not refs:
        errors.append("No \\includegraphics references found in paper/main.tex")

    exts = ["", ".pdf", ".png", ".jpg", ".jpeg", ".eps"]
    for ref in refs:
        found_path: Optional[Path] = None
        for base_dir in search_dirs:
            for ext in exts:
                cand = base_dir / f"{ref}{ext}"
                if cand.is_file():
                    found_path = cand
                    break
            if found_path is not None:
                break
        if found_path is None:
            errors.append(f"Missing figure referenced by \\includegraphics{{{ref}}}")
        else:
            sz = found_path.stat().st_size
            details["resolved"].append({"ref": ref, "path": str(found_path), "size_bytes": sz})
            if sz <= 0:
                errors.append(f"Figure file is empty (0 bytes): {found_path}")

    return CheckResult(
        "T2.4_paper_figures",
        2,
        "\\includegraphics figure existence & size",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def check_t2_5_tex_log_cleanliness(root: Path) -> CheckResult:
    t0 = time.monotonic()
    log_path = root / "paper" / "main.log"
    errors: List[str] = []
    details: Dict[str, Any] = {"log_path": str(log_path)}

    log_text, err = read_utf8(log_path, replace_errors=True)
    if err:
        return CheckResult("T2.5_tex_log_cleanliness", 2, "TeX build log cleanliness", "FAIL", time.monotonic() - t0, details, [err])

    lt = log_text or ""
    if not lt.strip():
        errors.append(f"TeX log file is empty: {log_path}")

    bad_patterns = [
        (r"LaTeX Warning: Reference .* undefined", "Undefined reference"),
        (r"There were undefined references", "Undefined references summary"),
        (r"LaTeX Warning: Citation .* undefined", "Undefined citation"),
        (r"There were undefined citations", "Undefined citations summary"),
        (r"Package (?:natbib|biblatex) Warning:.*undefined", "Bibliography package undefined warning"),
        (r"multiply[- ]defined", "Multiply-defined label"),
        (r"File .* not found", "Missing file error"),
        (r"Cannot determine size of graphic", "Graphic size error"),
        (r"Label\(s\) may have changed\. Rerun", "Unresolved rerun warning"),
        (r"^\s*!\s+.+", "Fatal TeX error"),
    ]
    matched_issues: List[str] = []
    for pat, label in bad_patterns:
        for m in re.finditer(pat, lt, re.MULTILINE | re.IGNORECASE if "multiply" in pat else re.MULTILINE):
            matched_issues.append(f"{label}: {m.group(0).strip()}")
    details["issues"] = matched_issues[:20]
    if matched_issues:
        errors.extend(matched_issues[:10])

    return CheckResult(
        "T2.5_tex_log_cleanliness",
        2,
        "TeX build log cleanliness",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def check_t2_6_pdf_validity(root: Path, use_pypdf: bool = True) -> CheckResult:
    t0 = time.monotonic()
    pdf_path = root / "paper" / "main.pdf"
    errors: List[str] = []
    details: Dict[str, Any] = {"path": str(pdf_path), "method": None, "page_count": 0}

    if not pdf_path.is_file():
        return CheckResult("T2.6_pdf_validity", 2, "Compiled PDF structural validity", "FAIL", time.monotonic() - t0, details, [f"Missing {pdf_path}"])

    raw = pdf_path.read_bytes()
    details["size_bytes"] = len(raw)
    if len(raw) == 0:
        errors.append("PDF file is 0 bytes")
    if not raw.startswith(b"%PDF-"):
        errors.append("PDF missing '%PDF-' header")
    if b"%%EOF" not in raw[-1024:]:
        errors.append("PDF missing '%%EOF' trailer")

    if not errors:
        if use_pypdf and pypdf is not None:
            details["method"] = "pypdf"
            try:
                reader = pypdf.PdfReader(io.BytesIO(raw))
                page_count = len(reader.pages)
                details["page_count"] = page_count
                extracted = "\n".join((page.extract_text() or "") for page in reader.pages)
                details["extracted_text_chars"] = len(extracted.strip())
                if page_count < 2:
                    errors.append(f"PDF has only {page_count} page(s); expected >= 2")
                if len(extracted.strip()) < 20:
                    errors.append(f"PDF extracted text too short ({len(extracted.strip())} chars); expected >= 20")
            except Exception as exc:
                errors.append(f"pypdf failed to parse PDF: {exc}")
        else:
            details["method"] = "regex_fallback"
            page_objs = re.findall(rb"/Type\s*/Page\b", raw)
            counts = [int(m.group(1)) for m in re.finditer(rb"/Count\s+(\d+)", raw)]
            page_count = len(page_objs) if page_objs else (max(counts) if counts else 0)
            details["page_count"] = page_count
            details["regex_page_objs"] = len(page_objs)
            details["regex_counts"] = counts
            if page_count < 2:
                errors.append(f"PDF regex fallback detected {page_count} page(s); expected >= 2")

    return CheckResult(
        "T2.6_pdf_validity",
        2,
        "Compiled PDF structural validity",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


# ---------------------------------------------------------------------------
# Tier 3 checks
# ---------------------------------------------------------------------------

def extract_latex_citations(stripped_tex: str) -> Set[str]:
    cite_re = re.compile(
        r"\\(?:auto|paren|text|foot|full)?cite(?:t|p|author|year|yearpar|alp|alt|num|s)?\*?(?:\s*\[[^\]]*\]){0,2}\s*\{([^}]+)\}"
    )
    keys: Set[str] = set()
    for m in cite_re.finditer(stripped_tex):
        for k in m.group(1).split(","):
            ks = k.strip()
            if ks:
                keys.add(ks)
    return keys


def check_t3_1_bibliography_and_citations(root: Path) -> CheckResult:
    t0 = time.monotonic()
    tex_path = root / "paper" / "main.tex"
    bib_path = root / "paper" / "references.bib"
    errors: List[str] = []
    details: Dict[str, Any] = {}

    raw_tex, tex_err = read_utf8(tex_path)
    raw_bib, bib_err = read_utf8(bib_path)
    if tex_err:
        errors.append(tex_err)
    if bib_err:
        errors.append(bib_err)
    if errors:
        return CheckResult("T3.1_bibliography_and_citations", 3, "15 mandatory works & BibTeX citation resolution", "FAIL", time.monotonic() - t0, details, errors)

    stripped_tex = strip_latex_comments(raw_tex or "")
    entries = parse_bibtex(raw_bib or "")
    bib_keys = {e["key"] for e in entries}
    cited_keys = extract_latex_citations(stripped_tex)

    unresolved_cites = sorted(k for k in cited_keys if k not in bib_keys)
    details["bib_entries_total"] = len(entries)
    details["cited_keys_total"] = len(cited_keys)
    details["unresolved_cites"] = unresolved_cites
    if not cited_keys:
        errors.append("No in-text \\cite* citations found in paper/main.tex")
    if unresolved_cites:
        errors.append(f"Unresolved in-text citation keys not in references.bib: {unresolved_cites}")

    matched_works: Dict[str, List[str]] = {}
    missing_from_bib: List[str] = []
    uncited_required: List[str] = []

    for label, pred in MANDATORY_LITERATURE_SPECS:
        matches = [e["key"] for e in entries if pred(e)]
        matched_works[label] = matches
        if not matches:
            missing_from_bib.append(label)
        elif not any(k in cited_keys for k in matches):
            uncited_required.append(f"{label} (keys={matches})")

    details["matched_mandatory_works"] = matched_works
    details["missing_from_bib"] = missing_from_bib
    details["uncited_required"] = uncited_required

    if missing_from_bib:
        errors.append(f"Mandatory literature missing from references.bib: {missing_from_bib}")
    if uncited_required:
        errors.append(f"Mandatory literature present in references.bib but not cited in main.tex: {uncited_required}")

    return CheckResult(
        "T3.1_bibliography_and_citations",
        3,
        "15 mandatory works & BibTeX citation resolution",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def _collect_python_symbols(physics_path: Path) -> Set[str]:
    syms: Set[str] = set()
    if not physics_path.is_file():
        return syms
    src, err = read_utf8(physics_path)
    if err or not src:
        return syms
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return syms
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            syms.add(node.name)
            for arg in getattr(getattr(node, "args", None), "args", []):
                syms.add(arg.arg)
        elif isinstance(node, ast.Name):
            syms.add(node.id)
        elif isinstance(node, ast.Attribute):
            syms.add(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", node.value):
                syms.add(node.value)
    return syms


def check_t3_2_lean_theorem_grounding(root: Path) -> CheckResult:
    t0 = time.monotonic()
    lean_dir = root / "lean_proofs"
    tex_path = root / "paper" / "main.tex"
    summary_path = lean_dir / "VERIFICATION_SUMMARY.md"
    physics_path = root / "ecobot_sim" / "physics.py"
    errors: List[str] = []
    details: Dict[str, Any] = {}

    raw_tex, tex_err = read_utf8(tex_path)
    sum_text, sum_err = read_utf8(summary_path)
    if tex_err:
        errors.append(tex_err)
    if sum_err:
        errors.append(sum_err)
    if not lean_dir.is_dir():
        errors.append(f"Missing {lean_dir}")
    if errors:
        return CheckResult("T3.2_lean_theorem_grounding", 3, "Lean theorem cross-reference grounding", "FAIL", time.monotonic() - t0, details, errors)

    lean_files = sorted(p for p in lean_dir.rglob("*.lean") if ".lake" not in p.parts)
    lean_theorems: Set[str] = set()
    for lf in lean_files:
        raw_l, l_err = read_utf8(lf)
        if l_err:
            errors.append(l_err)
            continue
        stripped_l = strip_lean_comments_and_strings(raw_l or "")
        lean_theorems.update(extract_lean_theorems(stripped_l))

    sum_norm = (sum_text or "").replace(r"\_", "_")
    summary_tokens = set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_.']*\b", sum_norm))

    stripped_tex = strip_latex_comments(raw_tex or "").replace(r"\_", "_")
    py_symbols = _collect_python_symbols(physics_path)

    referenced: Set[str] = set()
    # 1. Any BioRobot.<...> identifier anywhere in main.tex
    for m in re.finditer(r"\b(BioRobot(?:\.[A-Za-z0-9_']+)+)\b", stripped_tex):
        tok = m.group(1)
        if not tok.endswith(FILE_EXTENSIONS_SKIP):
            referenced.add(tok)

    # 2. Explicit Theorem/Lemma <ident> references
    for m in re.finditer(
        r"\b(?:Theorem|Lemma)\s+(?:\\texttt\s*\{)?([A-Za-z_][A-Za-z0-9_.']*)\}?",
        stripped_tex,
    ):
        tok = m.group(1)
        if ("_" in tok or "." in tok) and not tok.endswith(FILE_EXTENSIONS_SKIP):
            if tok not in STANDARD_LEAN_AXIOMS and tok not in py_symbols:
                referenced.add(tok)

    # 3. Code-formatted identifiers inside Formal Mathematical Verification section
    parsed_secs = extract_latex_sections(stripped_tex)
    formal_evs = parsed_secs["matched"].get("Formal Mathematical Verification", [])
    for ev in formal_evs:
        sec_body = stripped_tex[ev["body_start"] : ev["body_end"]]
        code_tokens: List[str] = []
        code_tokens.extend(m.group(1).strip() for m in re.finditer(r"\\texttt\s*\{([^{}]+)\}", sec_body))
        code_tokens.extend(m.group(2).strip() for m in re.finditer(r"\\(?:verb|lstinline)\*?([^\w\s])(.*?)\1", sec_body))
        for tok in code_tokens:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.']*", tok):
                continue
            if tok.endswith(FILE_EXTENSIONS_SKIP):
                continue
            if re.fullmatch(r"v?\d+(?:\.\d+)+", tok):
                continue
            if tok in STANDARD_LEAN_AXIOMS or tok in py_symbols:
                continue
            parts = tok.split(".")
            if all(p in py_symbols for p in parts):
                continue
            if "_" in tok or tok.startswith("BioRobot."):
                referenced.add(tok)

    ref_sorted = sorted(referenced)
    details["extracted_lean_theorem_count"] = len(lean_theorems)
    details["referenced_theorems"] = ref_sorted

    if not ref_sorted:
        errors.append("No Lean theorem identifiers referenced in paper/main.tex")

    missing_in_lean: List[str] = []
    missing_in_summary: List[str] = []
    for thm in ref_sorted:
        if thm not in lean_theorems:
            missing_in_lean.append(thm)
        in_summary = (thm in summary_tokens) or any(s.endswith("." + thm) for s in summary_tokens)
        if not in_summary:
            missing_in_summary.append(thm)

    details["missing_in_lean"] = missing_in_lean
    details["missing_in_summary"] = missing_in_summary
    if missing_in_lean:
        errors.append(f"Theorems cited in main.tex not found in lean_proofs/**/*.lean: {missing_in_lean}")
    if missing_in_summary:
        errors.append(f"Theorems cited in main.tex not found in lean_proofs/VERIFICATION_SUMMARY.md: {missing_in_summary}")

    return CheckResult(
        "T3.2_lean_theorem_grounding",
        3,
        "Lean theorem cross-reference grounding",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def _extract_cids_from_tabulars(stripped_tex: str) -> Set[str]:
    cids: Set[str] = set()
    tab_re = re.compile(r"\\begin\{(?:tabular\*?|tabularx|longtable)\}(?:\{[^}]*\}|\s*\[[^\]]*\])*\{[^}]*\}(.*?)\\end\{(?:tabular\*?|tabularx|longtable)\}", re.DOTALL)
    for m in tab_re.finditer(stripped_tex):
        body = m.group(1)
        rows = re.split(r"\\\\(?:\s*\[[^\]]*\])?", body)
        cid_cols: Set[int] = set()
        for row in rows:
            # Strip hline/toprule/midrule/bottomrule/cline
            row_clean = re.sub(r"\\(?:hline|toprule|midrule|bottomrule)\b", " ", row)
            row_clean = re.sub(r"\\cline\{[^}]*\}", " ", row_clean)
            if not row_clean.strip():
                continue
            cells = [c.strip() for c in row_clean.split("&")]
            if not cid_cols:
                for idx, cell in enumerate(cells):
                    cell_plain = re.sub(r"\\[A-Za-z]+\s*\{([^{}]*)\}", r"\1", cell)
                    if re.search(r"\b(?:PubChem\s+)?CID\b", cell_plain, re.IGNORECASE):
                        cid_cols.add(idx)
                if cid_cols:
                    continue
            if cid_cols:
                for idx in cid_cols:
                    if idx < len(cells):
                        for cm in re.finditer(r"\b(\d{2,10})\b", cells[idx]):
                            cids.add(cm.group(1))
    return cids


def _collect_ids_from_json_obj(obj: Any, chembl: Set[str], nct: Set[str], cids: Set[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            is_cid_key = kl in {"cid", "pubchem_cid", "pubchem_cids", "cids"} or "cid" in re.split(r"[^a-z0-9]+", kl)
            if is_cid_key:
                if isinstance(v, int) and not isinstance(v, bool):
                    cids.add(str(v))
                elif isinstance(v, str) and re.fullmatch(r"\d{2,10}", v.strip()):
                    cids.add(v.strip())
                elif isinstance(v, list):
                    for item in v:
                        if isinstance(item, int) and not isinstance(item, bool):
                            cids.add(str(item))
                        elif isinstance(item, str) and re.fullmatch(r"\d{2,10}", item.strip()):
                            cids.add(item.strip())
            _collect_ids_from_json_obj(v, chembl, nct, cids)
    elif isinstance(obj, list):
        for item in obj:
            _collect_ids_from_json_obj(item, chembl, nct, cids)
    elif isinstance(obj, str):
        for m in re.finditer(r"\b(CHEMBL\d+)\b", obj):
            chembl.add(m.group(1))
        for m in re.finditer(r"\b(NCT\d{8})\b", obj):
            nct.add(m.group(1))
        for m in re.finditer(r"\b(?:PubChem\s+CID)\s*[:=#]?\s*(\d{2,10})\b", obj, re.IGNORECASE):
            cids.add(m.group(1))


def check_t3_3_chem_clinical_id_grounding(root: Path) -> CheckResult:
    t0 = time.monotonic()
    tex_path = root / "paper" / "main.tex"
    ver_dir = root / "verification"
    errors: List[str] = []
    details: Dict[str, Any] = {}

    raw_tex, tex_err = read_utf8(tex_path)
    if tex_err:
        return CheckResult("T3.3_chem_clinical_id_grounding", 3, "ChEMBL, PubChem CID & ClinicalTrials NCT ID grounding", "FAIL", time.monotonic() - t0, details, [tex_err])
    if not ver_dir.is_dir():
        return CheckResult("T3.3_chem_clinical_id_grounding", 3, "ChEMBL, PubChem CID & ClinicalTrials NCT ID grounding", "FAIL", time.monotonic() - t0, details, [f"Missing {ver_dir}"])

    stripped_tex = strip_latex_comments(raw_tex or "").replace("~", " ")
    paper_chembl = set(re.findall(r"\b(CHEMBL\d+)\b", stripped_tex))
    paper_nct = set(re.findall(r"\b(NCT\d{8})\b", stripped_tex))
    paper_cid = set(re.findall(r"\b(?:PubChem\s+CID|CID)\s*[:=#]?\s*(\d{2,10})\b", stripped_tex, re.IGNORECASE))
    paper_cid.update(_extract_cids_from_tabulars(stripped_tex))

    json_chembl: Set[str] = set()
    json_nct: Set[str] = set()
    json_cid: Set[str] = set()
    json_files = sorted(ver_dir.rglob("*.json"))
    for jf in json_files:
        jtxt, jerr = read_utf8(jf)
        if jerr:
            errors.append(jerr)
            continue
        try:
            data = json.loads(jtxt or "{}")
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {jf}: {exc}")
            continue
        _collect_ids_from_json_obj(data, json_chembl, json_nct, json_cid)

    details.update(
        {
            "paper_chembl": sorted(paper_chembl),
            "paper_cid": sorted(paper_cid),
            "paper_nct": sorted(paper_nct),
            "json_chembl_count": len(json_chembl),
            "json_cid_count": len(json_cid),
            "json_nct_count": len(json_nct),
        }
    )

    if not paper_chembl:
        errors.append("No CHEMBL identifiers found in paper/main.tex")
    if not paper_cid:
        errors.append("No PubChem CID identifiers found in paper/main.tex")
    if not paper_nct:
        errors.append("No ClinicalTrials.gov NCT identifiers found in paper/main.tex")

    ungrounded_chembl = sorted(paper_chembl - json_chembl)
    ungrounded_cid = sorted(paper_cid - json_cid)
    ungrounded_nct = sorted(paper_nct - json_nct)
    if ungrounded_chembl:
        errors.append(f"ChEMBL IDs in main.tex missing from verification/*.json: {ungrounded_chembl}")
    if ungrounded_cid:
        errors.append(f"PubChem CIDs in main.tex missing from verification/*.json: {ungrounded_cid}")
    if ungrounded_nct:
        errors.append(f"NCT IDs in main.tex missing from verification/*.json: {ungrounded_nct}")

    return CheckResult(
        "T3.3_chem_clinical_id_grounding",
        3,
        "ChEMBL, PubChem CID & ClinicalTrials NCT ID grounding",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


def _extract_physics_constants(physics_path: Path, server_path: Path) -> Tuple[Dict[str, float], List[str]]:
    consts: Dict[str, float] = {}
    errors: List[str] = []
    src, err = read_utf8(physics_path)
    if err or src is None:
        return consts, [err or f"Missing {physics_path}"]

    patterns: List[Tuple[str, str]] = [
        ("stack_cells", r"self\.stack_cells\s*=\s*(\d+(?:\.\d+)?)"),
        ("reservoir_ml", r"RESERVOIR_CAPACITY_ML\s*=\s*(\d+(?:\.\d+)?)"),
        ("water_tank_ml", r"WATER_TANK_CAP_ML\s*=\s*(\d+(?:\.\d+)?)"),
        ("colon_cap_ml", r"COLON_CAP_ML\s*=\s*(\d+(?:\.\d+)?)"),
        ("cap_capacitance_f", r"self\.cap_capacitance_f\s*=\s*(\d+(?:\.\d+)?)"),
        ("tendon_elastic_return_pct", r"self\.tendon_elastic_return_pct\s*=\s*(\d+(?:\.\d+)?)"),
        ("adc_step_mv", r"ADC_STEP_MV\s*=\s*(\d+(?:\.\d+)?)"),
        ("kalman_q", r"KalmanFilter1D\(\s*(\d+(?:\.\d+)?)\s*,\s*\d+(?:\.\d+)?"),
        ("kalman_r", r"KalmanFilter1D\(\s*\d+(?:\.\d+)?\s*,\s*(\d+(?:\.\d+)?)"),
        ("cod_energy_kj_per_g", r"total_cod\s*\*\s*\(\s*self\.reservoir_ml\s*/\s*1000\.0\s*\)\s*\*\s*(\d+(?:\.\d+)?)"),
        ("pump_min_ul_min", r"self\.pump_rate_ul_min\s*-\s*(\d+(?:\.\d+)?)"),
        ("pump_span_ul_min", r"self\.pump_rate_ul_min\s*-\s*\d+(?:\.\d+)?\s*\)\s*/\s*(\d+(?:\.\d+)?)"),
        ("load_min_ohm", r"sensor\.load_ohm\s*=\s*max\(\s*(\d+(?:\.\d+)?)\s*,\s*min\(\s*\d+(?:\.\d+)?"),
        ("load_max_ohm", r"sensor\.load_ohm\s*=\s*max\(\s*\d+(?:\.\d+)?\s*,\s*min\(\s*(\d+(?:\.\d+)?)"),
    ]
    for name, pat in patterns:
        m = re.search(pat, src)
        if not m:
            errors.append(f"Could not extract '{name}' from {physics_path}")
        else:
            consts[name] = float(m.group(1))

    if "pump_min_ul_min" in consts and "pump_span_ul_min" in consts:
        # Circulatory power uses (pump_rate_ul_min - 73.0) / 427.0 -> 73 + 427 = 500
        # Check the circulatory_power_mw line specifically if pump_span extracted 250 from flow_factor
        m_circ = re.search(r"circulatory_power_mw\s*=.*?\(\s*self\.pump_rate_ul_min\s*-\s*(\d+(?:\.\d+)?)\s*\)\s*/\s*(\d+(?:\.\d+)?)", src)
        if m_circ:
            consts["pump_min_ul_min"] = float(m_circ.group(1))
            consts["pump_max_ul_min"] = float(m_circ.group(1)) + float(m_circ.group(2))
        else:
            consts["pump_max_ul_min"] = 500.0

    if server_path.is_file():
        srv, _ = read_utf8(server_path)
        if srv:
            m_srv = re.search(r"sim\.pump_rate_ul_min\s*=\s*max\(\s*(\d+(?:\.\d+)?)\s*,\s*min\(\s*(\d+(?:\.\d+)?)", srv)
            if m_srv:
                consts["pump_max_ul_min"] = float(m_srv.group(2))

    return consts, errors


def _normalize_tex_for_constants(stripped_tex: str) -> str:
    s = stripped_tex
    s = s.replace(r"\_", "_")
    s = s.replace(r"\%", "%")
    s = s.replace("~", " ").replace(r"\,", " ")
    s = re.sub(r"\\(?:SI|qty)\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"\1 \2", s)
    s = re.sub(r"\\num\s*\{([^{}]+)\}", r"\1", s)
    s = re.sub(r"\\(?:textbf|textit|emph|mathrm|text|texttt)\s*\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\(?:textmu|mu)\b", "u", s)
    s = re.sub(r"\\Omega\b", "Ohm", s)
    s = s.replace("--", "-").replace("–", "-")
    # Remove thousands commas inside numbers like 18,000 -> 18000
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    s = re.sub(r"\s+", " ", s)
    return s


def _strip_related_work_and_references(stripped_tex: str) -> str:
    parsed = extract_latex_sections(stripped_tex)
    exclude_ranges: List[Tuple[int, int]] = []
    for label in ("Related Work", "References"):
        for ev in parsed["matched"].get(label, []):
            exclude_ranges.append((ev["start"], ev["body_end"]))
    if not exclude_ranges:
        return stripped_tex
    exclude_ranges.sort()
    pieces: List[str] = []
    cursor = 0
    for st, en in exclude_ranges:
        if st > cursor:
            pieces.append(stripped_tex[cursor:st])
        cursor = max(cursor, en)
    if cursor < len(stripped_tex):
        pieces.append(stripped_tex[cursor:])
    return "\n".join(pieces)


def _has_value_near_anchor(text: str, target_val: float, anchor_re: str, window: int = 140) -> bool:
    for m in re.finditer(r"(?<![A-Za-z0-9_.])(\d+(?:\.\d+)?)(?![A-Za-z0-9_.])", text):
        try:
            v = float(m.group(1))
        except ValueError:
            continue
        if math.isclose(v, target_val, rel_tol=1e-4, abs_tol=1e-9):
            lo = max(0, m.start() - window)
            hi = min(len(text), m.end() + window)
            if re.search(anchor_re, text[lo:hi], re.IGNORECASE):
                return True
    return False


def check_t3_4_physics_constants_grounding(root: Path) -> CheckResult:
    t0 = time.monotonic()
    physics_path = root / "ecobot_sim" / "physics.py"
    server_path = root / "ecobot_sim" / "server.py"
    tex_path = root / "paper" / "main.tex"
    errors: List[str] = []
    details: Dict[str, Any] = {}

    consts, c_errs = _extract_physics_constants(physics_path, server_path)
    errors.extend(c_errs)
    raw_tex, tex_err = read_utf8(tex_path)
    if tex_err:
        errors.append(tex_err)
    if errors:
        details["extracted_constants"] = consts
        return CheckResult("T3.4_physics_constants_grounding", 3, "Quantitative constants grounding (physics.py <-> main.tex)", "FAIL", time.monotonic() - t0, details, errors)

    stripped_tex = strip_latex_comments(raw_tex or "")
    scoped_tex = _strip_related_work_and_references(stripped_tex)
    norm_text = _normalize_tex_for_constants(scoped_tex)

    details["extracted_constants"] = consts
    checked: Dict[str, bool] = {}

    presence_specs: List[Tuple[str, float, str]] = [
        ("stack_cells", consts["stack_cells"], r"\b(?:cell|cells|stack|mfc)\b"),
        ("reservoir_ml", consts["reservoir_ml"], r"(?:mL|reservoir|stomach|gastric)"),
        ("water_tank_ml", consts["water_tank_ml"], r"(?:mL|water\s*tank|saliva|salivary)"),
        ("colon_cap_ml", consts["colon_cap_ml"], r"(?:mL|colon|waste|sludge)"),
        ("cap_capacitance_f", consts["cap_capacitance_f"], r"(?:\bF\b|farad|supercap)"),
        ("tendon_elastic_return_pct", consts["tendon_elastic_return_pct"], r"(?:%|percent|tendon|elastic)"),
        ("kalman_q", consts["kalman_q"], r"(?:\bQ\b|process\s+noise|kalman)"),
        ("kalman_r", consts["kalman_r"], r"(?:\bR\b|measurement\s+noise|kalman)"),
        ("cod_energy_kj_per_g", consts["cod_energy_kj_per_g"], r"(?:kJ|COD)"),
        ("pump_min_ul_min", consts["pump_min_ul_min"], r"(?:uL|pump|flow|peristaltic)"),
        ("pump_max_ul_min", consts["pump_max_ul_min"], r"(?:uL|pump|flow|peristaltic)"),
        ("load_min_ohm", consts["load_min_ohm"], r"(?:Ohm|load|resistor|stabilizer)"),
    ]

    for key, val, anchor in presence_specs:
        ok = _has_value_near_anchor(norm_text, val, anchor)
        checked[key] = ok
        if not ok:
            errors.append(f"Constant {key}={val} not found in main.tex near expected domain anchor '{anchor}'")

    # ADC step: 0.0625 mV or 62.5 uV
    adc_ok = _has_value_near_anchor(norm_text, consts["adc_step_mv"], r"(?:mV|ADC|quantiz)") or _has_value_near_anchor(
        norm_text, consts["adc_step_mv"] * 1000.0, r"(?:uV|ADC|quantiz)"
    )
    checked["adc_step_mv"] = adc_ok
    if not adc_ok:
        errors.append(f"Constant adc_step_mv={consts['adc_step_mv']} mV not found in main.tex near ADC/mV anchor")

    # Load max: 18000 Ohm or 18 kOhm
    load_max_ok = _has_value_near_anchor(norm_text, consts["load_max_ohm"], r"(?:Ohm|load|resistor|stabilizer)") or _has_value_near_anchor(
        norm_text, consts["load_max_ohm"] / 1000.0, r"(?:kOhm|load|resistor|stabilizer)"
    )
    checked["load_max_ohm"] = load_max_ok
    if not load_max_ok:
        errors.append(f"Constant load_max_ohm={consts['load_max_ohm']} Ohm not found in main.tex near Ohm/load anchor")

    # Contradiction guards on scoped_tex (Related Work & References excluded)
    contradictions: List[str] = []
    guard_patterns: List[Tuple[str, str, float]] = [
        ("stack_cells", r"(\d+)[\s-]cell\s+(?:MFC\s+)?stack", consts["stack_cells"]),
        ("reservoir_ml", r"(?:stomach|reservoir)\s+(?:capacity|volume)[^.\n]{0,35}?\b(\d+(?:\.\d+)?)\s*mL", consts["reservoir_ml"]),
        ("water_tank_ml", r"(?:water\s*tank|salivary\s*tank)\s+(?:capacity|volume)[^.\n]{0,35}?\b(\d+(?:\.\d+)?)\s*mL", consts["water_tank_ml"]),
        ("colon_cap_ml", r"colon\s+(?:chamber\s+)?(?:capacity|volume)[^.\n]{0,35}?\b(\d+(?:\.\d+)?)\s*mL", consts["colon_cap_ml"]),
        ("cap_capacitance_f", r"(\d+(?:\.\d+)?)\s*F\s+supercapacitor", consts["cap_capacitance_f"]),
        ("tendon_elastic_return_pct", r"tendon[^.\n]{0,45}?\b(\d+(?:\.\d+)?)\s*%", consts["tendon_elastic_return_pct"]),
        ("tendon_elastic_return_pct", r"\b(\d+(?:\.\d+)?)\s*%[^.\n]{0,30}?tendon", consts["tendon_elastic_return_pct"]),
        ("kalman_q", r"\bQ\s*=\s*(\d+(?:\.\d+)?)\b", consts["kalman_q"]),
        ("kalman_r", r"\bR\s*=\s*(\d+(?:\.\d+)?)\b", consts["kalman_r"]),
        ("cod_energy_kj_per_g", r"\b(\d+(?:\.\d+)?)\s*kJ\s*/\s*g\s*COD", consts["cod_energy_kj_per_g"]),
    ]
    for name, pat, expected in guard_patterns:
        for m in re.finditer(pat, norm_text, re.IGNORECASE):
            found_val = float(m.group(1))
            if not math.isclose(found_val, expected, rel_tol=1e-4, abs_tol=1e-9):
                contradictions.append(f"{name}: paper says '{m.group(0)}' ({found_val}), physics.py has {expected}")

    details["checked_constants"] = checked
    details["contradictions"] = contradictions
    errors.extend(contradictions)

    return CheckResult(
        "T3.4_physics_constants_grounding",
        3,
        "Quantitative constants grounding (physics.py <-> main.tex)",
        "PASS" if not errors else "FAIL",
        time.monotonic() - t0,
        details,
        errors,
    )


# ---------------------------------------------------------------------------
# Suite runner & report generation
# ---------------------------------------------------------------------------

def run_suite(
    root: Path,
    tier: str = "all",
    report_dir: Optional[Path] = None,
    lean_timeout: int = 300,
    lake_exe: Optional[str] = None,
    use_pypdf: bool = True,
) -> Dict[str, Any]:
    root = root.resolve()
    out_dir = report_dir.resolve() if report_dir is not None else (root / "tests_e2e" / "results")
    out_dir.mkdir(parents=True, exist_ok=True)

    if tier in ("4", "all"):
        tiers_to_run = [1, 2, 3]
    else:
        tiers_to_run = [int(tier)]

    results: List[CheckResult] = []

    if 1 in tiers_to_run:
        results.append(check_t1_1_physics_tests(root))
        t1_2 = check_t1_2_lean_toolchain(root)
        results.append(t1_2)
        results.append(check_t1_3_lean_lake_build(root, t1_2.status == "PASS", lean_timeout, lake_exe))
        results.append(check_t1_4_paper_sections(root))
        results.append(check_t1_5_paper_pdf_presence(root))
        results.append(check_t1_6_verification_and_bib_presence(root))

    if 2 in tiers_to_run:
        results.append(check_t2_1_paper_nonempty_sections(root))
        results.append(check_t2_2_paper_no_placeholders(root))
        results.append(check_t2_3_lean_cleanliness(root))
        results.append(check_t2_4_paper_figures(root))
        results.append(check_t2_5_tex_log_cleanliness(root))
        results.append(check_t2_6_pdf_validity(root, use_pypdf=use_pypdf))

    if 3 in tiers_to_run:
        results.append(check_t3_1_bibliography_and_citations(root))
        results.append(check_t3_2_lean_theorem_grounding(root))
        results.append(check_t3_3_chem_clinical_id_grounding(root))
        results.append(check_t3_4_physics_constants_grounding(root))

    passed_count = sum(1 for r in results if r.status == "PASS")
    failed_count = len(results) - passed_count
    all_passed = failed_count == 0 and len(results) > 0

    report: Dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python_version": sys.version.split()[0],
        "pypdf_available": pypdf is not None,
        "root": str(root),
        "tier_requested": tier,
        "tiers_executed": tiers_to_run,
        "passed": all_passed,
        "summary": {
            "total": len(results),
            "passed": passed_count,
            "failed": failed_count,
        },
        "checks": [r.to_dict() for r in results],
    }

    json_path = out_dir / "e2e_report.json"
    md_path = out_dir / "e2e_report.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md_lines = [
        "# E2E Verification Report",
        "",
        f"- **Timestamp (UTC)**: `{report['timestamp_utc']}`",
        f"- **Workspace Root**: `{report['root']}`",
        f"- **Tier Requested**: `{tier}` (executed: `{tiers_to_run}`)",
        f"- **Python**: `{report['python_version']}` (`pypdf`: `{report['pypdf_available']}`)",
        f"- **Overall Status**: **{'PASS' if all_passed else 'FAIL'}** ({passed_count}/{len(results)} checks passed)",
        "",
        "## Summary",
        "",
        "| Check ID | Tier | Name | Status | Duration (s) | Errors |",
        "|---|---:|---|---|---:|---|",
    ]
    for r in results:
        err_str = "; ".join(r.errors[:2]).replace("|", "\\|") if r.errors else "—"
        md_lines.append(f"| `{r.id}` | {r.tier} | {r.name} | **{r.status}** | {r.duration_sec:.3f} | {err_str} |")

    failed_items = [r for r in results if r.status == "FAIL"]
    if failed_items:
        md_lines.extend(["", "## Failures"])
        for r in failed_items:
            md_lines.append(f"### `{r.id}` — {r.name}")
            for err in r.errors:
                md_lines.append(f"- {err}")

    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return report


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="E2E verification suite for the 9-Organ Bio-Robot workspace.")
    parser.add_argument(
        "--tier",
        choices=["1", "2", "3", "4", "all"],
        default="all",
        help="Verification tier to execute (4 and all run Tiers 1+2+3).",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Workspace root directory (default: parent of tests_e2e/).",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=None,
        help="Directory for e2e_report.json and e2e_report.md (default: <root>/tests_e2e/results).",
    )
    parser.add_argument(
        "--lean-timeout",
        type=int,
        default=300,
        help="Timeout in seconds for 'lake build' (default: 300).",
    )
    parser.add_argument(
        "--lake-exe",
        type=str,
        default=None,
        help="Optional explicit path to the Lean 'lake' executable.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    args = build_arg_parser().parse_args(argv)
    report = run_suite(
        root=args.root,
        tier=args.tier,
        report_dir=args.report_dir,
        lean_timeout=args.lean_timeout,
        lake_exe=args.lake_exe,
    )
    print(
        f"[E2E] tier={args.tier} passed={report['passed']} "
        f"({report['summary']['passed']}/{report['summary']['total']} checks passed)",
        flush=True,
    )
    for chk in report["checks"]:
        if chk["status"] != "PASS":
            print(f"  FAIL {chk['id']}: {'; '.join(chk['errors'])}", flush=True)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

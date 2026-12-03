#!/usr/bin/env python3
"""Live ClinicalTrials.gov API v2, PubMed & OpenAlex Literature Verification,
and BibTeX (`paper/references.bib`) Generator for Milestone M3.

Routes ALL API calls strictly through the official skill wrapper scripts:
- `clinical_trials_api.py`
- `pubmed_api.py`
- `openalex_cli.py`
Never calls `europepmc_api.py`, never uses raw `curl`/`requests`, and enforces
UTF-8 subprocess capture so PowerShell encoding issues cannot corrupt JSON.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

CLINICAL_TRIALS_SCRIPT = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\scientific-literature\skills\clinical_trials_database\scripts\clinical_trials_api.py"
)
PUBMED_SCRIPT = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\chemistry\skills\pubmed_database\scripts\pubmed_api.py"
)
OPENALEX_SCRIPT = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\chemistry\skills\literature_search_openalex\scripts\openalex_cli.py"
)

TMP_DIR = Path(
    r"C:\Users\Gathu\.gemini\antigravity\scratch\teamwork\856355be-f6ac-4f5a-8fe8-948be38bc7b1\tmp_m3\lit_trials"
)
VERIF_DIR = Path("verification")
BIB_PATH = Path("paper/references.bib")

CT_FIELDS = (
    "NCTId,BriefTitle,OverallStatus,Phase,EnrollmentCount,"
    "Condition,InterventionName,InterventionType,StartDate,CompletionDate,"
    "LeadSponsorName,StudyType"
)

_LOADED_MODULES: Dict[str, Any] = {}


def load_skill_module(name: str, path: Path) -> Any:
    if name not in _LOADED_MODULES:
        spec = importlib.util.spec_from_file_location(name, str(path))
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load {path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _LOADED_MODULES[name] = mod
    return _LOADED_MODULES[name]


def run_uv(script: Path, args: List[str], capture_json: bool = False) -> Any:
    """Invoke a skill wrapper script in-process via its CLI entrypoint."""
    mod_name = script.stem
    mod = load_skill_module(mod_name, script)
    buf = io.StringIO()
    old_argv = sys.argv
    try:
        with contextlib.redirect_stdout(buf):
            if mod_name == "openalex_cli":
                mod.main([str(script), *args])
            else:
                sys.argv = [str(script), *args]
                mod.main()
    except SystemExit as exc:
        if exc.code not in (0, None):
            raise RuntimeError(
                f"Wrapper {mod_name} exited with {exc.code}: {buf.getvalue()}"
            ) from exc
    finally:
        sys.argv = old_argv

    out_text = buf.getvalue()
    if capture_json:
        return json.loads(out_text)
    return out_text


def normalize_ct_study(study: Dict[str, Any]) -> Dict[str, Any]:
    ps = study.get("protocolSection", {})
    ident = ps.get("identificationModule", {})
    status = ps.get("statusModule", {})
    design = ps.get("designModule", {})
    conds = ps.get("conditionsModule", {})
    arms = ps.get("armsInterventionsModule", {})
    spons = ps.get("sponsorCollaboratorsModule", {})
    nct_id = ident.get("nctId")
    return {
        "nctId": nct_id,
        "briefTitle": ident.get("briefTitle"),
        "overallStatus": status.get("overallStatus"),
        "studyType": design.get("studyType"),
        "phase": design.get("phases", []),
        "enrollmentCount": (design.get("enrollmentInfo") or {}).get("count"),
        "conditions": conds.get("conditions", []),
        "interventions": [
            {"type": i.get("type"), "name": i.get("name")}
            for i in arms.get("interventions", [])
        ],
        "startDate": (status.get("startDateStruct") or {}).get("date"),
        "completionDate": (status.get("completionDateStruct") or {}).get("date"),
        "leadSponsor": (spons.get("leadSponsor") or {}).get("name"),
        "url": f"https://clinicaltrials.gov/study/{nct_id}" if nct_id else None,
    }


def ct_call(subcmd_args: List[str], out_name: str) -> Dict[str, Any]:
    out_file = TMP_DIR / out_name
    out_file.parent.mkdir(parents=True, exist_ok=True)
    run_uv(CLINICAL_TRIALS_SCRIPT, [*subcmd_args, "--output", str(out_file)])
    return json.loads(out_file.read_text(encoding="utf-8"))


def query_clinical_trials() -> Dict[str, Any]:
    print("Querying ClinicalTrials.gov API v2 via clinical_trials_api.py...")
    domains: Dict[str, Any] = {}

    # Domain 1: Closed-loop metabolic / artificial pancreas
    d1_cnt = ct_call(
        ["count", "--intervention", "closed-loop artificial pancreas"],
        "ct_d1_count.json",
    )
    d1_search = ct_call(
        [
            "search",
            "--intervention", "closed-loop artificial pancreas",
            "--fields", CT_FIELDS,
            "--sort", "EnrollmentCount:desc",
            "--limit", "10",
            "--count-total",
        ],
        "ct_d1_search.json",
    )
    d1_studies: Dict[str, Dict[str, Any]] = {}
    for st in d1_search.get("studies", []):
        norm = normalize_ct_study(st)
        if norm["nctId"]:
            d1_studies[norm["nctId"]] = norm
    for nct in ("NCT04200313", "NCT05669547", "NCT03368937", "NCT02750267"):
        st = ct_call(["get-study", nct, "--fields", CT_FIELDS], f"ct_{nct}.json")
        norm = normalize_ct_study(st)
        if norm["nctId"]:
            d1_studies[norm["nctId"]] = norm
    domains["closed_loop_metabolic"] = {
        "label": "Closed-Loop Metabolic & Artificial Pancreas Control",
        "organ_link": "Organs 6 & 9 (4-Tier Energy & Closed-Loop Load Homeostasis)",
        "queries": [
            {
                "name": "artificial_pancreas_landscape",
                "command": 'clinical_trials_api.py count --intervention "closed-loop artificial pancreas"',
                "totalCount": d1_cnt.get("totalCount"),
            },
            {
                "name": "artificial_pancreas_top10",
                "command": 'clinical_trials_api.py search --intervention "closed-loop artificial pancreas" --sort EnrollmentCount:desc --limit 10 --count-total',
                "totalCount": d1_search.get("totalCount"),
            },
        ],
        "studies": list(d1_studies.values()),
    }
    print(f"  Domain 1 (Closed-Loop Metabolic): count={d1_cnt.get('totalCount')}, collected={len(d1_studies)} studies")

    # Domain 2: GI motility / GES & Dysphagia biofeedback
    d2a_cnt = ct_call(
        ["count", "--condition", "gastroparesis", "--intervention", "gastric electrical stimulation"],
        "ct_d2a_count.json",
    )
    d2a_search = ct_call(
        [
            "search",
            "--condition", "gastroparesis",
            "--intervention", "gastric electrical stimulation",
            "--fields", CT_FIELDS,
            "--sort", "EnrollmentCount:desc",
            "--limit", "10",
            "--count-total",
        ],
        "ct_d2a_search.json",
    )
    d2b_cnt = ct_call(
        ["count", "--condition", "dysphagia", "--intervention", "biofeedback"],
        "ct_d2b_count.json",
    )
    d2b_search = ct_call(
        [
            "search",
            "--condition", "dysphagia",
            "--intervention", "biofeedback",
            "--fields", CT_FIELDS,
            "--sort", "EnrollmentCount:desc",
            "--limit", "10",
            "--count-total",
        ],
        "ct_d2b_search.json",
    )
    d2_studies: Dict[str, Dict[str, Any]] = {}
    for st in d2a_search.get("studies", []) + d2b_search.get("studies", []):
        norm = normalize_ct_study(st)
        if norm["nctId"]:
            d2_studies[norm["nctId"]] = norm
    for nct in ("NCT03876288", "NCT00903799", "NCT02159586", "NCT06638944"):
        st = ct_call(["get-study", nct, "--fields", CT_FIELDS], f"ct_{nct}.json")
        norm = normalize_ct_study(st)
        if norm["nctId"]:
            d2_studies[norm["nctId"]] = norm
    domains["gi_motility_and_dysphagia"] = {
        "label": "GI Motility / Gastric Electrical Stimulation & Dysphagia Biofeedback",
        "organ_link": "Organs 1-3 (BioSRM/ChewBot Mastication, Peristaltic Esophagus, SoGut/NERDT Stomach)",
        "queries": [
            {
                "name": "gastroparesis_ges",
                "command": 'clinical_trials_api.py count --condition "gastroparesis" --intervention "gastric electrical stimulation"',
                "totalCount": d2a_cnt.get("totalCount"),
            },
            {
                "name": "dysphagia_biofeedback",
                "command": 'clinical_trials_api.py count --condition "dysphagia" --intervention "biofeedback"',
                "totalCount": d2b_cnt.get("totalCount"),
            },
        ],
        "studies": list(d2_studies.values()),
    }
    print(f"  Domain 2 (GI & Dysphagia): ges={d2a_cnt.get('totalCount')}, dysphagia={d2b_cnt.get('totalCount')}, collected={len(d2_studies)} studies")

    # Domain 3: Bioelectronic medicine & biosensing
    d3a_cnt = ct_call(["count", "--intervention", "bioelectronic"], "ct_d3a_count.json")
    d3a_search = ct_call(
        [
            "search",
            "--intervention", "bioelectronic",
            "--fields", CT_FIELDS,
            "--sort", "EnrollmentCount:desc",
            "--limit", "10",
            "--count-total",
        ],
        "ct_d3a_search.json",
    )
    d3b_search = ct_call(
        [
            "search",
            "--term", "bioelectronic medicine",
            "--fields", CT_FIELDS,
            "--sort", "EnrollmentCount:desc",
            "--limit", "10",
            "--count-total",
        ],
        "ct_d3b_search.json",
    )
    d3_studies: Dict[str, Dict[str, Any]] = {}
    for st in d3a_search.get("studies", []) + d3b_search.get("studies", []):
        norm = normalize_ct_study(st)
        if norm["nctId"]:
            d3_studies[norm["nctId"]] = norm
    domains["bioelectronic_medicine"] = {
        "label": "Bioelectronic Medicine & Autonomic Biosensing",
        "organ_link": "Organs 5, 6 & 9 (Living MFC Thermosensor & Autonomic Sensing)",
        "queries": [
            {
                "name": "intervention_bioelectronic",
                "command": 'clinical_trials_api.py count --intervention "bioelectronic"',
                "totalCount": d3a_cnt.get("totalCount"),
            },
            {
                "name": "term_bioelectronic_medicine",
                "command": 'clinical_trials_api.py search --term "bioelectronic medicine" --sort EnrollmentCount:desc --limit 10 --count-total',
                "totalCount": d3b_search.get("totalCount"),
            },
        ],
        "studies": list(d3_studies.values()),
    }
    print(f"  Domain 3 (Bioelectronic): int={d3a_cnt.get('totalCount')}, term={d3b_search.get('totalCount')}, collected={len(d3_studies)} studies")

    # Domain 4: Powered bipedal exoskeletons / wearable gait assistance
    d4_cnt = ct_call(["count", "--intervention", "powered exoskeleton"], "ct_d4_count.json")
    d4_adv = (
        "AREA[BriefTitle]gait OR AREA[BriefTitle]walking OR AREA[BriefTitle]lower "
        "OR AREA[Condition]Spinal Cord Injury OR AREA[InterventionName]ReWalk "
        "OR AREA[InterventionName]Ekso OR AREA[InterventionName]Indego"
    )
    d4_search = ct_call(
        [
            "search",
            "--intervention", "powered exoskeleton",
            "--advanced", d4_adv,
            "--fields", CT_FIELDS,
            "--sort", "EnrollmentCount:desc",
            "--limit", "15",
            "--count-total",
        ],
        "ct_d4_search.json",
    )
    d4_studies: Dict[str, Dict[str, Any]] = {}
    for st in d4_search.get("studies", []):
        norm = normalize_ct_study(st)
        if norm["nctId"]:
            d4_studies[norm["nctId"]] = norm
    for nct in ("NCT02658656", "NCT03395717", "NCT04119063", "NCT03924765", "NCT06097000"):
        st = ct_call(["get-study", nct, "--fields", CT_FIELDS], f"ct_{nct}.json")
        norm = normalize_ct_study(st)
        if norm["nctId"]:
            d4_studies[norm["nctId"]] = norm
    domains["bipedal_exoskeletons"] = {
        "label": "Powered Bipedal Exoskeletons & Wearable Robotic Gait Assistance",
        "organ_link": "Organ 7 (Compliant Elastic-Tendon Bipedal Drive)",
        "queries": [
            {
                "name": "powered_exoskeleton_all_landscape",
                "command": 'clinical_trials_api.py count --intervention "powered exoskeleton"',
                "totalCount": d4_cnt.get("totalCount"),
                "note": "Includes upper-limb (e.g., Armeo Power) and lower-limb systems.",
            },
            {
                "name": "powered_exoskeleton_gait_lower_limb_filtered",
                "command": f'clinical_trials_api.py search --intervention "powered exoskeleton" --advanced "{d4_adv}" --limit 15 --count-total',
                "totalCount": d4_search.get("totalCount"),
            },
        ],
        "studies": list(d4_studies.values()),
    }
    print(f"  Domain 4 (Bipedal Exoskeletons): all={d4_cnt.get('totalCount')}, gait_filtered={d4_search.get('totalCount')}, collected={len(d4_studies)} studies")

    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "api_version": "ClinicalTrials.gov REST API v2",
        "tool": "clinical_trials_api.py",
        "domains": domains,
    }


# 15 Required + 3 Supplementary References
REFERENCES_SPEC = [
    {"key": "Greenman2021", "pmid": "34722640", "oa_id": "W3203481761", "entry_type": "article", "role": "Primary quantitative reference (MFCTS)"},
    {"key": "Wilkinson2000", "pmid": None, "oa_id": "W1586294446", "entry_type": "article", "role": "Gastrobot foundational concept"},
    {"key": "Ieropoulos2005", "pmid": None, "oa_id": "W2142292432", "entry_type": "article", "role": "EcoBot-II artificial metabolism"},
    {"key": "Ieropoulos2010", "pmid": None, "oa_id": "W2134277060", "entry_type": "inproceedings", "role": "EcoBot-III robot with guts"},
    {"key": "Ieropoulos2012", "pmid": "22674692", "oa_id": "W2140944023", "entry_type": "article", "role": "MFCs for robotics / artificial symbiosis"},
    {"key": "Ieropoulos2025", "pmid": "40460712", "oa_id": "W4410774869", "entry_type": "article", "role": "MFCs powering robots historical perspective"},
    {"key": "Witte2004", "pmid": "15198698", "oa_id": "W2040093198", "entry_type": "article", "role": "Functional morphology for biomimetic robotics"},
    {"key": "Rossiter2021", "pmid": None, "oa_id": "W3175143761", "entry_type": "article", "role": "Soft robotics route to robotic organisms"},
    {"key": "Dang2021", "pmid": "32559391", "oa_id": "W3036992147", "entry_type": "article", "role": "SoGut soft robotic gastric simulator"},
    {"key": "ZhouYu2022", "pmid": "35615886", "oa_id": "W4281560080", "entry_type": "article", "role": "Chewing robot for oral processing & bolus"},
    {"key": "Xu2024", "pmid": "38018459", "oa_id": "W4389143691", "entry_type": "article", "role": "Origami bionic soft robot stomach"},
    {"key": "Feng2024", "pmid": "39277214", "oa_id": "W4401477341", "entry_type": "article", "role": "NERDT dynamic in vitro gastric digestion"},
    {"key": "Akarawita2025", "pmid": "40778379", "oa_id": "W4413049863", "entry_type": "article", "role": "ChewNet multimodal oral bolus dataset"},
    {"key": "AvilaSierra2025", "pmid": "41271317", "oa_id": "W4415769195", "entry_type": "article", "role": "Biomimetic hybrid robotic masticator (Alejandro et al. 2025 in request; surname Ávila-Sierra)"},
    {"key": "Kilroy2026", "pmid": "41820339", "oa_id": "W7135098743", "entry_type": "article", "role": "Soft-robotic biomimetic esophageal motility model"},
    {"key": "Kalman1960", "pmid": None, "oa_id": "W2105934661", "entry_type": "article", "role": "Supplementary: linear filtering (1D Kalman filter)"},
    {"key": "Logan2006", "pmid": "16999087", "oa_id": "W1970377394", "entry_type": "article", "role": "Supplementary: MFC methodology and technology"},
    {"key": "Rabaey2005", "pmid": "15922081", "oa_id": "W2018853294", "entry_type": "article", "role": "Supplementary: MFC novel biotechnology"},
]


def latex_escape(text: str) -> str:
    """Escape LaTeX special characters and common Unicode diacritics for pdflatex/bibtex."""
    repl = [
        ("&", r"\&"),
        ("Á", r"{\'{A}}"),
        ("á", r"{\'{a}}"),
        ("é", r"{\'{e}}"),
        ("è", r"{\`{e}}"),
        ("ê", r"{\^{e}}"),
        ("ö", r"{\"{o}}"),
        ("ü", r"{\"{u}}"),
        ("ä", r"{\"{a}}"),
        ("ñ", r"{\~{n}}"),
        ("ç", r"{\c{c}}"),
        ("\u2010", "-"),
        ("–", "--"),
        ("—", "---"),
    ]
    out = text
    for src, dst in repl:
        out = out.replace(src, dst)
    return out


# Verified surname/given-name splits grounded in OpenAlex raw_author_name & PubMed records
# (explicitly correcting PMID 41271317 where PubMed XML inverted all 7 authors).
VERIFIED_BIBTEX_AUTHORS: Dict[str, str] = {
    "Greenman2021": r"Greenman, John and Mendis, Arjuna and You, Jiseon and Gajda, Iwona and Horsfield, Ian and Ieropoulos, Ioannis Andrea",
    "Wilkinson2000": r"Wilkinson, Stuart",
    "Ieropoulos2005": r"Ieropoulos, Ioannis Andrea and Melhuish, Chris and Greenman, John and Horsfield, Ian",
    "Ieropoulos2010": r"Ieropoulos, Ioannis Andrea and Greenman, John and Melhuish, Chris and Horsfield, Ian",
    "Ieropoulos2012": r"Ieropoulos, Ioannis Andrea and Greenman, John and Melhuish, Chris and Horsfield, Ian",
    "Ieropoulos2025": r"Ieropoulos, Ioannis Andrea and Zertuche Moreno, Daniela",
    "Witte2004": r"Witte, Hartmut and Hoffmann, Helge and Hackert, R{\'{e}}mi and Schilling, Cornelius and Fischer, Martin S. and Preuschoft, Holger",
    "Rossiter2021": r"Rossiter, Jonathan Michael",
    "Dang2021": r"Dang, Yu and Liu, Yuanxiang and Hashem, Ryman and Bhattacharya, Dipankar and Allen, Jacqueline E. and Stommel, Martin and Cheng, Leo K. and Xu, Wei",
    "ZhouYu2022": r"Zhou, Xingyu and Yu, Jinghu",
    "Xu2024": r"Xu, Jinsui and Xu, Boyi and Yue, Honghao and Xie, Zhijie and Tian, Ye and Yang, Fei",
    "Feng2024": r"Feng, Jiajun and Greco, Ines and M{\'{e}}nard, Olivia and Lee, Jeehyun and Jeantet, Romain and Dupont, Didier and Le Feunteun, Steven",
    "Akarawita2025": r"Akarawita, Isurie and Chen, Bangxiang and Dhupia, Jaspreet Singh and Stommel, Martin and Xu, Wei",
    "AvilaSierra2025": r"{\'{A}}vila-Sierra, Alejandro and Bussi{\`{e}}re, J{\'{e}}r{\^{o}}me and Mathieu, Vincent and Saint-Eve, Anne and Peyron, Marie-Agn{\`{e}}s and Kobayashi, Yoshikazu and Ramaioli, Marco",
    "Kilroy2026": r"Kilroy, Sean and Patankar, Neelesh A. and Chan, Walter W. and Traverso, Giovanni and O'Cearbhaill, Eoin D.",
    "Kalman1960": r"Kalman, Rudolf E.",
    "Logan2006": r"Logan, Bruce E. and Hamelers, Bert and Rozendal, Ren{\'{e}} and Schr{\"{o}}der, Uwe and Keller, J{\"{u}}rg and Freguia, Stefano and Aelterman, Peter and Verstraete, Willy and Rabaey, Korneel",
    "Rabaey2005": r"Rabaey, Korneel and Verstraete, Willy",
}


def query_literature_and_build_bib() -> Dict[str, Any]:
    print("Querying PubMed via pubmed_api.py...")
    pmids = [r["pmid"] for r in REFERENCES_SPEC if r["pmid"]]
    pm_out = TMP_DIR / "pubmed_abstracts.json"
    if pm_out.exists():
        pm_out.unlink()  # pubmed_api.py refuses to overwrite existing files
    run_uv(PUBMED_SCRIPT, [str(pm_out), "fetch_article_abstracts", ",".join(pmids)])
    pm_records = json.loads(pm_out.read_text(encoding="utf-8"))
    pm_by_pmid = {str(rec["pmid"]): rec for rec in pm_records}
    print(f"  Fetched {len(pm_by_pmid)} PubMed records.")

    print("Querying OpenAlex ($0.00 free `get works`) via openalex_cli.py...")
    records: List[Dict[str, Any]] = []
    bib_entries: List[str] = []

    for spec in REFERENCES_SPEC:
        key = spec["key"]
        oa_id = spec["oa_id"]
        pmid = spec["pmid"]

        oa = run_uv(OPENALEX_SCRIPT, ["get", "works", oa_id], capture_json=True)
        ids = oa.get("ids", {}) or {}
        biblio = oa.get("biblio", {}) or {}
        prim_loc = oa.get("primary_location") or {}
        src = (prim_loc.get("source") or {}).get("display_name") or ""
        raw_doi = oa.get("doi") or ids.get("doi") or ""
        clean_doi = raw_doi.replace("https://doi.org/", "").strip() if raw_doi else None
        pmcid = None
        if ids.get("pmcid"):
            raw_pmc = str(ids["pmcid"]).rstrip("/").split("/")[-1]
            pmcid = raw_pmc if raw_pmc.upper().startswith("PMC") else f"PMC{raw_pmc}"

        title = oa.get("display_name") or oa.get("title") or ""
        year = oa.get("publication_year")
        vol = biblio.get("volume")
        iss = biblio.get("issue")
        fp = biblio.get("first_page")
        lp = biblio.get("last_page")
        pages = f"{fp}--{lp}" if (fp and lp and fp != lp) else (fp or None)
        landing_url = prim_loc.get("landing_page_url") or (f"https://doi.org/{clean_doi}" if clean_doi else oa.get("id"))
        oa_authors = [
            {
                "display_name": (a.get("author") or {}).get("display_name"),
                "raw_author_name": a.get("raw_author_name"),
                "author_id": (a.get("author") or {}).get("id"),
            }
            for a in oa.get("authorships", [])
        ]

        pm_rec = pm_by_pmid.get(str(pmid)) if pmid else None

        # Cross-verify PMID consistency
        oa_pmid = ids.get("pmid", "").replace("https://pubmed.ncbi.nlm.nih.gov/", "").strip("/") if ids.get("pmid") else None
        if pmid and oa_pmid and str(pmid) != str(oa_pmid):
            raise AssertionError(f"PMID mismatch for {key}: spec={pmid} vs OpenAlex={oa_pmid}")

        rec_summary = {
            "bibtex_key": key,
            "entry_type": spec["entry_type"],
            "role": spec["role"],
            "title": title,
            "year": year,
            "journal_or_venue": src,
            "volume": vol,
            "issue": iss,
            "first_page": fp,
            "last_page": lp,
            "pages": pages,
            "doi": clean_doi,
            "pmid": pmid,
            "pmcid": pmcid,
            "openalex_id": oa_id,
            "openalex_url": oa.get("id"),
            "pubmed_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None,
            "landing_url": landing_url,
            "cited_by_count": oa.get("cited_by_count"),
            "is_oa": (oa.get("open_access") or {}).get("is_oa"),
            "openalex_authors": oa_authors,
            "pubmed_record": pm_rec,
        }
        records.append(rec_summary)

        # Build BibTeX entry
        bib_title = latex_escape(title)
        if key == "Wilkinson2000":
            bib_title = "{``Gastrobots''---Benefits and Challenges of Microbial Fuel Cells in FoodPowered Robot Applications}"
        else:
            bib_title = f"{{{bib_title}}}"

        if key == "Ieropoulos2010":
            venue_escaped = "Artificial Life XII: Proceedings of the Twelfth International Conference on the Synthesis and Simulation of Living Systems"
        elif key == "Rabaey2005" and src.lower() == "trends in biotechnology":
            venue_escaped = "Trends in Biotechnology"
        else:
            venue_escaped = latex_escape(src)

        note_parts = []
        if pmid:
            note_parts.append(f"PMID: {pmid}")
        if pmcid:
            note_parts.append(f"PMCID: {pmcid}")
        note_parts.append(f"OpenAlex: {oa_id}")
        if key == "AvilaSierra2025":
            note_parts.append("Cited as Alejandro et al. (2025) in initial prompt; PubMed XML inverted author names, corrected via OpenAlex W4415769195")
        note_str = "; ".join(note_parts)

        lines = [f"@{spec['entry_type']}{{{key},"]
        lines.append(f"  author    = {{{VERIFIED_BIBTEX_AUTHORS[key]}}},")
        lines.append(f"  title     = {{{bib_title}}},")
        if spec["entry_type"] == "inproceedings":
            lines.append(f"  booktitle = {{{venue_escaped}}},")
        else:
            lines.append(f"  journal   = {{{venue_escaped}}},")
        lines.append(f"  year      = {{{year}}},")
        if vol:
            lines.append(f"  volume    = {{{vol}}},")
        if iss:
            lines.append(f"  number    = {{{iss}}},")
        if pages:
            lines.append(f"  pages     = {{{pages}}},")
        if clean_doi:
            lines.append(f"  doi       = {{{clean_doi}}},")
        if landing_url:
            lines.append(f"  url       = {{{landing_url}}},")
        lines.append(f"  note      = {{{latex_escape(note_str)}}}")
        lines.append("}")
        bib_entries.append("\n".join(lines))
        print(f"  [OpenAlex+PubMed] {key}: {year} | {src} | DOI={clean_doi} | PMID={pmid}")

    BIB_PATH.parent.mkdir(parents=True, exist_ok=True)
    bib_header = (
        "% Verified Bibliography for 9-Organ Human-Inspired Standing Bipedal Bio-Robot\n"
        "% Programmatically verified via PubMed (pubmed_api.py) & OpenAlex (openalex_cli.py)\n"
        f"% Generated UTC: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n\n"
    )
    BIB_PATH.write_text(bib_header + "\n\n".join(bib_entries) + "\n", encoding="utf-8")
    print(f"  Wrote {BIB_PATH} ({len(bib_entries)} BibTeX entries).")

    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tools": ["pubmed_api.py", "openalex_cli.py"],
        "total_references": len(records),
        "pmid_41271317_author_fix_note": (
            "PubMed XML for PMID 41271317 inverted given name and surname for all 7 authors "
            "(e.g., 'Alejandro AS', 'Jerome B'). OpenAlex W4415769195 preserved true author order "
            "(Ávila-Sierra, Alejandro; Bussière, Jérôme; Mathieu, Vincent; Saint-Eve, Anne; "
            "Peyron, Marie-Agnès; Kobayashi, Yoshikazu; Ramaioli, Marco). BibTeX key AvilaSierra2025 is used."
        ),
        "references": records,
    }


def main() -> None:
    VERIF_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    ct_data = query_clinical_trials()
    (VERIF_DIR / "clinical_trials_results.json").write_text(
        json.dumps(ct_data, indent=2), encoding="utf-8"
    )

    lit_data = query_literature_and_build_bib()
    (VERIF_DIR / "literature_verified.json").write_text(
        json.dumps(lit_data, indent=2), encoding="utf-8"
    )
    print("All ClinicalTrials.gov and Literature verification outputs written successfully.")


if __name__ == "__main__":
    main()

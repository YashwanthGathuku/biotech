#!/usr/bin/env python3
"""Live RCSB PDB & AlphaFold DB Structure Verification and Uncompressed mmCIF Prep.

Routes ALL queries and downloads strictly through the official skill scripts:
  - pdb_database/scripts/fetch_schema.py
  - pdb_database/scripts/search_pdb.py
  - pdb_database/scripts/fetch_pdb_metadata.py
  - pdb_database/scripts/download_coordinate_files.py
  - alphafold_database_fetch_and_analyze/scripts/fetch_structure.py
  - alphafold_database_fetch_and_analyze/scripts/analyze_plddt.py
  - alphafold_database_fetch_and_analyze/scripts/analyze_pae.py

Fetches uncompressed `.cif` files into `verification/structures/` for:
  1. Organ 1: Human salivary alpha-amylase (`AMY1A`, AFDB `P0DUB6` + top RCSB PDB)
  2. Organ 3: Human gastric enzymes (`PGA5` `P0DJD9` & `LIPF` `P07098` AFDB + top RCSB PDB)
  3. Organ 6: *Shewanella oneidensis* outer-membrane decaheme cytochrome `MtrC` (RCSB PDB)

Outputs:
  verification/structures/<entry>/... (uncompressed .cif, metadata & PAE JSONs)
  verification/structures_summary.json
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PDB_SCRIPTS = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\structural-biology\skills\pdb_database\scripts"
)
AFDB_SCRIPTS = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\structural-biology\skills\alphafold_database_fetch_and_analyze\scripts"
)

VERIF_DIR = Path(__file__).resolve().parent
REPO_ROOT = VERIF_DIR.parent
STRUCT_DIR = VERIF_DIR / "structures"
TMP_DIR = Path(
    r"C:\Users\Gathu\.gemini\antigravity\scratch\teamwork_tmp\biotech_r3\structures"
)

PDB_LICENSE = REPO_ROOT / ".licenses" / "pdb_database_LICENSE.txt"
AFDB_LICENSE = REPO_ROOT / ".licenses" / "alphafold_database_fetch_and_analyze_LICENSE.txt"


def find_uv_executable() -> Optional[str]:
    uv_bin = shutil.which("uv")
    if uv_bin:
        return uv_bin
    for cand in (
        Path.home() / ".local" / "bin" / "uv.exe",
        Path.home() / ".cargo" / "bin" / "uv.exe",
    ):
        if cand.is_file():
            return str(cand)
    return None


def run_skill_script(script_path: Path, args: List[str]) -> str:
    uv_bin = find_uv_executable()
    if uv_bin:
        cmd = [uv_bin, "run", str(script_path), *args]
    else:
        cmd = [sys.executable, str(script_path), *args]

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env.setdefault(
        "POLITE_HTTP_USER_AGENT",
        "EcoBot9-BioRobot-Verification/1.0 (contact@biomimetic-symbiosis.org)",
    )
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"{script_path.name} failed ({proc.returncode}) with args {args}:\n"
            f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        )
    return proc.stdout


def load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def discover_uniprot_search_attribute() -> str:
    """Verify the exact RCSB Search API v2 attribute for UniProt/reference sequence accessions."""
    schema_file = TMP_DIR / "schema_search_structure.txt"
    if not schema_file.is_file():
        run_skill_script(
            PDB_SCRIPTS / "fetch_schema.py",
            ["--api", "search_structure", "--output", str(schema_file)],
        )
    lines = schema_file.read_text(encoding="utf-8", errors="replace").splitlines()
    preferred = (
        "rcsb_polymer_entity_container_identifiers."
        "reference_sequence_identifiers.database_accession"
    )
    for line in lines:
        attr = line.split(" (", 1)[0].strip()
        if attr == preferred:
            return attr
    for line in lines:
        attr = line.split(" (", 1)[0].strip()
        if "reference_sequence_identifiers.database_accession" in attr:
            return attr
    return preferred


def search_pdb_entries(query_obj: Dict[str, Any], out_file: Path, rows: int = 20) -> List[str]:
    out_file.parent.mkdir(parents=True, exist_ok=True)
    run_skill_script(
        PDB_SCRIPTS / "search_pdb.py",
        [
            "--query",
            json.dumps(query_obj, separators=(",", ":")),
            "--return_type",
            "entry",
            "--page_start",
            "0",
            "--rows",
            str(rows),
            "--output",
            str(out_file),
        ],
    )
    raw = out_file.read_text(encoding="utf-8", errors="replace").strip()
    if not raw:
        return []
    data = json.loads(raw)
    return [hit["identifier"] for hit in data.get("result_set", []) if hit.get("identifier")]


def fetch_entries_metadata(entry_ids: List[str], out_file: Path) -> List[Dict[str, Any]]:
    if not entry_ids:
        return []
    ids_literal = ", ".join(f'"{eid}"' for eid in entry_ids[:30])
    gql = (
        "{ entries(entry_ids: ["
        + ids_literal
        + "]) { rcsb_id struct { title } exptl { method } "
        "rcsb_entry_info { resolution_combined polymer_entity_count nonpolymer_entity_count } "
        "polymer_entities { rcsb_id entity_poly { pdbx_strand_id } "
        "rcsb_entity_source_organism { ncbi_scientific_name ncbi_taxonomy_id } "
        "rcsb_polymer_entity { pdbx_description } "
        "rcsb_polymer_entity_container_identifiers { "
        "reference_sequence_identifiers { database_accession database_name } } } "
        "nonpolymer_entities { rcsb_id nonpolymer_comp { chem_comp { id name } } } } }"
    )
    out_file.parent.mkdir(parents=True, exist_ok=True)
    run_skill_script(
        PDB_SCRIPTS / "fetch_pdb_metadata.py",
        ["--query", gql, "--output", str(out_file)],
    )
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    if "errors" in payload and not payload.get("data"):
        raise RuntimeError(f"RCSB GraphQL error for {entry_ids}: {payload['errors']}")
    return [e for e in ((payload.get("data") or {}).get("entries") or []) if isinstance(e, dict)]


def summarize_pdb_entry_metadata(entry: Dict[str, Any]) -> Dict[str, Any]:
    res_list = (entry.get("rcsb_entry_info") or {}).get("resolution_combined") or []
    resolution = min(res_list) if res_list else None
    methods = [m.get("method") for m in (entry.get("exptl") or []) if m.get("method")]

    chains: List[str] = []
    organisms: List[str] = []
    uniprot_accs: List[str] = []
    polymer_descriptions: List[str] = []

    for pe in entry.get("polymer_entities") or []:
        strand_str = (pe.get("entity_poly") or {}).get("pdbx_strand_id") or ""
        for ch in strand_str.split(","):
            ch = ch.strip()
            if ch and ch not in chains:
                chains.append(ch)
        for org in pe.get("rcsb_entity_source_organism") or []:
            sci = org.get("ncbi_scientific_name")
            if sci and sci not in organisms:
                organisms.append(sci)
        desc = (pe.get("rcsb_polymer_entity") or {}).get("pdbx_description")
        if desc and desc not in polymer_descriptions:
            polymer_descriptions.append(desc)
        refs = (
            (pe.get("rcsb_polymer_entity_container_identifiers") or {}).get(
                "reference_sequence_identifiers"
            )
            or []
        )
        for ref in refs:
            if (ref.get("database_name") or "").upper() == "UNIPROT":
                acc = ref.get("database_accession")
                if acc and acc not in uniprot_accs:
                    uniprot_accs.append(acc)

    ligands: List[Dict[str, str]] = []
    seen_ligs = set()
    for npe in entry.get("nonpolymer_entities") or []:
        cc = (npe.get("nonpolymer_comp") or {}).get("chem_comp") or {}
        cid = cc.get("id")
        cname = cc.get("name") or ""
        if cid and cid not in seen_ligs:
            seen_ligs.add(cid)
            ligands.append({"comp_id": cid, "name": cname})

    return {
        "pdb_id": entry.get("rcsb_id"),
        "title": (entry.get("struct") or {}).get("title"),
        "methods": methods,
        "resolution_angstrom": resolution,
        "chains": chains,
        "organisms": organisms,
        "uniprot_accessions": uniprot_accs,
        "polymer_descriptions": polymer_descriptions,
        "nonpolymer_ligands": ligands,
        "rcsb_url": f"https://www.rcsb.org/structure/{entry.get('rcsb_id')}",
    }


def download_and_gunzip_pdb_mmcif(pdb_id: str, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    gz_tmp_dir = TMP_DIR / "downloads" / pdb_id.upper()
    gz_tmp_dir.mkdir(parents=True, exist_ok=True)

    run_skill_script(
        PDB_SCRIPTS / "download_coordinate_files.py",
        ["--ids", pdb_id.upper(), "--format", "mmcif", "--output_dir", str(gz_tmp_dir)],
    )
    sanitized = f"pdb_0000{pdb_id.lower().strip()}"
    gz_path = gz_tmp_dir / f"{sanitized}.cif.gz"
    if not gz_path.is_file():
        raise FileNotFoundError(f"Expected downloaded mmCIF archive missing: {gz_path}")

    out_cif = dest_dir / f"{sanitized}.cif"
    with gzip.open(gz_path, "rb") as f_in, open(out_cif, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    if out_cif.stat().st_size == 0:
        raise RuntimeError(f"Decompressed mmCIF file is empty: {out_cif}")
    return out_cif


def inspect_cif_basics(cif_path: Path) -> Dict[str, Any]:
    """Quick non-invasive verification of uncompressed mmCIF header and atom count."""
    atom_lines = 0
    hetatm_lines = 0
    first_data_block = None
    with open(cif_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if first_data_block is None and line.startswith("data_"):
                first_data_block = line.strip()
            elif line.startswith("ATOM "):
                atom_lines += 1
            elif line.startswith("HETATM "):
                hetatm_lines += 1
    return {
        "data_block": first_data_block,
        "atom_records": atom_lines,
        "hetatm_records": hetatm_lines,
        "file_size_bytes": cif_path.stat().st_size,
    }


def select_best_pdb_candidate(
    summaries: List[Dict[str, Any]],
    prefer_ligands: bool = True,
    exclude_comp_ids: Tuple[str, ...] = ("HOH", "GOL", "EDO", "SO4", "CL", "NA", "CA"),
    required_comp_ids: Optional[Tuple[str, ...]] = None,
) -> Dict[str, Any]:
    if not summaries:
        raise RuntimeError("No candidate PDB entries found.")

    def score(s: Dict[str, Any]) -> Tuple[int, int, float]:
        lig_ids = {lig["comp_id"] for lig in s.get("nonpolymer_ligands", [])}
        has_req = (
            1 if (required_comp_ids and lig_ids.intersection(required_comp_ids)) else 0
        )
        nontrivial_ligs = [cid for cid in lig_ids if cid not in exclude_comp_ids]
        has_lig = 1 if (prefer_ligands and nontrivial_ligs) else 0
        res = s.get("resolution_angstrom")
        res_val = float(res) if res is not None else 99.0
        # Sort descending on has_req and has_lig, ascending on resolution
        return (-has_req, -has_lig, res_val)

    ranked = sorted(summaries, key=score)
    return ranked[0]


def fetch_and_analyze_afdb(uniprot_id: str, organ: str, label: str) -> Dict[str, Any]:
    out_dir = STRUCT_DIR / f"afdb_{uniprot_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[AFDB] Fetching {uniprot_id} ({label})...")
    fetch_stdout = run_skill_script(
        AFDB_SCRIPTS / "fetch_structure.py",
        [uniprot_id, "-o", str(out_dir)],
    )

    meta_files = sorted(out_dir.glob("AF-*-metadata.json"))
    cif_files = sorted(out_dir.glob("AF-*.cif"))
    pae_files = sorted(out_dir.glob("AF-*predicted_aligned_error*.json"))
    if not meta_files or not cif_files:
        raise FileNotFoundError(
            f"AFDB fetch missing metadata or cif in {out_dir}\n{fetch_stdout}"
        )

    plddt_mod = load_module("analyze_plddt", AFDB_SCRIPTS / "analyze_plddt.py")
    pae_mod = load_module("analyze_pae", AFDB_SCRIPTS / "analyze_pae.py")

    plddt_metrics = plddt_mod.analyze_plddt(str(meta_files[0]))
    pae_metrics = pae_mod.analyze_pae(str(pae_files[0])) if pae_files else None

    cif_path = cif_files[0]
    cif_stats = inspect_cif_basics(cif_path)
    meta_raw = json.loads(meta_files[0].read_text(encoding="utf-8"))

    return {
        "source": "AlphaFold_DB",
        "label": label,
        "organ_mapping": organ,
        "uniprot_id": uniprot_id,
        "afdb_entry_id": meta_raw.get("entryId"),
        "model_version": meta_raw.get("latestVersion"),
        "sequence_length": meta_raw.get("sequenceEnd"),
        "cif_path": str(cif_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "metadata_path": str(meta_files[0].relative_to(REPO_ROOT)).replace("\\", "/"),
        "pae_path": (
            str(pae_files[0].relative_to(REPO_ROOT)).replace("\\", "/")
            if pae_files
            else None
        ),
        "cif_stats": cif_stats,
        "plddt_analysis": plddt_metrics,
        "pae_analysis": pae_metrics,
        "afdb_url": f"https://alphafold.ebi.ac.uk/entry/{uniprot_id}",
    }


def query_and_fetch_pdb_for_uniprot(
    accessions: List[str],
    organism: str,
    organ: str,
    label: str,
    uniprot_attr: str,
    fallback_title_words: Optional[str] = None,
) -> Dict[str, Any]:
    print(f"[PDB] Searching RCSB for {label} ({accessions}, {organism})...")
    acc_nodes = [
        {
            "type": "terminal",
            "service": "text",
            "parameters": {
                "operator": "exact_match",
                "value": acc,
                "attribute": uniprot_attr,
            },
        }
        for acc in accessions
    ]
    query = {
        "type": "group",
        "logical_operator": "and",
        "nodes": [
            {
                "type": "group",
                "logical_operator": "or",
                "nodes": acc_nodes,
            },
            {
                "type": "terminal",
                "service": "text",
                "parameters": {
                    "operator": "exact_match",
                    "value": organism,
                    "attribute": "rcsb_entity_source_organism.taxonomy_lineage.name",
                },
            },
        ],
    }
    safe_tag = re.sub(r"[^A-Za-z0-9_]+", "_", label).lower()
    entry_ids = search_pdb_entries(query, TMP_DIR / f"search_{safe_tag}.json", rows=50)
    if not entry_ids and fallback_title_words:
        print(f"[PDB] UniProt query empty; retrying title fallback '{fallback_title_words}'...")
        fallback_q = {
            "type": "group",
            "logical_operator": "and",
            "nodes": [
                {
                    "type": "terminal",
                    "service": "text",
                    "parameters": {
                        "operator": "exact_match",
                        "value": organism,
                        "attribute": "rcsb_entity_source_organism.taxonomy_lineage.name",
                    },
                },
                {
                    "type": "terminal",
                    "service": "text",
                    "parameters": {
                        "operator": "contains_words",
                        "value": fallback_title_words,
                        "attribute": "struct.title",
                    },
                },
            ],
        }
        entry_ids = search_pdb_entries(
            fallback_q, TMP_DIR / f"search_{safe_tag}_title.json", rows=50
        )
    entries = fetch_entries_metadata(entry_ids, TMP_DIR / f"meta_{safe_tag}.json")
    summaries = [summarize_pdb_entry_metadata(e) for e in entries]
    best = select_best_pdb_candidate(summaries, prefer_ligands=True)

    pdb_id = best["pdb_id"]
    cif_path = download_and_gunzip_pdb_mmcif(pdb_id, STRUCT_DIR / f"pdb_{pdb_id}")
    cif_stats = inspect_cif_basics(cif_path)
    print(
        f"  -> Selected PDB {pdb_id} (res={best['resolution_angstrom']} A, "
        f"chains={best['chains']}, ligands={[l['comp_id'] for l in best['nonpolymer_ligands']]})"
    )

    return {
        "source": "RCSB_PDB",
        "label": label,
        "organ_mapping": organ,
        "candidate_count": len(entry_ids),
        "candidate_ids_sample": entry_ids[:10],
        "selected": best,
        "cif_path": str(cif_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "cif_stats": cif_stats,
    }


def query_and_fetch_pdb_mtrc() -> Dict[str, Any]:
    print("[PDB] Searching RCSB for Shewanella oneidensis MtrC...")
    query_title = {
        "type": "group",
        "logical_operator": "and",
        "nodes": [
            {
                "type": "terminal",
                "service": "text",
                "parameters": {
                    "operator": "exact_match",
                    "value": "Shewanella oneidensis",
                    "attribute": "rcsb_entity_source_organism.taxonomy_lineage.name",
                },
            },
            {
                "type": "terminal",
                "service": "text",
                "parameters": {
                    "operator": "contains_words",
                    "value": "MtrC",
                    "attribute": "struct.title",
                },
            },
        ],
    }
    entry_ids = search_pdb_entries(query_title, TMP_DIR / "search_mtrc_title.json", rows=20)
    if not entry_ids:
        query_ft = {
            "type": "group",
            "logical_operator": "and",
            "nodes": [
                {
                    "type": "terminal",
                    "service": "text",
                    "parameters": {
                        "operator": "exact_match",
                        "value": "Shewanella oneidensis",
                        "attribute": "rcsb_entity_source_organism.taxonomy_lineage.name",
                    },
                },
                {
                    "type": "terminal",
                    "service": "full_text",
                    "parameters": {"value": "MtrC"},
                },
            ],
        }
        entry_ids = search_pdb_entries(query_ft, TMP_DIR / "search_mtrc_ft.json", rows=20)

    entries = fetch_entries_metadata(entry_ids, TMP_DIR / "meta_mtrc.json")
    summaries = [summarize_pdb_entry_metadata(e) for e in entries]
    # Prefer entries containing heme c (HEC), heme b (HEM), or FMN
    best = select_best_pdb_candidate(
        summaries,
        prefer_ligands=True,
        required_comp_ids=("HEC", "HEM", "FMN"),
    )

    pdb_id = best["pdb_id"]
    cif_path = download_and_gunzip_pdb_mmcif(pdb_id, STRUCT_DIR / f"pdb_{pdb_id}")
    cif_stats = inspect_cif_basics(cif_path)
    print(
        f"  -> Selected MtrC PDB {pdb_id} (res={best['resolution_angstrom']} A, "
        f"chains={best['chains']}, ligands={[l['comp_id'] for l in best['nonpolymer_ligands']]})"
    )

    return {
        "source": "RCSB_PDB",
        "label": "Exoelectrogenic decaheme cytochrome MtrC (Shewanella oneidensis)",
        "organ_mapping": "Organ 6 (MFC Extracellular Electron Transfer)",
        "candidate_count": len(entry_ids),
        "candidate_ids_sample": entry_ids[:10],
        "selected": best,
        "cif_path": str(cif_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "cif_stats": cif_stats,
    }


def main() -> None:
    for lic in (PDB_LICENSE, AFDB_LICENSE):
        if not lic.is_file():
            raise FileNotFoundError(f"Missing license notice file: {lic}")

    STRUCT_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    uniprot_attr = discover_uniprot_search_attribute()
    print(f"[PDB] Verified UniProt search attribute: {uniprot_attr}")

    afdb_records = {
        "AMY1A_P0DUB6": fetch_and_analyze_afdb(
            "P0DUB6",
            "Organ 1 (Mouth / Salivary Gland)",
            "Human Salivary Alpha-Amylase 1A (AMY1A)",
        ),
        "PGA5_P0DJD9": fetch_and_analyze_afdb(
            "P0DJD9",
            "Organ 3 (Stomach)",
            "Human Pepsin A-5 (PGA5 / CHEMBL3295)",
        ),
        "LIPF_P07098": fetch_and_analyze_afdb(
            "P07098",
            "Organ 3 (Stomach)",
            "Human Gastric Triacylglycerol Lipase (LIPF / CHEMBL1796)",
        ),
    }

    pdb_records = {
        "AMY1A_crystal": query_and_fetch_pdb_for_uniprot(
            ["P0DUB6", "P04745"],
            "Homo sapiens",
            "Organ 1 (Mouth / Salivary Gland)",
            "Human Salivary Alpha-Amylase (AMY1A)",
            uniprot_attr,
        ),
        "gastric_LIPF_crystal": query_and_fetch_pdb_for_uniprot(
            ["P07098"],
            "Homo sapiens",
            "Organ 3 (Stomach)",
            "Human Gastric Lipase (LIPF)",
            uniprot_attr,
        ),
        "gastric_PGA_crystal": query_and_fetch_pdb_for_uniprot(
            ["P0DJD9", "P0DJD8", "P0DJD7", "P00790"],
            "Homo sapiens",
            "Organ 3 (Stomach)",
            "Human Gastric Pepsin A (PGA5 / PGA3)",
            uniprot_attr,
            fallback_title_words="pepsin",
        ),
        "exoelectrogen_MtrC": query_and_fetch_pdb_mtrc(),
    }

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tools": {
            "pdb_database": str(PDB_SCRIPTS),
            "alphafold_database_fetch_and_analyze": str(AFDB_SCRIPTS),
        },
        "license_notices": [
            "RCSB PDB (https://www.rcsb.org/pages/usage-policy)",
            "AlphaFold DB (https://alphafold.ebi.ac.uk/)",
        ],
        "uniprot_search_attribute": uniprot_attr,
        "alphafold_structures": afdb_records,
        "pdb_structures": pdb_records,
    }

    out_path = VERIF_DIR / "structures_summary.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved structural verification summary to {out_path}.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Live Human Protein Atlas (HPA) Verification for 9-Organ Bio-Robot Benchmark Genes.

Routes ALL HPA API queries strictly through the official skill wrapper script:
  `human_protein_atlas_database/scripts/hpa_cli.py`

Queries 9 physiological benchmark genes mapped to the 9-organ digestive,
metabolic, and water-recovery pipeline:
  - AMY1A   (Organ 1: Mouth / Salivary alpha-amylase; ChEMBL: CHEMBL2478)
  - PGA3    (Organ 3: Stomach / Pepsinogen A3; ChEMBL family: CHEMBL3295)
  - PGA5    (Organ 3: Stomach / Pepsinogen A5; ChEMBL: CHEMBL3295)
  - LIPF    (Organ 3: Stomach / Gastric lipase; ChEMBL: CHEMBL1796)
  - PNLIP   (Organ 4: Small Intestine / Pancreatic lipase; ChEMBL: CHEMBL1812)
  - SLC5A1  (Organ 4: Small Intestine / SGLT1 glucose uptake)
  - SLC16A1 (Organ 4/7: Small Intestine & Colon / MCT1 VFA transporter)
  - AQP2    (Organ 8: Renal/Colonic water recovery / Aquaporin-2)
  - AQP3    (Organ 8: Renal/Colonic water recovery / Aquaporin-3)

Outputs:
  verification/hpa_results.json
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

HPA_CLI = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\structural-biology\skills\human_protein_atlas_database\scripts\hpa_cli.py"
)
VERIF_DIR = Path(__file__).resolve().parent
REPO_ROOT = VERIF_DIR.parent
TMP_DIR = Path(
    r"C:\Users\Gathu\.gemini\antigravity\scratch\teamwork_tmp\biotech_r3\hpa"
)
LICENSE_FILE = REPO_ROOT / ".licenses" / "human_protein_atlas_database_LICENSE.txt"

BENCHMARK_GENES: List[Dict[str, Any]] = [
    {
        "symbol": "AMY1A",
        "organ": "Organ 1 (Mouth / Salivary Gland)",
        "physiological_role": "Salivary alpha-amylase starch hydrolysis",
        "chembl_target_id": "CHEMBL2478",
    },
    {
        "symbol": "PGA3",
        "organ": "Organ 3 (Stomach)",
        "physiological_role": "Gastric pepsinogen A3 acid-protease zymogen",
        "chembl_target_id": "CHEMBL3295",
    },
    {
        "symbol": "PGA5",
        "organ": "Organ 3 (Stomach)",
        "physiological_role": "Gastric pepsinogen A5 acid-protease zymogen",
        "chembl_target_id": "CHEMBL3295",
    },
    {
        "symbol": "LIPF",
        "organ": "Organ 3 (Stomach)",
        "physiological_role": "Gastric triacylglycerol lipase",
        "chembl_target_id": "CHEMBL1796",
    },
    {
        "symbol": "PNLIP",
        "organ": "Organ 4 (Small Intestine / Pancreas)",
        "physiological_role": "Pancreatic triacylglycerol lipase",
        "chembl_target_id": "CHEMBL1812",
    },
    {
        "symbol": "SLC5A1",
        "organ": "Organ 4 (Small Intestine)",
        "physiological_role": "SGLT1 Na+/glucose cotransporter",
        "chembl_target_id": None,
    },
    {
        "symbol": "SLC16A1",
        "organ": "Organ 4/7 (Small Intestine / Colon)",
        "physiological_role": "MCT1 volatile fatty acid (VFA) / lactate transporter",
        "chembl_target_id": None,
    },
    {
        "symbol": "AQP2",
        "organ": "Organ 8 (Kidney / Water Recovery)",
        "physiological_role": "Vasopressin-regulated aquaporin-2 water channel",
        "chembl_target_id": None,
    },
    {
        "symbol": "AQP3",
        "organ": "Organ 8 (Kidney / Colon Water Recovery)",
        "physiological_role": "Aquaglyceroporin-3 basolateral water/glycerol channel",
        "chembl_target_id": None,
    },
]

TARGET_TISSUE_GROUPS: Dict[str, List[str]] = {
    "salivary_gland": ["salivary gland"],
    "stomach": ["stomach", "stomach 1", "stomach 2"],
    "small_intestine": ["small intestine", "duodenum"],
    "colon": ["colon", "rectum", "appendix"],
    "kidney": ["kidney"],
    "pancreas": ["pancreas"],
}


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


def run_hpa_cli(subcommand_args: List[str], out_file: Path) -> Any:
    out_file.parent.mkdir(parents=True, exist_ok=True)
    uv_bin = find_uv_executable()
    if uv_bin:
        cmd = [uv_bin, "run", str(HPA_CLI), *subcommand_args, "--output", str(out_file)]
    else:
        cmd = [sys.executable, str(HPA_CLI), *subcommand_args, "--output", str(out_file)]

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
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
            f"hpa_cli.py failed ({proc.returncode}) for {subcommand_args}:\n"
            f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        )
    if not out_file.is_file():
        raise FileNotFoundError(f"Expected HPA CLI output missing: {out_file}")
    with open(out_file, "r", encoding="utf-8") as f:
        return json.load(f)


def summarize_target_tissues(tissue_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_group: Dict[str, List[Dict[str, Any]]] = {k: [] for k in TARGET_TISSUE_GROUPS}
    for rec in tissue_records:
        tname = (rec.get("tissue") or "").strip().lower()
        for group, keywords in TARGET_TISSUE_GROUPS.items():
            if tname in keywords or any(kw in tname for kw in keywords):
                by_group[group].append(
                    {
                        "tissue": rec.get("tissue"),
                        "organ": rec.get("organ"),
                        "level": rec.get("level"),
                    }
                )
    elevated = [
        rec
        for rec in tissue_records
        if (rec.get("level") or "").strip().lower() in {"high", "medium"}
    ]
    return {
        "benchmark_tissues": by_group,
        "elevated_ihc_tissues": elevated,
        "total_ihc_tissues_queried": len(tissue_records),
    }


def main() -> None:
    if not HPA_CLI.is_file():
        raise FileNotFoundError(f"Missing HPA CLI script: {HPA_CLI}")
    if not LICENSE_FILE.is_file():
        raise FileNotFoundError(
            f"Missing HPA license notice file: {LICENSE_FILE}. "
            "Check https://www.proteinatlas.org/about/licence."
        )

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    results: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tool": str(HPA_CLI),
        "license_notice": "Human Protein Atlas (https://www.proteinatlas.org/about/licence)",
        "genes_count": len(BENCHMARK_GENES),
        "genes": {},
    }

    for spec in BENCHMARK_GENES:
        sym = spec["symbol"]
        print(f"[HPA] Querying {sym} ({spec['organ']})...")

        id_data = run_hpa_cli(
            ["resolve-ensembl-id", sym],
            TMP_DIR / f"{sym}_resolve.json",
        )
        ensembl_id = id_data.get("ensembl_id")
        if not ensembl_id:
            raise RuntimeError(f"Failed to resolve Ensembl ID for {sym}: {id_data}")

        tissue_data = run_hpa_cli(
            ["get-tissue-expression", ensembl_id],
            TMP_DIR / f"{sym}_tissue.json",
        )
        subcell_data = run_hpa_cli(
            ["get-subcellular-location", ensembl_id],
            TMP_DIR / f"{sym}_subcell.json",
        )
        atlas_entry = run_hpa_cli(
            ["get-atlas-entry", ensembl_id, "--format", "json"],
            TMP_DIR / f"{sym}_entry.json",
        )

        tissue_summary = summarize_target_tissues(
            tissue_data if isinstance(tissue_data, list) else []
        )
        uniprot_ids = atlas_entry.get("Uniprot")
        rna_protein_agreement = atlas_entry.get("RNA_protein_agreement")

        results["genes"][sym] = {
            "organ_mapping": spec["organ"],
            "physiological_role": spec["physiological_role"],
            "chembl_target_id": spec["chembl_target_id"],
            "resolved": id_data,
            "ensembl_id": ensembl_id,
            "uniprot": uniprot_ids,
            "protein_class": atlas_entry.get("Protein class"),
            "rna_tissue_specificity": atlas_entry.get("RNA tissue specificity"),
            "rna_tissue_distribution": atlas_entry.get("RNA tissue distribution"),
            "rna_tissue_specific_ntpm": atlas_entry.get("RNA tissue specific nTPM"),
            "rna_protein_agreement": rna_protein_agreement,
            "subcellular_location": subcell_data,
            "tissue_expression_summary": tissue_summary,
            "all_tissue_expression": tissue_data,
            "hpa_url": f"https://www.proteinatlas.org/{ensembl_id}-{sym}",
        }

        rel = (rna_protein_agreement or {}).get("reliability", "N/A")
        print(
            f"  -> {sym}: {ensembl_id} | UniProt={uniprot_ids} | "
            f"IHC tissues={tissue_summary['total_ihc_tissues_queried']} | "
            f"Reliability={rel}"
        )

    out_path = VERIF_DIR / "hpa_results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved HPA verification output to {out_path} ({len(results['genes'])} genes).")


if __name__ == "__main__":
    main()

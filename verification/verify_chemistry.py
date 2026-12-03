#!/usr/bin/env python3
"""Live Chemical, Biochemical & RDKit Verification for Milestone M3.

Routes ALL PubChem and ChEMBL queries strictly through the official skill
wrapper scripts (`pubchem_api.py`, `chembl_api.py`), computes RDKit descriptors
via `cheminformatics_core/scripts/descriptors.py` and physiological pH 7.4
microstates via `standardize_physiological_ionization.py`, and renders a
2D structure grid via `rdkit_general/scripts/draw_molecules.py`.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# Skill paths
PUBCHEM_SCRIPT = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\chemistry\skills\pubchem_database\scripts\pubchem_api.py"
)
CHEMBL_SCRIPT = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\chemistry\skills\chembl_database\scripts\chembl_api.py"
)
RDKIT_GENERAL_SCRIPTS = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\chemistry\skills\rdkit_general\scripts"
)
CHEM_CORE_SCRIPTS = Path(
    r"C:\Users\Gathu\.gemini\config\plugins\chemistry\skills\cheminformatics_core\scripts"
)
DRAW_SCRIPT = RDKIT_GENERAL_SCRIPTS / "draw_molecules.py"

TMP_DIR = Path(
    r"C:\Users\Gathu\.gemini\antigravity\scratch\teamwork\856355be-f6ac-4f5a-8fe8-948be38bc7b1\tmp_m3\chemistry"
)
VERIF_DIR = Path("verification")


COMPOUNDS = [
    # Group A: Substrates & Fermentative VFAs / End-Products
    {"key": "d_glucose", "name": "D-Glucose", "query": "D-glucose", "group": "A_Substrate_VFA", "known_chembl": "CHEMBL448805"},
    {"key": "acetic_acid", "name": "Acetic acid", "query": "acetic acid", "group": "A_Substrate_VFA", "known_chembl": "CHEMBL116438"},
    {"key": "acetate", "name": "Acetate", "query": "acetate", "group": "A_Substrate_VFA", "known_chembl": "CHEMBL1354"},
    {"key": "propionic_acid", "name": "Propionic acid", "query": "propionic acid", "group": "A_Substrate_VFA", "known_chembl": "CHEMBL14021"},
    {"key": "butyric_acid", "name": "Butyric acid", "query": "butyric acid", "group": "A_Substrate_VFA", "known_chembl": "CHEMBL14227"},
    {"key": "l_lactic_acid", "name": "L-Lactic acid", "query": "L-lactic acid", "group": "A_Substrate_VFA", "known_chembl": None},
    {"key": "urea", "name": "Urea", "query": "urea", "group": "A_Substrate_VFA", "known_chembl": None},
    {"key": "ammonia", "name": "Ammonia", "query": "ammonia", "group": "A_Substrate_VFA", "known_chembl": None},
    {"key": "methane", "name": "Methane", "query": "methane", "group": "A_Substrate_VFA", "known_chembl": None},
    # Group B: Bioenergetic & Redox Cofactors
    {"key": "nadh", "name": "NADH", "query": "NADH", "group": "B_Cofactor", "known_chembl": None},
    {"key": "nad_plus", "name": "NAD+", "query": "nicotinamide adenine dinucleotide", "group": "B_Cofactor", "known_chembl": None},
    {"key": "atp", "name": "ATP", "query": "adenosine triphosphate", "group": "B_Cofactor", "known_chembl": None},
    {"key": "adp", "name": "ADP", "query": "adenosine diphosphate", "group": "B_Cofactor", "known_chembl": None},
    # Group C: Endogenous & Exogenous MFC Electron Mediators
    {"key": "riboflavin", "name": "Riboflavin", "query": "riboflavin", "group": "C_Mediator", "known_chembl": "CHEMBL1534"},
    {"key": "fmn", "name": "FMN", "query": "flavin mononucleotide", "group": "C_Mediator", "known_chembl": None},
    {"key": "fad", "name": "FAD", "query": "flavin adenine dinucleotide", "group": "C_Mediator", "known_chembl": None},
    {"key": "pyocyanin", "name": "Pyocyanin", "query": "pyocyanin", "group": "C_Mediator", "known_chembl": None},
    {"key": "menadione", "name": "Menadione", "query": "menadione", "group": "C_Mediator", "known_chembl": None},
    {"key": "methylene_blue", "name": "Methylene blue", "query": "methylene blue", "group": "C_Mediator", "known_chembl": "CHEMBL550495"},
]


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


def run_wrapper(script: Path, args: List[str], out_file: Path) -> Dict[str, Any]:
    """Invoke the official skill wrapper script in-process via its CLI parser/main()."""
    out_file.parent.mkdir(parents=True, exist_ok=True)
    mod_name = script.stem
    mod = load_skill_module(mod_name, script)
    full_args = [*args, "--output", str(out_file)]

    buf = io.StringIO()
    old_argv = sys.argv
    try:
        with contextlib.redirect_stdout(buf):
            if mod_name == "chembl_api":
                parser = mod.build_parser()
                ns = parser.parse_args(full_args)
                if getattr(ns, "dl_format", None):
                    mod.cmd_molecule_download(ns)
                else:
                    ns.func(ns)
            else:
                sys.argv = [str(script), *full_args]
                mod.main()
    except SystemExit as exc:
        if exc.code not in (0, None):
            raise RuntimeError(f"Wrapper {mod_name} exited with {exc.code}: {buf.getvalue()}") from exc
    finally:
        sys.argv = old_argv

    with open(out_file, "r", encoding="utf-8") as f:
        return json.load(f)


def desalt_to_parent_smiles(smiles: str) -> tuple[str, str]:
    """Return (parent_canonical_smiles, salt_canonical_smiles) selecting the largest organic fragment."""
    from rdkit import Chem

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return smiles, smiles
    salt_can = Chem.MolToSmiles(mol, canonical=True)
    frags = Chem.GetMolFrags(mol, asMols=True, sanitizeFrags=True)
    if len(frags) <= 1:
        return salt_can, salt_can
    # Prefer organic fragment with carbon atoms, then largest heavy atom count
    def score(m: Chem.Mol) -> tuple[int, int]:
        has_c = int(any(a.GetAtomicNum() == 6 for a in m.GetAtoms()))
        return (has_c, m.GetNumHeavyAtoms())

    parent = max(frags, key=score)
    return Chem.MolToSmiles(parent, canonical=True), salt_can


def extract_pubchem_smiles(prop_entry: Dict[str, Any]) -> str:
    """PubChem PUG-REST may return IsomericSMILES, CanonicalSMILES, SMILES, or ConnectivitySMILES."""
    for field in ("IsomericSMILES", "SMILES", "CanonicalSMILES", "ConnectivitySMILES"):
        val = prop_entry.get(field)
        if val:
            return str(val)
    return ""


def query_pubchem_all() -> Dict[str, Any]:
    print("Querying PubChem via pubchem_api.py...")
    results: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tool": "pubchem_api.py",
        "compounds": {},
    }
    for item in COMPOUNDS:
        key = item["key"]
        qname = item["query"]
        res_file = TMP_DIR / f"pubchem_resolve_{key}.json"
        res_data = run_wrapper(PUBCHEM_SCRIPT, ["resolve", "--name", qname], res_file)

        cids = (
            res_data.get("identifiers", {})
            .get("IdentifierList", {})
            .get("CID", [])
        )
        prop_rows = (
            res_data.get("properties", {})
            .get("PropertyTable", {})
            .get("Properties", [])
        )
        if not cids or not prop_rows:
            raise RuntimeError(f"PubChem resolve failed for {key} ({qname}): {res_data}")

        cid = int(cids[0])
        first_prop = prop_rows[0]
        raw_smiles = extract_pubchem_smiles(first_prop)
        inchikey = first_prop.get("InChIKey")

        props_file = TMP_DIR / f"pubchem_props_{key}.json"
        props_data = run_wrapper(PUBCHEM_SCRIPT, ["properties", "--cid", str(cid)], props_file)
        props_detail_rows = props_data.get("PropertyTable", {}).get("Properties", [])
        props_detail = props_detail_rows[0] if props_detail_rows else {}

        results["compounds"][key] = {
            "name": item["name"],
            "query_name": qname,
            "group": item["group"],
            "cid": cid,
            "all_resolved_cids": cids[:5],
            "raw_smiles": raw_smiles,
            "inchikey": inchikey,
            "properties": props_detail,
            "pubchem_url": f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
        }
        print(f"  [PubChem] {item['name']}: CID {cid} ({props_detail.get('MolecularFormula')})")
    return results


def query_chembl_all(pubchem_data: Dict[str, Any]) -> Dict[str, Any]:
    print("Querying ChEMBL via chembl_api.py...")
    from rdkit import Chem

    status_data = run_wrapper(CHEMBL_SCRIPT, ["status"], TMP_DIR / "chembl_status.json")

    # Known molecule IDs batch query
    known_ids = "CHEMBL448805;CHEMBL116438;CHEMBL1354;CHEMBL14021;CHEMBL14227;CHEMBL1534;CHEMBL405110;CHEMBL550495"
    batch_mols = run_wrapper(
        CHEMBL_SCRIPT,
        ["molecule", "--ids", known_ids, "--limit", "20"],
        TMP_DIR / "chembl_known_mols.json",
    )

    # Exact InChIKey-based molecule resolution for all 19 compounds (eliminates full-text false positives)
    exact_compound_matches: Dict[str, Any] = {}
    for item in COMPOUNDS:
        key = item["key"]
        pc = pubchem_data["compounds"][key]
        mol = Chem.MolFromSmiles(pc["raw_smiles"])
        # Desalt to parent organic fragment for InChIKey matching
        frags = Chem.GetMolFrags(mol, asMols=True, sanitizeFrags=True) if mol else []
        if len(frags) > 1:
            parent = max(
                frags,
                key=lambda m: (int(any(a.GetAtomicNum() == 6 for a in m.GetAtoms())), m.GetNumHeavyAtoms()),
            )
            ik = Chem.MolToInchiKey(parent)
        else:
            ik = pc.get("inchikey") or (Chem.MolToInchiKey(mol) if mol else "")

        exact_hits: List[Dict[str, Any]] = []
        match_mode = "none"
        if ik:
            fdata = run_wrapper(
                CHEMBL_SCRIPT,
                ["molecule", "--filter", f"molecule_structures__standard_inchi_key={ik}", "--limit", "5"],
                TMP_DIR / f"chembl_ik_{key}.json",
            )
            exact_hits = fdata.get("molecules", [])
            if exact_hits:
                match_mode = "exact_inchikey"
            else:
                conn = ik.split("-")[0]
                fdata2 = run_wrapper(
                    CHEMBL_SCRIPT,
                    ["molecule", "--filter", f"molecule_structures__standard_inchi_key__startswith={conn}", "--limit", "5"],
                    TMP_DIR / f"chembl_ik14_{key}.json",
                )
                exact_hits = fdata2.get("molecules", [])
                if exact_hits:
                    match_mode = "connectivity_14"

        slim_exact = [
            {
                "molecule_chembl_id": h.get("molecule_chembl_id"),
                "pref_name": h.get("pref_name"),
                "molecule_type": h.get("molecule_type"),
                "max_phase": h.get("max_phase"),
                "canonical_smiles": (h.get("molecule_structures") or {}).get("canonical_smiles"),
                "standard_inchi_key": (h.get("molecule_structures") or {}).get("standard_inchi_key"),
                "full_molformula": (h.get("molecule_properties") or {}).get("full_molformula"),
                "chembl_url": f"https://www.ebi.ac.uk/chembl/compound_report_card/{h.get('molecule_chembl_id')}/",
            }
            for h in exact_hits
        ]
        exact_compound_matches[key] = {
            "compound_name": item["name"],
            "query_inchikey": ik,
            "match_mode": match_mode,
            "matches": slim_exact,
        }
        if slim_exact:
            print(f"  [ChEMBL InChIKey] {item['name']} ({match_mode}) -> {slim_exact[0]['molecule_chembl_id']} ({slim_exact[0]['pref_name']})")
        else:
            print(f"  [ChEMBL InChIKey] {item['name']} -> no structure match in ChEMBL")

    # Search for remaining molecules by name/synonym
    search_targets = {
        "l_lactic_acid": "(S)-2-hydroxypropanoic acid",
        "urea": "urea",
        "nadh": "NADH",
        "nad_plus": "nadide",
        "atp": "adenosine triphosphate",
        "adp": "adenosine diphosphate",
        "fmn": "riboflavin 5'-monophosphate",
        "fad": "flavin adenine dinucleotide",
        "pyocyanin": "pyocyanin",
        "menadione": "menadione",
    }
    mol_searches: Dict[str, Any] = {}
    discovered_chembl_ids: List[str] = []
    for k, q in search_targets.items():
        sdata = run_wrapper(
            CHEMBL_SCRIPT,
            ["molecule", "--search", q, "--limit", "5"],
            TMP_DIR / f"chembl_mol_search_{k}.json",
        )
        hits = sdata.get("molecules", [])
        slim_hits = []
        for h in hits:
            cid = h.get("molecule_chembl_id")
            if cid and not discovered_chembl_ids:
                pass
            slim_hits.append({
                "molecule_chembl_id": cid,
                "pref_name": h.get("pref_name"),
                "molecule_type": h.get("molecule_type"),
                "max_phase": h.get("max_phase"),
                "canonical_smiles": (h.get("molecule_structures") or {}).get("canonical_smiles"),
                "standard_inchi_key": (h.get("molecule_structures") or {}).get("standard_inchi_key"),
                "full_molformula": (h.get("molecule_properties") or {}).get("full_molformula"),
            })
        mol_searches[k] = {
            "query": q,
            "total_count": sdata.get("page_meta", {}).get("total_count"),
            "hits": slim_hits,
        }
        if slim_hits:
            print(f"  [ChEMBL mol search] {k} ('{q}') -> {slim_hits[0]['molecule_chembl_id']} ({slim_hits[0]['pref_name']})")

    # Mechanisms for key mediators & cofactors
    mechanisms: Dict[str, Any] = {}
    for mid in ["CHEMBL550495", "CHEMBL1534", "CHEMBL14257", "CHEMBL590"]:
        mdata = run_wrapper(
            CHEMBL_SCRIPT,
            ["mechanism", "--filter", f"molecule_chembl_id={mid}", "--limit", "10"],
            TMP_DIR / f"chembl_mech_{mid}.json",
        )
        if mdata.get("mechanisms"):
            mechanisms[mid] = mdata["mechanisms"]

    # Digestive enzyme targets: known + search discovery
    targets_out: Dict[str, Any] = {}

    def fetch_target_and_activities(label: str, chembl_id: str, organ: str, std_type: Optional[str] = "IC50") -> None:
        tdata = run_wrapper(
            CHEMBL_SCRIPT, ["target", "--id", chembl_id], TMP_DIR / f"chembl_target_{chembl_id}.json"
        )
        filters = [f"target_chembl_id={chembl_id}"]
        if std_type:
            filters.append(f"standard_type={std_type}")
        adata = run_wrapper(
            CHEMBL_SCRIPT,
            ["activity", "--filter", *filters, "--limit", "20", "--normalize"],
            TMP_DIR / f"chembl_act_{chembl_id}.json",
        )
        # Fallback without standard_type filter if empty
        if not adata.get("activities") and std_type is not None:
            adata = run_wrapper(
                CHEMBL_SCRIPT,
                ["activity", "--filter", f"target_chembl_id={chembl_id}", "--limit", "20", "--normalize"],
                TMP_DIR / f"chembl_act_{chembl_id}_all.json",
            )
        m_tgt = run_wrapper(
            CHEMBL_SCRIPT,
            ["mechanism", "--filter", f"target_chembl_id={chembl_id}", "--limit", "10"],
            TMP_DIR / f"chembl_mech_tgt_{chembl_id}.json",
        )
        acts_slim = [
            {
                "activity_id": a.get("activity_id"),
                "molecule_chembl_id": a.get("molecule_chembl_id"),
                "molecule_pref_name": a.get("molecule_pref_name"),
                "standard_type": a.get("standard_type"),
                "standard_relation": a.get("standard_relation"),
                "standard_value": a.get("standard_value"),
                "standard_units": a.get("standard_units"),
                "normalized_value_nM": a.get("normalized_value_nM"),
                "pchembl_value": a.get("pchembl_value"),
                "document_chembl_id": a.get("document_chembl_id"),
            }
            for a in adata.get("activities", [])
        ]
        targets_out[label] = {
            "organ": organ,
            "target_chembl_id": chembl_id,
            "pref_name": tdata.get("pref_name"),
            "organism": tdata.get("organism"),
            "target_type": tdata.get("target_type"),
            "target_components": [
                {
                    "accession": c.get("accession"),
                    "component_description": c.get("component_description"),
                    "gene_synonyms": [
                        s.get("component_synonym")
                        for s in c.get("target_component_synonyms", [])
                        if s.get("syn_type") == "GENE_SYMBOL"
                    ],
                }
                for c in tdata.get("target_components", [])
            ],
            "activity_total_count": adata.get("page_meta", {}).get("total_count"),
            "activities_sample": acts_slim,
            "mechanisms": m_tgt.get("mechanisms", []),
            "chembl_url": f"https://www.ebi.ac.uk/chembl/target_report_card/{chembl_id}/",
        }
        print(f"  [ChEMBL Target] {chembl_id} ({tdata.get('pref_name')}, {tdata.get('organism')}) -> {len(acts_slim)} sample activities (total={adata.get('page_meta', {}).get('total_count')})")

    # Known targets
    fetch_target_and_activities("salivary_alpha_amylase_AMY1A", "CHEMBL2478", "Organ 1 (Mouth Saliva)")
    fetch_target_and_activities("gastric_pepsin_A", "CHEMBL3295", "Organ 3 (Stomach)")

    # Discovery via search: Gastric lipase (LIPF)
    lipf_search = run_wrapper(
        CHEMBL_SCRIPT,
        ["target", "--search", "gastric triacylglycerol lipase", "--limit", "10"],
        TMP_DIR / "chembl_search_lipf.json",
    )
    lipf_id = None
    for t in lipf_search.get("targets", []):
        if t.get("organism") == "Homo sapiens" and "gastric" in (t.get("pref_name") or "").lower():
            lipf_id = t["target_chembl_id"]
            break
    if not lipf_id and lipf_search.get("targets"):
        lipf_id = lipf_search["targets"][0]["target_chembl_id"]
    if lipf_id:
        fetch_target_and_activities("gastric_lipase_LIPF", lipf_id, "Organ 3 (Stomach)")

    # Discovery via search: Pancreatic lipase (PNLIP)
    pnlip_search = run_wrapper(
        CHEMBL_SCRIPT,
        ["target", "--search", "pancreatic triacylglycerol lipase", "--limit", "10"],
        TMP_DIR / "chembl_search_pnlip.json",
    )
    pnlip_id = None
    for t in pnlip_search.get("targets", []):
        if t.get("organism") == "Homo sapiens" and "pancreatic" in (t.get("pref_name") or "").lower():
            pnlip_id = t["target_chembl_id"]
            break
    if not pnlip_id and pnlip_search.get("targets"):
        pnlip_id = pnlip_search["targets"][0]["target_chembl_id"]
    if pnlip_id:
        fetch_target_and_activities("pancreatic_lipase_PNLIP", pnlip_id, "Organ 4 (Small Intestine)")

    # Discovery via search: Urease
    urease_search = run_wrapper(
        CHEMBL_SCRIPT,
        ["target", "--search", "urease", "--limit", "15"],
        TMP_DIR / "chembl_search_urease.json",
    )
    urease_targets_picked: List[str] = []
    for t in urease_search.get("targets", []):
        if t.get("target_type") == "SINGLE PROTEIN" and len(urease_targets_picked) < 2:
            urease_targets_picked.append(t["target_chembl_id"])
    for idx, uid in enumerate(urease_targets_picked):
        fetch_target_and_activities(f"urease_{idx+1}_{uid}", uid, "Organ 3/6 (Urea Hydrolysis / Neat Urine)")

    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tool": "chembl_api.py",
        "status": status_data,
        "exact_compound_matches": exact_compound_matches,
        "known_molecules_batch": [
            {
                "molecule_chembl_id": m.get("molecule_chembl_id"),
                "pref_name": m.get("pref_name"),
                "molecule_type": m.get("molecule_type"),
                "max_phase": m.get("max_phase"),
                "canonical_smiles": (m.get("molecule_structures") or {}).get("canonical_smiles"),
                "standard_inchi_key": (m.get("molecule_structures") or {}).get("standard_inchi_key"),
                "molecule_properties": m.get("molecule_properties"),
                "chembl_url": f"https://www.ebi.ac.uk/chembl/compound_report_card/{m.get('molecule_chembl_id')}/",
            }
            for m in batch_mols.get("molecules", [])
        ],
        "molecule_searches": mol_searches,
        "mechanisms": mechanisms,
        "targets": targets_out,
        "target_discovery_raw": {
            "gastric_lipase_hits": [
                {"target_chembl_id": t.get("target_chembl_id"), "pref_name": t.get("pref_name"), "organism": t.get("organism")}
                for t in lipf_search.get("targets", [])
            ],
            "pancreatic_lipase_hits": [
                {"target_chembl_id": t.get("target_chembl_id"), "pref_name": t.get("pref_name"), "organism": t.get("organism")}
                for t in pnlip_search.get("targets", [])
            ],
            "urease_hits": [
                {"target_chembl_id": t.get("target_chembl_id"), "pref_name": t.get("pref_name"), "organism": t.get("organism"), "target_type": t.get("target_type")}
                for t in urease_search.get("targets", [])
            ],
        },
    }


def compute_rdkit_and_render(pubchem_data: Dict[str, Any]) -> Any:
    print("Computing RDKit descriptors and pH 7.4 ionization microstates...")
    import pandas as pd
    from rdkit import Chem
    from rdkit.Chem import Descriptors, rdMolDescriptors

    for p in (str(CHEM_CORE_SCRIPTS), str(RDKIT_GENERAL_SCRIPTS)):
        if p not in sys.path:
            sys.path.insert(0, p)

    from descriptors import compute_standard_descriptors  # type: ignore
    from standardize_physiological_ionization import standardize_to_ph74  # type: ignore

    rows: List[Dict[str, Any]] = []
    for item in COMPOUNDS:
        key = item["key"]
        pc = pubchem_data["compounds"][key]
        parent_smi, salt_smi = desalt_to_parent_smiles(pc["raw_smiles"])
        pc["salt_canonical_smiles"] = salt_smi
        pc["parent_canonical_smiles"] = parent_smi
        pc["desalted"] = parent_smi != salt_smi

        mol = Chem.MolFromSmiles(parent_smi)
        if mol is None:
            raise ValueError(f"Invalid RDKit Mol for {key}: {parent_smi}")

        desc = compute_standard_descriptors(mol, style="short", include_sa_score=True)
        ph74 = standardize_to_ph74(parent_smi)
        exact_mass = round(float(Descriptors.ExactMolWt(mol)), 6)
        formula = rdMolDescriptors.CalcMolFormula(mol)
        can_smi = Chem.MolToSmiles(mol, canonical=True)
        inchikey = Chem.MolToInchiKey(mol)

        row = {
            "key": key,
            "compound_name": item["name"],
            "group": item["group"],
            "pubchem_cid": pc["cid"],
            "Formula": formula,
            "ExactMass": exact_mass,
            "CanonicalSMILES": can_smi,
            "InChIKey": inchikey,
            "SaltSMILES": salt_smi if pc["desalted"] else "",
            **desc,
            "SMILES_pH74": ph74["SMILES_pH74"],
            "species_class_pH74": ph74["species_class"],
            "net_charge_pH74": ph74["net_charge"],
            "is_zwitterion_pH74": ph74["is_zwitterion"],
            "logD_pH74": ph74["logD_pH74"],
        }
        rows.append(row)

    df = pd.DataFrame(rows)
    input_csv = VERIF_DIR / "compounds_input.csv"
    desc_csv = VERIF_DIR / "rdkit_descriptors.csv"
    df[["key", "compound_name", "group", "pubchem_cid", "CanonicalSMILES", "InChIKey", "MW", "cLogP", "TPSA"]].to_csv(
        input_csv, index=False, encoding="utf-8"
    )
    df.to_csv(desc_csv, index=False, encoding="utf-8")
    print(f"  Saved {input_csv} and {desc_csv} ({len(df)} compounds).")

    # Render 2D grid via draw_molecules.py
    png_out = VERIF_DIR / "chemical_structures.png"
    draw_mod = load_skill_module("draw_molecules", DRAW_SCRIPT)
    draw_args = [
        str(DRAW_SCRIPT),
        "--input_csv", str(input_csv),
        "--smiles_col", "CanonicalSMILES",
        "--name_col", "compound_name",
        "--legend_cols", "compound_name,MW,cLogP",
        "--mols_per_row", "4",
        "--top_n", str(len(df)),
        "--width", "420",
        "--height", "340",
        "--output", str(png_out),
    ]
    old_argv = sys.argv
    buf = io.StringIO()
    try:
        sys.argv = draw_args
        with contextlib.redirect_stdout(buf):
            draw_mod.main()
    finally:
        sys.argv = old_argv
    print(f"  {buf.getvalue().strip()}")
    return df


def main() -> None:
    VERIF_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    pubchem_data = query_pubchem_all()
    chembl_data = query_chembl_all(pubchem_data)
    df_desc = compute_rdkit_and_render(pubchem_data)

    # Save consolidated JSONs
    (VERIF_DIR / "pubchem_results.json").write_text(
        json.dumps(pubchem_data, indent=2), encoding="utf-8"
    )
    (VERIF_DIR / "chembl_results.json").write_text(
        json.dumps(chembl_data, indent=2), encoding="utf-8"
    )
    print(f"All chemistry verification outputs written successfully ({len(df_desc)} compounds).")


if __name__ == "__main__":
    main()

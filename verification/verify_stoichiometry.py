#!/usr/bin/env python3
"""Deterministic Stoichiometric Redox, COD, and Thermodynamic Verification
for the 9-Organ Standing Bipedal Bio-Robot (`ecobot_sim/physics.py`).

Computes exact IUPAC molar masses, verifies elemental and charge conservation
for anodic/cathodic half-reactions and overall O2 cell reactions, derives
theoretical COD, standard enthalpy/Gibbs energy densities (kJ/g COD), and
thermodynamic cell EMFs (E^o'_cell), and reconciles them against
`ecobot_sim/physics.py` parameters (`14.5 kJ/g COD`, `waste_urine`, 48-cell
stack `4.05 V` OCV / `2.65 V` operating voltage, and `1.65 mV/degC` MFCTS).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

# Exact IUPAC standard atomic weights (g/mol) and physical constants (CODATA 2018/2022)
ATOMIC_MASS = {
    "C": 12.011,
    "H": 1.008,
    "O": 15.999,
    "N": 14.007,
}
FARADAY_C_MOL = 96485.33212  # C / mol e-
R_GAS_J_MOL_K = 8.314462618  # J / (mol * K)
TEMP_K = 298.15              # 25.0 degC
M_O2 = 2.0 * ATOMIC_MASS["O"]  # 31.998 g / mol O2
G_COD_PER_E_EQ = M_O2 / 4.0    # 7.9995 g O2 / e- eq (~8.0 g COD / eq)
E_CAT_O2_PH7_V = 0.815         # O2/H2O standard biological potential at pH 7 vs SHE


def molar_mass(formula_counts: Dict[str, int]) -> float:
    return round(sum(ATOMIC_MASS[el] * cnt for el, cnt in formula_counts.items()), 4)


def verify_balance(
    reactants: Dict[str, float],
    products: Dict[str, float],
    charge_reactants: float = 0.0,
    charge_products: float = 0.0,
) -> Dict[str, Any]:
    """Programmatically verify atom & charge conservation for a chemical equation."""
    species_formulas: Dict[str, Dict[str, int]] = {
        "C6H12O6": {"C": 6, "H": 12, "O": 6},
        "C2H4O2": {"C": 2, "H": 4, "O": 2},
        "CH3COO-": {"C": 2, "H": 3, "O": 2},
        "C3H6O2": {"C": 3, "H": 6, "O": 2},
        "C3H5O2-": {"C": 3, "H": 5, "O": 2},
        "C4H8O2": {"C": 4, "H": 8, "O": 2},
        "C4H7O2-": {"C": 4, "H": 7, "O": 2},
        "C3H6O3": {"C": 3, "H": 6, "O": 3},
        "C3H5O3-": {"C": 3, "H": 5, "O": 3},
        "CH4N2O": {"C": 1, "H": 4, "N": 2, "O": 1},
        "H2O": {"H": 2, "O": 1},
        "O2": {"O": 2},
        "CO2": {"C": 1, "O": 2},
        "HCO3-": {"C": 1, "H": 1, "O": 3},
        "CO3^2-": {"C": 1, "O": 3},
        "H+": {"H": 1},
        "NH4+": {"N": 1, "H": 4},
        "N2": {"N": 2},
        "NO3-": {"N": 1, "O": 3},
    }
    lhs: Dict[str, float] = {"C": 0.0, "H": 0.0, "O": 0.0, "N": 0.0}
    rhs: Dict[str, float] = {"C": 0.0, "H": 0.0, "O": 0.0, "N": 0.0}
    for sp, coeff in reactants.items():
        for el, cnt in species_formulas[sp].items():
            lhs[el] += coeff * cnt
    for sp, coeff in products.items():
        for el, cnt in species_formulas[sp].items():
            rhs[el] += coeff * cnt

    atom_diffs = {el: round(lhs[el] - rhs[el], 9) for el in lhs}
    charge_diff = round(charge_reactants - charge_products, 9)
    balanced = all(abs(v) < 1e-9 for v in atom_diffs.values()) and abs(charge_diff) < 1e-9
    return {
        "balanced": balanced,
        "lhs_atoms": lhs,
        "rhs_atoms": rhs,
        "atom_diffs": atom_diffs,
        "charge_diff": charge_diff,
    }


def analyze_substrate(
    key: str,
    name: str,
    formula_str: str,
    formula_counts: Dict[str, int],
    n_electrons: int,
    anodic_eq: str,
    anodic_reactants: Dict[str, float],
    anodic_products: Dict[str, float],
    anodic_charge_lhs: float,
    anodic_charge_rhs: float,
    overall_eq: str,
    overall_reactants: Dict[str, float],
    overall_products: Dict[str, float],
    overall_charge_lhs: float,
    overall_charge_rhs: float,
    delta_h_comb_kj_mol: float | None,
    delta_g_prime_kj_mol: float | None,
    notes: str,
    cod_basis: str = "cCOD",
) -> Dict[str, Any]:
    mw = molar_mass(formula_counts)
    anodic_chk = verify_balance(
        anodic_reactants, anodic_products, anodic_charge_lhs, anodic_charge_rhs
    )
    overall_chk = verify_balance(
        overall_reactants, overall_products, overall_charge_lhs, overall_charge_rhs
    )
    if not anodic_chk["balanced"]:
        raise AssertionError(f"Unbalanced anodic reaction for {key}: {anodic_chk}")
    if not overall_chk["balanced"]:
        raise AssertionError(f"Unbalanced overall reaction for {key}: {overall_chk}")

    o2_moles = overall_reactants.get("O2", 0.0)
    # Also check n_electrons == 4 * o2_moles
    if abs(n_electrons - 4.0 * o2_moles) > 1e-9:
        raise AssertionError(
            f"Electron/O2 mismatch for {key}: n={n_electrons}, O2={o2_moles}"
        )

    cod_g_o2_per_mol = round(o2_moles * M_O2, 4)
    cod_g_o2_per_g = round(cod_g_o2_per_mol / mw, 4)

    energy_kj_per_g_cod_dg = (
        round(abs(delta_g_prime_kj_mol) / cod_g_o2_per_mol, 3)
        if (delta_g_prime_kj_mol is not None and cod_g_o2_per_mol > 0)
        else None
    )
    energy_kj_per_g_cod_dh = (
        round(abs(delta_h_comb_kj_mol) / cod_g_o2_per_mol, 3)
        if (delta_h_comb_kj_mol is not None and cod_g_o2_per_mol > 0)
        else None
    )
    e_cell_prime_v = (
        round(abs(delta_g_prime_kj_mol) * 1000.0 / (n_electrons * FARADAY_C_MOL), 4)
        if (delta_g_prime_kj_mol is not None and n_electrons > 0)
        else None
    )
    e_anode_prime_v = (
        round(E_CAT_O2_PH7_V - e_cell_prime_v, 4)
        if e_cell_prime_v is not None
        else None
    )

    return {
        "key": key,
        "name": name,
        "formula": formula_str,
        "molar_mass_g_mol": mw,
        "cod_basis": cod_basis,
        "n_electrons": n_electrons,
        "o2_moles_per_mol_substrate": o2_moles,
        "anodic_half_reaction": anodic_eq,
        "overall_cell_reaction": overall_eq,
        "anodic_conservation_verified": anodic_chk["balanced"],
        "overall_conservation_verified": overall_chk["balanced"],
        "theoretical_cod_g_o2_per_mol": cod_g_o2_per_mol,
        "theoretical_cod_g_o2_per_g": cod_g_o2_per_g,
        "delta_h_comb_kj_mol": delta_h_comb_kj_mol,
        "delta_g_prime_kj_mol": delta_g_prime_kj_mol,
        "energy_density_dg_kj_per_g_cod": energy_kj_per_g_cod_dg,
        "energy_density_dh_kj_per_g_cod": energy_kj_per_g_cod_dh,
        "e_cell_prime_v": e_cell_prime_v,
        "e_anode_prime_v_vs_she": e_anode_prime_v,
        "e_cathode_prime_v_vs_she": E_CAT_O2_PH7_V if e_cell_prime_v is not None else None,
        "notes": notes,
    }


def main() -> None:
    substrates: List[Dict[str, Any]] = [
        analyze_substrate(
            key="d_glucose",
            name="D-Glucose",
            formula_str="C6H12O6",
            formula_counts={"C": 6, "H": 12, "O": 6},
            n_electrons=24,
            anodic_eq="C6H12O6 + 6 H2O -> 6 CO2 + 24 H+ + 24 e-",
            anodic_reactants={"C6H12O6": 1, "H2O": 6},
            anodic_products={"CO2": 6, "H+": 24},
            anodic_charge_lhs=0.0,
            anodic_charge_rhs=24.0 - 24.0,  # 24 H+ (+24) + 24 e- (-24) = 0
            overall_eq="C6H12O6 + 6 O2 -> 6 CO2 + 6 H2O",
            overall_reactants={"C6H12O6": 1, "O2": 6},
            overall_products={"CO2": 6, "H2O": 6},
            overall_charge_lhs=0.0,
            overall_charge_rhs=0.0,
            delta_h_comb_kj_mol=-2805.0,
            delta_g_prime_kj_mol=-2870.0,
            notes="Primary carbohydrate monomer from apple/bread starch hydrolysis.",
        ),
        analyze_substrate(
            key="acetic_acid",
            name="Acetic acid",
            formula_str="C2H4O2",
            formula_counts={"C": 2, "H": 4, "O": 2},
            n_electrons=8,
            anodic_eq="CH3COOH + 2 H2O -> 2 CO2 + 8 H+ + 8 e-",
            anodic_reactants={"C2H4O2": 1, "H2O": 2},
            anodic_products={"CO2": 2, "H+": 8},
            anodic_charge_lhs=0.0,
            anodic_charge_rhs=8.0 - 8.0,
            overall_eq="C2H4O2 + 2 O2 -> 2 CO2 + 2 H2O",
            overall_reactants={"C2H4O2": 1, "O2": 2},
            overall_products={"CO2": 2, "H2O": 2},
            overall_charge_lhs=0.0,
            overall_charge_rhs=0.0,
            delta_h_comb_kj_mol=-874.2,
            delta_g_prime_kj_mol=-844.0,
            notes="Neutral acid reference form; pKa = 4.76 (predominantly acetate at pH 6.75-7.4).",
        ),
        analyze_substrate(
            key="acetate",
            name="Acetate (pH 7.4 physiological form)",
            formula_str="CH3COO-",
            formula_counts={"C": 2, "H": 3, "O": 2},
            n_electrons=8,
            anodic_eq="CH3COO- + 2 H2O -> 2 CO2 + 7 H+ + 8 e-",
            anodic_reactants={"CH3COO-": 1, "H2O": 2},
            anodic_products={"CO2": 2, "H+": 7},
            anodic_charge_lhs=-1.0,
            anodic_charge_rhs=7.0 - 8.0,
            overall_eq="CH3COO- + 2 O2 -> 2 HCO3- + H+",
            overall_reactants={"CH3COO-": 1, "O2": 2},
            overall_products={"HCO3-": 2, "H+": 1},
            overall_charge_lhs=-1.0,
            overall_charge_rhs=-2.0 + 1.0,
            delta_h_comb_kj_mol=None,
            delta_g_prime_kj_mol=-844.0,
            notes="Canonical Geobacter/Shewanella exoelectrogenic electron donor at physiological pH.",
        ),
        analyze_substrate(
            key="propionic_acid",
            name="Propionic acid",
            formula_str="C3H6O2",
            formula_counts={"C": 3, "H": 6, "O": 2},
            n_electrons=14,
            anodic_eq="C3H6O2 + 4 H2O -> 3 CO2 + 14 H+ + 14 e-",
            anodic_reactants={"C3H6O2": 1, "H2O": 4},
            anodic_products={"CO2": 3, "H+": 14},
            anodic_charge_lhs=0.0,
            anodic_charge_rhs=14.0 - 14.0,
            overall_eq="C3H6O2 + 3.5 O2 -> 3 CO2 + 3 H2O",
            overall_reactants={"C3H6O2": 1, "O2": 3.5},
            overall_products={"CO2": 3, "H2O": 3},
            overall_charge_lhs=0.0,
            overall_charge_rhs=0.0,
            delta_h_comb_kj_mol=-1527.2,
            delta_g_prime_kj_mol=-1497.0,
            notes="Propionate ion (C3H5O2-, M=73.071) gives 1.5327 g O2/g ion.",
        ),
        analyze_substrate(
            key="butyric_acid",
            name="Butyric acid",
            formula_str="C4H8O2",
            formula_counts={"C": 4, "H": 8, "O": 2},
            n_electrons=20,
            anodic_eq="C4H8O2 + 6 H2O -> 4 CO2 + 20 H+ + 20 e-",
            anodic_reactants={"C4H8O2": 1, "H2O": 6},
            anodic_products={"CO2": 4, "H+": 20},
            anodic_charge_lhs=0.0,
            anodic_charge_rhs=20.0 - 20.0,
            overall_eq="C4H8O2 + 5 O2 -> 4 CO2 + 4 H2O",
            overall_reactants={"C4H8O2": 1, "O2": 5},
            overall_products={"CO2": 4, "H2O": 4},
            overall_charge_lhs=0.0,
            overall_charge_rhs=0.0,
            delta_h_comb_kj_mol=-2183.5,
            delta_g_prime_kj_mol=-2150.0,
            notes="Butyrate ion (C4H7O2-, M=87.098) gives 1.8369 g O2/g ion.",
        ),
        analyze_substrate(
            key="l_lactic_acid",
            name="L-Lactic acid",
            formula_str="C3H6O3",
            formula_counts={"C": 3, "H": 6, "O": 3},
            n_electrons=12,
            anodic_eq="C3H6O3 + 3 H2O -> 3 CO2 + 12 H+ + 12 e-",
            anodic_reactants={"C3H6O3": 1, "H2O": 3},
            anodic_products={"CO2": 3, "H+": 12},
            anodic_charge_lhs=0.0,
            anodic_charge_rhs=12.0 - 12.0,
            overall_eq="C3H6O3 + 3 O2 -> 3 CO2 + 3 H2O",
            overall_reactants={"C3H6O3": 1, "O2": 3},
            overall_products={"CO2": 3, "H2O": 3},
            overall_charge_lhs=0.0,
            overall_charge_rhs=0.0,
            delta_h_comb_kj_mol=-1344.0,
            delta_g_prime_kj_mol=-1360.0,
            notes="Direct electron donor for Shewanella oneidensis MR-1; lactate ion (C3H5O3-, M=89.070) gives 1.0777 g O2/g ion.",
        ),
        analyze_substrate(
            key="urea_urease_hydrolysis",
            name="Urea (urease hydrolysis — non-redox)",
            formula_str="CH4N2O",
            formula_counts={"C": 1, "H": 4, "N": 2, "O": 1},
            n_electrons=0,
            anodic_eq="CO(NH2)2 + 2 H2O -> 2 NH4+ + CO3^2- (non-redox enzymatic hydrolysis)",
            anodic_reactants={"CH4N2O": 1, "H2O": 2},
            anodic_products={"NH4+": 2, "CO3^2-": 1},
            anodic_charge_lhs=0.0,
            anodic_charge_rhs=2.0 - 2.0,
            overall_eq="CO(NH2)2 + 2 H2O -> 2 NH4+ + CO3^2-",
            overall_reactants={"CH4N2O": 1, "H2O": 2},
            overall_products={"NH4+": 2, "CO3^2-": 1},
            overall_charge_lhs=0.0,
            overall_charge_rhs=0.0,
            delta_h_comb_kj_mol=-60.0,  # delta_H_rxn hydrolysis
            delta_g_prime_kj_mol=-40.0,  # delta_G'_rxn hydrolysis
            notes="Non-redox hydrolysis (C stays +4, N stays -3); 0.0 g cCOD/g. Drives urine ionic conductivity to 14.2 mS/cm.",
            cod_basis="cCOD (non-redox hydrolysis)",
        ),
        analyze_substrate(
            key="urea_direct_n2_electrooxidation",
            name="Urea (direct N2 electro-oxidation)",
            formula_str="CH4N2O",
            formula_counts={"C": 1, "H": 4, "N": 2, "O": 1},
            n_electrons=6,
            anodic_eq="CO(NH2)2 + H2O -> N2 + CO2 + 6 H+ + 6 e-",
            anodic_reactants={"CH4N2O": 1, "H2O": 1},
            anodic_products={"N2": 1, "CO2": 1, "H+": 6},
            anodic_charge_lhs=0.0,
            anodic_charge_rhs=6.0 - 6.0,
            overall_eq="CO(NH2)2 + 1.5 O2 -> N2 + CO2 + 2 H2O",
            overall_reactants={"CH4N2O": 1, "O2": 1.5},
            overall_products={"N2": 1, "CO2": 1, "H2O": 2},
            overall_charge_lhs=0.0,
            overall_charge_rhs=0.0,
            delta_h_comb_kj_mol=-632.0,
            delta_g_prime_kj_mol=-689.0,
            notes="Direct anodic oxidation to N2 (standard on Ni catalysts / specialized anodes; not measured by standard dichromate cCOD).",
            cod_basis="ThOD_N2",
        ),
        analyze_substrate(
            key="urea_full_nitrification_nod",
            name="Urea (full nitrification — Nitrogenous Oxygen Demand)",
            formula_str="CH4N2O",
            formula_counts={"C": 1, "H": 4, "N": 2, "O": 1},
            n_electrons=16,
            anodic_eq="CO(NH2)2 + 7 H2O -> 2 NO3- + CO2 + 18 H+ + 16 e-",
            anodic_reactants={"CH4N2O": 1, "H2O": 7},
            anodic_products={"NO3-": 2, "CO2": 1, "H+": 18},
            anodic_charge_lhs=0.0,
            anodic_charge_rhs=-2.0 + 18.0 - 16.0,
            overall_eq="CO(NH2)2 + 4 O2 -> 2 NO3- + CO2 + 2 H+ + H2O",
            overall_reactants={"CH4N2O": 1, "O2": 4},
            overall_products={"NO3-": 2, "CO2": 1, "H+": 2, "H2O": 1},
            overall_charge_lhs=0.0,
            overall_charge_rhs=-2.0 + 2.0,
            delta_h_comb_kj_mol=None,
            delta_g_prime_kj_mol=None,
            notes="Full aerobic nitrification to nitrate (NOD = 127.99 g O2/mol = 2.131 g O2/g urea).",
            cod_basis="NOD",
        ),
    ]

    # Reconcile ecobot_sim/physics.py parameters
    # 1. Chemical reserve constant 14.5 kJ/g COD (physics.py:757)
    init_blood = 6.2
    init_dissolved = 6.5
    init_particulate = 5.0
    init_reservoir_ml = 22.0
    # Note: physics.py:756 uses total_cod = particulate + dissolved + blood_fuel for reserve,
    # whereas line 526 uses blood_fuel + 0.35 * dissolved_cod for electrical stack OCV.
    # Let's check physics.py lines 756-757 vs 526 directly!
    # At line 526: total_cod = self.blood_fuel_g_l + 0.35 * self.dissolved_cod_g_l = 6.2 + 0.35*6.5 = 8.475 g/L
    # Wait: let's check what physics.py:756 actually computes!
    # Line 526 defines local variable `total_cod = self.blood_fuel_g_l + 0.35 * self.dissolved_cod_g_l`
    # and line 757 uses that SAME `total_cod`: `total_cod * (self.reservoir_ml / 1000.0) * 14.5`.
    # Wait: 8.475 * 0.022 * 14.5 = 2.7035 kJ, whereas 17.7 * 0.022 * 14.5 = 5.6463 kJ!
    # Let's record BOTH explicitly so there is zero ambiguity!
    available_cod_g_l = init_blood + 0.35 * init_dissolved  # 8.475 g/L (physics.py:526,756-757)
    gross_cod_g_l = init_particulate + init_dissolved + init_blood  # 17.7 g/L
    reserve_available_kj = round(available_cod_g_l * (init_reservoir_ml / 1000.0) * 14.5, 4)
    reserve_gross_kj = round(gross_cod_g_l * (init_reservoir_ml / 1000.0) * 14.5, 4)

    dg_densities = [
        s["energy_density_dg_kj_per_g_cod"]
        for s in substrates
        if s["cod_basis"] == "cCOD" and s["energy_density_dg_kj_per_g_cod"] is not None
    ]
    dh_densities = [
        s["energy_density_dh_kj_per_g_cod"]
        for s in substrates
        if s["cod_basis"] == "cCOD" and s["energy_density_dh_kj_per_g_cod"] is not None
    ]

    # 2. 48-cell stack architecture (physics.py:233-235, 526-529)
    stack_cells = 48
    ocv_ceiling_v = 4.05
    load_factor = 0.78
    init_stack_v = 2.65
    stack_configs = {}
    for s_cells, p_banks in [(6, 8), (8, 6)]:
        ocv_per_cell = round(ocv_ceiling_v / s_cells, 4)
        loaded_ceiling_v = round(ocv_ceiling_v * load_factor, 4)
        loaded_ceiling_per_cell = round(loaded_ceiling_v / s_cells, 4)
        init_per_cell = round(init_stack_v / s_cells, 4)
        stack_configs[f"{s_cells}S{p_banks}P"] = {
            "series_cells": s_cells,
            "parallel_banks": p_banks,
            "total_cells": s_cells * p_banks,
            "ocv_ceiling_per_cell_v": ocv_per_cell,
            "loaded_ceiling_stack_v": loaded_ceiling_v,
            "loaded_ceiling_per_cell_v": loaded_ceiling_per_cell,
            "nominal_init_per_cell_v": init_per_cell,
            "voltage_efficiency_vs_glucose_pct": round(100.0 * init_per_cell / 1.239, 2),
            "voltage_efficiency_vs_acetate_pct": round(100.0 * init_per_cell / 1.093, 2),
        }

    # 3. Feedstock conductivity & MFCTS R_int reconciliation (physics.py:41-107, 402-403, 529)
    feedstocks = [
        ("food_apple", "Apple Chunks", 19.0, 0.060, 0.14, 4.8),
        ("food_bread", "Bread / Starch", 25.0, 0.035, 0.10, 4.0),
        ("waste_food", "Food Waste Slurry", 22.0, 0.052, 0.18, 7.5),
        ("waste_sludge", "Anaerobic Sludge", 15.0, 0.038, 0.22, 8.8),
        ("waste_urine", "Neat Urine", 11.5, 0.095, 0.03, 14.2),
    ]
    feedstock_reconciliation = []
    for key, label, cod_g_l, kh, indigest, kappa in feedstocks:
        r_int_ohm = round(max(1200.0, 5200.0 / (0.4 + 0.08 * kappa)), 2)
        cond_mult = round(0.68 + 0.03 * kappa, 4)
        chem_energy_kj_l = round(cod_g_l * 14.5, 2)
        feedstock_reconciliation.append({
            "feedstock_key": key,
            "name": label,
            "cod_g_per_l": cod_g_l,
            "chemical_energy_kj_per_l": chem_energy_kj_l,
            "hydrolysis_rate_per_s": kh,
            "indigestible_frac": indigest,
            "conductivity_ms_cm": kappa,
            "mfcts_r_int_ohm": r_int_ohm,
            "stack_conductivity_multiplier": cond_mult,
        })

    # Initial state conductivity (9.2 mS/cm) check
    r_int_init = round(max(1200.0, 5200.0 / (0.4 + 0.08 * 9.2)), 2)

    output = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "constants": {
            "atomic_mass_g_mol": ATOMIC_MASS,
            "faraday_c_mol": FARADAY_C_MOL,
            "gas_constant_j_mol_k": R_GAS_J_MOL_K,
            "temperature_k": TEMP_K,
            "o2_molar_mass_g_mol": M_O2,
            "g_cod_per_electron_eq": G_COD_PER_E_EQ,
            "cathode_o2_ph7_e_prime_v": E_CAT_O2_PH7_V,
        },
        "substrates": substrates,
        "physics_py_reconciliation": {
            "cod_energy_constant_kj_per_g_cod": 14.5,
            "physics_py_line_energy_reserve": "ecobot_sim/physics.py:526,756-757",
            "pure_ccod_dg_range_kj_per_g_cod": [min(dg_densities), max(dg_densities)],
            "pure_ccod_dh_range_kj_per_g_cod": [min(dh_densities), max(dh_densities)],
            "literature_mixed_wastewater_range_kj_per_g_cod": [13.8, 14.7],
            "initial_state_chemical_reserve": {
                "reservoir_ml": init_reservoir_ml,
                "particulate_cod_g_l": init_particulate,
                "dissolved_cod_g_l": init_dissolved,
                "blood_fuel_g_l": init_blood,
                "bioavailable_total_cod_formula_line_526_g_l": available_cod_g_l,
                "bioavailable_chemical_reserve_line_757_kj": reserve_available_kj,
                "gross_all_pools_cod_g_l": gross_cod_g_l,
                "gross_all_pools_reserve_kj": reserve_gross_kj,
            },
            "stack_48_cell_reconciliation": {
                "physics_py_lines": "ecobot_sim/physics.py:233-235,526-529",
                "stack_cells": stack_cells,
                "ocv_ceiling_v": ocv_ceiling_v,
                "load_factor": load_factor,
                "nominal_init_voltage_v": init_stack_v,
                "effective_load_resistor_kohm": 2.4,
                "topologies": stack_configs,
                "recommended_topology": "6S8P",
                "rationale": (
                    "6S8P yields 0.675 V/cell OCV ceiling (consistent with air-cathode MFCs "
                    "having ~0.42-0.56 V/cell activation/mixed-potential loss from 1.09-1.24 V "
                    "thermodynamic EMF) and 0.442 V/cell at nominal 2.65 V operating point "
                    "(above the 0.5*OCV polarity-reversal risk zone)."
                ),
            },
            "mfcts_thermosensor_reconciliation": {
                "physics_py_lines": "ecobot_sim/physics.py:110-124,394-425",
                "thermal_sensitivity_mv_per_deg_c": 1.65,
                "nernstian_slope_estimate_mv_per_deg_c": "0.03-0.30",
                "mechanism": (
                    "The 1.65 mV/degC sensitivity (Greenman et al., 2021, PMID 34722640) exceeds "
                    "pure Nernstian temperature drift (~0.03-0.30 mV/degC) because warmer temperature "
                    "accelerates Arrhenius microbial metabolism and extracellular electron transfer, "
                    "reducing anodic activation overpotential and raising steady-state current across "
                    "the load resistor."
                ),
                "initial_conductivity_ms_cm": 9.2,
                "initial_r_int_ohm": r_int_init,
                "adc_step_mv": 0.0625,
                "gaussian_noise_sigma_mv": 0.26,
                "kalman_q": 0.01,
                "kalman_r": 0.1,
            },
            "feedstocks": feedstock_reconciliation,
        },
    }

    out_path = Path("verification/stoichiometry_cod.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({len(substrates)} reaction pathways, all balanced).")


if __name__ == "__main__":
    main()

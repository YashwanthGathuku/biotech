# E2E Verification Report

- **Timestamp (UTC)**: `2026-12-03T15:04:58Z`
- **Workspace Root**: `C:\Users\Gathu\Projects\BIOTECH`
- **Tier Requested**: `all` (executed: `[1, 2, 3]`)
- **Python**: `3.13.5` (`pypdf`: `True`)
- **Overall Status**: **PASS** (16/16 checks passed)

## Summary

| Check ID | Tier | Name | Status | Duration (s) | Errors |
|---|---:|---|---|---:|---|
| `T1.1_physics_tests` | 1 | ecobot_sim/test_physics.py baseline | **PASS** | 0.285 | — |
| `T1.2_lean_toolchain` | 1 | Lean 4.33.1 toolchain & Lake manifest | **PASS** | 0.001 | — |
| `T1.3_lean_lake_build` | 1 | Lean 4.33.1 lake build | **PASS** | 3.416 | — |
| `T1.4_paper_sections` | 1 | 10 required manuscript sections | **PASS** | 0.012 | — |
| `T1.5_paper_pdf_presence` | 1 | paper/main.pdf presence | **PASS** | 0.000 | — |
| `T1.6_verification_and_bib_presence` | 1 | Bibliography, verification outputs & .licenses presence | **PASS** | 0.011 | — |
| `T2.1_paper_nonempty_sections` | 2 | Non-empty manuscript section bodies | **PASS** | 0.021 | — |
| `T2.2_paper_no_placeholders` | 2 | Zero placeholder tokens in main.tex | **PASS** | 0.010 | — |
| `T2.3_lean_cleanliness` | 2 | Lean zero sorry/admit/custom-axiom scan | **PASS** | 0.055 | — |
| `T2.4_paper_figures` | 2 | \includegraphics figure existence & size | **PASS** | 0.007 | — |
| `T2.5_tex_log_cleanliness` | 2 | TeX build log cleanliness | **PASS** | 0.004 | — |
| `T2.6_pdf_validity` | 2 | Compiled PDF structural validity | **PASS** | 2.112 | — |
| `T3.1_bibliography_and_citations` | 3 | 15 mandatory works & BibTeX citation resolution | **PASS** | 0.020 | — |
| `T3.2_lean_theorem_grounding` | 3 | Lean theorem cross-reference grounding | **PASS** | 0.097 | — |
| `T3.3_chem_clinical_id_grounding` | 3 | ChEMBL, PubChem CID & ClinicalTrials NCT ID grounding | **PASS** | 0.335 | — |
| `T3.4_physics_constants_grounding` | 3 | Quantitative constants grounding (physics.py <-> main.tex) | **PASS** | 0.061 | — |

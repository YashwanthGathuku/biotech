---
name: biotech-verification-workflow
description: >-
  Runbook for verifying the EcoBot-9 digital twin, Lean 4 proofs, bio-database
  scripts, Tectonic LaTeX build, and E2E suite in BIOTECH before release. Use
  before compiling paper/main.pdf, running verification scripts, or pushing.
---

# BIOTECH Verification & Build Workflow

## Execution Order

1. Verify baseline invariance and unit tests (`ecobot_sim/` must remain unmodified):
   `python -m unittest discover -s ecobot_sim -p "test_*.py" -v`
2. Verify Lean 4 formal proofs and standard axiom footprint:
   `cd lean_proofs && lake build && lake env lean BioRobot/AxiomCheck.lean`
3. Run live biochemical, HPA, and structure checks with UTF-8 enforced:
   Set `PYTHONUTF8=1` and `PYTHONIOENCODING=utf-8` when invoking `verification/verify_hpa.py` and `verification/verify_structures.py`. Filter nullable GraphQL records before downstream metadata fetches.
4. Compile `paper/main.tex` with preserved `.log` output for E2E checks:
   `cd paper && tectonic --keep-logs main.tex`
5. Ensure LaTeX E2E compatibility (`verify_suite.py`):
   Escape `&` and `_` inside prose/captions, keep `\texttt{...\_...}` identifiers in Formal Verification restricted strictly to theorems audited in `lean_proofs/VERIFICATION_SUMMARY.md`, avoid raw Markdown backticks or personal local paths, and guard physical constants against `T3.4` regex false positives.
6. Run full E2E verification before any `git commit` or `git push`:
   `uv run --with pypdf python tests_e2e/verify_suite.py --tier all`

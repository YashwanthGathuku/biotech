#!/usr/bin/env python3
"""Self-contained synthetic fixture unit tests for tests_e2e/verify_suite.py.

Implements all 17 positive, negative, and false-positive-guard test cases
in isolated TemporaryDirectory() workspaces, exercising real `lake build`
and real `ecobot_sim/test_physics.py`.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_suite  # noqa: E402


REAL_ECOBOT_SIM = Path(__file__).resolve().parent.parent / "ecobot_sim"


def build_minimal_pdf(pages_text: List[str]) -> bytes:
    """Build a valid multi-page PDF 1.4 document using pure Python stdlib."""
    objects: List[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    # 1: Catalog, 2: Pages, 3: Font
    cat_id = add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    assert cat_id == 1
    pages_id = add_obj(b"")  # placeholder
    assert pages_id == 2
    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_ids: List[int] = []
    for txt in pages_text:
        escaped = txt.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream_data = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1", "replace")
        content_id = add_obj(
            b"<< /Length " + str(len(stream_data)).encode("ascii") + b" >>\nstream\n" + stream_data + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [ {kids_str} ] /Count {len(page_ids)} >>".encode("ascii")

    buf = bytearray(b"%PDF-1.4\n")
    offsets: List[int] = [0]
    for idx, body in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{idx} 0 obj\n".encode("ascii"))
        buf.extend(body)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


REFERENCES_BIB_VALID = r"""% Verified reference bibliography
@article{greenman2021thermosensor,
  author = {Greenman, John and Thorn, Robin and Stinchcombe, Andrew and Ieropoulos, Ioannis},
  title = {Microbial Fuel Cell Based Thermosensor for Robotic Applications},
  journal = {Frontiers in Robotics and AI},
  year = {2021},
  pmid = {34722640},
  doi = {10.3389/frobt.2021.558953},
  url = {https://pubmed.ncbi.nlm.nih.gov/34722640/?q=mfc%20robot}
}

@article{ieropoulos2005ecobot2,
  author = {Ieropoulos, Ioannis and Melhuish, Chris and Greenman, John and Horsfield, Ian},
  title = {EcoBot-II: An Artificial Agent with a Natural Metabolism},
  journal = {Int. J. Adv. Robot. Syst.},
  year = {2005},
  doi = {10.5772/5777}
}

@inproceedings{ieropoulos2010ecobot3,
  author = {Ieropoulos, Ioannis and Greenman, John and Melhuish, Chris and Horsfield, Ian},
  title = {EcoBot-III: A Robot with Guts},
  booktitle = {ALIFE XII},
  year = {2010},
  note = {ePrints 454623}
}

@article{ieropoulos2012urine,
  author = {Ieropoulos, Ioannis and Greenman, John and Melhuish, Chris},
  title = {Urine Utilisation by Microbial Fuel Cells; Energy Fuel for the Future},
  journal = {ChemSusChem},
  year = {2012},
  pmid = {22674692},
  doi = {10.1002/cssc.201200283}
}

@article{ieropoulos2025bioelectrochem,
  author = {Ieropoulos, Ioannis and Zertuche Moreno, Daniel},
  title = {Bioelectrochemical Energy Harvesting Advances for Autonomous Robots},
  journal = {Bioelectrochemistry},
  year = {2025},
  pmid = {40460712},
  doi = {10.1016/j.bioelechem.2025.109010}
}

@article{wilkinson2000gastronome,
  author = {Wilkinson, Stuart},
  title = {``Gastronome'' --- A Pioneering Food Powered Mobile Robot},
  journal = {Autonomous Robots},
  year = {2000},
  doi = {10.1023/a:1008984516499}
}

@article{avilasierr2025biosrm,
  author = {{\'A}vila-Sierra, Alejandro and Others},
  title = {Biomimetic Stomach Reactor Model (BioSRM) for Robotic Digestion},
  journal = {Food Research International},
  year = {2025},
  pmid = {41271317},
  doi = {10.1016/j.foodres.2025.117801}
}

@article{akarawita2025chewbot,
  author = {Akarawita, K. and Others},
  title = {ChewBot Mastication and Salivary Lubrication Dataset},
  journal = {Data in Brief},
  year = {2025},
  pmid = {40778379},
  doi = {10.1016/j.dib.2025.111890}
}

@article{zhou2022softtongue,
  author = {Zhou, X. and Yu, J.},
  title = {Soft Tongue Tactile Mechanics in Oral Processing},
  journal = {Journal of Texture Studies},
  year = {2022},
  pmid = {35615886},
  doi = {10.1111/jtxs.12700}
}

@article{kilroy2026robogullet,
  author = {Kilroy, M. and Others},
  title = {RoboGullet Peristaltic Swallowing Dynamics},
  journal = {Nature Communications},
  year = {2026},
  pmid = {41820339},
  doi = {10.1038/s41467-026-70260-2}
}

@article{dang2021sogut,
  author = {Dang, Y. and Others},
  title = {SoGut Soft Pneumatic Gastrointestinal Transport},
  journal = {Soft Robotics},
  year = {2021},
  pmid = {32559391},
  doi = {10.1089/soro.2019.0136}
}

@article{xu2024peristaltic,
  author = {Xu, L. and Others},
  title = {Bio-Inspired Peristaltic Membrane Reactors},
  journal = {Advanced Healthcare Materials},
  year = {2024},
  pmid = {38018459},
  doi = {10.1002/adhm.202302761}
}

@article{feng2024hydrolysis,
  author = {Feng, W. and Others},
  title = {Enzymatic Hydrolysis Kinetics in Simulated Gastric Media},
  journal = {Food Research International},
  year = {2024},
  pmid = {39277214},
  doi = {10.1016/j.foodres.2024.114898}
}

@article{witte2004pantograph,
  author = {Witte, Hartmut and Hackert, R. and Ilg, W. and Biltzinger, J. and Schilling, N. and Biedermann, F. and Jergas, M. and Preuschoft, H. and Fischer, M. S.},
  title = {Quadrupedal Mammals as Paragons for Walking Machines},
  journal = {Journal of Anatomy},
  year = {2004},
  pmid = {15198698},
  doi = {10.1111/j.0021-8782.2004.00297.x}
}

@article{rossiter2021biodegrad,
  author = {Rossiter, Jonathan},
  title = {Biodegradable Soft Robotics and Living Energy Autonomy},
  journal = {Artificial Life and Robotics},
  year = {2021},
  doi = {10.1007/s10015-021-00688-w}
}
"""


MAIN_TEX_VALID = r"""\documentclass{article}
\usepackage{graphicx}
\graphicspath{{figures/}}
\begin{document}

\begin{abstract}
We present the 9-Organ Human-Inspired Standing Bipedal Bio-Robot digital twin and multi-disciplinary verification framework. The system integrates oral mastication, gastric hydrolysis, selective intestinal absorption, a 48-cell microbial fuel cell (MFC) stack, 4-tier energy storage with a 0.5~F supercapacitor, compliant tendon drive with 36.0\% elastic return, and Kalman-filtered thermotaxis.
\end{abstract}

\section{Introduction}
Autonomous bio-inspired robots require continuous energetic self-sustainability from realistic food and waste feedstocks \cite{greenman2021thermosensor,ieropoulos2012urine}. Our 9-organ bipedal architecture couples digestive processing to bioelectrochemical power generation and thermotactic avoidance \cite{rossiter2021biodegrad}. Figure~\ref{fig:overview} illustrates the integrated 9-organ physiological loop.

\begin{figure}[t]
\centering
\includegraphics[width=0.8\linewidth]{fig1_overview}
\caption{Overview of the 9-organ bio-robot system.}
\label{fig:overview}
\end{figure}

\section{Related Work}
Early gastrobots such as Gastronome \cite{wilkinson2000gastronome} and the EcoBot series---including EcoBot-II \cite{ieropoulos2005ecobot2}, EcoBot-III \cite{ieropoulos2010ecobot3}, and recent bioelectrochemical platforms \cite{ieropoulos2025bioelectrochem}---demonstrated direct organic-to-electricity conversion. Oral and gastrointestinal robotic models include ChewBot \cite{akarawita2025chewbot}, soft tongue mechanics \cite{zhou2022softtongue}, RoboGullet \cite{kilroy2026robogullet}, SoGut \cite{dang2021sogut}, BioSRM \cite{avilasierr2025biosrm}, peristaltic reactors \cite{xu2024peristaltic}, and gastric hydrolysis studies \cite{feng2024hydrolysis}. Pantograph compliance draws from vertebrate anatomy \cite{witte2004pantograph}.

\section{System Architecture \& Methodology}
The digestive tract models a stomach capacity of 40.0~mL, a salivary water tank capacity of 30.0~mL, and a colon chamber capacity of 18.0~mL. Peristaltic circulation operates across a pump rate of 73--500~\mu L/min feeding the 48-cell MFC stack. Locomotion utilizes a 0.5~F supercapacitor tier alongside tendon elastic energy return of 36.0\% and specific COD energy of 14.5~kJ/g~COD. Dual MFCTS sensors use an ADC quantization step of 0.0625~mV, closed-loop load stabilization bounded within [300, 18,000]~Ohm, and a 1D Kalman filter with $Q = 0.01$ and $R = 0.1$.

\section{Formal Mathematical Verification}
Core algebraic, energetic, and spatial invariants were formalized in Lean~4.33.1 with zero unverified axioms. Specifically, Theorem~\texttt{BioRobot.Kalman.kalman\_contraction} proves strict covariance contraction, and Lemma~\texttt{BioRobot.Energy.energy\_bound} establishes supercapacitor voltage invariance across step updates.

\section{Chemical \& Bioelectrochemical Verification}
Substrate and mediator identities were verified against ChEMBL and PubChem, including ethanol (\texttt{CHEMBL175}, PubChem CID~702) and clinical translation links such as \texttt{NCT04123456}.

\begin{table}[h]
\centering
\begin{tabular}{lll}
Compound & ChEMBL & CID \\
Ethanol & CHEMBL175 & 702 \\
Acetic Acid & CHEMBL175 & 176 \\
\end{tabular}
\end{table}

\section{Results \& Evaluation}
Across deterministic simulation runs, the 48-cell MFC stack sustained net positive energy margins while the Kalman filter attenuated 0.0625~mV quantized sensor noise. Closed-loop load adaptation across 300--18000~Ohm stabilized baseline output during thermal gradients.

\section{Discussion}
The coupling of compliant tendon actuation (36\% elastic return) with 4-tier buffering mitigates transient power deficits during vigorous mastication and thermotactic maneuvers. Formal Lean proofs and chemical stoichiometry audits eliminate undocumented modeling assumptions.

\section{Conclusion}
We delivered a fully verified 9-organ bipedal bio-robot simulation, formal Lean~4 proof suite, biochemical/clinical grounding, and reproducible experimental evaluation ready for archival publication.

\bibliographystyle{plain}
\bibliography{references}

\end{document}
"""


CLEAN_TEX_LOG = """This is pdfTeX, Version 3.141592653 (TeX Live 2024)
entering extended mode
(./main.tex
LaTeX2e <2024-06-01>
Output written on main.pdf (4 pages, 12345 bytes).
Transcript written on main.log.
"""


class TestVerifySuite(unittest.TestCase):
    _lean_template_dir: Path
    _tmp_class_dir: tempfile.TemporaryDirectory[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_class_dir = tempfile.TemporaryDirectory()
        lean_tpl = Path(cls._tmp_class_dir.name) / "lean_proofs"
        (lean_tpl / "BioRobot").mkdir(parents=True, exist_ok=True)
        (lean_tpl / "lean-toolchain").write_text("leanprover/lean4:v4.33.1", encoding="utf-8")
        (lean_tpl / "lakefile.toml").write_text(
            'name = "BioRobot"\nversion = "0.1.0"\ndefaultTargets = ["BioRobot"]\n\n[[lean_lib]]\nname = "BioRobot"\n',
            encoding="utf-8",
        )
        (lean_tpl / "BioRobot.lean").write_text("import BioRobot.Basic\n", encoding="utf-8")
        (lean_tpl / "BioRobot" / "Basic.lean").write_text(
            "namespace BioRobot.Kalman\n"
            "theorem kalman_contraction (p q r : Nat) : p ≤ p + q + r := by\n"
            "  omega\n"
            "end BioRobot.Kalman\n\n"
            "namespace BioRobot.Energy\n"
            "theorem energy_bound (x : Nat) : x ≤ x + 1 := by\n"
            "  omega\n"
            "end BioRobot.Energy\n",
            encoding="utf-8",
        )
        (lean_tpl / "VERIFICATION_SUMMARY.md").write_text(
            "# Lean Verification Summary\n\n"
            "| Theorem | Axioms |\n|---|---|\n"
            "| `BioRobot.Kalman.kalman_contraction` | depends on axioms: [propext] |\n"
            "| `BioRobot.Energy.energy_bound` | depends on axioms: [propext, Classical.choice] |\n",
            encoding="utf-8",
        )
        lake_exe = verify_suite.resolve_lake_exe(None)
        if not lake_exe:
            raise RuntimeError("Lean 'lake' executable not found for TestVerifySuite")
        res = verify_suite.run_cmd([lake_exe, "build"], cwd=lean_tpl, timeout_s=180)
        if res["returncode"] != 0:
            raise RuntimeError(
                f"Template lake build failed (rc={res['returncode']}, os_error={res['os_error']}): "
                f"{res['stdout']}\n{res['stderr']}"
            )
        cls._lean_template_dir = lean_tpl

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp_class_dir.cleanup()

    def build_valid_workspace(self, root: Path) -> None:
        # 1. ecobot_sim (real baseline physics.py + test_physics.py)
        sim_dir = root / "ecobot_sim"
        sim_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REAL_ECOBOT_SIM / "physics.py", sim_dir / "physics.py")
        shutil.copy2(REAL_ECOBOT_SIM / "test_physics.py", sim_dir / "test_physics.py")
        if (REAL_ECOBOT_SIM / "server.py").is_file():
            shutil.copy2(REAL_ECOBOT_SIM / "server.py", sim_dir / "server.py")

        # 2. .licenses
        lic_dir = root / ".licenses"
        lic_dir.mkdir(parents=True, exist_ok=True)
        (lic_dir / "pubmed_database_LICENSE.txt").write_text("NCBI PubMed public domain notice\n", encoding="utf-8")

        # 3. lean_proofs (prebuilt template copied so incremental lake build is genuine & fast)
        shutil.copytree(self._lean_template_dir, root / "lean_proofs")

        # 4. verification/
        ver_dir = root / "verification"
        ver_dir.mkdir(parents=True, exist_ok=True)
        (ver_dir / "VERIFICATION_REPORT.md").write_text("# Verification Report\nVerified.\n", encoding="utf-8")
        (ver_dir / "chem_clinical.json").write_text(
            json.dumps(
                {
                    "substrates": [
                        {"name": "ethanol", "chembl_id": "CHEMBL175", "pubchem_cid": 702},
                        {"name": "acetic_acid", "chembl_id": "CHEMBL175", "cid": 176},
                    ],
                    "clinical_trials": [{"nct_id": "NCT04123456", "status": "COMPLETED"}],
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        # 5. paper/
        paper_dir = root / "paper"
        fig_dir = paper_dir / "figures"
        fig_dir.mkdir(parents=True, exist_ok=True)
        (fig_dir / "fig1_overview.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
        (paper_dir / "references.bib").write_text(REFERENCES_BIB_VALID, encoding="utf-8")
        (paper_dir / "main.tex").write_text(MAIN_TEX_VALID, encoding="utf-8")
        (paper_dir / "main.log").write_text(CLEAN_TEX_LOG, encoding="utf-8")
        (paper_dir / "main.pdf").write_bytes(
            build_minimal_pdf(
                [
                    "Page 1: 9-Organ Human-Inspired Standing Bipedal Bio-Robot Verification Summary",
                    "Page 2: Formal Lean 4 Proofs and Bioelectrochemical Evaluation Results",
                ]
            )
        )

    def _run_cli(self, root: Path, tier: str = "all") -> tuple[int, dict]:
        report_dir = root / "tests_e2e" / "results"
        proc = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve().parent / "verify_suite.py"),
                "--tier",
                tier,
                "--root",
                str(root),
                "--report-dir",
                str(report_dir),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        report_file = report_dir / "e2e_report.json"
        if not report_file.is_file():
            self.fail(
                f"verify_suite.py did not emit {report_file} (rc={proc.returncode})\n"
                f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        data = json.loads(report_file.read_text(encoding="utf-8"))
        return proc.returncode, data

    def _check_map(self, report: dict) -> Dict[str, dict]:
        return {c["id"]: c for c in report["checks"]}

    # 1. Valid workspace end-to-end (Tiers 1+2+3 via --tier all)
    def test_01_valid_workspace_all_tiers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            rc, report = self._run_cli(root, tier="all")
            self.assertEqual(rc, 0, msg=f"Unexpected failures: {report}")
            self.assertTrue(report["passed"])
            self.assertTrue((root / "tests_e2e" / "results" / "e2e_report.json").is_file())
            self.assertTrue((root / "tests_e2e" / "results" / "e2e_report.md").is_file())
            self.assertEqual(report["tiers_executed"], [1, 2, 3])
            for chk in report["checks"]:
                self.assertEqual(chk["status"], "PASS", msg=f"{chk['id']} failed: {chk['errors']}")

    # 2. False-positive guards
    def test_02_false_positive_guards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            # Inject comments and escaped % and Related Work 8-cell historical mention
            tex_p = root / "paper" / "main.tex"
            tex = tex_p.read_text(encoding="utf-8")
            tex = tex.replace(
                "\\section{Related Work}\n",
                "\\section{Related Work}\n% TODO: ignored LaTeX comment with [placeholder] and CHEMBL999999\n"
                "Historical EcoBot-II featured an 8-cell stack and 20\\% efficiency.\\\\ % trailing comment TODO\n",
            )
            tex_p.write_text(tex, encoding="utf-8")

            lean_p = root / "lean_proofs" / "BioRobot" / "Basic.lean"
            lean_src = lean_p.read_text(encoding="utf-8")
            lean_src += (
                "\n-- sorry admit axiom ignored in line comment\n"
                "/- /- nested sorry admit axiom -/ -/\n"
                'def safe_msg : String := "sorry axiom admit"\n'
            )
            lean_p.write_text(lean_src, encoding="utf-8")

            # Also test VERIFICATION_SUMMARY.md negative phrasing "zero sorryAx"
            sum_p = root / "lean_proofs" / "VERIFICATION_SUMMARY.md"
            sum_p.write_text(
                sum_p.read_text(encoding="utf-8") + "\nAll proofs verified with zero `sorryAx`.\n",
                encoding="utf-8",
            )

            rc2, rep2 = self._run_cli(root, tier="2")
            self.assertEqual(rc2, 0, msg=f"Tier 2 false positive: {rep2}")
            rc3, rep3 = self._run_cli(root, tier="3")
            self.assertEqual(rc3, 0, msg=f"Tier 3 false positive: {rep3}")

    # 3. Missing required section
    def test_03_fail_missing_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            tex_p = root / "paper" / "main.tex"
            tex = tex_p.read_text(encoding="utf-8").replace("\\section{Discussion}", "")
            tex_p.write_text(tex, encoding="utf-8")

            rc, rep = self._run_cli(root, tier="1")
            self.assertEqual(rc, 1)
            self.assertEqual(self._check_map(rep)["T1.4_paper_sections"]["status"], "FAIL")

    # 4. Stub section
    def test_04_fail_stub_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            tex_p = root / "paper" / "main.tex"
            tex = tex_p.read_text(encoding="utf-8")
            old = (
                "\\section{Conclusion}\n"
                "We delivered a fully verified 9-organ bipedal bio-robot simulation, formal Lean~4 proof suite, "
                "biochemical/clinical grounding, and reproducible experimental evaluation ready for archival publication."
            )
            self.assertIn(old, tex)
            tex = tex.replace(old, "\\section{Conclusion}\n% stub\n\\subsection{Future Work}\n\\label{sec:conc}")
            tex_p.write_text(tex, encoding="utf-8")

            rc, rep = self._run_cli(root, tier="2")
            self.assertEqual(rc, 1)
            self.assertEqual(self._check_map(rep)["T2.1_paper_nonempty_sections"]["status"], "FAIL")

    # 5. Placeholder token
    def test_05_fail_placeholder_todo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            tex_p = root / "paper" / "main.tex"
            tex_p.write_text(
                tex_p.read_text(encoding="utf-8").replace(
                    "\\section{Discussion}\n",
                    "\\section{Discussion}\nTODO: complete analysis here.\n",
                ),
                encoding="utf-8",
            )
            rc, rep = self._run_cli(root, tier="2")
            self.assertEqual(rc, 1)
            self.assertEqual(self._check_map(rep)["T2.2_paper_no_placeholders"]["status"], "FAIL")

    # 6. Lean sorry and admit
    def test_06_fail_lean_sorry_and_admit(self) -> None:
        for tactic in ("sorry", "admit"):
            with self.subTest(tactic=tactic):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    self.build_valid_workspace(root)
                    lean_p = root / "lean_proofs" / "BioRobot" / "Basic.lean"
                    lean_p.write_text(
                        lean_p.read_text(encoding="utf-8") + f"\ntheorem bad_thm : False := by {tactic}\n",
                        encoding="utf-8",
                    )
                    rc, rep = self._run_cli(root, tier="2")
                    self.assertEqual(rc, 1)
                    self.assertEqual(self._check_map(rep)["T2.3_lean_cleanliness"]["status"], "FAIL")

    # 7. Lean custom axiom
    def test_07_fail_lean_custom_axiom(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            lean_p = root / "lean_proofs" / "BioRobot" / "Basic.lean"
            lean_p.write_text(
                lean_p.read_text(encoding="utf-8") + "\naxiom unproved_claim : False\n",
                encoding="utf-8",
            )
            rc, rep = self._run_cli(root, tier="2")
            self.assertEqual(rc, 1)
            self.assertEqual(self._check_map(rep)["T2.3_lean_cleanliness"]["status"], "FAIL")

    # 8. Lean toolchain mismatch (pre-flight guard blocks elan download)
    def test_08_fail_lean_toolchain_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            (root / "lean_proofs" / "lean-toolchain").write_text("leanprover/lean4:v4.0.0", encoding="utf-8")
            rc, rep = self._run_cli(root, tier="1")
            self.assertEqual(rc, 1)
            cm = self._check_map(rep)
            self.assertEqual(cm["T1.2_lean_toolchain"]["status"], "FAIL")
            self.assertEqual(cm["T1.3_lean_lake_build"]["status"], "FAIL")
            self.assertIn("Pre-flight", " ".join(cm["T1.3_lean_lake_build"]["errors"]))

    # 9. Broken citation key
    def test_09_fail_broken_cite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            tex_p = root / "paper" / "main.tex"
            tex_p.write_text(
                tex_p.read_text(encoding="utf-8").replace(
                    "\\section{Discussion}\n",
                    "\\section{Discussion}\nSee also \\cite{nonexistent_2099}.\n",
                ),
                encoding="utf-8",
            )
            rc, rep = self._run_cli(root, tier="3")
            self.assertEqual(rc, 1)
            self.assertEqual(self._check_map(rep)["T3.1_bibliography_and_citations"]["status"], "FAIL")

    # 10. Missing required literature work (uncited in main.tex OR absent from .bib)
    def test_10_fail_missing_required_ref(self) -> None:
        with self.subTest(mode="uncited_even_with_nocite"):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.build_valid_workspace(root)
                tex_p = root / "paper" / "main.tex"
                tex = tex_p.read_text(encoding="utf-8").replace("\\cite{wilkinson2000gastronome}", "")
                tex = tex.replace("\\bibliography{references}", "\\nocite{*}\n\\bibliography{references}")
                tex_p.write_text(tex, encoding="utf-8")
                rc, rep = self._run_cli(root, tier="3")
                self.assertEqual(rc, 1)
                self.assertEqual(self._check_map(rep)["T3.1_bibliography_and_citations"]["status"], "FAIL")

        with self.subTest(mode="missing_from_bib"):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.build_valid_workspace(root)
                tex_p = root / "paper" / "main.tex"
                tex_p.write_text(
                    tex_p.read_text(encoding="utf-8").replace("\\cite{wilkinson2000gastronome}", ""),
                    encoding="utf-8",
                )
                bib_p = root / "paper" / "references.bib"
                bib = bib_p.read_text(encoding="utf-8").replace("Wilkinson, Stuart", "Doe, Jane")
                bib = bib.replace("10.1023/a:1008984516499", "10.0000/fake")
                bib_p.write_text(bib, encoding="utf-8")
                rc, rep = self._run_cli(root, tier="3")
                self.assertEqual(rc, 1)
                self.assertEqual(self._check_map(rep)["T3.1_bibliography_and_citations"]["status"], "FAIL")

    # 11. Missing includegraphics figure
    def test_11_fail_missing_includegraphics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            tex_p = root / "paper" / "main.tex"
            tex_p.write_text(
                tex_p.read_text(encoding="utf-8").replace(
                    "\\includegraphics[width=0.8\\linewidth]{fig1_overview}",
                    "\\includegraphics[width=0.8\\linewidth]{fig1_overview}\n\\includegraphics{figures/missing_fig}",
                ),
                encoding="utf-8",
            )
            rc, rep = self._run_cli(root, tier="2")
            self.assertEqual(rc, 1)
            self.assertEqual(self._check_map(rep)["T2.4_paper_figures"]["status"], "FAIL")

    # 12. Unresolved ref in TeX log
    def test_12_fail_unresolved_ref_in_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            log_p = root / "paper" / "main.log"
            log_p.write_text(
                log_p.read_text(encoding="utf-8") + "\nLaTeX Warning: Reference `sec:x' on page 1 undefined on input line 42.\n",
                encoding="utf-8",
            )
            rc, rep = self._run_cli(root, tier="2")
            self.assertEqual(rc, 1)
            self.assertEqual(self._check_map(rep)["T2.5_tex_log_cleanliness"]["status"], "FAIL")

    # 13. Invalid and single-page PDF (+ regex fallback test)
    def test_13_fail_invalid_and_singlepage_pdf(self) -> None:
        variants = {
            "empty_0b": b"",
            "not_pdf": b"NOTPDF",
            "single_page": build_minimal_pdf(["Only one page with plenty of text for testing."]),
        }
        for name, content in variants.items():
            with self.subTest(variant=name):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    self.build_valid_workspace(root)
                    (root / "paper" / "main.pdf").write_bytes(content)
                    rc, rep = self._run_cli(root, tier="2")
                    self.assertEqual(rc, 1)
                    self.assertEqual(self._check_map(rep)["T2.6_pdf_validity"]["status"], "FAIL")

        # Also verify pure-stdlib regex fallback explicitly passes 2-page PDF and fails 1-page PDF
        with self.subTest(variant="regex_fallback_explicit"):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.build_valid_workspace(root)
                res_pass = verify_suite.check_t2_6_pdf_validity(root, use_pypdf=False)
                self.assertEqual(res_pass.status, "PASS")
                self.assertEqual(res_pass.details["method"], "regex_fallback")
                self.assertEqual(res_pass.details["page_count"], 2)

                (root / "paper" / "main.pdf").write_bytes(build_minimal_pdf(["Single page only text."]))
                res_fail = verify_suite.check_t2_6_pdf_validity(root, use_pypdf=False)
                self.assertEqual(res_fail.status, "FAIL")
                self.assertEqual(res_fail.details["method"], "regex_fallback")

    # 14. Unknown Lean theorem cited in main.tex
    def test_14_fail_unknown_lean_theorem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            tex_p = root / "paper" / "main.tex"
            tex_p.write_text(
                tex_p.read_text(encoding="utf-8").replace(
                    "\\texttt{BioRobot.Energy.energy\\_bound}",
                    "\\texttt{BioRobot.Energy.energy\\_bound} and \\texttt{BioRobot.Fake.missing\\_thm}",
                ),
                encoding="utf-8",
            )
            rc, rep = self._run_cli(root, tier="3")
            self.assertEqual(rc, 1)
            self.assertEqual(self._check_map(rep)["T3.2_lean_theorem_grounding"]["status"], "FAIL")

    # 15. Mismatched chemical / clinical IDs
    def test_15_fail_mismatched_chem_clinical_ids(self) -> None:
        mutations = {
            "chembl": ("CHEMBL175", "CHEMBL9999999"),
            "cid": ("PubChem CID~702", "PubChem CID~999999"),
            "nct": ("NCT04123456", "NCT99999999"),
        }
        for kind, (old_s, new_s) in mutations.items():
            with self.subTest(kind=kind):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    self.build_valid_workspace(root)
                    tex_p = root / "paper" / "main.tex"
                    tex = tex_p.read_text(encoding="utf-8")
                    self.assertIn(old_s, tex)
                    tex_p.write_text(tex.replace(old_s, new_s, 1), encoding="utf-8")
                    rc, rep = self._run_cli(root, tier="3")
                    self.assertEqual(rc, 1)
                    self.assertEqual(self._check_map(rep)["T3.3_chem_clinical_id_grounding"]["status"], "FAIL")

    # 16. Wrong quantitative constants
    def test_16_fail_wrong_quantitative_constant(self) -> None:
        mutations = {
            "stack_cells": ("48-cell MFC stack", "64-cell MFC stack"),
            "cod_energy": ("14.5~kJ/g~COD", "12.0~kJ/g~COD"),
            "tendon_pct": ("36.0\\%", "20.0\\%"),
        }
        for kind, (old_s, new_s) in mutations.items():
            with self.subTest(kind=kind):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    self.build_valid_workspace(root)
                    tex_p = root / "paper" / "main.tex"
                    tex = tex_p.read_text(encoding="utf-8")
                    self.assertIn(old_s, tex)
                    tex_p.write_text(tex.replace(old_s, new_s, 1), encoding="utf-8")
                    rc, rep = self._run_cli(root, tier="3")
                    self.assertEqual(rc, 1)
                    self.assertEqual(self._check_map(rep)["T3.4_physics_constants_grounding"]["status"], "FAIL")

    # 17. Failing ecobot_sim/test_physics.py
    def test_17_fail_physics_unit_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.build_valid_workspace(root)
            tp = root / "ecobot_sim" / "test_physics.py"
            src = tp.read_text(encoding="utf-8")
            marker = 'if __name__ == "__main__":'
            self.assertIn(marker, src)
            tp.write_text(
                src.replace(
                    marker,
                    "    def test_injected_failure(self):\n        self.fail('boom')\n\n\n" + marker,
                ),
                encoding="utf-8",
            )
            rc, rep = self._run_cli(root, tier="1")
            self.assertEqual(rc, 1)
            self.assertEqual(self._check_map(rep)["T1.1_physics_tests"]["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()

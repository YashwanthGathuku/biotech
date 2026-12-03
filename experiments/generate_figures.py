"""Publication-grade figure generator for the 9-Organ Bio-Robot paper (Milestone M1).

Reads simulation CSVs and summary.json from experiments/results/ and constants from
ecobot_sim.physics, enforces TrueType Type-42 font embedding, Okabe-Ito colorblind-safe
styling, programmatic zero-text-overlap verification, and generates:
  - paper/figures/fig1_architecture.pdf/.png
  - paper/figures/fig2_feedstock_kinetics.pdf/.png
  - paper/figures/fig3_mfcts_thermotaxis.pdf/.png
  - paper/figures/fig4_energy_locomotion.pdf/.png
  - paper/figures/fig5_homeostasis.pdf/.png
  - experiments/results/figure_manifest.json
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import gc
import json
import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle
import numpy as np
from PIL import Image

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from ecobot_sim.physics import EcoBotSimulation, FEEDSTOCKS  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parent / "results"
FIGURES_DIR = WORKSPACE_ROOT / "paper" / "figures"

# Okabe-Ito colorblind-safe palette
OI_BLUE = "#0072B2"
OI_VERMILION = "#D55E00"
OI_GREEN = "#009E73"
OI_ORANGE = "#E69F00"
OI_SKY = "#56B4E9"
OI_PURPLE = "#CC79A7"
OI_GOLD_DARK = "#9A7D0A"
OI_SLATE = "#1E293B"
OI_GRAY = "#64748B"

FEEDSTOCK_STYLE: Dict[str, Dict[str, Any]] = {
    "food_apple": {"label": "Apple Chunks", "color": OI_VERMILION, "ls": "-", "marker": "o"},
    "food_bread": {"label": "Bread / Starch", "color": OI_ORANGE, "ls": "--", "marker": "s"},
    "waste_food": {"label": "Food Waste", "color": OI_GREEN, "ls": "-.", "marker": "^"},
    "waste_sludge": {"label": "Anaerobic Sludge", "color": OI_BLUE, "ls": ":", "marker": "D"},
    "waste_urine": {
        "label": "Neat Urine",
        "color": OI_PURPLE,
        "ls": (0, (3, 1, 1, 1)),
        "marker": "v",
    },
    "control_nofeed": {"label": "Basal Control", "color": OI_GRAY, "ls": (0, (1, 1)), "marker": "x"},
}

PUB_RCPARAMS = {
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
    "font.size": 8.5,
    "axes.titlesize": 9.2,
    "axes.titleweight": "bold",
    "axes.labelsize": 8.2,
    "xtick.labelsize": 7.6,
    "ytick.labelsize": 7.6,
    "legend.fontsize": 7.3,
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linestyle": "--",
    "grid.linewidth": 0.5,
    "axes.unicode_minus": False,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.04,
}
plt.rcParams.update(PUB_RCPARAMS)


def assert_no_text_overlaps(fig: plt.Figure, fig_id: str, pad_px: float = 1.5) -> None:
    """Verify zero pairwise overlap among all visible non-empty text bounding boxes."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes: List[Tuple[str, Any]] = []
    for txt in fig.findobj(match=matplotlib.text.Text):
        if not txt.get_visible():
            continue
        content = txt.get_text().strip()
        if not content:
            continue
        # Skip Matplotlib internal invisible offset text if outside axes with empty content
        bbox = txt.get_window_extent(renderer=renderer)
        if bbox.width <= 0.5 or bbox.height <= 0.5:
            continue
        boxes.append((content.replace("\n", " "), bbox))

    overlaps: List[str] = []
    n = len(boxes)
    for i in range(n):
        ti, bi = boxes[i]
        for j in range(i + 1, n):
            tj, bj = boxes[j]
            if (
                bi.x1 + pad_px > bj.x0
                and bj.x1 + pad_px > bi.x0
                and bi.y1 + pad_px > bj.y0
                and bj.y1 + pad_px > bi.y0
            ):
                overlaps.append(
                    f"'{ti}' ({bi.x0:.1f},{bi.y0:.1f},{bi.x1:.1f},{bi.y1:.1f}) <-> "
                    f"'{tj}' ({bj.x0:.1f},{bj.y0:.1f},{bj.x1:.1f},{bj.y1:.1f})"
                )
    if overlaps:
        joined = "\n  ".join(overlaps[:15])
        raise RuntimeError(
            f"[{fig_id}] Detected {len(overlaps)} text overlap(s) with pad={pad_px}px:\n  {joined}"
        )


def save_figure(fig: plt.Figure, fig_id: str) -> Tuple[Path, Path, List[float]]:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    assert_no_text_overlaps(fig, fig_id, pad_px=1.5)
    pdf_path = FIGURES_DIR / f"{fig_id}.pdf"
    png_path = FIGURES_DIR / f"{fig_id}.png"
    fig.savefig(pdf_path, format="pdf")
    fig.savefig(png_path, format="png", dpi=300)
    dims = [round(float(x), 3) for x in fig.get_size_inches()]
    fig.clf()
    plt.close(fig)
    gc.collect()
    # Verify non-zero files and PNG integrity
    if pdf_path.stat().st_size == 0 or png_path.stat().st_size == 0:
        raise RuntimeError(f"Zero-byte output for {fig_id}")
    with Image.open(png_path) as im:
        w, h = im.size
        if w < 1000 or h < 600:
            raise RuntimeError(f"Unexpectedly small PNG {png_path}: {w}x{h}")
    return pdf_path, png_path, dims


def load_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def add_panel_badge(ax: plt.Axes, letter: str, title: str) -> None:
    ax.set_title(f"({letter}) {title}", loc="left", pad=6.0, fontsize=9.0, fontweight="bold")


# ---------------------------------------------------------------------------
# Figure 1: 9-Organ Bipedal Architecture & Control/Energy Loops
# ---------------------------------------------------------------------------
def build_fig1(summary: Dict[str, Any]) -> Dict[str, Any]:
    fig = plt.figure(figsize=(7.16, 5.20))
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.axis("off")

    def draw_box(
        x: float,
        y: float,
        w: float,
        h: float,
        fc: str,
        ec: str,
        title: str,
        body: str = "",
        title_color: str = OI_SLATE,
        lw: float = 0.9,
        title_fs: float = 6.5,
        body_fs: float = 5.5,
    ) -> None:
        patch = FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.004,rounding_size=0.010",
            facecolor=fc,
            edgecolor=ec,
            linewidth=lw,
        )
        ax.add_patch(patch)
        if body:
            ax.text(
                x + w * 0.5,
                y + h * 0.78,
                title,
                ha="center",
                va="center",
                fontsize=title_fs,
                fontweight="bold",
                color=title_color,
            )
            ax.text(
                x + w * 0.5,
                y + h * 0.34,
                body,
                ha="center",
                va="center",
                fontsize=body_fs,
                color=OI_SLATE,
                linespacing=1.18,
            )
        else:
            ax.text(
                x + w * 0.5,
                y + h * 0.5,
                title,
                ha="center",
                va="center",
                fontsize=title_fs,
                fontweight="bold",
                color=title_color,
            )

    def draw_arrow(
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        color: str,
        lw: float = 1.2,
        rad: float = 0.0,
        ls: str = "-",
    ) -> None:
        arr = FancyArrowPatch(
            p0,
            p1,
            arrowstyle="-|>,head_length=4.0,head_width=2.3",
            color=color,
            linewidth=lw,
            linestyle=ls,
            connectionstyle=f"arc3,rad={rad}",
            shrinkA=1.0,
            shrinkB=1.0,
        )
        ax.add_patch(arr)

    # Outer zone containers
    ax.add_patch(
        FancyBboxPatch(
            (0.015, 0.085),
            0.285,
            0.885,
            boxstyle="round,pad=0.005,rounding_size=0.015",
            facecolor="#F8FAFC",
            edgecolor="#CBD5E1",
            linewidth=0.9,
        )
    )
    ax.text(0.1575, 0.948, "(a) 9-Organ Bipedal Cutaway", ha="center", va="center", fontsize=8.4, fontweight="bold", color=OI_SLATE)

    ax.add_patch(
        FancyBboxPatch(
            (0.315, 0.435),
            0.670,
            0.535,
            boxstyle="round,pad=0.005,rounding_size=0.015",
            facecolor="#FFFFFF",
            edgecolor="#CBD5E1",
            linewidth=0.9,
        )
    )
    ax.text(0.650, 0.948, "(b) Digestive Mass, H2O Recycling & 4-Tier Energy Cascade", ha="center", va="center", fontsize=8.4, fontweight="bold", color=OI_SLATE)

    ax.add_patch(
        FancyBboxPatch(
            (0.315, 0.085),
            0.670,
            0.330,
            boxstyle="round,pad=0.005,rounding_size=0.015",
            facecolor="#FFFFFF",
            edgecolor="#CBD5E1",
            linewidth=0.9,
        )
    )
    ax.text(0.650, 0.394, "(c) Organ 9: Closed-Loop MFCTS & Kalman Thermotaxis", ha="center", va="center", fontsize=8.4, fontweight="bold", color=OI_SLATE)

    # --- Left Zone: Bipedal Humanoid Silhouette & 9 Organs ---
    cx = 0.157
    # Head cranium
    ax.add_patch(FancyBboxPatch((cx - 0.036, 0.80), 0.072, 0.095, boxstyle="round,pad=0.004,rounding_size=0.025", fc="#E2E8F0", ec=OI_SLATE, lw=1.0))
    # Torso shell
    ax.add_patch(FancyBboxPatch((cx - 0.056, 0.46), 0.112, 0.31, boxstyle="round,pad=0.005,rounding_size=0.022", fc="#E2E8F0", ec=OI_SLATE, lw=1.0))
    # Neck
    ax.add_patch(Rectangle((cx - 0.014, 0.77), 0.028, 0.035, fc="#E2E8F0", ec=OI_SLATE, lw=0.8))
    # Pelvis
    ax.add_patch(FancyBboxPatch((cx - 0.048, 0.415), 0.096, 0.048, boxstyle="round,pad=0.003,rounding_size=0.015", fc="#CBD5E1", ec=OI_SLATE, lw=0.9))
    # Legs (bipedal stance + feet)
    for sx in (-0.028, 0.028):
        ax.plot([cx + sx, cx + sx * 1.15, cx + sx * 1.05], [0.42, 0.27, 0.145], color=OI_SLATE, lw=3.6, solid_capstyle="round")
        ax.add_patch(FancyBboxPatch((cx + sx * 1.05 - 0.016, 0.130), 0.036, 0.018, boxstyle="round,pad=0.002,rounding_size=0.006", fc=OI_SLATE, ec=OI_SLATE))
    # Arms
    for sx in (-1.0, 1.0):
        ax.plot([cx + sx * 0.056, cx + sx * 0.078, cx + sx * 0.072], [0.74, 0.59, 0.46], color="#475569", lw=2.4, solid_capstyle="round")

    # Internal organs inside silhouette
    # 9: Brain & Brow MFCTS
    ax.add_patch(Circle((cx, 0.865), 0.018, fc="#DBEAFE", ec=OI_BLUE, lw=1.0))
    ax.add_patch(Circle((cx - 0.026, 0.880), 0.006, fc=OI_BLUE, ec=OI_SLATE, lw=0.6))
    ax.add_patch(Circle((cx + 0.026, 0.880), 0.006, fc=OI_VERMILION, ec=OI_SLATE, lw=0.6))
    # 1: Mouth
    ax.add_patch(FancyBboxPatch((cx - 0.020, 0.812), 0.040, 0.022, boxstyle="round,pad=0.002,rounding_size=0.006", fc="#FFEDD5", ec=OI_VERMILION, lw=0.9))
    # 2: Esophagus
    ax.add_patch(Rectangle((cx - 0.006, 0.720), 0.012, 0.092, fc="#FEF3C7", ec=OI_ORANGE, lw=0.8))
    # 3: Stomach (left-shifted J-pouch)
    ax.add_patch(FancyBboxPatch((cx - 0.042, 0.615), 0.042, 0.068, boxstyle="round,pad=0.003,rounding_size=0.018", fc="#DCFCE7", ec=OI_GREEN, lw=0.9))
    # 5: Circulatory pump (upper right chest)
    ax.add_patch(Circle((cx + 0.026, 0.695), 0.016, fc="#FCE7F3", ec=OI_PURPLE, lw=0.9))
    # 6: 48-Cell MFC Stack & Supercap (mid-right torso)
    ax.add_patch(FancyBboxPatch((cx + 0.006, 0.575), 0.040, 0.065, boxstyle="round,pad=0.002,rounding_size=0.008", fc="#FFE4E6", ec=OI_VERMILION, lw=0.9))
    # 4: Small Intestine (lower abdomen)
    ax.add_patch(FancyBboxPatch((cx - 0.036, 0.510), 0.072, 0.052, boxstyle="round,pad=0.002,rounding_size=0.012", fc="#E0F2FE", ec=OI_BLUE, lw=0.9))
    # 8: Colon & Kidneys (pelvic pot + H2O return capillary)
    ax.add_patch(FancyBboxPatch((cx - 0.034, 0.440), 0.068, 0.045, boxstyle="round,pad=0.002,rounding_size=0.010", fc="#E0F2FE", ec=OI_SKY, lw=1.0))
    ax.plot([cx - 0.046, cx - 0.046, cx - 0.022], [0.462, 0.822, 0.822], color=OI_SKY, lw=1.1, ls="--")
    # 7: Elastic Achilles Tendon springs on legs
    ax.plot([cx + 0.034, cx + 0.042, cx + 0.030, cx + 0.040, cx + 0.032], [0.27, 0.24, 0.21, 0.18, 0.155], color=OI_ORANGE, lw=1.3)

    # Numbered callout badges (left and right margins inside box a)
    callouts = [
        ("9 Brain/MFCTS", (cx - 0.026, 0.880), (0.068, 0.900), OI_BLUE),
        ("1 Mouth", (cx - 0.020, 0.822), (0.060, 0.820), OI_VERMILION),
        ("3 Stomach", (cx - 0.042, 0.648), (0.060, 0.665), OI_GREEN),
        ("4 Intestine", (cx - 0.036, 0.535), (0.060, 0.545), OI_BLUE),
        ("8 Colon/H2O", (cx - 0.034, 0.455), (0.064, 0.450), OI_SKY),
        ("2 Esophagus", (cx + 0.006, 0.765), (0.252, 0.785), OI_ORANGE),
        ("5 Circulatory", (cx + 0.042, 0.695), (0.252, 0.695), OI_PURPLE),
        ("6 48-MFC", (cx + 0.046, 0.608), (0.252, 0.595), OI_VERMILION),
        ("7 Tendon 36%", (cx + 0.040, 0.215), (0.252, 0.215), OI_ORANGE),
    ]
    for label, target, pos, col in callouts:
        ax.text(
            pos[0],
            pos[1],
            label,
            ha="center",
            va="center",
            fontsize=6.2,
            fontweight="bold",
            color=OI_SLATE,
            bbox=dict(boxstyle="round,pad=0.22", fc="#FFFFFF", ec=col, lw=0.8),
        )
        edge_x = pos[0] + 0.034 if pos[0] < cx else pos[0] - 0.034
        ax.plot([edge_x, target[0]], [pos[1], target[1]], color=col, lw=0.75)

    ax.text(0.157, 0.105, "0.62 m Rig | Arena 1.8 x 1.2 m", ha="center", va="center", fontsize=6.4, color=OI_GRAY)

    # --- Top-Right Zone (b): Digestive Mass, Water Recycling & 4-Tier Energy ---
    # Row 1: Digestive mass chain
    y_m = 0.795
    h_m = 0.118
    w_m = 0.118
    xs_m = [0.324, 0.457, 0.590, 0.723, 0.856]
    draw_box(xs_m[0], y_m, w_m, h_m, "#FFF7ED", OI_VERMILION, "1. Mouth", "d0: 0.2-9.5 mm\nSwallow<=1.25mm\n0.22 mW")
    draw_box(xs_m[1], y_m, w_m, h_m, "#FFFBEB", OI_ORANGE, "2. Esophagus", "Peristalsis\n0.42 s^-1 (2.4s)\n0.06 mW")
    draw_box(xs_m[2], y_m, w_m, h_m, "#ECFDF5", OI_GREEN, "3. Stomach", "40 mL, pH 5.6-7.6\nHydrolysis k_h*M\n0.02-0.05 mW")
    draw_box(xs_m[3], y_m, w_m, h_m, "#EFF6FF", OI_BLUE, "4. Intestine", "Villi Transfer\n0.25*M_mix*dC\nPassive (0 mW)")
    draw_box(xs_m[4], y_m, w_m, h_m, "#FDF2F8", OI_PURPLE, "5. Circulatory", "73-500 uL/min\nM_mix:[0.88,1.35]\n0.06-0.20 mW")
    for idx in range(4):
        draw_arrow((xs_m[idx] + w_m + 0.002, y_m + h_m * 0.5), (xs_m[idx + 1] - 0.002, y_m + h_m * 0.5), OI_GREEN, lw=1.2)

    # Row 2: Colon & Water Recycling Loop
    y_w = 0.638
    h_w = 0.102
    draw_box(0.345, y_w, 0.225, h_w, "#F0F9FF", OI_SKY, "Salivary Tank (30 mL)", "Init 22 mL; Spray 0.45 mL/s\nwhen moisture < 0.92", title_fs=6.8, body_fs=5.7)
    draw_box(0.620, y_w, 0.265, h_w, "#F0F9FF", OI_SKY, "8. Colon & Kidneys (18 mL)", "H2O +0.08 mL/s (V_res>12)\nAuto-purge >=92% (16.56 mL)", title_fs=6.8, body_fs=5.7)
    draw_arrow((0.649, y_m - 0.003), (0.710, y_w + h_w + 0.003), OI_GREEN, lw=1.0)
    draw_arrow((0.618, y_w + h_w * 0.5), (0.572, y_w + h_w * 0.5), OI_SKY, lw=1.2)
    draw_arrow((0.383, y_w + h_w + 0.003), (0.383, y_m - 0.003), OI_SKY, lw=1.2)

    # Row 3: 4-Tier Energy Cascade
    y_e = 0.455
    h_e = 0.125
    w_e = 0.118
    xs_e = [0.324, 0.457, 0.590, 0.723, 0.856]
    draw_box(xs_e[0], y_e, w_e, h_e, "#ECFDF5", OI_GREEN, "T1: Chem COD", "Stomach + Blood\n14.5 kJ/g COD\nMonod K_s=1.5")
    draw_box(xs_e[1], y_e, w_e, h_e, "#FEF2F2", OI_VERMILION, "T2: 6. 48-MFC", "A_bio:[0.65,1.35]\nV_s = 0.78 V_ocv\n0.68 + 0.03*sig")
    draw_box(xs_e[2], y_e, w_e, h_e, "#FFFBEB", OI_ORANGE, "T3: Glycogen", "Buffer (2.5 J)\n+35% Surplus\n1.8 mW Assist")
    draw_box(xs_e[3], y_e, w_e, h_e, "#EFF6FF", OI_BLUE, "T4: 0.5 F Cap", "ATP [80,2720] mJ\nHyst [1.15,1.50]V\n+65% Surplus")
    draw_box(xs_e[4], y_e, w_e, h_e, "#FFF7ED", OI_VERMILION, "7. Tendon Drive", "Raw 1.85 mW\n-36% Tendon Ret.\n-> 1.184 mW")
    for idx in range(4):
        draw_arrow((xs_e[idx] + w_e + 0.002, y_e + h_e * 0.5), (xs_e[idx + 1] - 0.002, y_e + h_e * 0.5), OI_VERMILION, lw=1.2)
    # Connect Circulatory Blood Fuel -> Tier 1 Chem COD via open corridor (y=0.608)
    ax.plot([0.925, 0.925, 0.383], [y_m - 0.003, 0.608, 0.608], color=OI_PURPLE, lw=1.0, ls="--")
    draw_arrow((0.383, 0.608), (0.383, y_e + h_e + 0.003), OI_PURPLE, lw=1.0, ls="--")

    # --- Bottom-Right Zone (c): Organ 9 Neuro-Thermoregulatory Loop ---
    y_n = 0.220
    h_n = 0.132
    w_n = 0.148
    xs_n = [0.326, 0.496, 0.666, 0.836]
    draw_box(xs_n[0], y_n, w_n, h_n, "#FEF2F2", OI_VERMILION, "Thermal Field", "L/R MFCTS\n25C Amb, t=12/65s\nE=32*u*A*f+1.65dT", title_fs=6.6, body_fs=5.5)
    draw_box(xs_n[1], y_n, w_n, h_n, "#EFF6FF", OI_BLUE, "Closed-Loop R_L", "R_L in [0.3, 18]k\nV_ref = 24.0 mV\nClamp Flow Drift", title_fs=6.6, body_fs=5.5)
    draw_box(xs_n[2], y_n, w_n, h_n, "#F5F3FF", OI_PURPLE, "15-bit ADC + KF", "0.0625mV, s=0.26\nKalman Q=.01, R=.1\n60-pt Slope", title_fs=6.6, body_fs=5.5)
    draw_box(xs_n[3], y_n, w_n, h_n, "#ECFDF5", OI_GREEN, "Thermotaxis", "dV/dt > 0.032\nOR dT > 1.05 C\n2.6s Avoid Turn", title_fs=6.6, body_fs=5.5)
    for idx in range(3):
        draw_arrow((xs_n[idx] + w_n + 0.003, y_n + h_n * 0.5), (xs_n[idx + 1] - 0.003, y_n + h_n * 0.5), OI_BLUE, lw=1.2)

    # Feedback arrow below neuro boxes
    draw_box(0.440, 0.102, 0.420, 0.082, "#F8FAFC", OI_GRAY, "Motor Steering & Spatial Pose Update", "v = 0.085 m/s | Sensor cones +-50 deg, r = 0.06 m | 0.09 mW Brain", title_fs=6.6, body_fs=5.6)
    draw_arrow((0.906, y_n - 0.002), (0.862, 0.142), OI_BLUE, lw=1.0, rad=-0.10)
    draw_arrow((0.438, 0.142), (0.402, y_n - 0.002), OI_BLUE, lw=1.0, rad=-0.10)

    # Bottom Legend Strip
    legend_items = [
        (0.06, "Mass / COD Pathway", OI_GREEN, "-"),
        (0.30, "Recycled H2O Loop", OI_SKY, "-"),
        (0.54, "Bioelectrochemical Power", OI_VERMILION, "-"),
        (0.79, "Thermal / Neural Signal", OI_BLUE, "-"),
    ]
    for lx, ltxt, lcol, lls in legend_items:
        ax.plot([lx, lx + 0.035], [0.038, 0.038], color=lcol, lw=2.0, ls=lls)
        ax.text(lx + 0.043, 0.038, ltxt, ha="left", va="center", fontsize=7.2, color=OI_SLATE)

    pdf_path, png_path, dims = save_figure(fig, "fig1_architecture")
    return {
        "figure_id": "fig1_architecture",
        "pdf_path": "paper/figures/fig1_architecture.pdf",
        "png_path": "paper/figures/fig1_architecture.png",
        "dpi": 300,
        "dimensions_in": dims,
        "source_csvs": ["experiments/results/summary.json"],
        "caption_summary": (
            "System architecture of the 9-organ standing bipedal bio-robot (0.62 m rig) linking "
            "oral mastication, esophageal peristalsis, gastric hydrolysis (40 mL), intestinal absorption, "
            "colon-salivary water recycling (30 mL tank, 92% colon auto-purge), the 4-tier energy cascade "
            "(14.5 kJ/g COD, 48-cell MFC, 2.5 J buffer, 0.5 F supercapacitor, 36% tendon saving), and "
            "closed-loop Kalman-filtered MFCTS thermotaxis."
        ),
        "panels": [
            {
                "panel_id": "a",
                "title": "9-Organ Bipedal Cutaway",
                "variables": ["organs_1_to_9", "tendon_elastic_return_pct", "sensor_offset_m"],
                "units": ["organ_index", "%", "m"],
            },
            {
                "panel_id": "b",
                "title": "Digestive Mass, H2O Recycling & 4-Tier Energy Cascade",
                "variables": ["reservoir_ml", "water_tank_ml", "colon_waste_ml", "cap_voltage_v", "drive_power_mw"],
                "units": ["mL", "mL", "mL", "V", "mW"],
            },
            {
                "panel_id": "c",
                "title": "Organ 9: Closed-Loop MFCTS & Kalman Thermotaxis",
                "variables": ["load_ohm", "filtered_mv", "slope_mv_s", "delta_t_c"],
                "units": ["Ohm", "mV", "mV/s", "degC"],
            },
        ],
    }


# ---------------------------------------------------------------------------
# Figure 2: 5-Feedstock Digestion & Bioelectrochemical Kinetics (Exp 1)
# ---------------------------------------------------------------------------
def build_fig2(summary: Dict[str, Any]) -> Dict[str, Any]:
    ts_rows = load_csv(RESULTS_DIR / "exp1_feedstock_timeseries.csv")
    sum_rows = load_csv(RESULTS_DIR / "exp1_feedstock_summary.csv")
    sum_by_key = {r["feedstock_key"]: r for r in sum_rows}

    ts_by_key: Dict[str, Dict[str, np.ndarray]] = {}
    order = ["food_apple", "food_bread", "waste_food", "waste_sludge", "waste_urine", "control_nofeed"]
    feed_only = ["food_apple", "food_bread", "waste_food", "waste_sludge", "waste_urine"]
    for key in order:
        sub = [r for r in ts_rows if r["feedstock_key"] == key]
        ts_by_key[key] = {
            "t": np.array([float(r["sim_time_s"]) for r in sub]),
            "mouth_mm": np.array([float(r["mouth_particle_mm"]) for r in sub]),
            "part_cod": np.array([float(r["particulate_cod_g_l"]) for r in sub]),
            "blood": np.array([float(r["blood_fuel_g_l"]) for r in sub]),
            "power": np.array([float(r["stack_power_mw"]) for r in sub]),
            "ph": np.array([float(r["stomach_ph"]) for r in sub]),
        }
    del ts_rows

    fig, axes = plt.subplots(3, 2, figsize=(7.16, 6.05), constrained_layout=True)
    fig.get_layout_engine().set(w_pad=0.06, h_pad=0.06, hspace=0.08, wspace=0.08)

    # Panel (a): Oral Comminution (0-10 s)
    ax = axes[0, 0]
    for key in feed_only:
        d = ts_by_key[key]
        st = FEEDSTOCK_STYLE[key]
        t_sw = float(sum_by_key[key]["t_swallow_s"])
        mask = d["t"] <= t_sw + 0.05
        t_v, y_v = d["t"][mask], d["mouth_mm"][mask]
        ax.plot(
            t_v,
            y_v,
            label=st["label"],
            color=st["color"],
            linestyle=st["ls"],
            linewidth=1.5,
            marker=st["marker"],
            markevery=max(1, len(t_v) // 6),
            markersize=3.6,
        )
    ax.axhline(1.25, color=OI_SLATE, linestyle="--", linewidth=0.9)
    ax.text(7.9, 1.55, "Swallow <= 1.25 mm", ha="right", va="bottom", fontsize=6.6, color=OI_SLATE)
    ax.set_xlim(0.0, 8.0)
    ax.set_ylim(0.0, 10.5)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Particle Size (mm)")
    add_panel_badge(ax, "a", "Oral Comminution & Swallow")

    # Panel (b): Gastric Particulate COD Decay (0-150 s)
    ax = axes[0, 1]
    for key in order:
        d = ts_by_key[key]
        st = FEEDSTOCK_STYLE[key]
        mask = d["t"] <= 150.0
        t_v, y_v = d["t"][mask], d["part_cod"][mask]
        ax.plot(
            t_v,
            y_v,
            label=st["label"],
            color=st["color"],
            linestyle=st["ls"],
            linewidth=1.5,
            marker=st["marker"],
            markevery=max(1, len(t_v) // 8),
            markersize=3.4,
        )
    ax.set_xlim(0.0, 150.0)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Particulate COD (g/L)")
    add_panel_badge(ax, "b", "Gastric Particulate Hydrolysis")

    # Panel (c): Blood Fuel Concentration (0-1200 s)
    ax = axes[1, 0]
    for key in order:
        d = ts_by_key[key]
        st = FEEDSTOCK_STYLE[key]
        ax.plot(
            d["t"],
            d["blood"],
            color=st["color"],
            linestyle=st["ls"],
            linewidth=1.4,
            marker=st["marker"],
            markevery=max(1, len(d["t"]) // 8),
            markersize=3.3,
        )
    ax.set_xlim(0.0, 1200.0)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Blood Fuel (g/L)")
    add_panel_badge(ax, "c", "Intestinal Absorption & Fuel")

    # Panel (d): 48-Cell MFC Stack Power (0-1200 s)
    ax = axes[1, 1]
    for key in order:
        d = ts_by_key[key]
        st = FEEDSTOCK_STYLE[key]
        ax.plot(
            d["t"],
            d["power"],
            color=st["color"],
            linestyle=st["ls"],
            linewidth=1.4,
            marker=st["marker"],
            markevery=max(1, len(d["t"]) // 8),
            markersize=3.3,
        )
    ax.set_xlim(0.0, 1200.0)
    ax.set_ylim(0.0, 3.0)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("MFC Stack Power (mW)")
    add_panel_badge(ax, "d", "48-Cell MFC Stack Output")

    # Panel (e): Marginal Energy & Digested COD Paired Horizontal Bars
    ax = axes[2, 0]
    rev_feeds = list(reversed(feed_only))
    y_pos = np.arange(len(rev_feeds)) * 1.25
    h_bar = 0.40
    bars_e = ax.barh(
        y_pos + 0.30,
        [float(sum_by_key[k]["marginal_energy_mj"]) for k in rev_feeds],
        height=h_bar,
        color=OI_VERMILION,
        alpha=0.88,
        label="Energy (mJ)",
    )
    bars_c = ax.barh(
        y_pos - 0.30,
        [float(sum_by_key[k]["marginal_digested_mg_cod"]) for k in rev_feeds],
        height=h_bar,
        color=OI_BLUE,
        alpha=0.88,
        label="COD (mg)",
    )
    for b in bars_e:
        v = b.get_width()
        ax.text(v + 5.0, b.get_y() + b.get_height() * 0.5, f"{v:.0f}", va="center", ha="left", fontsize=5.6, color=OI_VERMILION)
    for b in bars_c:
        v = b.get_width()
        ax.text(v + 5.0, b.get_y() + b.get_height() * 0.5, f"{v:.0f}", va="center", ha="left", fontsize=5.6, color=OI_BLUE)
    ax.set_yticks(y_pos)
    ax.set_yticklabels([FEEDSTOCK_STYLE[k]["label"] for k in rev_feeds], fontsize=7.0)
    ax.set_xlim(0.0, 440.0)
    ax.set_xlabel("Net Gain Over Basal Control")
    ax.legend(loc="lower right", frameon=True, framealpha=0.92, fontsize=6.5)
    add_panel_badge(ax, "e", "Marginal Yield (10 mL Bolus)")

    # Panel (f): Gastric pH Dynamics (0-1200 s)
    ax = axes[2, 1]
    for key in order:
        d = ts_by_key[key]
        st = FEEDSTOCK_STYLE[key]
        ax.plot(
            d["t"],
            d["ph"],
            color=st["color"],
            linestyle=st["ls"],
            linewidth=1.4,
            marker=st["marker"],
            markevery=max(1, len(d["t"]) // 8),
            markersize=3.2,
        )
    ax.set_xlim(0.0, 1200.0)
    ax.set_ylim(6.60, 6.94)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Gastric pH")
    ax.text(1180.0, 6.615, "Buffered inside [5.6, 7.6]", ha="right", va="bottom", fontsize=6.9, color=OI_SLATE)
    add_panel_badge(ax, "f", "Gastric pH & Conductivity Shift")

    handles, labels = axes[0, 1].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="outside upper center",
        ncol=6,
        frameon=False,
        fontsize=7.3,
        columnspacing=1.0,
        handlelength=1.8,
    )

    save_figure(fig, "fig2_feedstock_kinetics")
    return {
        "figure_id": "fig2_feedstock_kinetics",
        "pdf_path": "paper/figures/fig2_feedstock_kinetics.pdf",
        "png_path": "paper/figures/fig2_feedstock_kinetics.png",
        "dpi": 300,
        "dimensions_in": [7.16, 6.05],
        "source_csvs": [
            "experiments/results/exp1_feedstock_timeseries.csv",
            "experiments/results/exp1_feedstock_summary.csv",
        ],
        "caption_summary": (
            "Comparative 1,200 s digestion and bioelectrochemical performance of 10 mL boluses across "
            "five feedstocks plus no-feed basal control, capturing oral chewing cutoffs (0.1-5.9 s), "
            "gastric hydrolysis rates, blood-fuel absorption, MFC stack peak/mean power, marginal "
            "COD/energy yields, and buffered pH trajectories."
        ),
        "panels": [
            {"panel_id": "a", "title": "Oral Comminution & Swallow", "variables": ["mouth_particle_mm"], "units": ["mm"]},
            {"panel_id": "b", "title": "Gastric Particulate Hydrolysis", "variables": ["particulate_cod_g_l"], "units": ["g/L"]},
            {"panel_id": "c", "title": "Intestinal Absorption & Fuel", "variables": ["blood_fuel_g_l"], "units": ["g/L"]},
            {"panel_id": "d", "title": "48-Cell MFC Stack Output", "variables": ["stack_power_mw"], "units": ["mW"]},
            {"panel_id": "e", "title": "Marginal Yield (10 mL Bolus)", "variables": ["marginal_energy_mj", "marginal_digested_mg_cod"], "units": ["mJ", "mg"]},
            {"panel_id": "f", "title": "Gastric pH & Conductivity Shift", "variables": ["stomach_ph"], "units": ["pH"]},
        ],
    }


# ---------------------------------------------------------------------------
# Figure 3: MFCTS Thermotaxis & 1D Kalman Denoising (Exp 2 + Exp 3)
# ---------------------------------------------------------------------------
def build_fig3(summary: Dict[str, Any]) -> Dict[str, Any]:
    traj_rows = load_csv(RESULTS_DIR / "exp2_thermotaxis_trajectories.csv")
    step_rows = load_csv(RESULTS_DIR / "exp2_stepped_stabilizer.csv")
    kal_rows = load_csv(RESULTS_DIR / "exp3_kalman_timeseries.csv")
    kal_sum_rows = load_csv(RESULTS_DIR / "exp3_kalman_summary.csv")

    fig, axes = plt.subplots(2, 2, figsize=(7.16, 5.05), constrained_layout=True)
    fig.get_layout_engine().set(w_pad=0.08, h_pad=0.06, hspace=0.08, wspace=0.08)

    # Panel (a): 2D Arena Thermotaxis Trajectory (gradual_approach)
    ax = axes[0, 0]
    gx = np.linspace(0.0, EcoBotSimulation.ARENA_WIDTH_M, 90)
    gy = np.linspace(0.0, EcoBotSimulation.ARENA_HEIGHT_M, 60)
    XX, YY = np.meshgrid(gx, gy)
    hx, hy, htemp = 1.36, 0.62, 74.0
    dist2 = (XX - hx) ** 2 + (YY - hy) ** 2
    TT = 25.0 + np.minimum(18.0, (htemp - 25.0) * 0.06 / (dist2 + 0.018))
    im = ax.contourf(
        XX,
        YY,
        TT,
        levels=np.linspace(25.0, 43.0, 19),
        cmap="YlOrRd",
        alpha=0.55,
        extend="both",
    )
    cbar = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03)
    cbar.set_label("T_loc (C)", fontsize=7.2)
    cbar.ax.tick_params(labelsize=6.8)

    # Wall margin dashed box (0.12 m)
    ax.add_patch(
        Rectangle((0.12, 0.12), 1.8 - 0.24, 1.2 - 0.24, fill=False, edgecolor=OI_GRAY, linestyle="--", linewidth=0.8)
    )

    g_cl = [r for r in traj_rows if r["scenario"] == "gradual_approach" and r["mode"] == "closed_loop"]
    g_ol = [r for r in traj_rows if r["scenario"] == "gradual_approach" and r["mode"] == "open_loop"]
    ax.plot([float(r["x"]) for r in g_cl], [float(r["y"]) for r in g_cl], color=OI_BLUE, linewidth=1.7, label="Closed-loop")
    ax.plot([float(r["x"]) for r in g_ol], [float(r["y"]) for r in g_ol], color=OI_PURPLE, linestyle="--", linewidth=1.4, label="Open-loop")

    # Heat source star and start point
    ax.scatter([hx], [hy], marker="*", s=95, color=OI_VERMILION, edgecolors=OI_SLATE, linewidths=0.5, zorder=5)
    ax.scatter([0.50], [0.60], marker="o", s=26, color=OI_GREEN, edgecolors=OI_SLATE, zorder=5)

    # Trigger point & +-50 deg sensor cones for closed_loop
    trig_rows = [r for r in g_cl if r["triggered"] == "1"]
    if trig_rows:
        tr = trig_rows[0]
        tx, ty, th = float(tr["x"]), float(tr["y"]), float(tr["heading_rad"])
        ax.scatter([tx], [ty], marker="^", s=36, color=OI_ORANGE, edgecolors=OI_SLATE, zorder=6)
        for sign in (1.0, -1.0):
            ang = th + sign * EcoBotSimulation.SENSOR_HALF_ANGLE_RAD
            sx = tx + EcoBotSimulation.SENSOR_OFFSET_M * math.cos(ang)
            sy = ty + EcoBotSimulation.SENSOR_OFFSET_M * math.sin(ang)
            ax.plot([tx, sx], [ty, sy], color=OI_SLATE, lw=1.1, zorder=6)
        ax.annotate(
            f"Slope trig\nt={float(tr['sim_time_s']):.1f}s",
            xy=(tx, ty),
            xytext=(tx + 0.16, ty - 0.25),
            fontsize=6.4,
            ha="center",
            color=OI_SLATE,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec=OI_ORANGE, lw=0.6, alpha=0.92),
            arrowprops=dict(arrowstyle="->", color=OI_ORANGE, lw=0.8),
        )

    ax.text(hx, hy + 0.12, "74 C", fontsize=6.8, fontweight="bold", ha="center", color=OI_VERMILION)
    ax.set_xlim(0.0, 1.8)
    ax.set_ylim(0.0, 1.2)
    ax.set_xlabel("Arena X (m)")
    ax.set_ylabel("Arena Y (m)")
    ax.legend(loc="lower left", frameon=True, framealpha=0.9, fontsize=6.8)
    add_panel_badge(ax, "a", "2D Arena Thermotaxis (74 C)")

    # Panel (b): Stepped Pump Stabilization (0-100 s, heat at t=60 s)
    ax = axes[0, 1]
    s_cl = [r for r in step_rows if r["mode"] == "closed_loop"]
    s_ol = [r for r in step_rows if r["mode"] == "open_loop"]
    t_cl = np.array([float(r["sim_time_s"]) for r in s_cl])
    v_cl = np.array([float(r["filtered_mv"]) for r in s_cl])
    rl_cl = np.array([float(r["load_ohm"]) / 1000.0 for r in s_cl])
    temp_cl = np.array([float(r["temp_c"]) for r in s_cl])
    t_ol = np.array([float(r["sim_time_s"]) for r in s_ol])
    v_ol = np.array([float(r["filtered_mv"]) for r in s_ol])
    rl_ol = np.array([float(r["load_ohm"]) / 1000.0 for r in s_ol])

    bands = [(0, 12, "73"), (12, 24, "120"), (24, 36, "250"), (36, 48, "380"), (48, 60, "500")]
    for idx, (t0, t1, lbl) in enumerate(bands):
        if idx % 2 == 1:
            ax.axvspan(t0, t1, color="#F1F5F9", alpha=0.8, zorder=0)
        ax.text(0.5 * (t0 + t1), 46.5, lbl, ha="center", va="top", fontsize=6.4, color=OI_GRAY)
    ax.axvspan(60.0, 100.0, color="#FEF2F2", alpha=0.65, zorder=0)
    ax.text(80.0, 46.5, "85 C Heat", ha="center", va="top", fontsize=6.5, color=OI_VERMILION)

    ax.plot(t_cl, v_cl, color=OI_BLUE, linewidth=1.6, label="Closed-loop")
    ax.plot(t_ol, v_ol, color=OI_VERMILION, linestyle="--", linewidth=1.4, label="Open-loop")
    ax.axhline(24.0, color=OI_SLATE, linestyle=":", linewidth=1.0, label="Ref 24.0 mV")
    ax.set_xlim(0.0, 100.0)
    ax.set_ylim(17.5, 48.0)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Filtered MFCTS (mV)")
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, 0.87), frameon=True, framealpha=0.92, fontsize=6.7)
    add_panel_badge(ax, "b", "Pump Sweep & Stabilization")

    # Panel (c): Adaptive Load Resistance R_L & Sensor Temperature
    ax = axes[1, 0]
    ax.plot(t_cl, rl_cl, color=OI_BLUE, linewidth=1.6, label="R_L Closed (kOhm)")
    ax.plot(t_ol, rl_ol, color=OI_GRAY, linestyle="--", linewidth=1.2, label="R_L Open (10 kOhm)")
    ax.set_xlim(0.0, 100.0)
    ax.set_ylim(0.0, 20.0)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Load Resistance R_L (kOhm)", color=OI_BLUE)
    ax.tick_params(axis="y", labelcolor=OI_BLUE)

    ax2 = ax.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.plot(t_cl, temp_cl, color=OI_VERMILION, linestyle="-.", linewidth=1.4, label="T_L (degC)")
    ax2.set_ylabel("MFCTS Temp (C)", color=OI_VERMILION)
    ax2.tick_params(axis="y", labelcolor=OI_VERMILION)
    ax2.set_ylim(23.0, 46.0)
    ax2.set_yticks([25, 30, 35, 40, 45])

    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="center left", frameon=True, framealpha=0.92, fontsize=6.6)
    add_panel_badge(ax, "c", "Adaptive R_L & Thermal Rise")

    # Panel (d): 1D Kalman Filter Denoising (Exp 3: thermal_tau12s)
    ax = axes[1, 1]
    ksub = [r for r in kal_rows if r["profile"] == "thermal_tau12s"]
    kt = np.array([float(r["sim_time_s"]) for r in ksub])
    ax.plot(kt, [float(r["raw_mv"]) for r in ksub], color=OI_SKY, alpha=0.80, linewidth=0.9, label="Raw 15-bit ADC")
    ax.plot(kt, [float(r["filtered_mv"]) for r in ksub], color=OI_BLUE, linewidth=1.5, label="Kalman (Q=0.01,R=0.1)")
    ax.plot(kt, [float(r["true_mv"]) for r in ksub], color=OI_SLATE, linestyle="--", linewidth=1.1, label="True Signal")

    ks_map = {r["profile"]: r for r in kal_sum_rows}
    tau_row = ks_map["thermal_tau12s"]
    std_row = ks_map["steady_24mv"]
    ax.text(
        29.2,
        24.6,
        f"Steady RMSE: -{float(std_row['rmse_reduction_pct']):.1f}%\n"
        f"Thermal RMSE: -{float(tau_row['rmse_reduction_pct']):.1f}%\n"
        f"False trig: {float(std_row['raw_false_trig_pct']):.1f}% -> {float(std_row['filt_false_trig_pct']):.1f}%",
        ha="right",
        va="bottom",
        fontsize=6.6,
        color=OI_SLATE,
        bbox=dict(boxstyle="round,pad=0.25", fc="#F8FAFC", ec=OI_BLUE, lw=0.7),
    )
    ax.set_xlim(0.0, 30.0)
    ax.set_ylim(23.2, 33.5)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("MFCTS Voltage (mV)")
    ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=6.6)
    add_panel_badge(ax, "d", "Kalman Denoising (20-Seed)")

    del traj_rows, step_rows, kal_rows, kal_sum_rows
    save_figure(fig, "fig3_mfcts_thermotaxis")
    return {
        "figure_id": "fig3_mfcts_thermotaxis",
        "pdf_path": "paper/figures/fig3_mfcts_thermotaxis.pdf",
        "png_path": "paper/figures/fig3_mfcts_thermotaxis.png",
        "dpi": 300,
        "dimensions_in": [7.16, 5.05],
        "source_csvs": [
            "experiments/results/exp2_thermotaxis_trajectories.csv",
            "experiments/results/exp2_stepped_stabilizer.csv",
            "experiments/results/exp3_kalman_timeseries.csv",
            "experiments/results/exp3_kalman_summary.csv",
        ],
        "caption_summary": (
            "Closed-loop MFCTS thermotaxis and 1D Kalman denoising: (a) 2D arena avoidance triggered by "
            "dV/dt > 0.032 mV/s 1.4 s ahead of Delta-T > 1.05 C; (b)-(c) active R_L regulation clamping "
            "baseline drift across 73-500 uL/min and 85 C disturbance near 24.0 mV vs open-loop 44.6 mV; "
            "(d) 20-seed Kalman denoising reducing RMSE by 46.7-61.6%."
        ),
        "panels": [
            {"panel_id": "a", "title": "2D Arena Thermotaxis (74 C)", "variables": ["x", "y", "left_temp_c"], "units": ["m", "m", "degC"]},
            {"panel_id": "b", "title": "Pump Sweep & Stabilization", "variables": ["filtered_mv", "pump_rate_ul_min"], "units": ["mV", "uL/min"]},
            {"panel_id": "c", "title": "Adaptive R_L & Thermal Rise", "variables": ["load_ohm", "temp_c"], "units": ["kOhm", "degC"]},
            {"panel_id": "d", "title": "Kalman Denoising (20-Seed)", "variables": ["raw_mv", "filtered_mv", "true_mv"], "units": ["mV", "mV", "mV"]},
        ],
    }


# ---------------------------------------------------------------------------
# Figure 4: 4-Tier Energy Storage & 36% Elastic Tendon Savings (Exp 4)
# ---------------------------------------------------------------------------
def build_fig4(summary: Dict[str, Any]) -> Dict[str, Any]:
    ts_rows = load_csv(RESULTS_DIR / "exp4_energy_timeseries.csv")
    org_rows = load_csv(RESULTS_DIR / "exp4_organ_power.csv")

    fig, axes = plt.subplots(2, 2, figsize=(7.16, 4.85), constrained_layout=True)
    fig.get_layout_engine().set(w_pad=0.07, h_pad=0.06, hspace=0.08, wspace=0.08)

    d36 = [r for r in ts_rows if float(r["tendon_pct"]) == 36.0]
    d0 = [r for r in ts_rows if float(r["tendon_pct"]) == 0.0]
    t36 = np.array([float(r["sim_time_s"]) for r in d36])
    t0 = np.array([float(r["sim_time_s"]) for r in d0])

    # Panel (a): Tier 4 Supercapacitor Voltage
    ax = axes[0, 0]
    ax.axhspan(1.15, 1.50, color="#FEF3C7", alpha=0.75, zorder=0, label="Hysteresis [1.15, 1.50] V")
    ax.axhline(1.15, color=OI_VERMILION, linestyle=":", linewidth=0.9)
    ax.axhline(1.50, color=OI_GREEN, linestyle=":", linewidth=0.9)
    ax.axvline(650.0, color=OI_GRAY, linestyle="--", linewidth=0.9)
    ax.plot(t36, [float(r["cap_voltage_v"]) for r in d36], color=OI_BLUE, linewidth=1.6, label="36% Elastic Tendon")
    ax.plot(t0, [float(r["cap_voltage_v"]) for r in d0], color=OI_VERMILION, linestyle="--", linewidth=1.4, label="0% Rigid Baseline")
    ax.text(665.0, 1.78, "Refeed 15 mL\nt=650s", fontsize=6.6, va="top", ha="left", color=OI_SLATE)
    ax.set_xlim(0.0, 1500.0)
    ax.set_ylim(1.02, 1.92)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Supercapacitor V_cap (V)")
    ax.legend(loc="upper right", frameon=True, framealpha=0.92, fontsize=6.5)
    add_panel_badge(ax, "a", "Tier 4 Supercapacitor & Hysteresis")

    # Panel (b): Tier 3 Buffer SoC
    ax = axes[0, 1]
    ax.axhline(5.0, color=OI_VERMILION, linestyle=":", linewidth=1.0, label="Assist Floor (5%)")
    ax.axvline(650.0, color=OI_GRAY, linestyle="--", linewidth=0.9)
    ax.plot(t36, [float(r["buffer_soc_pct"]) for r in d36], color=OI_BLUE, linewidth=1.6, label="36% Elastic")
    ax.plot(t0, [float(r["buffer_soc_pct"]) for r in d0], color=OI_VERMILION, linestyle="--", linewidth=1.4, label="0% Rigid")
    e36 = summary["exp4_energy_tendon"]["endurance"]["tendon_36pct"]
    e0 = summary["exp4_energy_tendon"]["endurance"]["tendon_0pct"]
    ax.text(
        1460.0,
        13.5,
        f"Tier 3 Assist Onset:\nRigid: {e0['tier3_assist_start_s']:.1f} s\nElastic: {e36['tier3_assist_start_s']:.1f} s",
        ha="right",
        va="center",
        fontsize=6.6,
        color=OI_SLATE,
        bbox=dict(boxstyle="round,pad=0.22", fc="#F8FAFC", ec=OI_GRAY, lw=0.6),
    )
    ax.set_xlim(0.0, 1500.0)
    ax.set_ylim(0.0, 27.5)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Tier 3 Buffer SoC (%)")
    ax.legend(loc="upper right", frameon=True, framealpha=0.92, fontsize=6.6)
    add_panel_badge(ax, "b", "Tier 3 Buffer Trickle-Assist")

    # Panel (c): Organ-by-Organ Active Power Budget (mW)
    ax = axes[1, 0]
    org_order = ["stomach", "esophagus", "circulatory", "brain", "mouth", "drive"]
    labels_org = ["Stomach", "Esophagus", "Circulatory", "Brain", "Mouth", "Locomotion\nDrive"]
    o36 = {r["organ"]: float(r["active_power_mw"]) for r in org_rows if float(r["tendon_pct"]) == 36.0}
    o0 = {r["organ"]: float(r["active_power_mw"]) for r in org_rows if float(r["tendon_pct"]) == 0.0}
    y_pos = np.arange(len(org_order)) * 1.35
    h_bar = 0.42
    b36 = ax.barh(y_pos + 0.32, [o36[o] for o in org_order], height=h_bar, color=OI_BLUE, label="36% Elastic Active")
    b0 = ax.barh(y_pos - 0.32, [o0[o] for o in org_order], height=h_bar, color=OI_VERMILION, label="0% Rigid Active")
    for b in b36:
        w = b.get_width()
        ax.text(w + 0.03, b.get_y() + b.get_height() * 0.5, f"{w:.3f}", va="center", ha="left", fontsize=5.6, color=OI_BLUE)
    for b in b0:
        w = b.get_width()
        ax.text(w + 0.03, b.get_y() + b.get_height() * 0.5, f"{w:.3f}", va="center", ha="left", fontsize=5.6, color=OI_VERMILION)
    ax.text(1.55, 2.0, "-0.666 mW\n(-36.0% Drive)", ha="center", va="center", fontsize=6.6, fontweight="bold", color=OI_BLUE, bbox=dict(boxstyle="round,pad=0.22", fc="#EFF6FF", ec=OI_BLUE, lw=0.7))
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels_org, fontsize=6.8)
    ax.set_xlim(0.0, 2.25)
    ax.set_xlabel("Active Organ Power (mW)")
    ax.legend(loc="lower right", frameon=True, framealpha=0.92, fontsize=6.6)
    add_panel_badge(ax, "c", "Organ Active Power Budget")

    # Panel (d): Cumulative Distance & Autonomous Uptime
    ax = axes[1, 1]
    ax.plot(t36, [float(r["distance_m"]) for r in d36], color=OI_BLUE, linewidth=1.6, label=f"36% Elastic ({e36['autonomous_uptime_pct']:.1f}% uptime)")
    ax.plot(t0, [float(r["distance_m"]) for r in d0], color=OI_VERMILION, linestyle="--", linewidth=1.4, label=f"0% Rigid ({e0['autonomous_uptime_pct']:.1f}% uptime)")
    gain_dist = 100.0 * (e36["total_distance_m"] - e0["total_distance_m"]) / e0["total_distance_m"]
    ax.text(
        1460.0,
        12.0,
        f"Distance: {e36['total_distance_m']:.1f} vs {e0['total_distance_m']:.1f} m\n(+{gain_dist:.1f}% range)",
        ha="right",
        va="bottom",
        fontsize=6.7,
        color=OI_SLATE,
        bbox=dict(boxstyle="round,pad=0.22", fc="#F8FAFC", ec=OI_GREEN, lw=0.7),
    )
    ax.set_xlim(0.0, 1500.0)
    ax.set_ylim(0.0, 105.0)
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Cumulative Distance (m)")
    ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=6.6)
    add_panel_badge(ax, "d", "Autonomous Range & Uptime")

    del ts_rows, org_rows
    save_figure(fig, "fig4_energy_locomotion")
    return {
        "figure_id": "fig4_energy_locomotion",
        "pdf_path": "paper/figures/fig4_energy_locomotion.pdf",
        "png_path": "paper/figures/fig4_energy_locomotion.png",
        "dpi": 300,
        "dimensions_in": [7.16, 4.85],
        "source_csvs": [
            "experiments/results/exp4_energy_timeseries.csv",
            "experiments/results/exp4_organ_power.csv",
        ],
        "caption_summary": (
            "Four-tier energy cascade and 36% elastic tendon return under low-fuel start and delayed "
            "15 mL bread refeed (t=650 s): elastic tendons delay first brownout from 538.7 s to 1,278.8 s, "
            "cut active drive draw from 1.850 to 1.184 mW (-36.0%), and raise autonomous uptime from "
            "54.6% to 85.2% (+59.4% distance)."
        ),
        "panels": [
            {"panel_id": "a", "title": "Tier 4 Supercapacitor & Hysteresis", "variables": ["cap_voltage_v"], "units": ["V"]},
            {"panel_id": "b", "title": "Tier 3 Buffer Trickle-Assist", "variables": ["buffer_soc_pct"], "units": ["%"]},
            {"panel_id": "c", "title": "Organ Active Power Budget", "variables": ["active_power_mw"], "units": ["mW"]},
            {"panel_id": "d", "title": "Autonomous Range & Uptime", "variables": ["distance_m", "active_walking_s"], "units": ["m", "s"]},
        ],
    }


# ---------------------------------------------------------------------------
# Figure 5: 5-Hour Multi-Feed Homeostasis & Water/Colon Autonomy (Exp 5)
# ---------------------------------------------------------------------------
def build_fig5(summary: Dict[str, Any]) -> Dict[str, Any]:
    rows = load_csv(RESULTS_DIR / "exp5_homeostasis_timeseries.csv")
    t_h = np.array([float(r["sim_time_s"]) / 3600.0 for r in rows])
    res_ml = np.array([float(r["reservoir_ml"]) for r in rows])
    tot_cod = np.array([float(r["total_cod_g_l"]) for r in rows])
    colon_ml = np.array([float(r["colon_waste_ml"]) for r in rows])
    water_ml = np.array([float(r["water_tank_ml"]) for r in rows])
    recyc_ml = np.array([float(r["water_recycled_ml"]) for r in rows])
    bio_act = np.array([float(r["biofilm_activity"]) for r in rows])
    cap_v = np.array([float(r["cap_voltage_v"]) for r in rows])
    del rows

    fig, axes = plt.subplots(2, 2, figsize=(7.16, 4.95), constrained_layout=True)
    fig.get_layout_engine().set(w_pad=0.07, h_pad=0.06, hspace=0.08, wspace=0.08)

    def shade_phases(ax: plt.Axes) -> None:
        ax.axvspan(2.5, 3.5, color="#F1F5F9", alpha=0.95, zorder=0)
        ax.axvline(2.5, color=OI_GRAY, linestyle=":", linewidth=0.8)
        ax.axvline(3.5, color=OI_GRAY, linestyle=":", linewidth=0.8)

    # Panel (a): Gastric Volume & Total COD
    ax = axes[0, 0]
    shade_phases(ax)
    ax.plot(t_h, res_ml, color=OI_GREEN, linewidth=1.4, label="Gastric Vol (mL)")
    ax.axhline(40.0, color=OI_SLATE, linestyle="--", linewidth=0.8, label="Cap 40 mL")
    ax.set_xlim(0.0, 5.0)
    ax.set_ylim(20.0, 45.2)
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Stomach Volume (mL)", color=OI_GREEN)
    ax.tick_params(axis="y", labelcolor=OI_GREEN)

    ax2 = ax.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.plot(t_h, tot_cod, color=OI_VERMILION, linewidth=1.3, label="Total COD (g/L)")
    ax2.set_ylabel("Total COD (g/L)", color=OI_VERMILION)
    ax2.tick_params(axis="y", labelcolor=OI_VERMILION)
    ax2.set_ylim(0.0, 26.0)
    ax.text(3.0, 43.8, "1h Fast", ha="center", va="top", fontsize=6.5, color=OI_GRAY)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower left", frameon=True, framealpha=0.92, fontsize=6.4)
    add_panel_badge(ax, "a", "Gastric Volume & COD Homeostasis")

    # Panel (b): Colon Sludge Sawtooth & Natural Auto-Purge
    ax = axes[0, 1]
    shade_phases(ax)
    ax.plot(t_h, colon_ml, color=OI_BLUE, linewidth=1.5, label="Colon Sludge (mL)")
    ax.axhline(16.56, color=OI_VERMILION, linestyle="--", linewidth=0.9, label="92% Auto-Purge (16.56 mL)")
    purges = summary["exp5_homeostasis"]["purge_events"]
    if purges:
        pt_h = purges[0]["sim_time_s"] / 3600.0
        ax.scatter([pt_h], [16.56], color=OI_VERMILION, s=34, zorder=5)
        ax.text(pt_h - 0.12, 11.8, f"Auto-purge\nt={pt_h:.2f} h", fontsize=6.5, color=OI_VERMILION, ha="right", va="top")
    ax.set_xlim(0.0, 5.0)
    ax.set_ylim(0.0, 19.5)
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Colon Sludge (mL)")
    ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=6.6)
    add_panel_badge(ax, "b", "Colon Sludge & Auto-Purge")

    # Panel (c): Water Tank & Cumulative Recycling
    ax = axes[1, 0]
    shade_phases(ax)
    ax.plot(t_h, water_ml, color=OI_SKY, linewidth=1.4, label="Water Tank (mL)")
    ax.axhline(30.0, color=OI_SLATE, linestyle=":", linewidth=0.8, label="Tank Cap 30 mL")
    ax.set_xlim(0.0, 5.0)
    ax.set_ylim(18.0, 32.5)
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Water Tank (mL)", color=OI_BLUE)
    ax.tick_params(axis="y", labelcolor=OI_BLUE)

    ax2 = ax.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.plot(t_h, recyc_ml, color=OI_GREEN, linestyle="-.", linewidth=1.4, label="Recycled H2O (mL)")
    ax2.set_ylabel("Cumulative Recycled (mL)", color=OI_GREEN)
    ax2.tick_params(axis="y", labelcolor=OI_GREEN)
    ax2.set_ylim(0.0, 260.0)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower right", frameon=True, framealpha=0.92, fontsize=6.4)
    add_panel_badge(ax, "c", "Salivary Tank & Water Recovery")

    # Panel (d): Biofilm Activity & Supercapacitor Voltage
    ax = axes[1, 1]
    shade_phases(ax)
    ax.plot(t_h, bio_act, color=OI_PURPLE, linewidth=1.5, label="Biofilm A_bio")
    ax.axhline(1.35, color=OI_PURPLE, linestyle=":", linewidth=0.8)
    ax.axhline(0.65, color=OI_PURPLE, linestyle=":", linewidth=0.8)
    ax.set_xlim(0.0, 5.0)
    ax.set_ylim(0.55, 1.48)
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Biofilm Activity A_bio", color=OI_PURPLE)
    ax.tick_params(axis="y", labelcolor=OI_PURPLE)

    ax2 = ax.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.plot(t_h, cap_v, color=OI_ORANGE, linewidth=1.4, label="V_cap (V)")
    ax2.axhline(1.15, color=OI_VERMILION, linestyle="--", linewidth=0.8, label="Stall 1.15 V")
    ax2.set_ylabel("Supercap Voltage (V)", color=OI_ORANGE)
    ax2.tick_params(axis="y", labelcolor=OI_ORANGE)
    ax2.set_ylim(0.95, 3.60)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="lower left", frameon=True, framealpha=0.92, fontsize=6.3)
    add_panel_badge(ax, "d", "Biofilm Adaptation & V_cap Stability")

    save_figure(fig, "fig5_homeostasis")
    return {
        "figure_id": "fig5_homeostasis",
        "pdf_path": "paper/figures/fig5_homeostasis.pdf",
        "png_path": "paper/figures/fig5_homeostasis.png",
        "dpi": 300,
        "dimensions_in": [7.16, 4.95],
        "source_csvs": ["experiments/results/exp5_homeostasis_timeseries.csv"],
        "caption_summary": (
            "Five-hour (18,000 s, dt=2.5 s) multi-feed homeostasis across 2.5 h food-waste feeding, "
            "1.0 h fasting, and 1.5 h anaerobic-sludge feeding: natural colon auto-purge triggers at "
            "16.56 mL (t=7,890 s), colon-salivary recycling recovers 229.6 mL water, biofilm activity "
            "adapts smoothly in [0.65, 1.35], and supercapacitor voltage stays above 1.61 V (100% uptime)."
        ),
        "panels": [
            {"panel_id": "a", "title": "Gastric Volume & COD Homeostasis", "variables": ["reservoir_ml", "total_cod_g_l"], "units": ["mL", "g/L"]},
            {"panel_id": "b", "title": "Colon Sludge & Auto-Purge", "variables": ["colon_waste_ml"], "units": ["mL"]},
            {"panel_id": "c", "title": "Salivary Tank & Water Recovery", "variables": ["water_tank_ml", "water_recycled_ml"], "units": ["mL", "mL"]},
            {"panel_id": "d", "title": "Biofilm Adaptation & V_cap Stability", "variables": ["biofilm_activity", "cap_voltage_v"], "units": ["dimensionless", "V"]},
        ],
    }


def main() -> None:
    with (RESULTS_DIR / "summary.json").open("r", encoding="utf-8") as f:
        summary = json.load(f)

    entries = [
        build_fig1(summary),
        build_fig2(summary),
        build_fig3(summary),
        build_fig4(summary),
        build_fig5(summary),
    ]

    manifest = {
        "schema_version": "1.0",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated_by": "experiments/generate_figures.py",
        "style": {
            "palette": "Okabe-Ito",
            "pdf_fonttype": 42,
            "ps_fonttype": 42,
            "png_dpi": 300,
            "overlap_check_passed": True,
        },
        "figures": entries,
    }
    manifest_path = RESULTS_DIR / "figure_manifest.json"
    with manifest_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"Generated 5 PDF+PNG figures in {FIGURES_DIR} and wrote {manifest_path}")


if __name__ == "__main__":
    main()

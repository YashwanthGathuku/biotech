"""Deterministic simulation experiment runner for the 9-Organ Bio-Robot (Milestone M1).

Imports EcoBotSimulation, FEEDSTOCKS, and KalmanFilter1D directly from the read-only
ecobot_sim.physics module and executes Experiments 1-5, exporting harmonized CSVs and
summary.json into experiments/results/.
"""

from __future__ import annotations

from collections import deque
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
import random
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional

import numpy as np

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from ecobot_sim.physics import EcoBotSimulation, FEEDSTOCKS, KalmanFilter1D  # noqa: E402

RESULTS_DIR = Path(__file__).resolve().parent / "results"
SEED = 42
SEEDS_EXP3 = list(range(42, 62))


def pin_rng(seed: int = SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)


def stats_summary(values: List[float]) -> Dict[str, float]:
    arr = np.asarray(values, dtype=float)
    return {
        "mean": round(float(np.mean(arr)), 6),
        "std": round(float(np.std(arr, ddof=0)), 6),
        "min": round(float(np.min(arr)), 6),
        "max": round(float(np.max(arr)), 6),
        "end": round(float(arr[-1]), 6),
    }


def write_csv(path: Path, fieldnames: List[str], rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run_unit_tests() -> Dict[str, Any]:
    cmd = [sys.executable, str(WORKSPACE_ROOT / "ecobot_sim" / "test_physics.py")]
    proc = subprocess.run(
        cmd,
        cwd=str(WORKSPACE_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    m = re.search(r"Ran\s+(\d+)\s+test", combined)
    tests_run = int(m.group(1)) if m else 0
    return {
        "command": f"{Path(sys.executable).name} ecobot_sim/test_physics.py",
        "exit_code": int(proc.returncode),
        "tests_run": tests_run,
        "ok": proc.returncode == 0 and tests_run == 4,
    }


def run_exp1_feedstocks() -> Dict[str, Any]:
    """Exp 1: 5-Feedstock comparative digestion & bioelectrochemical energetics (1200 s)."""
    arms = [
        "control_nofeed",
        "food_apple",
        "food_bread",
        "waste_food",
        "waste_sludge",
        "waste_urine",
    ]
    ts_fields = [
        "feedstock_key",
        "sim_time_s",
        "mouth_active",
        "esophagus_active",
        "mouth_particle_mm",
        "mouth_moisture",
        "esophagus_pos",
        "reservoir_ml",
        "particulate_cod_g_l",
        "dissolved_cod_g_l",
        "blood_fuel_g_l",
        "intestine_flux_mg_s",
        "stomach_ph",
        "conductivity_ms_cm",
        "stack_voltage_v",
        "stack_power_mw",
        "biofilm_activity",
        "water_tank_ml",
        "water_recycled_ml",
        "colon_waste_ml",
        "total_digested_mg_cod",
        "total_energy_mj",
    ]
    summary_fields = [
        "feedstock_key",
        "name",
        "category",
        "is_solid",
        "cod_g_per_l",
        "t_swallow_s",
        "t_stomach_s",
        "total_digested_mg_cod",
        "marginal_digested_mg_cod",
        "total_energy_mj",
        "marginal_energy_mj",
        "stack_power_max_mw",
        "stack_power_mean_mw",
        "stack_power_end_mw",
        "stomach_ph_min",
        "stomach_ph_max",
        "water_recycled_ml",
        "colon_waste_ml_end",
    ]

    ts_rows: List[Dict[str, Any]] = []
    arm_data: Dict[str, Dict[str, Any]] = {}

    dt_real = 0.1
    n_steps = 12000  # 1200.0 s at dt=0.1 s

    def make_ts_row(key: str, sim: EcoBotSimulation) -> Dict[str, Any]:
        return {
            "feedstock_key": key,
            "sim_time_s": round(sim.sim_time_s, 4),
            "mouth_active": int(sim.mouth_active),
            "esophagus_active": int(sim.esophagus_active),
            "mouth_particle_mm": round(sim.mouth_particle_mm, 6),
            "mouth_moisture": round(sim.mouth_moisture, 6),
            "esophagus_pos": round(sim.esophagus_pos, 6),
            "reservoir_ml": round(sim.reservoir_ml, 6),
            "particulate_cod_g_l": round(sim.particulate_cod_g_l, 6),
            "dissolved_cod_g_l": round(sim.dissolved_cod_g_l, 6),
            "blood_fuel_g_l": round(sim.blood_fuel_g_l, 6),
            "intestine_flux_mg_s": round(sim.intestine_flux_mg_s, 6),
            "stomach_ph": round(sim.stomach_ph, 6),
            "conductivity_ms_cm": round(sim.conductivity_ms_cm, 6),
            "stack_voltage_v": round(sim.stack_voltage_v, 6),
            "stack_power_mw": round(sim.stack_power_mw, 6),
            "biofilm_activity": round(sim.biofilm_activity, 6),
            "water_tank_ml": round(sim.water_tank_ml, 6),
            "water_recycled_ml": round(sim.water_recycled_ml, 6),
            "colon_waste_ml": round(sim.colon_waste_ml, 6),
            "total_digested_mg_cod": round(sim.total_digested_mg_cod, 6),
            "total_energy_mj": round(sim.total_energy_mj, 6),
        }

    for key in arms:
        pin_rng(SEED)
        sim = EcoBotSimulation(seed=SEED)
        sim.items = []
        sim.speed_multiplier = 1.0
        if key != "control_nofeed":
            sim.feed_mouth(key, amount_ml=10.0)

        bio_start = sim.biofilm_activity
        t_swallow_s: Optional[float] = None
        t_stomach_s: Optional[float] = None

        power_trace: List[float] = []
        volt_trace: List[float] = []
        ph_trace: List[float] = []
        flux_trace: List[float] = []
        bio_trace: List[float] = [bio_start]
        water_trace: List[float] = [sim.water_tank_ml]

        # Record t=0.0 initial state (including initial mouth_particle_mm)
        ts_rows.append(make_ts_row(key, sim))

        prev_mouth = sim.mouth_active
        prev_esoph = sim.esophagus_active

        for step_idx in range(1, n_steps + 1):
            sim.step(dt_real)
            t_cur = round(sim.sim_time_s, 4)

            if prev_mouth and not sim.mouth_active and t_swallow_s is None:
                t_swallow_s = t_cur
            if prev_esoph and not sim.esophagus_active and t_stomach_s is None:
                t_stomach_s = t_cur

            prev_mouth = sim.mouth_active
            prev_esoph = sim.esophagus_active

            power_trace.append(sim.stack_power_mw)
            volt_trace.append(sim.stack_voltage_v)
            ph_trace.append(sim.stomach_ph)
            flux_trace.append(sim.intestine_flux_mg_s)
            bio_trace.append(sim.biofilm_activity)
            water_trace.append(sim.water_tank_ml)

            if step_idx <= 200 or step_idx % 10 == 0:
                ts_rows.append(make_ts_row(key, sim))

        arm_data[key] = {
            "t_swallow_s": t_swallow_s,
            "t_stomach_s": t_stomach_s,
            "total_digested_mg_cod": round(sim.total_digested_mg_cod, 6),
            "total_energy_mj": round(sim.total_energy_mj, 6),
            "stack_power_mw": stats_summary(power_trace),
            "stack_voltage_v": stats_summary(volt_trace),
            "stomach_ph": stats_summary(ph_trace),
            "intestine_flux_mg_s": {
                "mean": round(float(np.mean(flux_trace)), 6),
                "max": round(float(np.max(flux_trace)), 6),
            },
            "biofilm_activity": {
                "start": round(bio_start, 6),
                "max": round(float(np.max(bio_trace)), 6),
                "end": round(sim.biofilm_activity, 6),
            },
            "colon_waste_ml_end": round(sim.colon_waste_ml, 6),
            "water_tank_ml": {
                "min": round(float(np.min(water_trace)), 6),
                "end": round(sim.water_tank_ml, 6),
            },
            "water_recycled_ml": round(sim.water_recycled_ml, 6),
        }

    ctrl_dig = arm_data["control_nofeed"]["total_digested_mg_cod"]
    ctrl_eng = arm_data["control_nofeed"]["total_energy_mj"]

    summary_rows: List[Dict[str, Any]] = []
    for key in arms:
        d = arm_data[key]
        d["marginal_digested_mg_cod"] = round(d["total_digested_mg_cod"] - ctrl_dig, 6)
        d["marginal_energy_mj"] = round(d["total_energy_mj"] - ctrl_eng, 6)

        if key == "control_nofeed":
            name = "No-Feed Basal Control"
            category = "Control"
            is_solid = False
            cod_g_l = 0.0
        else:
            spec = FEEDSTOCKS[key]
            name = spec.name
            category = spec.category
            is_solid = spec.is_solid
            cod_g_l = spec.cod_g_per_l

        summary_rows.append(
            {
                "feedstock_key": key,
                "name": name,
                "category": category,
                "is_solid": is_solid,
                "cod_g_per_l": cod_g_l,
                "t_swallow_s": "" if d["t_swallow_s"] is None else d["t_swallow_s"],
                "t_stomach_s": "" if d["t_stomach_s"] is None else d["t_stomach_s"],
                "total_digested_mg_cod": d["total_digested_mg_cod"],
                "marginal_digested_mg_cod": d["marginal_digested_mg_cod"],
                "total_energy_mj": d["total_energy_mj"],
                "marginal_energy_mj": d["marginal_energy_mj"],
                "stack_power_max_mw": d["stack_power_mw"]["max"],
                "stack_power_mean_mw": d["stack_power_mw"]["mean"],
                "stack_power_end_mw": d["stack_power_mw"]["end"],
                "stomach_ph_min": d["stomach_ph"]["min"],
                "stomach_ph_max": d["stomach_ph"]["max"],
                "water_recycled_ml": d["water_recycled_ml"],
                "colon_waste_ml_end": d["colon_waste_ml_end"],
            }
        )

    write_csv(RESULTS_DIR / "exp1_feedstock_timeseries.csv", ts_fields, ts_rows)
    write_csv(RESULTS_DIR / "exp1_feedstock_summary.csv", summary_fields, summary_rows)
    return arm_data


def run_exp2_mfcts() -> Dict[str, Any]:
    """Exp 2: MFCTS pump-rate sweep, stepped stabilizer, and spatial thermotaxis."""
    sweep_fields = [
        "mode",
        "pump_rate_ul_min",
        "sim_time_s",
        "temp_c",
        "right_temp_c",
        "raw_mv",
        "filtered_mv",
        "load_ohm",
        "slope_mv_s",
        "triggered",
    ]
    pump_rates = [73.0, 120.0, 200.0, 300.0, 400.0, 500.0]

    sweep_rows: List[Dict[str, Any]] = []
    sweep_summary: Dict[str, Dict[str, Any]] = {"closed_loop": {}, "open_loop": {}}

    for mode in ("closed_loop", "open_loop"):
        is_closed = mode == "closed_loop"
        for pump in pump_rates:
            pin_rng(SEED)
            sim = EcoBotSimulation(seed=SEED)
            sim.items = []
            sim.speed_multiplier = 1.0
            sim.blood_fuel_g_l = 12.0
            sim.biofilm_activity = 1.20
            sim.closed_loop_stabilizer = is_closed
            sim.pump_rate_ul_min = pump

            amb_filt_tail: List[float] = []
            amb_rl_tail: List[float] = []
            # Phase A: 0-60 s ambient 25 C
            for step_idx in range(1, 601):
                sim.blood_fuel_g_l = 12.0
                sim.biofilm_activity = 1.20
                sim.step(0.1)
                if step_idx > 500:
                    amb_filt_tail.append(sim.mfcts_left.filtered_mv)
                    amb_rl_tail.append(sim.mfcts_left.load_ohm)
                if step_idx % 5 == 0:
                    sweep_rows.append(
                        {
                            "mode": mode,
                            "pump_rate_ul_min": pump,
                            "sim_time_s": round(sim.sim_time_s, 3),
                            "temp_c": round(sim.mfcts_left.temp_c, 6),
                            "right_temp_c": round(sim.mfcts_right.temp_c, 6),
                            "raw_mv": round(sim.mfcts_left.raw_mv, 6),
                            "filtered_mv": round(sim.mfcts_left.filtered_mv, 6),
                            "load_ohm": round(sim.mfcts_left.load_ohm, 4),
                            "slope_mv_s": round(sim.mfcts_left.slope_mv_s, 6),
                            "triggered": int(sim.mfcts_left.triggered),
                        }
                    )

            # Phase B: 60-120 s thermal stimulus at fixed sensor distance (0.60, 0.60) vs (0.74, 0.62)
            sim.add_heat_source(0.74, 0.62, temp_c=85.0)
            heat_peak_mv = -1e9
            heat_trig_time: Optional[float] = None
            for step_idx in range(601, 1201):
                sim.x, sim.y, sim.heading = 0.60, 0.60, 0.0
                sim.blood_fuel_g_l = 12.0
                sim.biofilm_activity = 1.20
                sim.step(0.1)
                heat_peak_mv = max(heat_peak_mv, sim.mfcts_left.filtered_mv)
                if heat_trig_time is None and sim.mfcts_left.triggered:
                    heat_trig_time = round(sim.sim_time_s - 60.0, 4)
                if step_idx % 5 == 0 or step_idx <= 630:
                    sweep_rows.append(
                        {
                            "mode": mode,
                            "pump_rate_ul_min": pump,
                            "sim_time_s": round(sim.sim_time_s, 3),
                            "temp_c": round(sim.mfcts_left.temp_c, 6),
                            "right_temp_c": round(sim.mfcts_right.temp_c, 6),
                            "raw_mv": round(sim.mfcts_left.raw_mv, 6),
                            "filtered_mv": round(sim.mfcts_left.filtered_mv, 6),
                            "load_ohm": round(sim.mfcts_left.load_ohm, 4),
                            "slope_mv_s": round(sim.mfcts_left.slope_mv_s, 6),
                            "triggered": int(sim.mfcts_left.triggered),
                        }
                    )

            sweep_summary[mode][str(int(pump))] = {
                "ambient_filtered_mv_mean": round(float(np.mean(amb_filt_tail)), 6),
                "ambient_filtered_mv_std": round(float(np.std(amb_filt_tail)), 6),
                "ambient_load_ohm_mean": round(float(np.mean(amb_rl_tail)), 4),
                "heat_peak_filtered_mv": round(float(heat_peak_mv), 6),
                "heat_end_filtered_mv": round(float(sim.mfcts_left.filtered_mv), 6),
                "heat_end_temp_c": round(float(sim.mfcts_left.temp_c), 6),
                "heat_end_load_ohm": round(float(sim.mfcts_left.load_ohm), 4),
                "heat_trigger_latency_s": heat_trig_time,
            }

    write_csv(RESULTS_DIR / "exp2_pump_sweep.csv", sweep_fields, sweep_rows)

    # Continuous stepped pump stabilizer trace: [73, 120, 250, 380, 500] uL/min over 0-100 s
    # Steps at 0, 12, 24, 36, 48 s; thermal stimulus applied at t=60 s.
    stepped_rows: List[Dict[str, Any]] = []
    stepped_summary: Dict[str, Any] = {}
    schedule = [(0.0, 73.0), (12.0, 120.0), (24.0, 250.0), (36.0, 380.0), (48.0, 500.0)]

    def pump_for_t(t: float) -> float:
        rate = schedule[0][1]
        for t0, r in schedule:
            if t >= t0:
                rate = r
        return rate

    for mode in ("closed_loop", "open_loop"):
        is_closed = mode == "closed_loop"
        pin_rng(SEED)
        sim = EcoBotSimulation(seed=SEED)
        sim.items = []
        sim.speed_multiplier = 1.0
        sim.blood_fuel_g_l = 12.0
        sim.biofilm_activity = 1.20
        sim.closed_loop_stabilizer = is_closed

        ambient_vals: List[float] = []
        heat_vals: List[float] = []
        heat_added = False
        for step_idx in range(1, 1001):
            t_pre = (step_idx - 1) * 0.1
            sim.pump_rate_ul_min = pump_for_t(t_pre)
            sim.x, sim.y, sim.heading = 0.60, 0.60, 0.0
            sim.blood_fuel_g_l = 12.0
            sim.biofilm_activity = 1.20
            if t_pre >= 60.0 and not heat_added:
                sim.add_heat_source(0.74, 0.62, temp_c=85.0)
                heat_added = True
            sim.step(0.1)
            if sim.sim_time_s <= 60.0:
                ambient_vals.append(sim.mfcts_left.filtered_mv)
            else:
                heat_vals.append(sim.mfcts_left.filtered_mv)
            stepped_rows.append(
                {
                    "mode": mode,
                    "pump_rate_ul_min": sim.pump_rate_ul_min,
                    "sim_time_s": round(sim.sim_time_s, 3),
                    "temp_c": round(sim.mfcts_left.temp_c, 6),
                    "right_temp_c": round(sim.mfcts_right.temp_c, 6),
                    "raw_mv": round(sim.mfcts_left.raw_mv, 6),
                    "filtered_mv": round(sim.mfcts_left.filtered_mv, 6),
                    "load_ohm": round(sim.mfcts_left.load_ohm, 4),
                    "slope_mv_s": round(sim.mfcts_left.slope_mv_s, 6),
                    "triggered": int(sim.mfcts_left.triggered),
                }
            )
        stepped_summary[mode] = {
            "ambient_filtered_mv_mean": round(float(np.mean(ambient_vals)), 6),
            "ambient_filtered_mv_std": round(float(np.std(ambient_vals)), 6),
            "ambient_filtered_mv_span": round(float(np.max(ambient_vals) - np.min(ambient_vals)), 6),
            "heat_filtered_mv_max": round(float(np.max(heat_vals)), 6),
            "heat_filtered_mv_end": round(float(heat_vals[-1]), 6),
            "end_load_ohm": round(float(sim.mfcts_left.load_ohm), 4),
        }

    write_csv(RESULTS_DIR / "exp2_stepped_stabilizer.csv", sweep_fields, stepped_rows)

    # Exp 2b: Spatial thermotaxis trajectories
    traj_fields = [
        "scenario",
        "mode",
        "sim_time_s",
        "x",
        "y",
        "heading_rad",
        "behavior_state",
        "linear_vel",
        "angular_vel",
        "left_temp_c",
        "right_temp_c",
        "left_raw_mv",
        "right_raw_mv",
        "left_filtered_mv",
        "right_filtered_mv",
        "left_slope_mv_s",
        "right_slope_mv_s",
        "left_load_ohm",
        "right_load_ohm",
        "left_triggered",
        "right_triggered",
        "triggered",
    ]
    traj_rows: List[Dict[str, Any]] = []

    def run_traj(
        scenario: str,
        mode: str,
        seed: int,
        x0: float,
        y0: float,
        h0: float,
        heat_x: float,
        heat_y: float,
        heat_temp_c: float,
        speed_mult: float,
        n_steps: int,
        record_csv: bool = True,
    ) -> Dict[str, Any]:
        pin_rng(seed)
        sim = EcoBotSimulation(seed=seed)
        sim.items = []
        sim.x = x0
        sim.y = y0
        sim.heading = h0
        sim.speed_multiplier = speed_mult
        sim.closed_loop_stabilizer = mode == "closed_loop"
        sim.add_heat_source(heat_x, heat_y, temp_c=heat_temp_c)

        t_slope_trig: Optional[float] = None
        delta_t_at_slope_trig: Optional[float] = None
        t_deltat_trig: Optional[float] = None
        t_first_trig: Optional[float] = None
        min_dist_to_heat = math.hypot(sim.x - heat_x, sim.y - heat_y)

        for _ in range(n_steps):
            sim.step(0.1)
            t_cur = round(sim.sim_time_s, 4)
            max_dt = max(sim.mfcts_left.temp_c, sim.mfcts_right.temp_c) - sim.AMBIENT_TEMP_C
            max_slope = max(sim.mfcts_left.slope_mv_s, sim.mfcts_right.slope_mv_s)
            any_trig = sim.mfcts_left.triggered or sim.mfcts_right.triggered

            if t_slope_trig is None and max_slope > 0.032:
                t_slope_trig = t_cur
                delta_t_at_slope_trig = round(max_dt, 6)
            if t_deltat_trig is None and max_dt > 1.05:
                t_deltat_trig = t_cur
            if t_first_trig is None and any_trig:
                t_first_trig = t_cur

            dist = math.hypot(sim.x - heat_x, sim.y - heat_y)
            min_dist_to_heat = min(min_dist_to_heat, dist)

            if record_csv:
                traj_rows.append(
                    {
                        "scenario": scenario,
                        "mode": mode,
                        "sim_time_s": t_cur,
                        "x": round(sim.x, 6),
                        "y": round(sim.y, 6),
                        "heading_rad": round(sim.heading, 6),
                        "behavior_state": sim.behavior_state,
                        "linear_vel": round(sim.linear_vel, 6),
                        "angular_vel": round(sim.angular_vel, 6),
                        "left_temp_c": round(sim.mfcts_left.temp_c, 6),
                        "right_temp_c": round(sim.mfcts_right.temp_c, 6),
                        "left_raw_mv": round(sim.mfcts_left.raw_mv, 6),
                        "right_raw_mv": round(sim.mfcts_right.raw_mv, 6),
                        "left_filtered_mv": round(sim.mfcts_left.filtered_mv, 6),
                        "right_filtered_mv": round(sim.mfcts_right.filtered_mv, 6),
                        "left_slope_mv_s": round(sim.mfcts_left.slope_mv_s, 6),
                        "right_slope_mv_s": round(sim.mfcts_right.slope_mv_s, 6),
                        "left_load_ohm": round(sim.mfcts_left.load_ohm, 4),
                        "right_load_ohm": round(sim.mfcts_right.load_ohm, 4),
                        "left_triggered": int(sim.mfcts_left.triggered),
                        "right_triggered": int(sim.mfcts_right.triggered),
                        "triggered": int(any_trig),
                    }
                )

        lead_s = (
            round(t_deltat_trig - t_slope_trig, 6)
            if (t_deltat_trig is not None and t_slope_trig is not None)
            else None
        )
        return {
            "t_slope_trigger_s": t_slope_trig,
            "delta_t_at_slope_trigger_c": delta_t_at_slope_trig,
            "t_deltat_trigger_s": t_deltat_trig,
            "t_first_trigger_s": t_first_trig,
            "early_warning_lead_s": lead_s,
            "min_dist_to_heat_m": round(min_dist_to_heat, 6),
            "end_x": round(sim.x, 6),
            "end_y": round(sim.y, 6),
            "end_heading_rad": round(sim.heading, 6),
            "end_behavior_state": sim.behavior_state,
        }

    gradual = {}
    asym_01 = {}
    asym_04 = {}
    for mode in ("closed_loop", "open_loop"):
        gradual[mode] = run_traj(
            "gradual_approach", mode, SEED, 0.50, 0.60, 0.0, 1.36, 0.62, 74.0, 1.0, 300, True
        )
        asym_01[mode] = run_traj(
            "asymmetric_avoidance", mode, 7, 0.60, 0.60, 0.0, 0.74, 0.69, 85.0, 1.0, 150, True
        )
        asym_04[mode] = run_traj(
            "asymmetric_avoidance_dt04", mode, 7, 0.60, 0.60, 0.0, 0.74, 0.69, 85.0, 4.0, 40, False
        )

    write_csv(RESULTS_DIR / "exp2_thermotaxis_trajectories.csv", traj_fields, traj_rows)

    return {
        "pump_sweep": sweep_summary,
        "stepped_stabilizer": stepped_summary,
        "gradual_approach": gradual,
        "asymmetric_avoidance": asym_01,
        "asymmetric_avoidance_dt04": asym_04,
    }


def _profile_true_mv(profile: str, t: float) -> float:
    if profile == "steady_24mv":
        return 24.0
    if profile == "ramp_0p2mvs":
        return 24.0 if t < 10.0 else 24.0 + 0.20 * (t - 10.0)
    if profile == "thermal_tau12s":
        return 24.0 if t < 10.0 else 24.0 + 10.0 * (1.0 - math.exp(-(t - 10.0) / 12.0))
    if profile == "step_24_to_30mv":
        return 24.0 if t < 10.0 else 30.0
    raise ValueError(f"Unknown profile: {profile}")


def run_exp3_kalman() -> Dict[str, Any]:
    """Exp 3: 1D Kalman Filter denoising benchmark across 20 seeds and 4 signal profiles."""
    profiles = ["steady_24mv", "ramp_0p2mvs", "thermal_tau12s", "step_24_to_30mv"]
    adc_step = EcoBotSimulation.ADC_STEP_MV  # 0.0625 mV
    noise_sigma = 0.26
    q, r, init_x = 0.01, 0.1, 24.0
    dt = 0.1
    n_steps = 300  # 30.0 s

    ts_fields = [
        "profile",
        "seed",
        "sim_time_s",
        "true_mv",
        "raw_mv",
        "filtered_mv",
        "raw_slope_mv_s",
        "filt_slope_mv_s",
        "raw_trig",
        "filt_trig",
    ]
    summary_fields = [
        "profile",
        "n_seeds",
        "raw_rmse_mean_mv",
        "raw_rmse_std_mv",
        "filt_rmse_mean_mv",
        "filt_rmse_std_mv",
        "rmse_reduction_pct",
        "post_transient_raw_rmse_mean_mv",
        "post_transient_filt_rmse_mean_mv",
        "post_transient_reduction_pct",
        "raw_false_trig_pct",
        "filt_false_trig_pct",
        "step_lag_s",
        "step_lag_steps",
    ]

    ts_rows: List[Dict[str, Any]] = []
    summary_rows: List[Dict[str, Any]] = []
    summary_json: Dict[str, Any] = {}

    for prof in profiles:
        raw_rmses: List[float] = []
        filt_rmses: List[float] = []
        pt_raw_rmses: List[float] = []
        pt_filt_rmses: List[float] = []
        raw_false_rates: List[float] = []
        filt_false_rates: List[float] = []
        step_lags_s: List[float] = []
        step_lags_steps: List[int] = []

        for seed in SEEDS_EXP3:
            rng = random.Random(seed)
            kf = KalmanFilter1D(q=q, r=r, initial_x=init_x)
            raw_hist: deque = deque(maxlen=60)
            filt_hist: deque = deque(maxlen=60)

            err_raw_w: List[float] = []
            err_filt_w: List[float] = []
            err_raw_pt: List[float] = []
            err_filt_pt: List[float] = []
            raw_false_cnt = 0
            filt_false_cnt = 0
            baseline_cnt = 0
            lag_step_found: Optional[int] = None

            for k in range(1, n_steps + 1):
                t = round(k * dt, 4)
                true_v = _profile_true_mv(prof, t)
                noisy = true_v + rng.gauss(0.0, noise_sigma)
                raw_v = max(0.0, round(noisy / adc_step) * adc_step)
                filt_v = kf.update(raw_v)

                raw_hist.append((t, raw_v))
                filt_hist.append((t, filt_v))

                if len(raw_hist) >= 8:
                    raw_slope = (raw_hist[-1][1] - raw_hist[0][1]) / max(
                        raw_hist[-1][0] - raw_hist[0][0], 1e-3
                    )
                    filt_slope = (filt_hist[-1][1] - filt_hist[0][1]) / max(
                        filt_hist[-1][0] - filt_hist[0][0], 1e-3
                    )
                else:
                    raw_slope = 0.0
                    filt_slope = 0.0

                raw_trig = raw_slope > 0.032
                filt_trig = filt_slope > 0.032

                if t >= 1.0:
                    err_raw_w.append(raw_v - true_v)
                    err_filt_w.append(filt_v - true_v)
                if t >= 12.0:
                    err_raw_pt.append(raw_v - true_v)
                    err_filt_pt.append(filt_v - true_v)

                # False triggers during constant 24 mV regime (t >= 1.0 for all, or full steady)
                is_const_regime = (t >= 1.0) if prof == "steady_24mv" else (1.0 <= t < 10.0)
                if is_const_regime:
                    baseline_cnt += 1
                    if raw_trig:
                        raw_false_cnt += 1
                    if filt_trig:
                        filt_false_cnt += 1

                if prof == "step_24_to_30mv" and t >= 10.0 and lag_step_found is None:
                    if filt_v >= 27.0:  # 50% of 24 -> 30 mV step
                        lag_step_found = k - 100  # step onset is at k=100 (t=10.0 s)

                if seed == SEED:
                    ts_rows.append(
                        {
                            "profile": prof,
                            "seed": seed,
                            "sim_time_s": t,
                            "true_mv": round(true_v, 6),
                            "raw_mv": round(raw_v, 6),
                            "filtered_mv": round(filt_v, 6),
                            "raw_slope_mv_s": round(raw_slope, 6),
                            "filt_slope_mv_s": round(filt_slope, 6),
                            "raw_trig": int(raw_trig),
                            "filt_trig": int(filt_trig),
                        }
                    )

            raw_rmses.append(float(np.sqrt(np.mean(np.square(err_raw_w)))))
            filt_rmses.append(float(np.sqrt(np.mean(np.square(err_filt_w)))))
            pt_raw_rmses.append(float(np.sqrt(np.mean(np.square(err_raw_pt)))))
            pt_filt_rmses.append(float(np.sqrt(np.mean(np.square(err_filt_pt)))))
            raw_false_rates.append(100.0 * raw_false_cnt / max(baseline_cnt, 1))
            filt_false_rates.append(100.0 * filt_false_cnt / max(baseline_cnt, 1))
            if lag_step_found is not None:
                step_lags_steps.append(lag_step_found)
                step_lags_s.append(lag_step_found * dt)

        raw_mean = float(np.mean(raw_rmses))
        filt_mean = float(np.mean(filt_rmses))
        pt_raw_mean = float(np.mean(pt_raw_rmses))
        pt_filt_mean = float(np.mean(pt_filt_rmses))
        red_pct = 100.0 * (raw_mean - filt_mean) / raw_mean
        pt_red_pct = 100.0 * (pt_raw_mean - pt_filt_mean) / pt_raw_mean
        raw_ft = float(np.mean(raw_false_rates))
        filt_ft = float(np.mean(filt_false_rates))
        lag_s = round(float(np.mean(step_lags_s)), 4) if step_lags_s else None
        lag_steps = round(float(np.mean(step_lags_steps)), 4) if step_lags_steps else None

        summary_rows.append(
            {
                "profile": prof,
                "n_seeds": len(SEEDS_EXP3),
                "raw_rmse_mean_mv": round(raw_mean, 6),
                "raw_rmse_std_mv": round(float(np.std(raw_rmses)), 6),
                "filt_rmse_mean_mv": round(filt_mean, 6),
                "filt_rmse_std_mv": round(float(np.std(filt_rmses)), 6),
                "rmse_reduction_pct": round(red_pct, 4),
                "post_transient_raw_rmse_mean_mv": round(pt_raw_mean, 6),
                "post_transient_filt_rmse_mean_mv": round(pt_filt_mean, 6),
                "post_transient_reduction_pct": round(pt_red_pct, 4),
                "raw_false_trig_pct": round(raw_ft, 4),
                "filt_false_trig_pct": round(filt_ft, 4),
                "step_lag_s": "" if lag_s is None else lag_s,
                "step_lag_steps": "" if lag_steps is None else lag_steps,
            }
        )

        summary_json[prof] = {
            "q": q,
            "r": r,
            "adc_step_mv": adc_step,
            "noise_sigma_mv": noise_sigma,
            "n_seeds": len(SEEDS_EXP3),
            "raw_rmse_mv": {
                "mean": round(raw_mean, 6),
                "std": round(float(np.std(raw_rmses)), 6),
            },
            "filtered_rmse_mv": {
                "mean": round(filt_mean, 6),
                "std": round(float(np.std(filt_rmses)), 6),
            },
            "rmse_reduction_pct": round(red_pct, 4),
            "post_transient_raw_rmse_mv": {
                "mean": round(pt_raw_mean, 6),
                "std": round(float(np.std(pt_raw_rmses)), 6),
            },
            "post_transient_filtered_rmse_mv": {
                "mean": round(pt_filt_mean, 6),
                "std": round(float(np.std(pt_filt_rmses)), 6),
            },
            "post_transient_reduction_pct": round(pt_red_pct, 4),
            "raw_false_trigger_rate_pct": round(raw_ft, 4),
            "filtered_false_trigger_rate_pct": round(filt_ft, 4),
            "step_50pct_lag_s": lag_s,
            "step_50pct_lag_steps": lag_steps,
        }

    write_csv(RESULTS_DIR / "exp3_kalman_timeseries.csv", ts_fields, ts_rows)
    write_csv(RESULTS_DIR / "exp3_kalman_summary.csv", summary_fields, summary_rows)
    return summary_json


def run_exp4_energy_tendon() -> Dict[str, Any]:
    """Exp 4: 4-tier energy cascade & 36% elastic tendon savings (1500 s, refeed at t=650 s)."""
    ts_fields = [
        "tendon_pct",
        "sim_time_s",
        "behavior_state",
        "motor_active",
        "stack_power_mw",
        "total_draw_mw",
        "drive_power_mw",
        "mouth_power_mw",
        "esophagus_power_mw",
        "stomach_power_mw",
        "circulatory_power_mw",
        "brain_power_mw",
        "cap_voltage_v",
        "cap_energy_mj",
        "buffer_soc_pct",
        "blood_fuel_g_l",
        "distance_m",
        "active_walking_s",
    ]
    organ_fields = [
        "tendon_pct",
        "organ",
        "active_power_mw",
        "mean_power_mw",
        "share_of_mean_draw_pct",
    ]

    ts_rows: List[Dict[str, Any]] = []
    organ_rows: List[Dict[str, Any]] = []
    endurance_json: Dict[str, Any] = {}
    organ_json: Dict[str, Any] = {}

    dt_real = 0.1
    n_steps = 15000  # 1500.0 s

    for tendon_pct, arm_key in [(36.0, "tendon_36pct"), (0.0, "tendon_0pct")]:
        pin_rng(SEED)
        sim = EcoBotSimulation(seed=SEED)
        sim.items = []
        sim.speed_multiplier = 1.0
        sim.tendon_elastic_return_pct = tendon_pct
        sim.particulate_cod_g_l = 0.0
        sim.dissolved_cod_g_l = 0.5
        sim.blood_fuel_g_l = 1.2
        sim.cap_voltage_v = 1.85
        sim.buffer_soc_pct = 25.0

        distance_m = 0.0
        active_walking_s = 0.0
        motor_off_time_s = 0.0
        tier3_assist_start_s: Optional[float] = None
        brownout_events: List[float] = []
        recovery_events: List[float] = []

        cap_v_trace: List[float] = []
        soc_trace: List[float] = []
        organ_traces: Dict[str, List[float]] = {
            "drive": [],
            "mouth": [],
            "esophagus": [],
            "stomach": [],
            "circulatory": [],
            "brain": [],
        }

        prev_motor = sim.motor_active
        for step_idx in range(1, n_steps + 1):
            if step_idx == 6500:
                sim.feed_mouth("food_bread", amount_ml=15.0)
            sim.step(dt_real)
            t_cur = round(sim.sim_time_s, 4)

            distance_m += sim.linear_vel * dt_real
            if sim.motor_active:
                active_walking_s += dt_real
            else:
                motor_off_time_s += dt_real

            cap_e_mj = 0.5 * sim.cap_capacitance_f * (sim.cap_voltage_v ** 2) * 1000.0
            if tier3_assist_start_s is None and cap_e_mj < 650.0 and sim.buffer_soc_pct > 5.0:
                tier3_assist_start_s = t_cur

            state_flipped = sim.motor_active != prev_motor
            if prev_motor and not sim.motor_active:
                brownout_events.append(t_cur)
            elif not prev_motor and sim.motor_active:
                recovery_events.append(t_cur)
            prev_motor = sim.motor_active

            total_draw_mw = (
                sim.mouth_power_mw
                + sim.esophagus_power_mw
                + sim.stomach_power_mw
                + sim.circulatory_power_mw
                + sim.brain_power_mw
                + sim.drive_power_mw
            )

            cap_v_trace.append(sim.cap_voltage_v)
            soc_trace.append(sim.buffer_soc_pct)
            organ_traces["drive"].append(sim.drive_power_mw)
            organ_traces["mouth"].append(sim.mouth_power_mw)
            organ_traces["esophagus"].append(sim.esophagus_power_mw)
            organ_traces["stomach"].append(sim.stomach_power_mw)
            organ_traces["circulatory"].append(sim.circulatory_power_mw)
            organ_traces["brain"].append(sim.brain_power_mw)

            if step_idx % 5 == 0 or state_flipped or step_idx in (1, 6500, 6501):
                ts_rows.append(
                    {
                        "tendon_pct": tendon_pct,
                        "sim_time_s": t_cur,
                        "behavior_state": sim.behavior_state,
                        "motor_active": int(sim.motor_active),
                        "stack_power_mw": round(sim.stack_power_mw, 6),
                        "total_draw_mw": round(total_draw_mw, 6),
                        "drive_power_mw": round(sim.drive_power_mw, 6),
                        "mouth_power_mw": round(sim.mouth_power_mw, 6),
                        "esophagus_power_mw": round(sim.esophagus_power_mw, 6),
                        "stomach_power_mw": round(sim.stomach_power_mw, 6),
                        "circulatory_power_mw": round(sim.circulatory_power_mw, 6),
                        "brain_power_mw": round(sim.brain_power_mw, 6),
                        "cap_voltage_v": round(sim.cap_voltage_v, 6),
                        "cap_energy_mj": round(cap_e_mj, 4),
                        "buffer_soc_pct": round(sim.buffer_soc_pct, 6),
                        "blood_fuel_g_l": round(sim.blood_fuel_g_l, 6),
                        "distance_m": round(distance_m, 6),
                        "active_walking_s": round(active_walking_s, 4),
                    }
                )

        mean_by_organ = {k: round(float(np.mean(v)), 6) for k, v in organ_traces.items()}
        active_by_organ = {
            k: round(float(np.max(v)), 6) for k, v in organ_traces.items()
        }
        mean_total_draw = sum(mean_by_organ.values())
        for org in ("drive", "mouth", "circulatory", "brain", "esophagus", "stomach"):
            organ_rows.append(
                {
                    "tendon_pct": tendon_pct,
                    "organ": org,
                    "active_power_mw": active_by_organ[org],
                    "mean_power_mw": mean_by_organ[org],
                    "share_of_mean_draw_pct": round(
                        100.0 * mean_by_organ[org] / max(mean_total_draw, 1e-9), 4
                    ),
                }
            )

        endurance_json[arm_key] = {
            "tendon_elastic_return_pct": tendon_pct,
            "drive_power_active_mw": active_by_organ["drive"],
            "tier3_assist_start_s": tier3_assist_start_s,
            "brownout_events_s": brownout_events,
            "recovery_events_s": recovery_events,
            "first_brownout_s": brownout_events[0] if brownout_events else None,
            "motor_off_time_s": round(motor_off_time_s, 4),
            "active_walking_s": round(active_walking_s, 4),
            "autonomous_uptime_pct": round(100.0 * active_walking_s / 1500.0, 4),
            "min_cap_voltage_v": round(float(np.min(cap_v_trace)), 6),
            "max_cap_voltage_v": round(float(np.max(cap_v_trace)), 6),
            "min_buffer_soc_pct": round(float(np.min(soc_trace)), 6),
            "end_buffer_soc_pct": round(sim.buffer_soc_pct, 6),
            "total_distance_m": round(distance_m, 6),
            "total_energy_mj": round(sim.total_energy_mj, 6),
            "mean_total_draw_mw": round(mean_total_draw, 6),
        }
        organ_json[arm_key] = {
            "mean_by_organ": mean_by_organ,
            "active_by_organ": active_by_organ,
        }

    write_csv(RESULTS_DIR / "exp4_energy_timeseries.csv", ts_fields, ts_rows)
    write_csv(RESULTS_DIR / "exp4_organ_power.csv", organ_fields, organ_rows)
    return {"endurance": endurance_json, "organ_power_mw": organ_json}


def run_exp5_homeostasis() -> Dict[str, Any]:
    """Exp 5: 5-hour (18000 s, dt=2.5 s) multi-feed homeostasis & natural colon auto-purge."""
    fields = [
        "sim_time_s",
        "phase",
        "feed_event_key",
        "reservoir_ml",
        "particulate_cod_g_l",
        "dissolved_cod_g_l",
        "blood_fuel_g_l",
        "total_cod_g_l",
        "biofilm_activity",
        "water_tank_ml",
        "water_recycled_ml",
        "colon_waste_ml",
        "purging_waste",
        "stack_power_mw",
        "cap_voltage_v",
        "buffer_soc_pct",
        "motor_active",
        "total_energy_mj",
        "total_digested_mg_cod",
        "distance_m",
    ]
    pin_rng(SEED)
    sim = EcoBotSimulation(seed=SEED)
    sim.items = []
    sim.speed_multiplier = 10.0
    dt_real = 0.25
    dt_eff = 2.5
    n_steps = 7200  # 18000.0 s = 5.0 h

    rows: List[Dict[str, Any]] = []
    purge_events: List[Dict[str, Any]] = []
    water_trace: List[float] = []
    bio_trace: List[float] = []
    res_trace: List[float] = []
    cap_trace: List[float] = []

    total_feeds = 0
    active_steps = 0
    distance_m = 0.0
    prev_purging = sim.purging_waste
    bio_end_phase1: Optional[float] = None
    bio_end_phase2: Optional[float] = None

    for i in range(n_steps):
        t_pre = i * dt_eff
        feed_key = ""
        if t_pre < 9000.0:
            phase = "phase1_waste_food"
            if i % 16 == 0:
                sim.feed_mouth("waste_food", amount_ml=15.0)
                feed_key = "waste_food"
                total_feeds += 1
        elif t_pre < 12600.0:
            phase = "phase2_fasting"
        else:
            phase = "phase3_waste_sludge"
            if i % 16 == 0:
                sim.feed_mouth("waste_sludge", amount_ml=15.0)
                feed_key = "waste_sludge"
                total_feeds += 1

        pre_colon = sim.colon_waste_ml
        sim.step(dt_real)
        t_cur = round(sim.sim_time_s, 4)
        distance_m += sim.linear_vel * dt_eff
        if sim.motor_active:
            active_steps += 1

        purge_started = (not prev_purging) and sim.purging_waste
        if purge_started:
            purge_events.append(
                {
                    "sim_time_s": t_cur,
                    "phase": phase,
                    "pre_purge_colon_ml": round(pre_colon, 6),
                    "post_purge_colon_ml": round(sim.colon_waste_ml, 6),
                }
            )
        prev_purging = sim.purging_waste

        if abs(t_cur - 9000.0) < 1e-6:
            bio_end_phase1 = round(sim.biofilm_activity, 6)
        if abs(t_cur - 12600.0) < 1e-6:
            bio_end_phase2 = round(sim.biofilm_activity, 6)

        water_trace.append(sim.water_tank_ml)
        bio_trace.append(sim.biofilm_activity)
        res_trace.append(sim.reservoir_ml)
        cap_trace.append(sim.cap_voltage_v)

        total_cod = sim.particulate_cod_g_l + sim.dissolved_cod_g_l + sim.blood_fuel_g_l
        if i % 4 == 0 or purge_started or feed_key != "":
            rows.append(
                {
                    "sim_time_s": t_cur,
                    "phase": phase,
                    "feed_event_key": feed_key,
                    "reservoir_ml": round(sim.reservoir_ml, 6),
                    "particulate_cod_g_l": round(sim.particulate_cod_g_l, 6),
                    "dissolved_cod_g_l": round(sim.dissolved_cod_g_l, 6),
                    "blood_fuel_g_l": round(sim.blood_fuel_g_l, 6),
                    "total_cod_g_l": round(total_cod, 6),
                    "biofilm_activity": round(sim.biofilm_activity, 6),
                    "water_tank_ml": round(sim.water_tank_ml, 6),
                    "water_recycled_ml": round(sim.water_recycled_ml, 6),
                    "colon_waste_ml": round(sim.colon_waste_ml, 6),
                    "purging_waste": int(sim.purging_waste),
                    "stack_power_mw": round(sim.stack_power_mw, 6),
                    "cap_voltage_v": round(sim.cap_voltage_v, 6),
                    "buffer_soc_pct": round(sim.buffer_soc_pct, 6),
                    "motor_active": int(sim.motor_active),
                    "total_energy_mj": round(sim.total_energy_mj, 6),
                    "total_digested_mg_cod": round(sim.total_digested_mg_cod, 6),
                    "distance_m": round(distance_m, 6),
                }
            )

    write_csv(RESULTS_DIR / "exp5_homeostasis_timeseries.csv", fields, rows)

    return {
        "horizon_s": 18000.0,
        "dt_effective_s": dt_eff,
        "total_feeds": total_feeds,
        "purge_events": purge_events,
        "water_recycled_ml": round(sim.water_recycled_ml, 6),
        "water_tank_ml": {
            "min": round(float(np.min(water_trace)), 6),
            "max": round(float(np.max(water_trace)), 6),
            "mean": round(float(np.mean(water_trace)), 6),
            "end": round(sim.water_tank_ml, 6),
        },
        "biofilm_activity": {
            "min": round(float(np.min(bio_trace)), 6),
            "max": round(float(np.max(bio_trace)), 6),
            "end_phase1": bio_end_phase1,
            "end_phase2": bio_end_phase2,
            "end_phase3": round(sim.biofilm_activity, 6),
        },
        "reservoir_ml": {
            "min": round(float(np.min(res_trace)), 6),
            "max": round(float(np.max(res_trace)), 6),
            "end": round(sim.reservoir_ml, 6),
        },
        "cap_voltage_v": {
            "min": round(float(np.min(cap_trace)), 6),
            "max": round(float(np.max(cap_trace)), 6),
            "end": round(sim.cap_voltage_v, 6),
        },
        "total_energy_mj": round(sim.total_energy_mj, 6),
        "total_digested_mg_cod": round(sim.total_digested_mg_cod, 6),
        "autonomous_uptime_pct": round(100.0 * active_steps / n_steps, 4),
        "total_distance_m": round(distance_m, 6),
    }


def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    unit_tests = run_unit_tests()
    if not unit_tests["ok"]:
        raise RuntimeError(f"Baseline unit tests failed: {unit_tests}")

    exp1 = run_exp1_feedstocks()
    exp2 = run_exp2_mfcts()
    exp3 = run_exp3_kalman()
    exp4 = run_exp4_energy_tendon()
    exp5 = run_exp5_homeostasis()

    summary = {
        "metadata": {
            "seed": SEED,
            "seeds_exp3": SEEDS_EXP3,
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "physics_file": "ecobot_sim/physics.py",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "unit_tests": unit_tests,
        "exp1_feedstocks": exp1,
        "exp2_mfcts_thermotaxis": exp2,
        "exp3_kalman_benchmark": exp3,
        "exp4_energy_tendon": exp4,
        "exp5_homeostasis": exp5,
    }

    summary_path = RESULTS_DIR / "summary.json"
    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Wrote {summary_path} and 10 CSV files in {RESULTS_DIR}")


if __name__ == "__main__":
    main()
